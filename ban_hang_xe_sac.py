"""Xe máy, ngã tư, điện thoại và dây sạc cho kiểu Truyện hài: nét vẽ, bốn màn diễn, và hình thay thế khi shop chỉ có ảnh quảng cáo.

ban_hang_truyen.py gắn các hàm m_* vào Canh. Quy tắc lúc nào dùng màn nào nằm trong soat() của ban_hang_kich.py.
"""
import random
import re
from math import cos, pi, sin

import ban_hang_boi_canh as BC
import ban_hang_hinh as B
import ban_hang_truyen_ve as V
import ban_hang_vi as VI
from ban_hang_truyen_ve import G, O, R, cl, e, em, f_, g, l, nay, no, p, r, tay

TOT, CU = ("#aeb6c6", "#6b7488", "#ff7a2f"), ("#efe2c0", "#b99f6a", "#8a7a5a")   # dây, tối, đầu cắm: dây của shop và dây cũ


# --- nét vẽ ---------------------------------------------------------------------------------

def dau_cam(c, den=0.0):
    """Đầu cắm hướng lên, đầu kim loại ở y = -150, đuôi dây ở gốc. den: đèn sáng 0 đến 1."""
    s = r(-30, -150, 60, 66, G("#ffffff", "#9aa3b8"), 14, 7) + r(-18, -150, 36, 12, c[2], 6, 0) + r(-46, -92, 92, 122, G(B.nhat(c[0], .35), c[1], True), 20, 8) + r(-24, 28, 48, 40, c[1], 10, 7)
    if den:
        s += e(0, -32, 60, 60, R("#ffe06a", "#ffe06a", .5, .5, .5, round(.7 * den, 2), 0), 0) + e(0, -32, 25, 25, "none", 8, "#ffc21f") + f_("M4,-50 L-12,-28 H-1 L-5,-13 L12,-36 H1Z", "#fff")
    return s


def cap_sac(mau="#aeb6c6", mood="", t=0.0, talk=0.0):
    """Cuộn dây sạc hai đầu cắm, có mặt ở giữa cuộn."""
    c = (mau, B.dam(mau, .4), TOT[2])
    s = "".join(e(0, 60, q, q * .92, "none", 44, O) + e(0, 60, q, q * .92, "none", 28, mau) for q in (178, 146)) + e(0, 60, 124, 114, G(B.nhat(mau, .75), B.nhat(mau, .35)), 8)
    s += l("M-128,-66 Q-150,-120 -112,-160 M128,-66 Q150,-120 112,-160", 44) + l("M-128,-66 Q-150,-120 -112,-160 M128,-66 Q150,-120 112,-160", 28, mau)
    return s + g(dau_cam(c), -104, -190, .84, -10) + g(dau_cam(c, .6 + .4 * sin(t * 5)), 104, -190, .84, 10) + (B.mat(mood, t, talk, .95, 56) if mood else "")


def xe_may(mau="#ff6b5e", mood="", t=0.0, talk=0.0, cop=0.0, trong="", chay=0.0):
    """Xe tay ga nhìn ngang, đầu xe bên phải. Bánh chạm đất ở y = 210. cop: yên mở 0 đến 1; trong: hình thò ra khỏi cốp, gốc ở miệng cốp."""
    c = (B.nhat(mau, .15), B.dam(mau, .22))
    s = e(0, 212, 300, 22, O, 0, o=.25)
    for x in (-190, 210):
        s += e(x, 130, 80, 80, "#2c2740") + e(x, 130, 44, 44, "#cfd6ea", 7) + "".join(l(f"M{x + 40 * cos(q):.0f},{130 + 40 * sin(q):.0f} L{x - 40 * cos(q):.0f},{130 - 40 * sin(q):.0f}", 6, "#7f88a8") for q in (t * 14 * chay, t * 14 * chay + pi / 2))
    s += l("M150,-190 L206,120", 30) + l("M150,-190 L206,120", 14, "#cfd6ea")                      # phuộc trước
    s += r(-250, -112, 250, 90, "#3b3560", 20, 8) + trong                                               # lòng cốp
    s += p("M-284,-60 C-290,40 -250,70 -190,60 L-96,60 C-40,96 60,96 110,70 L170,-150 L128,-170 C110,-60 70,10 30,10 C10,-10 6,-40 4,-70 L-250,-70Z", G(*c)) + l("M-250,-30 C-180,-14 -90,-10 -20,-30", 9, "#fff", .5)
    s += p("M112,-196 C190,-200 232,-120 226,-30 L176,20 L140,-20Z", G(*c)) + e(206, -150, 26, 32, R("#fff", "#ffe27a"), 7) + e(-272, -28, 14, 20, "#ff3b45", 6)
    s += l("M150,-190 L128,-262 L76,-250", 26) + l("M150,-190 L128,-262", 11, "#8a86a8") + l("M128,-262 L148,-330", 8) + e(152, -344, 28, 20, "#cfe6ff", 6)
    return s + g(p("M-256,6 C-268,-44 -230,-56 -190,-50 L-20,-46 C8,-44 14,-14 0,6Z", G("#5a5478", "#2c2740")), 0, -108, 1, 62 * cop) + (g(B.mat(mood, t, talk, .7, 0), 40, -20) if mood else "")


VI.THEM.update({"cap_sac": (cap_sac, 440, 620, "dây cáp sạc điện thoại (đổi mau)", 1), "xe_may": (xe_may, 620, 580, "xe máy tay ga nhìn ngang", 0)})
B.VAT.update({k: VI.THEM[k] for k in ("cap_sac", "xe_may")})


def hop_hang(anh, w, h):
    """Hộp hàng dán ảnh của shop ở mặt trước: dùng khi ảnh là tấm quảng cáo không tách được sản phẩm. (hình quanh gốc, ngang, cao)"""
    k = min(400 / w, 380 / h)
    W, H = w * k + 90, h * k + 120
    s = p(f"M{-W / 2},{-H / 2 + 60} L{-W / 2 + 46},{-H / 2} H{W / 2 - 46} L{W / 2},{-H / 2 + 60}Z", G("#ffe0ae", "#e0a968")) + r(-W / 2, -H / 2 + 60, W, H - 60, G("#f2bd80", "#c98444"), 12) + r(-34, -H / 2, 68, 60, "#ffe9b0", 4, 6)
    return s + g(anh, 0, 30, k), W, H


def nga_tu(m, ten):
    """Ngã tư đường phố: dãy nhà lùi xa, vạch qua đường, hai cột đèn đỏ, xe đang chờ."""
    bo = V.BO
    V.BO = {**bo, "so": bo.get("so", 3) + 71}
    s = V._troi() + V.may(200, 160, 1.2) + V.may(900, 90, 1.4) + g(V._nha_pho(), 0, -10)
    V.BO = bo
    s += r(-300, 1165, 1700, 50, G("#f3e3cf", "#cdb096"), 0) + r(-300, 1210, 1700, 1300, G("#77749a", "#413d66"), 0, 0) + p("M430,900 H650 L700,1210 H380Z", G("#8a87ab", "#77749a"), 0) + l("M540,930 V1200", 9, "#fff", .7, 'stroke-dasharray="34 26"')
    s += "".join(f_(f"M{x},1300 h70 l{(x - 505) * .12:.0f},130 h-86Z", "#fff", .8) for x in range(-260, 1300, 130)) + "".join(l(f"M540,{y} v70", 12, "#fff", .45) for y in range(1500, 2300, 130))
    for x, d in ((-20, 1), (1100, -1)):
        s += l(f"M{x},1250 V560 H{x + d * 150}", 26) + l(f"M{x},1250 V560 H{x + d * 150}", 12, "#8a86b8") + r(x + d * 150 - 48, 560, 96, 236, "#2c2740", 24, 8)
        s += "".join(e(x + d * 150, 604 + 74 * i, 28, 28, c, 5) + (e(x + d * 150, 604, 70, 70, R("#ff5b4a", "#ff5b4a", .5, .5, .5, .5, 0), 0) if not i else "") for i, c in enumerate(("#ff3b2f", "#6b5a2a", "#2a5a3c")))
    rd = random.Random(bo.get("so", 1))
    oto = lambda c: p("M-130,0 C-130,-50 -110,-56 -92,-60 L-58,-124 H58 L92,-60 C110,-56 130,-50 130,0 V44 H-130Z", G(c, B.dam(c, .3))) + p("M-72,-62 L-46,-108 H46 L72,-62Z", "#cfe6ff", 6) + e(-92, -16, 22, 18, "#fff3a8", 6) + e(92, -16, 22, 18, "#fff3a8", 6) + r(-104, 34, 44, 40, "#2c2740", 10, 6) + r(60, 34, 44, 40, "#2c2740", 10, 6) + r(-40, 6, 80, 26, "#fff", 5, 5)   # noqa: E731
    c1, c2 = rd.sample(["#ff8a5c", "#6fc3ff", "#8fe07a", "#ffd45e", "#c9a5ff"], 2)
    return s + g(oto(c1), 250, 1190, .9) + g(oto(c2), 850, 1196, .95)


V.NEN["nga_tu"] = (nga_tu, "ngã tư đường phố có đèn đỏ, ô tô đang chờ")
BC.NGOAI.add("nga_tu")
BC.DOI_THUONG.add("nga_tu")
DUONG = {"pho", "dem", "nga_tu"}


# --- màn diễn (self là một Canh) ---------------------------------------------------------------

def _lai(self, v, t, i, k, x, y, mood=None):
    """Một vai lái xe về phía người xem, bánh chạm đất ở y."""
    vai = self.phim.vai(v["vai"])
    q = 2.4 * sin(t * 5 + i)
    m = mood or self.mood(v, t, "vui")
    if vai["loai"] == "nguoi":
        s = V.nguoi_di_xe(vai["kieu"], i, m, t, vai.get("dien"), self.phim.noi(t) if self.phim.hop_giong(vai) and not i else 0)
    else:
        tay_ = "".join(tay(f"M{d * 90},20 Q{d * 126},60 {d * 104},86", O, 14, 0) + e(d * 106, 84, 20, 18, "#fff", 6) for d in (-1, 1))
        than = self.phim.anh_sp(330) if v["vai"] == "san_pham" else self.phim.vat({**vai, "do": [*(vai.get("do") or []), *([] if set(vai.get("do") or []) & V.TREN_DAU else ["mu_bao_hiem"])]}, m, t, None, False)
        s = V.xe(i, t) + g(than, 0, -170 + 4 * sin(t * 14), .95) + g(tay_, 0, -130)
    return g(s, x, y - 196 * k, k, q)


def m_chay_xe(self, t):
    a, b, ai = self.a, self.b, self.ai[:3]
    s = "".join(f_(f"M{540 - 9 - 34 * u:.0f},{1250 + 700 * u * u:.0f} h{18 + 68 * u:.0f} l{8 * u:.0f},{20 + 120 * u:.0f} h{-(18 + 84 * u):.0f}Z", "#fff", .75) for u in [((t * 1.5 + i / 5) % 1) for i in range(5)])   # vạch đường trôi về phía mình
    cho = {1: (), 2: ((800, 1420, 1.0),), 3: ((840, 1410, .95), (250, 1390, .8))}[len(ai)]
    for j, (v, (x, y, k)) in reversed(list(enumerate(zip(ai[1:], cho), 1))):
        s += _lai(self, v, t, j, k + .06 * sin(t * 2 + j), x, y + 12 * sin(t * 3))
    x = 540 if len(ai) == 1 else 420
    s += _lai(self, ai[0], t, 0, 1.75, x + 26 * sin(t * 1.7), 1690)
    s += "".join(l(f"M{x0},{700 + i * 190 + 40 * sin(i)} h{d * (90 + 60 * ((t * 3 + i * .4) % 1)):.0f}", 12, "#fff", round(.75 * (1 - (t * 3 + i * .4) % 1), 2)) for x0, d in ((60, 1), (1020, -1)) for i in range(4))
    self.keu(a, "dong_co")
    if len(ai) > 1:
        self.keu(a + .4, "coi")
    return s, [(a, 540, 1170, 1.0), (b, 520, 1190, 1.12)]


def m_mo_cop(self, t):
    """Dựng xe, mở yên lấy đồ trong cốp. Vai 2 là món đồ lấy ra."""
    a, b, v = self.a, self.b, self.ai[0]
    tl = min(self.luc(.35), a + .8)
    mo, u = nay((t - tl) / .35), nay((t - tl - .2) / .4)
    do = next((q for q in self.ai[1:] if self.phim.vai(q["vai"])["loai"] != "nguoi"), None)
    hinh = self.phim.anh_sp(300) if do and do["vai"] == "san_pham" else self.phim.vat(self.phim.vai(do["vai"]), self.mood(do, t, "vui"), t, None, False) if do else ""
    trong = g(hinh, -130, 10 - 300 * u, .8, 5 * sin(t * 5)) if hinh and t > tl + .2 else ""
    s = g(self.ve(v, t, self.mood(v, t, "lo") if t < tl + .3 else v.get("mood2") or self.mood(v, t, "ngac"), nhin=(-.7, .6), lich=[(a - 1, "chi_xuong"), (tl + .3, "moi")]), 790, self.chan - 30, .95)
    s += g(xe_may(("#ff6b5e", "#6fc3ff", "#8fe07a", "#ffb347")[int((self.phim.plan.get("bo") or {}).get("so", 0)) % 4], "", t, cop=mo, trong=trong), 370, self.chan - 230, 1.15) + no(220, self.chan - 420, (t - tl) / .4, "#ffe06a", 9, 170)
    self.keu(tl, "bup")
    if hinh:
        self.keu(tl + .25, "pop")
    return s, [(a, 540, 1110, 1.06), (tl, 540, 1120, 1.07), (b, 540, 1130, 1.13)]


def m_ron_ren(self, t):
    """Cả nhóm nín thở, nhón chân đi ngang từng bước một. Chuyện về sạc thì có cái điện thoại đang cắm dây nằm trên ghế phía trước."""
    a, b, ai, s = self.a, self.b, self.ai[:3], ""
    nhip = (t - a) * 2.6
    buoc = int(nhip) + em((nhip % 1) / .45)   # bước một cái rồi khựng lại
    x0 = 560 if len(ai) > 1 else 420
    for j, v in reversed(list(enumerate(ai))):
        x = x0 - j * 330 + buoc * 34 - 60
        s += g(self.ve(v, t * .25 + j * .2, "lo", "bit_mui", di=.7, nhin=(.9, .5)), x, self.chan - 34 - 26 * sin(pi * min(1, (nhip % 1) / .45)) + (0, -60, 10)[j], .92 if j != 1 else .86, 4)
    if B.PIN[0]:
        s += r(700, 1560, 330, 44, G("#d99a5e", "#a86a3a"), 16, 8) + "".join(l(f"M{x},1604 V1790", 24, O) + l(f"M{x},1604 V1786", 12, "#a86a3a") for x in (740, 990))
        s += l("M865,1560 C865,1640 980,1660 1010,1760 S1060,1900 1200,1880", 34) + l("M865,1560 C865,1640 980,1660 1010,1760 S1060,1900 1200,1880", 20, CU[0])
        s += g(B.dien_thoai(mood="lo", t=t), 865, 1400 + 3 * sin(t * 40), .6, 7)
    for i in range(int((b - a) * 2.6) + 1):
        if i % 2 == 0 and a + i / 2.6 < b - .2:
            self.keu(a + i / 2.6, "rinh" if not i else "pop")
    return s, [(a, 540, 1120, 1.0), (b, 540, 1170, 1.1)]


def het_pin(t, tt):
    """Cục pin đỏ nhấp nháy trên đầu người: người cũng hết pin."""
    return g(r(-92, -48, 176, 96, "#fff", 22, 11) + r(86, -20, 24, 40, O, 8, 0) + r(-74, -30, 34, 60, "#ff3d4f", 10, 0, o=1 if sin(t * 9) > -.2 else .15), 0, 0, nay((t - tt) / .3), 3 * sin(t * 4))


def m_cam_sac(self, t):
    """Màn hình điện thoại đang cắm dây. "tot": pin lên đầy; không thì pin đứng im một vạch, hoặc tắt nguồn."""
    a, b = self.a, self.b
    tot, tat = self.c.get("tot"), self.c.get("tat")
    cam = a + .1 + .35 * min(1, (b - a) / 3)
    tl = max(cam + .25, self.luc(.55))
    u = em((t - a) / (cam - a))
    c = TOT if tot else CU
    pin = (.15 + .85 * em((t - cam) / max(.5, min(1.4, b - cam - .3)))) if tot else .15
    toi = tat and t > tl
    mau = "#35c46a" if pin > .5 else "#ff4a3d"
    nhay_ = 1 if tot or sin(t * 9) > -.2 else .35
    noi = (r(-296, -580, 592, 1160, "#0d0a1e", 50, 6) if toi else r(-296, -580, 592, 1160, G("#d9ffe6", "#8fe0b4") if tot else G("#fff0e0", "#ffc9b8"), 50, 6)) + r(-90, -566, 180, 36, "#241c4a", 18, 0)
    vien = "#6b6790" if toi else O
    noi += r(-150, -330, 300, 480, "none", 44, 16, vien) + r(-54, -372, 108, 40, vien, 12, 0)
    noi += r(-124, 124 - 428 * pin, 248, 428 * pin, G(B.nhat(mau, .3), mau), 26, 0, o=nhay_) if not toi else l("M-70,-150 L70,10 M70,-150 L-70,10", 26, "#ff4a3d")
    if tot or not toi and t > cam:
        noi += g(p("M20,-90 L-56,20 H-6 L-26,100 L56,-24 H6Z", "#fff" if tot else "#ffd23f", 9), 0, -90, .9 + .08 * sin(t * 8))
    noi += V.chu("TẮT NGUỒN" if toi else f"{round(pin * 100)}%", 0, 290, 74 if toi else 104, "#ff8a7d" if toi else O)
    noi += V.chu("" if toi else "Đang sạc nhanh" if tot and t > cam else "Pin yếu" if t < cam else "Sạc hoài không lên" if not tot else "", 0, 370, 46, O)
    rung = 0 if tot or not toi else 9 * sin(t * 60) * cl(1 - (t - tl) / .3)
    s = g(V.dien_thoai(noi), 540 + rung, 1130, .76, 1.2 * sin(t * 1.8))
    yc = 1700 + 260 * (1 - u)
    day = f"M540,{yc + 60:.0f} C540,{yc + 260:.0f} 300,{yc + 150:.0f} 180,{yc + 330:.0f} S-100,{yc + 420:.0f} -200,2300"
    s = l(day, 48) + l(day, 32, c[0]) + (l(day, 32, c[1], 1, 'stroke-dasharray="10 60"') if not tot else "") + g(dau_cam(c, .7 + .3 * sin(t * 7) if tot and t > cam else 0), 540, yc, 1.15) + s
    if not tot:   # dây cũ xì khói, tia lửa
        s += "".join(g(e(0, 0, 26 + 30 * q, 20 + 24 * q, "#8a86a8", 0, o=round(.6 * (1 - q), 2)), 650 + 40 * sin(i * 2 + q * 3), yc - 60 - 190 * q) for i, q in enumerate(((t * .8 + i / 3) % 1) for i in range(3)))
    else:
        s += no(540, 1610, (t - cam) / .45, "#ffe06a", 12, 230)
    ke = next((v for v in self.ai if self.phim.vai(v["vai"])["loai"] != "nguoi" and v["vai"] != "san_pham"), None) if not tot else None
    if ke:   # kẻ gây chuyện đứng cười bên cạnh
        s += g(self.ve(ke, t, self.mood(ke, t, "gian"), "xoa_tay"), 905, 1780, 1.0)
    self.keu(cam, "bup")
    self.keu(tl, "ding" if tot else "sai")
    return s, [(a, 540, 1130, 1.0), (b, 540, 1140, 1.08)]


def anh_chi_tiet(ten, t, sp=""):
    """Thứ thấy trong kính lúp khi soi dây sạc. sp: ảnh sản phẩm thật. Hình tròn bán kính khoảng 230."""
    nen = r(-240, -240, 480, 480, G("#e9f1ff", "#a9bfe6"), 0, 0)
    if ten == "chip":
        chan = "".join(r(x, y, w, h, "#ffd45e", 4, 5) for i in range(4) for x, y, w, h in ((-150, -84 + i * 46, 44, 24), (106, -84 + i * 46, 44, 24), (-84 + i * 46, -150, 24, 44), (-84 + i * 46, 106, 24, 44)))
        chay = "".join(l(d, 9, "#35c46a", .5 + .5 * abs(sin(t * 5 + i))) for i, d in enumerate(("M-240,-60 H-150", "M150,-20 H240", "M-30,-240 V-150", "M20,150 V240")))
        return nen + r(-240, -240, 480, 480, "#1f6b4f", 0, 0) + chay + chan + r(-108, -108, 216, 216, G("#4a4568", "#1e1742"), 16, 8) + V.chu("CHIP", 0, 20, 66, "#bfe6ff")
    if ten == "led":
        return r(-240, -240, 480, 480, G("#4a4568", "#1e1742"), 0, 0) + g(dau_cam(TOT, .75 + .25 * sin(t * 7)), 0, 70, 2.3)
    if ten == "day":
        s = "".join(l(f"M-260,{y} C-120,{y - 90} 120,{y + 90} 260,{y}", 62) + l(f"M-260,{y} C-120,{y - 90} 120,{y + 90} 260,{y}", 44, TOT[0]) + l(f"M-250,{y - 12} C-120,{y - 100} 120,{y + 78} 250,{y - 12}", 8, "#fff", .7) for y in (-150 + 8 * sin(t * 3), 0, 150 - 8 * sin(t * 3)))
        return nen + s
    return nen + g(dau_cam(TOT), 0, 90, 2.4)


# --- quy tắc: câu nào cần màn nào ----------------------------------------------------------------

def _co(mau):
    return re.compile(rf"(?<!\w)(?:{mau})(?!\w)")


CO_XE = _co("xe ôm|xe máy|tay ga|vặn ga|rồ ga|lên ga|mở cốp|cốp xe|trong cốp|shipper|giao hàng|cuốc xe|chạy cuốc|dắt xe|nổ máy")
MO_COP = _co("mở cốp|bật cốp|cốp xe|trong cốp|mở yên|dưới yên")
CHAY = _co("vặn ga|rồ ga|lên ga|tăng ga|phóng (?:xe|theo|đi|nhanh|vèo|thẳng|tới)|chạy xe|lái xe|chở khách|chạy cuốc|chạy bon bon|đang chạy|chạy tiếp")
LA_SAC = _co("cáp sạc|dây sạc|cáp type|cáp usb|cục sạc|củ sạc|cốc sạc|bộ sạc|pin dự phòng|sạc dự phòng|sạc nhanh|cáp nhanh|cáp")
KE_SAC = _co("pin|sạc|cắm|tắt nguồn|sập nguồn|vạch")
RON_REN = _co("nhón chân|rón rén|nín thở|đi khẽ|đi nhẹ|không dám thở")
NGUOI_HET_PIN = _co("(?:em|mình|tôi|anh|chị|người|chủ|tui) (?:cũng |mới |thì |lại )?hết pin")
TAT = _co("tắt nguồn|sập nguồn|tắt ngúm|hết pin|tối thui")
SOI_SAC = [(_co("chip|e marker|e-marker|vi mạch"), "chip"), (_co("đèn led|đèn|led"), "led"), (_co("silicone|sợi dây|dây (?:dài|mềm|dẻo|bện|dù|bọc)|dài \\w+ mét|chống rối|không rối"), "day"), (_co("đầu cắm|đầu cáp|cổng sạc|đầu type c|hai đầu"), "dau")]
MAY = _co("điện thoại|màn hình|máy|pin")
