"""Lịch tự động của mục Bán hàng: mỗi ngày tự chọn sản phẩm trong danh sách chờ, viết lời, làm video, hẹn đăng kèm giỏ.

Mỗi giờ đăng là một "khe": lam (tạo thẻ) -> viet -> video -> gui (CreatOK giữ lịch) -> xong | xem (chờ người dùng) | loi.
Hai công tắc riêng, mặc định đều tắt: tu_lam (tự làm video) và tu_dang (tự đăng, người dùng không xem trước).
"""
import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import ban_hang
import creatok
from tiktok_post import VN, TikTokError, when

GIO = {1: ["19:00"], 2: ["11:30", "19:30"], 3: ["11:30", "17:30", "20:30"], 4: ["07:00", "11:30", "17:30", "20:30"], 5: ["07:00", "11:30", "16:00", "19:00", "21:30"]}
LAM_TRUOC = 150 * 60         # bắt đầu làm trước giờ đăng chừng này
SAT = 25 * 60                # còn ít hơn thì không kịp làm, bỏ khe đó
CACH = 90 * 60               # hai giờ đăng cách nhau ít nhất chừng này
NGHI = 3 * 86400             # một sản phẩm không quay lại trước chừng này
BAO_CAO = "22:45"
GIU_THE = 100                # thẻ máy tự tạo đã xong còn giữ
GIU_KHE = 14 * 86400
XONG = ("xong", "xem", "loi")
LAM = ("sua", "lam", "viet", "video")
TOI_DA = 5                   # số video nhiều nhất một ngày
LENH_CACH, LENH_SOM = 3600, 45 * 60   # video theo lệnh: cách nhau, và sớm nhất sau lúc ra lệnh
LENH_TRE = 6 * 3600
SAYDI = {k: v for k, v in ban_hang.KY_TU.items()}


def luc(ngay: datetime, gio: str) -> int:
    h, m = map(int, gio.split(":"))
    return int(ngay.replace(hour=h, minute=m, second=0, microsecond=0).timestamp())


class Lich:
    def __init__(self, bot, data: Path, read, write):
        self.b, self.file, self.write = bot, data / "ban_hang_lich.json", write
        self.d = {"lam": False, "dang": False, "gio": list(GIO[2]), "sp": {}, "khe": {}, "nhac": "", "bao": "", "cu": {}, "lenh": {}, "vid_bo": {}, **read(self.file, {})}
        self.cv = threading.Condition(threading.RLock())
        for k in self.d["khe"].values():     # bot tắt giữa lúc đang nhận lệnh sửa
            if k["buoc"] == "sua":
                k.update(buoc="xem", loi="chưa sửa được")

    def luu(self):
        with self.cv:
            self.write(self.file, self.d)

    # - trang
    def xem(self) -> dict:
        d, gio = self.d, time.time()
        with self.cv:
            tat, bi_bo = list(d["khe"].values()), self.bi_bo()
        khe = [{"at": k["at"], "buoc": k["buoc"], "ten": k.get("ten", ""), "the": k.get("the", ""), "vid": k.get("vid", ""), "loi": k.get("loi", ""),
                "bo": k.get("vid") in bi_bo or k["buoc"] == "loi" and bool(k.get("bo") or not k.get("vid"))}
               for k in sorted(tat, key=lambda k: -k["at"]) if k["at"] > gio - 7 * 86400][:60]
        return {"lam": d["lam"], "dang": d["dang"], "gio": d["gio"], "so": len(d["gio"]), "sp": {i: {"luc": int(x.get("luc", 0)), "tin": x.get("tin", "")} for i, x in d["sp"].items()},
                "khe": khe, "saydi": SAYDI["40"], "mac_dinh": {str(k): v for k, v in GIO.items()}}

    def bi_bo(self) -> set:
        """Mã các video đã làm xong mà chủ kênh bỏ."""
        with self.cv:
            return {*self.d["vid_bo"], *(k["vid"] for k in self.d["khe"].values() if k.get("vid") and k.get("bo") and k["buoc"] == "loi")}

    def xep(self, vid: str, bo: bool):
        """Chuyển một video đã làm xong sang thư mục Video bỏ, hoặc lấy lại. Bỏ thì bỏ luôn hẹn đăng kèm giỏ. Không xoá file."""
        with self.cv:
            ds = [k for k in self.d["khe"].values() if vid in (k.get("vid"), k.get("vid_cu"))]
            if any(k["buoc"] in LAM for k in ds):
                raise creatok.CreatOKLoi("Video này đang được làm lại, chờ xong rồi chuyển nhé.")
        if bo:
            state = self.b.creatok.status(vid).get("state")
            if state == "done":
                raise creatok.CreatOKLoi("Video này đã đăng lên TikTok rồi.")
            if state in creatok.CHO_DANG:
                self.b.creatok.cancel(vid)
        with self.cv:
            self.d["vid_bo"].pop(vid, None)
            if bo:
                self.d["vid_bo"][vid] = int(time.time())
            for k in ds:
                if bo:
                    k.update(buoc="xem", loi="bạn đã bỏ", bo=True)
                elif k["buoc"] in ("xem", "loi"):
                    k.update(buoc="xem", loi="")
                    k.pop("bo", None)
            self.luu()

    def quen(self, vid: str):
        """File video vừa bị xoá khỏi máy."""
        with self.cv:
            if self.d["vid_bo"].pop(vid, None):
                self.luu()

    def da_lam(self) -> dict:
        """{mã sản phẩm: lần làm gần nhất}."""
        return {**{i: x["luc"] for i, x in self.d["sp"].items() if x.get("luc")}, **self.d["cu"]}

    def ghi_mo_ta(self, pid: str, tin: str):
        with self.cv:
            self.d["sp"].setdefault(pid, {"luc": 0, "tin": ""})["tin"] = tin.strip()[:ban_hang.TIN_MAX]
            self.luu()

    def them(self, lenh: str, ds: list, dang: bool = True, mai: bool = False) -> dict:
        """Xếp video theo lệnh trong chat. ds: [(mã sản phẩm, ý chuyện, giờ xin, chủ kênh chỉ đích danh)]. Giờ trống thì chọn khung đông người xem."""
        ck, gio, ra = self.b.creatok, time.time(), []
        if not ck.connected:
            raise creatok.CreatOKLoi("chưa nối CreatOK. Bạn mở app, mục Bán hàng, bấm Kết nối CreatOK nhé")
        nay = datetime.fromtimestamp(gio, VN) + timedelta(days=bool(mai))
        dau = luc(nay, "00:00")
        with self.cv:
            co = [k["at"] for k in self.d["khe"].values() if not k.get("bo") and k["buoc"] != "loi"]
            con = TOI_DA - sum(dau <= t < dau + 86400 for t in co)
            hop = lambda t: gio + LENH_SOM <= t < dau + 86400 and all(abs(t - c) >= LENH_CACH for c in co)  # noqa: E731
            dep = [luc(nay, g) for g in [*self.b.tro_ly.d["gio_tot"], *GIO[min(len(ds), 5)], *GIO[5]]]
            sat = [t for t in range(int(max(gio + LENH_SOM, dau + (6 * 3600 if mai else 0))) // 300 * 300 + 300, dau + 23 * 3600 + 1800, 900)]
            for pid, y, xin, dich in ds:
                if len(ra) >= con:
                    break
                try:
                    ung = [luc(nay, datetime.strptime(xin, "%H:%M").strftime("%H:%M"))]
                except ValueError:
                    ung = []
                at = next((t for t in ([*sat] if xin == "ngay" else [*ung, *dep, *sat]) if hop(t)), None)
                if at is None:
                    break
                co.append(at)
                k = {"at": at, "buoc": "lam", "thu": 0, "lenh": lenh, "dang": dang, "pid": pid, "ten": ck.san_pham(pid)["ten"][:80], "y": y, **({"ngay": True} if xin == "ngay" else {}), **({"dich": True} if dich else {})}
                self.d["khe"][f"{lenh}-{len(ra)}"] = k
                ra.append(k)
            if ra:
                self.d["lenh"][lenh] = gio
            self.luu()
            self.cv.notify_all()
        return {"khe": sorted(ra, key=lambda k: k["at"]), "bo": len(ds) - len(ra)}

    def rut(self, k: dict):
        """Lấy một video đã xong về để sửa hoặc đổi giờ: bỏ hẹn đăng nếu đang hẹn."""
        with self.cv:
            cu = k["buoc"]
            if cu == "xong":
                raise creatok.CreatOKLoi("video này đã đăng lên TikTok rồi nên không đổi được nữa")
            if cu in LAM or not k.get("vid") or not k.get("the"):
                raise creatok.CreatOKLoi("video này chưa dựng xong, chờ xong rồi sửa nhé" if cu in LAM else "video này bị dừng trước khi dựng xong, làm video mới thì hơn")
            k["buoc"] = "sua"
        try:
            if self.b.creatok.status(k["vid"]).get("state") in creatok.CHO_DANG:
                self.b.creatok.cancel(k["vid"])
        except TikTokError:
            k["buoc"] = cu
            raise

    def sua(self, k: dict, yc: str, hinh: bool, lenh: str):
        """Sửa lời hoặc hình của video chưa đăng rồi dựng lại, giữ giờ đăng cũ nếu còn kịp."""
        bh = self.b.ban_hang
        if not yc:
            raise creatok.CreatOKLoi("bạn nói rõ muốn sửa gì nhé")
        hen = k["buoc"] == "gui"
        if k.get("the"):
            bh.ranh(k["the"])                # máy đang bận với thẻ này thì báo ngay, khoan bỏ hẹn đăng
        self.rut(k)
        try:
            with bh.khoa:
                bh.ranh(k["the"])
                (bh.hinh if hinh else bh.sua)({"id": k["the"], "yeu_cau": yc})
        except ban_hang.LoiBanHang:
            k.update(buoc="xem", loi="chưa sửa được" + (", đã bỏ hẹn đăng" if hen else ""))
            self.luu()
            raise
        with self.cv:
            k.pop("bo", None)
            k.update(vid_cu=k["vid"], dich=True, thu=0, cho=0, loi="", lenh=lenh, dang=k["dang"] if "dang" in k else self.d["dang"], buoc="video" if hinh else "viet")
            k["sua"] = not hinh
            self.d["lenh"][lenh] = time.time()
            self.luu()
            self.cv.notify_all()

    def dang(self, k: dict, gio: str, mai: bool) -> str:
        """Chủ kênh bảo đăng ngay hoặc đổi giờ đăng một video."""
        nay, ck = time.time(), self.b.creatok
        at = 0
        if gio != "ngay":
            try:
                at = luc(datetime.fromtimestamp(nay, VN) + timedelta(days=mai), datetime.strptime(gio, "%H:%M").strftime("%H:%M"))
            except ValueError:
                raise creatok.CreatOKLoi("giờ đăng chưa rõ") from None
            if at < nay + 20 * 60:
                raise creatok.CreatOKLoi("giờ đó đã qua hoặc sát quá, cần sau lúc này ít nhất 20 phút")
            with self.cv:
                if any(q is not k and not q.get("bo") and q["buoc"] != "loi" and abs(q["at"] - at) < LENH_CACH for q in self.d["khe"].values()):
                    raise creatok.CreatOKLoi("giờ đó sát video khác quá, cần cách nhau ít nhất 1 tiếng")
        if not ck.connected:
            raise creatok.CreatOKLoi("CreatOK đang mất kết nối")
        luc_nao = f"lúc {when(at)}" if at else "ngay"
        if k["buoc"] in LAM:
            k.update(dang=True, **({"at": at, "ngay": False} if at else {"ngay": True}))
            self.luu()
            return (f"Video làm xong sẽ đăng {luc_nao}" if ck.conf["thu"] else "Video kèm giỏ đầu tiên, làm xong bạn xem rồi bảo đăng nhé") + f": {k.get('ten', 'Video')[:45]}"
        info = self.b.doc_video(k.get("vid"))
        if not info:
            raise creatok.CreatOKLoi("video này không còn trong máy")
        self.rut(k)
        try:
            ck.add(k["vid"], info, k["pid"], at=at)
        except TikTokError:
            k["buoc"] = "xem"
            self.luu()
            raise
        k.pop("bo", None)
        self.d["vid_bo"].pop(k["vid"], None)
        k.update(at=at or int(nay), loi="", buoc="gui", dang=True)     # sửa lại thì giữ ý muốn đăng
        self.luu()
        return f"Đăng {luc_nao}: {k.get('ten', 'Video')[:45]}"

    def dung(self, la) -> int:
        """Dừng các video đang làm, bỏ hẹn các video chờ đăng. la(khe): có phải cái cần dừng không."""
        with self.cv:
            ds, n = [k for k in self.d["khe"].values() if la(k) and k["buoc"] in (*LAM, "gui")], 0
        for k in ds:
            if k["buoc"] == "gui":
                try:
                    self.b.creatok.cancel(k["vid"])
                except TikTokError:
                    continue                      # đang đăng hoặc đã đăng
            k.update(buoc="loi", loi="bạn đã dừng", bo=True)
            n += 1
        self.luu()
        return n

    def lam(self, q: dict):
        """Thao tác từ trang."""
        what, ck = q.get("action"), self.b.creatok
        with self.cv:
            d = self.d
            if what == "gio":
                gio = q.get("gio")
                if not isinstance(gio, list) or not 1 <= len(gio) <= 5:
                    raise creatok.CreatOKLoi("Mỗi ngày chọn từ 1 đến 5 video nhé.")
                try:
                    gio = sorted({datetime.strptime(str(g), "%H:%M").strftime("%H:%M") for g in gio})
                except ValueError:
                    raise creatok.CreatOKLoi("Giờ chưa đúng, bạn chọn lại nhé.") from None
                phut = [int(g[:2]) * 60 + int(g[3:]) for g in gio]
                if any((b - a) * 60 < CACH for a, b in zip(phut, [*phut[1:], phut[0] + 1440])) and len(gio) > 1 or len(gio) != len(q["gio"]):
                    raise creatok.CreatOKLoi("Hai giờ đăng cần cách nhau ít nhất 1 tiếng rưỡi, để máy kịp làm và TikTok không coi là đăng dồn.")
                d["gio"] = gio
            elif what == "bat":
                bat, k = q.get("bat") is True, q.get("k")
                if k not in ("lam", "dang"):
                    raise creatok.CreatOKLoi("Thao tác không đúng.")
                if bat and not ck.connected:
                    raise creatok.CreatOKLoi("Bạn kết nối CreatOK trước nhé.")
                if bat and k == "lam" and not d["sp"]:
                    raise creatok.CreatOKLoi("Danh sách chờ đang trống. Bạn chọn vài sản phẩm trước nhé.")
                if bat and k == "dang" and not ck.conf["thu"]:
                    raise creatok.CreatOKLoi("Bạn đăng thử 1 video kèm giỏ trước, thấy lên đúng rồi hãy bật tự đăng nhé.")
                d[k] = bat
            elif what == "chon":                        # thay cả danh sách chờ bằng các mã vừa tích
                ds = q.get("ds")
                if not isinstance(ds, list):
                    raise creatok.CreatOKLoi("Thao tác không đúng.")
                co = {x["id"] for x in ck.conf["sp"]}
                moi = [i for i in dict.fromkeys(map(str, ds)) if i in co or i in d["sp"]]
                d["sp"] = {i: d["sp"].get(i, {"luc": 0, "tin": ""}) for i in moi}
                if not moi:
                    d["lam"] = False
            elif what == "tin":
                x = d["sp"].get(str(q.get("id")))
                if not x:
                    raise creatok.CreatOKLoi("Sản phẩm này không có trong danh sách chờ.")
                x["tin"] = str(q.get("tin") or "").strip()[:ban_hang.TIN_MAX]
            elif what == "bo_khe":                      # bỏ một video sắp làm hoặc đang làm
                k = next((k for k in d["khe"].values() if k["at"] == q.get("at") and k["buoc"] in ("lam", "viet", "video")), None)
                if not k:
                    raise creatok.CreatOKLoi("Video này đã làm xong hoặc đã bỏ rồi.")
                k.update(buoc="loi", loi="bạn đã bỏ", bo=True)
            else:
                raise creatok.CreatOKLoi("Thao tác không đúng.")
            self.luu()
            self.cv.notify_all()

    # - chạy
    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                self.nhip()
            except Exception as e:
                print("Lỗi lịch bán hàng:", type(e).__name__, e, flush=True)
            with self.cv:
                self.cv.wait(20 if any(k["buoc"] not in XONG for k in self.d["khe"].values()) else 60)

    def nhip(self, gio: float | None = None):
        """Một nhịp: mở khe tới giờ, đẩy từng khe thêm một bước, báo cáo cuối ngày."""
        gio = gio or time.time()
        nay = datetime.fromtimestamp(gio, VN)
        with self.cv:
            for m in [m for m, k in self.d["khe"].items() if k["at"] < gio - GIU_KHE and k["buoc"] in XONG]:
                del self.d["khe"][m]
            if self.d["lam"]:
                for ngay in (nay, nay + timedelta(days=1)):
                    for g in self.d["gio"]:
                        at, ma = luc(ngay, g), f"{ngay:%Y-%m-%d} {g}"
                        if SAT <= at - gio <= LAM_TRUOC and ma not in self.d["khe"] and not any(abs(k["at"] - at) < CACH and not k.get("bo") for k in self.d["khe"].values()):
                            self.d["khe"][ma] = {"at": at, "buoc": "lam", "thu": 0}
                            self.luu()
            dang = [(m, k) for m, k in sorted(self.d["khe"].items()) if k["buoc"] not in XONG]
        viet = any(k["buoc"] == "viet" or k["buoc"] == "lam" and k.get("the") for _, k in dang)
        for _, k in sorted(dang, key=lambda q: q[1]["at"]):
            if k["buoc"] == "lam" and not k.get("the"):       # viết lời từng cái một cho máy khỏi hết RAM
                if viet:
                    continue
                viet = True
            cu = json.dumps(k, sort_keys=True)
            try:
                buoc = {"sua": lambda *_: None, "lam": self.b_lam, "viet": self.b_viet, "video": self.b_video, "gui": self.b_gui}[k["buoc"]]
                buoc(k, gio)
            except (ban_hang.LoiBanHang, TikTokError) as e:
                self.hong(k, str(e))
            except Exception as e:
                print("Lỗi một video tự động:", type(e).__name__, e, flush=True)
                self.hong(k, f"máy gặp lỗi {type(e).__name__}")
            if json.dumps(k, sort_keys=True) != cu:
                self.luu()
        self.tong_ket()
        if not any(k["buoc"] in LAM for _, k in dang):
            self.b.creatok.doc_so_sp()
        self.bao_cao(nay)
        self.don()

    def hong(self, k: dict, vi: str):
        """Khe này không làm được: thử sản phẩm khác một lần, vẫn không được thì dừng và nói cho người dùng biết."""
        if k.get("bo"):
            return                               # người dùng vừa dừng nó
        vi = vi.strip().replace(" Bạn bấm lại nhé.", "").replace("Chưa làm được: ", "").rstrip(".")
        if k["buoc"] in LAM and not k.get("dich") and not k.get("doi"):
            print("Đổi sản phẩm cho một video tự động:", vi[:200], flush=True)
            k.update(buoc="lam", thu=0, doi=True, tranh=k.get("pid", ""), vi=vi[:200])
            for q in ("the", "pid", "ten", "y", "vid", "cho"):
                k.pop(q, None)
            return
        k.update(buoc="loi", loi=vi[:300])
        if k.get("lenh"):
            return                               # lệnh trong chat thì báo chung một lần, xem tong_ket
        self.b.say(f"Video tự động cho giờ {when(k['at'])}" + (f" (\"{k['ten']}\")" if k.get("ten") else "") + f" bị dừng: {vi}.")

    def chon_sp(self, k: dict, gio: float) -> tuple:
        """(mã, ý chuyện). AI chọn trong các sản phẩm đã nghỉ đủ ngày và còn hàng; AI bận thì lấy cái lâu chưa làm nhất."""
        ck, cu = self.b.creatok, self.da_lam()
        so, dang = ck.conf.get("so_sp", {}), {q.get("pid") for q in self.d["khe"].values() if q["buoc"] not in XONG} | {k.get("tranh")}
        kho = [x["id"] for x in ck.conf["sp"]] if k.get("lenh") else list(self.d["sp"])
        ds = [(cu.get(i, 0), -(so.get(i, {}).get("ban") or 0), i) for i in kho if i not in dang and ck.san_pham(i) and not creatok.do_uong_bo(ck.san_pham(i)["ten"]) and gio - cu.get(i, 0) > NGHI and so.get(i, {}).get("con") is not False]
        if not ds:
            return "", ""
        pid, y = self.b.tro_ly.chon_sp([i for _, _, i in ds])
        return (pid, y) if pid else (min(ds)[2], "")

    def b_lam(self, k: dict, gio: float):
        bh, ck = self.b.ban_hang, self.b.creatok
        if k.get("the"):                                 # thẻ mới lập, đang đọc link hoặc tách nền
            x = bh.lay(k["the"])
            if x.get("ban") or any(a.get("ban") for a in x["anh"]):
                return
            with bh.khoa:
                self.du_tin(k, x)
                bh.viet({"id": k["the"]})
            k["buoc"] = "viet"
            return
        pid, y = (k["pid"], k.get("y", "")) if k.get("pid") else self.chon_sp(k, gio)
        if not pid:
            ngay = f"{datetime.fromtimestamp(gio, VN):%Y-%m-%d}"
            k.update(buoc="loi", loi="hết sản phẩm mới để làm", bo=True)
            if self.d["nhac"] != ngay:
                self.d["nhac"] = ngay
                self.b.say("Danh sách chờ hết sản phẩm để làm video mới, vì cái nào cũng vừa làm trong 3 ngày qua. Bạn mở app, mục Bán hàng, tích thêm sản phẩm nhé.")
            return
        if not ck.san_pham(pid):
            raise creatok.CreatOKLoi("sản phẩm không còn trong gian hàng")
        ten = ck.ten_sp(pid)
        if not ten:
            raise creatok.CreatOKLoi("CreatOK không cho biết tên sản phẩm này, nên máy không dám viết lời")
        k.update(pid=pid, y=y, ten=ten[:80])
        the = self.the(pid)
        with bh.khoa:
            bh.lay(the)["dan"] = self.b.tro_ly.dan(y)
            bh.luu(the)
        k["the"] = the

    def the(self, pid: str) -> str:
        """Thẻ mới cho lần này. Người dùng đã có thẻ gắn sản phẩm đó thì lấy ảnh và thông tin của thẻ ấy."""
        bh, ck = self.b.ban_hang, self.b.creatok
        with bh.khoa:
            co = [(not x.get("tu_dong"), x["luc"], i) for i, x in bh.sp.items() if x.get("sp_tiktok") == pid and x["anh"] and len(x["thong_tin"]) >= 10 and not x.get("ban")]
            if co:
                i = bh.nhan_ban(max(co)[2])
                bh.sp[i].update(tu_dong=True, luc=time.time())
                tin = self.d["sp"].get(pid, {}).get("tin")
                if tin and max(co)[0] is False:
                    bh.sp[i]["thong_tin"] = tin
                bh.luu(i)
                return i
        sp = ck.san_pham(pid)
        try:
            anh = ck.anh_sp(pid)
        except FileNotFoundError:
            raise creatok.CreatOKLoi("máy không lấy được ảnh sản phẩm từ CreatOK") from None
        tin = self.d["sp"].get(pid, {}).get("tin") or ""
        return bh.tu_gian_hang(pid, sp["ten"], tin, anh, "" if tin else ck.link_sp(pid))

    @staticmethod
    def du_tin(k: dict, x: dict):
        """Trang sản phẩm không đọc được thì chỉ dùng tên đầy đủ trên shop, AI không được nói gì hơn."""
        ten = k.get("ten") or x["ten"]
        if x["ten"] in ban_hang.TEN_TAM:
            x["ten"] = ten[:ban_hang.TEN_MAX]
        if len(x["thong_tin"]) < 10:
            x["thong_tin"] = f"Tên đầy đủ trên shop: {ten}. Shop không đưa thêm thông tin nào khác."
        x["note"] = ""

    def b_viet(self, k: dict, gio: float):
        bh = self.b.ban_hang
        x = bh.lay(k["the"])
        if x.get("ban"):
            return
        if k.pop("sua", False) and x.get("note"):
            return self.hong(k, f"{x['note']} Bản cũ vẫn ở mục Video")
        if not x["dong"]:
            if k["thu"] >= 1:
                return self.hong(k, x.get("note") or "AI chưa viết được lời")
            k["thu"] += 1
            bh.viet({"id": k["the"]})
            return
        with bh.khoa:
            bh.video({"id": k["the"]})
        k.update(buoc="video", thu=0)
        with self.cv:                                    # chỉ tính là đã dùng khi lời đã viết xong
            self.d["cu"][k["pid"]] = gio
            if k["pid"] in self.d["sp"]:
                self.d["sp"][k["pid"]]["luc"] = gio

    def b_video(self, k: dict, gio: float):
        bh, ck = self.b.ban_hang, self.b.creatok
        x = bh.lay(k["the"])
        if bh.dang_lam(k["the"]):
            return
        if k.get("vid_cu") and x.get("vid") == k["vid_cu"]:       # dựng lại mà chưa có bản mới
            k["cho"] = k.get("cho", 0) + 1
            return self.hong(k, f"{x.get('note') or 'chưa dựng lại được'} Bản cũ vẫn ở mục Video") if x.get("note") or k["cho"] > 5 else None
        if not x.get("vid"):
            if k["thu"] >= 1:
                return self.hong(k, x.get("note") or "video chưa làm được")
            k["thu"] += 1
            bh.video({"id": k["the"]})
            return
        info = self.b.doc_video(x["vid"])
        if not info:                                     # file thông tin ghi sau thẻ vài giây tới vài phút
            k["cho"] = k.get("cho", 0) + 1
            return self.hong(k, "video làm xong nhưng không còn trong máy") if k["cho"] > 45 else None
        if "post" not in info and k.get("cho_bai", 0) < 15:      # video vừa xong, AI còn đang viết mô tả và hashtag
            k["cho_bai"] = k.get("cho_bai", 0) + 1
            return
        k.pop("cho_bai", None)
        k["vid"] = x["vid"]
        k.pop("vid_cu", None)
        dang, tre = k["dang"] if "dang" in k else self.d["dang"], LENH_TRE if k.get("lenh") else creatok.TRE
        giu = "" if not dang else "đây là video kèm giỏ đầu tiên nên cần bạn xem trước" if not ck.conf["thu"] else "chưa biết tên sản phẩm" if not (ten := ck.ten_sp(k["pid"])) else "đây là thực phẩm chức năng hoặc thuốc, luật quảng cáo chặt hơn" if creatok.do_uong_bo(ten) else ""
        if not dang or giu or gio > k["at"] + tre or not ck.connected or ck.conf.get("chan"):
            k["buoc"] = "xem"
            if k.get("lenh"):
                k["loi"] = "" if not dang else giu or ck.conf.get("chan") or ("xong trễ quá" if ck.connected else "CreatOK mất kết nối")
                return
            vi = "" if not dang else f" Máy không tự đăng vì {giu}." if giu else " " + ck.conf["chan"] + "." if ck.conf.get("chan") else " Video xong trễ quá giờ nên máy không tự đăng." if ck.connected else " CreatOK đang mất kết nối nên máy không tự đăng."
            self.b.say(f"Video \"{info.get('title') or x['ten']}\" đã xong, chờ bạn xem.{vi} Ưng thì mở app, mục Video, bấm đăng kèm giỏ.")
            return
        at = k["at"]
        if k.get("ngay") or at < gio + 120:              # đăng ngay khi xong, nhưng không dồn sát bài trước
            truoc = max((p.get("at") or p.get("luc", 0) for p in ck.posts.values() if p["state"] != "error" and (p.get("at") or 0) < gio + 1800), default=0)
            at = int(truoc + 1800) if truoc + 1800 > gio + 120 else 0
        ck.add(x["vid"], info, k["pid"], at=at, im=bool(k.get("lenh")))
        k["at"] = at or int(gio)
        k["buoc"] = "gui"

    def b_gui(self, k: dict, gio: float):
        p = self.b.creatok.status(k["vid"])
        if not p:
            k.update(buoc="xem", loi="bạn đã bỏ hẹn đăng")
        elif p["state"] == "done":
            k["buoc"] = "xong"
        elif p["state"] == "error":                      # creatok.py đã nhắn lý do rồi
            k.update(buoc="loi", loi=p.get("error", ""))

    def tong_ket(self):
        """Mọi video của một lệnh đã làm xong: nhắn một tin gọn."""
        for m in list(self.d["lenh"]):
            ds = sorted((k for k in self.d["khe"].values() if k.get("lenh") == m), key=lambda k: k["at"])
            if any(k["buoc"] in LAM for k in ds):
                continue
            with self.cv:
                del self.d["lenh"][m]
                self.luu()
            ds = [k for k in ds if not k.get("bo")]
            if not ds:
                continue
            ten, duoc = lambda k: k.get("ten", "Video")[:45], [k for k in ds if k.get("vid")]  # noqa: E731
            dong = [f"Làm xong {len(duoc)}/{len(ds)} video."]
            dong += [(f"Tự đăng lúc {when(k['at'])}: " if k["buoc"] == "gui" else "Đã đăng: ") + ten(k) for k in duoc if k["buoc"] in ("gui", "xong")]
            if xem := [k for k in duoc if k["buoc"] == "xem"]:
                vi = next((k["loi"] for k in xem if k.get("loi")), "")
                dong.append(f"Chưa đăng {len(xem)} video" + (f" vì {vi}" if vi else "") + ". Bạn xem trong app, mục Video, ưng thì bảo mình đăng.")
            dong += [f"Hỏng: {ten(k)} ({k.get('loi')})" for k in ds if k["buoc"] == "loi"]
            self.b.tro_ly.noi("\n".join(dong))

    # - báo cáo, dọn
    def bao_cao(self, nay: datetime):
        ngay = f"{nay:%Y-%m-%d}"
        if self.d["bao"] == ngay or f"{nay:%H:%M}" < BAO_CAO:
            return
        dau = luc(nay, "00:00")
        ck, trong = self.b.creatok, lambda t: dau <= t < dau + 86400
        khe = [k for k in self.d["khe"].values() if trong(k["at"]) and not k.get("bo")]
        bai = [p for p in list(ck.posts.values()) if trong(p.get("at") or p.get("luc", 0))]
        self.d["bao"] = ngay
        self.luu()
        if not khe and not bai:
            return
        dang, hong = [p for p in bai if p["state"] == "done"], [k for k in khe if k["buoc"] == "loi"]
        cho = [p for p in bai if p["state"] in creatok.CHO_DANG]
        dong = [f"Báo cáo bán hàng ngày {nay:%d/%m}", f"Video máy tự làm: {sum(bool(k.get('vid')) for k in khe)} trên {len(khe)}", f"Đã đăng kèm giỏ: {len(dang)}"]
        dong += [f"  {p['title']}" + (" (chưa rõ kết quả)" if p.get("unsure") else "") + (f"\n  {p['url']}" if p.get("url") else "") for p in dang]
        if cho:
            dong.append(f"Còn chờ đăng: {len(cho)}")
        if n := sum(k["buoc"] == "xem" for k in khe):
            dong.append(f"Chờ bạn xem: {n}")
        loi = [f"  {(k.get('ten') or 'Video')[:50]}: {k.get('loi') or 'không rõ'}" for k in hong]
        loi += [f"  {p['title']}: {p.get('error')}" for p in bai if p["state"] == "error" and not any(k.get("vid") and ck.posts.get(k["vid"]) is p for k in hong)]
        if loi:
            dong += [f"Bị lỗi: {len(loi)}", *loi]
        cu = self.da_lam()
        con = sum(1 for i in self.d["sp"] if nay.timestamp() - cu.get(i, 0) > NGHI)
        if xem := [(x["do"][-1]["xem"], x["ten"][:40]) for x in self.b.tro_ly.d["so"].values() if x["do"] and nay.timestamp() - x["luc"] < 7 * 86400]:
            dong.append(f"Xem nhiều nhất 7 ngày: {max(xem)[1]} ({max(xem)[0]} lượt)")
        if self.d["lam"] and con < 2 * len(self.d["gio"]):
            dong.append(f"Danh sách mỗi ngày chỉ còn {con} sản phẩm, bạn nên tích thêm.")
        self.b.tro_ly.noi("\n".join(dong))

    def don(self):
        """Xoá bớt thẻ cũ máy tự tạo, video và thẻ của người dùng giữ nguyên."""
        bh = self.b.ban_hang
        dung = {k.get("the") for k in self.d["khe"].values() if k["buoc"] not in ("xong", "loi")}
        with bh.khoa:
            cu = sorted((x["luc"], i) for i, x in bh.sp.items() if x.get("tu_dong") and i not in dung and not x.get("ban") and not bh.dang_lam(i))
            for _, i in cu[:-GIU_THE]:
                bh.xoa({"id": i})
