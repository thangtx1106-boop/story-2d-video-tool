"""Bối cảnh của truyện hài đổi theo từng video: thêm nơi chốn mới, và mỗi video một bộ màu tường, đồ đạc, giờ trong ngày, cách bày.

Bộ của một video là {"so": số bốc thăm, "nha": nơi đời thường của nhân vật chính, "ket": nơi nhắc giỏ hàng}, cất trong canh.json cùng kịch bản hình
nên sửa hình hay dựng lại vẫn ra đúng chỗ cũ. Không có bộ (video làm từ trước) thì vẽ như cũ.
"""
import colorsys
import random
import re
from math import cos, pi, sin

import ban_hang_hinh as B
import ban_hang_net_viet as NV
import ban_hang_truyen_ve as V
from ban_hang_truyen_ve import G, R, _go, _tuong, bien_go, cay_chau, chu, e, f_, g, l, may, p, r, tay

NHO = 6   # nhớ bối cảnh của bấy nhiêu video gần nhất


# --- nơi đời thường, trong nhà ---------------------------------------------------------

def nen_ca_phe(m, ten):
    a, b = m or ("#ffe3c2", "#e9b48a")
    s = _tuong(a, b, 1) + r(-300, 1370, 1700, 50, "#fff6e6", 0)
    s += r(-160, 420, 560, 620, G("#7cc9ff", "#fff1c9"), 14) + may(100, 560, .8) + p("M-160,1040 V900 Q0,820 120,900 Q260,830 400,920 V1040Z", G("#6fd08a", "#2f945f"), 6) + l("M120,420 V1040 M-160,640 H400", 14) + l("M120,420 V1040 M-160,640 H400", 6, "#fff")
    s += r(500, 420, 470, 330, G("#3b4a45", "#232d2a"), 14, 9) + chu("CÀ PHÊ", 735, 510, 62, "#ffe9b0") + l("M560,570 h200 M560,620 h150 M560,670 h180 M850,570 h60 M850,620 h60 M850,670 h60", 9, "#fff", .75)
    for x in (560, 760, 960):
        s += l(f"M{x},-300 V{250}", 7) + p(f"M{x - 60},330 Q{x - 54},250 {x},244 Q{x + 54},250 {x + 60},330Z", G("#5fc4b6", "#2a8a80")) + e(x, 334, 24, 20, "#ffe58a", 5)
    s += _go(1420) + r(480, 1040, 900, 60, G("#f2b277", "#c07a45"), 14) + r(510, 1100, 860, 360, G("#5fc4b6", "#2a8a80"), 8) + "".join(r(540 + i * 210, 1140, 180, 270, "none", 10, 6, "#bdf3ea") for i in range(4))
    s += g(r(-110, -210, 220, 210, G("#e4e9f6", "#8f98b8"), 18) + r(-80, -180, 160, 46, "#3b3560", 8, 5) + l("M-40,-120 v40 M40,-120 v40", 14) + r(-60, -70, 50, 50, "#fff", 8, 6) + r(12, -70, 50, 50, "#fff", 8, 6), 640, 1040)
    s += g(r(-90, -150, 180, 150, "#dff4fb", 20, 7) + "".join(e(-44 + i * 44, -34, 22, 20, G("#ffd08a", "#c97b3d"), 5) for i in range(3)) + "".join(e(-30 + i * 60, -92, 24, 20, G("#ff9fb0", "#e2587c"), 5) for i in range(2)), 900, 1040)
    return s + g(e(0, 0, 190, 40, G("#f2b277", "#c07a45")) + l("M0,30 V260 M-90,264 H90", 26) + l("M0,30 V260 M-90,264 H90", 12, "#8a5a3a") + g(p("M-40,-60 H40 L30,0 H-30Z", "#fff", 7) + l("M40,-46 q30,0 20,28 q-8,8 -24,6", 7), -30, 0), 60, 1200) + cay_chau(-90, 1330, 1.4)


def nen_sieu_thi(m, ten):
    a, b = m or ("#e8f4ff", "#bcd8f0")
    s = _tuong(a, b) + r(-300, 300, 1700, 90, G("#ff7b6e", "#d63e52")) + "".join(chu(x, 180 + i * 360, 364, 44) for i, x in enumerate(("GIÁ TỐT", "HÀNG MỚI", "MỖI NGÀY")))
    rd = random.Random(V.BO.get("so", 5))
    mau = (("#ff9fb0", "#e2587c"), ("#7fe0cb", "#2fa99a"), ("#ffe06a", "#f0a21c"), ("#8fc4ff", "#3b74cf"), ("#c6b5ff", "#8169cf"), ("#a4e6a0", "#4aa869"))
    for x0 in (-260, 300, 860):
        s += r(x0, 470, 480, 960, G("#ffffff", "#cfd9ea"), 10, 9)
        for j in range(4):
            y, x = 690 + j * 225, x0 + 26
            s += r(x0 + 14, y - 196, 452, 196, "#7f8db5", 0, 0, o=.35)
            c, ki = rd.choice(mau), rd.randrange(3)
            while x < x0 + 420:
                w, h = (66, 130) if ki == 0 else (58, 160) if ki == 1 else (84, 92)
                s += r(x, y - h, w, h, G(*c), 8 if ki else 14, 6) + (r(x + 14, y - h - 20, w - 28, 24, "#fff", 4, 5) if ki == 1 else "") + r(x + 8, y - h * .62, w - 16, h * .28, "#fff", 4, 0, o=.75)
                x += w + 10
            s += r(x0 + 4, y, 472, 26, "#ffd45e", 4, 6) + "".join(r(x0 + 40 + q * 150, y + 3, 60, 19, "#fff", 3, 0) for q in range(3))
    return s + r(-300, 1420, 1700, 980, G("#f4f7ff", "#b9c6e2"), 0) + "".join(l(f"M{540 + i * 130},1420 L{540 + i * 420},2400", 4, "#7f8db5", .5) for i in range(-9, 10)) + "".join(l(f"M-300,{y} H1400", 4, "#7f8db5", .4) for y in (1480, 1570, 1700, 1880, 2120))


def nen_gym(m, ten):
    a, b = m or ("#c9d3f2", "#8f9ed0")
    s = _tuong(a, b) + r(-300, 1370, 1700, 50, "#39406e", 0) + f_("M-300,760 L1400,560 V640 L-300,840Z", "#fff", .4)
    s += r(80, 440, 900, 640, G("#dff4ff", "#9cc8ea"), 20, 12) + l("M200,980 L520,500 M320,1010 L640,520 M760,1000 L920,760", 20, "#fff", .6)
    s += _go(1420, "#8f98b8", "#565f8a")
    s += "".join(l(f"M{x},{y} h190", 16) + "".join(r(x + d, y - 46, 30, 92, G("#ff7b6e", "#d63e52") if (y // 90) % 2 else G("#5fc4b6", "#2a8a80"), 8, 7) for d in (0, 34, 126, 160)) for y in (1130, 1250) for x in (-150, 90)) + l("M-180,1190 H330 M-180,1310 H330 M-170,1090 V1450 M320,1090 V1450", 18) + l("M-180,1190 H330 M-180,1310 H330 M-170,1090 V1450 M320,1090 V1450", 7, "#cfd6ea")
    s += g(p("M-190,300 L170,260 L230,300 L-170,350Z", "#3b3560") + r(-190, 296, 420, 50, "#5a5478", 18) + tay("M170,290 L120,-40", "#cfd6ea", 26, 7) + r(40, -110, 150, 90, "#241c4a", 14) + r(56, -96, 118, 62, G("#8fe0ff", "#3b74cf"), 8, 4) + l("M110,20 H-30", 24) + l("M110,20 H-30", 10, "#ff7b6e"), 860, 1140, 1.05)
    return s + g(e(0, 0, 96, 96, R("#8fc4ff", "#3b74cf")) + l("M-90,-20 Q0,30 90,-20 M-60,-74 Q0,-30 60,-74", 6, "#fff", .6), 470, 1370)


def nen_lop_hoc(m, ten):
    a, b = m or ("#fff3cf", "#f3cf8a")
    s = _tuong(a, b) + r(-300, 1370, 1700, 50, "#fff", 0) + r(110, 480, 860, 560, G("#f2b277", "#a8643a"), 14) + r(144, 514, 792, 492, G("#3f8f6c", "#235c45"), 6, 6)
    s += l("M200,600 h230 M200,660 h170 M200,900 h260", 9, "#fff", .7) + l("M620,620 l90,150 h-180Z M790,860 a70,70 0 1 1 -1,0", 8, "#ffe9a0", .8) + chu("2 + 3 = 5", 330, 800, 64, "#fff") + r(420, 1030, 240, 24, G("#f2b277", "#c07a45"), 6, 7) + r(450, 1012, 50, 18, "#fff", 4, 4) + r(560, 1008, 70, 24, "#ff7b6e", 5, 5)
    s += "".join(p(f"M{x},300 h150 l-75,110Z", c, 7) for x, c in zip(range(-300, 1400, 170), ("#ff9fb0", "#7fe0cb", "#ffe06a", "#8fc4ff", "#c6b5ff") * 3)) + l("M-300,300 H1400", 8)
    s += _go(1420)
    for x in (-160, 780):
        s += r(x, 1190, 460, 44, G("#f2b277", "#c07a45"), 12) + l(f"M{x + 40},1236 V1500 M{x + 420},1236 V1500", 24) + l(f"M{x + 40},1236 V1500 M{x + 420},1236 V1500", 10, "#8fc4ff")
        s += "".join(r(x + 60, 1160 - i * 32, 150, 32, G(*c), 6, 6) for i, c in enumerate((("#ff9fb0", "#e2587c"), ("#7fe0cb", "#2fa99a"), ("#ffe06a", "#f0a21c")))) + r(x + 300, 1110, 60, 80, G("#8fc4ff", "#3b74cf"), 8, 7) + l(f"M{x + 316},1110 l-10,-50 M{x + 332},1110 v-60 M{x + 346},1110 l12,-46", 9, "#ffb347")
    return s


def nen_cua_hang(m, ten):
    a, b = m or ("#ffd3e0", "#f59bb8")
    s = _tuong(a, b, 2) + r(-300, 1370, 1700, 50, "#fff6e6", 0)
    s += p("M120,400 H960 L1010,560 " + "q-47,60 -94,0 " * 10 + "Z", G("#ff7b6e", "#d63e52")) + "".join(p(f"M{120 + i * 168},400 h84 l{(i - 2) * 6 + 5},160 h-94Z", "#fff", 0, o=.75) for i in range(5)) + "".join(l(f"M{x},-300 V396", 8) for x in (240, 840))
    for x in (-230, 850):
        s += r(x, 700, 460, 700, G("#f2b277", "#c07a45"), 16)
        for j in range(3):
            s += r(x + 26, 730 + j * 215, 408, 190, "#8a5a3a", 6, 6, o=.75) + "".join(r(x + 46 + i * 98, 790 + j * 215 + (i % 2) * 26, 76, 128 - (i % 2) * 26, G(*(("#7fe0cb", "#2fa99a"), ("#ffe06a", "#f0a21c"), ("#8fc4ff", "#3b74cf"), ("#c6b5ff", "#8169cf"))[(i + j) % 4]), 12, 6) + r(x + 58 + i * 98, 836 + j * 215 + (i % 2) * 18, 52, 26, "#fff", 4, 0, o=.8) for i in range(4))
    s += _go(1420) + f_("M160,1900 Q540,1440 920,1900 V2400 H160Z", "#fff", .12)
    return s + "".join(l(f"M{x},-300 V{y}", 5) + e(x, y + 34, 34, 40, R("#fff3b8", "#ffb347"), 6) + e(x, y + 34, 130, 130, R("#ffe58a", "#ffe58a", .5, .5, .5, .5, 0), 0) for x, y in ((60, 220), (540, 180), (1020, 240))) + (bien_go(ten) if ten else "")


def nen_phong_ngu_sang(m, ten):
    """Đúng phòng ngủ đó, lúc trời đã sáng."""
    s = V.nen_phong_ngu(m, ten)
    return s.replace(G("#1f2358", "#6a5ac0"), G("#7cc9ff", "#fff1c9")).replace("#ffefad", "#ffcf4a")


# --- nơi đời thường, ngoài trời ----------------------------------------------------------

def _cay(x, y, k, c=("#8fe07a", "#2f945f")):
    return g(tay("M0,0 V-300", "#a8683a", 54, 8) + "".join(e(dx, dy, q, q * .9, G(*c)) for dx, dy, q in ((-120, -360, 130), (120, -370, 130), (0, -480, 160))) + l("M-60,-540 q40,-40 90,-20", 10, "#fff", .4), x, y, k)


def nen_cong_vien(m, ten):
    s = V._troi() + may(240, 200, 1.4) + may(840, 120, 1.1) + "".join(r(x, 1010 - h, w, h, G("#c9d8f2", "#9fb4dc"), 6, 0) for x, w, h in ((-200, 130, 330), (-60, 100, 460), (60, 150, 280), (420, 110, 420), (540, 140, 320), (900, 120, 480), (1030, 160, 350)))
    s += p("M-300,960 Q100,860 540,950 Q960,850 1400,960 V1300 H-300Z", G("#9fdc9a", "#5cb07a")) + "".join(_cay(x, y, k) for x, y, k in ((40, 1120, .8), (1010, 1130, .95), (-200, 1180, 1.2), (330, 1040, .45), (760, 1040, .42)))
    s += p("M-300,1160 Q540,1080 1400,1160 V2400 H-300Z", G("#a6e27c", "#4aa55a")) + e(560, 1220, 330, 60, G("#a8e8ff", "#4aa8e0"), 8) + l("M400,1214 h90 M600,1236 h110", 7, "#fff", .8) + p("M-300,1420 Q300,1330 1400,1400 V1760 Q500,1650 -300,1800Z", G("#ffe9c2", "#e8bd86"), 8)
    for x in (150, 930):
        s += l(f"M{x},1330 V700", 24) + l(f"M{x},1330 V700", 10, "#6fc3a8") + e(x, 660, 46, 54, R("#fffbe0", "#ffd45e")) + p(f"M{x - 50},620 h100 l-20,-34 h-60Z", "#2a8a80", 7)
    return s + g(l("M-150,0 V110 M150,0 V110", 20) + r(-200, -30, 400, 40, G("#f2b277", "#c07a45"), 8) + r(-200, -130, 400, 34, G("#f2b277", "#c07a45"), 8) + r(-200, -84, 400, 34, G("#f2b277", "#c07a45"), 8), 720, 1290)


def nen_bien(m, ten):
    s = V._troi() + e(230, 330, 230, 230, R("#fffbe0", "#fffbe0", .5, .5, .5, .9, 0), 0) + e(230, 330, 80, 80, "#ffe06a") + may(620, 230, 1.3) + may(980, 420, .9)
    s += r(-300, 900, 1700, 520, G("#3aa8e0", "#8fe6ea"), 0) + "".join(l(f"M{x},{y} q30,-20 60,0 t60,0", 7, "#fff", .7) for x, y in ((40, 980), (360, 1020), (700, 960), (900, 1060), (180, 1090), (560, 1120))) + p("M-300,900 V800 Q-180,690 -40,800 Q60,740 150,900Z", G("#7cc48f", "#3f8f6c")) + g(p("M-90,0 H90 L60,46 H-60Z", G("#ff7b6e", "#d63e52"), 7) + p("M0,-10 V-150 L80,-10Z", "#fff", 7) + p("M-10,-10 V-120 L-60,-10Z", "#ffe06a", 7), 720, 920)
    s += p("M-300,1230 " + "Q-200,1190 -100,1230 T100,1230 T300,1230 T500,1230 T700,1230 T900,1230 T1100,1230 T1300,1230 T1500,1230" + " V2400 H-300Z", G("#ffeec2", "#eec07c")) + l("M-300,1250 Q-200,1210 -100,1250 T100,1250 T300,1250 T500,1250 T700,1250 T900,1250 T1100,1250 T1300,1250 T1500,1250", 18, "#fff", .9)
    s += g(tay("M0,0 Q-50,-320 60,-640", "#c98a5a", 56, 8) + "".join(p(f"M60,-640 Q{60 + cos(a) * 170:.0f},{-640 + sin(a) * 170 - 110:.0f} {60 + cos(a) * 330:.0f},{-640 + sin(a) * 200 + 60:.0f} Q{60 + cos(a) * 150:.0f},{-640 + sin(a) * 120 - 10:.0f} 60,-640Z", G("#74d582", "#2a8f5b"), 7) for a in (pi, pi * 1.2, pi * 1.42, pi * 1.65, pi * 1.85, 0)) + e(40, -610, 26, 26, "#a8683a", 6) + e(86, -606, 26, 26, "#a8683a", 6), 20, 1420, 1.1)
    s += g(l("M0,0 V-420", 20) + l("M0,0 V-420", 8, "#fff") + p("M-230,-330 Q0,-600 230,-330 " + "q-38,40 -76,0 " * 6 + "Z", G("#ff9fb0", "#e2587c")) + p("M-77,-330 Q-60,-440 0,-464 Q60,-440 77,-330 q-38,40 -77,0 q-38,40 -77,0Z", "#fff", 6), 960, 1440)
    return s + "".join(e(x, y, 20, 10, "#d9a865", 0, o=.5) for x, y in ((200, 1560), (460, 1760), (760, 1700), (900, 1850), (120, 1900), (600, 1500))) + g(p("M0,-44 L12,-14 L44,-12 L18,8 L28,40 L0,20 L-28,40 L-18,8 L-44,-12 L-12,-14Z", "#ff9a6b", 7), 330, 1720)


def nen_san_thuong(m, ten):
    s = V._troi() + may(200, 220, 1.3) + may(860, 140, 1.1)
    rd = random.Random(V.BO.get("so", 4))
    for i, x in enumerate(range(-300, 1400, 170)):
        h, c = rd.uniform(200, 560), (("#ffb3a3", "#e8736f"), ("#ffe08a", "#f0a83f"), ("#a5e2c9", "#4fae97"), ("#c6b5ff", "#8169cf"), ("#9fd8f5", "#4e94cc"))[i % 5]
        s += r(x, 1200 - h, 160, h + 60, G(*c), 4, 7) + "".join(r(x + 24 + a * 62, 1230 - h + b * 76, 40, 44, "#fff6d8", 4, 5) for a in range(2) for b in range(int(h / 80)))
    s += r(-300, 1180, 1700, 1300, G("#e8a98a", "#b8674f"), 0) + "".join(l(f"M{540 + i * 110},1300 L{540 + i * 330},2400", 4, "#7f3f35", .5) for i in range(-9, 10)) + "".join(l(f"M-300,{y} H1400", 4, "#7f3f35", .5) for y in (1390, 1480, 1600, 1770, 2000))
    s += r(-300, 1130, 1700, 46, G("#fff6e6", "#d8c0a4"), 8) + r(-300, 1290, 1700, 40, G("#fff6e6", "#d8c0a4"), 8) + "".join(r(x, 1176, 34, 116, G("#fff6e6", "#d8c0a4"), 8, 7) for x in range(-280, 1400, 84))
    s += l("M-60,1330 V640 M1140,1330 V640", 22) + l("M-60,1330 V640 M1140,1330 V640", 9, "#cfd6ea") + l("M-60,680 Q540,780 1140,680", 6)
    s += g(p("M-70,0 H70 L104,44 L74,72 L58,54 V180 H-58 V54 L-74,72 L-104,44Z", G("#8fc4ff", "#3b74cf"), 7), 180, 722) + g(r(-90, 0, 180, 210, G("#fff", "#dfe6f5"), 6, 7) + l("M-90,150 h180", 12, "#ff9fb0"), 470, 744) + g(p("M-60,0 H60 L72,190 H14 L0,70 L-14,190 H-72Z", G("#ffe06a", "#f0a21c"), 7), 880, 726)
    return s + cay_chau(60, 1330, 1.5) + cay_chau(230, 1350, 1.1, "#ffd45e") + cay_chau(1010, 1330, 1.6, "#c58bff")


def nen_tram_xe(m, ten):
    s = V._troi() + may(260, 160, 1.3) + may(900, 90, 1) + V._nha_pho() + V._duong()
    s += r(90, 560, 900, 60, G("#5fc4b6", "#2a8a80"), 20) + r(120, 620, 840, 600, "#dff4ff", 0, 0, o=.45) + l("M130,620 V1230 M950,620 V1230 M400,620 V1230", 24) + l("M130,620 V1230 M950,620 V1230 M400,620 V1230", 10, "#cfd6ea")
    s += r(160, 680, 210, 330, G("#ffd45e", "#f59d3d"), 12) + chu("BUS", 265, 770, 66, "#fff", "middle", "#1e1742", 9) + r(190, 800, 150, 110, G("#ff7b6e", "#d63e52"), 18, 7) + r(204, 814, 122, 44, "#cfeeff", 6, 5) + e(222, 912, 18, 18, "#3b3560", 5) + e(308, 912, 18, 18, "#3b3560", 5)
    return s + r(440, 1090, 470, 34, G("#f2b277", "#c07a45"), 10) + r(440, 980, 470, 34, G("#f2b277", "#c07a45"), 10) + l("M500,1124 V1230 M850,1124 V1230", 20)


# --- trong xe khách: hai góc nhìn, ban đêm và ban ngày -------------------------------------

def _ghe(x, y, k, c, lat=1):
    """Một ghế nhìn từ phía trước: tựa đầu khăn trắng, lưng ghế, tay vịn."""
    return g(r(-120, -330, 240, 420, G(*c), 60) + r(-84, -372, 168, 130, G(*c), 46) + r(-84, -372, 168, 74, G("#ffffff", "#dfe4f5"), 34, 7) + r(-150, -40, 44, 170, G(B.dam(c[0], .15), B.dam(c[1], .2)), 18, 8) + r(106, -40, 44, 170, G(B.dam(c[0], .15), B.dam(c[1], .2)), 18, 8) + r(-116, 40, 232, 90, G(B.nhat(c[0], .15), c[1]), 30, 9), x, y, k)


GHE = ("#5fc4b6", "#2a8a80")


def _xe_doc(dem):
    """Đứng ở đầu xe nhìn dọc lối đi."""
    def ve(m, ten):
        a, b = ("#6f6fa8", "#45457a") if dem else (m or ("#ffe9c9", "#eec08f"))
        troi = ("#1f2358", "#6a5ac0") if dem else ("#7cc9ff", "#fff1c9")
        s = r(-300, -300, 1700, 2700, G(a, b), 0, 0) + p("M-300,-300 H1400 L760,560 H320Z", G(B.nhat(a, .35), a)) + p("M300,560 H780 V1150 H300Z", G(B.dam(a, .08), B.dam(b, .1)))
        s += r(400, 610, 280, 200, G(*troi), 20, 9) + (e(600, 680, 26, 26, "#ffefad", 0) if dem else e(600, 680, 30, 30, "#ffd45e", 0)) + r(420, 840, 240, 280, G(B.dam(a, .2), B.dam(b, .25)), 14) + l("M540,840 V1120", 7)
        for d in (-1, 1):   # cửa sổ hai bên, giá để đồ, đèn trần
            for x0, x1, y0, y1 in ((560, 860, 470, 1060), (300, 520, 560, 950)):
                X = lambda q: 540 + d * q   # noqa: E731
                s += p(f"M{X(x1)},{y0 - (x1 - 560) * .3:.0f} L{X(x0)},{y0 + (860 - x0) * .13:.0f} V{y1 - (860 - x0) * .13:.0f} L{X(x1)},{y1 + (x1 - 560) * .3:.0f}Z", G(*troi), 10) + p(f"M{X(x1)},{y0 - (x1 - 560) * .3:.0f} L{X(x1 - 70)},{y0 + 4} Q{X(x1 - 30)},{(y0 + y1) / 2} {X(x1 - 80)},{y1} L{X(x1)},{y1 + (x1 - 560) * .3:.0f}Z", G("#ff9fb0", "#d9527a"), 7)
            s += p(f"M{540 + d * 900},180 L{540 + d * 250},520 V590 L{540 + d * 900},340Z", G("#f4f1ff", "#b9b4d8")) + "".join(e(540 + d * q, 640 - q * .52, 20 * q / 300, 11 * q / 300, "#5a5478", 6) + e(540 + d * q, 640 - q * .52, 10 * q / 300, 5 * q / 300, "#cfeeff", 0) for q in (330, 450, 620))
        s += p("M470,-300 H610 L570,560 H510Z", "#fff6c9", 0, o=.55 if dem else .8)
        s += p("M320,1150 H760 L1300,2400 H-220Z", G("#6d6a90", "#3f3b62")) + "".join(l(f"M{540 - 220 - (y - 1150) * .43:.0f},{y} H{540 + 220 + (y - 1150) * .43:.0f}", 4, "#2b2750", .5) for y in (1200, 1270, 1370, 1500, 1680, 1900))
        for y, k in ((1130, .5), (1210, .68), (1340, .95), (1540, 1.3)):
            s += "".join(_ghe(540 + d * (150 + 330 * k), y, k, GHE) for d in (-1, 1))
        return s
    return ve


def _xe_ngang(dem):
    """Ngồi trong xe nhìn ra cửa sổ lớn bên hông."""
    def ve(m, ten):
        a, b = ("#6f6fa8", "#45457a") if dem else (m or ("#ffe9c9", "#eec08f"))
        s = r(-300, -300, 1700, 2700, G(a, b), 0, 0) + r(-300, 60, 1700, 190, G("#f4f1ff", "#b9b4d8"), 0) + l("M-300,220 H1400", 6, "#8f8ab8") + "".join(e(x, 156, 46, 26, "#5a5478", 8) + e(x, 156, 24, 12, "#cfeeff", 0) for x in (60, 420, 780, 1140))
        for x in (-260, 330, 920):
            s += r(x, 400, 520, 620, G("#1f2358", "#6a5ac0") if dem else G("#7cc9ff", "#fff1c9"), 60, 14)
            s += f_(f"M{x + 14},960 V800 Q{x + 130},700 {x + 260},790 Q{x + 400},720 {x + 506},810 V960 Q{x + 500},1008 {x + 440},1008 H{x + 70} Q{x + 18},1006 {x + 14},960Z", "#3a3a78" if dem else "#6fbf7a")
            s += (e(x + 400, 520, 40, 40, "#ffefad", 0) + "".join(e(x + q, 470 + q * .5 % 170, 4, 4, "#fff", 0) for q in (60, 130, 210, 300, 350))) if dem else may(x + 330, 540, .8)
            s += p(f"M{x + 10},400 h96 Q{x + 70},700 {x + 110},1018 H{x + 10}Z", G("#ff9fb0", "#d9527a"), 8) + p(f"M{x + 510},400 h-96 Q{x + 450},700 {x + 410},1018 H{x + 510}Z", G("#ff9fb0", "#d9527a"), 8)
        s += r(-300, 1060, 1700, 1340, G(B.dam(a, .12), B.dam(b, .2)), 0) + l("M-300,1100 H1400", 8, B.nhat(a, .4))
        return s + "".join(_ghe(x, 1350, 1.35, GHE) for x in (-90, 325, 755, 1170))
    return ve


def mau_ghe(bo) -> tuple:
    d = bang_mau(bo["so"]) if bo and "so" in bo else {}
    return tuple(d.get(h[1:], h) for h in GHE)


def _truoc_xe(t, ghe=GHE):
    """Hàng ghế phía trước, che chân người ngồi sau."""
    return "".join(g(r(-215, -190, 430, 900, G(*ghe), 90, 11) + r(-150, -250, 300, 170, G(*ghe), 70, 11) + r(-150, -250, 300, 92, G("#ffffff", "#dfe4f5"), 46, 9) + l("M-150,40 Q0,70 150,40", 7, B.dam(ghe[1], .3), .6), x, 1640 + 3 * sin(t * 9 + x), 1) for x in (60, 1020))


def _den_duong(t, ghe=GHE):
    """Đèn đường, cột cây trôi ngược qua cửa sổ: xe đang chạy."""
    s = ""
    for x in (-246, 344, 934):
        for i in range(2):
            u = (t * .9 + i * .5 + x * .0007) % 1
            s += e(x + 492 * (1 - u), 640 + 30 * i, 60, 14, "#ffe9a0", 0, o=round(.75 * sin(pi * u), 2))
    return s


# --- thế giới nhỏ ------------------------------------------------------------------------

def nen_lau_dai(m, ten):
    """Vương quốc: lâu đài, cờ phướn, đường lát đá."""
    a, b = m or ("#c6b5ff", "#8169cf")
    s = V._troi() + may(160, 260, 1.2) + may(930, 180, 1.3) + p("M-300,1000 Q0,760 300,980 Q540,820 800,980 Q1100,760 1400,1000 V1300 H-300Z", G("#9fdc9a", "#5cb07a"))

    def thap(x, w, y, c):
        mai = "".join(r(x - w / 2 - 14 + i * (w + 28) / 5, y - 34, (w + 28) / 9, 44, G(B.nhat(a, .2), b), 3, 7) for i in range(5))
        return r(x - w / 2, y, w, 1190 - y, G(B.nhat(a, .25), b, True), 0, 9) + mai + p(f"M{x - w / 2 - 20},{y - 30} L{x},{y - 300} L{x + w / 2 + 20},{y - 30}Z", G(*c)) + l(f"M{x},{y - 300} v-70", 8) + p(f"M{x},{y - 370} l70,24 l-70,26Z", "#ffe06a", 6) + r(x - 22, y + 90, 44, 80, G("#ffe7a3", "#ffb65c"), 22, 7)
    s += thap(120, 190, 640, ("#ff8f7a", "#c94a4e")) + thap(960, 190, 640, ("#ff8f7a", "#c94a4e")) + r(200, 820, 680, 380, G(a, b), 0) + "".join(r(200 + i * 76, 780, 46, 54, G(B.nhat(a, .2), b), 4, 7) for i in range(9)) + thap(540, 230, 600, ("#ffb347", "#dd6a1e"))
    s += "".join(r(x, y, 60, 26, B.dam(b, .1), 6, 0, o=.35) for x, y in ((250, 900), (330, 980), (240, 1070), (700, 890), (780, 980), (720, 1080), (90, 860), (940, 900), (980, 1040))) + p("M430,1200 V1000 Q540,860 650,1000 V1200Z", G("#8a5a3a", "#5a3423")) + l("M540,930 V1200 M470,1000 V1200 M610,1000 V1200", 6, "#3b2018", .7)
    s += p("M-300,1190 H1400 V2400 H-300Z", G("#a6e27c", "#4aa55a")) + p("M430,1194 H650 L1180,2400 H-100Z", G("#f1e3cf", "#c9a988")) + "".join(l(f"M{430 - (y - 1194) * .44:.0f},{y} H{650 + (y - 1194) * .44:.0f}", 5, "#8a6a55", .5) for y in (1240, 1300, 1380, 1480, 1610, 1780, 2000)) + "".join(cay_chau(x, 1260, 1.1, c) for x, c in ((60, "#ff7aa0"), (240, "#ffd45e"), (850, "#ffd45e"), (1020, "#ff7aa0")))
    return s + (bien_go(ten) if ten else "")


def nen_nha_may(m, ten):
    """Nhà máy, phòng máy: ống, bánh răng, băng chuyền."""
    a, b = m or ("#8fd0e0", "#3f7fa8")
    s = r(-300, -300, 1700, 1760, G(B.dam(a, .1), B.dam(b, .15)), 0, 0) + "".join(l(f"M{x},-300 V1400", 5, B.dam(b, .4), .35) for x in range(-300, 1400, 170)) + "".join(e(x, y, 7, 7, B.nhat(a, .4), 0) for x in range(-215, 1400, 170) for y in (120, 560, 1000))

    def rang(x, y, q, c, n=10):
        return g("".join(g(r(-q * .16, -q * 1.2, q * .32, q * .5, G(*c), 6, 7), 0, 0, 1, i * 360 / n) for i in range(n)) + e(0, 0, q, q, G(*c)) + e(0, 0, q * .42, q * .42, B.dam(b, .45), 8), x, y)
    s += rang(150, 620, 150, ("#ffd45e", "#f59d3d")) + rang(372, 480, 92, ("#ff9a8c", "#d63e52"), 8) + rang(930, 700, 170, ("#a4e6a0", "#4aa869"))
    for d, w, c in (("M-300,300 H560 Q640,300 640,380 V900", 70, "#ff8a66"), ("M1400,420 H800 Q730,420 730,490 V900", 56, "#ffe06a"), ("M-300,900 H60 Q130,900 130,970 V1200", 60, "#7fe0cb")):
        s += tay(d, c, w) + l(d, w * .16, "#fff", .5)
    s += r(470, 860, 380, 330, G("#cfd6ea", "#7f88a8"), 26) + r(510, 910, 180, 130, G("#8fe0ff", "#3b74cf"), 14, 7) + l("M530,1000 l36,-46 l34,30 l40,-52", 9, "#fff") + e(770, 950, 40, 40, "#fff", 7) + l("M770,950 l20,-24", 8, "#ff3b45") + "".join(e(740 + i * 40, 1060, 13, 13, c, 5) for i, c in enumerate(("#ff5b6e", "#ffe06a", "#5fd07a")))
    s += r(-300, 1190, 1700, 60, G("#5a5478", "#2c2740"), 20) + "".join(e(x, 1220, 20, 20, "#cfd6ea", 6) for x in range(-260, 1400, 90)) + r(-300, 1250, 1700, 1200, G(B.mix(a, "#b8c4dc", .5), B.mix(b, "#4a5580", .5)), 0) + "".join(p(f"M{x},1290 h70 l-50,60 h-70Z", "#ffd45e", 0) for x in range(-260, 1400, 140)) + l("M-300,1290 H1400 M-300,1350 H1400", 6) + "".join(l(f"M{540 + i * 150},1350 L{540 + i * 380},2400", 4, B.dam(b, .4), .4) for i in range(-8, 9))
    return s + (bien_go(ten) if ten else "")


def nen_hanh_tinh(m, ten):
    """Hành tinh lạ ngoài vũ trụ."""
    a, b = m or ("#ffb98f", "#d9628a")
    rd = random.Random(V.BO.get("so", 3))
    s = r(-300, -300, 1700, 2000, G("#1b1748", "#a05ab8", c="#4a3596"), 0, 0) + "".join(e(rd.uniform(-280, 1380), rd.uniform(-280, 1000), q, q, "#fff6c9", 0) for q in (rd.uniform(2, 7) for _ in range(110)))
    s += g(e(0, 0, 130, 130, G("#ffe08a", "#f0863f")) + l("M-120,-40 Q0,0 124,-30 M-128,20 Q0,60 126,26", 12, "#fff", .4) + p("M-122,-30 C-290,20 -260,90 0,54 C260,16 290,-60 124,-52 C200,-20 120,20 0,30 C-120,40 -190,10 -122,-30Z", G("#9fe8ff", "#4e94cc"), 7), 250, 560) + g(e(0, 0, 70, 70, G("#a5e2c9", "#3fa79c")) + e(-20, -16, 16, 12, "#2a8a80", 0) + e(24, 20, 20, 15, "#2a8a80", 0), 900, 760)
    s += g(p("M0,-150 C60,-90 60,20 44,70 H-44 C-60,20 -60,-90 0,-150Z", G("#fff", "#cfd6ea")) + e(0, -40, 24, 24, G("#8fe0ff", "#3b74cf"), 6) + p("M-44,20 L-90,90 L-40,70Z M44,20 L90,90 L40,70Z", G("#ff7b6e", "#d63e52"), 7) + p("M-24,72 Q0,170 24,72Z", "#ffc93c", 6), 860, 470, .9, 28)
    s += p("M-300,1190 Q-120,1040 60,1170 Q260,1080 420,1180 Q700,1040 900,1170 Q1120,1060 1400,1190 V1500 H-300Z", G(B.dam(a, .15), B.dam(b, .2))) + p("M-300,1290 Q540,1170 1400,1290 V2400 H-300Z", G(a, b))
    s += "".join(e(x, y, w, w * .3, B.dam(b, .15), 7, B.dam(b, .5)) + e(x, y + w * .06, w * .78, w * .2, B.dam(b, .35), 0) for x, y, w in ((150, 1420, 110), (900, 1390, 130), (520, 1850, 170), (60, 1760, 120), (1020, 1720, 110))) + "".join(p(f"M{x - 34 * k},{y} L{x - 22 * k},{y - 120 * k} L{x + 6 * k},{y - 160 * k} L{x + 34 * k},{y}Z", G("#9fe8ff", "#5a7fe0"), 7) + l(f"M{x + 4 * k},{y - 150 * k} L{x},{y - 10}", 6, "#fff", .7) for x, y, k in ((40, 1330, 1.2), (110, 1340, .8), (1010, 1330, 1.3), (930, 1330, .7)))
    return s + (bien_go(ten) if ten else "")


V.NEN.update({"xe_khach": (_xe_doc(True), "TRONG xe khách ban đêm, nhìn dọc lối đi hai hàng ghế"), "ghe_xe": (_xe_ngang(True), "TRONG xe khách ban đêm, ngồi ghế cạnh cửa sổ"), "xe_khach_ngay": (_xe_doc(False), "TRONG xe khách, xe buýt ban ngày, nhìn dọc lối đi"), "ghe_xe_ngay": (_xe_ngang(False), "TRONG xe khách, xe buýt ban ngày, ngồi ghế cạnh cửa sổ"),
              "phong_ngu_sang": (nen_phong_ngu_sang, "phòng ngủ buổi sáng, lúc thức dậy"), "ca_phe": (nen_ca_phe, "quán cà phê"), "sieu_thi": (nen_sieu_thi, "siêu thị, kệ hàng"), "gym": (nen_gym, "phòng tập gym"), "lop_hoc": (nen_lop_hoc, "lớp học"), "cua_hang": (nen_cua_hang, "cửa hàng nhỏ, hợp cảnh bán hàng"),
              "cong_vien": (nen_cong_vien, "công viên có hồ và ghế đá"), "bien": (nen_bien, "bãi biển"), "san_thuong": (nen_san_thuong, "sân thượng phơi đồ, nhìn ra thành phố"), "tram_xe": (nen_tram_xe, "trạm chờ xe buýt"),
              "lau_dai": (nen_lau_dai, "vương quốc có lâu đài, đổi được màu"), "nha_may": (nen_nha_may, "nhà máy, phòng máy có ống và bánh răng, đổi được màu"), "hanh_tinh": (nen_hanh_tinh, "hành tinh lạ ngoài vũ trụ, đổi được màu")})
XE = {"xe_khach", "ghe_xe", "xe_khach_ngay", "ghe_xe_ngay"}
V.TRONG_NHA |= {*XE, "phong_ngu_sang", "ca_phe", "sieu_thi", "gym", "lop_hoc", "cua_hang"}
NGOAI = {"cong_vien", "bien", "san_thuong", "tram_xe", *NV.RIENG}
DOI_THUONG = V.TRONG_NHA | NGOAI                       # nơi người chính sống, không có bảng tên
THE_GIOI = ("hem", "hang", "rung", "lau_dai", "nha_may", "hanh_tinh", "vuon", "pho", "dem", "san_khau")
DOI_MAU = {"hem", "hang", "rung", "lau_dai", "nha_may", "hanh_tinh"}
CHUNG = ("phong_khach", "van_phong", "ca_phe", "cong_vien", "san_thuong", "tram_xe")   # nơi nào kể chuyện cũng hợp, đổi cho nhau được
KET = ("cho", "cua_hang", "sieu_thi", "cong_vien", "san_thuong")


# --- bộ màu và cách bày của một video ------------------------------------------------------

TUONG = (("#ffd9a8", "#f5a96f"), ("#cfe9d6", "#8cc7a4"), ("#d5e4fb", "#93b4e6"), ("#fbd3dc", "#ee9cb2"), ("#fff0c2", "#f5cd77"), ("#e2d7fa", "#b09be3"), ("#cdeeee", "#83c6cb"), ("#f3e2d2", "#d3a98a"), ("#ffd0bd", "#ec8f7c"), ("#dfe5ee", "#a4b0c8"))
TUONG_DEM = (("#b9a5f0", "#8d78d6"), ("#8fa8e6", "#5d73bd"), ("#8cc3c9", "#4f8b9c"), ("#e0a3c4", "#b06a97"), ("#e9b596", "#b9796a"), ("#9fbf9f", "#5f8f78"))
HO = (("5fc4b6", "2a8a80", "6fd4c6", "7fe0d2", "37a196", "bdf3ea", "227a70", "4fc1b0", "22867f"),                      # đồ lớn: ghế, tủ, quầy
      ("ff9fb0", "d9527a", "ff9fc0", "e2587c", "e85f86", "ff7b6e", "d63e52", "c8334a"),                                 # vải, rèm, chăn, mái che
      ("ff8fc0", "d63c8f", "ffa3d0", "e0559f", "ff7aa0"))                                                              # hoa
GO = ("e9b27c", "b9743f", "f2b277", "c07a45", "c99a8a", "8a5a6a", "f5c99a", "c98a5a", "a8643a")
GO_DOI = (None, ("#7a4a30", .42), ("#fff3e0", .42), ("#aab4cc", .55), ("#c0503a", .3))
TROI = {"58b4ef": 0, "4fb4f0": 0, "3f9fe6": 0, "7cc9ff": 0, "a8e0f3": 1, "a8e6f7": 1, "9fdcf2": 1, "ffe6ae": 2, "fff3c4": 2, "ffe9bd": 2, "fff1c9": 2}
GIO = (None, None, ("#f0788a", "#ffb08a", "#ffe3a0"), ("#86cfe8", "#cdeef0", "#fff9e6"), ("#7a8fe0", "#c9b8f0", "#ffd9c9"))


def _xoay(h: str, d: float) -> str:
    q, s, v = colorsys.rgb_to_hsv(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))
    return "#" + "".join(f"{round(x * 255):02x}" for x in colorsys.hsv_to_rgb((q + d) % 1, s * .92, v))


def bang_mau(so: int) -> dict:
    """Màu cũ sang màu mới, dùng chung cho mọi nơi trong một video."""
    R_ = random.Random(so)
    d = {}
    for ho, cac in zip(HO, ((0, .1, .2, .42, .5, .58, .78), (0, .08, .14, .3, .55, .68, .82), (0, .06, .12, .82, .9))):
        q = R_.choice(cac)
        d.update({h: _xoay(h, q) for h in ho} if q else {})
    if q := R_.choice(GO_DOI):
        d.update({h: B.mix("#" + h, *q) for h in GO})
    if q := R_.choice(GIO):
        d.update({h: q[i] for h, i in TROI.items()})
    return d


def ve_nen(ten: str, mau, bien: str, bo: dict | None) -> str:
    """Hình của một bối cảnh theo bộ của video. Dải màu để trong V.DEF."""
    if not bo or "so" not in bo:
        V.BO = {}
        return V.NEN[ten][0](mau, bien)
    so = bo["so"]
    R_ = random.Random(f"{so}{ten.removesuffix('_sang')}")   # phòng ngủ đêm và sáng là một phòng
    V.BO = {"so": so % 1000 + 1, "tuong": R_.randrange(6)}
    try:
        if ten in V.TRONG_NHA or ten == "cho":
            mau = R_.choice(TUONG_DEM if ten.startswith("phong_ngu") else TUONG)
        s = V.NEN[ten][0](mau, bien)
    finally:
        V.BO = {}
    d = bang_mau(so)
    if mau:   # màu người viết đã chọn cho thế giới nhỏ thì giữ
        d = {k: v for k, v in d.items() if "#" + k not in mau}
    if d:
        mau_ = re.compile("#(" + "|".join(d) + r")\b")
        s = mau_.sub(lambda q: d[q[1]], s)
        for k in V.DEF:
            V.DEF[k] = mau_.sub(lambda q: d[q[1]], V.DEF[k])
    if ten in ("phong_khach", "phong_ngu", "phong_ngu_sang", "bep", "phong_tam", "van_phong", "gym", "bien", "cong_vien", "san_thuong") and R_.random() < .5:   # những nơi không có chữ thì lật trái phải được
        s = f'<g transform="translate(1080 0) scale(-1 1)">{s}</g>'
    return s


# --- nhớ và chọn -----------------------------------------------------------------------------

def _gan(cu: list, khoa: str, n: int) -> list:
    return [x for q in cu[-n:] for x in (q.get(khoa) if isinstance(q.get(khoa), list) else [q.get(khoa)]) if x]


# --- nơi được gọi tên trong lời ---------------------------------------------------------------

NOI = [(re.compile(rf"(?<!\w)(?:{a})(?!\w)"), n) for a, n in (
    ("xe khách|xe giường nằm|xe đò|cabin|trên xe|lên xe|trong xe|đi xe đêm|chuyến xe|xe đường dài|bác tài|ghế xe", "xe_khach"), ("bãi biển|đi biển|ra biển|tắm biển|bờ biển", "bien"), ("công viên|chạy bộ|dắt chó", "cong_vien"),
    ("cây xăng|đổ xăng|trạm xăng", "cay_xang"), ("phòng trọ|nhà trọ|dãy trọ|xóm trọ|khu trọ", "day_tro"), ("chợ nổi|miền tây|trên ghe|đi ghe", "cho_noi"), ("dưới quê|về quê|ở quê|nhà quê|ngoài vườn|trước sân|ngoài sân", "san_que"),
    ("siêu thị|đi chợ", "sieu_thi"), ("quán cà phê|đi cà phê|quán nước|quán trà", "ca_phe"), ("phòng tập|phòng gym|tập gym|đi gym|nâng tạ", "gym"),
    ("lớp học|đi học|tới lớp|đến lớp|cô giáo|thầy giáo|trên lớp|tới trường|đến trường", "lop_hoc"), ("văn phòng|công ty|đi họp|cuộc họp|phòng họp|sếp|đồng nghiệp|công sở|đi làm", "van_phong"),
    ("nhà bếp|vào bếp|trong bếp|gian bếp|nấu ăn|nấu cơm|rửa bát|rửa chén|cái chảo|cái nồi|bếp ga|nồi cơm", "bep"), ("phòng tắm|nhà tắm|đi tắm|tắm xong|gội đầu|đánh răng|rửa mặt|soi gương|bồn cầu|nhà vệ sinh|toa lét", "phong_tam"),
    ("sáng ra|thức dậy|tỉnh dậy|ngủ dậy|sáng dậy|tủ đồ|tủ quần áo", "phong_ngu_sang"), ("phòng ngủ|trên giường|đi ngủ|nửa đêm|ba giờ sáng", "phong_ngu"), ("phòng khách|sofa|xem phim|ti vi|tivi", "phong_khach"),
    ("trạm xe|bến xe|chờ xe|đón xe", "tram_xe"), ("sân thượng|phơi đồ|phơi quần áo|dây phơi", "san_thuong"), ("ra tiệm|tới tiệm|tiệm sửa|thợ sửa|ngoài tiệm|chủ tiệm|cửa hàng", "cua_hang"), ("về nhà|ở nhà|tới nhà|đầy nhà", "phong_khach"), ("ngoài đường|ra đường|kẹt xe|vỉa hè|xuống phố|ngoài phố", "pho"), ("ngã tư|ngã ba|đèn đỏ|đèn xanh|cột đèn", "nga_tu"))]


def noi_trong(cau: str) -> str:
    """Nơi mà câu này gọi tên, trống nếu không có."""
    c = cau.lower()
    return next((n for mau, n in NOI if mau.search(c)), "")


def goc_chuyen(loi: list) -> str:
    """Nơi xảy ra cả câu chuyện: nơi được gọi tên sớm nhất trong nửa đầu, hoặc nhiều lần nhất."""
    dem: dict = {}
    for i, c in enumerate(loi):
        if n := noi_trong(c):
            dem[n] = dem.get(n, 0) + (3 if i < 3 else 1)
    return max(dem, key=lambda k: dem[k]) if dem else ""


def goc_nhin(n: str, i: int, toi: bool = True) -> str:
    """Trong xe thì đổi góc nhìn theo cảnh, và chọn ngày hay đêm."""
    return ("xe_khach", "ghe_xe")[i % 2] + ("" if toi else "_ngay") if n in XE else n


def bo_moi(cu: list, R_=random) -> dict:
    """Bộ của video mới: nơi ở và nơi kết khác các video gần đây."""
    def boc(ds, khoa, n):
        gan = _gan(cu, khoa, n)
        return R_.choice([k for k in ds if k not in gan] or list(ds))
    nha = boc(CHUNG, "doi_thuong", 2)
    gan = {(bang_mau(q["so"]).get(HO[0][0]), bang_mau(q["so"]).get(HO[1][0])) for q in cu[-3:] if isinstance(q.get("so"), int)}
    so = R_.randrange(1, 10 ** 6)
    for _ in range(20):   # đồ đạc không trùng màu với ba video vừa rồi
        m = bang_mau(so)
        if (m.get(HO[0][0]), m.get(HO[1][0])) not in gan:
            break
        so = R_.randrange(1, 10 ** 6)
    ket = [k for k in KET if k != nha and k not in _gan(cu, "ket", 3)] or ["cho"]
    return {"so": so, "nha": nha, "ket": R_.choice(ket)}


def dan_ai(cu: list, bo: dict) -> str:
    """Lời dặn AI chọn nơi chốn khác các video gần đây."""
    ten = lambda ds: ", ".join(dict.fromkeys(ds))   # noqa: E731
    tg, dt = _gan(cu, "the_gioi", 3), _gan(cu, "doi_thuong", 2)
    if bo.get("goc"):
        s = f'\nCâu chuyện này xảy ra ở "{bo["goc"]}": mọi cảnh đời thường trước phần kết ở đúng nơi đó, trừ câu gọi tên nơi khác. Cho người ở đó làm việc khác nhau, đừng đứng yên.'
    else:
        s = f'\nMỗi video phải ở những nơi khác nhau. Nếu lời kể không nói rõ nơi nào thì nơi đời thường lần này là "{bo["nha"]}".'
    if dt:
        s += f" Vừa dùng ở video trước, tránh nếu lời kể không bắt buộc: {ten(dt)}."
    if tg:
        s += f' Thế giới nhỏ vừa dùng, lần này chọn cái khác: {ten(tg)}. Còn: {ten(k for k in THE_GIOI if k not in tg)}.'
    return s


def trung(kich: dict, cu: list) -> list:
    """Thế giới nhỏ vừa dùng ở hai video trước mà AI lại chọn."""
    gan = _gan(cu, "the_gioi", 2)
    return sorted({c["nen"] for c in kich["canh"] if c and c.get("bien") and c.get("nen") in gan})


def ap(kich: dict, cu: list, loi: list, mau: list, R_=random):
    """Đổi những nơi AI vẫn chọn lặp: phòng chung chung thì sang nơi của bộ này, thế giới nhỏ thì đổi màu. loi: lời của từng cảnh."""
    bo, canh = kich["bo"], kich["canh"]
    gan = _gan(cu, "doi_thuong", 2)
    noi = {"phong_khach": "phòng khách|sofa|ti vi|tivi", "van_phong": "văn phòng|công ty|sếp|đi làm|học bài|bàn làm việc|máy tính", "ca_phe": "cà phê|quán", "cong_vien": "công viên", "san_thuong": "sân thượng|phơi", "tram_xe": "xe buýt|chờ xe"}
    ca = " ".join(loi).lower()
    if bo["nha"] in gan:
        gan = [k for k in gan if k != bo["nha"]]
    for c in canh:
        if c.get("nen") in gan and c["nen"] in noi and not re.search(noi[c["nen"]], ca):
            c["nen"], c["bien"], c["mau"] = bo["nha"], "", ""
    da = [q for x in cu[-3:] for q in x.get("mau_tg") or []]
    for n in {c["nen"] for c in canh if c.get("nen") in DOI_MAU}:
        m = next((c["mau"] for c in canh if c.get("nen") == n and c.get("mau")), "")
        if f"{n}|{m}" in da:
            moi = R_.choice([k for k in mau if k != m and f"{n}|{k}" not in da] or mau)
            for c in canh:
                if c.get("nen") == n:
                    c["mau"] = moi


def ghi_nho(kich: dict) -> dict:
    """Những nơi video này đã dùng, để các video sau tránh."""
    canh = [c for c in kich["canh"] if c["man"] not in ("khoe", "thanh_phan", "so_sanh", "gio_hang", "nam_ngu")]
    tg = [c for c in canh if c.get("bien") or c["nen"] in ("hang", "rung")]
    return {"so": kich["bo"]["so"], "ket": kich["bo"]["ket"], "doi_thuong": sorted({c["nen"] for c in canh if c not in tg}), "the_gioi": sorted({c["nen"] for c in tg}),
            "mau_tg": sorted({f'{c["nen"]}|{c.get("mau") or ""}' for c in tg if c["nen"] in DOI_MAU}), "ten": next((c["bien"] for c in tg if c.get("bien")), "")}


V.TRUOC.update({"ghe_xe": _truoc_xe, "ghe_xe_ngay": _truoc_xe})
V.SAU.update({"ghe_xe": _den_duong})
