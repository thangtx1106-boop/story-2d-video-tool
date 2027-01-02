"""Mục Bán hàng trong app: giữ từng sản phẩm (ảnh, thông tin, lời đọc, lựa chọn) và giao việc cho ban_hang_viet.py.

Mỗi sản phẩm một thư mục DATA/ban_hang/<mã>/: tin.json, ảnh gốc và ảnh tách nền, giọng đã đọc (giong/), hình đã chọn cho từng câu (canh.json).
Các bước: gửi ảnh và thông tin -> AI viết lời -> người dùng duyệt, sửa, nghe thử -> làm video qua hàng chờ chung (VPS hoặc máy Windows) -> sửa hình nếu muốn.
"""
import base64
import io
import json
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import giong_saydi

HERE = Path(__file__).resolve().parent
PHAN = {"mo": "Mở đầu gây tò mò", "lat": "Không phải lỗi người xem", "nguyen_nhan": "Nguyên nhân", "cach": "Cách xử lý", "san_pham": "Giới thiệu sản phẩm", "ket": "Kết vui"}
KIEU = {"truyen": "Truyện hài có vai (mới)", "mem": "Mềm, đổ bóng", "vien": "Viền đậm (như nhãn dán)", "phang": "Phẳng (nhẹ nhàng)"}
NGUOI = {"auto": "Mỗi video một người", "nu": "Cô gái", "nam": "Chàng trai", "ba": "Bà", "ong": "Ông"}
MAX_ANH, MAX_SP, MAX_MO_TA = 3, 30, 10
NET = {"xom": "Xóm Việt (mới)", "cu": "Nét cũ"}   # nét vẽ của kiểu Truyện hài
DAI = {"25": "25 đến 30 giây", "40": "Khoảng 40 giây", "60": "Khoảng 1 phút"}
KY_TU = {"25": 450, "40": 650, "60": 1000}   # ký tự Saydi cho một video, tính tròn
SO_CHUYEN = (3, 4, 5)
MAX_VIDEO = 200 * 2 ** 20
DA_GUI = "Đã gửi video vào chat"   # ban_hang_viet.py ghi vào nhật ký khi Telegram đã nhận video
MAX_CAT = 300   # sản phẩm đã làm xong nằm ở nhóm riêng, không tính vào MAX_SP
TEN_TAM = ("Sản phẩm từ link", "Sản phẩm mới")   # tên tạm khi máy chưa đọc xong
TEN_MAX, TIN_MAX, DAN_MAX, LOI_MAX = 80, 8000, 600, 3000
BAN_TACH = 5   # đổi cách tách nền thì tăng số này: ảnh đã tách bằng bản cũ được tách lại lúc khởi động
ANH_AI = 3   # số vật tối đa AI được vẽ thêm cho một video


class LoiBanHang(Exception):
    """Lỗi nói thẳng cho người dùng."""


def hien(cau: str) -> str:
    return " ".join(re.sub(r"\s*\{[^{}]*\}", "", cau).split())


def cat_man_hinh(im):
    """Ảnh chụp màn hình điện thoại (dài gấp 1,95 đến 2,3 lần bề ngang): cắt lấy phần ảnh sản phẩm. Ảnh khác giữ nguyên.
    Nền tối (chế độ tối, hoặc bấm vào ảnh để xem toàn màn hình) thì ảnh là dải sáng dài nhất; nền sáng thì ảnh là ô vuông trên cùng."""
    import numpy as np

    w, h = im.size
    if not 1.95 <= h / w <= 2.3:
        return im
    g = np.asarray(im.convert("L")).astype(int)
    if np.median(g[int(h * .8):]) < 60:
        sang = (g > 45).mean(1) > .55
        dau, tot, tu, ho = None, (0, 0), 0, max(4, h // 150)
        for y, s in enumerate([*sang, *[False] * (ho + 1)]):
            if s:
                dau = y if dau is None else dau
                tu = y
            elif dau is not None and y - tu > ho:
                tot, dau = max(tot, (dau, tu + 1), key=lambda q: q[1] - q[0]), None
        if .5 * w <= tot[1] - tot[0] <= 1.8 * w:
            return im.crop((0, tot[0], w, tot[1]))
    d = np.median(np.abs(np.diff(g, axis=0)), 1)[int(.9 * w):int(1.4 * w)]   # mép dưới của ảnh
    return im.crop((0, 0, w, int(.9 * w) + int(d.argmax()) + 1 if len(d) and d.max() > 6 else w))


def cat_day(f: str) -> bool:
    """Ảnh vừa tách có bị ghi dấu là sản phẩm cụt phần đáy không (ban_hang_viet.cut_day)."""
    from PIL import Image

    with Image.open(f) as im:
        return im.info.get("day") == "cat"


def chu_dai() -> dict:
    """Số chữ (ít nhất, nhiều nhất) của lời theo độ dài video."""
    return {"25": (82, 110), "40": (110, 168), "60": (185, 230)}


class BanHang:
    def __init__(self, bot, data: Path, assets: Path, read, write):
        self.b, self.nha, self.assets, self.read, self.write = bot, data / "ban_hang", assets, read, write
        self.khoa = threading.RLock()
        self.may = threading.Lock()      # chỉ một tiến trình đọc giọng một lúc: hai cái cùng chạy thì VPS hết RAM
        self.sp = {}
        for f in sorted(self.nha.glob("*/tin.json")):
            if x := read(f, None):
                if x.pop("ban", ""):     # đang viết dở lúc máy tắt
                    x["note"] = "Máy vừa khởi động lại nên việc đang làm bị dừng, bạn bấm lại nhé."
                if not x.get("kieu_moi"):    # sản phẩm có từ trước khi có kiểu mềm: chuyển sang một lần, cảnh sẽ được chọn lại
                    if x.get("kieu") == "vien":
                        x["kieu"] = "mem"
                        (f.parent / "canh.json").unlink(missing_ok=True)
                    x["kieu_moi"] = True
                if not x.get("truyen_moi"):  # kiểu truyện hài là mặc định mới: sản phẩm cũ chuyển sang một lần
                    if x.get("kieu") == "mem":
                        x["kieu"] = "truyen"
                    x["truyen_moi"] = True
                if not x.get("nhac_moi"):    # người dùng không cần nhạc nền ở video bán hàng: sản phẩm cũ cũng tắt, một lần
                    x["nhac"], x["nhac_moi"] = "off", True
                if not x.get("giong_moi"):   # giọng tự động nay là giọng nam: người giới thiệu mặc định đổi theo, một lần
                    if x.get("giong") == "auto" and x.get("nguoi") == "nu":
                        x["nguoi"] = "nam"
                    x["giong_moi"] = True
                if not x.get("nguoi_moi"):   # người dùng muốn mỗi video một nhân vật khác: sản phẩm cũ cũng chuyển sang tự đổi, một lần
                    x["nguoi"], x["nguoi_moi"] = "auto", True
                if not x.get("cat_moi"):     # sản phẩm đã có video từ trước cũng vào nhóm Đã làm xong, một lần
                    x["cat_moi"] = True
                    if x.get("vid") and not x.get("note") and self.con_khop(x, read(data / "videos" / f"{x['vid']}.json", None)):
                        x["cat"] = True
                self.sp[f.parent.name] = x

    @staticmethod
    def con_khop(x: dict, info) -> bool:
        """Lời trên thẻ vẫn là lời của video đã làm; đã viết lại sau đó thì là đang làm bản mới."""
        shots = ((info or {}).get("script") or {}).get("shots")
        return not shots or [s.get("text") for s in shots] == [hien(d["cau"]) for d in x.get("dong") or []]

    def con_cho(self, them: int = 1):
        """Chặn khi đầy. Sản phẩm đã làm xong không chiếm chỗ của sản phẩm đang làm."""
        if sum(not x.get("cat") and not x.get("tu_dong") for x in self.sp.values()) + them > MAX_SP:
            raise LoiBanHang(f"Đang giữ {MAX_SP} sản phẩm rồi, bạn xoá bớt cái cũ nhé.")
        if len(self.sp) + them > MAX_CAT:
            raise LoiBanHang("Nhóm Đã làm xong nhiều quá rồi, bạn xoá hẳn vài cái cũ ở đó nhé.")

    # - giữ dữ liệu
    def luu(self, i: str):
        with self.khoa:
            if i in self.sp:
                (self.nha / i).mkdir(parents=True, exist_ok=True)
                self.write(self.nha / i / "tin.json", self.sp[i])

    def lay(self, i: str) -> dict:
        x = self.sp.get(str(i))
        if not x:
            raise LoiBanHang("Sản phẩm này không còn nữa.")
        return x

    def dang_lam(self, i: str) -> str:
        """"cho" nếu đang xếp hàng, "lam" nếu đang làm video."""
        b = self.b
        if b.current and b.current.get("ban_hang") == i:
            return "lam"
        if any(x["job"].get("ban_hang") == i for x in b.remote.values()):   # máy Windows đang làm
            return "lam"
        return "cho" if any(j.get("ban_hang") == i for j in b.queue) else ""

    def xem(self, link) -> list:
        out = []
        for i, x in sorted(self.sp.items(), key=lambda q: -q[1]["luc"]):
            out.append({**{k: x.get(k) for k in ("ten", "thong_tin", "dan", "giong", "kieu", "nhac", "nguoi", "ve_ai", "logo", "tieu_de", "da_soat", "note", "ban", "vid", "link", "hoc", "so_chuyen", "sp_tiktok", "tu_dong")}, "dai": x.get("dai") or "40", "net": x.get("net") or "xom", "khung": x.get("khung") is not False, "bia": x.get("bia") or {}, "id": i, "dong": x.get("dong") or [], "viec": (viec := self.dang_lam(i)), "cat": bool(x.get("cat")) and not viec and not x.get("ban"),
                        "nghe": f"{link(f'/media/bhnghe/{i}')}&v={x['nghe']}" if x.get("nghe") and x["nghe"] == self.dau(x) else "",
                        "sua_duoc": (self.nha / i / "canh.json").exists() and x.get("lam_xong") == self.dau(x),
                        "anh": [{"tach": bool(a.get("tach")), "khung": bool(a.get("khung")), "ban": bool(a.get("ban")), "cut": bool(a.get("cut")), "img": f"{link(f'/media/bhanh/{i}_{k}')}&v={Path(a['goc']).stem}{int(bool(a.get('tach')) and not a.get('khung'))}{a.get('ban_tach', '')}"} for k, a in enumerate(x["anh"])]})
        return out

    def dau(self, x: dict) -> str:
        """Dấu của lời và giọng hiện tại, để biết bản nghe thử hay cảnh cũ còn khớp không."""
        import hashlib

        return hashlib.sha1(json.dumps(["nhip 2", giong_saydi.CHINH if self.giong(x) == giong_saydi.CHINH else x.get("giong"), x.get("dong")], ensure_ascii=False).encode()).hexdigest()[:10]

    def anh_file(self, ten: str) -> tuple:
        """(file ảnh nhỏ, kiểu) cho trang."""
        i, _, k = ten.partition("_")
        x = self.sp.get(i)
        if not x or not k.isdecimal() or int(k) >= len(x["anh"]):
            raise FileNotFoundError
        a = x["anh"][int(k)]
        tach = a.get("tach") and not a.get("khung")
        src = self.nha / i / (a["tach"] if tach else a["goc"])
        out = src.with_name(src.stem + "-nho.png")
        if not out.exists():
            from PIL import Image

            im = Image.open(src)
            im = im.convert("RGBA")
            if not tach:   # ảnh gốc hiện trên nền trắng như trên trang shop
                im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
            im.thumbnail((360, 360))
            im.save(out)
        return out

    def nhan_chon(self, x: dict, q: dict):
        b = self.b
        for k, cho in (("giong", self.cac_giong()), ("kieu", KIEU), ("dai", DAI), ("net", NET), ("nguoi", NGUOI), ("nhac", {v for v, _ in b.musics().values()})):
            if isinstance(q.get(k), str) and q[k] in cho:
                x[k] = q[k]
        for k in ("ve_ai", "logo", "khung"):
            if isinstance(q.get(k), bool):
                x[k] = q[k]

    @staticmethod
    def nhan_bia(x: dict, q: dict):
        """Chữ trên khung tiêu đề người dùng tự gõ. Xoá dòng lớn thì để AI viết lại."""
        if isinstance(q.get("bia"), dict):
            moi = {k: " ".join(str(q["bia"].get(k) or "").split())[:60] for k in ("nho", "lon", "nhan")}
            if moi != x.get("bia"):
                x["bia"], x["bia_tay"] = moi if moi["lon"] else None, bool(moi["lon"])

    # - thao tác từ trang
    def lam(self, q: dict):
        viec = {"tao": self.tao, "chon": self.chon, "tin": self.tin, "anh": self.doi_anh, "loi": self.luu_loi, "link": self.link, "chup": self.chup, "them_anh": self.them_anh, "bo_anh": self.bo_anh, "viet": self.viet, "nhieu": self.nhieu, "hoc": self.hoc, "sua": self.sua, "nghe": self.nghe, "video": self.video, "hinh": self.hinh, "xoa": self.xoa, "gan_sp": self.gan_sp, "lay_lai": self.lay_lai, "bo_note": self.bo_note}.get(q.get("action"))
        if q.get("action") == "khoa":    # hỏi thử khoá qua mạng, không giữ khoá dữ liệu trong lúc chờ
            return self.khoa_saydi(q)
        if not viec:
            raise LoiBanHang("Thao tác không đúng.")
        with self.khoa:
            viec(q)

    def tao(self, q: dict):
        ten, tin = " ".join(str(q.get("ten") or "").split())[:TEN_MAX], str(q.get("thong_tin") or "").strip()[:TIN_MAX]
        anh = q.get("anh") if isinstance(q.get("anh"), list) else []
        if not anh:
            raise LoiBanHang("Bạn gửi ít nhất một ảnh chụp rõ sản phẩm nhé.")
        if not ten:
            raise LoiBanHang("Bạn ghi tên sản phẩm nhé.")
        if len(tin) < 10:
            raise LoiBanHang("Bạn ghi vài dòng về sản phẩm: là gì, công dụng, dung tích, ai dùng. AI không đọc được chữ trên ảnh nên chỉ nói những gì bạn ghi.")
        self.con_cho()
        i = str(int(time.time() * 1000))
        while i in self.sp:
            i = str(int(i) + 1)
        nha, luu = self.nha / i, []
        nha.mkdir(parents=True, exist_ok=True)
        try:
            for k, d in enumerate(anh[:MAX_ANH]):
                luu.append({"goc": self.ghi_anh(nha, k, d), "ban": True})
        except LoiBanHang:
            shutil.rmtree(nha, ignore_errors=True)
            raise
        x = {"luc": time.time(), "ten": ten, "thong_tin": tin, "dan": str(q.get("dan") or "").strip()[:DAN_MAX], "giong": "auto", "kieu": "truyen", "kieu_moi": True, "truyen_moi": True, "nhac": "off", "nhac_moi": True, "giong_moi": True, "cat_moi": True, "nguoi": "auto", "nguoi_moi": True, "ve_ai": False, "anh": luu, "dong": [], "note": ""}
        self.nhan_chon(x, q)
        self.sp[i] = x
        self.luu(i)
        threading.Thread(target=self.tach, args=(i,), daemon=True).start()
        self.nhieu({"id": i, "so": q["so"], "lam_luon": q.get("lam_luon")}) if q.get("so") in SO_CHUYEN and x["kieu"] == "truyen" else self.viet({"id": i})

    # - sản phẩm từ link và ảnh chụp mô tả
    def link(self, q: dict):
        """Dán link: lập thẻ mới, máy tự điền tên, thông tin, ảnh; người dùng kiểm tra rồi mới viết lời. Có id thì đọc lại cho thẻ đó."""
        link, mo_ta = str(q.get("link") or "").strip()[:4000], str(q.get("mo_ta") or "").strip()[:TIN_MAX]
        chup = [str(d) for d in q["anh_mo_ta"][:MAX_MO_TA]] if isinstance(q.get("anh_mo_ta"), list) else []
        if "." not in link and (link or not mo_ta and not chup):
            raise LoiBanHang("Bạn dán link sản phẩm, hoặc dán mô tả, hoặc thêm ảnh mô tả trước nhé.")
        i = str(q.get("id") or "")
        if i:
            self.ranh(i)
        else:
            self.con_cho()
            i = str(int(time.time() * 1000))
            while i in self.sp:
                i = str(int(i) + 1)
            (self.nha / i).mkdir(parents=True, exist_ok=True)
            self.sp[i] = {"luc": time.time(), "ten": TEN_TAM[not link], "thong_tin": "", "dan": "", "giong": "auto", "kieu": "truyen", "kieu_moi": True, "truyen_moi": True, "nhac": "off", "nhac_moi": True, "giong_moi": True, "cat_moi": True, "nguoi": "auto", "nguoi_moi": True, "ve_ai": False, "anh": [], "dong": [], "note": ""}
            self.nhan_chon(self.sp[i], q)
        if link:
            self.sp[i]["link"] = link
        if isinstance(q.get("anh"), list) and q["anh"]:   # ảnh sản phẩm người dùng đã chọn sẵn thì dùng ảnh đó
            self.nhan_anh(i, q["anh"], bo_loi=True)
        if mo_ta:
            self.sp[i]["thong_tin"] = mo_ta      # link hỏng thì mô tả đã dán vẫn còn

        def xong(x, r):
            x.update(ten=r["ten"] or x["ten"], thong_tin=r["thong_tin"][:TIN_MAX] or x["thong_tin"], note=r.get("note") or "")
            if not x["anh"]:
                self.nhan_anh(i, r.get("anh") or [], bo_loi=True)
        self.chay(i, "link", {"task": "ban_hang_link", "link": link, "mo_ta": mo_ta, "anh_mo_ta": chup}, xong, "Đã đọc xong thông tin sản phẩm")

    def tu_gian_hang(self, pid: str, ten: str, tin: str, anh: bytes, link: str = "") -> str:
        """Thẻ máy tự lập từ một sản phẩm trong gian hàng TikTok. Có link thì đọc thêm mô tả, đọc không được cũng không sao."""
        with self.khoa:
            i = str(int(time.time() * 1000))
            while i in self.sp:
                i = str(int(i) + 1)
            (self.nha / i).mkdir(parents=True, exist_ok=True)
            self.sp[i] = {"luc": time.time(), "ten": ten[:TEN_MAX], "thong_tin": tin[:TIN_MAX], "dan": "", "giong": "auto", "kieu": "truyen", "kieu_moi": True, "truyen_moi": True, "nhac": "off", "nhac_moi": True, "giong_moi": True, "cat_moi": True, "nguoi": "auto", "nguoi_moi": True, "ve_ai": False, "anh": [], "dong": [], "note": "", "sp_tiktok": pid, "tu_dong": True}
            try:
                self.nhan_anh(i, [base64.b64encode(anh).decode()])
            except LoiBanHang:
                del self.sp[i]
                shutil.rmtree(self.nha / i, ignore_errors=True)
                raise
            if link:
                self.chay(i, "link", {"task": "ban_hang_link", "link": link, "mo_ta": "", "anh_mo_ta": []}, lambda x, r: x.update(thong_tin=(r["thong_tin"] or "")[:TIN_MAX] or x["thong_tin"]), "")
            return i

    def gan_sp(self, q: dict):
        """Nối thẻ với một sản phẩm trong gian hàng TikTok, hoặc bỏ nối (sp rỗng)."""
        x, pid = self.lay(q.get("id")), str(q.get("sp") or "")
        if pid and not self.b.creatok.san_pham(pid):
            raise LoiBanHang("Sản phẩm này không còn trong gian hàng, bạn chọn lại nhé.")
        x["sp_tiktok"] = pid
        self.luu(str(q["id"]))

    def sp_cua(self, vid: str, info: dict) -> str:
        """Mã sản phẩm TikTok của một video: theo thẻ đã làm ra nó, thẻ đã xoá thì theo lúc làm."""
        x = next((x for x in self.sp.values() if x.get("vid") == vid), None)
        return str((x or {}).get("sp_tiktok") or (((info.get("script") or {}).get("ban_hang") or {}).get("sp_tiktok") or ""))

    def chup(self, q: dict):
        """Ảnh chụp màn hình phần mô tả: máy đọc chữ rồi điền vào thông tin sản phẩm."""
        i, anh = str(q.get("id")), q.get("anh")
        self.ranh(i)
        if not isinstance(anh, list) or not anh:
            raise LoiBanHang("Bạn chọn ảnh chụp phần mô tả trước nhé.")
        self.tin(q)
        x = self.lay(i)
        self.chay(i, "chup", {"task": "ban_hang_chup", "anh": [str(d) for d in anh[:MAX_MO_TA]], "ten": "" if x["ten"] in TEN_TAM else x["ten"], "thong_tin": x["thong_tin"]},
                  lambda x, r: x.update(ten=r["ten"][:TEN_MAX] or x["ten"], thong_tin=r["thong_tin"][:TIN_MAX], note=r.get("note") or ""), "Đã đọc xong ảnh chụp mô tả của")

    def nhan_anh(self, i: str, anh: list, bo_loi: bool = False):
        x = self.lay(i)
        for d in anh[:MAX_ANH - len(x["anh"])]:
            so = max((int(re.sub(r"\D", "", Path(a["goc"]).stem) or 0) for a in x["anh"]), default=-1)
            k = x["so_anh"] = max(so, x.get("so_anh", -1)) + 1     # số không dùng lại, để ảnh cũ trong máy người xem không hiện nhầm
            try:
                x["anh"].append({"goc": self.ghi_anh(self.nha / i, k, d), "ban": True})
            except LoiBanHang:
                if not bo_loi:
                    raise
        self.luu(i)
        threading.Thread(target=self.tach, args=(i,), daemon=True).start()

    def them_anh(self, q: dict):
        i, anh = str(q.get("id")), q.get("anh")
        self.ranh(i)
        if not isinstance(anh, list) or not anh:
            raise LoiBanHang("Bạn chọn ảnh sản phẩm trước nhé.")
        if len(self.lay(i)["anh"]) >= MAX_ANH:
            raise LoiBanHang(f"Tối đa {MAX_ANH} ảnh, bạn bỏ bớt ảnh cũ nhé.")
        self.nhan_anh(i, anh)

    def bo_anh(self, q: dict):
        x, k = self.lay(q.get("id")), q.get("k")
        self.ranh(q["id"])
        if not isinstance(k, int) or not 0 <= k < len(x["anh"]):
            raise LoiBanHang("Ảnh này không còn nữa.")
        if x["anh"][k].get("ban"):
            raise LoiBanHang("Máy đang tách nền ảnh này, chờ một chút rồi bấm lại nhé.")
        x["anh"].pop(k)
        self.luu(str(q["id"]))

    @staticmethod
    def ghi_anh(nha: Path, k: int, data) -> str:
        from PIL import Image, ImageOps

        try:
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(base64.b64decode(str(data)))))
            if im.width * im.height > 60_000_000:
                raise ValueError
            trong = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
            im = im.convert("RGBA" if trong else "RGB")
            if trong and im.getchannel("A").getextrema()[0] > 250:   # điện thoại gửi PNG luôn kèm lớp trong suốt, kể cả ảnh chụp màn hình
                trong, im = False, im.convert("RGB")
            if not trong:
                im = cat_man_hinh(im)
        except Exception:
            raise LoiBanHang(f"Không đọc được ảnh thứ {k + 1}, bạn chọn ảnh khác nhé.")
        if min(im.size) < 200:
            raise LoiBanHang(f"Ảnh thứ {k + 1} nhỏ quá, lên video sẽ mờ. Bạn chọn ảnh rõ hơn nhé.")
        im.thumbnail((1600, 1600))
        ten = f"anh{k}.png" if trong else f"anh{k}.jpg"
        im.save(nha / ten, **({} if trong else {"quality": 93}))
        return ten

    def tach(self, i: str):
        """Tách nền từng ảnh, chạy ngầm. Không tách được thì video dùng ảnh gốc trong khung bo góc."""
        for a in [a for a in self.sp.get(i, {}).get("anh", []) if a.get("ban")]:
            ra = self.nha / i / f"tach{Path(a['goc']).stem[3:]}.png"
            try:
                rc = subprocess.run(["nice", "-n", "10", sys.executable, str(HERE / "ban_hang_viet.py"), "--tach", str(self.nha / i / a["goc"]), str(ra)], cwd=HERE, env=self.b.child_env(), timeout=900, capture_output=True, text=True)
                ok = rc.returncode == 0 and ra.exists()
                if not ok:
                    print("Không tách được nền:", rc.returncode, rc.stderr[-300:], flush=True)
            except (OSError, subprocess.SubprocessError) as e:
                print("Không tách được nền:", type(e).__name__, flush=True)
                ok = False
            with self.khoa:
                a.pop("ban", None)
                if not ok:
                    a.pop("tach", None)
                a.update({"tach": ra.name} if ok else {"khung": True})
                a["ban_tach"] = BAN_TACH
                a["cut"] = bool(ok) and cat_day(str(ra))
                for n in (ra, self.nha / i / a["goc"]):
                    n.with_name(n.stem + "-nho.png").unlink(missing_ok=True)
                self.luu(i)

    def tach_lai(self):
        """Lúc khởi động: tải sẵn bộ đọc chữ trong ảnh và bộ nghe tiếng Việt, tách lại những ảnh tách bằng bản cũ, và những ảnh đang tách dở lúc máy tắt."""
        threading.Thread(target=lambda: [subprocess.run([sys.executable, str(HERE / f), "--tai"], cwd=HERE, env=self.b.child_env(), timeout=3600) for f in ("doc_anh.py", "hoc_tiktok.py")], daemon=True).start()
        lam = []
        with self.khoa:
            for i, x in self.sp.items():
                if self.dang_lam(i):
                    continue
                for a in x["anh"]:
                    if a.get("ban") or a.get("tach") and a.get("ban_tach") != BAN_TACH:
                        a["ban"] = True
                        lam.append(i)
        if lam:
            threading.Thread(target=lambda: [self.tach(i) for i in dict.fromkeys(lam)], daemon=True).start()

    def doi_anh(self, q: dict):
        """Đổi qua lại giữa ảnh đã tách nền và ảnh gốc."""
        x, k = self.lay(q.get("id")), q.get("k")
        if not isinstance(k, int) or not 0 <= k < len(x["anh"]) or not x["anh"][k].get("tach"):
            raise LoiBanHang("Ảnh này không tách nền được nên video dùng ảnh gốc.")
        x["anh"][k]["khung"] = not x["anh"][k].get("khung")
        self.luu(str(q["id"]))

    def chon(self, q: dict):
        self.nhan_chon(self.lay(q.get("id")), q)
        self.luu(str(q["id"]))

    def tin(self, q: dict):
        """Sửa thông tin sản phẩm."""
        x = self.lay(q.get("id"))
        for k, n in (("ten", TEN_MAX), ("thong_tin", TIN_MAX), ("dan", DAN_MAX)):
            if isinstance(q.get(k), str) and (q[k].strip() or k == "dan"):
                x[k] = q[k].strip()[:n]
        self.luu(str(q["id"]))

    def luu_loi(self, q: dict):
        """Lời người dùng tự sửa: {phần: nhiều dòng, mỗi dòng một câu}."""
        x, loi = self.lay(q.get("id")), q.get("loi")
        self.ranh(q["id"])
        self.nhan_bia(x, q)
        if not isinstance(loi, dict):
            return
        cu, dong = {hien(d["cau"]): d for d in x["dong"]}, []
        for p in PHAN:
            for cau in str(loi.get(p) or "")[:LOI_MAX].split("\n"):
                cau = " ".join(cau.split())[:300]
                if len(hien(cau)) > 1:
                    dong.append({"phan": p, "cau": cau, "cam_xuc": cu.get(hien(cau), {}).get("cam_xuc", "normal")})
        if not dong:
            raise LoiBanHang("Lời đang trống, bạn ghi ít nhất một câu nhé.")
        if not any(d["phan"] == "san_pham" for d in dong):
            raise LoiBanHang("Phần giới thiệu sản phẩm đang trống, cuối video cần ít nhất một câu để hiện ảnh thật.")
        if dong != x["dong"]:
            x["dong"] = dong[:40]
            x["da_soat"] = []
        self.luu(str(q["id"]))

    def ranh(self, i):
        x = self.lay(i)
        if x.get("ban"):
            raise LoiBanHang("Mục này đang được làm, chờ chút nhé.")
        if self.dang_lam(str(i)):
            raise LoiBanHang("Sản phẩm này đang chờ hoặc đang làm video, xong rồi sửa tiếp nhé.")

    def chay(self, i: str, ten: str, task: dict, xong, nhan: str):
        """Giao một việc cho story_task.py ở luồng riêng. xong(x, res): ghi kết quả. nhan: tin nhắn khi không ai đang mở app."""
        x = self.lay(i)
        x["ban"], x["note"] = ten, ""
        self.luu(i)

        def viec():
            try:
                if ten == "nghe":
                    with self.may:
                        res = self.b.run_task(task)
                else:
                    res = self.b.run_task(task)
            except Exception as e:
                res = {"ok": False, "error": type(e).__name__}
            with self.khoa:
                if self.sp.get(i) is not x:
                    return
                x["ban"] = ""
                if res.get("ok"):
                    xong(x, res)
                else:
                    x["note"] = f"Chưa làm được: {str(res.get('error') or 'không rõ lý do')[:200]}." + ("" if ten == "hoc" and res.get("error") else " Bạn bấm lại nhé.")
                self.luu(i)
            if not self.b.web.watching() and not x.get("tu_dong"):   # thẻ máy tự làm thì lịch tự báo
                self.b.say(f"{nhan} \"{x['ten']}\". Mở app, mục Bán hàng để xem." if res.get("ok") else f"Bán hàng \"{x['ten']}\": {x['note']}")
        threading.Thread(target=viec, daemon=True).start()

    def nhan_loi(self, x: dict, r: dict):
        x.update(dong=r["dong"], tieu_de=r["tieu_de"], da_soat=r.get("da_soat") or [])
        if r.get("chuyen"):    # nhớ các chuyện đã kể, để lần sau và sản phẩm sau kể chuyện khác
            x["chuyen"] = [*(x.get("chuyen") or []), r["chuyen"]][-4:]
        if "suc_khoe" in r:    # lời viết mới từ đầu, không phải bản sửa
            x["suc_khoe"], x["hoc"] = r["suc_khoe"], r.get("hoc")
            x["bia"], x["bia_tay"] = r.get("bia"), False
        elif "bia" in r:
            x["bia"] = r["bia"]

    def viet_duoc(self, q: dict) -> tuple:
        """(mã, sản phẩm) đã đủ ảnh, tên và thông tin để viết lời."""
        i = str(q.get("id"))
        self.ranh(i)
        self.tin(q)
        x = self.lay(i)
        if not x["anh"]:
            raise LoiBanHang("Bạn thêm ít nhất một ảnh chụp rõ sản phẩm nhé.")
        if x["ten"] in TEN_TAM:
            raise LoiBanHang("Bạn ghi tên sản phẩm nhé.")
        if len(x["thong_tin"]) < 10:
            raise LoiBanHang("Chưa có thông tin sản phẩm. Bạn thêm ảnh mô tả hoặc gõ vài dòng công dụng nhé.")
        return i, x

    def hoc(self, q: dict):
        """Viết lời mới theo cách làm của một video TikTok bán hàng: từ link, từ file người dùng vừa gửi lên, hoặc từ mấy ý họ tự ghi khi xem."""
        import hoc_tiktok

        link, f = hoc_tiktok.tim_link(str(q.get("link") or "")[:2000]), self.nha / str(q.get("id")) / "doi-thu.mp4"
        ghi = str(q.get("ghi") or "").strip()[:6000]
        if ghi and len(ghi) < 80:
            raise LoiBanHang("Bạn ghi thêm vài ý nhé: video mở đầu nói gì, nói lần lượt những gì, kết thế nào.")
        if not q.get("tu_file") and not ghi and not link:
            raise LoiBanHang("Đây không phải link TikTok. Bạn mở video, bấm Chia sẻ rồi Sao chép liên kết nhé.")
        i, x = self.viet_duoc(q)
        if q.get("tu_file") and not f.exists():
            raise LoiBanHang("Máy chưa nhận đủ video, bạn chọn lại video nhé.")
        self.chay(i, "hoc", {"task": "ban_hang_hoc", "kieu": x["kieu"], "dai": x.get("dai"), **({"file": str(f)} if q.get("tu_file") else {"ghi": ghi} if ghi else {"link": link}), "ten": x["ten"], "thong_tin": x["thong_tin"], "dan": x["dan"]}, self.nhan_loi, "Đã viết xong lời theo video đối thủ cho")

    def nhan_video(self, i: str, size: int, at: int, data: bytes) -> dict:
        """Một mẩu video đối thủ người dùng gửi từ máy. Trả về đã nhận tới đâu, để mất mạng thì gửi tiếp."""
        self.ranh(i)
        self.lay(i)
        if not 0 < size <= MAX_VIDEO:
            raise LoiBanHang(f"Video nặng quá {MAX_VIDEO // 2 ** 20} MB, bạn chọn video ngắn hơn nhé.")
        f, dau = self.nha / i / "doi-thu.mp4", self.nha / i / f"doi-thu-{size}.part"
        with self.khoa:
            if not data:
                for cu in (self.nha / i).glob("doi-thu*"):
                    if cu != dau:
                        cu.unlink(missing_ok=True)
                if shutil.disk_usage(self.nha).free < size + 2 ** 30:
                    raise LoiBanHang("Máy sắp hết chỗ trống, bạn xoá bớt video cũ nhé.")
                dau.touch()
            co = dau.stat().st_size if dau.exists() else 0
            if data and at == co and co + len(data) <= size:
                with open(dau, "ab") as o:
                    o.write(data)
                co += len(data)
            if co == size:
                dau.replace(f)
                return {"at": size, "done": True}
        return {"at": co}

    def da_dung(self) -> list:
        """Các chuyện đã kể gần đây ở mọi sản phẩm, để kể chuyện khác."""
        return [q for _, v in sorted(self.sp.items(), key=lambda v: v[1]["luc"]) for q in v.get("chuyen") or []][-12:]

    def nhieu(self, q: dict):
        """Một lần bấm ra nhiều chuyện khác nhau cho cùng sản phẩm, mỗi chuyện một thẻ riêng. lam_luon: viết xong thì xếp hàng làm video luôn."""
        so, luon = q.get("so"), q.get("lam_luon") is True
        if so not in SO_CHUYEN:
            raise LoiBanHang("Bạn chọn 3, 4 hoặc 5 chuyện nhé.")
        i, x = self.viet_duoc(q)
        if x["kieu"] != "truyen":
            raise LoiBanHang("Nhiều chuyện một lần chỉ có ở kiểu Truyện hài, bạn đổi kiểu vẽ rồi bấm lại nhé.")
        self.con_cho(so - (not x["dong"]))

        def xong(x, r):
            ban, the = r["ban"][:so], []
            for b in ban:
                k = i if not x["dong"] else self.nhan_ban(i)   # thẻ chưa có lời thì nhận chuyện đầu tiên
                self.nhan_loi(self.sp[k], b)
                self.luu(k)
                the.append(k)
            if len(ban) < so:
                x["note"] = f"AI viết được {len(ban)} trong {so} chuyện. Muốn thêm thì bạn bấm viết nhiều chuyện lần nữa nhé."
            for k in the if luon else ():
                try:
                    self.video({"id": k})
                except LoiBanHang as e:   # ví dụ ảnh chưa tách nền xong: lời vẫn nằm trên thẻ, bấm Làm video sau
                    self.sp[k]["note"] = str(e)
                    self.luu(k)
        self.chay(i, "nhieu", {"task": "ban_hang_nhieu", "so": so, "kieu": x["kieu"], "dai": x.get("dai"), "ten": x["ten"], "thong_tin": x["thong_tin"], "dan": x["dan"], "da_dung": self.da_dung()}, xong, "Đã viết xong các chuyện cho")

    def nhan_ban(self, i: str) -> str:
        """Thẻ mới cùng sản phẩm, cùng ảnh, chưa có lời. Trả về mã thẻ."""
        x, k = self.sp[i], str(int(time.time() * 1000))
        while k in self.sp:
            k = str(int(k) + 1)
        nhom = x.setdefault("nhom", i)
        x.setdefault("so_chuyen", 1)
        moi = json.loads(json.dumps({q: v for q, v in x.items() if q not in ("dong", "tieu_de", "da_soat", "note", "ban", "vid", "nghe", "lam_xong", "da_dang", "cat", "chuyen", "hoc", "suc_khoe", "bia", "bia_tay", "tu_dong")}))
        moi.update(dong=[], note="", dan=x["dan"], luc=min(v["luc"] for v in self.sp.values() if v.get("nhom") == nhom) - .001, so_chuyen=1 + max(v.get("so_chuyen") or 1 for v in self.sp.values() if v.get("nhom") == nhom))
        (self.nha / k).mkdir(parents=True, exist_ok=True)
        for a in x["anh"]:
            for f in (a["goc"], a.get("tach")):
                if f and (self.nha / i / f).exists():
                    shutil.copy2(self.nha / i / f, self.nha / k / f)
        self.sp[k] = moi
        self.luu(k)
        if any(a.get("ban") for a in moi["anh"]):
            threading.Thread(target=self.tach, args=(k,), daemon=True).start()
        return k

    def viet(self, q: dict):
        i, x = self.viet_duoc(q)
        self.chay(i, "viet", {"task": "ban_hang_viet", "kieu": x["kieu"], "dai": x.get("dai"), "ten": x["ten"], "thong_tin": x["thong_tin"], "dan": x["dan"], "cu": hien(x["dong"][0]["cau"]) if x["dong"] else "", "da_dung": self.da_dung()}, self.nhan_loi, "Đã viết xong lời cho video bán hàng")

    def sua(self, q: dict):
        i, yc = str(q.get("id")), str(q.get("yeu_cau") or "").strip()[:1000]
        self.luu_loi(q)
        if not yc:
            raise LoiBanHang("Bạn ghi điều muốn sửa trước nhé.")
        x = self.lay(i)
        self.chay(i, "sua", {"task": "ban_hang_sua", "yeu_cau": yc, **{k: x.get(k) for k in ("kieu", "bia_tay", "dai", "ten", "thong_tin", "dan", "dong", "tieu_de")}}, self.nhan_loi, "Đã sửa xong lời cho video bán hàng")

    def giong(self, x: dict) -> str:
        return x["giong"] if x.get("giong") in self.cac_giong() and x["giong"] != "auto" else giong_saydi.CHINH if self.b.saydi.key else "adam"

    def cac_giong(self) -> dict:
        """Giọng chọn được ở mục này: có khoá Saydi thì thêm các giọng của Saydi, đứng đầu."""
        co = sys.modules[type(self.b).__module__].AUDIO_VOICES
        return {"auto": co["auto"], **({k: ten for k, (_, ten) in giong_saydi.VOICES.items()} if self.b.saydi.key else {}), **co}

    def khoa_saydi(self, q: dict):
        """Dán hoặc bỏ khoá Saydi. Sản phẩm đang chọn giọng Saydi mà bỏ khoá thì về giọng tự động."""
        s = self.b.saydi
        if q.get("bo") is True:
            s.disconnect()
            for i, x in list(self.sp.items()):
                if x.get("giong") in giong_saydi.VOICES:
                    x["giong"] = "auto"
                    self.luu(i)
            return
        try:
            s.connect(str(q.get("key") or "")[:400])
        except giong_saydi.SaydiError as e:
            raise LoiBanHang(str(e)[:1].upper() + str(e)[1:] + ".") from None

    def nghe(self, q: dict):
        i = str(q.get("id"))
        self.luu_loi(q)
        x = self.lay(i)
        if self.b.current:
            raise LoiBanHang("Máy đang làm một video nên chưa đọc thử được, xong video đó bạn bấm lại nhé.")
        dau = self.dau(x)
        self.chay(i, "nghe", {"task": "ban_hang_nghe", "dong": x["dong"], "giong": self.giong(x), "thu_muc": str(self.nha / i)}, lambda x, r: x.update(nghe=dau, dai=r["dai"]), "Đã đọc thử xong lời của")

    def video(self, q: dict, sua: str = "", giu: bool = False):
        i = str(q.get("id"))
        self.luu_loi(q)
        x, b = self.lay(i), self.b
        if not x["anh"]:
            raise LoiBanHang("Bạn thêm ít nhất một ảnh chụp rõ sản phẩm nhé.")
        if any(a.get("ban") for a in x["anh"]):
            raise LoiBanHang("Máy đang tách nền ảnh, chờ một chút rồi bấm lại nhé.")
        x["note"], x["cat"] = "", False
        vb = sys.modules[type(b).__module__]
        tieu_de = x.get("tieu_de") or x["ten"]
        viec = {"thu_muc": str(self.nha / i), "ten": x["ten"], "thong_tin": x["thong_tin"], "tieu_de": tieu_de, "dong": x["dong"], "giong": self.giong(x), "kieu": x["kieu"], "net": x.get("net") or "", "khung": x.get("khung") is not False, "bia": x.get("bia"), "nhac": x["nhac"], "nguoi": x["nguoi"], "ve_ai": bool(x["ve_ai"]), "logo": bool(x.get("logo")), "suc_khoe": bool(x.get("suc_khoe")),
                "anh": [{"file": str(self.nha / i / (a["goc"] if a.get("khung") or not a.get("tach") else a["tach"])), "khung": bool(a.get("khung") or not a.get("tach"))} for a in x["anh"]], **({"sua": sua} if sua else {}), **({"giu_canh": True} if giu else {})}
        with b.cv:
            b.seq += 1
            b.queue.append({"id": f"b{b.seq}", "at": time.time(), "ban_hang": i, "viec": viec, "text": x["ten"], "opts": {**vb.DEFAULT_OPTS, "music": x["nhac"]}, "new_images": 0, "new_chars": [],
                            "script": {"title": tieu_de, "ban_hang": {"ten": x["ten"], "thong_tin": x["thong_tin"][:1500], **({"sp_tiktok": x["sp_tiktok"]} if x.get("sp_tiktok") else {})}, "shots": [{"text": hien(d["cau"]), "speaker": "narrator"} for d in x["dong"]]}})
            b.save()
            b.cv.notify_all()
        self.luu(i)

    def hinh(self, q: dict):
        """Sửa hình của video đã làm: giữ nguyên giọng, chỉ đổi những cảnh được nhắc tới."""
        i, yc = str(q.get("id")), str(q.get("yeu_cau") or "").strip()[:1000]
        x = self.lay(i)
        self.ranh(i)
        if x.get("lam_xong") != self.dau(x):
            raise LoiBanHang("Lời hoặc giọng đã đổi so với video cũ, bạn bấm Làm video để dựng bản mới nhé.")
        self.nhan_bia(x, q)
        self.video({"id": i}, sua=yc, giu=True)

    def lay_lai(self, q: dict):
        """Đưa một sản phẩm đã làm xong về lại danh sách."""
        self.lay(q.get("id"))["cat"] = False
        self.luu(str(q["id"]))

    def bo_note(self, q: dict):
        self.lay(q.get("id"))["note"] = ""
        self.luu(str(q["id"]))

    def xoa(self, q: dict):
        i = str(q.get("id"))
        self.lay(i)
        if self.dang_lam(i):
            raise LoiBanHang("Sản phẩm này đang chờ hoặc đang làm video, bạn dừng video trước nhé.")
        del self.sp[i]
        shutil.rmtree(self.nha / i, ignore_errors=True)

    # - vps_bot.py gọi
    def lenh(self, job: dict, vid: str, tmp: Path, videos: Path, goi: str = "") -> list:
        """Lệnh làm video. goi: chỉ đọc giọng và chọn cảnh, gói vào file này cho máy Windows dựng hình."""
        f = tmp / "viec.json"
        f.write_text(json.dumps({**job["viec"], "ra": str(videos / f"{vid}.mp4"), **({"goi": goi} if goi else {})}, ensure_ascii=False), encoding="utf-8")
        return [sys.executable, str(HERE / "ban_hang_viet.py"), str(f)]

    def tu_dang(self, i: str, vid: str):
        """Video bán hàng vừa xong: tự đăng lên kênh TikTok bán hàng nếu đã kết nối và đang bật. Mỗi sản phẩm chỉ tự đăng một lần,
        bản sửa hình làm sau thì người dùng tự bấm, để kênh không có hai video gần giống nhau."""
        import tiktok_post

        t, x = self.b.tiktok_ban, self.sp.get(i)
        if (x or {}).get("sp_tiktok") and self.b.creatok.connected:   # đăng kèm giỏ qua CreatOK, không đăng thêm một bản không có giỏ
            return
        if not (t.connected and t.conf["auto"]):
            return
        cu = (x or {}).get("da_dang")
        if cu and t.status(cu).get("state") not in (None, "error"):
            self.b.say(f"Video mới của \"{x['ten']}\" chưa tự đăng, vì sản phẩm này đã có một video đăng hoặc hẹn đăng trên TikTok {t.conf['name']}. Muốn đăng bản mới thì bấm Đăng TikTok ngay trong app.")
            return
        try:
            self.b.post_tiktok(vid)
        except tiktok_post.TikTokError as e:
            self.b.say(f"Chưa đăng được video bán hàng lên TikTok: {e}")
            return
        if x:
            with self.khoa:
                x["da_dang"] = vid
                self.luu(i)

    def sau(self, job: dict, vid: str, note: str = "", log: str = ""):
        """Video xong (note trống) hoặc dừng: ghi lên thẻ sản phẩm. Trả về câu để nhắn."""
        i = job["ban_hang"]
        with self.khoa:
            x = self.sp.get(i)
            if note and (m := re.findall(r"^LOI (.+)$", log, re.M)):
                note = f"Video chưa làm được: {m[-1].strip()[:200]}. Lời và ảnh vẫn còn, bạn bấm Làm video để thử lại nhé."
            if x:
                x["note"] = note
                if not note:
                    x["cat"] = DA_GUI in log   # chưa gửi được vào Telegram thì ở lại danh sách
                    if not x["cat"]:
                        x["note"] = "Video làm xong nhưng chưa gửi được vào Telegram, bạn tải ở mục Video nhé."
                    x["vid"], x["lam_xong"] = vid, self.dau({"giong": x["giong"] if x["giong"] == "auto" and self.giong(x) == job["viec"]["giong"] else job["viec"]["giong"], "dong": job["viec"]["dong"]})
                self.luu(i)
        return note
