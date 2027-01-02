"""Kiểu "Truyện hài" của mục Bán hàng: mỗi cảnh là một màn diễn có vai, có bối cảnh, có góc máy; sản phẩm mọc tay chân tham gia chuyện.

AI chỉ chọn vai, bối cảnh và tên màn diễn cho từng đoạn lời (JSON). Chỗ đứng, chuyển động, góc máy, tiếng động do file này lo,
nên AI chọn thiếu thì cảnh vẫn đầy đủ. Nét vẽ nằm trong ban_hang_truyen_ve.py; ban_hang_dung.py gọi vào đây khi plan["kieu"] == "truyen".
"""
import bisect
import hashlib
import os
import random
import re
from math import cos, exp, log, pi, sin

import ban_hang_bia as BIA
import ban_hang_boi_canh as BC
import ban_hang_cu_chi as CC
import ban_hang_dung as D
import ban_hang_hinh as B
import ban_hang_net_viet as NV
import ban_hang_truyen_ve as V
import ban_hang_vi as VI
import ban_hang_xe_sac as XS
from ban_hang_truyen_ve import O, bang, bip, chu, cl, e, em, f_, g, l, nay, no, p, r, tay

W, H, FPS = 1080, 1920, 25
NZ = 1.5                       # nền vẽ sẵn to hơn khung hình bấy nhiêu lần, để máy quay tới gần vẫn nét
MAU = {**{k: (v[1], v[2]) for k, v in B.MAU.items()}, "da": ("#f9bf9c", "#d9785f")}
SP = "san_pham"
LAM = {"": "đứng tại chỗ", "nhay": "nhảy tưng tưng", "chay_vao": "chạy từ ngoài vào", "roi_xuong": "rơi từ trên xuống", "hien_ra": "bật ra", "bo_chay": "hoảng hốt chạy ra ngoài", "rung": "run cầm cập", "nga": "ngã lăn ra", "bay": "bay lơ lửng", "di_lai": "đi đi lại lại", "lac": "lắc lư"}
CHO = {"mat": (0, 0), "mui": (0, 50), "mieng": (0, 96), "da_mat": (48, 62), "mat_nhin": (62, 0), "toc": (0, -180), "tai": (152, 26), "tran": (330, -330), "san": (330, 850), "nach": (150, 340), "bung": (0, 470), "co": (0, 200), "tay": (246, 610), "chan": (86, 860), "ao": (-90, 420), "lung": (0, 400), "dien_thoai": (0, 450)}
DANG_VAT = {"hoan_ho": "gio_tay", "om_dau": "lam_xau", "om_ma": "lam_xau", "gio_len": "gio_tay", "thich": "chi", "nhun_vai": "chan", "cam": "", "chi_xuong": "chi", "nghi": "chong_nanh"}

CHI_TIET_SAC = ("chip", "led", "day", "dau")   # soi dây sạc: hình trong kính lúp là hình vẽ
CHI_TIET = {"co": (.5, .1), "tui": (.3, .53), "khoa": (.5, .42), "tay": (.1, .62), "lot": (.52, .34), "gau": (.5, .84), "nap": (.5, .15), "nhan": (.5, .55)}   # chỗ trên ảnh sản phẩm, phần ngang và phần dọc
MAN = {   # tên: (cần mấy vai trong "ai", lời giải thích cho AI)
    "dien": (1, "1 đến 3 vai đứng cạnh nhau diễn, mỗi vai có dang, lam, mood riêng. Dùng khi không màn nào khác hợp hơn"),
    "giat_minh": (1, "vai 1 đang bình thường, đọc tới luc thì máy quay giật tới gần mặt, đổi sang mood2; vai 2 (nếu có) bật ra bên cạnh. Hợp câu mở đầu"),
    "soi_vao": (1, "phóng thật sâu vào một chỗ (cho) trên vai 1 rồi chui vào trong, cảnh sau sẽ là thế giới bên trong"),
    "lam_sai": (1, "người (vai 1) cầm đồ (vai 2) làm sai, tới luc hiện dấu X đỏ"),
    "lam_dung": (1, "người (vai 1) cầm đồ (vai 2) làm đúng, tới luc hiện dấu tích xanh"),
    "doi_thoai": (2, "hai vai nói với nhau, mỗi vai có thoai"),
    "nhan_tin": (1, "màn hình điện thoại gọi hình cho bạn: vai 1 hiện trong máy, thoai là tin nhắn"),
    "mo_canh": (0, "cảnh toàn: máy quay lướt từ bảng tên (bien) xuống bối cảnh, vai 1 (nếu có) đi vào"),
    "keo_toi": (1, "cả đàn vai 1 kéo từ xa tới, đông dần; tới luc thì dừng khựng. xe: true để cả đàn đi xe máy"),
    "chan_duong": (2, "vai 1 xông ra giữa đường chắn, cả đàn vai 2 kẹt phía trước la lối"),
    "phinh_to": (1, "tới luc vai 1 phình thành khổng lồ, đỏ rực; đàn vai 2 (nếu có) hoảng sợ"),
    "cang_lam_cang_te": (1, "hai ngón tay khổng lồ bóp vai 1 (tác động sai cách) làm nó càng dữ, tới luc hiện dấu X"),
    "am_muu": (1, "vai 1 xoa tay cười gian dưới ánh đèn, đồng bọn vai 2 đứng sau. Hợp câu nói mục đích của phản diện"),
    "vao_nha": (1, "vai 1 xách vali hí hửng dọn vào, tới luc đặt đồ xuống chống nạnh"),
    "cuu": (1, "SẢN PHẨM từ trên trời đáp xuống giữa cảnh lúc luc, vai 1 giật mình"),
    "dep_loan": (1, "SẢN PHẨM ra tay: vai 1 teo nhỏ và chạy mất từ lúc luc, đàn vai 2 (nếu có) tản ra trật tự"),
    "duoi_chay": (1, "SẢN PHẨM rượt vai 1 chạy ngang màn hình"),
    "thanh_thoi": (1, "các vai ngồi ghế uống trà đá, thảnh thơi sau khi yên chuyện. Hợp phần kết"),
    "khoe": (0, "SẢN PHẨM thật to giữa nền tia sáng, các bảng chữ bật ra từng ý"),
    "thanh_phan": (1, "SẢN PHẨM ở giữa, các vai là thành phần, mùi hương bay vòng quanh rồi chui vào"),
    "cam_dung": (1, "vai 1 (người) cầm sản phẩm trên tay giới thiệu hoặc đang dùng"),
    "can_canh": (0, "SẢN PHẨM bên cạnh một kính lúp soi to đúng một chi tiết (chi_tiet): túi, cổ, khoá, tay, lót, gấu, nắp, nhãn. Dùng khi câu nói về một phần của sản phẩm"),
    "nam_ngu": (1, "nhìn từ trên xuống giường: vai 1 (người) nằm, đầu gối lên vai 2 (cái gối, hoặc sản phẩm nếu nó là gối, nệm). mood dau, met, lo thì trằn trọc, chỗ đau (cho) đỏ lên; mood vui, cuoi thì ngủ ngon. BẮT BUỘC dùng khi câu nói về nằm, ngủ, trở mình"),
    "chay_xe": (1, "vai 1 lái xe máy trên đường, chạy về phía người xem; vai 2 (nếu có, người hay đồ vật hay san_pham) lái xe đuổi theo sau. BẮT BUỘC dùng khi câu nói về chạy xe, vặn ga, phóng xe"),
    "mo_cop": (1, "xe máy dựng bên đường, vai 1 (người) mở cốp, vai 2 (đồ vật) bật lên khỏi cốp. Dùng khi câu nói về cốp xe"),
    "ron_ren": (1, "1 đến 3 người nín thở, nhón chân đi ngang từng bước. Dùng khi câu nói ai đó rón rén, nhón chân, nín thở"),
    "cam_sac": (0, "điện thoại to giữa khung đang cắm dây sạc: phần sản phẩm thì pin lên đầy, các phần khác thì pin đứng im hoặc tắt nguồn. Dùng khi câu nói về pin điện thoại, cắm sạc"),
    "so_sanh": (2, "màn hình chia đôi: vai 1 bên trái (sai, đỏ), vai 2 bên phải (đúng, xanh); chu: hai cụm chữ của hai bên"),
    "bang_tin": (0, "bảng phấn ghi từng dòng trong chu (2 đến 4 dòng, có thật trong lời), vai 1 (nếu có) đứng chỉ"),
    "hoi": (1, "vai 1 (người) nhìn thẳng vào người xem và chìa tay mời, khung bình luận bật lên. Chỉ dùng cho câu hỏi người xem ngay trước câu giỏ hàng"),
    "gio_hang": (0, "câu mời xem giỏ hàng: sản phẩm trong giỏ, mũi tên chỉ góc dưới bên trái. Chỉ dùng ở câu nhắc giỏ hàng"),
}
CO_SP = {"cam_sac", "can_canh", "cuu", "dep_loan", "duoi_chay", "khoe", "thanh_phan", "cam_dung", "gio_hang"}


# --- làm sạch thứ AI viết ------------------------------------------------------------

def _t(x) -> str:
    """AI có khi trả danh sách hay số vào chỗ cần một chữ: coi như để trống."""
    return x if isinstance(x, str) else ""


def sach_vai(x, ve_ai=False) -> dict:
    """{mã vai: vai hợp lệ}, tối đa 8 vai."""
    out = {}
    for ma, v in (x.items() if isinstance(x, dict) else []):
        v = v if isinstance(v, dict) else {"loai": v}
        ma, loai = re.sub(r"\W", "", str(ma).lower())[:20], str(v.get("loai") or "")
        if not ma or ma == SP or len(out) >= 8:
            continue
        q = {"loai": loai}
        if loai in B.NGUOI or _t(v.get("kieu")) in B.NGUOI:
            q = {"loai": "nguoi", "kieu": loai if loai in B.NGUOI else v["kieu"]}
        elif loai == "nguoi":
            q["kieu"] = "nu"
        elif loai == "ve" and ve_ai and v.get("mo_ta"):
            q["mo_ta"] = str(v["mo_ta"])[:160]
        elif loai not in B.VAT or loai == "nu_cuoi":
            continue
        if q["loai"] == "nguoi" and v.get("nguoi_moi") is True:   # người dùng muốn vai này là người khác
            q["nguoi_moi"] = True
        if m := D._mau(v.get("mau")):
            q["mau"] = m
        if t := D.chu_sach(v.get("ten"), 18):
            q["ten"] = t.upper()
        if q["loai"] in B.VAT and (that := [x for x in VI.nhac_toi(str(v.get("ten") or "")) if x[0] in B.VAT]) and that[0][0] != q["loai"]:   # ghi tên "Chăn" mà chọn hình áo thun: vẽ đúng cái chăn
            q["loai"] = that[0][0]
        if do := [d for d in D._list(v.get("do")) if _t(d) in V.DO][:3]:
            q["do"] = do
        out[ma] = q
    return out


def sach_canh(x, vai: dict) -> dict:
    """Một cảnh hợp lệ; thiếu hay sai gì thì bỏ phần đó, hoặc trở về màn "dien"."""
    x = x if isinstance(x, dict) else {}
    out = {"man": x["man"] if _t(x.get("man")) in MAN else "dien", "nen": x["nen"] if _t(x.get("nen")) in V.NEN else ""}
    if _t(x.get("mau")) in MAU:
        out["mau"] = x["mau"]
    if t := D.chu_sach(x.get("bien"), 24):
        out["bien"] = t.upper()
    ai = []
    for q in D._list(x.get("ai"))[:5]:
        q = {"vai": q} if isinstance(q, str) else q if isinstance(q, dict) else {}
        ma = re.sub(r"\W", "", str(q.get("vai") or "").lower())[:20]
        if ma != SP and ma not in vai:
            continue
        v = {"vai": ma}
        for k, co in (("mood", B.MOODS), ("mood2", B.MOODS), ("dang", {**V.DANG, "gio_tay": 1, "chan": 1, "lam_xau": 1, "xoa_tay": 1, "gio_cao": 1}), ("lam", LAM)):
            if _t(q.get(k)) and q[k] in co:
                v[k] = q[k]
        if t := D.chu_sach(q.get("thoai"), 34):
            v["thoai"] = t
        for k in ("luc", "doi"):
            if q.get(k):
                v[k] = str(q[k])[:60]
        ai.append(v)
    out["ai"] = ai
    if out["man"] == "so_sanh":
        out["chu"] = [D.chu_sach(q, 22) for q in D._list(x.get("chu"))][:2]
    elif out["man"] == "bang_tin":
        out["chu"] = [t for q in D._list(x.get("chu")) if (t := D.chu_sach(q, 30))][:4]
        if len(out["chu"]) < 2:
            out["man"] = "dien"
    if _t(x.get("cho")) in CHO:
        out["cho"] = x["cho"]
    if x.get("luc"):
        out["luc"] = str(x["luc"])[:60]
    if x.get("vat_soi") in ("cua_gio", "may_lanh"):
        out["vat_soi"] = x["vat_soi"]
    if _t(x.get("chi_tiet")) in (*CHI_TIET, *CHI_TIET_SAC):
        out["chi_tiet"] = x["chi_tiet"]
    for k in ("xe", "tot", "tat", "do_xe"):
        if x.get(k) is True:
            out[k] = True
    out["bang"] = []
    for q in D._list(x.get("bang"))[:3]:
        q = {"chu": q} if isinstance(q, str) else q if isinstance(q, dict) else {}
        if t := D.chu_sach(q.get("chu"), 24):
            out["bang"].append({"chu": t.upper(), "mau": q["mau"] if _t(q.get("mau")) in MAU_BANG else "vang", **({"luc": str(q["luc"])[:60]} if q.get("luc") else {})})
    if len([v for v in ai if v["vai"] != SP or out["man"] in ("dien", "doi_thoai", "so_sanh", "thanh_thoi")]) < MAN[out["man"]][0]:
        out["man"] = "khoe" if out["man"] in CO_SP else "dien"
    return out


MAU_BANG = {"do": ("#e23a4b", "#fff"), "vang": ("#ffd23f", O), "xanh_la": ("#2fa35a", "#fff"), "xanh_duong": ("#2f6fe0", "#fff"), "trang": ("#ffffff", O), "toi": ("#2b2140", "#fff"), "cam": ("#f08a24", "#fff"), "hong": ("#ff8fb4", O)}


# --- một cảnh đang quay ---------------------------------------------------------------

def quay(ks, t):
    """Góc máy (x, y, phóng) theo các mốc [(giây, x, y, phóng)], phóng đều tay."""
    if t <= ks[0][0]:
        return ks[0][1:]
    for a, b in zip(ks, ks[1:]):
        if t < b[0]:
            q = em((t - a[0]) / max(.001, b[0] - a[0]))
            z = exp(log(a[3]) * (1 - q) + log(b[3]) * q)
            u = q if abs(a[3] - b[3]) < .02 else (1 / a[3] - 1 / z) / (1 / a[3] - 1 / b[3])
            return a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u, z
    return ks[-1][1:]


class Canh:
    def __init__(self, c: dict, i: int, phim):
        self.c, self.i, self.phim, self.sk = c, i, phim, {}
        self.a, self.b = c["tu_giay"], c["den_giay"]
        self.ai = c.get("ai") or []
        self.trong_nha = c.get("nen") in V.TRONG_NHA
        self.chan = 1580 if c.get("nen") in V.TRUOC else 1610 if self.trong_nha or c.get("nen") in ("cho", "san_khau") else 1640   # chỗ bàn chân chạm đất
        self.rd = random.Random(i * 7 + 3)

    def keu(self, t: float, ten: str):
        self.sk[(round(t, 2), ten)] = 1

    def T(self, chu_luc="", mac_dinh=.45) -> float:
        """Giây đọc tới cụm chữ; không có hoặc không tìm thấy thì lấy khoảng giữa cảnh."""
        t = D._tim(chu_luc, self.phim.plan["words"], self.c["tu"], self.c["den"]) if chu_luc else None
        return t if t is not None and t < self.b - .25 else self.a + (self.b - self.a) * mac_dinh

    def luc(self, mac_dinh=.45) -> float:
        return self.T(self.c.get("luc") or next((v["luc"] for v in self.ai if v.get("luc")), ""), mac_dinh)

    def mood(self, v, t, goc="vui"):
        if v.get("mood2") and t >= self.T(v.get("doi") or v.get("luc") or self.c.get("luc") or "", .5):
            return v["mood2"]
        return v.get("mood") or goc

    # --- vẽ một vai: gốc ở giữa hai bàn chân ----------------------------------------

    def cao(self, v) -> float:
        vai = self.phim.vai(v["vai"])
        return {"nguoi": 900 if vai.get("kieu") != "be" else 720, SP: self.phim.sp[0][2] + 96}.get(vai["loai"], 400)

    def ve(self, v, t, mood=None, dang=None, di=0.0, cam="", chan=True, k_vat=1.0, **kw) -> str:
        vai = self.phim.vai(v["vai"])
        mood, dang, talk = mood or self.mood(v, t), dang if dang is not None else v.get("dang") or "", self.phim.noi(t) if v.get("noi") else 0
        if vai["loai"] == SP:
            anh, w, h, dinh = self.phim.sp[0][:4]
            dang = {"hoan_ho": "gio_cao", "gio_tay": "gio_cao", "gio_len": "gio_cao", "vay": "gio_cao", "chong_nanh": "chong_nanh", "chi": "chi", "thich": "chi", "gio_cao": "gio_cao"}.get(dang, "")
            return g(V.san_pham(anh, w, h, self.phim.plan.get("vai_sp") or "sieu_nhan", t, kw.get("vay", .25), kw.get("coi", False), di, dang, dinh), 0, -h / 2 - 96)
        if vai["loai"] == "nguoi":
            be = vai["kieu"] == "be"
            lich, tay_, than = self.phim.lich[0].get((self.i, v["vai"])) or [(self.a - 1, "chong_nanh")], None, (0, 0, 0)
            if not cam and dang != "buong_nam":   # dáng theo lời đang đọc, không thì theo tâm trạng
                tay_, than = CC.luc_nay(kw.get("lich") or lich, t)
                tay_ = None if di else tay_
            noi = self.phim.noi(t)
            talk = noi if v.get("noi") and self.phim.hop_giong(vai) else 0
            than = CC.than_nguoi(than, mood, t, self.i, self.phim.lich[1].get(self.i, ()) if v["vai"] == self.phim.chinh() else (), noi)
            return g(V.nguoi(vai["kieu"], mood, t, dang, di, cam, (sin(t * 1.3 + self.i) * .5, .1) if "nhin" not in kw else kw["nhin"], kw.get("them", ""), "", talk, tay_, dien=vai.get("dien"), than=than, mac=self.phim.mac if self.i >= self.phim.mac_tu and v["vai"] == self.phim.chinh() else None), 0, -(652 if be else 900) * .78, .78 * (1.06 if be else 1))
        return g(self.phim.vat(vai, mood, t, DANG_VAT.get(dang, dang), chan, di, talk), 0, -74 if chan else 0, k_vat)

    def dat(self, v, x, y, k, t, a=None, **kw) -> str:
        """Đặt vai vào chỗ, kèm cử động "lam" và bong bóng thoại."""
        a, lam, s = self.a if a is None else a, v.get("lam") or "", 1.0
        q, dx, dy, di, ky = 0.0, 0.0, 0.0, 0.0, None
        tl = self.T(v["luc"], .1) if v.get("luc") else a
        phia = -1 if x < 540 else 1
        mood = kw.pop("mood", None) or self.mood(v, t)
        if lam == "nhay":
            dy = -abs(sin(t * 7)) * 60 * k
        elif lam == "chay_vao":
            u = em((t - tl) / .7)
            dx, di = phia * 900 * (1 - u), 1 - u
            self.keu(tl, "vut")
        elif lam == "roi_xuong":
            u = cl((t - tl) / .32)
            dy, ky = -1700 * (1 - u * u), k * (1 - .22 * sin(pi * cl((t - tl - .32) / .25)))
            self.keu(tl + .3, "bup")
        elif lam == "hien_ra":
            s = nay((t - tl) / .35)
            self.keu(tl, "pop")
        elif lam == "bo_chay":
            tl = self.T(v.get("luc") or self.c.get("luc") or "", .45)
            u = cl((t - tl) / 1.1)
            dx, di, mood = phia * 1100 * u ** 1.6, float(u > 0), "lo" if u > 0 else mood
            self.keu(tl, "chum")
        elif lam == "rung":
            dx = sin(t * 60) * 5 * k
        elif lam == "nga":
            tl = self.T(v.get("luc") or self.c.get("luc") or "", .5)
            u = em((t - tl) / .4)
            q, dy, mood = (-phia if self.phim.vai(v["vai"])["loai"] == "nguoi" else phia) * 84 * u, -120 * k * u, "dau" if u > .3 else mood
            self.keu(tl + .3, "bup")
        elif lam == "bay":
            dy = -150 * k + sin(t * 3) * 30
        elif lam == "di_lai":
            dx, di = sin(t * 1.6) * 90, 1.0
        elif lam == "lac":
            q = sin(t * 5) * 7
        if not s or lam in ("chay_vao", "roi_xuong") and t < tl:
            return ""
        than = g(self.ve(v, t, mood, di=di, **kw), x + dx, y + dy, k * s, q, ky)
        if v.get("het_pin"):
            tt = self.T("hết pin", .5)
            self.keu(tt, "sai")
            than += g(XS.het_pin(t, tt), x + dx, y + dy - self.cao(v) * k - 40)
        if v.get("thoai"):
            tt = self.T(v["luc"], .25) if v.get("luc") else self.a + min(.5, (self.b - self.a) * .2)
            self.keu(tt, "pop")
            b, nua = V.thoai(v["thoai"], -phia if abs(x - 540) > 60 else 1)
            dinh = self.cao(v) * k + (20 if self.phim.vai(v["vai"])["loai"] == "nguoi" else 60)
            than += f'<!--thoai-->{g(b, max(60 + nua, min(1020 - nua, x + dx)), max(680, y + dy - dinh), nay((t - tt) / .25))}'
        return than

    def dan(self, v, t, n=9, xe=False, mood=None, di=0.0, toa=0.0) -> str:
        """Cả đàn đứng đầy phía trước, xa nhỏ gần to. toa: 0 đến 1, tản sang hai bên."""
        s = ""
        if v["vai"] == SP:   # sản phẩm không có cả đàn
            return s
        for i, (x, y) in enumerate(((190, 1400), (880, 1410), (540, 1450), (330, 1530), (740, 1550), (120, 1660), (540, 1690), (950, 1690), (320, 1810), (760, 1830))[:n]):
            u = max(0, toa * 1.25 - i * .03)
            s += self.mot(v, i, x + 6 * sin(t * 17 + i * 2) + (-1 if x < 540 else 1) * 900 * u, y, .5 + (y - 1400) / 900, t, xe, mood, max(di, float(u > 0)))
        return s

    def mot(self, v, i, x, y, k, t, xe=False, mood=None, di=0.0) -> str:
        """Một đứa trong đàn: người thì đi xe, đồ vật thì đi bộ hoặc đi xe."""
        vai = self.phim.vai(v["vai"])
        m = mood or self.mood(v, t)
        if vai["loai"] == "nguoi":
            ks = list(B.NGUOI)
            return g(V.nguoi_di_xe(ks[(ks.index(vai["kieu"]) + i) % 7], i, m, t), x, y - 196 * k * 1.15, k * 1.15)
        if xe:
            b = sin(t * 14 + i) * 4
            tay_ = tay("M-90,20 Q-126,60 -104,86", O, 14, 0) + tay("M90,20 Q126,60 104,86", O, 14, 0) + "".join(e(d * 106, 84, 20, 18, "#fff", 6) for d in (-1, 1))
            than = V.xe(i, t) + g(tay_ + self.phim.vat({**vai, "do": [*(vai.get("do") or []), *([] if set(vai.get("do") or []) & V.TREN_DAU else ["mu_bao_hiem"])]}, m, t + i, None, False), 0, -150 + b, .84)
            return g(than, x, y - 196 * k, k, 2.5 * sin(t * 7 + i))
        return g(self.phim.vat(vai, m, t + i * .7, ("lam_xau", "", "gio_tay")[i % 3], True, di), x, y - 74 * k, k * 1.05, 3 * sin(t * 8 + i))

    def coi(self, t, a, chu_=("BÍP!", "TIN TIN!", "BÍP BÍP!"), cho=((230, 1160, -10), (850, 1220, 8), (560, 1500, -4))) -> str:
        """Tiếng la, tiếng còi nhấp nháy trên đầu đám đông."""
        s = ""
        for i, (x, y, q) in enumerate(cho):
            u = t - a - i * .33
            if u > 0 and u % .95 < .6:
                s += g(bip(chu_[i % len(chu_)]), x, y, nay(u % .95 / .15) * .9, q)
        k = a
        while k < self.b - .2:
            self.keu(k, "coi")
            k += .42
        return s

    def the(self, v, x, y, t, a) -> str:
        """Bảng tên của vai, chỉ hiện ở cảnh đầu tiên vai đó ra mặt."""
        vai = self.phim.vai(v["vai"])
        if not vai.get("ten") or self.phim.ra_mat.get(v["vai"]) != self.i or any(q["chu"] == vai["ten"] for q in self.c["bang"]):
            return ""
        self.keu(a, "bup")
        return g(bang(vai["ten"], 72, "#e23a4b" if vai["loai"] != "nguoi" else "#2f6fe0", rong=760), x, y, nay((t - a) / .3), -4)

    def nen_toi(self, o=.45) -> str:
        return f'<rect x="-900" y="-900" width="2900" height="3800" fill="#160f33" opacity="{o:.2f}"/>'

    # --- các màn diễn: trả về (hình, góc máy) ---------------------------------------------

    def m_dien(self, t):
        ai, a, b = self.ai[:3] or [{"vai": self.phim.chinh()}], self.a, self.b
        cho = {1: (540,), 2: (320, 770), 3: (220, 545, 860)}[len(ai)]
        nguoi = [self.phim.vai(v["vai"])["loai"] == "nguoi" for v in ai]
        s = ""
        for v, x, ng in sorted(zip(ai, cho, nguoi), key=lambda q: not q[2]):
            sp = v["vai"] == SP
            k = {1: 1.12 if ng else 1.0 if sp else 1.9, 2: 1.0 if ng else .92 if sp else 1.45, 3: .84 if ng else .72 if sp else 1.05}[len(ai)]
            s += self.dat({**v, "noi": ng and v is ai[nguoi.index(True)] and not v.get("thoai")}, x, self.chan + (0 if ng else 40), k, t, coi=sp, vay=.6 if sp else 0) + self.the(v, x, self.chan - self.cao(v) * k - 90, t, a + .3)
        d = 14 * (1 if self.i % 2 else -1)
        dinh = max(self.cao(v) * (1.12 if n else 1.9 if v["vai"] != SP else 1) for v, n in zip(ai, nguoi)) if len(ai) == 1 else 900
        return s, [(a, 540 - d, self.chan - dinh * .5 - 90, 1.0), (b, 540 + d, self.chan - dinh * .5 - 80, 1.12)] if len(ai) == 1 else [(a, 540 - d, 1010, 1.0), (b, 540 + d, 1020, 1.07)]

    def m_giat_minh(self, t):
        v, tl, a, b = self.ai[0], self.luc(.6), self.a, self.b
        if not self.i:   # cảnh mở đầu phải có chuyện ngay trong hơn một giây
            tl = min(tl, a + 1.2)
        ng = self.phim.vai(v["vai"])["loai"] == "nguoi"
        m = (v.get("mood2") or "ngac") if t >= tl else v.get("mood") or "vui"
        k = 1.0 if ng else 1.9
        mat = (540, self.chan - (900 * .78 * k if ng else 260 * k))
        s = g(self.ve(v, t, m, v.get("dang") or ("om_ma" if t > tl else "buong"), nhin=(.4, .4) if t > tl else (sin(t * 1.6) * .6, 0)), 540, self.chan, k)
        s += no(mat[0], mat[1], (t - tl) / .45, "#ffe06a", 12, 230)
        self.keu(tl, "bup")
        if len(self.ai) > 1:
            u = nay((t - tl) / .35)
            s += g(self.ve(self.ai[1], t, self.mood(self.ai[1], t, "gian")), 800, mat[1] + 210, .62 * u, 8 * sin(t * 6))
            self.keu(tl + .1, "pop")
        return s, [(a, 540, 1030, 1.0), (tl - .06, 540, 1010, 1.07), (tl + .2, 560, mat[1] + 50, 1.75), (b, 560, mat[1] + 40, 1.9)]

    def m_soi_vao(self, t):
        v, a, b = self.ai[0], self.a, self.b
        ng = self.phim.vai(v["vai"])
        cho = self.c.get("cho") or "mat"
        x, y = (V.NET[0] and ng["loai"] == "nguoi" and NV.CHO.get(cho)) or CHO.get(cho, (0, 0))
        k, ngoai = 1.05, cho in ("tran", "san")   # chỗ cần nhìn nằm ngoài người: trần, sàn
        if ng["loai"] == "nguoi":
            be = .74 if ng["kieu"] == "be" and y > 180 else 1
            gx, gy = 540 + x * .78 * k * be, self.chan - (900 - y) * .78 * k * (1 if be == 1 else .86)
        else:
            k, gx, gy = 1.9, 540, self.chan - 250 * 1.9
        if ngoai:
            gx, gy = 800, 700 if cho == "tran" else self.chan - 40
            vat = self.c.get("vat_soi") or ""
            s = g(self.ve(v, t, self.mood(v, t, "ngac"), nhin=(.9, -.8 if cho == "tran" else .9), lich=[(a - 1, "chi" if cho == "tran" else "chi_xuong")]), 400, self.chan, k)
            s = (g(e(0, 0, 118, 76, V.G("#f4f1ff", "#b9b4d8"), 10) + e(0, 0, 84, 50, "#3b3560", 8) + l("M-60,-6 H60 M-66,14 H66", 7, "#8fb4d8") + "".join(l(f"M{q},70 q{14 * sin(t * 6 + q):.0f},36 0,70", 10, "#bfe6ff", .8) for q in (-60, 0, 60)), gx, gy) if vat == "cua_gio" else g(self.phim.vat({"loai": vat}, "", t, None, False), gx, gy, 1.0) if vat else "") + s
        else:
            s = g(self.ve(v, t, self.mood(v, t, "lo"), nhin=(.2, .6), **({"dang": "cam", "cam": self.phim.vat({"loai": "dien_thoai"}, "lo", t, None, False)} if cho == "dien_thoai" else {})), 540, self.chan, k)
        ve = cl((t - a) / .5)
        r = 66 if V.NET[0] and ng["loai"] == "nguoi" and cho in NV.CHO else 92
        s += l(f"M{gx + r:.0f},{gy:.0f} a{r},{r} 0 1 1 {-2 * r},0 a{r},{r} 0 1 1 {2 * r},0", 12, "#ff3b45", round(ve * cl((b - .5 - t) / .2), 2), f'stroke-dasharray="{ve * 580:.0f} 700"')
        self.keu(a + .1, "pop")
        sau = self.phim.canh[self.i + 1].c if self.i + 1 < len(self.phim.canh) else {}
        if not sau.get("bien"):   # cảnh sau không phải thế giới bên trong: chỉ nhìn gần, không chui vào
            return s, [(a, 540, 1020, 1.0), *([(a + .45, gx * .5 + 270, gy * .5 + 520, 1.25), (b, gx * .5 + 270, gy * .5 + 540, 1.4)] if gy < 1200 else [(a + .5, 540, gy - 130, 2.1), (b, 540, gy - 120, 2.35)])]   # chỗ ở thấp thì tới gần hẳn, đừng để phụ đề che mặt
        self.keu(b - .6, "chum")
        self.chui = (gx, gy)
        s += e(gx, gy, 7, 7, "#3a1428", 1.2, "#7a3040", round(cl((t - b + .7) / .3), 2))
        return s, [(a, 540, 1020, 1.0), (a + .45, gx * .7 + 162, gy * .7 + 300, 1.35), (b - .3, gx, gy, 1.9), (b, gx, gy, 6)]

    def _cam_do(self, t, dung):
        ai, tl, a, b = self.ai, self.luc(.55), self.a, self.b
        v = ai[0]
        ng = self.phim.vai(v["vai"])["loai"] == "nguoi"
        m = self.mood(v, t, "cuoi" if dung else "met") if not (not dung and t > tl) else v.get("mood2") or "lo"
        if ng:
            cam = ""
            if len(ai) > 1:
                nhanh = 5 if dung else 12
                vai = self.phim.vai(ai[1]["vai"])
                do = self.phim.anh_sp(330) if vai["loai"] == SP else self.phim.vat(vai, "vui" if dung else "gian", t, None, False) if vai["loai"] != "nguoi" else ""
                cam = g(do, 20 * sin(t * nhanh), 0, 1, 6 * sin(t * nhanh)) if vai["loai"] != "chan" else g(do, 6 * sin(t * nhanh), 20 - 90 * em((t - a) / .7), 1.5, 2 * sin(t * nhanh))   # chăn thì kéo lên tận cằm
            s = g(self.ve(v, t, m, v.get("dang") or ("cam" if cam else ""), cam=cam), 540, self.chan, 1.05)
        else:
            s = "".join(g(self.ve(q, t, self.mood(q, t)), x, self.chan, 1.5) for q, x in zip(ai[:2], (330, 760) if len(ai) > 1 else (540,)))
        self.keu(tl, "ding" if dung else "sai")
        s += g(V.tick() if dung else V.cheo(), 800, 1240, nay((t - tl) / .28) * (.95 if dung else .56), -6)
        return s, [(a, 540, 1050, 1.08), (tl, 540, 1060, 1.16), (tl + .15, 550, 1070, 1.26), (b, 550, 1070, 1.3)]

    def m_lam_sai(self, t):
        return self._cam_do(t, False)

    def m_lam_dung(self, t):
        return self._cam_do(t, True)

    def m_doi_thoai(self, t):
        ai, s = self.ai[:2], ""
        for j, (v, x) in enumerate(zip(ai, (300, 790))):
            ng, sp = self.phim.vai(v["vai"])["loai"] == "nguoi", v["vai"] == SP
            v = {**v, "luc": v.get("luc") or ("" if not j else self.c.get("luc") or "")}
            if j and not v["luc"]:
                v.pop("luc")
                v["thoai_tre"] = 1
            s += self.dat({k: q for k, q in v.items() if k != "luc" or q}, x, self.chan, 1.0 if ng else .9 if sp else 1.4, t)
        return s, [(self.a, 520, 990, 1.0), (self.b, 560, 980, 1.08)]

    def m_nhan_tin(self, t):
        a, b, v = self.a, self.b, self.ai[0]
        ng = self.phim.vai(v["vai"])["loai"] == "nguoi"
        tl = self.luc(.6)
        noi = r(-296, -520, 592, 96, "#2f6fe0", 0, 0) + chu("Đứa bạn thân" if ng else "Người lạ", 0, -456, 46) + r(-230, -380, 460, 440, V.G("#fff0c2", "#ffc98a"), 40, 8)
        hinh = g(self.ve(v, t, v.get("mood2") or "ngac" if t > tl else v.get("mood") or "buon", v.get("dang") or "vay"), 0, 640 if ng else 120, 1.0 if ng else 1.2)
        noi += f'<clipPath id="kk"><rect x="-226" y="-376" width="452" height="432" rx="36"/></clipPath><g clip-path="url(#kk)">{hinh}</g>' + r(-230, -380, 460, 440, "none", 40, 8)
        tin = v.get("thoai") or "Mày nè!"
        w = min(520, B.rong_chu(tin, 48) + 70)
        for tt, x, y, nd, mau, chu_ in ((a + .35, 270 - w, 84, tin, "#ffe06a", O), (tl, -270, 206, "Hahaha", "#fff", O)):
            k = nay((t - tt) / .3)
            rong = w if nd == tin else 250
            noi += g(r(-rong / 2, -52, rong, 104, mau, 36, 6) + chu(nd, 0, 17, min(48, 48 * (rong - 50) / B.rong_chu(nd, 48)), chu_), x + rong / 2, y + 52, k)
            self.keu(tt, "ding")
        da = (lambda q: B.mix(*q, .3))(V._nguoi(*(lambda q: (q.get("kieu") or "nu", q.get("dien")))(self.phim.vai(self.phim.chinh())))[0])   # tay cầm máy là tay nhân vật chính
        s = g(V.dien_thoai(noi), 540, 1170, .92 * (.6 + .4 * nay((t - a) / .35)), 2 * sin(t * 2))
        s += "".join(l(f"M{540 + d * 620},{2000} Q{540 + d * 470},{1640} {540 + d * 262},{1470}", wi, c) for d in (-1, 1) for wi, c in ((146, O), (126, da))) + "".join(g(e(0, 0, 30, 42, "#ffc4b6", 5), 540 + d * 272, 1476, 1, d * 38) for d in (-1, 1))
        return s, [(a, 540, 1080, 1.0), (b, 540, 1030, 1.16)]

    def m_mo_canh(self, t):
        a, b, s = self.a, self.b, ""
        for j, v in enumerate(self.ai[:2]):
            u = cl((t - a - .2 - j * .35) / max(.8, b - a))
            ng = self.phim.vai(v["vai"])["loai"] == "nguoi"
            x = (540 if len(self.ai) == 1 else (360, 730)[j])
            s += g(self.ve(v, t, di=1), x, 1260 + 380 * u, (.4 + .5 * u) * (1 if ng else 1.6)) + (self.the(v, x, 1100, t, b - (b - a) * .5) if not j else "")
        self.keu(a, "vut")
        y = 670 if self.c.get("bien") else 780
        return s, [(a, 540, y, 1.5), (a + .35, 540, y, 1.45), (min(b - .1, a + 1.5), 540, 1000, 1.0), (b, 540, 1010, 1.04)]

    def m_keo_toi(self, t):
        a, b, v, xe, s = self.a, self.b, self.ai[0], self.c.get("xe"), ""
        tl = self.luc(.85)
        dai = max(.9, min(1.7, (tl - a) * .8))
        for i, (x1, y1) in enumerate(((250, 1560), (800, 1590), (530, 1640), (150, 1720), (930, 1740), (560, 1800), (330, 1840))):
            q = cl((min(t, tl) - a - i * (tl - a - dai * .5) / 9) / dai)
            if q > 0:
                y = 1200 + q ** 1.6 * (y1 - 1200)
                s += self.mot(v, i, 540 + (x1 - 540) * q ** 1.2, y, .22 + .7 * q ** 1.5, t, xe, None, float(t < tl and q < 1))
        self.keu(a, "dong_co" if xe or self.phim.vai(v["vai"])["loai"] == "nguoi" else "rao")
        if t > tl and self.c.get("luc"):
            s += self.coi(t, tl + .1) if xe else ""
        return s + self.the(v, 540, 1000, t, a + (b - a) * .35), [(a, 540, 1330, 1.5), (tl, 540, 1200, 1.12), (b, 540, 1190, 1.18)]

    def m_chan_duong(self, t):
        a, b, ai, tl = self.a, self.b, self.ai, self.luc(.3)
        xe = self.c.get("xe") or self.phim.vai(ai[1]["vai"])["loai"] == "nguoi"
        q = em((t - tl + .25) / .5)
        x = 1700 - 1160 * q
        s = g(self.ve(ai[0], t, self.mood(ai[0], t, "gian"), ai[0].get("dang") or "chan"), x, 1430 - abs(sin(t * 10)) * 40 * (1 - q), 1.75)
        s += self.the(ai[0], 540, 760, t, tl + .3)
        s += g(self.dan(ai[1], t, 7, xe, "gian" if t > tl + .4 and int(t * 2) % 3 else "ngac"), 0, 110)
        self.keu(tl, "bup")
        s += self.coi(t, tl + .55, ai[1].get("thoai") and (ai[1]["thoai"],) or (("BÍP!", "TIN TIN!", "BÍP BÍP!") if xe else ("Ê!", "KẸT RỒI!", "TRÁNH RA!")), ((190, 1190, -10), (880, 1230, 8), (560, 1560, -4)))
        return s, [(a, 540, 1240, 1.25), (tl, 540, 1200, 1.12), (tl + .3, 540, 1180, 1.02), (b, 540, 1160, 1.1)]

    def m_phinh_to(self, t):
        a, b, ai, tl = self.a, self.b, self.ai, self.luc(.45)
        k = .9 + 2.0 * nay((t - tl) / .55)
        s = e(540, 1050, 900 * k / 2.9, 860 * k / 2.9, V.R("#ff3b30", "#ff3b30", .5, .5, .5, round(.6 + .15 * sin(t * 10), 2), 0), 0)
        s += self.nen_do(t, tl)
        s += g(self.ve(ai[0], t, self.mood(ai[0], t, "gian") if t < tl else ai[0].get("mood2") or "gian", ai[0].get("dang") or "lam_xau"), 540, 1560 - 170 * (1 - k / 2.9), max(1.35, k) * (1 + .015 * sin(t * 12)))
        s += g(self.dan(ai[1], t, 8, self.c.get("xe"), "lo" if t > tl else None), 0, 130 + 130 * (1 - k / 2.9)) if len(ai) > 1 else ""
        self.keu(tl - .15, "phinh")
        self.keu(tl + .1, "bup")
        return s + self.the(ai[0], 540, 480, t, tl + .45), [(a, 540, 1380, 1.35), (tl - .05, 540, 1370, 1.3), (tl + .5, 540, 1060, .96), (b, 540, 1050, 1.03)]

    def nen_do(self, t, tl):
        k = em((t - tl) / .3)
        return f'<rect x="-900" y="-900" width="2900" height="3800" fill="#ff2a2a" opacity="{.10 * k * (1 + sin(t * 10)):.3f}"/>' if k > 0 else ""

    def m_cang_lam_cang_te(self, t):
        a, b, ai, tl = self.a, self.b, self.ai, self.luc(.6)
        ep = .5 + .5 * abs(sin((t - a) * 5.2))
        kx, ky = 2.5 * (1 - .15 * ep), 2.5 * (1 + .09 * ep)
        s = g(self.ve(ai[0], t, "dau" if t < tl else "gian", "lam_xau"), 540, 1530, kx, 0, ky)
        s += "".join(g(V.ngon_tay(d), 540 + d * (400 - 110 * ep), 1130) for d in (-1, 1))
        s += g(self.dan(ai[1], t, 8, self.c.get("xe"), "gian"), 0, 170) if len(ai) > 1 else ""
        s += no(540, 1100, (t - a) * 5.2 / pi % 1, "#ffe06a", 10, 330)
        for i in range(max(1, int((b - a) / .6))):
            self.keu(a + .3 + i * .6, "bup")
        self.keu(tl, "sai")
        q = 8 * sin(t * 40) * (t > tl)
        return s + g(V.cheo(), 800, 860, .9 * nay((t - tl) / .28)), [(a, 540 + q, 1090, 1.16), (tl, 540 + q, 1090, 1.05), (b, 540 + q, 1100, 1.0)]

    def m_am_muu(self, t):
        a, b, ai = self.a, self.b, self.ai
        s = self.nen_toi(.62) + f_("M430,-600 H650 L1010,1700 H70Z", "#fff3b8", .26) + e(540, 1660, 470, 90, "#fff3b8", 0, o=.3)
        for j, x in enumerate((190, 900)) if len(ai) > 1 else ():
            s += g(self.ve(ai[1], t + j, self.mood(ai[1], t, "gian"), "gio_tay" if j else "chong_nanh"), x, 1500, 1.0)
        s += self.dat({**ai[0], "mood": ai[0].get("mood") or "gian", "dang": ai[0].get("dang") or "xoa_tay"}, 540, 1650, 2.1, t) + self.the(ai[0], 540, 640, t, a + .35)
        self.keu(a, "rinh")
        return s, [(a, 540, 1130, 1.0), (b, 540, 1190, 1.22)]

    def m_vao_nha(self, t):
        a, b, v, tl = self.a, self.b, self.ai[0], self.luc(.6)
        q = em((t - a) / max(.7, tl - a))
        di = float(q < 1)
        vv = self.phim.vai(v["vai"])
        cu = vv.get("do") or []
        vv["do"] = [*[d for d in cu if d not in ("loa", "co", "bua", "vali")], "vali"] if t < tl or vv["loai"] == "nguoi" else [d for d in cu if d != "vali"]
        s = g(self.ve(v, t, self.mood(v, t, "cuoi"), "" if t < tl else v.get("dang") or "chong_nanh", di), 1250 - 710 * q, self.chan - abs(sin(t * 9)) * 24 * di, 1.0 if vv["loai"] == "nguoi" else 1.8, 4 * sin(t * 9) * di)
        vv["do"] = cu
        if t >= tl:
            s += g(r(-90, -130, 180, 130, V.G("#d98a4a", "#9a5426"), 18, 8) + p("M-36,-130 V-162 H36 V-130", "none", 12) + l("M-90,-74 H90", 8, "#ffe06a"), 860, self.chan, nay((t - tl) / .3))
        self.keu(a, "rao")
        self.keu(tl, "bup")
        return s + self.the(v, 540, self.chan - 830, t, tl), [(a, 620, 1180, 1.08), (tl, 540, 1160, 1.12), (b, 540, 1160, 1.22)]

    def m_cuu(self, t):
        a, b, v = self.a, self.b, self.ai[0]
        tl = min(self.luc(.4), a + (b - a) * .6, a + 1.1)
        ng = self.phim.vai(v["vai"])["loai"] == "nguoi"   # người cao gấp đôi đồ vật: thu nhỏ để không che chữ
        q = cl((t - tl) / .3)
        s = f_("M300,-900 H540 L800,1700 H40Z", "#fff3b8", round(.4 * em((t - tl + .3) / .3), 2))
        x = 850
        dan = self.ai[1:2]
        s += g(self.dan(dan[0], t, 4, self.c.get("xe"), "ngac" if t > tl else "lo"), 0, -40, 1) if dan else ""
        s += g(self.ve(v, t, self.mood(v, t, "gian") if t < tl + .1 else "ngac", "lam_xau"), x if t > tl else 540 + 310 * em((t - tl + .35) / .3), self.chan - 70, .8 if ng else 1.35, 0 if t < tl + .1 else 7 * sin(t * 30))
        k = min(1.12, 400 / (self.phim.sp[0][1] / 2 + 130))
        lun = 1 - .14 * sin(pi * cl((t - tl - .3) / .28))
        if q > 0:
            s += g(self.ve({"vai": SP}, t, dang="chong_nanh" if t < tl + .8 else "", vay=1, coi=t > tl + .8), 450, self.chan + 60 - 1900 * (1 - q * q), k, 0, k * lun)
        u = (t - tl - .3) / .5
        s += "".join(e(450 + d * (90 + 330 * cl(u)), self.chan + 60 - 30 * i, (60 + 30 * i) * (1 - cl(u)), (40 + 20 * i) * (1 - cl(u)), "#fff", 6, "#cfc6e6") for d in (-1, 1) for i in (0, 1)) if 0 < u < 1 else ""
        self.keu(tl, "vut")
        self.keu(tl + .28, "do")
        self.keu(tl + .5, "lung_linh")
        if self.phim.plan.get("vai_sp") == "canh_sat":
            self.keu(tl + .85, "tuyt")
        ru = 14 * sin(t * 50) * cl(1 - abs(u - .2) * 2.4) if 0 < u < 1 else 0
        return s, [(a, 540, 1170 + ru, 1.12), (tl, 540, 1100 + ru, 1.0), (b, 500, 1170 + ru, 1.12)]

    def m_dep_loan(self, t):
        a, b, ai, tl = self.a, self.b, self.ai, self.luc(.35)
        q, u = em((t - tl) / 1.0), cl((t - tl - .4) / .9)
        s = self.dan(ai[1], t, 6, self.c.get("xe") or self.phim.vai(ai[1]["vai"])["loai"] == "nguoi", "ngac" if t < tl else "cuoi", 0, em((t - tl - .2) / 1.4)) if len(ai) > 1 else ""
        s += g(self.ve(ai[0], t, self.mood(ai[0], t, "gian") if t < tl else "lo", "lam_xau" if t < tl else "", float(u > 0)), 770 + 700 * u ** 1.5, self.chan - 100, 1.5 * (1 - .55 * q), 8 * sin(t * 30) * (q > 0))
        s += g(self.ve({"vai": SP}, t, vay=1.4, coi=True), 430, self.chan + 70, min(1.1, 400 / (self.phim.sp[0][1] / 2 + 130)))
        s += "".join(l(f"M{560 + i * 40},{1060 + i * 150} q{120 + 40 * i},{-40} {260 * em((t - tl) / .4):.0f},0", 14, "#fff", round(.8 * cl(1 - (t - tl) / .7), 2)) for i in range(4)) if tl < t < tl + .7 else ""
        self.keu(tl, "tuyt" if self.phim.plan.get("vai_sp") == "canh_sat" else "vut")
        self.keu(tl + .1, "bup")
        self.keu(tl + .4, "chum")
        return s, [(a, 540, 1150, 1.06), (tl, 540, 1150, 1.1), (b, 440, 1200, 1.24)]

    def m_duoi_chay(self, t):
        a, b, v = self.a, self.b, self.ai[0]
        q = (t - a) / (b - a)
        x, y = 360 + 560 * q, self.chan - abs(sin(t * 11)) * 46
        s = "".join(e(x - 130 - i * 74, self.chan + 10, 40 - i * 9, 30 - i * 7, "#fff", 5, "#cfc6e6", .8) for i in range(3))
        s += g(self.ve({"vai": SP}, t, vay=1.6, di=1, coi=True), -40 + 520 * q, self.chan + 60 - abs(sin(t * 10 + 1)) * 40, .98, 7)
        s += g(self.ve(v, t, "lo", "gio_tay", 1), x + 330, y, 1.35, 9 + 5 * sin(t * 22))
        for i in range(int((b - a) / .28)):
            self.keu(a + i * .28, "buoc")
        return s, [(a, 420, 1160, 1.12), (b, 660, 1160, 1.12)]

    def m_thanh_thoi(self, t):
        a, b, ai = self.a, self.b, self.ai[:3]
        cho = {1: (540,), 2: (350, 770), 3: (230, 550, 870)}[len(ai)]
        s = ""
        for j, (v, x) in enumerate(zip(ai, cho)):
            ng, sp = self.phim.vai(v["vai"])["loai"] == "nguoi", v["vai"] == SP
            m = self.mood(v, t, "cuoi" if j % 2 == 0 else "vui")
            k = 1.0 if ng else (.95 if len(ai) == 1 else .74) if sp else 1.35
            if ng or sp:
                s += self.dat({**v, "mood": m, "lam": v.get("lam") if v.get("lam") in ("lac", "nhay") else ""}, x, self.chan, k, t, cam=g(V.tra_da(), 0, 0, 2.0) if ng and not v.get("dang") else "", vay=0)
            else:
                s += g(V.ghe_dau(), x, self.chan - 170, 1.5) + g(self.ve({**v}, t, m, "chi" if j % 2 else "chong_nanh"), x, self.chan - 130, k)
                s += g(V.tra_da(), x + 175 * k, self.chan - 330, 1.7, -8)
                if v.get("thoai"):
                    s += self.dat({"vai": v["vai"], "thoai": v["thoai"], **({"luc": v["luc"]} if v.get("luc") else {})}, x, self.chan - 130, k, t, chan=True).split("<!--thoai-->")[-1]
        u = (t - a) * .32 % 1
        s += "".join(l(f"M{200 + i * 330},{820 - u * 60} q30,-26 60,0 t60,0", 8, "#fff", .5) for i in range(3))
        return s, [(a, 520, 1090, 1.02), (b, 560, 1120, 1.12)]

    def m_khoe(self, t):
        a, b = self.a, self.b
        kho = self.phim.anh_that
        sp = kho[self.c.get("anh", 0) % len(kho)]
        if kho is not self.phim.sp:   # tấm ảnh của shop: đưa ra như một tấm ảnh, không mọc tay chân
            k = min(860 / sp[1], 900 / sp[2]) * nay((t - a) / .35)
            self.keu(a, "lung_linh")
            return g(sp[0], 540, 1150, k, 1.5 * sin(t * 1.8)), [(a, 540, 1040, 1.0), (b, 540, 1060, 1.07)]
        k = 1.36 * (.5 + .5 * nay((t - a) / .35))
        k *= min(1, 680 / (sp[1] + 150), 800 / (sp[2] + 96)) * 1.06
        anh, w, h, dinh = sp[:4]
        s = e(540, 1590, 380, 60, O, 0, o=.2) + g(V.san_pham(anh, w, h, self.phim.plan.get("vai_sp") or "sieu_nhan", t, .3, False, 0, ("", "gio_cao", "chi")[self.i % 3], dinh), 540, 1590 - (h / 2 + 96) * k, k, 1.5 * sin(t * 2.4))
        s += "".join(g(p("M0,-42 Q7,-7 42,0 Q7,7 0,42 Q-7,7 -42,0 Q-7,-7 0,-42Z", "#fff6c0", 5), 540 + cos(i * .79 + .4) * 440, 1130 + sin(i * .79 + .4) * 420, .5 + .5 * abs(sin(t * 2.4 + i * 1.7))) for i in range(8))
        self.keu(a, "lung_linh")
        return s, [(a, 540, 1040, 1.0), (b, 540, 1060, 1.07)]

    def m_thanh_phan(self, t):
        a, b = self.a, self.b
        anh, w, h, dinh = self.phim.sp[0][:4]
        k = min(1.0, 600 / (w + 100), 640 / h)
        s = e(540, 1600, 300, 46, O, 0, o=.2)
        ai = [v for v in self.ai if v["vai"] != SP][:5]
        n = len(ai)
        for j, v in enumerate(ai):
            tj = self.T(v["luc"], .15) if v.get("luc") else a + .15 + j * min(.45, (b - a) * .5 / n)
            goc = -pi / 2 + (j - (n - 1) / 2) * (1.6 if n < 3 else 1.1) - (.8 if n == 1 else 0) + .10 * sin(t * 1.5)
            u = nay((t - tj) / .4)
            x, y = 540 + 330 * sin(goc + pi / 2), 1130 - 390 * cos(goc + pi / 2)
            s += g(self.ve(v, t, self.mood(v, t, "cuoi"), "gio_tay" if j % 2 else "vay", chan=False), x, y + 20 * sin(t * 4 + j), .84 * u, 6 * sin(t * 3 + j)) + no(x, y, (t - tj) / .4, "#fff", 10, 120)
            self.keu(tj, "pop")
        s += g(V.san_pham(anh, w, h, self.phim.plan.get("vai_sp") or "sieu_nhan", t, .2, False, 0, "gio_cao", dinh), 540, 1590 - (h / 2 + 96) * k, k)
        return s, [(a, 540, 1060, 1.0), (b, 540, 1080, 1.06)]

    def m_can_canh(self, t):
        """Sản phẩm và kính lúp soi đúng chi tiết câu đang nói."""
        a, b, tl = self.a, self.b, self.luc(.15)
        anh, w, h, dinh = self.phim.anh_that[self.c.get("anh", 0) % len(self.phim.anh_that)][:4]
        ve_ = self.c.get("chi_tiet") if self.c.get("chi_tiet") in CHI_TIET_SAC else ""
        if not ve_ and not self.phim.anh_that[self.c.get("anh", 0) % len(self.phim.anh_that)][4]:   # ảnh quảng cáo: không biết nắp, nhãn nằm chỗ nào mà soi
            return self.m_khoe(t)
        fx, fy = CHI_TIET.get(self.c.get("chi_tiet") or "", (.5, .5))
        k = min(620 / w, 760 / h)
        x0, y0, u = 400, 1130, nay((t - max(a + .1, min(tl, a + .6))) / .35)
        px, py = x0 + (fx - .5) * w * k, y0 + (fy - .5) * h * k + 10 * sin(t * 1.6)
        kx, ky, R_ = 770, 1240 if fy < .5 else 1010, 235
        z = 2.5 + .25 * sin(t * 1.3)
        s = e(x0, y0 + h * k / 2 + 40, w * k * .42, 40, O, 0, o=.2) + g(anh, x0, y0 + 10 * sin(t * 1.6), k, 1.2 * sin(t * 1.9))
        s += "" if ve_ else f'<circle cx="{px:.0f}" cy="{py:.0f}" r="{84 * u:.0f}" fill="none" stroke="#ff3b45" stroke-width="13"/>' + (l(f"M{px + (kx - px) * .25:.0f},{py + (ky - py) * .25:.0f} L{px + (kx - px) * .5:.0f},{py + (ky - py) * .5:.0f}", 12, "#ff3b45") if u > .5 else "")
        trong = XS.anh_chi_tiet(ve_, t) if ve_ else g(anh, -(fx - .5) * w * k * z, -(fy - .5) * h * k * z, k * z)
        s += g(l("M150,150 L300,320", 74) + l("M150,150 L300,320", 50, "#f0a21c") + e(0, 0, R_ + 20, R_ + 20, "#ffd45e", 10) + e(0, 0, R_, R_, "#ffffff", 8) + f'<clipPath id="lup"><circle r="{R_ - 4}"/></clipPath><g clip-path="url(#lup)">{trong}</g>' + l(f"M{-R_ * .62:.0f},{-R_ * .5:.0f} Q{-R_ * .4:.0f},{-R_ * .78:.0f} 0,{-R_ * .82:.0f}", 16, "#fff", .7), kx, ky, u)
        self.keu(tl, "pop")
        return s, [(a, 540, 1050, 1.0), (b, 540, 1060, 1.06)]

    def m_cam_dung(self, t):
        a, b, v = self.a, self.b, self.ai[0]
        if self.phim.vai(v["vai"])["loai"] != "nguoi":
            v = {**v, "vai": self.phim.chinh()}
        if self.phim.mac and v["vai"] == self.phim.chinh():   # áo, mũ, túi, gối cổ thì mặc, đội, đeo lên người chứ không cầm
            self.keu(a + .05, "lung_linh")
            cao = 960 if self.phim.mac["loai"] == "mu" else 1000   # đầu và mũ nằm dưới dòng phụ đề
            s = g(self.ve(v, t, self.mood(v, t, "cuoi")), 540, self.chan, 1.0)
            s += "".join(g(p("M0,-42 Q7,-7 42,0 Q7,7 0,42 Q-7,7 -42,0 Q-7,-7 0,-42Z", "#fff6c0", 5), 540 + d * 330, y, abs(sin(t * 2.6 + y)) * .8) for d, y in ((-1, 1010), (1, 1130), (-1, 1330), (1, 900)))
            return s, [(a, 540, 1000, 1.0), (b, 540, cao, 1.22)] if self.i % 2 else [(a, 540, cao, 1.22), (b, 540, 1000, 1.02)]
        gio = self.i % 2 == 0 and not self.trong_nha and self.phim.sp[0][1] < .72 * self.phim.sp[0][2]   # món bề ngang giơ lên sẽ che mặt
        u = nay((t - a) / .35)
        cam = g(self.phim.anh_sp(560 if gio else 520), 0, -120 if gio else 10, u, 4 * sin(t * 3))
        s = g(self.ve(v, t, self.mood(v, t, "cuoi"), "gio_len" if gio else "cam", cam=cam), 480 if gio else 540, self.chan, 1.12)
        self.keu(a + .05, "lung_linh")
        return s, [(a, 540, 1010, 1.05), (b, 540, 1040, 1.2)]

    def m_nam_ngu(self, t):
        """Nhìn từ trên xuống: người nằm trên giường, gối dưới đầu, chăn ngang bụng."""
        a, b, v = self.a, self.b, self.ai[0]
        if self.phim.vai(v["vai"])["loai"] != "nguoi":
            v = {**v, "vai": self.phim.chinh()}
        m, day = self.mood(v, t, "met"), 1700
        kho = m in ("dau", "met", "lo", "gian", "buon")
        lan = sum(c.c["man"] == "nam_ngu" for c in self.phim.canh[:self.i])   # nằm nhiều lần: mỗi lần một góc máy, một màu chăn
        c1, c2 = (("#6f9bff", "#3f5fd0"), ("#ff9db4", "#d9527a"), ("#7fd8bd", "#2f9a80"))[lan % 3]
        s = '<rect x="-900" y="-900" width="2900" height="3800" fill="#5b4a92"/>' + e(540, 1180, 620, 760, "#7a66b8", 0) + e(540, 1180, 540, 680, "#8b78c8", 0)
        s += r(120, 470, 840, 150, V.G("#d98a4a", "#9a5a2a"), 50, 10) + r(150, 540, 780, 1290, V.G("#ffffff", "#dfe4fa"), 60, 10)
        goi_ = next((q for q in self.ai[1:] if self.phim.vai(q["vai"])["loai"] != "nguoi"), None)
        ng = 5 * sin(t * 1.1)
        if goi_ and goi_["vai"] == SP:
            s += g(self.phim.anh_sp(600), 540, 800, 1, ng * .3)
        elif goi_ and self.phim.vai(goi_["vai"])["loai"] == "goi":
            mau = self.phim.vai(goi_["vai"]).get("mau") or "#cbb8f2"
            s += g(p("M-330,-150 Q0,-196 330,-150 Q368,0 330,150 Q0,196 -330,150 Q-368,0 -330,-150Z", V.G(B.mix(mau, "#ffffff", .45), mau), 10) + l("M-290,-112 l54,34 M290,-112 l-54,34 M-290,112 l54,-34 M290,112 l-54,-34", 7, B.dam(mau, .25)), 540, 800, 1, ng)
        else:
            s += r(250, 660, 580, 300, V.G("#cfe0ff", "#9db6ee"), 90, 9)
        q = (13 * sin(t * 3.1) + 3 * sin(t * 9)) if kho else 3 * sin(t * 1.4)   # trằn trọc, hay thở đều
        s += f'<g transform="rotate({q:.2f} 540 1300)">' + g(self.ve(v, t, m, "" if kho or v.get("dang") else "buong_nam"), 540, day, 1.12) + "</g>"
        ho = 10 * sin(t * (7 if kho else 1.6))
        s += p(f"M130,{1290 + ho:.0f} Q330,{1240 - ho:.0f} 540,{1290 + ho:.0f} Q760,{1330 + ho:.0f} 950,{1270 - ho:.0f} L970,1850 H110Z", V.G(c1, c2), 10) + l(f"M136,{1350 + ho:.0f} Q330,{1300 - ho:.0f} 540,{1350 + ho:.0f} Q760,{1390 + ho:.0f} 946,{1330 - ho:.0f}", 16, "#dbe6ff", .8)
        if kho:
            tl = self.luc(.35)
            x, y = CHO.get(self.c.get("cho") or "co", (0, 200))
            x, y = 540 + x * .87, day - (900 - y) * .87
            if t > tl:
                s += e(x, y, 120, 90, V.R("#ff3b30", "#ff3b30", .5, .5, .5, round(.6 + .25 * sin(t * 11), 2), 0), 0) + no(x, y, (t - tl) * 1.6 % 1, "#ffe06a", 10, 170)
            self.keu(tl, "rinh")
        else:
            s += "".join(g(chu("Z", 0, 0, 90, "#fff"), 760 + 44 * i + 10 * sin(t * 2 + i), 900 - 70 * i, .6 + .3 * i, 10, None, abs(sin(t * 1.5 - i * .7))) for i in range(3))
        if lan % 3 == 1:   # cận mặt và cổ
            return s, [(a, 540, 1010, 1.35), (b, 540, 950, 1.6)]
        if lan % 3 == 2:   # giường nghiêng
            return f'<g transform="rotate(-11 540 1100)">{s}</g>', [(a, 540, 1090, 1.08), (b, 540, 1040, 1.2)]
        return s, [(a, 540, 1130, 1.0), (b, 540, 1070, 1.14)]

    def m_so_sanh(self, t):
        a, b, s = self.a, self.b, ""
        chu_ = (self.c.get("chu") or []) + ["", ""]
        for j, (v, x0, mau, vien) in enumerate(zip(self.ai[:2], (0, 540), (("#ffb3a8", "#e8606a"), ("#a6efc0", "#3fae76")), ("#d63e52", "#2fa35a"))):
            u = 1 - em((t - a - j * .12) / .35)
            dx = (-1 if not j else 1) * 700 * u
            loai = self.phim.vai(v["vai"])["loai"]
            k = {"nguoi": .92, SP: min(.8, 420 / (self.phim.sp[0][1] + 90))}.get(loai, 1.5)
            nd = r(x0 - (600 if not j else 0), -400, 1140, 2700, V.G(*mau), 0, 0) + "".join(f_(f"M{x0 + 40 + (i % 4) * 130},{520 + i * 74} l24,24 l-24,24 l-24,-24Z", "#fff", .28) for i in range(16))
            nd += e(x0 + 270, 1470, 200, 30, O, 0, o=.2) + self.dat({**v, "mood": v.get("mood") or ("cuoi" if j else "buon"), "lam": v.get("lam") if v.get("lam") in ("nhay", "rung", "lac") else ""}, x0 + 270, 1470, k, t)
            tj = a + .3 + j * .45
            nd += g(V.tick(.62) if j else V.cheo(.32), x0 + 270, 690, nay((t - tj) / .3))
            self.keu(tj, "ding" if j else "sai")
            if chu_[j]:
                nd += g(bang(chu_[j].upper(), 60, vien, rong=470), x0 + 270, 1590, nay((t - tj) / .3), -2 if j else 2)
            s += f'<g transform="translate({dx:.1f} 0)">{nd}</g>'
        return s + r(534, -400, 12, 2700, "#fff", 0, 6), [(a, 540, 960, 1.0), (b, 540, 960, 1.03)]

    def m_bang_tin(self, t):
        a, b, ds = self.a, self.b, self.c["chu"]
        cao = 150 + 150 * len(ds)
        y0 = 1120 - cao / 2 - (90 if self.ai else 0)
        s = l(f"M260,{y0 + cao} L200,{self.chan + 20} M820,{y0 + cao} L880,{self.chan + 20}", 34) + l(f"M260,{y0 + cao} L200,{self.chan + 20} M820,{y0 + cao} L880,{self.chan + 20}", 18, "#d98a4a")
        s += r(110, y0, 860, cao, V.G("#f2b277", "#b9743f"), 30, 10) + r(144, y0 + 34, 792, cao - 68, V.G("#2f7a5e", "#1c5240"), 12, 8)
        for j, d in enumerate(ds):
            tj = self.T(d, 0) if D._tim(d, self.phim.plan["words"], self.c["tu"], self.c["den"]) is not None else a + .25 + j * (b - a - .6) / len(ds)
            size = min(74, 74 * 620 / B.rong_chu(d, 74))
            y, d = y0 + 124 + j * 150, d[:1].upper() + d[1:]
            s += g(e(216, y - 14, 34, 34, "#ffe06a", 7) + chu(str(j + 1), 216, y + 4, 48, O) + chu(d, 276, y + 8, size, "#fff", "start"), 0, 0, 1, 0, None, cl((t - tj) / .2))
            self.keu(tj, "pop")
        if self.ai:
            v = self.ai[0]
            ng = self.phim.vai(v["vai"])["loai"] == "nguoi"
            s += self.dat({**v, "dang": v.get("dang") or "chi"}, 790, self.chan + 70, .5 if ng else .62 if v["vai"] == SP else .95, t)
        return s, [(a, 540, 1080, 1.0), (b, 540, 1070, 1.05)]

    def m_hoi(self, t):
        """Câu hỏi cho người xem: người chính nhìn thẳng, khung bình luận bật lên từng dòng đang gõ."""
        a, b, v = self.a, self.b, self.ai[0]
        s = g(self.ve(v, t, self.mood(v, t, "cuoi"), nhin=(0, 0)), 540, self.chan, 1.0)
        self.keu(a + .25, "pop")
        o = r(-330, -170, 660, 340, "#ffffff", 46, 10) + g(chu("Còn bạn thì sao?", 0, 0, 58, O), 0, -92)
        for j, (mau, rong) in enumerate((("#ff9fb0", 300), ("#7fc4ff", 210))):   # hai người đang gõ câu trả lời
            tj = a + .55 + j * .4
            self.keu(tj, "pop")
            cham = "".join(e(-150 + q * 46, 8 * sin(t * 9 - q * .9), 13, 13, "#8a86a8", 0) for q in range(3))
            o += g(e(-262, 0, 34, 34, mau, 7) + e(-262, -8, 11, 11, "#fff", 0) + p("M-282,20 Q-262,-2 -242,20Z", "#fff", 0) + r(-212, -34, rong, 68, "#eef0fa", 34, 0) + cham, 0, -14 + j * 92, nay((t - tj) / .3))
        self.them = g(o, 540, 1385 + 6 * sin(t * 2.2), nay((t - a - .2) / .35))
        return s, [(a, 540, 1010, 1.1), (b, 540, 1000, 1.18)]

    def m_gio_hang(self, t):
        a, b = self.a, self.b
        nguoi = next((v for v in self.ai if self.phim.vai(v["vai"])["loai"] == "nguoi"), {"vai": self.phim.chinh()})
        s = g(self.ve({**nguoi, "noi": 1}, t, self.mood(nguoi, t, "cuoi"), nguoi.get("dang") or "vay"), 610, 1500, 1.0)
        for v, x in zip([v for v in self.ai if v["vai"] not in (SP, nguoi["vai"])][:1], (170,)):
            s += g(self.ve(v, t, self.mood(v, t, "cuoi"), "vay"), x, 1420 - abs(sin(t * 6)) * 30, 1.0)
        k, trong = nay((t - a - .05) / .35), ""
        for j, sp in enumerate(self.phim.sp[:2] if len(self.phim.sp) > 1 and self.phim.sp[1][4] else self.phim.sp[:1]):
            z = min(520 / sp[2], 400 / sp[1])
            trong += g(sp[0], (-120 if j else 60 if len(self.phim.sp) > 1 else 0), -150 - sp[2] * z / 2, z, -8 if j else 5)
        s += e(540, 1700, 330, 46, O, 0, o=.25) + g(V.tui(trong), 500, 1560, .95 * k)
        self.keu(a + .05, "lung_linh")
        tl = self.luc(.4)
        self.keu(tl, "bup")
        d = 26 * sin(t * 10)
        self.them = g(p("M150,-190 L60,-60 L120,-20 L-150,110 L-120,-180 L-50,-130 L50,-270Z", V.G("#ff5b6e", "#c81f3c"), 12), 262 - d, 1560 + d, 1.0 * nay((t - tl) / .35), 8)   # vẽ đứng yên trên màn hình, máy quay tới gần cũng không bị cắt
        return s, [(a, 540, 1060, 1.0), (b, 540, 1080, 1.06)]

    # --- ghép cảnh --------------------------------------------------------------------------

    def quay_may(self, t) -> tuple:
        """(hình trong thế giới của cảnh, góc máy, hình đứng yên trên màn hình)"""
        self.them = ""
        s, may = getattr(self, "m_" + self.c["man"])(t)
        if self.c["man"] not in (*FULL, "so_sanh", "nam_ngu"):   # hàng ghế che chân, đèn đường chạy qua cửa sổ
            ghe = BC.mau_ghe(self.phim.plan.get("bo"))
            if self.c.get("do_xe") and self.c["nen"] in XS.DUONG:   # người chạy xe máy: xe của họ dựng ngay cạnh
                s = g(XS.xe_may(("#ff6b5e", "#6fc3ff", "#8fe07a", "#ffb347")[int((self.phim.plan.get("bo") or {}).get("so", 0)) % 4]), 250 if len(self.ai) < 2 else 540, self.chan - 230, .95) + s
            s = (V.SAU[self.c["nen"]](t, ghe) if self.c["nen"] in V.SAU else "") + s + (V.TRUOC[self.c["nen"]](t, ghe) if self.c["nen"] in V.TRUOC and self.c["man"] not in ("nhan_tin", "soi_vao") else "")
        if self.c.get("bien") and not self.trong_nha:   # bảng tên của bối cảnh không nằm chồng lên phụ đề
            day = 520 if self.c["nen"] in ("pho", "dem", "hem", "vuon", "nga_tu") else 545
            may = [(q[0], q[1], q[2] + (max(0, 960 + (day - q[2]) * q[3] - 250) / q[3] if self.c["man"] != "mo_canh" or k > 1 else 0), q[3]) for k, q in enumerate(may)]
        x, y, z = quay(may, t)
        x, y = x + 5 * sin(t * 1.1) / z, y + 4 * sin(t * 1.4) / z
        if self.c["nen"] in BC.XE and self.c["man"] not in FULL:
            y += 3 * sin(t * 21) + 2 * sin(t * 13)   # xe chạy rung nhẹ
        tren = self.them
        bang_ = self.c["bang"]
        for j, q in enumerate(bang_):
            tj = self.T(q.get("luc") or "", .2 + j * .3)
            self.keu(tj, "pop")
            nen, mau = MAU_BANG[q["mau"]]
            if self.c["man"] in ("khoe", "thanh_phan", "cam_dung", "can_canh"):
                x_, y_, qq, co = ((540, 610, -3, 92), (300, 1640, 3, 70), (790, 1560, -4, 70))[j] if self.c["man"] in ("khoe", "can_canh") else ((540, 1650, -3, 78), (540, 1520, 3, 66), (540, 1390, -2, 66))[j]
            else:
                x_, y_, qq, co = 540, (1650 if self.c.get("nen") and not self.trong_nha or self.c["man"] in ("so_sanh", "bang_tin", "lam_sai", "lam_dung", "giat_minh", "nam_ngu") else 560) + (j * 130 if self.trong_nha else -j * 130), -3 + 6 * (j % 2), 84
            het = self.T(bang_[j + 1].get("luc") or "", .2 + (j + 1) * .3) if j + 1 < len(bang_) and self.c["man"] not in ("khoe", "thanh_phan", "cam_dung", "can_canh") else 1e9
            nua = min(430, (B.rong_chu(q["chu"], co) + co * .9) / 2) + 24
            x_ = max(nua, min(W - nua, x_))
            tren += g(bang(q["chu"], co, nen, mau, 860), x_, y_, nay((t - tj) / .3) * (1 - em((t - het) / .15)), qq)
        for j, q in enumerate(self.c.get("nhac") or []):   # thứ được gọi tên trong câu mà cảnh chưa có
            tj = self.T(q["luc"], .3 + .2 * j)
            self.keu(tj, "pop")
            v = self.phim.vat({"loai": q["vai"], **({"mau": q["mau"]} if q.get("mau") else {})}, "cuoi" if not q.get("cam") else "buon", t, "vay", False)
            k = nay((t - tj) / .35)
            mot = [v["vai"] for v in self.ai if self.phim.vai(v["vai"])["loai"] == "nguoi"]
            y0 = 1500 if self.c["man"] == "can_canh" else 1590 if self.c["man"] == "nhan_tin" and not j else 1400 if not j and mot else (780, 860, 1240)[j]   # đừng che mặt người, đừng che chỗ đang soi
            tren += g(e(0, 0, 190, 190, "#fff", 10) + g(v, 0, 0, .8) + (V.cheo(.55) if q.get("cam") else ""), (840, 250, 820)[j], y0 + 8 * sin(t * 3 + j), .92 * k, 4 * sin(t * 2.4 + j))
        return s, (x, y, z), tren


# --- cả phim ---------------------------------------------------------------------------------

FULL = ("khoe", "thanh_phan", "can_canh")   # đứng trên nền tia sáng
TIA = {"vang": ("#ffe58a", "#f7a823"), "ngoc": ("#a9ecdf", "#3fb7b0"), "hong": ("#ffd0de", "#f0709a"), "tim": ("#dccfff", "#8d6fe0"), "xanh_duong": ("#bfe6ff", "#4a9fe0"), "xanh_la": ("#c8f2b8", "#5cb86a"), "cam": ("#ffd9a8", "#f08a3c"), "do": ("#ffc0b8", "#e8606a"), "xam": ("#e4e2f0", "#9a96b8"), "da": ("#ffe0c8", "#e89a78")}
VUT = 0.1    # giây nhoè ngang khi chuyển cảnh


for _k in ("chay_xe", "mo_cop", "cam_sac", "ron_ren"):
    setattr(Canh, "m_" + _k, getattr(XS, "m_" + _k))


class PhimTruyen:
    def __init__(self, plan: dict):
        self.plan, self.dai, self._nen = plan, plan["dai"], {}
        B.But.vien = B.But.mem = True
        self._do = ()
        B.But.truyen = lambda mood, t, talk: NV.mat_vat(mood, t, talk, self._do) if V.NET[0] else V.mat_vat(mood, t, talk, self._do)
        self.sp = [self._dan_san_pham(q) for q in sorted(plan["anh"], key=lambda q: bool(q.get("khung")))]   # ảnh đã tách nền đứng trước
        self.anh_that, self._mau_sp = self.sp, {}
        V.NET[0] = plan.get("net") or ""
        B.PIN[0] = bool(plan.get("la_sac"))
        if plan.get("bo") and not self.sp[0][4]:   # chỉ có ảnh quảng cáo: nhân vật là hình vẽ hoặc hộp hàng, tấm ảnh chỉ đưa ra ở cảnh khoe
            V.DEF.clear()
            self.sp = [self._thay_anh(q) for q in self.sp[:1]]
            self._mau_sp = dict(V.DEF)   # dải màu của hình thay thế, khung nào cũng cần
        self._ve = {k: D.uri(f, 500) for k, f in (plan.get("ve") or {}).items()}
        self.ra_mat = {}
        for i, c in enumerate(plan["canh"]):
            for v in c.get("ai") or []:
                self.ra_mat.setdefault(v["vai"], i)
        self.canh = [Canh(c, i, self) for i, c in enumerate(plan["canh"])]
        self.het_bia = BIA.het(plan)   # khung tiêu đề đứng trước, cảnh đầu diễn ngay sau đó
        if self.het_bia:
            self.canh[0].a = self.het_bia
        self.moc = [c.a for c in self.canh]
        self.cum = self._cum()
        self.lich = CC.lich(self)
        co = [i for i, c in enumerate(plan["canh"]) if c["man"] in CO_SP and c["man"] != "gio_hang" and (c["man"] != "cam_sac" or c.get("tot"))]
        self.mac_tu = co[0] + (plan["canh"][co[0]]["man"] == "cuu") if co else len(plan["canh"])
        self.mac = None
        if (loai := plan.get("cach_dung")) and not (loai == "vay" and plan["vai"][self.chinh()].get("kieu") in ("nam", "ong", "ban_nam")):
            self.mac = next((m for q in plan["anh"][:4] if (m := self._do_mac(q, loai))), None)

    # --- vai ---

    def vai(self, ma) -> dict:
        return {"loai": SP} if ma == SP else self.plan["vai"].get(ma) or {"loai": "nguoi", "kieu": self.plan.get("nguoi") or "nu"}

    def chinh(self) -> str:
        """Người chính của phim."""
        vai = self.plan["vai"]
        return "chinh" if vai.get("chinh", {}).get("loai") == "nguoi" else next((k for k, v in vai.items() if v["loai"] == "nguoi"), "chinh")

    def hop_giong(self, vai) -> bool:
        """Miệng chỉ mấp máy theo lời khi giọng đọc hợp với người đó: giọng nam không ra từ miệng cô gái."""
        gt = self.plan.get("gioi_giong")
        return not gt or vai.get("kieu") in {"nam": ("nam", "ban_nam", "ong"), "nu": ("nu", "ban_nu", "ba", "be")}[gt]

    def vat(self, vai, mood, t, dang="", chan=True, di=0.0, talk=0.0) -> str:
        """Đồ vật có mặt; dang None là không có tay. Tâm: có chân thì chân ở y = 0 khi dời -74; không thì tâm ở gốc."""
        if vai["loai"] == "ve":
            if vai.get("ma") not in self._ve:
                return ""
            u, w, h = self._ve[vai["ma"]]
            than = D.anh(u, w, h)
        else:
            f, w, h, _, co_mat = B.VAT[vai["loai"]]
            kw = {"mau": vai["mau"]} if vai.get("mau") else {}
            self._do = tuple(vai.get("do") or ())
            than = f(mood=mood or "vui", t=t, talk=talk, **kw) if co_mat else f(t=t, **kw)
        q = 330 / max(w * .85, h)
        w, h, than = w * q, h * q, g(than, 0, 0, q)
        if dang is None:
            dau = next((x for x in vai.get("do") or () if x in V.TREN_DAU), None)
            return than + (g(V.do_dau(dau, min(260, max(130, w * .62))), 0, -h * .41) if dau else "")
        return g(V.o_vat(than, w, h, t, vai.get("do") or (), dang, chan, di), 0, -h / 2 if chan else 0)

    def anh_sp(self, cao) -> str:
        a, w, h, *_ = self.sp[0]
        k = min(cao / h, cao * .95 / w)
        return g(a, 0, 0, k)

    def _dan_san_pham(self, q) -> tuple:
        """Ảnh thật thành nhãn dán viền trắng: (hình quanh gốc, ngang, cao, đỉnh để đội mũ, đã tách nền không)."""
        import base64

        import cv2
        import numpy as np
        from PIL import Image

        tach = not q.get("khung")
        im = Image.open(q["file"])
        im = im.convert("RGBA")
        if not tach:
            im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
        im.thumbnail((760, 900), Image.LANCZOS)
        a, m = np.asarray(im), 26
        a = cv2.copyMakeBorder(a, m, m, m, m, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0)).copy()
        if not tach:
            a[:, :, 3] = cv2.copyMakeBorder(np.full(im.size[::-1], 255, np.uint8), m, m, m, m, cv2.BORDER_CONSTANT, value=0)
        al = a[:, :, 3]

        def no_ra(px):
            return cv2.GaussianBlur(cv2.dilate((al > 90).astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * px + 1, 2 * px + 1))), (3, 3), 0)
        ra = np.zeros_like(a, np.float32)
        for lop, mau in ((no_ra(22), (30, 23, 66)), (no_ra(15), (255, 255, 255)), (al, None)):
            o = lop[..., None].astype(np.float32) / 255
            ra[..., :3] = (a[..., :3] if mau is None else np.float32(mau)) * o + ra[..., :3] * (1 - o)
            ra[..., 3:] = 255 * (o + ra[..., 3:] / 255 * (1 - o))
        ok, png = cv2.imencode(".png", cv2.cvtColor(ra.clip(0, 255).astype(np.uint8), cv2.COLOR_RGBA2BGRA))
        h0, w0 = al.shape
        k = min(600 / h0, 500 / w0)
        w, h = w0 * k, h0 * k
        hang = np.flatnonzero(al.max(1) > 90)
        cot = np.flatnonzero(al[hang[0]:hang[0] + max(4, int(h0 * .05))].max(0) > 90)
        dinh = ((cot[0] + cot[-1]) / 2 * k - w / 2, hang[0] * k - h / 2, (cot[-1] - cot[0]) * k)
        ngang = np.flatnonzero(al[int(h0 * .44):int(h0 * .5)].max(0) > 90)   # tay và chân bám vào chỗ có hình, không bám khung ảnh
        doc = [np.flatnonzero(al[:, int(w0 / 2 + d * min(w * .21, 74) / k)] > 90) for d in (-1, 1)]
        if tach and len(ngang) and all(len(q) for q in doc):
            dinh = (*dinh, ngang[0] * k - w / 2 + 14, ngang[-1] * k - w / 2 - 14, *(q[-1] * k - h / 2 - 12 for q in doc))
        s = D.anh("data:image/png;base64," + base64.b64encode(png.tobytes()).decode(), w, h)
        if tach and D.cat_day(q["file"]):   # ảnh gốc bị cụt đáy: quấn một dải nơ che vết cắt
            s += r(-w * .54, h / 2 - h * .13, w * 1.08, h * .13, "#e8558a", 14, 8) + l(f"M{-w * .5:.0f},{h / 2 - h * .095:.0f} H{w * .5:.0f}", 6, "#ffc2d6")
        return s, w, h, dinh, tach

    def _thay_anh(self, q) -> tuple:
        if self.plan.get("la_sac"):
            s, w, h = g(XS.cap_sac(mood="cuoi"), 0, 0, .8), 440 * .8, 620 * .8
        else:
            s, w, h = XS.hop_hang(*q[:3])
        return s, w, h, (0, -h / 2 + 10, w * .5), False

    @staticmethod
    def _do_mac(q, loai):
        """Ảnh sản phẩm cắt sát để mặc, đội, đeo lên người. None khi ảnh chưa tách nền hoặc hình không hợp để mặc."""
        import base64

        import cv2
        import numpy as np
        from PIL import Image

        if q.get("khung"):
            return None
        im = Image.open(q["file"]).convert("RGBA")
        im.thumbnail((700, 900), Image.LANCZOS)
        a = np.asarray(im)
        co = a[..., 3] > 90
        if co.mean() < .02:
            return None
        y, x = np.flatnonzero(co.any(1)), np.flatnonzero(co.any(0))
        a, co = a[y[0]:y[-1] + 1, x[0]:x[-1] + 1], co[y[0]:y[-1] + 1, x[0]:x[-1] + 1]
        h, w = co.shape
        if not {"ao": .6 < w / h < 1.7, "vay": .25 < w / h < 1.0, "mu": .8 < w / h < 2.6, "tui": .5 < w / h < 2, "co": .6 < w / h < 3.2}[loai] or co.mean() < (.42 if loai in ("ao", "vay", "tui") else .3):
            return None
        rong = np.array([np.flatnonzero(d)[-1] - np.flatnonzero(d)[0] if d.any() else 0 for d in co])   # bề ngang từng hàng: đoán tay dài, tay ngắn hay sát nách
        vai_, duoi = rong[:max(1, int(h * .4))].max(), rong[int(h * .75):].max()
        ong = "khong" if vai_ / h < (.42 if loai == "vay" else .72) else "ngan" if (loai == "vay" or vai_ > duoi * 1.18) else "dai"
        m = np.median(a[co][:, :3].astype(np.float32), 0)   # tay áo cùng màu vải
        hex_ = lambda c: "#" + "".join(f"{int(max(0, min(255, v))):02x}" for v in c)   # noqa: E731
        ok, png = cv2.imencode(".png", cv2.cvtColor(a, cv2.COLOR_RGBA2BGRA))
        return {"anh": D.anh("data:image/png;base64," + base64.b64encode(png.tobytes()).decode(), w, h), "w": w, "h": h, "loai": loai, "tay": ong, "mau": (hex_(m * 1.12 + 10), hex_(m * .74))}

    # --- âm thanh, phụ đề ---

    def noi(self, t) -> float:
        env, k = self.plan["env"], int(t * 100)
        return min(1, max(env[max(0, k - 2):k + 3], default=0) * 1.1) if env else 0

    def su_kien(self) -> list:
        for c in self.canh:
            c.quay_may((c.a + c.b) / 2)
        out = [q for c in self.canh for q in c.sk if c.a - .5 <= q[0] < c.b]
        return out + [(c.a - .06, "vut") for c in self.canh[1:] if self.vut(c.i)] + ([(.02, "bup"), (self.het_bia - .06, "vut")] if self.het_bia else [])

    def _cum(self) -> list:
        """Phụ đề từng cụm 1 đến 3 chữ, ngắt ở dấu câu và không cắt đôi từ ghép."""
        out, cur, ws = [], [], self.plan["words"]
        for i, w in enumerate(ws):
            cur.append(w)
            sau = ws[i + 1]["text"] if i + 1 < len(ws) else ""
            het = re.search(r"[.!?…,;:]$", w["text"])
            ghep = sau and D.bot_dau(w["text"] + " " + sau) in D.TU_GHEP
            if het or not sau or len(cur) >= 3 and not ghep or len(cur) >= 2 and D.bot_dau(" ".join([sau, ws[i + 2]["text"] if i + 2 < len(ws) else ""])).strip(" .,!?") in D.TU_GHEP:
                out.append(cur)
                cur = []
        gon = []
        for c in out:   # một chữ lẻ cuối câu thì nhập vào cụm trước
            if gon and len(c) == 1 and len(gon[-1]) < 4 and not re.search(r"[.!?…,;:]$", gon[-1][-1]["text"]) and c[0]["start"] - gon[-1][-1]["end"] < .2:
                gon[-1] += c
            else:
                gon.append(list(c))
        self.cum0 = [c[0]["start"] for c in gon]
        return gon

    def phu_de(self, t) -> str:
        i = bisect.bisect_right(self.cum0, t + .04) - 1
        if i < 0 or t > self.cum[i][-1]["end"] + .35:
            return ""
        c = self.cum[i]
        ts = [w["text"].rstrip(",;:") for w in c]
        rong, cach = [B.rong_chu(x, 76) for x in ts], 20
        tw = sum(rong) + cach * (len(c) - 1)
        s, x = r(-tw / 2 - 34, -66, tw + 68, 112, "#101c3f", 30, 7, "#ffffff", .96), -tw / 2
        for w, q, chu_ in zip(c, rong, ts):
            on = t >= w["start"] - .03
            s += chu(chu_, x, 20, 76, "#ffe06a" if on and t < w["end"] + .05 else "#fff" if on else "#8fa0cf", "start")
            x += q + cach
        return g(s, 540, 330, (.86 + .14 * nay((t - c[0]["start"] + .04) / .16)) * min(1, 960 / (tw + 68)))

    # --- nền và ghép ---

    def _nen_khoa(self, c) -> str:
        return "|".join((c.get("nen") or "", c.get("mau") or "", c.get("bien") or "", str((self.plan.get("bo") or {}).get("so", "")), V.NET[0], "duong" * (c.get("man") == "chay_xe")))

    def mang_nen(self, c):
        """Bối cảnh vẽ sẵn, cất ra file để các tiến trình dùng chung một bản trong bộ nhớ."""
        import cv2
        import numpy as np

        k = self._nen_khoa(c)
        if k not in self._nen:
            f = os.path.join(self.plan.get("kho_nen") or "/tmp", "nen-" + hashlib.sha1(k.encode()).hexdigest()[:16] + ".npy")
            if not os.path.exists(f):
                giu = dict(V.DEF)
                V.DEF.clear()
                anh = NV.anh_nen(c["nen"], int((self.plan.get("bo") or {}).get("so", 0)), c.get("man") or "")
                s = "" if anh else BC.ve_nen(c["nen"], MAU.get(c.get("mau")) if c.get("mau") else None, c.get("bien") or "", self.plan.get("bo"))
                a = cv2.imread(anh) if anh else cv2.imdecode(np.frombuffer(self._png(s, "-300 -300 1700 2700", int(1700 * NZ)), np.uint8), cv2.IMREAD_COLOR)
                V.DEF.clear()
                V.DEF.update(giu)
                tam = f"{f}.{os.getpid()}.npy"
                np.save(tam, cv2.cvtColor(a, cv2.COLOR_BGR2RGB))
                os.replace(tam, f)
            self._nen[k] = np.asarray(np.load(f, mmap_mode="r"))
        return self._nen[k]

    def chuan_bi(self):
        for c in self.plan["canh"]:
            if c["man"] not in (*FULL, "so_sanh"):
                self.mang_nen(c)

    @staticmethod
    def _png(s, khung, rong) -> bytes:
        return D.anh_khung(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="{khung}"><defs>{"".join(V.DEF.values())}</defs>{s}</svg>', rong)

    def vut(self, i) -> bool:
        """Cảnh i có bắt đầu bằng cú lia máy không: khi đổi bối cảnh, trừ lúc chui vào bên trong."""
        if not 0 < i < len(self.canh):
            return False
        a, b = self.canh[i - 1].c, self.canh[i].c
        return a["man"] != "soi_vao" and (self._nen_khoa(a) != self._nen_khoa(b) or b["man"] in FULL)

    def anh(self, n: int):
        """Khung hình n, mảng RGB."""
        import cv2
        import numpy as np

        t = n / FPS
        i = max(0, bisect.bisect_right(self.moc, t + 1e-6) - 1)
        c = self.canh[i]
        V.DEF.clear()
        V.DEF.update(self._mau_sp)
        B.PIN[1] = i < self.mac_tu
        if t < self.het_bia - 1e-6:
            s = BIA.khung(self, t)
            a = cv2.cvtColor(cv2.imdecode(np.frombuffer(self._png(s, f"0 0 {W} {H}", W), np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
            return cv2.blur(a, (91, 1)) if self.het_bia - t < VUT * .7 else a
        s, (x, y, z), tren = c.quay_may(t)
        nen = None
        if c.c["man"] in FULL:
            s = V.tia(*TIA.get(c.c.get("mau") or "", TIA[("vang", "ngoc", "hong", "xanh_duong", "tim")[i % 5]]), t * .15, 540, 1130) + s
        elif c.c["man"] != "so_sanh":
            k = z / NZ
            nen = cv2.warpAffine(self.mang_nen(c.c), np.float32([[k, 0, 540 - (x + 300) * z], [0, k, 960 - (y + 300) * z]]), (W, H), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        s = f'<g transform="translate(540 960) scale({z:.4f}) translate({-x:.2f} {-y:.2f})">{s}</g>'
        if c.c["man"] == "soi_vao" and (q := cl((t - c.b + .3) / .3)) > 0:
            s += e(540, 960, 1300 * q * q, 1300 * q * q, "#3a1428", 0)
        if i and self.canh[i - 1].c["man"] == "soi_vao" and (q := em((t - c.a) / .4)) < 1:
            a = 1250 * q
            s += f'<path d="M-10,-10 H1090 V1930 H-10Z M{540 - a:.0f},960 a{a:.0f},{a:.0f} 0 1 0 {2 * a:.0f},0 a{a:.0f},{a:.0f} 0 1 0 {-2 * a:.0f},0Z" fill="#3a1428" fill-rule="evenodd"/>'
        ghi = self.plan.get("ghi_chu")
        s += tren + self.phu_de(t) + (chu(ghi, 540, 432, 28, "#fff", "middle", O, 7) if ghi else "")
        im = cv2.imdecode(np.frombuffer(self._png(s, f"0 0 {W} {H}", W), np.uint8), cv2.IMREAD_UNCHANGED)
        if im.shape[2] == 3:
            ra = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
        else:
            ra = cv2.cvtColor(im, cv2.COLOR_BGRA2RGB)
            a = cv2.cvtColor(im[..., 3], cv2.COLOR_GRAY2RGB)
            ra = cv2.multiply(ra, a, scale=1 / 255)
            if nen is not None:
                ra = cv2.add(ra, cv2.multiply(nen, 255 - a, scale=1 / 255))
        if self.vut(i) and t - c.a < VUT or self.vut(i + 1) and c.b - t < VUT * .7:
            ra = cv2.blur(ra, (181 if abs(t - c.a) < .05 or c.b - t < .05 else 91, 1))
        return ra
