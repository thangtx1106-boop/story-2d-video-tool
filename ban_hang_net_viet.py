"""Nét vẽ "xóm": mắt tròn to, mặt biểu cảm mạnh, chân mang dép, cảnh quê và phố Việt Nam.

Nét mặt, khung người và các ảnh nền trong assets/nen-viet lấy và chuyển thể từ bộ hoat-hinh-2d-viet của Lương Việt Hoàng
(https://github.com/lvhoang90/hoat-hinh-2d-viet, giấy phép MIT, xem assets/nen-viet/LICENSE). Tóc, áo, màu da do dàn diễn viên
của tool ghép (ban_hang_dien_vien.py) nên không trùng nhân vật của kênh khác.
Gốc toạ độ như ban_hang_truyen_ve.nguoi: tâm đầu ở (0, 0), vai ở y 320, bàn chân ở y 900.
"""
from math import sin
from pathlib import Path

import ban_hang_hinh as B
import ban_hang_truyen_ve as V
from ban_hang_truyen_ve import O, e, f_, g, l, p

NEN_ANH = Path(__file__).resolve().parent / "assets" / "nen-viet"
# nơi chốn của tool -> ảnh nền. Nơi không có ở đây thì vẫn vẽ như cũ.
NEN = {"cua_hang": ("tap_hoa",), "sieu_thi": ("tap_hoa",), "cho": ("tap_hoa", "cho_noi"), "bep": ("bep_que",), "pho": ("hem_pho", "goc_pho"), "phong_ngu": ("nha_toi",), "phong_ngu_sang": ("nha_sang",), "phong_khach": ("nha_sang",),
       "san_thuong": ("day_tro",), "cong_vien": ("san_que", "duong_lang"), "vuon": ("san_que",), "tram_xe": ("goc_pho",)}

CHO = {"da_mat": (74, 108), "mui": (0, 74), "mieng": (0, 146), "mat_nhin": (64, 44), "toc": (0, -90), "tai": (170, 50)}   # chỗ trên mặt, khác nét cũ
RIENG = {"cay_xang": "cây xăng", "day_tro": "dãy nhà trọ có dây phơi đồ", "cho_noi": "chợ nổi miền Tây, ghe chở trái cây", "san_que": "sân nhà dưới quê, hàng rào tre, lu nước"}   # nơi chỉ có ở đây, nét nào cũng dùng
V.NEN.update({k: (lambda m, t: "", v) for k, v in RIENG.items()})


def anh_nen(ten: str, so: int = 0, man: str = "") -> str:
    """Đường dẫn ảnh nền của một nơi, trống nếu nét đang vẽ không có nơi đó."""
    if ten in RIENG:
        return str(NEN_ANH / f"{ten}.webp")
    if not V.NET[0]:
        return ""
    if ten == "pho" and man == "chay_xe":   # chạy xe thì phải ở dưới lòng đường
        return str(NEN_ANH / "duong_pho.webp")
    if ten == "cua_hang" and B.PIN[0]:   # chuyện sạc, pin thì cửa hàng là tiệm điện thoại
        return str(NEN_ANH / "tiem_dien_thoai.webp")
    co = [NEN_ANH / f"{q}.webp" for q in NEN.get(ten, ())]
    return str(co[so % len(co)]) if co and co[so % len(co)].exists() else ""


def mem(P, dong=True) -> str:
    """Đường cong mượt qua các điểm."""
    n = len(P)
    q = (lambda i: P[i % n]) if dong else (lambda i: P[max(0, min(n - 1, i))])
    s = f"M{P[0][0]:.1f},{P[0][1]:.1f}"
    for i in range(n if dong else n - 1):
        a, b, c, d = q(i - 1), q(i), q(i + 1), q(i + 2)
        s += f" C{b[0] + (c[0] - a[0]) / 6:.1f},{b[1] + (c[1] - a[1]) / 6:.1f} {c[0] - (d[0] - b[0]) / 6:.1f},{c[1] - (d[1] - b[1]) / 6:.1f} {c[0]:.1f},{c[1]:.1f}"
    return s + ("Z" if dong else "")


_stt = [0]


def cat(trong: str, d: str) -> str:
    """Chỉ giữ phần hình nằm trong đường d."""
    _stt[0] += 1
    k = f"xom{_stt[0] % 4000}"
    return f'<clipPath id="{k}"><path d="{d}"/></clipPath><g clip-path="url(#{k})">{trong}</g>'


def elip(x, y, a, b) -> str:
    return f"M{x - a:.1f},{y:.1f} a{a:.1f},{b:.1f} 0 1 0 {2 * a:.1f},0 a{a:.1f},{b:.1f} 0 1 0 {-2 * a:.1f},0Z"


# --- nét mặt: (mở mắt, cỡ con ngươi, nghiêng mày, nhướng mày, miệng, liếc) ---------------------------
MAT = {"vui": (1, 1, 0, 0, "cuoi", 0), "cuoi": (0, 1, 0, 8, "ha", 0), "buon": (.8, 1, .45, 2, "meu", 0), "dau": (-2, 1, .5, 2, "het", 0), "ngac": (1.25, .55, .25, 20, "o", 0), "gian": (.85, .85, -.5, -8, "ram", 0),
       "lo": (1.15, .7, .4, 10, "gon", .2), "met": (.5, .9, .3, -2, "on", 0), "yeu": (1.15, 1.3, .1, 12, "ha", 0)}


def _mieng(k, noi, t) -> str:
    if noi and k not in ("het", "ram"):
        h = 12 + 34 * noi
        d = mem([(-30, 0), (0, -5), (30, 0), (20, h * .75), (0, h), (-20, h * .75)])
        return f_(d, "#7d1430") + cat(e(0, h + 4, 22, 17, "#ff8c8c", 0) + V.r(-22, -10, 44, 15, "#fff", 4, 0), d) + l(d, 5)
    if k == "cuoi":
        return l("M-34,0 Q0,34 34,0", 6.5) + l("M-40,-4 q6,2 8,8 M40,-4 q-6,2 -8,8", 5)
    if k == "meu":
        return l("M-30,16 Q0,-16 30,16", 6.5)
    if k == "gon":   # miệng lượn sóng, lo lắng
        return l("M-32,10 q10,-14 21,0 t21,0 t21,0", 6.5)
    if k == "on":
        d = elip(0, 8, 13, 15)
        return f_(d, "#7d1430") + cat(e(0, 20, 11, 8, "#ff8c8c", 0), d) + l(d, 5)
    if k == "o":
        d = elip(0, 18, 25, 33)
        return f_(d, "#7d1430") + cat(e(0, 45, 22, 17, "#ff8c8c", 0) + V.r(-20, -18, 40, 13, "#fff", 4, 0), d) + l(d, 6)
    if k == "ha":
        d = "M-46,-4 Q0,8 46,-4 Q42,48 0,50 Q-42,48 -46,-4Z"
        return f_(d, "#7d1430") + cat(e(0, 50, 30, 20, "#ff8c8c", 0) + f_("M-46,-8 Q0,4 46,-8 L42,8 Q0,18 -42,8Z", "#fff"), d) + l(d, 6)
    if k == "ram":   # nghiến răng
        h = 24 + 10 * noi
        d = mem([(-38, 2), (-20, -8), (20, -8), (38, 2), (32, h), (0, h + 4), (-32, h)])
        return f_(d, "#fff") + cat(l(f"M-50,{h / 2 - 1:.0f} H50 M-20,-12 V50 M0,-12 V50 M20,-12 V50", 4, "#8d96b1"), d) + l(d, 6)
    h = 30 + 22 * max(noi, .5 + .5 * abs(sin(t * 9)))   # hét
    d = mem([(-40, 0), (-20, -12), (20, -12), (40, 0), (34, h), (0, h + 8), (-34, h)])
    return f_(d, "#7d1430") + cat(e(0, h + 8, 28, 18, "#ff8c8c", 0) + V.r(-36, -16, 72, 17, "#fff", 4, 0), d) + l(d, 6)


def mat(mood, t, nhin, noi, da, may=O, day=0, mi=False, r=29.0, lech=0.0) -> str:
    """Mắt, mày, miệng. Tâm mặt ở (0, 0), đầu rộng khoảng 204."""
    mo, ng, nghieng, nhuong, mieng, liec = MAT.get(mood, MAT["vui"])
    nx, ny = max(-1, min(1, nhin[0])), max(-1, min(1, nhin[1]))
    fx, y, s = nx * 20, -5, ""
    nhay = (t + lech) % 2.9 < .13
    for k in (-1, 1):
        ex, rx = fx + k * 42 * (1 - .12 * abs(nx)), r * (1 - .18 * max(0, min(1, -k * nx)))
        if mo == -2:   # nhắm tịt vì đau
            s += l(f"M{ex - k * rx * .8:.1f},{y - 15} L{ex + k * rx * .5:.1f},{y + 1} L{ex - k * rx * .8:.1f},{y + 17}", 7)
        elif mo == 0:
            s += l(f"M{ex - rx * .85:.1f},{y + 7} Q{ex:.1f},{y - rx * 1.05:.1f} {ex + rx * .85:.1f},{y + 7}", 7)
        elif nhay and mo < 1.2:
            s += l(f"M{ex - rx * .85:.1f},{y - 2} Q{ex:.1f},{y + rx * .8:.1f} {ex + rx * .85:.1f},{y - 2}", 7)
        else:
            ry = r * 1.12 * min(1.25, max(1, mo))
            px, py, pr = ex + (nx * .32 + liec * .42) * rx, y + ny * .3 * ry, r * .56 * ng
            d = elip(ex, y, rx, ry)
            trong = e(ex, y - ry * 1.25, rx * 1.2, ry * .6, O, 0, o=.12) + e(px, py, pr, pr * 1.08, O, 0) + e(px + pr * .32, py - pr * .36, pr * .34, pr * .34, "#fff", 0) + e(px - pr * .35, py + pr * .4, pr * .16, pr * .16, "#fff", 0, o=.75)
            if mood == "yeu":
                trong = f_(f"M{px:.1f},{py + 20:.1f} c-34,-18 -24,-44 0,-26 c24,-18 34,8 0,26Z", "#e5204b")
            if mo < 1:   # mi sụp
                trong += g(V.r(-rx * 1.6, -40, rx * 3.2, 40 + ry * 2 * (1 - mo) + 4, da, 0, 5), ex, y - ry, 1, k * nghieng * 40)
            s += f_(d, "#fff") + cat(trong, d) + l(d, 5.5)
            if mi:
                s += l(f"M{ex + k * rx * .8:.1f},{y - ry * .62:.1f} l{k * 13},-9 M{ex + k * rx * .96:.1f},{y - ry * .28:.1f} l{k * 14},-3", 5)
        s += g(p("M-27,6 Q-14,-15 12,-11 Q27,-8 28,3 Q12,-1 0,4 Q-14,10 -27,6Z", may, 5) if day else l("M-22,3 Q0,-9 22,3", 11, may), ex + k * 2, y - r * 1.5 - nhuong, 1, k * nghieng * 57)
    return s + g(_mieng(mieng, noi, t), fx * 1.1, y + 62, .82)


# --- tóc: mỗi kiểu một hình sau đầu và một hình trước trán --------------------------------------------
_TRAN = {   # viền tóc ôm trán, đầu rộng 204, đỉnh đầu y -112
    "re": [(-106, -14), (-112, -76), (-70, -128), (-6, -140), (62, -130), (112, -82), (106, -14), (90, -52), (46, -62), (14, -92), (-18, -58), (-62, -50), (-92, -48)],
    "mai": [(-108, 10), (-114, -70), (-64, -128), (0, -138), (64, -128), (114, -70), (108, 10), (94, -40), (50, -46), (0, -42), (-50, -46), (-94, -40)],
    "lech": [(-108, -6), (-112, -72), (-62, -128), (0, -138), (62, -128), (112, -72), (108, -6), (90, -50), (50, -88), (-6, -74), (-50, -50), (-92, -42)],
    "cao": [(-106, -20), (-112, -80), (-82, -140), (-20, -168), (52, -160), (104, -116), (110, -50), (104, -16), (92, -60), (40, -86), (-30, -84), (-90, -56)],
}


def _khoi_toc(P, c, sang) -> str:
    d = mem(P)
    return f_(d, c) + cat(e(-40, -102, 40, 10, sang, 0, o=.55), d) + l(d, 6.5)


def toc_sau(k, kieu, c, lac) -> str:
    nu = kieu in ("nu", "ban_nu", "ba")
    if k in ("duoi_ngua", "bui_cao"):
        if k == "bui_cao":
            return e(6, -152, 46, 42, c, 6)
        return g(p(mem([(60, -120), (128, -150), (168, -70), (146, 10), (122, 20), (124, -60), (90, -96)]), c, 6), 0, 0, 1, lac * .7)
    if k == "hai_bim":
        return "".join(g(p(mem([(96, -10), (136, 6), (148, 66), (124, 118), (104, 108), (108, 60)]), c, 6) + e(118, 12, 13, 11, "#ff6f91", 5), 0, 0, 1, 0) if d > 0 else f'<g transform="scale(-1 1)">{p(mem([(96, -10), (136, 6), (148, 66), (124, 118), (104, 108), (108, 60)]), c, 6) + e(118, 12, 13, 11, "#ff6f91", 5)}</g>' for d in (-1, 1))
    if k in ("dai", "xoan_dai"):
        ria = [(-112, -40), (-134, 40), (-128, 130), (-100, 176), (-66, 140), (-60, 60), (60, 60), (66, 140), (100, 176), (128, 130), (134, 40), (112, -40)]
        return p(mem(ria), c, 6) + (   # chừa cổ ra, kẻo tóc dưới cằm trông như râu
            "".join(e(x, y, 30, 28, c, 6) for d in (-1, 1) for x, y in ((d * 124, 50), (d * 130, 102), (d * 104, 152))) if k == "xoan_dai" else "")
    if k == "xoan_ba" or kieu == "ba" and not k:
        return "".join(e(d * x, y, 36, 34, c, 6) for d in (-1, 1) for x, y in ((104, -50), (110, 4), (94, 50)))
    if nu or k == "bob":
        return p(mem([(-104, -50), (-126, 30), (-96, 82), (96, 82), (126, 30), (104, -50)]), c, 6)
    return ""


def toc_truoc(k, kieu, c, sang, mu) -> str:
    if k == "mu":
        m = mem([(-110, -36), (-108, -100), (-60, -142), (0, -152), (60, -142), (108, -100), (110, -36), (0, -52)])
        return f_(m, mu) + cat(e(-44, -116, 34, 11, "#fff", 0, o=.5), m) + l(m, 6.5) + p("M-116,-40 Q0,-76 116,-40 Q150,-22 168,-16 Q60,-34 -116,-22Z", B.dam(mu, .25), 6)
    if k == "mu_noi":
        m = mem([(-112, -44), (-104, -92), (-50, -132), (30, -138), (96, -108), (118, -52), (60, -58), (-50, -56)])
        return "".join(p(mem([(d * 82, -70), (d * 116, -56), (d * 120, -6), (d * 104, 10)]), c, 5.5) for d in (-1, 1)) + p(m, mu, 6.5) + l("M-104,-62 Q0,-84 112,-60", 5)
    if kieu == "ong":   # hói, tóc bạc hai bên, ba sợi trên đỉnh
        return "".join(p(mem([(d * 82, -70), (d * 116, -66), (d * 122, -10), (d * 104, 8)]), c, 5.5) for d in (-1, 1)) + l("M-20,-112 q-6,-26 8,-34 M4,-114 q2,-24 16,-30 M26,-110 q8,-20 22,-20", 5, "#8d96b1")
    if k in ("xoan", "xoan_ba") or kieu == "ba" and not k:
        return "".join(e(x, y, a, a * .92, c, 6) for x, y, a in ((-94, -58, 30), (-66, -98, 34), (-22, -122, 36), (28, -122, 36), (70, -96, 34), (96, -56, 30))) + f_(mem([(-88, -66), (-40, -112), (40, -112), (88, -66), (40, -72), (-40, -72)]), c) + e(-34, -124, 20, 7, sang, 0, o=.5)
    if k in ("dinh", "gai"):
        d = "M-108,-10 Q-122,-70 -92,-104 L-98,-142 L-58,-128 L-44,-170 L-8,-138 L22,-176 L44,-134 L86,-150 L88,-106 Q122,-70 108,-10 Q98,-50 62,-64 L30,-50 L0,-70 L-32,-50 L-62,-64 Q-98,-50 -108,-10Z"
        return f_(d, c) + cat(e(-46, -110, 36, 9, sang, 0, o=.55), d) + l(d, 6.5)
    ten = {"bob": "mai", "": "mai" if kieu in ("be", "ban_nu") else "lech" if kieu == "nu" else "re", "ngo": "mai", "re_ngoi": "re", "vuot": "cao", "hai_bim": "mai", "dai": "re", "xoan_dai": "lech"}.get(k, "lech")
    return _khoi_toc(_TRAN[ten], c, sang) + (e(78, -122, 15, 15, "#ff7fa5", 5) if k == "duoi_ngua" else e(34, -128, 11, 11, "#ffd21a", 5) if k == "bui_cao" else "")


def _do_deo(ds, fx) -> str:
    s = ""
    if "rau_de" in ds:
        s += p("M-98,20 C-94,76 -62,118 0,122 C62,118 94,76 98,20 C88,58 62,84 36,90 C14,40 -14,40 -36,90 C-62,84 -88,58 -98,20Z", "#4a3540", 6)
    if "ria" in ds:
        s += p(f"M{fx:.0f},42 q-16,-10 -40,6 q20,8 40,2 q20,6 40,-2 q-24,-16 -40,-6Z", "#3a2a3c", 4)
    if "tan_nhang" in ds:
        s += "".join(e(d * x, y, 3, 3, "#c9774a", 0, o=.8) for d in (-1, 1) for x, y in ((58, 30), (70, 24), (80, 31)))
    for k, c in (("kinh_tron", "#c4473f"), ("kinh_vuong", "#2b2347")):
        if k in ds:
            s += "".join(e(fx + d * 42, -5, 41, 43, "none", 7, c) if k == "kinh_tron" else V.r(fx + d * 42 - 41, -46, 82, 82, "none", 18, 7, c) for d in (-1, 1)) + l(f"M{fx - 6:.0f},-9 q6,-6 12,0", 6, c)
    if "tai_nghe" in ds:
        s += l("M-108,4 C-124,-172 124,-172 108,4", 18) + l("M-108,4 C-124,-172 124,-172 108,4", 9, "#ff7b8f") + "".join(e(d * 108, 14, 20, 30, "#ff8fa9", 6) for d in (-1, 1))
    return s


def dau(kieu, mood, t, nhin, them, mu, talk, dien) -> str:
    dien = dien or {}
    da, toc, sang, _, _ = V._nguoi(kieu, dien)
    c, k, ds = B.mix(*toc, .35), dien.get("toc") or "", dien.get("do") or []
    d0, d1, gia, nu = B.mix(*da, .25), B.mix(*da, .9), kieu in ("ba", "ong"), kieu in ("nu", "ban_nu", "ba")
    fx = max(-1, min(1, nhin[0])) * 20
    s = toc_sau(k, kieu, c, sin(t * 2.2) * 4) if not mu or nu else ""
    s += "".join(e(d * 101 - fx * .5, 8, 21, 26, d0, 6) + l(f"M{d * 98 - fx * .5:.1f},-4 q{d * 12},6 {d * 2},20", 3.5, "#783220", .6) for d in (-1, 1))
    if kieu in ("nu", "ban_nu", "ba"):
        s += "".join(e(d * 104 - fx * .5, 38, 6, 6, "#ffd45e", 4) for d in (-1, 1))
    vien = mem([(0, -112), (70, -98), (102, -38), (100, 28), (72, 88), (26, 114), (-26, 114), (-72, 88), (-100, 28), (-102, -38), (-70, -98)])
    s += f_(vien, d0) + cat(f_(mem([(72, -120), (130, -80), (130, 130), (20, 130), (70, 76), (86, 0)]), d1, .55), vien) + l(vien, 6.5)
    for x in (fx - 62, fx + 60):
        s += e(x, 42, 21, 14, "#ff8f7d", 0, o=.75) + l(f"M{x - 9:.1f},46 l5,-8 M{x + 1:.1f},46 l5,-8", 2.5, "#e8604c")
    if gia:
        s += l("M-80,20 q-10,8 -14,18 M80,20 q10,8 14,18 M-26,-74 q26,-7 52,0", 4, d1)
    truoc_ = [q for q in ds if q == "rau_de"]
    s += _do_deo(truoc_, fx) + (e(fx * 1.1, 78, 44, 30, d0, 0) if truoc_ else "")   # râu chừa chỗ cho cái miệng
    s += mat(mood, t, nhin, max(0, min(1, talk)), d0, "#e9edf5" if kieu == "ong" else c if c not in ("#e9e6f0",) else O, kieu in ("nam", "ban_nam", "ong"), nu, 31 if nu or kieu == "be" else 29, len(k) * .37)
    s += e(fx + 3, 27, 14 if kieu != "be" else 10, 11.5 if kieu != "be" else 8, B.dam(d1, .03), 5)
    s += _do_deo([q for q in ds if q != "rau_de" and (q != "tai_nghe" or not mu)], fx)
    s += g(V.mu_bao_hiem(mu), 0, 0, .64) if mu else toc_truoc(k, kieu, c, sang, dien.get("mu") or "#ff7b6e")
    return g(s, 0, 14, 1.72) + them


THAN = mem([(-116, 226), (0, 202), (116, 226), (166, 320), (168, 470), (164, 610), (0, 640), (-164, 610), (-168, 470), (-166, 320)])


def than(kieu, t, di, dien, mac) -> str:
    """Chân mang dép và thân người, thay V._than."""
    dien = dien or {}
    da, _, _, ao, quan = V._nguoi(kieu, dien)
    ao = mac["mau"] if mac else ao
    b, d0 = sin(t * 11) * di, B.mix(*da, .25)
    dep = ("#0b46d6", "#e5202b", "#1f9d57", "#ff8a2b")[(len(dien.get("toc") or "") + len(dien.get("ao") or "")) % 4]
    s, ngan = e(0, 906, 176, 20, O, 0, o=.22), kieu == "be"
    for d in (-1, 1):
        lech, cao = d * b * 60, max(0, d * b) * 40
        x, y = d * 66 + lech, 872 - cao
        q = B.mix(*quan, .2 if d < 0 else .5)
        goi = f"M{d * 62},600 L{d * 64 + lech * .5:.0f},{740 - cao * .4:.0f} L{x:.0f},{y - 14:.0f}"
        s += V.tay(goi, d0, 46, 6) + V.tay(f"M{d * 62},600 L{d * 64 + lech * (.35 if ngan else .84):.0f},{(700 if ngan else 818) - cao * .8:.0f}", q, 84 if ngan else 78, 7)
        s += g(p("M-34,-24 Q-44,18 -24,22 H60 Q84,20 72,-2 Q52,-26 20,-26Z", d0, 7) + V.r(-44, 14, 132, 24, dep, 11, 7) + l("M12,16 Q28,-26 52,16", 17) + l("M12,16 Q28,-26 52,16", 8, "#fff"), x, y, 1 if d > 0 else -1, 0, 1)
    s += V.CAT + p("M-34,130 L-34,230 L34,230 L34,130Z", B.mix(*da, .9), 7)
    c0, c1 = B.mix(*ao, .2), ao[1]
    k = dien.get("ao") or ""
    s += f_(THAN, c0)
    hoa = ""
    if mac:
        return s + l(THAN, 8) + V.mac_len(mac)
    import ban_hang_dien_vien as DV
    goc = DV.AO_GOC.get(k, kieu if not k else "")
    if k and k not in DV.AO_GOC:
        hoa = DV.ao(k, ao, t)
    elif goc in ("nam", "be"):
        hoa = "".join(l(f"M{x},210 V660", 8, "#fff", .6) for x in range(-150, 151, 50))
    elif goc == "ong":
        hoa = "".join(l(f"M{x},210 V660", 7, "#fff", .5) for x in range(-144, 145, 48)) + l("M0,230 V640", 6) + "".join(e(0, y, 9, 9, "#fff", 5) for y in (300, 390, 480, 570))
    elif goc == "ban_nam":
        hoa = p("M-14,250 h28 l14,140 l-28,40 l-28,-40Z", "#e5202b", 6) + p("M-50,206 L-22,290 L0,250 L22,290 L50,206Z", "#fff", 6)
    elif goc == "ba":
        hoa = l("M0,226 V650", 7) + "".join(e(0, y, 11, 11, "#ffd21a", 5) for y in (280, 370, 460, 550))
    else:
        hoa = l("M-58,208 Q0,280 58,208", 15, "#fff", .9) + g(p("M0,20 C-80,-50 -30,-96 0,-50 C30,-96 80,-50 0,20Z", "#fff", 6), 0, 420, .8)
    bong = f_("M92,200 Q66,440 104,690 H260 V200Z", c1, .5)
    if k == "vay":   # váy xoè ra ngoài thân
        return s + cat(bong, THAN) + l(THAN, 8) + hoa
    return s + cat(hoa + bong, THAN) + l(THAN, 8)


def mat_vat(mood, t, talk, do) -> str:
    """Mặt gắn lên đồ vật."""
    return e(-82, 60, 22, 14, "#ff8f7d", 0, o=.7) + e(82, 60, 22, 14, "#ff8f7d", 0, o=.7) + g(mat(mood, t, (sin(t * .9) * .5, .1), max(0, min(1, talk)), "#ffe3c4"), 0, -2, 1.08) + V._do_mat(do)
