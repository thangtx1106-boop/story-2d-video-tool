"""Bộ cảnh có sẵn cho hai kiểu người que: nơi chốn, tư thế có cử động, đồ vật cận cảnh. Vẽ bằng code nên không tốn tiền ảnh.

Mỗi hình viết một lần, B1 (giấy trắng, tô nhạt) và B4 (đêm, viền dày) chỉ khác bảng màu và nét.
"""
import math
import random
import re

import skia

import stickman as sm
from stickman import (FACES, H, INK, RED, SIT, STAND, W, Figure, Pen, clamp, font, gradient, lerp, paint, pop, pose, radial,
                      ramp, smooth, static_layer, text, text_width, track, walk)

GROUND = 1400
CORAL = 0xFFFF5A47
BLACK = 0xFF15131A
#          B1          B4
COLORS = {
    "white": (0xFFFFFFFF, 0xFFE7E4F0), "paper": (0xFFFFF8DC, 0xFFF3E9C9), "wood": (0xFFF1DDBB, 0xFF8A5A3E),
    "wood2": (0xFFFAEFD9, 0xFFA66F4C), "metal": (0xFFE4E8EC, 0xFF7484AE), "gray": (0xFFF1F3F5, 0xFF55628F),
    "glass": (0xFFE3F3FB, 0xFF2C4684), "leaf": (0xFFBFE6C5, 0xFF2F6B55), "cloth": (0xFFCFE7F5, 0xFF3F8C93),
    "red": (0xFFF3897B, 0xFFA8384B), "yellow": (0xFFFFDD7D, 0xFFE5AE45), "dark": (0xFF3A3E47, 0xFF23202C),
    "lamp": (0xFFFFF0B8, 0xFFFFE9A8), "green": (0xFF9BD6A5, 0xFF3FA76A), "skin": (0xFFFFFFFF, 0xFFF7F5EF),
    "blue": (0xFF9CCBEA, 0xFF3E6FB5), "sky": (0xFFE3F3FB, 0xFF162046),
}


class Kit:
    """Bút vẽ kèm bảng màu của một phong cách."""

    def __init__(self, c, style, t=0.0, width=None):
        self.c, self.style, self.t = c, style, t
        self.i = 0 if style == "b1" else 1
        self.ink = INK if style == "b1" else BLACK
        self.n = Pen(c, t, 1.5 if style == "b1" else 0.0, width=width or (6.5 if style == "b1" else 8.5), col=self.ink)
        self.face = "hand" if style == "b1" else "round"

    def col(self, role):
        return COLORS[role][self.i] if isinstance(role, str) else role

    def box(self, x, y, w, h, role="white", r=0, width=None):
        self.n.rect(x, y, w, h, self.col(role), r, width)

    def poly(self, pts, role="white", width=None):
        self.n.poly(pts, self.col(role), width)

    def oval(self, x, y, rx, ry, role="white", width=None):
        self.n.oval(x, y, rx, ry, self.col(role), width)

    def line(self, *pts, width=None):
        self.n.line(*pts, width=width)

    def curve(self, a, m, b, width=None):
        self.n.curve(a, m, b, width=width)

    def text(self, s, x, y, size, col=None, max_w=None, **kw):
        if max_w:
            size = min(size, size * max_w / max(1, text_width(s, self.face, size)))
        text(self.c, s, x, y, size, self.face, col or self.ink, bold=size * .025 if self.style == "b1" else 0, **kw)

    def lines(self, s, x, y, size, max_w, max_lines=3, col=None, gap=1.12):
        """Chữ nhiều dòng, căn giữa quanh y."""
        while True:
            rows, cur = [], ""
            for w in s.split():
                if cur and text_width(cur + " " + w, self.face, size) > max_w:
                    rows.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            rows.append(cur)
            if (len(rows) <= max_lines and max(text_width(r, self.face, size) for r in rows) <= max_w) or size < 26:
                break
            size *= .92
        y0 = y - (len(rows) - 1) * size * gap / 2 + size * .33
        for i, r in enumerate(rows):
            self.text(r, x, y0 + i * size * gap, size, col)


# --------------------------------------------------------------------------- nơi chốn

def window(k, x, y, w, h):
    k.box(x, y, w, h, "glass")
    if k.i:
        k.c.save()
        k.c.clipRect(skia.Rect.MakeXYWH(x + 4, y + 4, w - 8, h - 8))
        k.c.drawCircle(x + w * .7, y + h * .28, w * .3, paint(0xFFFFF1C2, a=.18, blur=16))
        k.c.drawCircle(x + w * .7, y + h * .28, w * .13, paint(0xFFFFF1C2))
        rng, bx = random.Random(int(x + y)), x
        while bx < x + w:
            bw, bh = w * rng.uniform(.14, .24), h * rng.uniform(.2, .5)
            k.c.drawRect(skia.Rect.MakeXYWH(bx, y + h - bh, bw, bh), paint(0xFF0E1430))
            for wy in range(int(y + h - bh + 12), int(y + h - 8), 24):
                if rng.random() < .6:
                    k.c.drawRect(skia.Rect.MakeXYWH(bx + bw * rng.uniform(.15, .6), wy, 9, 11), paint(0xFFFFC95E, a=.85))
            bx += bw + 3
        k.c.restore()
    k.line((x + w / 2, y), (x + w / 2, y + h))
    k.line((x, y + h * .5), (x + w, y + h * .5))


def shelf(k, x, y, w, rows=3, h=130, goods=False):
    rng = random.Random(int(x) + rows)
    k.box(x, y, w, rows * h + 14, "wood2")
    for r in range(rows):
        yy = y + (r + 1) * h
        cx = x + 16
        while cx < x + w - 40:
            bw = rng.randint(22, 48) if not goods else rng.randint(44, 66)
            if cx + bw > x + w - 12:
                break
            bh = rng.randint(int(h * .45), int(h * .75))
            k.box(cx, yy - bh, bw, bh, rng.choice(["red", "yellow", "blue", "green", "white"]), r=8 if goods else 0, width=5)
            cx += bw + (12 if goods else 3)
        k.line((x, yy), (x + w, yy))


def plant(k, x, y, s=1.0):
    for a in (-55, -25, 5, 32, 60):
        r = math.radians(a)
        tip = (x + 120 * s * math.sin(r), y - 80 * s - 130 * s * math.cos(r))
        k.poly([(x - 8 * s, y - 70 * s), (tip[0] - 26 * s, (tip[1] + y - 80 * s) / 2), tip, (tip[0] * .5 + x * .5 + 24 * s, (tip[1] + y - 60 * s) / 2)], "leaf", 5)
    k.poly([(x - 48 * s, y - 80 * s), (x + 48 * s, y - 80 * s), (x + 36 * s, y), (x - 36 * s, y)], "red")


def tree(k, x, y, s=1.0):
    k.poly([(x - 20 * s, y), (x - 14 * s, y - 300 * s), (x + 14 * s, y - 300 * s), (x + 22 * s, y)], "wood")
    for dx, dy, r in ((-70, -340, 90), (70, -350, 90), (0, -440, 105)):
        k.oval(x + dx * s, y + dy * s, r * s, r * .9 * s, "leaf")


def house(k, x, y, w, h):
    k.box(x, y - h, w, h, "paper")
    k.poly([(x - 30, y - h), (x + w / 2, y - h - w * .42), (x + w + 30, y - h)], "red")
    k.box(x + w * .38, y - h * .6, w * .24, h * .6, "wood")
    for q in (.1, .7):
        k.box(x + w * q, y - h * .68, w * .2, h * .26, "lamp")


def door_at(k, x, y, w, h, open_=0.0, jig=0.0):
    k.box(x - 18, y - 18, w + 36, h + 18, "wood2")
    k.box(x, y, w, h, "wood")
    for yy, hh in ((.07, .36), (.53, .38)):
        k.box(x + w * .14, y + h * yy, w * .72, h * hh, "wood2", width=5)
    k.c.save()
    k.c.translate(x + w * .87, y + h * .49)
    k.c.rotate(jig)
    k.oval(0, 0, w * .055, w * .055, "yellow", 5)
    k.line((0, 0), (-w * .13, 0), width=11)
    k.c.restore()


def bed(k, x, y, s):
    k.box(x - 4.5 * s, y - 3.2 * s, .45 * s, 3.2 * s, "wood", r=10)
    k.box(x - 4.2 * s, y - 1.25 * s, 8.7 * s, .8 * s, "wood")
    for q in (-3.9, 4.0):
        k.box(x + q * s, y - .45 * s, .28 * s, .45 * s, "wood")
    k.box(x - 4.2 * s, y - 1.75 * s, 8.7 * s, .6 * s, "white", r=18)
    k.box(x - 4.1 * s, y - 2.2 * s, 2.1 * s, .75 * s, "white", r=30)


def _office(k):
    window(k, 90, 640, 300, 300)
    shelf(k, 760, 860, 250, 4, 130)
    k.box(500, 700, 170, 120, "paper", width=5)
    k.line((520, 740), (650, 740), width=4)
    k.line((520, 775), (620, 775), width=4)


def _storage(k):
    for x in (30, 400, 770):
        shelf(k, x, 640, 280, 5, 148, goods=True)
    k.line((540, 380), (540, 520), width=7)
    k.oval(540, 545, 34, 34, "yellow")


def _meeting(k):
    k.box(230, 620, 620, 360, "white", r=10)
    k.line((290, 920), (400, 830), (520, 870), (660, 720), (780, 690), width=9)
    k.line((290, 680), (290, 930), (800, 930), width=5)
    plant(k, 950, GROUND, 1.0)


def _home(k):
    window(k, 720, 640, 270, 290)
    k.box(150, 700, 220, 160, "yellow", width=6)
    k.box(172, 722, 176, 116, "blue", width=5)
    k.box(80, 1190, 470, 130, "cloth", r=40)
    k.box(60, 1060, 520, 170, "cloth", r=50)
    k.box(50, 1150, 90, 210, "cloth", r=34)
    k.box(500, 1150, 90, 210, "cloth", r=34)
    k.line((900, GROUND), (900, 1010))
    k.poly([(830, 1010), (865, 900), (935, 900), (970, 1010)], "lamp")


def _bedroom(k):
    window(k, 640, 640, 300, 310)
    for sg, x in ((1, 610), (-1, 970)):
        k.poly([(x - sg * 20, 610), (x + sg * 70, 610), (x + sg * 30, 860), (x + sg * 45, 1050), (x - sg * 20, 1050)], "red")
    k.box(110, 760, 170, 200, "yellow", width=6)
    k.oval(195, 850, 42, 42, "white", 5)
    k.box(840, 1230, 170, 170, "wood")
    k.box(820, 1205, 210, 30, "wood2")
    k.poly([(880, 1140), (900, 1070), (960, 1070), (980, 1140)], "lamp")
    k.line((930, 1140), (930, 1205))


def _kitchen(k):
    k.box(70, 620, 420, 200, "wood2")
    k.line((280, 620), (280, 820))
    for x in (255, 305):
        k.oval(x, 740, 7, 7, "dark", 3)
    k.box(60, 1130, 660, 270, "wood2")
    k.box(40, 1100, 700, 36, "metal")
    for x in (225, 390, 555):
        k.line((x, 1140), (x, 1396), width=5)
    k.box(500, 1040, 150, 60, "metal", r=10)
    k.box(790, 760, 220, 640, "metal", r=22)
    k.line((790, 1000), (1010, 1000))
    k.line((820, 900), (820, 970), width=10)
    k.line((820, 1040), (820, 1160), width=10)


def _restaurant(k):
    for x in (200, 540, 880):
        k.line((x, 560), (x, 640), width=5)
        k.poly([(x - 60, 700), (x - 30, 640), (x + 30, 640), (x + 60, 700)], "red")
    k.box(110, 800, 330, 200, "dark", r=8)
    k.lines("MENU", 275, 850, 60, 260, col=0xFFFFFFFF)
    k.line((150, 905), (400, 905), width=4)
    window(k, 640, 770, 320, 280)


def _street(k):
    rng, x = random.Random(5), -20
    while x < W:
        w, h = rng.randint(170, 250), rng.randint(480, 820)
        k.box(x, 1290 - h, w, h, "gray")
        for wy in range(1290 - h + 40, 1230, 90):
            for wx in range(int(x) + 26, int(x + w) - 50, 66):
                k.box(wx, wy, 36, 48, "lamp" if rng.random() < .5 else "glass", width=4)
        x += w
    k.box(-20, 1290, W + 40, 34, "metal")
    k.line((930, 1300), (930, 760), (840, 740), width=14)
    k.oval(830, 748, 40, 20, "lamp")
    if k.i:
        k.c.drawPath(skia.Path().moveTo(800, 760).lineTo(860, 760).lineTo(980, 1420).lineTo(680, 1420).close(), paint(0xFFFFE9A8, a=.16))


def _park(k):
    tree(k, 170, 1330, 1.35)
    tree(k, 930, 1330, 1.15)
    k.box(400, 1190, 330, 26, "wood")
    k.box(400, 1110, 330, 44, "wood")
    for x in (430, 700):
        k.line((x, 1110), (x, 1340))


def _shop(k):
    shelf(k, 50, 700, 330, 4, 150, True)
    shelf(k, 700, 700, 330, 4, 150, True)
    k.poly([(420, 640), (660, 640), (690, 730), (390, 730)], "red")
    k.text("SHOP", 540, 712, 62, 0xFFFFFFFF)


def _school(k):
    k.box(140, 630, 800, 400, "green" if not k.i else "leaf", r=6)
    k.box(120, 1030, 840, 26, "wood")
    if k.i == 0:
        k.text("A B C", 330, 780, 90, 0xFFFFFFFF)
        k.text("1 + 1 = 2", 640, 920, 90, 0xFFFFFFFF)
    else:
        k.text("A B C", 330, 780, 90, 0xFFCFE6DA)
    for x in (60, 830):
        k.box(x, 1200, 200, 30, "wood2")
        k.line((x + 20, 1230), (x + 20, GROUND))
        k.line((x + 180, 1230), (x + 180, GROUND))


def _hospital(k):
    k.box(110, 640, 260, 170, "white", r=16)
    k.box(218, 670, 44, 110, "red", width=0.01)
    k.box(185, 703, 110, 44, "red", width=0.01)
    window(k, 700, 650, 270, 290)
    k.line((160, GROUND), (160, 930), (230, 930))
    k.box(205, 940, 60, 110, "blue", r=18)
    k.curve((235, 1050), (240, 1200), (330, 1230), 4)
    k.box(640, 1190, 380, 40, "white", r=10)
    k.line((660, 1230), (660, 1390))
    k.line((1000, 1230), (1000, 1390))


def _corridor(k):
    k.poly([(0, 440), (330, 660), (330, 1210), (0, GROUND + 60)], "gray")
    k.poly([(W, 440), (750, 660), (750, 1210), (W, GROUND + 60)], "gray")
    k.box(330, 660, 420, 550, "white" if not k.i else "gray")
    door_at(k, 455, 790, 170, 420)
    for sg in (-1, 1):
        x, q = 540 + sg * 410, 540 + sg * 290
        k.poly([(x, 760), (q, 800), (q, 1240), (x, GROUND - 40)], "wood")
    k.line((330, 1210), (750, 1210))


def _elevator(k):
    k.box(230, 620, 620, 780, "metal")
    k.box(270, 700, 270, 700, "gray")
    k.box(540, 700, 270, 700, "gray")
    k.box(440, 636, 200, 50, "dark", r=8)
    k.text("14", 540, 677, 44, CORAL)
    k.box(900, 960, 70, 130, "white", r=12)
    k.oval(935, 1000, 16, 16, "lamp", 4)
    k.oval(935, 1050, 16, 16, "white", 4)


def _factory(k):
    for x in (60, 390, 720):
        k.poly([(x, 760), (x, 640), (x + 300, 760)], "glass")
    for x in (70, 420, 770):
        k.box(x, 1190, 260, 28, "wood")
        k.line((x + 18, 1218), (x + 18, GROUND))
        k.line((x + 242, 1218), (x + 242, GROUND))
        k.poly([(x + 60, 1190), (x + 60, 1150), (x + 150, 1150), (x + 150, 1100), (x + 60, 1100), (x + 60, 1070), (x + 200, 1070), (x + 200, 1190)], "metal")
        k.line((x + 78, 1105), (x + 78, 1175), width=5)
        k.poly([(x + 20, 1188), (x + 60, 1172), (x + 140, 1188)], "red", 4)


def _village(k):
    for x, h in ((160, 150), (520, 220), (860, 170)):
        k.c.drawArc(skia.Rect.MakeLTRB(x - 330, 1335 - h, x + 330, 1335 + h), 180, 180, False, paint(COLORS["leaf"][k.i], a=.55))
    house(k, 90, 1330, 340, 300)
    tree(k, 880, 1330, 1.4)
    k.c.drawRect(skia.Rect.MakeLTRB(0, 1330, W, GROUND), paint(COLORS["leaf"][k.i]))
    for x in range(20, W, 95):
        k.curve((x, 1385), (x + 8, 1350), (x + 22, 1345), 4)


def _forest(k):
    rng = random.Random(8)
    for x in (30, 230, 760, 1010):
        w = rng.randint(50, 80)
        k.poly([(x - w, GROUND), (x - w * .5, 1000), (x - w * .55, 480), (x + w * .5, 480), (x + w * .45, 1000), (x + w * .9, GROUND)], "wood")
        for q in (650, 830):
            d = -1 if x in (30, 760) else 1
            k.curve((x + d * w * .4, q), (x + d * 90, q - 30), (x + d * 150, q - 110), 14)
    for x in range(60, W, 210):
        k.poly([(x - 60, GROUND), (x - 45, 1330), (x - 10, 1360), (x + 10, 1310), (x + 35, 1350), (x + 65, GROUND)], "leaf", 5)


def _rooftop(k):
    rng = random.Random(2)
    for x in range(-20, W, 190):
        h = rng.randint(120, 420)
        k.box(x, 1240 - h, 170, h, "gray", width=5)
        for wy in range(1240 - h + 26, 1210, 60):
            for wx in (x + 24, x + 74, x + 124):
                if rng.random() < .6:
                    k.box(wx, wy, 22, 28, "lamp", width=3)
    k.box(-20, 1240, W + 40, 160, "gray")
    k.line((0, 1130), (W, 1130), width=10)
    for x in range(40, W, 125):
        k.line((x, 1130), (x, 1240))


def _car(k):
    k.box(60, 640, 960, 460, "glass", r=70)
    k.poly([(480, 640), (600, 640), (585, 700), (495, 700)], "dark")


def car_front(k):
    """Đầu xe che nửa dưới người ngồi trong xe."""
    k.box(-20, 1120, W + 40, GROUND - 1110, "dark", r=30)
    k.box(620, 1170, 260, 110, "metal", r=14)
    k.n.oval(300, 1180, 150, 120, None, 26)
    k.line((160, 1180), (440, 1180), width=16)


def _bathroom(k):
    for y in range(640, 1400, 95):
        k.line((0, y), (W, y), width=2.5)
    for x in range(40, W, 95):
        k.line((x, 640), (x, 1400), width=2.5)
    k.box(620, 660, 300, 360, "glass", r=150)
    k.box(600, 1150, 340, 60, "white", r=26)
    k.poly([(720, 1210), (820, 1210), (800, GROUND), (740, GROUND)], "white")
    k.line((770, 1150), (770, 1090), (730, 1090), width=12)


def _police(k):
    k.box(200, 640, 680, 130, "blue", r=12)
    k.text("CÔNG AN", 540, 732, 90, 0xFFFFFFFF)
    window(k, 90, 860, 230, 240)
    shelf(k, 790, 880, 220, 3, 130)
    k.poly([(500, 850), (580, 850), (590, 930), (540, 975), (490, 930)], "yellow")


PLACES = {
    "none": (None, "nền trống"), "office": (_office, "văn phòng"), "meeting": (_meeting, "phòng họp"),
    "home": (_home, "phòng khách"), "bedroom": (_bedroom, "phòng ngủ"), "kitchen": (_kitchen, "bếp"),
    "restaurant": (_restaurant, "quán ăn, quán cà phê"), "street": (_street, "đường phố"), "park": (_park, "công viên"),
    "shop": (_shop, "cửa hàng, siêu thị"), "school": (_school, "lớp học"), "hospital": (_hospital, "bệnh viện"),
    "corridor": (_corridor, "hành lang"), "storage": (_storage, "nhà kho, phòng lưu trữ hồ sơ"), "elevator": (_elevator, "thang máy"), "factory": (_factory, "xưởng may, nhà máy"),
    "village": (_village, "làng quê"), "forest": (_forest, "rừng"), "rooftop": (_rooftop, "sân thượng"),
    "car": (_car, "trong xe"), "bathroom": (_bathroom, "phòng tắm"), "police": (_police, "đồn công an"),
}
PLACE_WORDS = {  # AI viết khác mã thì dò theo chữ
    "bedroom": ("bed", "ngủ"), "meeting": ("meeting", "conference", "họp"), "restaurant": ("restaurant", "cafe", "coffee", "quán"),
    "hospital": ("hospital", "clinic", "viện"), "storage": ("storage", "warehouse", "archive", "basement", "kho", "lưu trữ"), "corridor": ("corridor", "hallway", "hall", "stair", "hành lang"),
    "elevator": ("elevator", "lift", "thang máy"), "factory": ("factory", "workshop", "warehouse", "xưởng", "máy may"),
    "office": ("office", "desk", "văn phòng"), "kitchen": ("kitchen", "bếp"), "bathroom": ("bath", "toilet", "tắm"),
    "school": ("school", "class", "trường", "lớp"), "shop": ("shop", "store", "market", "bank", "cửa hàng", "siêu thị", "chợ"),
    "police": ("police", "court", "công an"), "forest": ("forest", "wood", "rừng"), "village": ("village", "field", "farm", "quê", "làng"),
    "rooftop": ("roof", "balcony", "sân thượng"), "car": ("car", "bus", "taxi", "xe"), "park": ("park", "garden", "công viên", "vườn"),
    "street": ("street", "road", "alley", "city", "đường", "phố", "hẻm", "outside"),
    "home": ("home", "house", "living", "apartment", "room", "nhà", "phòng"),
}
B4_SKY = {"street": (0xFF141B3E, 0xFF5A4B86), "park": (0xFF141B3E, 0xFF3D5A80), "village": (0xFF141B3E, 0xFF5A4B86),
          "forest": (0xFF0D1B2A, 0xFF2D5560), "rooftop": (0xFF141B3E, 0xFF6A4E86), "hospital": (0xFF1F4456, 0xFF4F8C97),
          "kitchen": (0xFF3A2F58, 0xFF6E5A8C), "restaurant": (0xFF45284A, 0xFF8A5468), "factory": (0xFF2C3347, 0xFF5E6A85),
          "bathroom": (0xFF24505A, 0xFF5E9AA0)}
OUTDOOR = {"street", "park", "village", "forest", "rooftop"}


def draw_place(c, style, place, cache):
    fn = PLACES.get(place, PLACES["none"])[0]

    def draw(cv):
        k = Kit(cv, style, 0.0)
        if style == "b1":
            sm.paper(cv, cache)
            if fn:
                cv.saveLayerAlpha(None, 150)  # bối cảnh nhạt hơn nhân vật
                fn(k)
                cv.restore()
            k.line((40, GROUND + 6), (W - 40, GROUND + 4))
            return
        a, b = B4_SKY.get(place, (0xFF232B52, 0xFF4D5B98))
        cv.drawRect(skia.Rect.MakeWH(W, H), gradient(0, 0, 0, GROUND, [a, b]))
        if place in OUTDOOR:
            rng = random.Random(1)
            for _ in range(60):
                cv.drawCircle(rng.uniform(0, W), rng.uniform(0, 800), rng.uniform(1, 3.2), paint(0xFFFFFFFF, a=.7))
            cv.drawCircle(820, 420, 150, paint(0xFFFFF1C2, a=.15, blur=30))
            cv.drawCircle(820, 420, 66, paint(0xFFFFF1C2))
        elif place not in ("none", "bathroom"):
            for x in range(0, W, 120):
                cv.drawRect(skia.Rect.MakeXYWH(x, 0, 56, GROUND), paint(0xFFFFFFFF, a=.035))
        if fn:
            fn(k)
        floor = [0xFF3B3F57, 0xFF1D1F33] if place in OUTDOOR else [0xFF5B4256, 0xFF2A1F33]
        cv.drawRect(skia.Rect.MakeLTRB(0, GROUND, W, H), gradient(0, GROUND, 0, H, floor))
        cv.drawLine(0, GROUND, W, GROUND, paint(BLACK, 8))
        for i, y in enumerate((1480, 1590, 1730)):
            cv.drawLine(0, y, W, y, paint(0xFF000000, 5, .22))
    c.drawImage(static_layer(cache, ("place", style, place), draw), 0, 0)


# --------------------------------------------------------------------------- tư thế (viết cho người quay mặt sang phải)

def hang(t):
    return dict(lhx=-.55, lhy=2.35 + .03 * math.sin(t * 2), rhx=.6, rhy=2.35 + .03 * math.sin(t * 2 + 1), le=1, re=-1)


def gesture(t, p, k=1.0):
    """Tay khua theo lời nói."""
    a = math.sin(t * 5.3)
    b = math.sin(t * 4.1 + 1)
    p.update(rhx=lerp(p["rhx"], 1.35 + .25 * a, k), rhy=lerp(p["rhy"], .55 - .45 * abs(a), k), re=1,
             lhx=lerp(p["lhx"], .35 + .3 * b, k), lhy=lerp(p["lhy"], 1.25 - .25 * b, k), le=1)
    return p


def p_stand(t, S):
    p = pose(STAND, dir=.45, **hang(t))
    return gesture(t, p, min(1, t * 5)) if S.talking else p


def p_talk(t, S):
    return gesture(t, pose(STAND, dir=.55, **hang(t)), min(1, t * 5))


def p_think(t, S):
    return pose(STAND, dir=.4, look=.6, tilt=8 + 2 * math.sin(t * 2), lhx=.75, lhy=1.25, le=1, rhx=.5, rhy=-.35 + .05 * math.sin(t * 9), re=1)


def p_point(t, S):
    k = ramp(t, max(0, S.cue - .15), .18)
    return pose(STAND, dir=.8, look=.6, lean=8 * k, lhx=-.5, lhy=2.2, le=1, rhx=lerp(.6, 2.45, k), rhy=lerp(1.6, .1 + .08 * math.sin(t * 16), k), re=1)


def p_confused(t, S):
    k = pop(t, .1)
    b = .12 * math.sin(t * 6)
    return pose(STAND, dir=0, tilt=9 * math.sin(t * 2.2), lhx=-1.5 * k, lhy=.55 + b, le=-1, rhx=1.5 * k, rhy=.55 + b, re=1)


def p_cheer(t, S):
    j = abs(math.sin(t * 7))
    return pose(STAND, dir=.1, hy=-3.0 - .45 * j, lfy=-.35 * j, rfy=-.35 * j, lhx=-1.2, lhy=-1.75 - .3 * j, le=-1, rhx=1.2, rhy=-1.75 - .3 * j, re=1)


def p_cry(t, S):
    b = .06 * math.sin(t * 17)
    return pose(STAND, dir=.15, lean=9, tilt=12, hy=-3.0 + b, lhx=-.35, lhy=-.55 + b, le=-1, rhx=.85, rhy=-.5 + b, re=1, tears=1, look=0)


def p_scared(t, S):
    b = .03 * math.sin(t * 43)
    return pose(STAND, dir=.3, x=b, hy=-2.75, lean=-8, lhx=-.95, lhy=-.6, le=-1, rhx=1.0, rhy=-.6, re=1, sweat=1, look=.6)


def p_angry(t, S):
    st = max(0, math.sin(t * 8))
    return pose(STAND, dir=.6, lean=10, lhx=-.75, lhy=1.3 + .15 * math.sin(t * 22), le=1, rhx=1.5, rhy=.2 - .4 * abs(math.sin(t * 8)), re=1, rfy=-.35 * st)


def p_wave(t, S):
    return pose(STAND, dir=.4, lhx=-.5, lhy=2.3, le=1, rhx=1.35 + .32 * math.sin(t * 13), rhy=-1.45, re=1)


def _travel(t, S, speed, start, stop, base, stride=.95, lift=.42):
    d = min(speed * t, stop - start)
    p = pose(base, x=start + d)
    moving = start + d < stop - 1e-6
    sw = math.sin(math.pi * d / stride)
    if moving:
        p.update(lhx=.85 * sw, lhy=1.95 - .2 * abs(sw), le=1, rhx=-.85 * sw, rhy=1.95 - .2 * abs(sw), re=1)
        return walk(p, d, stride, lift)
    return p


def p_walk(t, S):
    return _travel(t, S, 3.0, -3.4, 3.0 * (S.dur - .25) - 3.4 if S.dur < 1.6 else .4, pose(STAND, dir=.85, lean=3, **hang(t)))


def p_leave(t, S):
    return _travel(t, S, 3.4, 0, 99, pose(STAND, dir=.9, lean=4, **hang(t)))


def p_run(t, S):
    d = 7.0 * t
    p = pose(STAND, dir=.9, lean=15, x=-5 + (d % 14))
    sw = math.sin(math.pi * d / 1.6)
    p.update(lhx=.4 + 1.0 * sw, lhy=1.1 - .3 * sw, le=1, rhx=.4 - 1.0 * sw, rhy=1.1 + .3 * sw, re=1)
    return walk(p, d, 1.6, .9)


def p_sneak(t, S):
    p = _travel(t, S, 1.1, -1.6, 99, pose(STAND, dir=.8, lean=16, hy=-2.7, look=.8), .7, .75)
    return pose(p, lhx=.75, lhy=.75 + .1 * math.sin(t * 5), le=1, rhx=1.15, rhy=.65 - .1 * math.sin(t * 5), re=1, hy=-2.6)


def p_sit(t, S):
    p = pose(SIT, dir=.55, lean=3 + 1.5 * math.sin(t * 1.7), rfy=-.16 * max(0, math.sin(t * 6)))
    return gesture(t, p, .8) if S.talking else p


def p_type(t, S):
    a = lambda ph: .12 * max(0, math.sin(t * 27 + ph))  # noqa: E731
    return pose(SIT, dir=.85, look=.8, lean=12, tilt=4, lhx=1.75, lhy=.62 - a(0), rhx=2.1, rhy=.62 - a(2.4), le=1, re=1)


def p_write(t, S):
    return pose(SIT, dir=.7, look=.4, lean=17, tilt=14, lhx=1.35, lhy=.95, le=1, rhx=1.75 + .22 * math.sin(t * 9) + .12 * ((t * .6) % 1), rhy=.85 + .06 * math.sin(t * 18), re=1)


def p_eat(t, S):
    k = .5 - .5 * math.cos(t * 4.2)
    return pose(SIT, dir=.7, look=.3, lean=lerp(14, 7, k), lhx=1.2, lhy=.95, le=1, rhx=lerp(1.7, .72, k), rhy=lerp(.7, -.55, k), re=1)


def p_drink(t, S):
    k = smooth(math.sin(t * 2.2) * 1.4)
    return pose(STAND, dir=.5, lhx=-.5, lhy=2.3, le=1, rhx=lerp(1.05, .7, k), rhy=lerp(.8, -.45, k), re=1, tilt=-8 * k)


def p_phone(t, S):
    p = pose(STAND, dir=.35, look=.5, rhx=1.0, rhy=-.55, re=1, lhx=-.5, lhy=2.2, le=1, tilt=5)
    p.update(lhx=.6 + .25 * math.sin(t * 4), lhy=1.1 + .2 * math.sin(t * 5.1))
    return p


def p_text(t, S):
    b = .05 * math.sin(t * 20)
    return pose(STAND, dir=.5, look=.4, tilt=12, lhx=.75, lhy=.75 + b, le=1, rhx=1.15, rhy=.65, re=1)


def p_kneel(t, S):
    b = .1 * math.sin(t * 6)
    return pose(STAND, dir=.7, hy=-1.45, lean=10, lfx=-1.2, lfy=-.05, lk=1, rfx=-.9, rfy=0, rk=1, lhx=1.0, lhy=.35 + b, le=1, rhx=1.1, rhy=.35 + b, re=1, look=.5)


def p_knock(t, S):
    hit = max(0, math.sin((t - S.cue) * 18)) if t > S.cue - .1 and (t - S.cue) < 1.1 else 0
    return pose(STAND, dir=.8, look=.7, lean=5, lhx=-.4, lhy=2.2, le=1, rhx=1.35 + .35 * hit, rhy=-.25, re=1)


def p_carry(t, S):
    b = .05 * math.sin(t * 5)
    return pose(STAND, dir=.6, lean=-7, lhx=1.05, lhy=1.45 + b, le=1, rhx=1.35, rhy=1.4 + b, re=1)


def p_give(t, S):
    k = ramp(t, max(0, S.cue - .3), .3)
    return pose(STAND, dir=.75, look=.5, lean=7 * k, lhx=-.5, lhy=2.25, le=1, rhx=lerp(.9, 2.2, k), rhy=lerp(1.2, .65, k) + .03 * math.sin(t * 4), re=1)


def p_creepy(t, S):
    k = ramp(t, max(0, S.cue - .1), .15)
    return pose(STAND, dir=0, lhx=-.5, lhy=2.45, le=1, rhx=.5, rhy=2.45, re=-1, tilt=17 * k + 1.5 * math.sin(t * 31) * k)


def p_flat(t, S):
    return pose(STAND, dir=0, lhx=-.3, lhy=2.3, rhx=.75, rhy=1.75, lfx=-.25, rfx=.5, look=0)


#        hàm, tả cho AI, tay cầm gì, đồ đi kèm, nét mặt riêng, đầu cao bao nhiêu
POSES = {
    "stand": (p_stand, "đứng", None, None, None), "talk": (p_talk, "đứng nói, khua tay", None, None, None),
    "think": (p_think, "chống cằm suy nghĩ", None, None, None), "point": (p_point, "chỉ tay về phía trước", None, None, None),
    "confused": (p_confused, "dang hai tay, không hiểu", None, None, None),
    "cheer": (p_cheer, "nhảy lên ăn mừng", None, None, "happy"), "cry": (p_cry, "khóc, dụi mắt", None, None, "scared"),
    "scared": (p_scared, "ôm mặt run sợ", None, None, "scared"), "angry": (p_angry, "nổi giận, giậm chân", None, None, "angry"),
    "wave": (p_wave, "vẫy tay", None, None, "happy"), "walk": (p_walk, "đi bộ vào", None, None, None),
    "leave": (p_leave, "bỏ đi ra khỏi khung", None, None, None), "run": (p_run, "chạy", None, None, None),
    "sneak": (p_sneak, "rón rén", None, None, None), "sit": (p_sit, "ngồi ghế", None, "chair", None),
    "type": (p_type, "ngồi gõ máy tính", None, "laptop", None), "write": (p_write, "ngồi viết", "pen", "paper", None),
    "eat": (p_eat, "ngồi ăn", "spoon", "bowl", None), "drink": (p_drink, "uống nước, cà phê", "cup", None, None),
    "phone": (p_phone, "nghe điện thoại", "phone_ear", None, None), "text": (p_text, "bấm, nhìn điện thoại", "phone", None, None),
    "kneel": (p_kneel, "quỳ xin", None, None, "worry"), "knock": (p_knock, "gõ cửa", None, "door", None),
    "carry": (p_carry, "ôm thùng đồ", "box", None, None), "give": (p_give, "đưa phong bì, đồ vật", "envelope", None, None),
    "creepy": (p_creepy, "đứng im cười rợn người, mắt đỏ (ma, kẻ giả mạo)", None, None, "grin"),
    "sleep": (p_flat, "nằm ngủ trên giường", None, "bed", None), "fall": (p_flat, "ngã lăn ra đất", None, "fall", None),
}
POSE_ALIAS = {"lie": "sleep", "typing": "type", "call": "phone", "speak": "talk", "shout": "angry", "dance": "cheer", "happy": "cheer",
              "enter": "walk", "exit": "leave", "beg": "kneel", "read": "text", "work": "type", "cook": "stand", "shrug": "confused"}
HEAD_UP = {"sit": 5.0, "type": 4.9, "write": 4.8, "eat": 4.9, "kneel": 4.6, "sleep": 2.3, "fall": 1.0}
MOOD_FACE = {"normal": "calm", "happy": "happy", "sad": "worry", "angry": "angry", "shock": "shock", "scared": "scared", "tired": "tired",
             "smug": "smug"}
MOODS = tuple(MOOD_FACE)


def held(k, f, what, s, t):
    x, y = f.hand("r")
    d = f.d
    if what == "phone_ear":
        k.c.save()
        k.c.translate(x - d * .06 * s, y - .16 * s)
        k.c.rotate(10 * d)
        k.box(-.17 * s, -.42 * s, .34 * s, .8 * s, "dark", r=.07 * s)
        k.c.restore()
    elif what == "phone":
        if k.i:
            k.c.drawCircle(x, y, 1.1 * s, paint(0xFF9BE7FF, a=.3, blur=.35 * s))
        k.box(x - .16 * s, y - .62 * s, .36 * s, .64 * s, "dark", r=.06 * s)
    elif what == "pen":
        k.line((x + .05 * s, y + .2 * s), (x - .15 * s, y - .5 * s), width=.12 * s)
    elif what == "spoon":
        k.line((x, y), (x - d * .35 * s, y - .12 * s), width=.07 * s)
        k.oval(x - d * .42 * s, y - .14 * s, .13 * s, .09 * s, "metal")
    elif what == "cup":
        k.box(x - .1 * s, y - .5 * s, .42 * s, .5 * s, "red", r=.06 * s)
        for i in range(2):
            u = (t * .8 + i * .5) % 1
            k.c.drawCircle(x + .1 * s + .08 * s * math.sin(t * 4 + i * 2), y - .6 * s - .6 * s * u, .07 * s, paint(k.ink, a=.35 * (1 - u)))
    elif what == "box":
        k.box(x - d * .35 * s - .75 * s, y - 1.05 * s, 1.5 * s, 1.15 * s, "wood")
        k.line((x - d * .35 * s, y - 1.05 * s), (x - d * .35 * s, y - .65 * s), width=.12 * s)
    elif what == "envelope":
        k.box(x - .1 * s, y - .5 * s, .95 * s * 1, .62 * s, "paper")
        k.line((x - .1 * s, y - .5 * s), (x + .37 * s, y - .16 * s), (x + .85 * s, y - .5 * s), width=4)


def furniture_back(k, kind, x, g, s, d):
    if kind in ("chair", "laptop", "paper", "bowl"):
        k.box(x - .85 * s, g - 1.62 * s, 1.7 * s, .24 * s, "wood")
        for q in (-.7, .7):
            k.line((x + q * s, g - 1.38 * s), (x + q * s, g))
        k.line((x - d * .82 * s, g - 1.6 * s), (x - d * 1.0 * s, g - 3.7 * s))
    elif kind == "bed":
        bed(k, x, g, s)


def furniture_front(k, kind, x, g, s, d):
    if kind not in ("laptop", "paper", "bowl"):
        return
    top = g - 2.72 * s
    a, b = sorted((x + d * 1.35 * s, x + d * 4.5 * s))
    k.poly([(a, top), (b, top), (b + .15 * s, top + .3 * s), (a - .15 * s, top + .3 * s)], "wood")
    for q in (a + .15 * s, b - .15 * s):
        k.line((q, top + .32 * s), (q, g))
    m = x + d * 2.75 * s
    if kind == "laptop":
        lo, hi = x + d * 2.0 * s, x + d * 3.3 * s
        k.poly([(lo, top + .1 * s), (hi, top + .1 * s), (hi, top - .02 * s), (lo + d * .1 * s, top - .02 * s)], "metal", 5)
        k.poly([(hi, top), (hi + d * .5 * s, top - 1.35 * s), (hi + d * .62 * s, top - 1.3 * s), (hi + d * .14 * s, top)], "metal", 5)
        if k.i:
            k.c.drawCircle(hi, top - .7 * s, 1.3 * s, paint(0xFF9BE7FF, a=.22, blur=.4 * s))
    elif kind == "paper":
        k.poly([(m - .75 * s, top + .06 * s), (m + .6 * s, top + .06 * s), (m + .75 * s, top + .2 * s), (m - .7 * s, top + .2 * s)], "white", 4)
    else:
        k.poly([(m - .6 * s, top - .45 * s), (m + .6 * s, top - .45 * s), (m + .32 * s, top + .06 * s), (m - .32 * s, top + .06 * s)], "red")
        k.oval(m, top - .45 * s, .6 * s, .13 * s, "white")


class Actor:
    """Một nhân vật trong một câu: đứng đâu, quay mặt đâu, làm gì, mặt thế nào."""

    def __init__(self, name, what, x, s, d, mood, look, talking, lead):
        self.name, self.what, self.x, self.s, self.d = name, what, x, s, d
        self.mood, self.look, self.talking, self.lead = mood, look, talking, lead
        self.fn, _, self.hold, self.furn, self.face = POSES[what]
        if self.furn in ("laptop", "paper", "bowl"):
            self.x -= d * 1.6 * s
        elif self.furn == "door":
            self.x -= d * .8 * s

    def head_at(self):
        if self.what == "sleep":
            return self.x - 3.2 * self.s, GROUND - 2.3 * self.s
        if self.what == "fall":
            return self.x - 2.2 * self.s, GROUND - 1.6 * self.s
        return self.x + (.6 * self.s * self.d if self.furn else 0), GROUND - HEAD_UP.get(self.what, 6.6) * self.s

    def face_now(self, t, S):
        f = self.face or MOOD_FACE.get(self.mood, "calm")
        if self.mood in ("shock", "scared", "tired", "smug", "angry", "sad") and self.what not in ("creepy", "cheer"):
            f = MOOD_FACE[self.mood]
        base = dict(FACES["calm"], sweat=0)
        now = track(t, base, (max(0, S.cue - .25), .16, dict(FACES[f], sweat=1 if f == "scared" else 0)))
        if f == "shock":  # há hốc rồi co rúm lại
            now = track(t, now, (S.cue + .7, .3, dict(FACES["scared"], sweat=1)))
        return now

    def draw(self, k, t, S):
        c, s, g = k.c, self.s, GROUND
        S.talking = self.talking
        p = self.fn(t, S)
        for n, v in self.face_now(t, S).items():
            p[n] = max(v, p[n]) if n == "sweat" else v
        if self.what == "sleep":
            p["eye"], p["mo"] = 0, 0
        still = self.what in ("sleep", "fall", "run", "walk", "leave", "cheer")
        if not still:  # vào khung nhún nhẹ, tới chữ quan trọng thì phản ứng
            p["hy"] += .28 * math.exp(-t * 11) * math.cos(t * 26)
            if self.lead and self.mood in ("shock", "scared"):
                u = (t - S.cue) / .32
                if 0 < u < 1 and not self.furn:
                    p["hy"] -= .5 * math.sin(u * math.pi)
                    p["lfy"] = p["rfy"] = -.4 * math.sin(u * math.pi)
                p["x"] += .02 * math.sin(t * 45) * (t > S.cue)
            p["hy"] += .02 * math.sin(t * 2.4)
        if self.d < 0:
            p = sm.flip(p)
        talk = S.env(t) if self.talking else 0.0
        look = dict(self.look)
        if self.what == "point":
            look["rgrip"] = "point"
        elif self.hold:
            look["rgrip"] = "hold"
        rim = None
        if self.what == "creepy" and t > S.cue - .05:
            look.update(hollow=True, teeth=True, noblink=True)
            rim = CORAL if k.i else None
        elif self.hold in ("phone", "phone_ear") and k.i:
            rim = 0xFF9BE7FF
        if self.furn == "door":
            dx = self.x + self.d * 1.85 * s
            w, h = 3.0 * s, 7.4 * s
            jig = 4 * math.sin(t * 90) if S.cue < t < S.cue + .8 else 0
            door_at(k, min(dx, dx + self.d * w) + jig, g - h, w, h)
        if self.what in ("sleep", "fall"):
            return self.draw_flat(k, p, t, S, look)
        if self.furn:
            furniture_back(k, self.furn, self.x, g, s, self.d)
        f = Figure(c, p, self.x, g, s, k.style, t, talk, look=look, rim=rim)
        f.back()
        f.body()
        if self.furn:
            furniture_front(k, self.furn, self.x, g, s, self.d)
        if self.hold in ("phone_ear", "box"):
            held(k, f, self.hold, s, t)
        f.front()
        if self.hold and self.hold not in ("phone_ear", "box"):
            held(k, f, self.hold, s, t)

    def draw_flat(self, k, p, t, S, look):
        c, s, g = k.c, self.s, GROUND
        if self.what == "sleep":
            furniture_back(k, "bed", self.x, g, s, self.d)
            c.save()
            c.translate(self.x + 4.2 * s, g - 2.05 * s)
            c.rotate(-90)
            Figure(c, dict(p, lhx=-.3, rhx=.3, lhy=2.2, rhy=2.2, lfx=-.2, rfx=.25), 0, 0, s, k.style, t, look=look).draw()
            c.restore()
            b = .08 * s * math.sin(t * 2.2)
            path = skia.Path()
            path.moveTo(self.x - 1.7 * s, g - 1.2 * s)
            path.cubicTo(self.x - 1.7 * s, g - 3.0 * s - b, self.x - .8 * s, g - 2.9 * s - b, self.x + s, g - 2.75 * s - b)
            path.cubicTo(self.x + 3 * s, g - 2.7 * s, self.x + 4.5 * s, g - 2.9 * s, self.x + 4.55 * s, g - 1.2 * s)
            path.close()
            c.drawPath(path, paint(k.col("cloth")))
            c.drawPath(path, paint(k.ink, k.n.width))
            for i in range(3):
                u = (t * .55 + i / 3) % 1
                k.text("Z", self.x - 2.9 * s + 1.1 * s * u, g - 4.0 * s - 1.9 * s * u, 46 + 50 * u, 0xFFFFFFFF if k.i else None, a=1 - u)
            return
        land = .42
        fx = self.x + 3.4 * s
        ang = -90 * clamp(t / land) ** 2.2
        b = .16 * s * math.exp(-(t - land) * 8) * abs(math.sin((t - land) * 20)) if t > land else 0
        c.save()
        c.translate(fx, g - (.45 * s * clamp(t / land)) - b)
        c.rotate(ang)
        Figure(c, dict(p, rhx=lerp(1.7, .75, sm.back_out((t - land) / .5)) if t > land else 1.5, **{n: v for n, v in FACES["dead" if t > land else "shock"].items()}),
               0, 0, s, k.style, t, look=dict(look, noblink=1)).draw()
        c.restore()
        if land < t < land + .3:
            for i in range(7):
                a, u = math.pi + i * math.pi / 6, (t - land) / .3
                r0 = (3.6 + .8 * u) * s
                k.line((self.x + r0 * math.cos(a), g + .3 * r0 * math.sin(a)), (self.x + (r0 + .5 * s) * math.cos(a), g + .3 * (r0 + .5 * s) * math.sin(a)))


# --------------------------------------------------------------------------- đồ vật (gốc ở giữa, rộng cỡ 600)

def i_chat(k, s, t, S):
    k.box(-270, -430, 540, 860, "dark", r=66)
    k.box(-244, -392, 488, 784, "white" if not k.i else 0xFF1B2A55, r=42, width=4)
    k.oval(-180, -325, 34, 34, "yellow", 4)
    k.line((-125, -325), (40, -325), width=9)
    k.line((-240, -275), (240, -275), width=3)
    k.box(20, -240, 190, 66, "blue", r=24, width=4)
    k.box(-210, -140, 150, 66, "gray", r=24, width=4)
    q = pop(t, max(.15, S.cue - .2))
    if q:
        k.c.save()
        k.c.translate(-215, 60)
        k.c.scale(q, q)
        k.box(0, -100, 420, 230, "lamp", r=36)
        k.lines(s or "...", 210, 15, 62, 370, 4)
        k.c.restore()


def i_call(k, s, t, S):
    j = math.sin(t * 95) * 4 if (t % 1) < .6 else 0
    k.c.translate(j, 0)
    k.box(-270, -430, 540, 860, "dark", r=66)
    k.box(-244, -392, 488, 784, "sky" if k.i else "blue", r=42, width=4)
    w = 0xFFFFFFFF if k.i else None
    k.text("Cuộc gọi đến", 0, -300, 48, w)
    k.text(s or "Số lạ", 0, -215, 84, w, max_w=440)
    for i in range(2):
        u = (t + i / 2) % 1
        k.c.drawCircle(0, 0, 105 + 65 * u, paint(0xFF9BE7FF if k.i else INK, 6, (1 - u) * .7))
    k.oval(0, 0, 100, 100, "white")
    f = Figure(k.c, pose(STAND), 0, (3.12 + sm.TORSO + 1.12) * 66, 66, k.style, t, look=dict(noblink=1))
    f.draw_head()
    for x, role in ((-115, "red"), (115, "green")):
        z = 1 + (.09 * math.sin(t * 12) if x > 0 else 0)
        k.oval(x, 270, 62 * z, 62 * z, role)
        k.c.save()
        k.c.translate(x, 270)
        k.c.rotate(135 if x < 0 else 0)
        k.c.drawArc(skia.Rect.MakeXYWH(-30, -34, 66, 66), 95, 85, False, paint(0xFFFFFFFF, 15))
        k.c.restore()


def clock_time(s):
    m = re.search(r"(\d{1,2})\s*(?::|h|giờ)\s*(\d{1,2})?", (s or "").lower())
    return (int(m[1]), int(m[2] or 0)) if m else (9, 0)


def i_clock(k, s, t, S):
    hh, mm = clock_time(s)
    k0 = smooth(t / max(.4, S.cue + .25))
    mm2 = mm + hh * 60 - 50 * (1 - k0)
    k.oval(0, 0, 320, 320, "white", 14)
    for i in range(12):
        a = math.radians(i * 30)
        k.line((260 * math.sin(a), -260 * math.cos(a)), (290 * math.sin(a), -290 * math.cos(a)), width=9)
    for deg, r, w, col in (((mm2 / 60 % 12) * 30, 160, 20, k.ink), (mm2 % 60 * 6, 235, 13, RED)):
        a = math.radians(deg)
        k.n.line((0, 0), (r * math.sin(a), -r * math.cos(a)), width=w, col=col)
    k.oval(0, 0, 16, 16, "dark")
    if s:
        k.text(s, 0, 470, 120, CORAL if k.i else RED, max_w=620, outline=9 if k.i else 16, outline_col=0xFF14121A if k.i else 0xFFFFFFFF)


def i_calendar(k, s, t, S):
    k.box(-280, -290, 560, 600, "white", r=16)
    k.box(-280, -290, 560, 130, "red", r=16)
    for x in (-150, 150):
        k.line((x, -330), (x, -240), width=18)
    k.lines(s or "HÔM NAY", 0, 75, 140, 430, 3)
    q = ramp(t, S.cue, .4)
    if q > 0:
        p = skia.Path()
        p.addArc(skia.Rect.MakeLTRB(-265, -110, 265, 255), -100, 370 * q)
        k.c.drawPath(p, paint(RED, 12))


def i_letter(k, s, t, S):
    k.c.rotate(-3 + 1.2 * math.sin(t * 2))
    k.box(-290, -380, 580, 760, "white", r=8)
    for i in range(3):
        k.line((-230, -300 + i * 50), (230 - i * 60, -300 + i * 50), width=5)
    k.lines(s or "THÔNG BÁO", 0, 30, 110, 500, 4, RED if not k.i else 0xFFC0263A)
    for i in range(2):
        k.line((-230, 250 + i * 50), (150 - i * 90, 250 + i * 50), width=5)


def i_money(k, s, t, S):
    for i in range(5):
        q = pop(t, .06 * i)
        if q:
            k.c.save()
            k.c.translate((i % 2) * 24 - 12, 170 - 62 * i)
            k.c.rotate((-1) ** i * 5)
            k.c.scale(q, q)
            k.box(-270, -80, 540, 160, "green", r=10)
            k.oval(0, 0, 50, 50, "white", 5)
            k.text("đ", 0, 24, 76)
            k.c.restore()
    if s:
        k.text(s, 0, -300, 150, CORAL if k.i else RED, max_w=800, outline=9 if k.i else 16, outline_col=0xFF14121A if k.i else 0xFFFFFFFF, scale=pop(t, max(.1, S.cue - .1)) or .001)


def i_screen(k, s, t, S):
    k.box(-380, -300, 760, 500, "dark", r=24)
    k.box(-350, -272, 700, 444, "white" if not k.i else 0xFF1B2A55, width=4)
    k.poly([(-440, 200), (440, 200), (500, 270), (-500, 270)], "metal")
    w = None if not k.i else 0xFFFFFFFF
    if s:
        k.lines(s, 0, -50, 100, 620, 3, w)
    else:
        for i in range(6):
            q = clamp(t * 3 - i * .5)
            k.n.line((-300 + 40 * (i % 3), -210 + i * 62), (-300 + 40 * (i % 3) + (440 - 60 * (i % 4)) * q, -210 + i * 62), width=14,
                     col=[RED, 0xFF3E8FD0, 0xFF3FA76A][i % 3])


def i_door(k, s, t, S):
    hit = math.exp(-(t - S.cue) * 9) if t > S.cue else 0
    k.c.translate(9 * hit * math.sin(t * 110), 0)
    if k.i:
        k.c.drawRect(skia.Rect.MakeLTRB(-210, 470, 210, 500), paint(0xFFFFE9A8, blur=14))
    door_at(k, -210, -480, 420, 960, jig=-20 * hit)
    if s:
        k.box(-160, -400, 320, 190, "white", r=10)
        k.lines(s, 0, -305, 84, 280, 2)


def i_key(k, s, t, S):
    k.c.rotate(-20 + 14 * math.sin(t * 4))
    k.oval(-170, 0, 130, 130, "yellow")
    k.oval(-190, 0, 55, 55, "white")
    k.box(-45, -28, 350, 56, "yellow")
    for x in (190, 250):
        k.box(x, 28, 36, 60, "yellow")


def i_photo(k, s, t, S):
    k.c.rotate(4 * math.sin(t * 1.6))
    k.box(-300, -330, 600, 680, "white")
    k.box(-255, -285, 510, 480, "sky")
    k.c.save()
    k.c.clipRect(skia.Rect.MakeXYWH(-251, -281, 502, 472))
    for x, h in ((-110, "tuft"), (110, "long")):
        Figure(k.c, pose(STAND, "happy", lhx=-.7, rhx=.7), x, 560, 84, k.style, t, look=dict(hair=h, noblink=1)).draw()
    k.c.restore()
    if s:
        k.lines(s, 0, 270, 70, 520, 1)


def i_box(k, s, t, S):
    k.c.translate(0, -30 * abs(math.sin(t * 5)) * math.exp(-t))
    k.box(-280, -170, 560, 420, "wood")
    k.poly([(-280, -170), (-190, -290), (190, -290), (280, -170)], "wood2")
    k.box(-45, -170, 90, 420, "paper", width=5)
    if s:
        k.lines(s, 0, 90, 84, 480, 2)


def i_food(k, s, t, S):
    for i in range(3):
        u = (t * .6 + i / 3) % 1
        x = -120 + 120 * i
        k.c.drawCircle(x + 20 * math.sin(t * 3 + i), -190 - 160 * u, 20 + 16 * u, paint(0xFFFFFFFF if k.i else 0xFFB9BEC4, a=.6 * (1 - u)))
    k.oval(-90, -80, 90, 80, "white")
    k.oval(60, -90, 110, 90, "yellow")
    k.oval(190, -70, 70, 60, "red")
    k.poly([(-330, -60), (330, -60), (190, 230), (-190, 230)], "blue")
    k.line((210, -110), (440, -320), width=14)
    k.line((250, -90), (470, -280), width=14)


def i_coffee(k, s, t, S):
    for i in range(3):
        u = (t * .6 + i / 3) % 1
        k.c.drawCircle(-90 + 90 * i + 24 * math.sin(t * 3 + i), -240 - 190 * u, 18 + 18 * u, paint(0xFFFFFFFF if k.i else 0xFFB9BEC4, a=.6 * (1 - u)))
    k.n.oval(225, 20, 105, 110, None, 26)
    k.poly([(-240, -190), (240, -190), (190, 240), (-190, 240)], "red")
    k.oval(0, -190, 240, 52, "wood")
    k.oval(0, 262, 330, 36, "white")


def i_bag(k, s, t, S):
    k.c.translate(60 * math.exp(-t * 5), 0)
    k.line((-90, -230), (-90, -390), (90, -390), (90, -230), width=18)
    k.box(-240, -230, 480, 560, "red", r=44)
    for x in (-110, 0, 110):
        k.line((x, -190), (x, 290), width=6)
    for x in (-160, 160):
        k.oval(x, 350, 34, 34, "dark")


def i_car(k, s, t, S):
    b = 5 * math.sin(t * 30)
    k.poly([(-210, -90 + b), (-120, -240 + b), (140, -240 + b), (240, -90 + b)], "glass")
    k.line((10, -240 + b), (10, -90 + b))
    k.box(-420, -95 + b, 840, 210, "red", r=60)
    k.oval(400, 0 + b, 22, 34, "lamp")
    if k.i:
        k.c.drawPath(skia.Path().moveTo(410, -20).lineTo(760, -120).lineTo(760, 190).lineTo(410, 30).close(), paint(0xFFFFE9A8, a=.4, blur=10))
    for x in (-230, 230):
        k.oval(x, 125, 86, 86, "dark")
        k.oval(x, 125, 38, 38, "metal")
        a = t * 14
        k.line((x - 34 * math.cos(a), 125 - 34 * math.sin(a)), (x + 34 * math.cos(a), 125 + 34 * math.sin(a)), width=5)


def i_gift(k, s, t, S):
    lid = -90 * pop(t, S.cue)
    k.box(-240, -80, 480, 340, "red")
    k.box(-40, -80, 80, 340, "yellow", width=5)
    k.c.translate(0, lid)
    k.c.rotate(-6 * (lid < 0))
    k.box(-270, -170, 540, 100, "red")
    k.box(-40, -170, 80, 100, "yellow", width=5)
    for d in (-1, 1):
        k.oval(d * 85, -215, 80, 46, "yellow")


def i_ring(k, s, t, S):
    k.n.oval(0, 110, 190, 190, None, 44)
    k.n.oval(0, 110, 190, 190, None, 26, k.col("yellow"))
    k.poly([(-120, -190), (-70, -260), (70, -260), (120, -190), (0, -60)], "glass" if not k.i else "white")
    k.line((-120, -190), (120, -190), width=5)
    for i in range(6):
        a, u = i * math.pi / 3 + .3, .5 + .5 * math.sin(t * 7 + i)
        k.line((230 * math.cos(a), -170 + 190 * math.sin(a)), ((230 + 50 * u) * math.cos(a), -170 + (190 + 45 * u) * math.sin(a)), width=8)


def i_medicine(k, s, t, S):
    k.box(-170, -170, 340, 440, "white", r=36)
    k.box(-150, -290, 300, 120, "red", r=20)
    k.box(-170, -40, 340, 180, "paper", width=5)
    k.lines(s or "THUỐC", 0, 50, 80, 300, 2)
    for i, x in enumerate((-290, 270)):
        k.oval(x, 240, 58, 30, ["yellow", "blue"][i])


def i_knife(k, s, t, S):
    k.c.rotate(-35 + 3 * math.sin(t * 3))
    k.poly([(-60, -60), (330, -60), (400, 10), (330, 50), (-60, 50)], "metal")
    k.box(-330, -50, 280, 92, "wood", r=30)
    q = (t * .9) % 1
    k.c.drawLine(-40 + 380 * q, -45, 0 + 380 * q, 35, paint(0xFFFFFFFF, 16, .8 * math.sin(q * math.pi)))


def i_camera(k, s, t, S):
    k.line((0, -380), (0, -260), width=24)
    k.c.rotate(16 * math.sin(t * 1.5))
    k.box(-260, -250, 460, 250, "metal", r=30)
    k.box(200, -210, 90, 170, "dark", r=14)
    k.oval(-150, -125, 60, 60, "glass")
    if (t * 2) % 1 < .5:
        k.c.drawCircle(130, -190, 18, paint(0xFFFF2B2B))
        k.c.drawCircle(130, -190, 40, paint(0xFFFF2B2B, a=.4, blur=12))
    if s:
        k.c.rotate(-16 * math.sin(t * 1.5))
        k.text(s, 0, 190, 90, max_w=700, col=0xFFFFFFFF if k.i else None)


def i_idea(k, s, t, S):
    on = t > S.cue - .1
    if on:
        for i in range(9):
            a = math.pi + i * math.pi / 8
            r = 270 + 16 * math.sin(t * 9)
            k.line((r * math.cos(a), -60 + r * math.sin(a)), ((r + 80) * math.cos(a), -60 + (r + 80) * math.sin(a)), width=13)
    k.oval(0, -60, 200, 200, "yellow" if on else "white")
    k.line((-60, 130), (-40, 0), (0, 40), (40, 0), (60, 130))
    k.box(-85, 130, 170, 140, "metal", r=16)
    k.line((-85, 180), (85, 180))
    k.line((-85, 222), (85, 222))


def i_chart(k, s, t, S):
    up = not re.search(r"giảm|lỗ|mất|thua|tụt|-", (s or "").lower())
    k.line((-330, -290), (-330, 270), (350, 270), width=12)
    q = smooth(t / max(.5, S.cue + .3))
    pts = [(-300, 190), (-170, 90), (-50, 130), (90, -50), (190, -10), (310, -230)]
    if not up:
        pts = [(x, -y - 40) for x, y in pts]
    m = q * (len(pts) - 1)
    line = pts[: int(m) + 1]
    if m < len(pts) - 1:
        a, b = pts[int(m)], pts[int(m) + 1]
        line = line + [(lerp(a[0], b[0], m % 1), lerp(a[1], b[1], m % 1))]
    col = 0xFF34A853 if up else (CORAL if k.i else RED)
    if len(line) > 1:
        k.n.line(*line, width=20, col=col)
    if s:
        k.text(s, 0, -340, 120, col, max_w=760, outline=8 if k.i else 0)


def i_sign(k, s, t, S):
    k.c.rotate(2.5 * math.sin(t * 2.4))
    k.line((0, 80), (0, 430), width=28)
    k.box(-360, -230, 720, 330, "yellow", r=22)
    k.lines(s or "!", 0, -65, 150, 640, 2)


def i_heart(k, s, t, S):
    z = 1 + .08 * max(0, math.sin(t * 7))
    k.c.scale(z, z)
    if S.sc["emotion"] not in ("sad", "shock", "angry", "tired"):  # chỉ vỡ khi chuyện buồn
        q = skia.Path()
        for d in (-1, 1):
            q.moveTo(0, 270)
            q.cubicTo(420 * d, 10, 330 * d, -290, 130 * d, -260)
            q.cubicTo(50 * d, -250, 10 * d, -190, 0, -140)
        k.c.drawPath(q, paint(k.ink, 22))
        k.c.drawPath(q, paint(k.col("red")))
        k.c.drawRect(skia.Rect.MakeLTRB(-6, -130, 6, 250), paint(k.col("red")))
        return
    br = ramp(t, S.cue, .2)
    p = skia.Path()
    p.moveTo(0, 270)
    p.cubicTo(-420, 10, -330, -290, -130, -260)
    p.cubicTo(-50, -250, -10, -190, 0, -140)
    p.lineTo(-45, -30)
    p.lineTo(40, 50)
    p.lineTo(-25, 140)
    p.close()
    for d in (1, -1):
        k.c.save()
        if d < 0:
            q = skia.Path()
            q.moveTo(0, 270)
            q.cubicTo(420, 10, 330, -290, 130, -260)
            q.cubicTo(50, -250, 10, -190, 0, -140)
            q.lineTo(-45, -30)
            q.lineTo(40, 50)
            q.lineTo(-25, 140)
            q.close()
        else:
            q = p
        k.c.rotate(-d * 9 * br)
        k.c.translate(-d * 34 * br, 0)
        k.c.drawPath(q, paint(k.col("red")))
        k.c.drawPath(q, paint(k.ink, 11))
        k.c.restore()


def i_book(k, s, t, S):
    k.poly([(0, -230), (-360, -270), (-360, 210), (0, 260)], "white")
    k.poly([(0, -230), (360, -270), (360, 210), (0, 260)], "white")
    for i in range(5):
        k.line((-310, -180 + i * 74), (-50, -155 + i * 76), width=5)
    if s:
        k.lines(s, 180, 0, 84, 280, 4, RED if not k.i else 0xFFC0263A)


def i_card(k, s, t, S):
    k.c.rotate(-4)
    k.box(-360, -220, 720, 440, "blue", r=36)
    k.box(-310, -150, 210, 270, "white")
    f = Figure(k.c, pose(STAND), -205, 25 + (3.12 + sm.TORSO + 1.12) * 62, 62, k.style, t, look=dict(noblink=1))
    f.draw_head()
    k.lines(s or "THẺ NHÂN VIÊN", 120, -40, 80, 400, 3, 0xFFFFFFFF if k.i else None)
    for i in range(2):
        k.line((-50, 110 + i * 46), (270 - 80 * i, 110 + i * 46), width=8)


def i_eyes(k, s, t, S):
    k.box(-420, -300, 840, 600, 0xFF0B0D1E, r=40)
    bl = 1 - .95 * (1 if (t % 1.7) < .12 else 0)
    for d in (-1, 1):
        k.c.drawOval(skia.Rect.MakeLTRB(d * 130 - 74, -60 * bl, d * 130 + 74, 60 * bl), paint(0xFFFF3B2F, a=.6, blur=26))
        k.c.drawOval(skia.Rect.MakeLTRB(d * 130 - 70, -56 * bl, d * 130 + 70, 56 * bl), paint(0xFFFFF1C2))
        k.c.drawOval(skia.Rect.MakeLTRB(d * 130 - 20 + 26 * math.sin(t * 2), -44 * bl, d * 130 + 20 + 26 * math.sin(t * 2), 44 * bl), paint(0xFFB01020))


def i_question(k, s, t, S):
    for i, (x, y, z) in enumerate(((0, 60, 1.0), (-250, -40, .55), (250, -90, .6))):
        q = pop(t, .12 * i)
        if q:
            k.text("?", x, y + 180 * z, 560 * z, [CORAL if k.i else RED, k.ink if not k.i else 0xFFFFFFFF, k.ink if not k.i else 0xFFFFFFFF][i],
                   scale=q, rot=8 * math.sin(t * 3 + i), outline=10 if k.i else 0)


ITEMS = {
    "chat": (i_chat, "tin nhắn trên điện thoại, item_text = nội dung tin"), "call": (i_call, "điện thoại đang reo, item_text = tên người gọi"),
    "clock": (i_clock, "đồng hồ, item_text = giờ như 21:00"), "calendar": (i_calendar, "tờ lịch, item_text = ngày"),
    "letter": (i_letter, "đơn, thư, thông báo, hợp đồng, item_text = chữ chính"), "money": (i_money, "xấp tiền, item_text = số tiền"),
    "screen": (i_screen, "màn hình máy tính, item_text = chữ trên màn hình"), "door": (i_door, "cánh cửa"), "key": (i_key, "chìa khoá"),
    "photo": (i_photo, "tấm ảnh hai người"), "box": (i_box, "thùng hàng"), "food": (i_food, "tô đồ ăn"), "coffee": (i_coffee, "ly cà phê"),
    "bag": (i_bag, "vali"), "car": (i_car, "ô tô"), "gift": (i_gift, "hộp quà"), "ring": (i_ring, "nhẫn kim cương"),
    "medicine": (i_medicine, "lọ thuốc"), "knife": (i_knife, "con dao"), "camera": (i_camera, "camera an ninh"), "idea": (i_idea, "bóng đèn ý tưởng"),
    "chart": (i_chart, "biểu đồ, item_text = tăng/giảm bao nhiêu"), "sign": (i_sign, "biển báo, item_text = chữ"),
    "heart": (i_heart, "trái tim; câu buồn thì tự vỡ đôi"), "book": (i_book, "sổ, nhật ký, item_text = chữ viết"), "card": (i_card, "thẻ nhân viên, căn cước"),
    "eyes": (i_eyes, "đôi mắt trong bóng tối"), "question": (i_question, "dấu hỏi lớn"),
}


def draw_item(k, name, label, x, y, scale, t, S):
    c = k.c
    c.save()
    c.translate(x, y)
    c.scale(scale, scale)
    ITEMS[name][0](Kit(c, k.style, k.t, width=k.n.width * max(1, .62 / scale)), label, t, S)
    c.restore()


# --------------------------------------------------------------------------- chữ lớn

def split_title(s):
    w = s.split()
    if len(w) <= 2 and len(s) <= 13:
        return [s]
    best = min(range(1, len(w)), key=lambda i: abs(len(" ".join(w[:i])) - len(" ".join(w[i:]))), default=0)
    return [" ".join(w[:best]), " ".join(w[best:])] if best else [s]


def draw_title(c, style, s, t, poster=False):
    rows = split_title(s.upper())
    if style == "b1":
        for i, r in enumerate(rows):
            last = i == len(rows) - 1
            size = min(140, 140 * 900 / max(1, text_width(r, "hand", 140)))
            text(c, r, W / 2, 330 + i * 130 - (0 if len(rows) > 1 else -30), size, "hand", RED if last else INK, bold=5, scale=pop(t, .02 + .14 * i) or .001)
        return
    if poster:
        c.drawRect(skia.Rect.MakeWH(W, 760), gradient(0, 0, 0, 760, [0xE60A0C1C, 0xB00A0C1C, 0x000A0C1C], [0, .6, 1]))
    for i, r in enumerate(rows):
        if len(rows) > 1 and i == 0:
            size = min(96, 96 * 920 / max(1, text_width(r, "round", 96)))
            text(c, r, W / 2, 262, size, "round", 0xFFFFF3DF, outline=8, a=ramp(t, 0, .15))
        else:
            size = min(190, 190 * 920 / max(1, text_width(r, "poster", 190)))
            t0 = .16 if len(rows) > 1 else .02
            if t >= t0:
                text(c, r, W / 2, 500, size, "poster", CORAL, outline=9, scale=1 + .12 * (1 - smooth((t - t0) / .2)))


def rain(k, t):
    for i in range(70):
        x, v = (i * 173.3) % 1180, 1500 + (i * 97) % 500
        y = (i * 331.7 + v * t) % 1500 - 60
        k.c.drawLine(x - y * .08, y, x - y * .08 - 7, y + 70, paint(0xFFBFD8F5 if k.i else 0xFF6F9FCB, 4, a=.5))


def vignette(c, a=.65):
    c.drawRect(skia.Rect.MakeWH(W, H), radial(W / 2, 1000, 1200, [0x00000000, 0x00000000, sm.color(0xFF05050F, a)], [0, .5, 1]))
