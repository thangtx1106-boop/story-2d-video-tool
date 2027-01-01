"""Nét vẽ của kiểu "Truyện hài" trong mục Bán hàng: viền đậm, tô chuyển màu, người, đồ vật có tay chân, xe, bối cảnh đầy đủ.

Tất cả là SVG vẽ bằng công thức, là hàm của thời gian t. Chuyển động, góc máy và cách xếp cảnh nằm trong ban_hang_truyen.py.
Quy ước: p, l, r, e là nét có viền; f_ là mảng không viền; g dời, xoay, phóng một nhóm. Mặt người có tâm ở (0, 0)."""
import random
from math import cos, pi, sin
from xml.sax.saxutils import escape

import ban_hang_hinh as B

O = "#1e1742"          # màu nét viền
DEF = {}               # các dải màu đã dùng trong khung đang vẽ
TRUOC: dict = {}       # bối cảnh -> hình đứng trước nhân vật (hàng ghế che chân), đổi theo giây
SAU: dict = {}         # bối cảnh -> hình động nằm giữa nền và nhân vật
NET = [""]            # nét vẽ của video: "" là nét cũ, "xom" là ban_hang_net_viet.py
BO: dict = {}          # cách bày của video đang vẽ (ban_hang_boi_canh.py), trống là như cũ


def G(a, b, ngang=False, c=None):
    """Tô chuyển màu từ a tới b (trên xuống, hoặc trái sang phải)."""
    k = "g" + "".join(ch for ch in f"{a}{b}{c}{int(ngang)}" if ch.isalnum())
    if k not in DEF:
        m = f'<stop offset=".5" stop-color="{c}"/>' if c else ""
        DEF[k] = f'<linearGradient id="{k}" x1="0" y1="0" x2="{int(ngang)}" y2="{int(not ngang)}"><stop offset="0" stop-color="{a}"/>{m}<stop offset="1" stop-color="{b}"/></linearGradient>'
    return f"url(#{k})"


def R(a, b, x=.38, y=.32, r=.75, oa=1, ob=1):
    """Tô toả tròn từ a ở trong ra b ở ngoài."""
    k = "r" + "".join(ch if ch.isalnum() else "_" for ch in f"{a}{b}{x}{y}{r}{oa}{ob}")
    if k not in DEF:
        DEF[k] = f'<radialGradient id="{k}" cx="{x}" cy="{y}" r="{r}"><stop offset="0" stop-color="{a}" stop-opacity="{oa}"/><stop offset="1" stop-color="{b}" stop-opacity="{ob}"/></radialGradient>'
    return f"url(#{k})"


def p(d, f="none", w=8, c=O, o=1, x=""):
    return f'<path d="{d}" fill="{f}" stroke="{c}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round" opacity="{o}" {x}/>'


def f_(d, f, o=1, x=""):
    return f'<path d="{d}" fill="{f}" opacity="{o}" {x}/>'


def r(x, y, w, h, f, rx=0, sw=8, c=O, o=1):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{f}" stroke="{c}" stroke-width="{sw}" stroke-linejoin="round" opacity="{o}"/>'


def e(x, y, a, b, f, sw=8, c=O, o=1):
    return f'<ellipse cx="{x}" cy="{y}" rx="{max(0, a)}" ry="{max(0, b)}" fill="{f}" stroke="{c}" stroke-width="{sw}" opacity="{o}"/>'


def l(d, w=6, c=O, o=1, x=""):  # noqa: E743
    return p(d, "none", w, c, o, x)


def g(s, x=0, y=0, k=1.0, q=0, ky=None, o=1.0):
    if abs(k) < .004 or o < .01 or not s:
        return ""
    return f'<g transform="translate({x:.1f} {y:.1f}) rotate({q:.2f}) scale({k:.4f} {(k if ky is None else ky):.4f})" opacity="{o:.3f}">{s}</g>'


def chu(s, x, y, size, f="#fff", anchor="middle", vien=None, w=0, q=0):
    st = f'stroke="{vien}" stroke-width="{w}" paint-order="stroke" stroke-linejoin="round"' if vien else ""
    return f'<text x="{x}" y="{y}" font-family="Baloo" font-weight="800" font-size="{size}" fill="{f}" text-anchor="{anchor}" {st} transform="rotate({q} {x} {y})">{escape(s)}</text>'


def tay(d, c, w=60, vien=8):
    """Đường ống có viền: cánh tay, chân."""
    return l(d, w + 2 * vien, O) + l(d, w, c)


def cl(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def em(x):
    x = cl(x)
    return x * x * (3 - 2 * x)


def nay(x):
    """Bật ra quá đà một chút rồi về 1."""
    x = cl(x)
    return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2 if x > 0 else 0


# --- mặt, gắn được lên người và mọi vật -------------------------------------------

DOI = {"vui": "vui", "cuoi": "cuoi_tit", "buon": "buon", "dau": "nhan", "ngac": "o", "gian": "gian", "lo": "lo", "met": "ngu", "yeu": "yeu", "": "vui"}


def mat_mui(mood="vui", t=0.0, nhin=(0, 0), cach=62, to=1.0, y_mieng=88, k=1.0, talk=0.0, iris="#6b3a1e", mi=False):
    """mood theo tên trong ban_hang_hinh.MOODS. talk: miệng mấp máy theo giọng đọc (0 đến 1)."""
    m = DOI.get(mood, "vui")
    s, chop = "", (t * .31) % 1 > .965
    for d in (-1, 1):
        x = d * cach
        if m == "cuoi_tit":
            s += l(f"M{x - 32},6 Q{x},-34 {x + 32},6", 10)
        elif m == "ngu":
            s += l(f"M{x - 32},0 Q{x},26 {x + 32},0", 10) + l(f"M{x - 22},30 q22,12 44,0", 5, "#8b6f9c", .7)
        elif m == "nhan":
            s += l(f"M{x - 28 * d},-20 L{x + 20 * d},4 L{x - 28 * d},26", 10)
        elif m == "yeu":
            s += g(p("M0 34C-44 4 -38 -34 -14 -32Q-3 -30 0 -16Q3 -30 14 -32C38 -34 44 4 0 34Z", "#ff3d6e", 6), x, 0, 1 + .12 * sin(t * 9))
        elif chop:
            s += l(f"M{x - 32},2 Q{x},18 {x + 32},2", 10)
        else:
            ix, iy = x + nhin[0] * 13, nhin[1] * 13 + 2
            s += e(x, 0, 35 * to, 42 * to, "#fff", 6) + e(ix, iy, 24 * to, 27 * to, R("#a9683a", iris, .5, .8, .8), 0) + e(ix, iy, 13 * to, 15 * to, O, 0) + e(ix - 8, iy - 10, 8, 9, "#fff", 0) + e(ix + 9, iy + 10, 4, 4, "#fff", 0, o=.9)
            s += l(f"M{x - 37},{-14 * to} Q{x},{-60 * to} {x + 37},{-14 * to}", 11)
            if mi:
                s += l(f"M{x + d * 34},{-20 * to} l{d * 16},-14 M{x + d * 26},{-32 * to} l{d * 12},-17", 7)
        y = {"lo": -66, "o": -84, "cuoi_tit": -74, "gian": -58, "buon": -64}.get(m, -68)
        n = {"lo": -14, "buon": -16, "gian": 18, "nhan": 14}.get(m, 0)
        s += l(f"M{x - 32 * d},{y + n} Q{x},{y - 12} {x + 34 * d},{y - n * .4}", 11)
    return s + _mieng(m, t, y_mieng, k, talk)


def _mieng(m, t, y, k, talk):
    a = .75 + .25 * sin(t * 11)
    if m in ("cuoi_tit", "yeu"):
        return (p(f"M{-46 * k},{y - 12} Q0,{y + 2} {46 * k},{y - 12} Q{40 * k},{y + 48} 0,{y + 50} Q{-40 * k},{y + 48} {-46 * k},{y - 12}Z", "#8d1f3a", 7) + f_(f"M{-38 * k},{y - 8} Q0,{y + 4} {38 * k},{y - 8} L{34 * k},{y + 6} Q0,{y + 16} {-34 * k},{y + 6}Z", "#fff")
                + f_(f"M-22,{y + 40} Q0,{y + 16} 22,{y + 40} Q0,{y + 52} -22,{y + 40}Z", "#ff7b8f"))
    if m == "o":
        return e(0, y + 12, 20, 26 * a, "#8d1f3a", 7)
    if m == "lo":
        return l(f"M-36,{y + 12} q12,-14 24,0 t24,0 t24,0", 8) + p(f"M{128 * k:.0f},{-60 + (t * 50) % 40:.0f} q18,26 0,34 q-18,-8 0,-34Z", "#7fd0ff", 5)
    if m == "buon":
        return l(f"M-28,{y + 16} Q0,{y - 10} 28,{y + 16}", 9)
    if m in ("gian", "nhan"):
        return (p(f"M-42,{y + 24} Q0,{y - 22} 42,{y + 24} Q0,{y + 14} -42,{y + 24}Z" if m == "gian" else f"M-42,{y - 6} Q0,{y - 14} 42,{y - 6} Q46,{y + 30} 0,{y + 30} Q-46,{y + 30} -42,{y - 6}Z", "#fff", 7)
                + (l(f"M-20,{y - 8} V{y + 28} M0,{y - 10} V{y + 30} M20,{y - 8} V{y + 28}", 4) if m == "nhan" else ""))
    if m == "ngu":
        return l(f"M-18,{y + 8} q18,8 36,-2", 8)
    if talk > .12:
        return e(0, y + 10, 22, 6 + 20 * min(1, talk), "#8d1f3a", 7)
    return l(f"M-24,{y + 2} Q0,{y + 20} 24,{y + 2}", 9)


# --- người ---------------------------------------------------------------------

DA = ("#ffdcb8", "#f3b184")
NGUOI = {   # da, tóc, tóc sáng, áo, quần
    "nu": (DA, ("#5b3557", "#2b1838"), "#8a5a80", ("#7fe0cb", "#2fa99a"), ("#4a68b8", "#2b3f80")),
    "ban_nu": (("#ffe4c9", "#efb58f"), ("#c07a45", "#7a4322"), "#e2a86c", ("#c9b0ff", "#7d5bd0"), ("#ffffff", "#c9d6ea")),
    "nam": (("#f8cfa4", "#dd9a68"), ("#4a3a34", "#1f1720"), "#7d655c", ("#ffb85c", "#e8772e"), ("#4a5578", "#2a3050")),
    "ban_nam": (("#ecb98a", "#c98654"), ("#3a3350", "#171326"), "#665c8c", ("#8fc4ff", "#3b74cf"), ("#6b5a4a", "#3f332b")),
    "be": (("#ffe0c2", "#f5b88e"), ("#7a4a2c", "#43230f"), "#a87246", ("#ffe06a", "#f2a22c"), ("#5fb0f0", "#2d6fb8")),
    "ba": (("#f6cda6", "#d99a72"), ("#e9e6f0", "#a8a2ba"), "#ffffff", ("#d3a6e8", "#8d56b4"), ("#3f3760", "#241d3d")),
    "ong": (("#f2c49a", "#cf8f64"), ("#eceaf2", "#aaa6ba"), "#ffffff", ("#a8d8c0", "#4a9478"), ("#7a6a58", "#4d4034"))}
KHUON = "M-148,-40 C-152,-176 152,-176 148,-40 C150,66 94,172 0,174 C-94,172 -150,66 -148,-40Z"


def _toc_sau(k, toc, vai):
    if k == "nu":
        return (g(p("M-74,-196 C-110,-300 -20,-330 10,-296 C70,-330 120,-262 78,-190Z", toc), 0, 0, 1, vai * .5)
                + p(f"M-168,-40 C-200,-230 200,-230 168,-40 C176,60 {188 + vai},150 {166 + vai},214 C120,240 110,190 104,150 L-104,150 C-110,190 -120,240 {-166 + vai},214 C{-188 + vai},150 -176,60 -168,-40Z", toc))
    if k == "ban_nu":
        return p(f"M-170,-40 C-206,-240 206,-240 170,-40 C182,120 {206 + vai},260 {186 + vai},370 C120,410 96,330 100,150 L-100,150 C-96,330 -120,410 {-186 + vai},370 C{-206 + vai},260 -182,120 -170,-40Z", toc)
    if k == "ba":
        return g(e(0, -214, 66, 56, toc) + l("M-34,-226 q34,-26 68,0", 6, "#8f88a6", .7), 0, 0, 1, vai * .4) + p("M-164,-20 C-186,-226 186,-226 164,-20 L150,40 L-150,40Z", toc)
    if k == "ong":
        return ""
    return p("M-160,0 C-184,-226 184,-226 160,0 L146,44 L-146,44Z", toc)


def _toc_truoc(k, toc, sang, vai):
    if k == "nu":
        return (p("M-156,-30 C-166,-190 166,-190 156,-30 C150,-70 130,-100 104,-116 C96,-92 70,-84 52,-108 C30,-78 -14,-78 -34,-110 C-60,-78 -96,-84 -108,-112 C-134,-94 -150,-66 -156,-30Z", toc)
                + l("M-96,-150 C-60,-172 -20,-176 10,-172 M50,-164 C80,-156 100,-140 114,-122", 8, sang, .8)
                + p("M-164,-88 C-140,-206 140,-206 164,-88 C130,-168 -130,-168 -164,-88Z", G("#ffe06a", "#f7a823")) + "".join(e(x, y, 7, 7, "#fff", 0, o=.9) for x, y in ((-118, -142), (-62, -164), (62, -164), (118, -142)))
                + p("M-6,-178 C-60,-226 -76,-170 -10,-164Z M6,-178 C60,-226 76,-170 10,-164Z", G("#ffe06a", "#f7a823"), 7) + e(0, -172, 14, 13, "#f7a823", 7))
    if k == "ban_nu":
        return (p("M-160,0 C-176,-200 176,-200 160,0 C150,-60 120,-110 20,-138 C-20,-90 -110,-70 -140,-40Z", toc) + l("M-90,-128 C-50,-156 0,-164 40,-158 M96,-124 q28,22 38,54", 8, sang, .8)
                + g(p("M0,8 C-26,-14 -6,-28 0,-12 C6,-28 26,-14 0,8Z", "#ff7b8f", 5), 116, -112, 1.5, 14))
    if k == "nam":
        return p("M-160,-16 C-186,-150 -120,-232 -10,-222 C60,-250 176,-190 162,-16 C150,-40 146,-72 128,-104 C70,-78 -20,-92 -60,-124 C-80,-96 -124,-90 -140,-60Z", toc) + l("M-108,-150 C-70,-192 -20,-198 20,-190 M60,-194 C100,-184 122,-156 130,-130", 9, sang, .8)
    if k == "ban_nam":
        return p("M-160,-10 C-180,-110 -168,-150 -150,-160 L-160,-206 L-104,-190 L-92,-248 L-38,-206 L8,-262 L36,-208 L96,-244 L102,-188 L160,-200 L148,-152 C170,-120 172,-70 160,-10 C150,-60 136,-88 112,-104 L76,-78 L48,-112 L6,-78 L-26,-114 L-66,-80 L-96,-108 C-130,-90 -150,-60 -160,-10Z", toc) + l("M-110,-160 L-78,-196 M-20,-170 L6,-214 M70,-168 L94,-200", 8, sang, .8)
    if k == "be":
        return (g(p("M-10,0 C-30,-60 -70,-60 -80,-96 C-30,-104 0,-80 6,-40 C20,-84 60,-96 84,-80 C70,-44 30,-40 14,0Z", toc, 7), 0, -186, .9, vai) + p("M-160,-4 C-184,-226 184,-226 160,-4 C152,-40 150,-60 142,-78 C60,-62 -60,-62 -142,-78 C-150,-60 -152,-40 -160,-4Z", toc)
                + l("M-104,-140 C-70,-176 -20,-184 20,-180", 9, sang, .8))
    if k == "ba":
        return p("M-160,-4 C-176,-196 176,-196 160,-4 C150,-60 110,-112 0,-128 C-110,-112 -150,-60 -160,-4Z", toc) + l("M-120,-96 C-80,-140 -40,-156 0,-160 C40,-156 80,-140 120,-96 M-84,-150 q84,-40 168,0", 6, "#8f88a6", .6)
    return (p("M-150,-70 C-196,-60 -190,40 -146,54 C-150,10 -150,-30 -140,-70Z", toc, 7) + p("M150,-70 C196,-60 190,40 146,54 C150,10 150,-30 140,-70Z", toc, 7) + l("M-70,-128 C-40,-146 0,-150 30,-146", 12, "#fff", .55)
            + l("M-40,-160 q40,-26 80,2 M-20,-172 q30,-18 60,4", 6, "#a8a2ba"))


def _nguoi(kieu, dien=None):
    """(da, tóc, tóc sáng, áo, quần), theo hình dáng riêng nếu có."""
    goc = NGUOI[kieu]
    return goc if not dien else tuple(dien.get(k) or q for k, q in zip(("da", "mau_toc", "sang", "mau_ao", "quan"), goc))


def dau_nguoi(kieu="nu", mood="vui", t=0.0, nhin=(0, 0), them="", mu="", talk=0.0, to=1.06, dien=None):
    """Đầu người. dien: hình dáng riêng (ban_hang_dien_vien.py), không có thì là người gốc. them: hình gắn lên mặt (bọt, mụn, vết đỏ); mu: mũ bảo hiểm khi đi xe."""
    if NET[0]:
        import ban_hang_net_viet as NV
        return NV.dau(kieu, mood, t, nhin, them, mu, talk, dien)
    da, toc, sang, _, _ = _nguoi(kieu, dien)
    kt = (dien or {}).get("toc") or ""
    if kt:
        import ban_hang_dien_vien as DV
    toc, vai = G(*toc), sin(t * 2.2) * 4
    s = (DV.toc_sau(kt, toc, vai, sang) if kt else _toc_sau(kieu, toc, vai)) if not mu else (_toc_sau("nu", toc, vai) if kieu in ("nu", "ban_nu") else "")
    s += e(-152, 24, 24, 34, da[1]) + e(152, 24, 24, 34, da[1])
    if kieu in ("nu", "ban_nu", "ba"):
        s += e(-154, 64, 9, 9, "#ffd45e", 5) + e(154, 64, 9, 9, "#ffd45e", 5)
    s += p(KHUON, G(*da)) + f_("M-30,168 C70,176 148,76 146,-30 C120,80 60,140 -30,168Z", da[1], .55)
    s += e(-98, 66, 30, 18, "#ff8a7d", 0, o=.5) + e(98, 66, 30, 18, "#ff8a7d", 0, o=.5) + l("M-112,60 l-6,14 M-96,60 l-6,14 M88,60 l-6,14 M104,60 l-6,14", 4, "#ee6a62", .6)
    if kieu in ("ba", "ong"):
        s += l("M-108,34 q-14,10 -20,26 M108,34 q14,10 20,26 M-58,98 q-12,16 -8,32 M58,98 q12,16 8,32", 5, da[1]) + l("M-40,-108 q40,-10 80,0", 5, da[1])
    s += mat_mui(mood, t, nhin, 62, to, 88, 1.0, talk, mi=kieu in ("nu", "ban_nu", "ba")) + l("M-12,46 Q0,60 14,46", 7, "#b8623d")
    if kieu == "ong":
        s += p("M0,66 C-30,52 -74,66 -84,88 C-50,92 -20,90 0,78 C20,90 50,92 84,88 C74,66 30,52 0,66Z", "#f4f2f8", 6)
    s += them + ((DV.toc_truoc(kt, toc, sang, vai, dien.get("mu") or "#ff7b6e") if kt else _toc_truoc(kieu, toc, sang, vai)) if not mu else mu_bao_hiem(mu))
    if kieu in ("ba", "ong"):
        s += "".join(e(d * 62, 2, 54, 52, "#ffffff", 7, "#5a4a78", .18) + f'<ellipse cx="{d * 62}" cy="2" rx="54" ry="52" fill="none" stroke="#5a4a78" stroke-width="8"/>' for d in (-1, 1)) + l("M-10,-4 q10,-8 20,0 M-116,-6 L-150,-14 M116,-6 L150,-14", 7, "#5a4a78")
    if do := (dien or {}).get("do"):
        import ban_hang_dien_vien as DV
        s += DV.do_deo([d for d in do if d != "tai_nghe" or not mu])
    return s


def mu_bao_hiem(mau="#ff7e93"):
    return (p("M-172,-70 C-186,-262 186,-262 172,-70 C120,-104 -120,-104 -172,-70Z", G(B.nhat(mau, .2), B.dam(mau, .2))) + l("M-110,-176 C-80,-206 -40,-214 -10,-214", 12, "#ffffff", .7)
            + p("M-120,-92 C-60,-128 60,-128 120,-92 C70,-84 -70,-84 -120,-92Z", B.dam(mau, .35), 7) + l("M-152,-60 C-150,40 -90,150 0,186 C90,150 150,40 152,-60", 12) + l("M-152,-60 C-150,40 -90,150 0,186 C90,150 150,40 152,-60", 5, "#4a4275"))


def ban_tay(kieu="nam", q=0.0, k=1.0, da=DA):
    if kieu == "xoe":
        s = "".join(tay(f"M{x * .5},0 L{x},{y}", da[0], 20, 6) for x, y in ((-44, -40), (-20, -66), (8, -70), (34, -54))) + tay("M22,14 L58,-4", da[0], 20, 6) + e(0, 6, 36, 36, G(*da), 7) + f_("M-26,-14 L26,-14 L28,20 L-28,20Z", da[0])
    elif kieu == "chi":
        s = tay("M0,-10 L0,-84", da[0], 24, 7) + e(0, 10, 38, 34, G(*da), 7) + l("M-10,-4 q10,10 22,2 M-8,12 q10,10 24,2", 5, "#b8623d") + f_("M-9,-30 h18 v26 h-18Z", da[0])
    elif kieu == "thich":
        s = tay("M-6,-10 L-6,-74", da[0], 28, 7) + e(0, 10, 40, 34, G(*da), 7) + l("M4,-8 h30 M4,8 h32 M4,24 h26", 5, "#b8623d") + f_("M-17,-26 h22 v26 h-22Z", da[0])
    else:
        s = e(0, 0, 36, 34, G(*da), 7) + l("M-14,-14 q8,10 0,24 M2,-18 q8,12 0,28 M18,-14 q6,10 0,22", 5, "#b8623d")
    return g(s, 0, 0, k, q)


def _tay_dang(dang, t):
    """(tay trái, tay phải): mỗi tay (khuỷu, bàn tay, kiểu bàn tay, xoay)."""
    n = 14 * sin(t * 9)
    d = {
        "chong_nanh": (((-320, 420), (-196, 520), "nam", 0), ((320, 420), (196, 520), "nam", 0)),
        "chi": (None, ((300, 420), (320, 170 + n * .5), "chi", 24)),
        "chi_xuong": (None, ((300, 440), (330, 620 + n * .5), "chi", 150)),
        "vay": (None, ((330, 400), (330 + n, 90), "xoe", 14 + n)),
        "om_dau": (((-330, 240), (-176, -40), "xoe", 30), ((330, 240), (176, -40), "xoe", -30)),
        "om_ma": (((-310, 380), (-140, 110), "xoe", 24), ((310, 380), (140, 110), "xoe", -24)),
        "om_bung": (((-310, 460), (-60, 520 + n * .4), "xoe", 80), ((310, 460), (70, 540 + n * .4), "xoe", -80)),
        "bit_mui": (None, ((310, 380), (30, 70), "nam", 0)),
        "cam": (((-290, 500), (-120, 470), "nam", 0), ((290, 500), (120, 470), "nam", 0)),
        "gio_len": (None, ((330, 380), (300, 60 + n * .4), "nam", 0)),
        "nghi": (((-250, 560), (60, 470), "nam", 0), ((300, 470), (90, 176), "nam", 0)),
        "hoan_ho": (((-340, 260), (-290, -60 + n), "xoe", -18), ((340, 260), (290, -60 - n), "xoe", 18)),
        "gai": (None, ((330, 260), (150 + n, -100), "xoe", -40)),
        "thich": (None, ((310, 420), (290, 250 + n * .3), "thich", 8)),
        "nhun_vai": (((-300, 480), (-330, 340 + n * .2), "xoe", -50), ((300, 480), (330, 340 + n * .2), "xoe", 50)),
        "che_mat": (((-300, 330), (-66, 20), "xoe", 12), ((300, 330), (66, 20), "xoe", -12)),
        "khoanh_tay": (((-330, 480), (96, 400), "nam", 0), ((330, 510), (-96, 460), "nam", 0)),
        "dut_tui": (((-330, 470), (-168, 610), "", 0), ((330, 470), (168, 610), "", 0)),
        "moi": (((-320, 420), (-196, 520), "nam", 0), ((320, 480), (370, 370 + n * .4), "xoe", 60)),
        "chap_tay": (((-310, 520), (-30, 400 + n * .3), "xoe", 16), ((310, 520), (30, 400 + n * .3), "xoe", -16)),
        "dat_nguc": (None, ((320, 520), (40, 380), "xoe", -70)),
        "quyet_tam": (((-320, 420), (-196, 520), "nam", 0), ((340, 460), (262, 230 + n * .5), "nam", 0)),
        "dau_dau": (((-320, 420), (-196, 520), "nam", 0), ((340, 260), (164, -10), "xoe", -30)),
        "xoa_co": (None, ((350, 330), (120, 176 + n * .3), "xoe", -60)),
        "chi_ngang": (((-320, 420), (-196, 520), "nam", 0), ((300, 400), (400, 330 + n * .3), "chi", 80)),
        "can": (((-320, 420), (-196, 520), "nam", 0), ((340, 440), (250, 236 + n * .3), "xoe", 0)),
        "cham_ma": (None, ((330, 400), (136, 112), "xoe", -24)),
        "tay_ngang": (((-300, 420), (-380, 470 + n * .3), "xoe", -70), ((300, 420), (380, 470 - n * .3), "xoe", 70)),
    }
    trai, phai = d.get(dang.rstrip("~"), (None, None))
    if dang.endswith("~"):   # đổi tay trái phải
        trai, phai = (((-q[0][0], q[0][1]), (-q[1][0], q[1][1]), q[2], -q[3]) if q else None for q in (phai, trai))
    return trai, phai


DANG = {"buong": "buông tay", "chong_nanh": "chống nạnh", "chi": "chỉ tay lên", "vay": "vẫy tay", "om_dau": "ôm đầu", "om_ma": "ôm má", "om_bung": "ôm bụng", "bit_mui": "bịt mũi", "cam": "ôm, cầm vật bằng hai tay", "gio_len": "giơ vật lên bằng một tay",
        "nghi": "chống cằm nghĩ", "hoan_ho": "giơ hai tay hoan hô", "gai": "gãi đầu", "thich": "giơ ngón cái", "nhun_vai": "nhún vai", "che_mat": "che mặt xấu hổ",
        "khoanh_tay": "khoanh tay trước ngực", "dut_tui": "đút tay túi quần", "moi": "chìa tay giới thiệu", "chap_tay": "chắp tay năn nỉ, cảm ơn", "dat_nguc": "đặt tay lên ngực", "quyet_tam": "nắm tay quyết tâm", "dau_dau": "một tay bóp trán", "xoa_co": "một tay xoa cổ", "chi_ngang": "chỉ sang bên", "can": "xoè tay cản lại", "cham_ma": "một tay chạm má", "tay_ngang": "dang hai tay thấp, kiểu trời ơi"}
HAI_TAY_CAO = {"om_dau", "om_ma", "hoan_ho", "che_mat"}   # hai tay cùng đưa lên đầu: dùng ít thôi


CAT = "<!--than-->"   # chỗ nối chân với thân


THAN = "M-206,652 L-196,330 C-190,250 -110,222 -50,214 Q0,262 50,214 C110,222 190,250 196,330 L206,652 Q0,690 -206,652Z"
THAN_VAY = "M-262,806 L-196,330 C-190,250 -110,222 -50,214 Q0,262 50,214 C110,222 190,250 196,330 L262,806 Q0,850 -262,806Z"


def mac_len(mac):
    """Sản phẩm là áo, váy: ảnh thật phủ lên thân, tay áo vẽ cùng màu. mac: {anh, w, h, mau, loai}."""
    d = THAN_VAY if mac["loai"] == "vay" else THAN
    cao, day_ = (620, 820) if mac["loai"] == "vay" else (490, 672)
    k = max(cao / mac["h"], (540 if mac["loai"] == "vay" else 424) / mac["w"])
    y = 186 + mac["h"] * k / 2 if mac["h"] * k < cao * 1.25 else (186 + day_) / 2
    return p(d, G(*mac["mau"])) + f'<clipPath id="macao"><path d="{d}"/><path d="M-104,176 H104 L150,262 H-150Z"/></clipPath><g clip-path="url(#macao)">{g(mac["anh"], 0, y, k)}</g>' + p(d.split(" C-190")[0].replace("M", "M") + " C-190,250 -150,232 -110,224 M110,224 C150,232 190,250 " + d.split("190,250 ")[-1].split("Z")[0], "none", 8)


def _than(kieu, t, di, dien=None, mac=None):
    if NET[0]:
        import ban_hang_net_viet as NV
        return NV.than(kieu, t, di, dien, mac)
    da, _, _, ao, quan = _nguoi(kieu, dien)
    ka = (dien or {}).get("ao") or ""
    ao = mac["mau"] if mac else ao
    b = sin(t * 11) * di
    s = e(0, 902, 190, 22, O, 0, o=.22)
    for d in (-1, 1):
        lech = d * b * 60
        s += tay(f"M{d * 84},600 L{d * 86 + lech:.0f},{836 - max(0, d * b) * 40:.0f}", quan[0] if d < 0 else B.mix(quan[0], quan[1], .5), 104)
        s += g(p("M-46,-34 h70 q56,8 60,52 h-130Z" if d > 0 else "M46,-34 h-70 q-56,8 -60,52 h130Z", G("#ffffff", "#ff7b8f") if kieu in ("nu", "ban_nu", "be") else G("#f4f4ff", "#6f7fa8"), 7), d * 86 + lech, 872 - max(0, d * b) * 40)
    s += CAT + p("M-46,130 L-46,230 L46,230 L46,130Z", G(da[1], B.dam(da[1], .12))) + p("M-206,652 L-196,330 C-190,250 -110,222 -50,214 Q0,262 50,214 C110,222 190,250 196,330 L206,652 Q0,690 -206,652Z", G(*ao))
    s += f_("M120,236 C180,254 192,300 194,340 L202,648 L130,660 C150,500 150,340 120,236Z", O, .15)
    if mac:
        return s + mac_len(mac)
    if ka:
        import ban_hang_dien_vien as DV
        if ka not in DV.AO_GOC:
            return s + DV.ao(ka, ao, t)
        kieu = DV.AO_GOC[ka]
    if kieu in ("nu", "ba"):
        s += p("M-52,212 Q-70,250 -34,300 L0,262 L34,300 Q70,250 52,212 Q0,250 -52,212Z", "#f6fffb", 7) + "".join(e(0, y, 8, 8, "#fff", 5) for y in (340, 430, 520))
        s += "".join(g(p("M0,8 C-26,-14 -6,-28 0,-12 C6,-28 26,-14 0,8Z", "#fff1a8", 3, "#e2a92f"), x, y, .9) for x, y in ((-120, 340), (-90, 470), (110, 360), (90, 490), (-140, 580), (140, 600)))
    elif kieu in ("nam", "be"):
        s += l("M-190,400 Q0,440 190,400 M-196,500 Q0,540 198,500 M-202,596 Q0,636 202,596", 26, "#ffffff", .7) + l("M-50,214 Q0,262 50,214", 16, "#fff")
    elif kieu == "ban_nam":
        s += p("M-52,212 L-20,300 L0,262 L20,300 L52,212 Q0,250 -52,212Z", "#fff", 7) + p("M-14,270 h28 l12,120 l-26,34 l-26,-34Z", G("#ff7b6e", "#c8334a"), 6)
    elif kieu == "ong":
        s += p("M-70,226 L-20,420 L0,652 L-206,652 L-196,330 C-190,260 -120,234 -70,226Z M70,226 L20,420 L0,652 L206,652 L196,330 C190,260 120,234 70,226Z", G("#8a6a50", "#5a4030"), 7) + "".join(e(0, y, 7, 7, "#fff", 4) for y in (330, 440, 550))
    else:
        s += l("M-60,214 Q0,280 60,214", 16, "#ffffff", .9) + g(p("M0,20 C-80,-50 -30,-96 0,-50 C30,-96 80,-50 0,20Z", "#fff", 6), 0, 440, .9)
    return s


def nguoi(kieu="nu", mood="vui", t=0.0, dang="buong", di=0.0, cam="", nhin=(0, 0), them="", mu="", talk=0.0, tay_rieng=None, chan=True, dien=None, than=None, mac=None):
    """Cả người, đứng ở y = 900. cam: hình cầm trên tay (gốc ở giữa vật). di: 0 đến 1, đang bước. than: thở, nghiêng, cúi, xoay vai (ban_hang_cu_chi.than_nguoi)."""
    da, _, _, ao, _ = _nguoi(kieu, dien)
    ao_, doi = (mac, None) if mac and mac["loai"] in ("ao", "vay") else (None, mac)
    ao = ao_["mau"] if ao_ else ao
    be = kieu == "be"
    trai, phai = tay_rieng or _tay_dang("cam" if cam and dang not in ("gio_len", "cam") else dang, t)
    s, truoc = _than(kieu, t, di, dien, ao_), ""
    for d, a in ((-1, trai), (1, phai)):
        co = a is not None
        (kx, ky), (hx, hy), ki, q = a or ((d * 268, 430), (d * 246, 610 + d * sin(t * 11) * di * 40), "nam", 0)
        x0, y0 = d * 168, 320
        ong = ao_["tay"] if ao_ else "dai"
        v = (tay(f"M{x0},{y0} Q{kx},{ky} {hx:.0f},{hy:.0f}", da[0], 58) + (tay(f"M{x0},{y0} Q{x0 + .42 * (kx - x0):.0f},{y0 + .42 * (ky - y0):.0f} {.336 * x0 + .487 * kx + .176 * hx:.0f},{.336 * y0 + .487 * ky + .176 * hy:.0f}", ao[0], 80) if ong == "ngan" else "") if ong != "dai" else tay(f"M{x0},{y0} Q{kx},{ky} {hx:.0f},{hy:.0f}", ao[0], 68) + l(f"M{x0 + 10 * d},{y0 + 20} Q{kx + 8 * d},{ky + 4} {(kx + hx) / 2 + 12 * d:.0f},{(ky + hy) / 2:.0f}", 12, ao[1], .6))
        v = (v, g(ban_tay(ki, da=da), hx, hy, 1.25, q) if ki else "")
        if co and hy < 260:
            truoc += v[0] + v[1]
        elif co and cam and dang in ("cam", "buong") or co and cam and trai and phai:
            s += v[0]
            truoc += v[1]
        else:
            s += v[0] + v[1]
    vat = ""
    if cam:
        vat = g(cam, 0, 430) if dang != "gio_len" else g(cam, 320, -60 + 5 * sin(t * 9))
    h = than or {"q": 0, "cui": 0, "xoay": 0, "tho": 0, "dx": 0, "dy": 0, "dq": 0}
    xoay, cui = max(-1, min(1, h["xoay"])), max(-1, min(1.6, h["cui"]))
    dau = g(dau_nguoi(kieu, mood, t, (nhin[0] + xoay * .7, nhin[1] + cui * .25), them, mu, talk, dien=dien), xoay * 24 + h["dx"], sin(t * 2.6) * 4 + di * abs(sin(t * 11)) * -8 + cui * 20 + h["dy"] - 5 * h["tho"], 1, sin(t * 1.7) * 1.2 + h["dq"])
    if doi and doi["loai"] == "mu":   # mũ, nón: đội lên đầu
        dau += g(doi["anh"], xoay * 24 + h["dx"], -176 + sin(t * 2.6) * 4 + cui * 20 + h["dy"] - 5 * h["tho"], 380 / doi["w"], h["dq"])
    elif doi and doi["loai"] == "tui":   # túi: đeo bên hông
        vat += l("M-120,226 Q40,420 206,560", 26) + l("M-120,226 Q40,420 206,560", 12, B.mix(*doi["mau"], .5)) + g(doi["anh"], 214, 610 + 6 * sin(t * 2), min(270 / doi["w"], 280 / doi["h"]), 4 * sin(t * 1.7))
    elif doi and doi["loai"] == "co":   # gối cổ, khăn choàng: ôm quanh cổ
        vat += g(doi["anh"], xoay * 10, 236 + cui * 8, 380 / doi["w"], h["dq"] * .5)
    chan_, s = s.split(CAT)
    if than:   # thân, tay và đầu xoay quanh hông, chân đứng yên
        hong = 40 + 640 * .68 if be else 640
        mo = f'<g transform="translate(0 {hong:.0f}) rotate({h["q"]:.2f}) scale({1 - .07 * abs(xoay) + .008 * h["tho"]:.4f} {1 - .035 * cui + .012 * h["tho"]:.4f}) translate(0 {-hong:.0f})">'
        return g(chan_, 0, 40, .68) + mo + g(s, 0, 40, .68) + g(dau, 0, 0, .98) + g(vat + truoc, 0, 40, .68) + "</g>" if be else chan_ + mo + s + dau + vat + truoc + "</g>"
    s = chan_ + s
    if be:   # trẻ con: đầu to, người nhỏ
        return g(s, 0, 40, .68) + g(dau, 0, 0, .98) + g(vat + truoc, 0, 40, .68)
    return s + dau + vat + truoc


# --- đồ vật thành nhân vật -----------------------------------------------------------

DO = {"mu_bao_hiem": "mũ bảo hiểm", "vuong_mien": "vương miện (kẻ cầm đầu)", "kinh_den": "kính đen (ngầu, giang hồ)", "non_la": "nón lá", "mu_canh_sat": "mũ cảnh sát", "ria_mep": "ria mép", "bang_mat": "bịt một mắt kiểu cướp biển",
      "khan_ran": "khăn rằn quấn đầu", "mu_len": "mũ len mùa đông", "no": "nơ cài đầu", "ca_vat": "cà vạt", "vali": "xách vali", "loa": "cầm loa", "co": "cầm cờ trắng đầu hàng", "bua": "cầm búa"}
TREN_DAU = {"mu_bao_hiem", "vuong_mien", "non_la", "mu_canh_sat", "khan_ran", "mu_len", "no"}
TREN_MAT = {"kinh_den", "ria_mep", "bang_mat"}


def gang(q=0.0, k=1.0):
    """Bàn tay đeo găng trắng, gốc ở lòng bàn tay."""
    return g("".join(tay(f"M{x * .5},0 L{x},{y}", "#fff", 20, 6) for x, y in ((-34, -40), (-10, -62), (16, -58))) + tay("M22,14 L52,-8", "#fff", 20, 6) + e(0, 4, 32, 32, "#fff", 7) + f_("M-22,-14 L22,-14 L24,20 L-24,20Z", "#fff"), 0, 0, k, q)


def do_dau(ten, w):
    """Đồ đội đầu, gốc ở mép dưới của mũ, rộng khoảng w."""
    s = {
        "mu_bao_hiem": lambda: p("M-100,10 C-108,-130 108,-130 100,10 C50,-12 -50,-12 -100,10Z", G("#ff7e93", "#d12a55")) + l("M-62,-56 C-46,-84 -24,-92 -6,-92", 9, "#fff", .6) + p("M-74,4 C-36,-20 36,-20 74,4 C36,18 -36,18 -74,4Z", "#3a2450", 6),
        "vuong_mien": lambda: p("M-84,10 L-98,-92 L-46,-46 L0,-112 L46,-46 L98,-92 L84,10Z", G("#ffe98a", "#f0a21c")) + "".join(e(x, y, 11, 11, c, 5) for x, y, c in ((-98, -98, "#ff5b6e"), (0, -118, "#6fc3ff"), (98, -98, "#ff5b6e"))) + e(0, -26, 12, 14, "#ff5b6e", 5),
        "non_la": lambda: p("M-150,16 L0,-110 L150,16 Q0,52 -150,16Z", G("#fff0c2", "#e3b765")) + "".join(l(f"M{-150 + 50 * i * .5:.0f},{16 - 21 * i} Q0,{52 - 34 * i} {150 - 50 * i * .5:.0f},{16 - 21 * i}", 4, "#b98a3e", .7) for i in (1, 2, 3)),
        "mu_canh_sat": lambda: p("M-112,-30 C-130,-100 130,-100 112,-30 L90,0 L-90,0Z", G("#4a78d8", "#23418f")) + p("M-92,-14 H92 V14 H-92Z", "#1c2f66", 7) + p("M-84,14 Q0,56 84,14Z", "#141c3c", 7) + p("M0,-72 l10,18 l20,3 l-15,14 l4,20 l-19,-10 l-19,10 l4,-20 l-15,-14 l20,-3Z", "#ffe06a", 5),
        "khan_ran": lambda: p("M-104,14 C-110,-50 110,-50 104,14 C50,-6 -50,-6 -104,14Z", "#fff", 7) + "".join(l(f"M{x},-30 l10,34", 9, O, .8) for x in range(-80, 90, 28)) + p("M96,-6 l58,-22 l-10,34Z M100,2 l50,34 l-40,12Z", "#fff", 6),
        "mu_len": lambda: p("M-96,0 C-100,-140 100,-140 96,0Z", G("#6fc3ff", "#2b6fc0")) + r(-108, -18, 216, 38, "#fff", 18, 7) + e(0, -112, 28, 28, "#fff", 7) + l("M-50,-60 l16,16 l16,-16 l16,16 l16,-16 l16,16 l16,-16", 8, "#fff"),
        "no": lambda: p("M-10,-10 C-90,-70 -110,20 -12,6Z M10,-10 C90,-70 110,20 12,6Z", G("#ff9fb0", "#e2587c"), 7) + e(0, -4, 18, 17, "#e2587c", 7)}[ten]()
    return g(s, 0, 0, w / 200)


def _do_mat(do):
    s = ""
    if "kinh_den" in do:
        s += p("M-112,-34 H-6 Q-4,34 -58,36 Q-112,34 -112,-34Z M6,-34 H112 Q112,34 58,36 Q4,34 6,-34Z", G("#4a4568", "#120e24"), 7) + l("M-6,-24 H6", 10) + l("M-94,-18 l26,0 M24,-18 l26,0", 8, "#fff", .6)
    if "bang_mat" in do:
        s += l("M-130,-70 L120,-20", 9) + e(48, 2, 42, 42, "#241c3f", 6)
    if "ria_mep" in do:
        s += p("M0,46 C-20,30 -60,36 -92,66 C-60,70 -20,74 0,60 C20,74 60,70 92,66 C60,36 20,30 0,46Z", "#3a2a3c", 5)
    return s


def mat_vat(mood, t, talk=0.0, do=()):
    """Mặt gắn lên đồ vật; ban_hang_hinh.mat gọi tới đây khi đang vẽ kiểu này."""
    return (e(-80, 62, 20, 12, "#ff8a7d", 0, o=.55) + e(80, 62, 20, 12, "#ff8a7d", 0, o=.55) + mat_mui(mood, t, (sin(t * .9) * .5, .1), 46, .88, 60, .8, talk) + _do_mat(do))


def o_vat(than, w, h, t=0.0, do=(), dang="", chan=True, di=0.0, mau_tay="#f7bd3a"):
    """Gắn tay chân, mũ, đồ cầm lên một vật rộng w cao h (tâm ở gốc). Chân đứng ở y = h/2 + 74."""
    y, n, s, sau = h / 2, 12 * sin(t * 9), "", ""
    if chan:
        b = sin(t * 13) * di
        for d in (-1, 1):
            x = d * min(w * .17, 60)
            s += tay(f"M{x},{y - 20} L{x + d * b * 30:.0f},{y + 46 - max(0, d * b) * 26:.0f}", O, 12, 0)
            s += g(p("M-20,-8 h34 q28,4 28,26 h-62Z" if d > 0 else "M20,-8 h-34 q-28,4 -28,26 h62Z", G("#ff7b6e", "#d63e52"), 6), x + d * b * 30, y + 52 - max(0, d * b) * 26)
    X, Y = w * .42, h * .06
    cho = {"": ((-X - 56, Y + 74, -160), (X + 56, Y + 74, 160)), "chong_nanh": ((-X + 6, Y + 70, 60), (X - 6, Y + 70, -60)), "gio_tay": ((-X - 60, Y - 120 + n, -10), (X + 60, Y - 120 - n, 10)), "chi": ((-X - 56, Y + 74, -160), (X + 96, Y - 40 + n * .5, 60)),
           "vay": ((-X - 56, Y + 74, -160), (X + 64, Y - 110, n * 1.6)), "chan": ((-X - 92, Y - 14, -70), (X + 92, Y - 14, 70)), "lam_xau": ((-X - 60, Y - 84 + n, 20), (X + 60, Y - 84 - n, -20)), "xoa_tay": ((-26 + n, Y + 96, 40), (26 - n, Y + 96, -40))}
    tr, ph = cho.get(dang, cho[""])
    truoc = ""
    for d, (hx, hy, q) in ((-1, tr), (1, ph)):
        v = tay(f"M{d * X:.0f},{Y:.0f} Q{(d * X + hx) / 2 + d * 34:.0f},{(Y + hy) / 2 + 16:.0f} {hx:.0f},{hy:.0f}", O, 13, 0)
        c = ""
        if d > 0:
            if "vali" in do:
                c = g(r(-60, 10, 120, 92, G("#d98a4a", "#9a5426"), 14, 7) + p("M-24,10 V-8 H24 V10", "none", 9) + l("M-60,50 H60", 7, "#ffe06a"), 0, 0, 1, -q + n * .3)
            elif "loa" in do:
                c = g(p("M-10,-16 L70,-58 V46 L-10,16Z", G("#ffffff", "#ff7b6e"), 7) + r(-34, -18, 28, 36, "#ff5b6e", 8, 7), 0, -20, 1.1, -q - 14)
            elif "co" in do:
                c = g(l("M0,40 V-170", 12) + p(f"M4,-168 q50,{n - 18:.0f} 104,0 v72 q-54,{18 - n:.0f} -104,0Z", "#fff", 7), 0, 0, 1, -q + n)
            elif "bua" in do:
                c = g(tay("M0,50 V-120", "#d98a4a", 20, 6) + r(-56, -168, 112, 62, G("#cfd6ea", "#7f88a8"), 12, 7), 0, 0, 1, -q + n * 1.6)
        w1 = v + c + g(gang(), hx, hy, 1, q)
        if dang == "xoa_tay":
            truoc += w1
        else:
            sau += w1
    dau = next((x for x in do if x in TREN_DAU), None)
    mu = g(do_dau(dau, min(260, max(130, w * .62))), 0, -h / 2 + h * .09, 1, 4 * sin(t * 3)) if dau else ""
    vat = g(p("M-16,0 h32 l12,64 l-28,30 l-28,-30Z", G("#ff5b6e", "#b3203f"), 6), 0, h * .30, .9) if "ca_vat" in do else ""
    return s + sau + than + vat + mu + truoc


# --- xe máy nhìn từ phía trước, và người lái ----------------------------------------------

BIEN_SO = ("59-M1", "59-X3", "51-K8", "30-H2", "36-B5", "43-C1", "75-F1")
MAU_XE = (("#ff6b5e", "#c62f3c"), ("#6fc3ff", "#2b6fc0"), ("#8fe07a", "#3d9a4a"), ("#ffb347", "#dd6a1e"), ("#c9a5ff", "#7a4fc9"))


def xe(i=0, t=0.0):
    c = MAU_XE[i % 5]
    s = e(0, 196, 120, 18, O, 0, o=.25) + r(-24, 96, 48, 96, "#2c2740", 22) + r(-10, 104, 20, 80, "#5a5478", 9, 0)
    s += p("M-70,-20 C-96,40 -70,120 -40,140 L40,140 C70,120 96,40 70,-20Z", G(*c)) + l("M-50,6 C-64,50 -52,92 -36,112", 9, "#ffffff", .5)
    s += tay("M-120,-62 L120,-62", "#4a4568", 16, 6) + l("M-128,-62 h34 M94,-62 h34", 24, O) + l("M-100,-70 L-122,-128 M100,-70 L122,-128", 8) + e(-128, -142, 26, 18, "#cfe6ff", 6) + e(128, -142, 26, 18, "#cfe6ff", 6)
    s += p("M-56,-70 C-50,-108 50,-108 56,-70 L46,-22 L-46,-22Z", G(*c)) + e(0, -58, 30, 26, R("#ffffff", "#ffe27a"), 7) + e(0, -58, 74, 66, R("#fff3a8", "#fff3a8", .5, .5, .5, .6, 0), 0)
    s += e(-52, 30, 12, 9, "#ffb638", 5) + e(52, 30, 12, 9, "#ffb638", 5) + r(-32, 64, 64, 30, "#fff", 4, 5) + chu(BIEN_SO[i % 7], 0, 87, 17, O)
    return s


def nguoi_di_xe(kieu, i, mood, t, dien=None, talk=0.0):
    """Người lái xe nhìn từ trước, đầu đội mũ bảo hiểm. Bánh xe chạm đất ở y = 196."""
    _, _, _, ao, _ = _nguoi(kieu, dien)
    s = p("M-100,70 L-92,-70 C-86,-120 86,-120 92,-70 L100,70Z", G(*ao)) + tay("M-88,-60 Q-160,-10 -112,44", ao[0], 38, 7) + tay("M88,-60 Q160,-10 112,44", ao[0], 38, 7) + xe(i, t)
    return s + g(dau_nguoi(kieu, mood, t, mu=("#ff7e93", "#6fc3ff", "#ffc93c", "#8fe07a", "#c9a5ff")[i % 5], talk=talk, dien=dien), 0, -226 + 3 * sin(t * 16 + i), .56, 2 * sin(t * 5 + i))


# --- sản phẩm có tay chân -------------------------------------------------------------------

VAI_SP = {"canh_sat": "cảnh sát phân luồng: thổi còi, vung gậy", "sieu_nhan": "siêu nhân khoác áo choàng", "vo_si": "võ sĩ đeo găng đấm bốc", "don_dep": "người dọn dẹp cầm chổi", "tho": "bác thợ đội mũ, cầm cờ lê", "dau_bep": "đầu bếp đội mũ, cầm vá", "bao_ve": "bảo vệ cầm khiên chắn"}


def san_pham(anh, w, h, vai="sieu_nhan", t=0.0, vay=0.0, coi=False, di=0.0, dang="", dinh=None):
    """Ảnh thật của sản phẩm (anh đã vẽ quanh gốc, rộng w cao h) thành nhân vật. Chân đứng ở y = h/2 + 96. dinh: (x, y, bề ngang) chỗ cao nhất của sản phẩm, để đội mũ."""
    dx, dy, dw, *neo = dinh or (0, -h / 2, w)
    vt, vp, ct, cp = neo or (-w * .42, w * .42, h / 2 - 16, h / 2 - 16)   # chỗ tay trái, tay phải, chân trái, chân phải mọc ra, theo đúng dáng sản phẩm
    y, X = h / 2, w / 2
    k = min(1.25, max(.75, h / 620))
    n, m = sin(t * 9), sin(t * 5)
    s = e(0, y + 98, max(120, X * .9), 22, O, 0, o=.28)
    if vai == "sieu_nhan":
        a = 26 * sin(t * 6)
        s += p(f"M{-X * .8:.0f},{-y * .72:.0f} C{-X - 130 * k - a:.0f},{y * .1:.0f} {-X - 90 * k:.0f},{y * .7:.0f} {-X - 60 * k + a:.0f},{y + 50:.0f} Q0,{y - 10:.0f} {X + 60 * k + a:.0f},{y + 50:.0f} C{X + 90 * k:.0f},{y * .7:.0f} {X + 130 * k - a:.0f},{y * .1:.0f} {X * .8:.0f},{-y * .72:.0f}Z", G("#ff6b6e", "#b51f3c"))
    b = sin(t * 12) * di
    for d in (-1, 1):
        x = d * min(X * .42, 74)
        s += tay(f"M{x:.0f},{min(ct if d < 0 else cp, y - 16):.0f} L{x + d * 8 + d * b * 30:.0f},{y + 66 - max(0, d * b) * 30:.0f}", O, 15, 0)
        s += g(p("M-26,-4 h44 q30,4 30,30 h-76Z" if d > 0 else "M26,-4 h-44 q-30,4 -30,30 h76Z", G("#ff7b6e", "#d63e52"), 6), x + d * 10 + d * b * 30, y + 66 - max(0, d * b) * 30)
    va = -y * .06   # vai
    px, py = X + 78 * k, va - 60 * k + n * vay * 46
    tx, ty = -X - 70 * k, va + 40 * k + m * 8
    if dang == "gio_cao":
        px, py, tx, ty = X + 60 * k, va - 190 * k + n * 10, -X - 60 * k, va - 190 * k - n * 10
    elif dang == "chong_nanh":
        px, py, tx, ty = X + 8, va + 120 * k, -X - 8, va + 120 * k
    elif dang == "chi":
        px, py = X + 120 * k, va - 70 * k + m * 6
    cam, trai = "", ""
    if dang not in ("gio_cao", "chong_nanh"):
        if vai == "canh_sat":
            cam = tay("M0,-20 L0,-190", "#ffb43c", 34, 8) + l("M-6,-60 V-170", 9, "#fff3b0") + e(0, -120, 120, 150, R("#ffd36b", "#ffd36b", .5, .5, .5, .55, 0), 0)
        elif vai == "don_dep":
            cam = tay("M0,130 L0,-150", "#d98a4a", 18, 6) + p("M-46,130 h92 l24,96 q-70,26 -140,0Z", G("#ffe06a", "#e09a28"), 7) + l("M-34,160 l-8,60 M0,160 v66 M34,160 l8,60", 5, "#a86a18") + r(-50, 118, 100, 26, "#ff5b6e", 10, 6)
        elif vai == "tho":
            cam = g(tay("M0,40 L0,-110", "#cfd6ea", 26, 7) + p("M-44,-150 C-60,-200 -20,-226 -14,-226 V-180 H14 V-226 C20,-226 60,-200 44,-150 C30,-116 -30,-116 -44,-150Z", G("#e4e9f6", "#8f98b8"), 7), 0, 0)
        elif vai == "dau_bep":
            cam = tay("M0,40 L0,-130", "#cfd6ea", 16, 6) + p("M-46,-130 H46 C46,-190 -46,-190 -46,-130Z", G("#f4f7ff", "#9aa4c4"), 7)
        elif vai == "bao_ve":
            trai = g(p("M0,-130 C50,-100 90,-96 110,-96 C116,20 70,110 0,150 C-70,110 -116,20 -110,-96 C-90,-96 -50,-100 0,-130Z", G("#8fd0ff", "#2b6fc0")) + p("M0,-88 C34,-70 60,-66 74,-66 C78,14 46,76 0,106Z", "#fff", 0, o=.4) + l("M-40,0 L-8,36 L48,-40", 20, "#fff"), 0, 0, .95)
    q = 14 * n * vay
    for d, (hx, hy), vat in ((1, (px, py), cam), (-1, (tx, ty), trai)):
        v = tay(f"M{vt if d < 0 else vp:.0f},{va:.0f} Q{(d * X + hx) / 2 + d * 24:.0f},{(va + hy) / 2 + 30:.0f} {hx:.0f},{hy:.0f}", O, 18, 0)
        tay_ = gang() if vai != "vo_si" else g(p("M-46,30 C-64,-20 -50,-70 0,-70 C50,-70 62,-20 44,30Z", G("#ff6b6e", "#b51f3c")) + r(-40, 24, 80, 30, "#fff", 8, 6) + l("M-20,-46 q16,-10 30,-4", 8, "#fff", .7), 0, 0, 1.05)
        s += v + g(vat + g(tay_, 0, 0, 1, {"gio_cao": 0, "chong_nanh": -40 * d, "chi": 60 * d}.get(dang, -24 if d < 0 else 0)), hx, hy, k, q if d > 0 else 0)
    s += anh
    if vai == "canh_sat":
        cx, cy = tx, ty - 58 * k
        s += g(p("M-30,-14 h52 v14 h-12 a22,22 0 1 1 -40,-14Z", G("#ffe06a", "#f0a21c"), 6) + e(-12, 8, 7, 7, O, 0), cx, cy, 1.5 * k)
        if coi:
            s += "".join(l(f"M{cx - 70 - i * 28:.0f},{cy - 26 - i * 8:.0f} q-16,26 0,{52 + i * 16}", 8, "#fff", .9 * (sin(t * 20 + i) > -.3)) for i in (0, 1))
        s += g(do_dau("mu_canh_sat", min(300, max(170, dw * 1.15))), dx, dy + 10, 1, 3 * m)
    elif vai == "dau_bep":
        s += g(p("M-80,0 V-50 C-150,-60 -130,-150 -70,-134 C-50,-190 50,-190 70,-134 C130,-150 150,-60 80,-50 V0Z", G("#ffffff", "#d3dcef")) + l("M-80,-26 H80", 7), dx, dy + 12, min(1.3, max(.8, dw / 170)), 3 * m)
    elif vai == "tho":
        s += g(p("M-110,0 C-110,-120 110,-120 110,0Z", G("#ffe06a", "#f0a21c")) + p("M-26,-88 C-20,-104 20,-104 26,-88 L26,0 H-26Z", "#ffd23f", 6) + r(-134, -12, 268, 26, "#ffc93c", 13, 7), dx, dy + 12, min(1.3, max(.75, dw / 200)), 3 * m)
    return s


# --- đồ dùng trong cảnh ---------------------------------------------------------------------

def tui(trong=""):
    """Giỏ mây; trong: hình nằm trong giỏ, gốc ở đáy giỏ."""
    quai = "M-250,-300 C-250,-560 -90,-560 -90,-300 M250,-300 C250,-560 90,-560 90,-300"
    sau = l(quai, 34) + l(quai, 18, "#d98a4a") + e(0, -300, 330, 56, "#8f522f")
    truoc = p("M-330,-300 Q0,-210 330,-300 L286,120 Q0,180 -286,120Z", G("#ffd9a0", "#d98f4e")) + "".join(l(f"M{-318 + i * 8},{-250 + i * 62} Q0,{-165 + i * 60} {318 - i * 8},{-250 + i * 62}", 7, "#b9703a", .7) for i in range(6)) + "".join(l(f"M{x},-250 L{x * .88:.0f},140", 6, "#b9703a", .5) for x in range(-280, 290, 56))
    return sau + trong + truoc + g(p("M0,20 C-80,-50 -30,-96 0,-50 C30,-96 80,-50 0,20Z", G("#ff9fb0", "#e2587c")), 0, -20, 1.4)


def dien_thoai(noi):
    return r(-330, -620, 660, 1240, "#241c4a", 80, 10) + r(-296, -580, 592, 1160, G("#dff3ff", "#b9e0ff"), 50, 6) + r(-90, -566, 180, 36, "#241c4a", 18, 0) + noi


def ghe_dau():
    return r(-80, 0, 160, 30, G("#6fb6ff", "#2b6fc0"), 12) + l("M-60,30 L-76,110 M60,30 L76,110", 20, O) + l("M-60,30 L-76,110 M60,30 L76,110", 9, "#3f86dc")


def tra_da():
    return p("M-24,-34 L24,-34 L18,34 L-18,34Z", R("#fff", "#d99a3a", .4, .2, .9, .9, .9), 6) + l("M6,-34 L16,-76", 7, "#ff5b6e")


def ngon_tay(d):
    """Một ngón tay khổng lồ thò vào từ bên trái (d = -1) hay phải (d = 1), đầu ngón ở gốc."""
    s = l(f"M{d * 800},-190 L{d * 70},20", 236) + l(f"M{d * 800},-190 L{d * 70},20", 216, "#ffcfa3") + l(f"M{d * 800},-130 L{d * 100},70", 40, "#e89d70", .6)
    return s + g(p("M-70,-40 Q-80,40 0,52 Q60,40 50,-46 Q-10,-70 -70,-40Z", G("#ffe3ea", "#ff9fb6"), 7), d * 60, -10, 1.1, d * -24)


def gach(seed, n=16, w=340, h=170, mau=("#f1dfc6", "#e6c7aa", "#f8ecd8", "#e08c66")):
    rd, s = random.Random(seed), ""
    for i in range(n):
        y, k, q, c = -h * (i / n) ** 1.1, rd.uniform(.7, 1.25), rd.uniform(-30, 30), rd.choice(mau)
        s += g(p("M-58,-30 L20,-44 L62,-10 L44,38 L-40,42Z", G(c, B.dam(c, .3)), 7) + l("M-30,-14 l30,-4 M0,16 l26,-4", 5, B.dam(c, .5), .6), rd.uniform(-1, 1) * w * (1 - i / n * .75), y, k, q)
    return s


def bip(s):
    """Tiếng kêu trong khung nổ, gốc ở giữa."""
    k = max(1, B.rong_chu(s, 62) / 200)
    return g(p("M-120,10 L-150,-50 L-84,-44 L-60,-104 L-14,-62 L40,-112 L60,-56 L130,-62 L104,-8 L146,40 L80,40 L60,90 L8,54 L-50,92 L-66,42 L-134,50Z", "#ffe06a", 8), 0, 0, k, 0, 1) + chu(s, 0, 20, 62, "#e23a3f")


def thoai(s, d=1):
    """Bong bóng lời thoại, đuôi chỉ xuống phía trái (d = -1) hoặc phải; gốc ở đầu đuôi. Trả về (hình, nửa bề ngang)."""
    tu, dong = s.split(), [s]
    if B.rong_chu(s, 58) > 430 and len(tu) > 1:
        dong = [" ".join(q) for q in min(((tu[:k], tu[k:]) for k in range(1, len(tu))), key=lambda q: max(B.rong_chu(" ".join(z), 58) for z in q))]
    w, h = max(150, max(B.rong_chu(x, 58) for x in dong) + 70), 74 * len(dong) + 44
    y = -h - 46
    than = (p(f"M{d * 10},-60 L0,0 L{d * 70},-60Z", "#fff") + r(-w / 2 + d * 30, y, w, h, "#fff", 44) + f_(f"M{d * 14},-64 L{d * 8},-34 L{d * 62},-64Z", "#fff")
            + "".join(chu(x, d * 30, y + 74 + i * 72, 58, O) for i, x in enumerate(dong)))
    return than, w / 2 + 30


def no(x, y, k, mau="#fff", n=9, rr=90):
    """Tia bắn ra khi có gì bật lên; k từ 0 đến 1."""
    return "" if not 0 < k < 1 else "".join(l(f"M{x + cos(i * 2 * pi / n) * rr * (.5 + k):.0f},{y + sin(i * 2 * pi / n) * rr * (.5 + k):.0f} L{x + cos(i * 2 * pi / n) * rr * (.8 + k * 1.3):.0f},{y + sin(i * 2 * pi / n) * rr * (.8 + k * 1.3):.0f}", 10, mau, round(1 - k, 2)) for i in range(n))


def bang(s, size, nen, f="#fff", rong=900):
    """Tấm biển chữ, gốc ở giữa."""
    size = min(size, size * rong / (B.rong_chu(s, size) + size * .9))
    w = B.rong_chu(s, size) + size * .9
    return r(-w / 2, -size * .78, w, size * 1.42, nen, size * .32, 8) + chu(s, 0, size * .28, size, f)


def tick(k=1.0):
    return g(e(0, 0, 130, 130, G("#6fe08f", "#1f9a55"), 14) + l("M-62,4 L-16,50 L70,-46", 40) + l("M-62,4 L-16,50 L70,-46", 28, "#fff"), 0, 0, k)


def cheo(k=1.0):
    return g(l("M-190,-190 L190,190 M190,-190 L-190,190", 104) + l("M-190,-190 L190,190 M190,-190 L-190,190", 76, "#ff3b45"), 0, 0, k)


# --- bối cảnh: rộng từ -300 tới 1400, cao từ -300 tới 2400, khung hình nhìn thấy là 0..1080 × 0..1920 -----------------

def cua_so(x, y, w, h, c=("#4fc1b0", "#22867f"), den=False):
    s, n = r(x, y, w, h, G("#ffe7a3", "#ffb65c") if den else G("#39406e", "#232850"), 6), w * .5
    for a in (x - n * .62, x + w - n * .38):
        s += r(a, y - 4, n, h + 8, G(*c), 5) + "".join(l(f"M{a + 10},{y + q} h{n - 20}", 5, B.dam(c[1], .4)) for q in range(20, int(h), 22))
    return s + r(x - n * .7, y + h + 4, w + n * 1.4, 18, "#fff3dc", 5)


def nha(x, y, w, h, c, seed=0):
    rd = random.Random(seed)
    return (r(x, y, w, h, G(*c)) + "".join(f_(f"M{x + rd.uniform(20, w - 70):.0f},{y + rd.uniform(60, h - 60):.0f} h{rd.uniform(26, 50):.0f} v14 h-40Z", "#fff", .22) for _ in range(9))
            + r(x - 16, y - 6, w + 32, 34, G("#fff6e2", "#e9cfa8"), 6))


def cay_chau(x, y, k=1.0, c="#ff7aa0"):
    s = ""
    for i in range(9):
        a = -pi / 2 + (i - 4) * .33
        s += p(f"M0,0 Q{cos(a) * 60 - 14 * sin(a):.0f},{sin(a) * 60:.0f} {cos(a) * 104:.0f},{sin(a) * 104:.0f} Q{cos(a) * 60 + 20 * sin(a):.0f},{sin(a) * 60 + 22 * abs(cos(a)):.0f} 0,0Z", G("#74d582", "#2a8f5b"), 6)
        if i % 2 and c:
            s += e(cos(a) * 92, sin(a) * 92 - 6, 15, 15, c, 5) + e(cos(a) * 92, sin(a) * 92 - 6, 5, 5, "#ffe27a", 0)
    return g(s + p("M-46,0 L46,0 L34,76 L-34,76Z", G("#f08a5b", "#b9502f")) + r(-54, -10, 108, 24, "#f7a06f", 7), x, y, k)


def day_dien(seed=1, y=250):
    rd = random.Random(seed)
    return "".join(l(f"M-300,{y + rd.uniform(-60, 60):.0f} Q{rd.uniform(300, 800):.0f},{y + rd.uniform(90, 190):.0f} 1400,{y + rd.uniform(-60, 60):.0f}", 5, "#2a2350", .85) for _ in range(6))


def may(x, y, k, o=.95):
    return g(f_("M-120,40 C-170,40 -160,-30 -104,-24 C-96,-84 -10,-92 14,-44 C60,-76 120,-36 104,0 C150,4 144,40 112,40Z", "#fff", o), x, y, k)


def _troi(a="#58b4ef", b="#ffe6ae", c="#a8e0f3"):
    return r(-300, -300, 1700, 2000, G(a, b, c=c), 0, 0)


def cong(chu_bien, y=390, mau=("#2f74d8", "#1c4aa6")):
    """Cổng chào có bảng tên."""
    s = ""
    for x in (150, 840):
        s += r(x, y + 18, 90, 862, G("#fff2d8", "#d8a77c", True)) + r(x - 16, y + 820, 122, 66, G("#d9604a", "#a83a3f")) + r(x - 14, y - 12, 118, 40, "#ffe3b0") + l(f"M{x + 20},{y + 68} V{y + 800}", 8, "#fff", .7)
    s += p(f"M110,{y} L970,{y} L930,{y - 56} Q540,{y - 122} 150,{y - 56}Z", G("#ff8a66", "#c8433f")) + "".join(l(f"M{x},{y - 2} L{540 + (x - 540) * .94:.0f},{y - 60 - (1 - ((x - 540) / 430) ** 2) * 26:.0f}", 6, "#8f2a35", .8) for x in range(160, 960, 50))
    if chu_bien:
        size = min(62, 62 * 620 / B.rong_chu(chu_bien, 62))
        s += r(190, y, 700, 130, G(*mau), 12) + r(204, y + 14, 672, 102, "none", 8, 4, "#fff") + chu(chu_bien, 540, y + 66 + size * .36, size)
    for x in (300, 780):
        s += l(f"M{x},{y + 130} V{y + 172}", 5) + e(x, y + 212, 38, 42, R("#ffe27a", "#ff6a3d")) + l(f"M{x - 14},{y + 174} V{y + 250} M{x + 14},{y + 174} V{y + 250}", 4, "#b8321f", .7) + l(f"M{x},{y + 254} V{y + 286}", 7, "#ffc93c")
    return s


def bien_go(chu_bien, x=540, y=470):
    """Bảng tên treo, dùng cho chỗ không có cổng."""
    size = min(64, 64 * 640 / B.rong_chu(chu_bien, 64))
    w = B.rong_chu(chu_bien, size) + 90
    return l(f"M{x - w * .36:.0f},{y - 70} V-300 M{x + w * .36:.0f},{y - 70} V-300", 9) + r(x - w / 2, y - 72, w, 130, G("#ffd9a0", "#c98444"), 22, 9) + l(f"M{x - w / 2 + 30:.0f},{y - 40} h{w * .3:.0f} M{x + w * .1:.0f},{y + 34} h{w * .3:.0f}", 5, "#a8642e", .6) + chu(chu_bien, x, y - 6 + size * .34, size, "#5a2a12")


def _nha_pho(n=6, cs=(("#ffb3a3", "#e8736f"), ("#ffe08a", "#f0a83f"), ("#a5e2c9", "#4fae97"), ("#c6b5ff", "#8169cf"), ("#9fd8f5", "#4e94cc")), den=False):
    s, x = "", -300
    cao, bang_, cs = [980, 840, 1060, 900, 1000, 860], ["PHỞ", "BÁNH MÌ", "TRÀ ĐÁ", "SỬA XE", "CƠM TẤM", "TẠP HOÁ"], list(cs)
    if BO.get("so"):   # mỗi video một dãy phố
        rd = random.Random(BO["so"])
        bang_ += ["BÚN CHẢ", "CÀ PHÊ", "KEM", "HOA TƯƠI", "NHÀ SÁCH", "XÔI", "CHÈ", "TIỆM TÓC"]
        for q in (cao, bang_, cs):
            rd.shuffle(q)
    for i in range(n):
        w, h, c = (270, 300, 250, 310, 280, 300)[i], cao[i], cs[i % 5]
        y = 1180 - h
        s += nha(x, y, w, h + 20, c, i)
        s += "".join(cua_so(x + w / 2 - 55, y + 70 + b * 240, 110, 140, (("#4fc1b0", "#22867f"), ("#ff8f7a", "#c94a4e"), ("#6fa8ff", "#3a5fc0"))[i % 3], den and (i + b) % 2 == 0 or (i + b) % 3 == 0) for b in range(int(h / 250)))
        s += p(f"M{x - 6},1010 h{w + 12} v40 " + "".join(f"q-{(w + 12) / 10:.1f},34 -{(w + 12) / 5:.1f},0 " for _ in range(5)) + "Z", G(*cs[(i + 2) % 5])) + r(x + 20, 1060, w - 40, 130, G("#5a4a80", "#332a58"))
        s += r(x + 30, 930, w - 60, 64, ("#d63e52", "#2f74d8", "#2f945f")[i % 3], 8) + chu(bang_[i], x + w / 2, 980, 38 if len(bang_[i]) > 6 or bang_[i] == "TẠP HOÁ" else 42)
        x += w
    return s


def _duong(a="#6d6a90", b="#3f3b62"):
    return r(-300, 1180, 1700, 60, G("#f3e3cf", "#cdb096"), 0) + r(-300, 1236, 1700, 1200, G(a, b), 0, 0) + "".join(f_(f"M{540 + i * 190 - 14},1300 h28 l{i * 24 + 20},300 h-60Z", "#fff", .18) for i in range(-5, 8))


def nen_pho(m, ten):
    return _troi() + may(260, 120, 1.4) + may(860, 60, 1.2) + _nha_pho() + day_dien(5, 300) + _duong() + (cong(ten) if ten else "")


def nen_dem(m, ten):
    rd = random.Random(8)
    s = _troi("#1b1c4e", "#8a5aa8", "#3f3a86") + "".join(e(rd.uniform(-280, 1380), rd.uniform(-280, 620), rd.uniform(2, 6), rd.uniform(2, 6), "#fff6c9", 0) for _ in range(90)) + e(800, 170, 220, 220, R("#fff3b8", "#fff3b8", .5, .5, .5, .5, 0), 0) + e(800, 170, 92, 92, R("#fffbe0", "#ffe08a"))
    s += _nha_pho(cs=(("#5a5aa0", "#383a78"), ("#7a5a9c", "#4c3570"), ("#4a7a9c", "#2c4c70"), ("#6a5ab0", "#40357c"), ("#8a5a80", "#56345a")), den=True) + day_dien(5, 300) + _duong("#45427a", "#24214a")
    return s + "".join(l(f"M{x},1240 V640 q0,-60 {d * 90},-60", 18) + l(f"M{x},1240 V640 q0,-60 {d * 90},-60", 7, "#8a86b8") + e(x + d * 96, 590, 26, 16, "#ffe06a", 6) + e(x + d * 96, 660, 190, 240, R("#ffe58a", "#ffe58a", .5, .4, .5, .5, 0), 0) for x, d in ((30, 1), (1050, -1))) + (cong(ten, mau=("#d63e8f", "#8f2a78")) if ten else "")


def _go(y, a="#e9b27c", b="#b9743f"):
    """Sàn gỗ nhìn hơi từ trên xuống."""
    s = r(-300, y, 1700, 2500 - y, G(a, b), 0) + "".join(l(f"M{540 + i * 90},{y} L{540 + i * 330},2400", 5, B.dam(b, .35), .5) for i in range(-10, 11))
    z, d = y + 34, 40.0
    while z < 2400:
        s += l(f"M-300,{z:.0f} H1400", 4, B.dam(b, .35), .35)
        z, d = z + d, d * 1.35
    return s


def _tuong(a, b, kieu=0):
    s = r(-300, -300, 1700, 1760, G(a, b), 0, 0)
    kieu = BO.get("tuong", kieu)
    if kieu == 3:      # chấm bi
        s += "".join(e(x + (y // 110 % 2) * 60, y, 13, 13, "#fff", 0, o=.35) for y in range(-250, 1400, 110) for x in range(-290, 1400, 120))
    elif kieu == 4:    # nửa dưới ốp gỗ trắng
        s += r(-300, 930, 1700, 460, "#fff", 0, 0, o=.42) + r(-300, 914, 1700, 26, "#fff", 0, 5, o=.9) + "".join(l(f"M{x},944 V1380", 4, B.dam(b, .3), .35) for x in range(-260, 1400, 90))
    elif kieu == 5:    # gạch
        s += "".join(r(x + (y // 62 % 2) * 65, y, 122, 54, B.dam(b, .1), 6, 0, o=.2) for y in range(-300, 1380, 62) for x in range(-360, 1400, 130))
    if kieu == 1:
        s += "".join(f_(f"M{x},-300 h46 V1400 h-46Z", "#fff", .16) for x in range(-280, 1400, 110))
    elif kieu == 2:
        s += "".join(g(p("M0,8 C-26,-14 -6,-28 0,-12 C6,-28 26,-14 0,8Z", "#fff", 0, o=.35), x + (y // 130 % 2) * 65, y, 1.1) for y in range(-250, 1400, 130) for x in range(-280, 1400, 130))
    return s


def nen_phong_khach(m, ten):
    a, b = m or ("#ffd9a8", "#f5a96f")
    s = _tuong(a, b, 1) + r(-300, 1370, 1700, 50, "#fff6e6", 0)
    s += r(620, 420, 420, 440, G("#7cc9ff", "#fff1c9"), 14) + may(760, 540, .7) + may(930, 620, .5) + p("M620,860 V760 Q700,700 790,760 Q900,690 1040,780 V860Z", G("#6fd08a", "#2f945f"), 6) + l("M830,420 V860 M620,640 H1040", 14) + l("M830,420 V860 M620,640 H1040", 6, "#fff") + r(600, 856, 460, 30, "#fff", 8)
    s += p("M560,380 H1100 V430 q-60,30 -90,0Z M560,380 h110 q30,280 -80,520 h-30Z M1100,380 h-110 q-30,280 80,520 h30Z", G("#ff9fb0", "#d9527a"))
    s += "".join(r(x, y, w, h, "#fff", 10, 7) + r(x + 16, y + 16, w - 32, h - 32, G(*c), 4, 5) for x, y, w, h, c in ((60, 440, 170, 210, ("#a5e2c9", "#4fae97")), (270, 500, 130, 150, ("#ffe08a", "#f0a83f")), (90, 690, 130, 130, ("#c6b5ff", "#8169cf"))))
    s += _go(1420)
    s += r(-120, 1060, 760, 250, G("#5fc4b6", "#2a8a80"), 60) + r(-170, 1170, 130, 270, G("#6fd4c6", "#2a8a80"), 46) + r(560, 1170, 130, 270, G("#6fd4c6", "#2a8a80"), 46) + r(-60, 1240, 640, 130, G("#7fe0d2", "#37a196"), 34) + l("M260,1244 V1366", 6) + g(r(-70, -70, 140, 140, G("#ffe06a", "#f0a21c"), 28), 60, 1190, 1, -14) + g(r(-70, -70, 140, 140, G("#ff9fb0", "#e2587c"), 28), 460, 1190, 1, 12)
    s += f_("M-60,1560 Q540,1470 1140,1560 L1240,1840 Q540,1960 -160,1840Z", O, .12) + p("M-60,1550 Q540,1460 1140,1550 L1230,1820 Q540,1930 -150,1820Z", G("#ffe9c9", "#f2b98a"), 8) + l("M-10,1580 Q540,1500 1090,1580 L1170,1794 Q540,1890 -90,1794Z", 9, "#e2587c", .8)
    return s + cay_chau(900, 1290, 1.7) + cay_chau(1010, 1330, 1.3, "#ffd45e")


def nen_phong_ngu(m, ten):
    a, b = m or ("#b9a5f0", "#8d78d6")
    s = _tuong(a, b, 2) + r(-300, 1370, 1700, 50, "#f4eeff", 0)
    s += r(90, 380, 380, 440, G("#1f2358", "#6a5ac0"), 190) + e(330, 540, 56, 56, "#ffefad", 0) + "".join(e(x, y, 4, 4, "#fff", 0) for x, y in ((160, 520), (220, 600), (400, 660), (190, 720), (280, 460), (420, 560))) + may(230, 760, .6, .5) + l("M280,380 V820 M90,620 H470", 14) + l("M280,380 V820 M90,620 H470", 6, "#fff") + r(66, 816, 428, 30, "#fff", 8)
    s += l("M850,-300 V250", 9) + p("M740,390 L790,250 H910 L960,390Z", G("#ffe58a", "#f5b13c")) + e(850, 520, 420, 380, R("#fff3b8", "#fff3b8", .5, .5, .5, .55, 0), 0)
    s += r(690, 640, 330, 26, G("#f2b277", "#c07a45"), 8) + "".join(r(716 + i * 40, 640 - h, 34, h, G(*c), 4, 6) for i, (h, c) in enumerate(((120, ("#ff9fb0", "#e2587c")), (140, ("#7fe0cb", "#2fa99a")), (106, ("#ffe06a", "#f0a21c")), (130, ("#8fc4ff", "#3b74cf"))))) + cay_chau(950, 564, .72)
    s += _go(1420, "#c99a8a", "#8a5a6a")
    s += r(500, 960, 760, 420, G("#ffcf9a", "#c07a45"), 60) + r(520, 1230, 900, 230, G("#ffffff", "#d3cbf2"), 40) + r(560, 1150, 260, 130, G("#ffffff", "#d9d2f2"), 50) + p("M640,1250 H1420 V1480 H560 Q560,1290 640,1250Z", G("#ff9fc0", "#d9527a")) + "".join(e(x, y, 16, 16, "#fff", 0, o=.6) for x, y in ((720, 1320), (840, 1400), (960, 1310), (1040, 1420), (640, 1410)))
    s += r(-140, 1160, 260, 270, G("#f2b277", "#a8643a"), 14) + l("M-140,1290 H120", 7) + e(-10, 1226, 10, 10, "#ffe06a", 5) + e(-10, 1360, 10, 10, "#ffe06a", 5) + g(e(0, 0, 54, 54, "#fff") + l("M0,0 V-32 M0,0 L24,10", 7) + l("M-34,-50 l-16,-16 M34,-50 l16,-16", 12, "#ff5b6e"), 20, 1104)
    return s


def nen_bep(m, ten):
    a, b = m or ("#fff0c2", "#ffd27a")
    s = _tuong(a, b) + "".join(r(x, y, 100, 100, "#fff", 4, 4, "#e0a95a", .34) for y in range(820, 1180, 100) for x in range(-300, 1400, 100))
    s += "".join(r(x, 380, 260, 330, G("#5fc4b6", "#2a8a80"), 14) + r(x + 24, 404, 212, 282, "none", 8, 6, "#bdf3ea") + e(x + (228 if i % 2 == 0 else 32), 560, 10, 26, "#ffe06a", 5) for i, x in enumerate((-220, 60, 780, 1060)))
    s += p("M380,380 H720 L660,600 H440Z", G("#e4e9f6", "#8f98b8")) + r(420, 596, 260, 40, G("#cfd6ea", "#7f88a8"), 8) + r(490, -300, 120, 690, G("#d9dff0", "#98a1c0"))
    s += l("M-240,800 H330 M760,800 H1360", 12, "#8a5a3a") + "".join(l(f"M{x},800 v40", 6) + g(c, x, 900) for x, c in ((60, l("M0,-60 V30", 14) + e(0, 60, 34, 40, "#cfd6ea", 7)), (160, l("M0,-60 V20", 14) + r(-30, 16, 60, 80, "#cfd6ea", 10, 7)), (840, l("M0,-60 V30", 14) + e(0, 56, 46, 46, G("#5a5478", "#2c2740"), 7)), (960, l("M0,-60 V10", 14) + p("M-34,10 H34 L26,90 H-26Z", "#d98a4a", 7))))
    s += _go(1470, "#f5c99a", "#c98a5a")
    s += r(-300, 1170, 1700, 50, G("#ffffff", "#d3dcef"), 10) + "".join(r(x, 1220, 280, 300, G("#5fc4b6", "#227a70"), 10) + r(x + 24, 1244, 232, 250, "none", 8, 6, "#bdf3ea") + e(x + 140, 1262, 26, 9, "#ffe06a", 5) for x in (-300, -20, 820, 1100))
    s += r(280, 1130, 520, 390, G("#4a4568", "#241f3d"), 14) + r(320, 1230, 440, 220, G("#ffb65c", "#7a3a30"), 16) + "".join(e(x, 1180, 20, 20, "#cfd6ea", 6) for x in (350, 440, 640, 730)) + "".join(p(f"M{x},1122 q-26,-30 0,-60 q26,30 0,60Z", "#6fc3ff", 4) for x in (400, 440, 480, 600, 640, 680))
    s += g(p("M-130,-90 H130 L116,20 H-116Z", G("#ff7b6e", "#c8334a")) + r(-150, -110, 300, 30, "#ff9a8c", 12, 7) + r(-186, -70, 44, 24, O, 8, 0) + r(142, -70, 44, 24, O, 8, 0) + e(0, -122, 22, 14, "#ffe06a", 6), 440, 1040)
    return s + cay_chau(1010, 1094, 1.0) + g(r(-60, -130, 120, 130, G("#ffd873", "#eba02e"), 20) + r(-46, -156, 92, 34, "#fff", 8, 7), -20, 1170) + g(e(0, -40, 90, 46, "#fff") + e(-30, -78, 40, 40, G("#ff8a6e", "#d63e42")) + e(34, -80, 42, 42, G("#ffc24a", "#e8861e")), 180, 1170)


def nen_tam(m, ten):
    a, b = m or ("#8fe0e6", "#4bb3c7")
    s = r(-300, -300, 1700, 2700, G(a, b), 0, 0)
    for y in range(-300, 1420, 120):
        for x in range(-300, 1400, 120):
            rd = random.Random(x * 7 + y)
            s += r(x, y, 120, 120, rd.choice(["#ffffff", B.nhat(a, .5), B.dam(a, .06)]), 0, 4, B.dam(b, .2), round(.16 + .12 * rd.random(), 2))
    s += r(-140, 300, 300, 520, G("#7cc9ff", "#fff1c9"), 16) + may(20, 430, .6) + p("M-140,820 V700 Q-60,640 0,700 Q80,630 160,710 V820Z", G("#6fd08a", "#2f945f"), 6) + l("M10,300 V820 M-140,560 H160", 12) + l("M10,300 V820 M-140,560 H160", 5, "#fff") + r(-160, 816, 340, 30, "#fff", 8)
    s += cay_chau(-60, 760, .8) + cay_chau(80, 760, .7, "#ffd45e") + p("M-170,270 H200 V340 Q170,392 138,340 Q106,392 74,340 Q42,392 10,340 Q-22,392 -54,340 Q-86,392 -118,340 L-170,340Z", G("#ff9fb0", "#e85f86"))
    s += r(880, 560, 340, 28, G("#f2b277", "#c07a45"), 8) + r(880, 860, 340, 28, G("#f2b277", "#c07a45"), 8) + r(910, 440, 64, 120, G("#ffd873", "#eba02e"), 14) + r(924, 414, 36, 28, "#fff", 6) + r(994, 470, 80, 90, G("#ff9fb0", "#e2587c"), 16) + r(1096, 420, 60, 140, G("#a4e6a0", "#4aa869"), 18)
    s += "".join(r(905, 860 - 34 * (i + 1), 190, 34, G(*c), 14) for i, c in enumerate((("#fff", "#cfe0f3"), ("#ffb7c6", "#ee7f9b"), ("#fff1b8", "#f1c55f")))) + cay_chau(1140, 780, .75, "#c58bff")
    s += r(290, 440, 500, 640, G("#e9fbff", "#9fd8ea"), 250, 16) + r(290, 440, 500, 640, "none", 250, 7, "#fff") + l("M380,640 L520,520 M400,760 L640,560", 22, "#fff", .7)
    s += r(-300, 1420, 1700, 24, "#fff", 0) + "".join(p(f"M{540 + i * 150 + (j % 2) * 75 * (1 + j * .3)},{1444 + j * j * 26 + j * 60} l{70 + j * 16},{36 + j * 12} l-{70 + j * 16},{36 + j * 12} l-{70 + j * 16},-{36 + j * 12}Z", "#fff", 0, o=.35) for j in range(6) for i in range(-6, 7))
    return s + g(r(-250, -10, 500, 40, "#fff", 18) + p("M-200,30 C-190,170 190,170 200,30Z", G("#ffffff", "#bcd2ea")) + r(-34, 140, 68, 210, G("#ffffff", "#bcd2ea"), 10) + l("M0,-10 V-70 H70 V-40", 30) + l("M0,-10 V-70 H70 V-40", 14, "#cfd6ea"), 540, 1200)


def nen_van_phong(m, ten):
    a, b = m or ("#cfe6f5", "#8fb8dc")
    s = _tuong(a, b) + r(-300, 1370, 1700, 50, "#ffffff", 0)
    for x in (-200, 260, 720):
        s += r(x, 380, 400, 460, G("#6fc0f5", "#ffeec0"), 8) + "".join(r(x + 20 + i * 76, 840 - h, 62, h, G("#9aa8d8", "#6a78b0"), 0, 5) + "".join(r(x + 32 + i * 76, 856 - h + j * 40, 14, 18, "#ffe9a0", 0, 0) for j in range(int(h / 44))) for i, h in enumerate((180, 260, 150, 300, 210))) + l(f"M{x + 200},380 V840 M{x},600 H{x + 400}", 12) + l(f"M{x + 200},380 V840 M{x},600 H{x + 400}", 5, "#fff")
    s += _go(1420, "#b8c4dc", "#7a88ac")
    s += r(520, 1130, 780, 44, G("#f2b277", "#b9743f"), 12) + r(560, 1174, 40, 330, G("#cfd6ea", "#7f88a8"), 4) + r(1040, 1174, 260, 300, G("#e4e9f6", "#a4aecb"), 10) + l("M1080,1270 h180 M1080,1370 h180", 8)
    s += r(660, 860, 330, 220, "#241c4a", 18, 9) + r(680, 880, 290, 180, G("#8fe0ff", "#3b74cf"), 8, 5) + l("M720,940 h150 M720,980 h200 M720,1020 h110", 10, "#fff", .8) + r(800, 1076, 50, 40, "#4a4568", 0, 7) + r(740, 1110, 170, 22, "#4a4568", 8, 6)
    s += g(p("M-34,-70 H34 L26,0 H-26Z", G("#ff9fb0", "#e2587c"), 7) + l("M34,-56 q34,0 24,34 q-8,10 -28,8", 8), 1050, 1128) + "".join(r(1110, 1100 - i * 26, 150, 28, c, 4, 6) for i, c in enumerate(("#fff", "#ffe06a", "#fff", "#7fe0cb")))
    return s + cay_chau(20, 1290, 2.0, None) + r(-250, 980, 200, 400, G("#e4e9f6", "#a4aecb"), 10) + l("M-250,1110 h200 M-250,1240 h200 M-170,1050 h40 M-170,1180 h40 M-170,1310 h40", 8)


def nen_hem(m, ten):
    a, b = m or ("#f9bf9c", "#d9785f")
    s = r(-300, -300, 1700, 1700, G("#3f9fe6", "#ffe9bd", c="#9fdcf2"), 0, 0) + may(420, 180, 1.3) + may(760, 330, .9) + may(560, 40, .8) + e(650, 560, 190, 190, R("#fff7c4", "#fff7c4", .5, .5, .5, .95, 0), 0)
    for x, w, h, c in ((400, 110, 250, ("#ffb0a0", "#e27a78")), (505, 90, 330, ("#fff0c2", "#eab96a")), (590, 110, 270, ("#9fd8e8", "#5a9fc4"))):
        s += r(x, 1110 - h, w, h, G(*c), 0, 6) + "".join(r(x + 16 + i * 36, 1110 - h + 30 + j * 62, 22, 34, "#4a4a80", 3, 4) for i in range(2) for j in range(3)) + p(f"M{x - 10},{1110 - h} L{x + w / 2},{1070 - h} L{x + w + 10},{1110 - h}Z", "#d9604a", 6)
    s += p("M215,300 L430,700 L430,1110 L215,1260Z", G(B.nhat(a, .15), B.dam(a, .12), True)) + p("M865,300 L650,700 L650,1110 L865,1260Z", G(B.dam(a, .2), B.nhat(a, .1), True))
    for k, (x, y, h) in enumerate(((262, 640, 150), (330, 730, 110), (385, 800, 80))):
        s += p(f"M{x},{y} l{40 - k * 8},{26 - k * 4} v{h} l-{40 - k * 8},{16 - k * 3}Z", G("#4fc1b0", "#22867f"), 6) + p(f"M{1080 - x},{y} l-{40 - k * 8},{26 - k * 4} v{h} l{40 - k * 8},{16 - k * 3}Z", G("#ffcf5e", "#dc8b2c"), 6)
    s += l("M250,560 Q540,640 830,560", 5) + "".join(p(f"M{x - 30},{y} h60 l16,26 l-20,14 v52 h-52 v-52 l-20,-14Z", c, 6) for x, y, c in ((400, 602, "#ff7f8f"), (480, 612, "#fff"), (560, 614, "#6fc3ff"), (650, 606, "#ffd45e")))
    s += p("M215,1260 L430,1110 L650,1110 L865,1260 L1400,2400 L-320,2400Z", G(a, b), 0) + r(-300, 1260, 1700, 1140, G(a, b), 0, 0) + "".join(l(f"M{540 + i * 70},1110 L{540 + i * 330},2400", 4, B.dam(b, .25), .45) for i in range(-14, 15))
    y, d = 1130, 26.0
    while y < 2400:
        s += l(f"M-300,{y:.0f} H1400", 4, B.dam(b, .25), .45)
        y, d = y + d, d * 1.22
    s += nha(-320, -260, 535, 1530, ("#ffd873", "#f0a53e"), 1) + nha(865, -260, 535, 1530, ("#8fdccb", "#3fa79c"), 2)
    s += cua_so(-60, 560, 170, 220) + cua_so(970, 560, 170, 220, ("#ff8f7a", "#c94a4e")) + cua_so(-60, 60, 170, 220) + cua_so(970, 60, 170, 220, ("#ff8f7a", "#c94a4e"), True)
    for x, c in ((-300, "#ff7aa0"), (890, "#c58bff")):
        s += r(x, 850, 480 if x < 0 else 500, 34, "#fff3dc", 6) + "".join(cay_chau(q, 770, .9, c) for q in range(x + 70, x + 470, 130))
    rem = "v52 " + "q-32,40 -65,0 " * 8 + "Z"
    s += r(-300, 960, 480, 300, G("#6a4a7a", "#3d2a57")) + p("M-320,930 h520 " + rem, G("#ff7b6e", "#d63e52")) + r(900, 960, 480, 300, G("#4a5b8e", "#2c3464")) + p("M880,930 h520 " + rem, G("#6fd0ff", "#2f86cf"))
    s += r(20, 1080, 150, 180, G("#ffcf8a", "#d98a4a")) + e(150, 1170, 8, 8, "#fff", 4) + r(930, 1090, 180, 120, G("#cfeeff", "#7fb8e0"))
    return s + day_dien(3, 330) + cong(ten)


def nen_hang(m, ten):
    """Đường hầm: bên trong một thứ (ống nước, cổ họng, kẽ răng, lỗ mũi, đế giày...)."""
    a, b = m or ("#ff9c94", "#c2485c")
    s = r(-300, -300, 1700, 2700, B.dam(b, .45), 0, 0)
    for i in range(7):
        k = 1 - i * .13
        w, h, c = 860 * k, 980 * k, B.mix(B.mix(a, b, .35), B.dam(b, .62), i / 6)
        s += p(f"M{540 - w},{960 + i * 26} C{540 - w},{960 - h * 1.1:.0f} {540 + w},{960 - h * 1.1:.0f} {540 + w},{960 + i * 26} C{540 + w},{960 + h * .9:.0f} {540 - w},{960 + h * .9:.0f} {540 - w},{960 + i * 26}Z", c, 9, B.dam(b, .6))
    s += e(540, 1110, 170, 180, R("#fff1c0", B.nhat(a, .3), .5, .5, .6), 0) + e(540, 1110, 420, 420, R("#ffe9a8", "#ffe9a8", .5, .5, .5, .5, 0), 0)
    rd = random.Random(6)
    for x0, d in ((-300, 1), (1400, -1)):
        for i in range(8):
            y, w = -260 + i * 210, rd.uniform(330, 470) - abs(i - 4) * 14
            s += p(f"M{x0},{y} C{x0 + d * w * .7:.0f},{y - 30} {x0 + d * w:.0f},{y + 50} {x0 + d * w * .9:.0f},{y + 130} C{x0 + d * w * .8:.0f},{y + 220} {x0 + d * w * .3:.0f},{y + 230} {x0},{y + 210}Z", G(B.nhat(a, .12), b, True), 9, B.dam(b, .55)) + l(f"M{x0 + d * w * .3:.0f},{y + 40} q{d * w * .3:.0f},-6 {d * w * .42:.0f},50", 16, "#fff", .35)
    s += p("M-300,1330 C0,1230 260,1190 540,1190 C820,1190 1080,1230 1400,1330 V2400 H-300Z", G(B.nhat(a, .2), b), 9, B.dam(b, .55)) + "".join(l(f"M-300,{y} Q540,{y - 90} 1400,{y}", 6, B.dam(b, .3), .4) for y in (1400, 1490, 1610, 1770, 1980))
    s += "".join(e(rd.uniform(-100, 1180), rd.uniform(1380, 2000), rd.uniform(16, 44), rd.uniform(8, 18), B.nhat(a, .45), 0, o=.6) for _ in range(20))
    return s + (bien_go(ten) if ten else "")


def nen_rung(m, ten):
    """Rừng sợi: tóc, lông, vải, thảm nhìn thật gần."""
    a, b = m or ("#ffd9b8", "#e09a78")
    rd = random.Random(12)
    s = r(-300, -300, 1700, 2700, G("#8fd4f5", "#fff0cf"), 0, 0) + e(700, 420, 300, 300, R("#fffbe0", "#fffbe0", .5, .5, .5, .9, 0), 0) + may(260, 260, 1.2) + may(900, 160, 1)

    def soi(x, y, k, c, n):
        w = 46 * k
        return p(f"M{x - w:.0f},{y} C{x - w * .8:.0f},{y - 420 * k:.0f} {x - w * 1.2 + n:.0f},{y - 900 * k:.0f} {x + n * 2:.0f},{y - 1500 * k:.0f} C{x + w * .4 + n:.0f},{y - 900 * k:.0f} {x + w:.0f},{y - 420 * k:.0f} {x + w:.0f},{y}Z", G(*c, True), 8 * min(1, k + .3)) + "".join(l(f"M{x - w * .7:.0f},{y - q * k:.0f} q{w * .7:.0f},{26 * k:.0f} {w * 1.4:.0f},0", 5, O, .25) for q in range(120, 900, 130)) + e(x, y, w * 1.9, w * .6, G(B.nhat(a, .2), b), 8)
    for i in range(12):
        s += soi(-260 + i * 145 + rd.uniform(-30, 30), 1190, .5, ("#a08aa0", "#6a5470"), rd.uniform(-50, 50))
    s += p("M-300,1250 C100,1140 900,1140 1400,1250 V2400 H-300Z", G(a, b))
    s += "".join(l(f"M-300,{y} Q540,{y - 90} 1400,{y}", 5, B.dam(b, .25), .35) for y in (1330, 1420, 1540, 1700, 1920)) + "".join(e(rd.uniform(-200, 1280), rd.uniform(1330, 2050), rd.uniform(14, 34), rd.uniform(6, 14), B.dam(b, .2), 0, o=.4) for _ in range(22))
    for x, y, k, n in ((40, 1330, .92, 60), (1040, 1320, .9, -60), (-120, 1500, 1.2, 40), (1210, 1510, 1.2, -50)):
        s += soi(x, y, k, ("#7a5a70", "#33203f"), n)
    return s + (bien_go(ten) if ten else "")


def nen_vuon(m, ten):
    rd = random.Random(21)
    s = _troi("#4fb4f0", "#fff3c4", "#a8e6f7") + e(860, 240, 230, 230, R("#fff6b8", "#fff6b8", .5, .5, .5, .9, 0), 0) + e(860, 240, 86, 86, "#ffe06a") + may(240, 180, 1.4) + may(620, 90, 1) + p("M-300,900 Q-60,640 220,860 Q480,600 760,850 Q1040,640 1400,900 V1300 H-300Z", G("#9fdc9a", "#5cb07a")) + p("M-300,1010 Q200,860 620,1010 Q1000,900 1400,1010 V1400 H-300Z", G("#86d97a", "#43a45e"))
    for x, y, k in ((-120, 1040, 1.2), (150, 1010, .8), (930, 1010, .9), (1180, 1050, 1.3)):
        s += g(tay("M0,0 V-170", "#a8683a", 40, 8) + "".join(e(dx, dy, q, q * .9, G("#8fe07a", "#2f945f")) for dx, dy, q in ((-80, -220, 90), (80, -220, 90), (0, -300, 110))) + "".join(e(dx, dy, 15, 15, "#ff7b6e", 5) for dx, dy in ((-90, -210), (60, -250), (0, -330), (100, -190))), x, y, k)
    s += p("M-300,1160 Q540,1080 1400,1160 V2400 H-300Z", G("#a6e27c", "#4aa55a")) + p("M430,1110 Q540,1100 650,1110 L1060,2400 H20Z", G("#ffe3b0", "#e0a86c")) + "".join(p(f"M{x},1230 v-130 q24,-26 48,0 v130Z", "#fff", 7) for x in (*range(-280, 380, 76), *range(700, 1400, 76))) + "".join(l(f"M{a},1160 H{b_}", 16) + l(f"M{a},1160 H{b_}", 6, "#fff") for a, b_ in ((-300, 390), (690, 1400)))
    for _ in range(40):
        x, y = rd.uniform(-250, 1330), rd.uniform(1290, 2100)
        if abs(x - 540) > 130 + (y - 1110) * .38:
            s += g(l("M0,0 V34", 7, "#2f8a4a") + "".join(e(12 * cos(j * 1.257), 12 * sin(j * 1.257), 9, 9, rd.choice(["#ff8fc0", "#fff", "#ffd45e", "#c58bff"]), 4) for j in range(5)) + e(0, 0, 7, 7, "#ffb638", 3), x, y, 1 + (y - 1290) / 900)
    return s + (cong(ten, mau=("#2f945f", "#1d6b42")) if ten else "")


def nen_cho(m, ten):
    a, b = m or ("#ffd873", "#f59d3d")
    s, rd = r(-300, -300, 1700, 2700, G(a, b), 0, 0), random.Random(9)
    s += "".join(r(rd.randrange(-300, 1300, 90), rd.randrange(-100, 1400, 56), 80, 36, B.dam(b, .1), 6, 0, o=.35) for _ in range(46))
    for x in range(-260, 1400, 95):
        rd = random.Random(x)
        y = 70 + 60 * sin(x * .01) + rd.uniform(-20, 30)
        s += p(f"M{x},{y - 260:.0f} q30,120 0,240", "none", 8, "#2a7a4e") + "".join(g(p("M0,0 C-30,-30 -8,-50 0,-30 C8,-50 30,-30 0,0Z", G(*rd.choice([("#ff8fc0", "#d63c8f"), ("#ffa3d0", "#e0559f")])), 5), x + rd.uniform(-46, 46), y + rd.uniform(-150, 40), rd.uniform(1, 1.6), rd.uniform(0, 360)) for _ in range(9))
        s += "".join(g(p("M0,0 Q24,-20 0,-54 Q-24,-20 0,0Z", G("#74d582", "#2a8f5b"), 5), x + rd.uniform(-46, 46), y + rd.uniform(-150, 40), 1.1, rd.uniform(0, 360)) for _ in range(5))
    return s + r(-300, 1440, 1700, 960, G("#f0936a", "#b8503f"), 0) + "".join(l(f"M{540 + i * 80},1440 L{540 + i * 300},2300", 4, "#7f2f35", .5) for i in range(-12, 13)) + "".join(l(f"M-300,{y} H1400", 4, "#7f2f35", .5) for y in (1490, 1560, 1660, 1800, 2000)) + (bien_go(ten) if ten else "")


def nen_san_khau(m, ten):
    a, b = m or ("#ff5b6e", "#a81f45")
    s = r(-300, -300, 1700, 2700, G("#3a2a6a", "#1c1440"), 0, 0) + e(540, 1100, 800, 900, R("#8a6ae0", "#1c1440", .5, .5, .5), 0) + f_("M380,-300 H700 L1080,1560 H0Z", "#fff6c9", .22) + e(540, 1540, 560, 130, "#fff6c9", 0, o=.35)
    s += r(-300, 1440, 1700, 960, G("#d98a4a", "#8a4a2a"), 0) + "".join(l(f"M{540 + i * 110},1440 L{540 + i * 340},2400", 5, "#5a2a1a", .5) for i in range(-8, 9)) + e(540, 1590, 470, 100, "#ffe9a8", 0, o=.35)
    for d in (-1, 1):
        s += "".join(p(f"M{540 + d * (940 - i * 74)},-300 Q{540 + d * (900 - i * 74)},700 {540 + d * (980 - i * 96)},1500 h{d * 96} Q{540 + d * (990 - i * 74)},700 {540 + d * (1020 - i * 74)},-300Z", G(*((a, b) if i % 2 else (B.nhat(a, .15), b))), 7) for i in range(6))
    s += p("M-300,-300 H1400 V330 " + "q-85,120 -170,0 " * 10 + "Z", G(a, b)) + l("M-300,300 " + "q85,120 170,0 " * 10, 14, "#ffd45e")
    return s + (bien_go(ten) if ten else "")


NEN = {"phong_khach": (nen_phong_khach, "phòng khách"), "phong_ngu": (nen_phong_ngu, "phòng ngủ ban đêm"), "phong_tam": (nen_tam, "phòng tắm"), "bep": (nen_bep, "nhà bếp"), "van_phong": (nen_van_phong, "bàn học, văn phòng"),
       "pho": (nen_pho, "phố Việt Nam ban ngày"), "dem": (nen_dem, "phố đêm có đèn đường"), "hem": (nen_hem, "con hẻm có cổng chào, đổi được màu tường và mặt đường"), "vuon": (nen_vuon, "vườn cây, đồng quê nắng"), "cho": (nen_cho, "tường vàng giàn hoa giấy, hợp cảnh bán hàng"),
       "hang": (nen_hang, "đường hầm, bên trong một thứ: ống nước, cổ họng, kẽ răng, lỗ mũi, đế giày, dạ dày (đổi màu được)"), "rung": (nen_rung, "rừng sợi nhìn thật gần: da đầu và tóc, lông, sợi vải, thảm (đổi màu mặt đất được)"), "san_khau": (nen_san_khau, "sân khấu có rèm và đèn rọi")}
TRONG_NHA = {"phong_khach", "phong_ngu", "phong_tam", "bep", "van_phong"}


def tia(a, b, q=0.0, x=540, y=1000):
    """Nền tia toả quay chậm, vẽ thẳng trong khung."""
    s = r(-600, -600, 2300, 3300, R(a, b, .5, .5, .7), 0, 0)
    for i in range(16):
        u, v = q + i * pi / 8, q + i * pi / 8 + pi / 16
        s += f_(f"M{x},{y} L{x + 2600 * cos(u):.0f},{y + 2600 * sin(u):.0f} L{x + 2600 * cos(v):.0f},{y + 2600 * sin(v):.0f}Z", "#fff", .16)
    return s
