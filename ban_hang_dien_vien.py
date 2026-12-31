"""Dàn diễn viên của kiểu Truyện hài: ghép kiểu tóc, màu tóc, nước da, quần áo, đồ đeo thành nhiều người khác nhau.

Mỗi vai người giữ một "dien" (dict nhỏ, cất trong canh.json) nên cả video và lúc sửa hình vẫn là một người. chon() bốc người mới, tránh những người
vừa đóng các video gần đây. ban_hang_truyen_ve.py gọi toc_sau, toc_truoc, ao, do_deo để vẽ; vai không có "dien" thì vẽ như bộ người gốc.
"""
import json
import random
from math import cos, pi, sin
from pathlib import Path

import ban_hang_hinh as B
from ban_hang_truyen_ve import O, G, e, g, l, p

DA = [("#ffe4c9", "#efb58f"), ("#ffdcb8", "#f3b083"), ("#f8cfa4", "#dd9a68"), ("#ecb98a", "#c98654"), ("#e3ad7e", "#bb7c4b")]
TOC = [(("#4a3a34", "#1f1720"), "#7d655c"), (("#5b3557", "#2b1838"), "#8a5a80"), (("#7a4a2c", "#43230f"), "#a87246"), (("#c07a45", "#7a4322"), "#e2a86c"), (("#3a3350", "#171326"), "#665c8c"), (("#a8452f", "#6b2418"), "#d9765a")]
BAC = [(("#e9e6f0", "#a8a2ba"), "#ffffff"), (("#c9c6d4", "#837f96"), "#eceaf2")]
AO = [("#7fe0cb", "#2fa99a"), ("#c9b0ff", "#7d5bd0"), ("#ffb85c", "#e8772e"), ("#8fc4ff", "#3b74cf"), ("#ffe06a", "#f2a22c"), ("#ff9fb0", "#dc4f78"), ("#a5e58a", "#4c9f45"), ("#ff8f7a", "#d1453a"), ("#f4f1ff", "#c3bbdf"), ("#6d7bb8", "#38447c")]
QUAN = [("#4a68b8", "#2b3f80"), ("#4a5578", "#2a3050"), ("#6b5a4a", "#3f332b"), ("#3f3760", "#241d3d"), ("#d9c7a3", "#a58e63"), ("#5f8f7a", "#35594a")]
# kiểu tóc và kiểu áo của từng loại người; "" là kiểu gốc
KIEU_TOC = {"nu": ("", "bob", "duoi_ngua", "hai_bim", "xoan_dai", "bui_cao", "dai"), "nam": ("", "dinh", "re_ngoi", "xoan", "mu", "vuot", "ngo", "gai"),
            "be": ("", "dinh", "bob", "hai_bim", "mu"), "ba": ("", "xoan_ba", "bob"), "ong": ("", "vuot", "mu_noi")}
KIEU_AO = {"nu": ("no", "cham", "yem", "vay", "hoodie", "tim", "ao_khoac"), "nam": ("soc", "ca_vat", "hoodie", "caro", "the_thao", "ao_khoac", "so_mi"),
           "be": ("soc", "yem", "the_thao", "cham"), "ba": ("no", "ba_ba", "cham"), "ong": ("gi_le", "caro", "ba_ba", "so_mi")}
NHOM = {"nu": "nu", "ban_nu": "nu", "nam": "nam", "ban_nam": "nam", "be": "be", "ba": "ba", "ong": "ong"}
CHINH = ("nu", "nam", "nu", "nam", "ba", "ong")   # để video tự chọn: phần lớn là người trẻ, thỉnh thoảng ông bà
NHO = 12   # nhớ ngần này người đóng vai chính gần đây


def _cum(ds, mau, vien=9):
    """Tóc xoăn: các lọn tròn viền chung, rồi tô ruột đè lên cho liền khối."""
    return "".join(e(x, y, r, r, mau, vien) for x, y, r in ds) + "".join(e(x, y, r - vien / 2 - 1, r - vien / 2 - 1, mau, 0) for x, y, r in ds)


def toc_sau(k, toc, vai, mau) -> str:
    if k == "bob":
        return p("M-172,-30 C-204,-238 204,-238 172,-30 C188,60 184,120 164,150 C132,170 110,150 108,120 L-108,120 C-110,150 -132,170 -164,150 C-184,120 -188,60 -172,-30Z", toc)
    if k == "duoi_ngua":
        return g(p("M70,-186 C190,-280 292,-170 262,10 C252,86 220,130 190,140 C206,50 186,-60 100,-120Z", toc) + l("M196,-150 C232,-90 230,0 212,70", 7, mau, .7), 0, 0, 1, vai * .6) + p("M-160,0 C-184,-226 184,-226 160,0 L146,44 L-146,44Z", toc)
    if k == "hai_bim":
        bim = "".join(e(d * (164 + 6 * i) + vai * i * .4, 80 + 52 * i, 36 - 3 * i, 34, toc) for i in range(5) for d in (-1, 1))
        return p("M-164,0 C-188,-228 188,-228 164,0 L156,70 L-156,70Z", toc) + bim + "".join(e(d * 190 + vai * 2, 322, 24, 13, "#ff7b8f", 6) for d in (-1, 1))
    if k == "xoan_dai":
        return _cum([(168 * cos(a) * (1.06 if sin(a) > 0 else 1) + (vai if sin(a) > 0 else 0), -20 + (190 if sin(a) < 0 else 250) * sin(a), 58) for a in [pi * i / 7 for i in range(15)] if sin(a) < .92], toc) + e(0, -30, 160, 140, B.dam(mau, .5), 0)
    if k == "bui_cao":
        return g(e(0, -232, 74, 64, toc) + l("M-40,-250 q40,-34 80,2 M-46,-222 q46,-26 92,0", 7, mau, .7) + e(0, -178, 46, 14, "#ffc93c", 6), 0, 0, 1, vai * .4) + p("M-162,0 C-186,-224 186,-224 162,0 L148,40 L-148,40Z", toc)
    if k == "dai":
        return p(f"M-170,-40 C-206,-240 206,-240 170,-40 C182,120 {206 + vai},260 {186 + vai},370 C120,410 96,330 100,150 L-100,150 C-96,330 -120,410 {-186 + vai},370 C{-206 + vai},260 -182,120 -170,-40Z", toc)
    if k == "xoan":
        return _cum([(-150, -60, 46), (150, -60, 46), (-156, 0, 34), (156, 0, 34)], toc)
    if k == "xoan_ba":
        return _cum([(170 * cos(a), -30 + 168 * sin(a), 56) for a in [pi * i / 8 - pi * 1.1 for i in range(11)]], toc)
    if k in ("dinh", "vuot"):
        return p("M-154,-6 C-176,-200 176,-200 154,-6 L142,26 L-142,26Z", toc)
    if k == "khan":
        return p("M-172,-40 C-200,-236 200,-236 172,-40 C186,60 150,180 0,210 C-150,180 -186,60 -172,-40Z", toc)
    return p("M-160,0 C-184,-226 184,-226 160,0 L146,44 L-146,44Z", toc)


def toc_truoc(k, toc, sang, vai, mu="#ff7b6e") -> str:
    if k == "bob":
        return p("M-160,-20 C-174,-202 174,-202 160,-20 C154,-46 150,-62 142,-76 C60,-56 -60,-56 -142,-76 C-150,-62 -154,-46 -160,-20Z", toc) + l("M-100,-138 C-60,-166 -10,-172 30,-168 M-70,-74 l6,-30 M0,-68 v-30 M70,-74 l-6,-30", 8, sang, .7)
    if k == "duoi_ngua":
        return p("M-160,-8 C-180,-204 180,-204 160,-8 C152,-72 124,-118 62,-142 C-6,-98 -100,-84 -144,-50Z", toc) + l("M-96,-130 C-50,-166 10,-174 60,-164", 8, sang, .8) + g(e(0, 0, 26, 18, "#ff7b8f", 7), 112, -172, 1, 34)
    if k == "hai_bim":
        return p("M-162,-4 C-182,-204 182,-204 162,-4 C152,-70 96,-118 0,-146 C-96,-118 -152,-70 -162,-4Z", toc) + l("M0,-146 V-176 M-104,-126 C-80,-150 -50,-162 -30,-164 M104,-126 C80,-150 50,-162 30,-164", 7, sang, .8)
    if k == "xoan_dai":
        return _cum([(-132, -92, 40), (-84, -132, 44), (-28, -150, 46), (32, -148, 46), (88, -128, 44), (134, -88, 40)], toc) + l("M-96,-146 q14,-16 32,-12 M-40,-168 q16,-14 34,-6 M30,-166 q18,-12 34,0", 7, sang, .8)
    if k == "bui_cao":
        return p("M-158,-20 C-174,-198 174,-198 158,-20 C140,-92 80,-126 0,-128 C-80,-126 -140,-92 -158,-20Z", toc) + l("M-110,-114 C-70,-150 -30,-162 0,-162 M60,-154 C90,-144 110,-128 122,-112", 8, sang, .8) + l(f"M-146,-20 q-18,40 {-6 + vai},76 M146,-20 q18,40 {6 + vai},76", 9, toc if isinstance(toc, str) else O)
    if k == "dai":
        return p("M-160,0 C-178,-202 178,-202 160,0 C152,-62 90,-112 0,-144 C-90,-112 -152,-62 -160,0Z", toc) + p("M-158,-86 C-130,-196 130,-196 158,-86 C120,-152 -120,-152 -158,-86Z", mu, 7)
    if k == "dinh":
        return p("M-157,-24 C-176,-200 176,-200 157,-24 C150,-76 128,-108 82,-120 L-82,-120 C-128,-108 -150,-76 -157,-24Z", toc) + l("M-90,-128 l4,-9 M-46,-136 l3,-9 M0,-139 v-9 M46,-136 l-3,-9 M90,-128 l-4,-9", 6, sang, .8)
    if k == "re_ngoi":
        return p("M-160,-10 C-182,-140 -150,-216 -50,-222 C70,-240 182,-180 160,-10 C152,-52 140,-84 116,-108 C40,-92 -30,-112 -70,-150 C-84,-104 -130,-84 -146,-52Z", toc) + l("M-70,-150 C-60,-186 -30,-204 0,-208 M20,-190 C70,-190 110,-166 128,-134", 9, sang, .8)
    if k == "xoan":
        return _cum([(-128, -110, 42), (-96, -158, 46), (-38, -188, 50), (28, -190, 50), (88, -164, 48), (128, -112, 42), (-70, -118, 36), (-8, -132, 38), (60, -122, 36)], toc) + l("M-108,-170 q14,-18 34,-12 M-46,-204 q18,-14 36,-4 M30,-204 q18,-10 34,2 M-20,-138 q14,-12 28,-2", 7, sang, .8)
    if k == "vuot":
        return (p("M-156,-6 C-166,-90 -150,-130 -128,-146 L-110,-104 C-134,-84 -146,-50 -148,-10Z M156,-6 C166,-90 150,-130 128,-146 L110,-104 C134,-84 146,-50 148,-10Z", sang, 7)
                + p("M-132,-104 C-160,-220 -40,-272 60,-250 C150,-232 160,-160 130,-104 C90,-128 -80,-132 -132,-104Z", toc) + l("M-90,-140 C-80,-190 -20,-222 40,-222 M-40,-140 C-30,-172 10,-194 60,-194 M20,-140 C30,-160 60,-172 90,-170", 8, sang, .8))
    if k == "ngo":
        return p("M-162,0 C-188,-150 -140,-226 0,-216 C140,-226 188,-150 162,0 C160,-40 150,-60 134,-74 C70,-70 20,-110 0,-154 C-20,-110 -70,-70 -134,-74 C-150,-60 -160,-40 -162,0Z", toc) + l("M-100,-158 C-70,-186 -40,-194 -14,-192 M100,-158 C70,-186 40,-194 14,-192", 9, sang, .8)
    if k == "gai":
        return p("M-160,-10 C-180,-110 -168,-150 -150,-160 L-160,-206 L-104,-190 L-92,-248 L-38,-206 L8,-262 L36,-208 L96,-244 L102,-188 L160,-200 L148,-152 C170,-120 172,-70 160,-10 C150,-60 136,-88 112,-104 L76,-78 L48,-112 L6,-78 L-26,-114 L-66,-80 L-96,-108 C-130,-90 -150,-60 -160,-10Z", toc) + l("M-110,-160 L-78,-196 M-20,-170 L6,-214 M70,-168 L94,-200", 8, sang, .8)
    if k in ("mu", "mu_noi"):
        toc_mai = p("M-158,0 C-168,-60 -160,-90 -148,-104 L-120,-96 C-136,-70 -144,-40 -146,0Z M158,0 C168,-60 160,-90 148,-104 L120,-96 C136,-70 144,-40 146,0Z", toc, 7)
        if k == "mu_noi":
            return toc_mai + p("M-176,-96 C-210,-190 -60,-262 70,-240 C190,-222 214,-140 170,-96 C90,-126 -90,-126 -176,-96Z", G(B.nhat(mu, .15), B.dam(mu, .25))) + p("M-166,-100 C-90,-132 90,-132 166,-100 L160,-78 C90,-106 -90,-106 -160,-78Z", B.dam(mu, .35), 7) + l("M-120,-160 C-80,-200 -20,-214 30,-212", 9, "#fff", .5)
        return toc_mai + p("M-164,-84 C-180,-262 180,-262 164,-84 C90,-112 -90,-112 -164,-84Z", G(B.nhat(mu, .15), B.dam(mu, .2))) + l("M0,-216 V-108 M-100,-108 C-96,-160 -70,-196 -50,-208 M100,-108 C96,-160 70,-196 50,-208", 6, B.dam(mu, .35), .7) + e(0, -218, 14, 10, B.dam(mu, .3), 6) + p("M-150,-92 C-90,-122 90,-122 150,-92 C196,-74 210,-52 196,-40 C110,-74 -90,-74 -160,-60Z", B.dam(mu, .3))
    if k == "xoan_ba":
        return _cum([(-128, -98, 38), (-88, -136, 42), (-34, -154, 44), (26, -154, 44), (84, -136, 42), (128, -98, 38)], toc) + l("M-100,-150 q12,-14 28,-10 M-44,-172 q14,-12 30,-4 M20,-172 q16,-10 30,2 M76,-150 q12,-8 24,4", 6, "#8f88a6", .8)
    if k == "khan":
        return p("M-164,-10 C-184,-214 184,-214 164,-10 C150,-84 90,-124 0,-126 C-90,-124 -150,-84 -164,-10Z", toc) + "".join(e(x, y, 10, 10, "#fff", 0, o=.75) for x, y in ((-110, -112), (-60, -148), (0, -158), (60, -148), (110, -112), (-146, -56), (146, -56)))
    return ""


def ao(k, mau, t=0.0) -> str:
    """Kiểu áo vẽ đè lên thân. Thân áo: vai y 214, gấu y 652, rộng khoảng 400. mau: hai màu của áo."""
    tuong_phan = B.dam(mau[1], .35)
    if k == "cham":
        return "".join(e(x, y, 15, 15, "#fff", 0, o=.85) for x, y in ((-140, 330), (-60, 360), (30, 340), (120, 350), (-110, 430), (-20, 440), (76, 430), (158, 450), (-156, 520), (-64, 530), (30, 520), (120, 540), (-110, 610), (-14, 620), (80, 610), (166, 620))) + l("M-52,214 Q0,264 52,214", 16, "#fff")
    if k == "yem":
        return (l("M-104,232 L-86,380 M104,232 L86,380", 34) + l("M-104,232 L-86,380 M104,232 L86,380", 20, "#5f86d8") + p("M-112,370 H112 L122,500 L203,520 L206,652 Q0,690 -206,652 L-203,520 L-122,500Z", G("#7ba2ee", "#3a5cae")) + p("M-60,410 H60 V480 Q0,506 -60,480Z", "#5f86d8", 7)
                + e(-86, 388, 12, 12, "#ffd45e", 5) + e(86, 388, 12, 12, "#ffd45e", 5))
    if k == "hoodie":
        return p("M-110,226 C-96,300 96,300 110,226 C70,204 50,214 50,214 Q0,262 -50,214 C-50,214 -70,204 -110,226Z", B.dam(mau[1], .1), 8) + l("M-34,276 V372 M34,276 V360", 9, "#fff") + p("M-104,500 L-76,440 H76 L104,500 V596 H-104Z", B.mix(mau[0], mau[1], .5), 8)
    if k in ("so_mi", "caro"):
        s = ""
        if k == "caro":
            s = "".join(l(f"M{x},{250 if abs(x) < 170 else 330} V662", 20, tuong_phan, .35) for x in (-150, -75, 75, 150)) + "".join(l(f"M-184,{y} Q0,{y + 30} 184,{y}", 20, "#fff", .5) for y in (350, 440, 530, 620))
        return s + l("M0,262 V668", 6, O, .6) + "".join(e(0, y, 9, 9, "#fff", 5) for y in (320, 410, 500, 590)) + p("M-56,208 L-84,276 L-24,300 L0,258 L24,300 L84,276 L56,208 Q0,252 -56,208Z", "#fff" if k == "so_mi" else B.nhat(mau[0], .4), 7)
    if k == "ao_khoac":
        return p("M-50,214 Q0,262 50,214 L64,670 Q0,680 -64,670Z", "#fff", 7) + p("M0,430 C-50,392 -20,362 0,388 C20,362 50,392 0,430Z", "#ff7b8f", 5) + p("M-50,214 L-104,224 L-86,340 L-58,300Z M50,214 L104,224 L86,340 L58,300Z", B.dam(mau[1], .15), 7) + l("M-150,520 h52 M98,520 h52", 9, tuong_phan)
    if k == "the_thao":
        return l("M-150,256 C-148,360 -172,520 -180,650 M150,256 C148,360 172,520 180,650", 24, "#fff", .9) + l("M-52,214 Q0,264 52,214", 16, "#fff") + l("M-40,380 H40 L0,520", 30, "#fff")
    if k == "ba_ba":
        return l("M0,262 V668", 7, O, .7) + "".join(e(0, y, 10, 10, "#ffe9b0", 5) for y in (310, 400, 490, 580)) + p("M-150,560 h96 v70 q-48,14 -96,2Z M150,560 h-96 v70 q48,14 96,2Z", B.dam(mau[0], .08), 7) + l("M-50,214 Q0,262 50,214", 12, B.nhat(mau[0], .4))
    if k == "vay":
        return p("M-196,560 L-262,742 Q0,800 262,742 L196,560 Q0,590 -196,560Z", G(B.nhat(mau[0], .15), mau[1])) + l("M-110,590 L-140,752 M0,596 V772 M110,590 L140,752", 6, tuong_phan, .5) + p("M-198,540 Q0,574 198,540 L200,576 Q0,610 -200,576Z", "#fff", 7) + p("M-52,212 Q-74,260 -30,286 Q0,300 30,286 Q74,260 52,212 Q0,250 -52,212Z", "#fff", 7)
    if k == "gi_le":
        return p("M-70,226 L-20,420 L0,652 L-206,652 L-196,330 C-190,260 -120,234 -70,226Z M70,226 L20,420 L0,652 L206,652 L196,330 C190,260 120,234 70,226Z", G("#8a6a50", "#5a4030"), 7) + "".join(e(0, y, 7, 7, "#fff", 4) for y in (330, 440, 550))
    return ""


AO_GOC = {"no": "nu", "soc": "nam", "ca_vat": "ban_nam", "tim": "ban_nu"}   # kiểu áo có sẵn trong bộ gốc


def do_deo(ds) -> str:
    """Đồ đeo trên mặt, vẽ sau cùng."""
    s = ""
    if "tan_nhang" in ds:
        s += "".join(e(d * x, y, 4, 4, "#c9774a", 0, o=.8) for d in (-1, 1) for x, y in ((84, 50), (100, 42), (114, 52)))
    if "rau_de" in ds:
        s += p("M-146,24 C-140,112 -80,178 0,182 C80,178 140,112 146,24 C130,84 92,122 50,130 C20,122 -20,122 -50,130 C-92,122 -130,84 -146,24Z", "#4a3540", 6)
    if "ria" in ds:
        s += p("M0,60 C-20,46 -50,54 -66,74 C-44,80 -16,80 0,70 C16,80 44,80 66,74 C50,54 20,46 0,60Z", "#3a2a3c", 5)
    if "kinh_tron" in ds:
        s += "".join(f'<ellipse cx="{d * 62}" cy="2" rx="56" ry="54" fill="#fff" fill-opacity=".14" stroke="#c4473f" stroke-width="9"/>' for d in (-1, 1)) + l("M-8,-4 q8,-7 16,0 M-117,-6 L-150,-14 M117,-6 L150,-14", 8, "#c4473f")
    if "kinh_vuong" in ds:
        s += "".join(f'<rect x="{d * 62 - 57}" y="-46" width="114" height="98" rx="24" fill="#fff" fill-opacity=".14" stroke="#2b2347" stroke-width="10"/>' for d in (-1, 1)) + l("M-6,-6 h12 M-118,-8 L-150,-14 M118,-8 L150,-14", 9, "#2b2347")
    if "tai_nghe" in ds:
        s += l("M-164,10 C-190,-250 190,-250 164,10", 26) + l("M-164,10 C-190,-250 190,-250 164,10", 13, "#ff7b8f") + "".join(e(d * 164, 26, 30, 46, G("#ff9fb0", "#d1456e"), 8) for d in (-1, 1))
    return s


def _boc(kieu: str, R) -> dict:
    n = NHOM[kieu]
    gia = n in ("ba", "ong")
    toc, sang = R.choice(BAC if gia else TOC)
    d = {"toc": R.choice(KIEU_TOC[n]), "ao": R.choice(KIEU_AO[n]), "da": R.choice([*DA[:2] * 3, *DA[2:4]]), "mau_toc": toc, "sang": sang, "mau_ao": R.choice(AO), "quan": R.choice(QUAN), "mu": R.choice(AO)[1]}
    if d["toc"] == "khan":   # khăn trùm đầu có màu, không phải màu tóc
        d["mau_toc"] = R.choice(AO[:6])
    if gia:
        d["do"] = []
    else:
        d["do"] = [q for q, tl in (("kinh_tron" if R.random() < .5 else "kinh_vuong", .3), ("tan_nhang", .2), (("rau_de" if R.random() < .5 else "ria") if n == "nam" else "", .25), ("tai_nghe" if d["toc"] in ("", "dinh", "re_ngoi", "ngo", "bob", "dai") and n != "be" else "", .12)) if q and R.random() < tl]
    return d


def _khac(a: dict, b: dict) -> int:
    """Hai người khác nhau rõ tới đâu: loại người và tóc nặng nhất, rồi áo, màu."""
    return 3 * (NHOM.get(a.get("kieu")) != NHOM.get(b.get("kieu"))) + 3 * (a.get("toc") != b.get("toc")) + (a.get("ao") != b.get("ao")) + 2 * (list(a.get("mau_ao", ())) != list(b.get("mau_ao", ()))) + (a.get("sang") != b.get("sang")) + (a.get("do") != b.get("do"))


def chon(kieu: str, cu: list, R=random) -> dict:
    """Bốc một người loại kieu, khác nhất với những người trong cu (cũ nhất trước): càng gần đây càng phải khác."""
    def diem(d):
        return sum(min(8, _khac({**d, "kieu": kieu}, x)) * (i + 1) for i, x in enumerate(cu)) + 40 * min((_khac({**d, "kieu": kieu}, x) for x in cu[-4:]), default=0)
    return max((_boc(kieu, R) for _ in range(40)), key=diem)


def doc_cu(file: Path) -> list:
    try:
        x = json.loads(file.read_text(encoding="utf-8"))
        return [q for q in x if isinstance(q, dict)][-NHO:] if isinstance(x, list) else []
    except (OSError, ValueError):
        return []


def goi_y(cu: list, R=random) -> str:
    """Loại người đóng vai chính lần này, khi người dùng để tự chọn: khác lần vừa rồi, ông bà không ra liền nhau."""
    gan = [NHOM.get(x.get("kieu")) for x in cu[-3:]]
    return R.choice([k for k in CHINH if k not in gan[-1:] and not (k in ("ba", "ong") and set(gan) & {"ba", "ong"})])


def phan_vai(vai: dict, chinh: str, cu: list, R=random) -> dict | None:
    """Cho mỗi vai người chưa có hình dáng một người mới. Trả về người đóng vai chính để nhớ, None nếu vai chính đã có người (sửa hình)."""
    moi, da = None, [{**v["dien"], "kieu": v["kieu"]} for v in vai.values() if v["loai"] == "nguoi" and v.get("dien")]
    for ma in sorted((k for k, v in vai.items() if v["loai"] == "nguoi" and "dien" not in v), key=lambda k: k != chinh):
        v = vai[ma]
        v["dien"] = chon(v["kieu"], [*cu, *da], R)
        da.append({**v["dien"], "kieu": v["kieu"]})
        moi = da[-1] if ma == chinh else moi
    return moi
