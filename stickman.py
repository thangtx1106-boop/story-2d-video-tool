"""Bộ vẽ người que bằng code (skia): không cần ảnh AI, tay chân cử động bằng khớp xương thật.

Hai phong cách, lấy ý từ đặc tả của doorlessai/stickman-video-director (giấy phép MIT):
  B1  nét vẽ tay tối giản: giấy trắng kẻ ô mờ, nét mực đen hơi run, điểm vài màu
  B4  hồi hộp: đầu trắng tròn, thân đen, găng tay trắng, nền đêm vẽ mảng màu

Đơn vị của nhân vật là bán kính đầu; tư thế là một dict số nên nội suy được giữa các mốc thời gian.
"""

import math
import os
import random

import skia

W, H, FPS = 1080, 1920, 30
FONT_DIR = os.environ.get("STICKMAN_FONTS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts"))
INK = 0xFF1C1C1E
RED = 0xFFE0402F

NECK, TORSO, UPPER, FORE, THIGH, SHIN = 0.12, 2.35, 1.3, 1.3, 1.62, 1.62


# --------------------------------------------------------------------------- tiện ích

def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def lerp(a, b, k):
    return a + (b - a) * k


def smooth(k):
    k = clamp(k)
    return k * k * (3 - 2 * k)


def back_out(k):
    k = clamp(k)
    return 1 + 2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2


def ramp(t, t0, d):
    return smooth((t - t0) / d) if d > 0 else float(t >= t0)


def pop(t, t0, d=0.28):
    return 0.0 if t < t0 else back_out((t - t0) / d)


def color(c, a=1.0):
    return (c & 0xFFFFFF) | (int(clamp(a) * (c >> 24)) << 24)


def paint(c, width=0.0, a=1.0, blur=0.0):
    p = skia.Paint(AntiAlias=True, Color=color(c, a))
    if width:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(width)
        p.setStrokeCap(skia.Paint.kRound_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return p


def gradient(x0, y0, x1, y1, colors, pos=None):
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeLinear([(x0, y0), (x1, y1)], colors, pos))
    return p


def radial(x, y, r, colors, pos=None):
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeRadial((x, y), r, colors, pos))
    return p


_faces, _fonts = {}, {}


def font(name, size):
    """name: hand (Patrick Hand), poster (Anton), round (Nunito đậm)."""
    key = (name, round(size, 1))
    if key not in _fonts:
        if name not in _faces:
            path = os.path.join(FONT_DIR, {"hand": "PatrickHand-Regular.ttf", "poster": "Anton-Regular.ttf",
                                           "round": "Nunito.ttf"}[name])
            face = skia.Typeface.MakeFromFile(path)
            if face is None:
                raise FileNotFoundError(path)
            if name == "round":
                pos = skia.FontArguments.VariationPosition
                coords = pos.Coordinates([pos.Coordinate(int.from_bytes(b"wght", "big"), 900.0)])
                args = skia.FontArguments()
                args.setVariationDesignPosition(pos(coords))
                face = face.makeClone(args)
            _faces[name] = face
        f = skia.Font(_faces[name], size)
        f.setSubpixel(True)
        f.setEdging(skia.Font.Edging.kAntiAlias)
        _fonts[key] = f
    return _fonts[key]


def text_width(s, name, size):
    return font(name, size).measureText(s)


def text(c, s, x, y, size, name="hand", col=INK, align="c", bold=0.0, outline=0.0, outline_col=0xFF14121A, a=1.0,
         scale=1.0, rot=0.0):
    f = font(name, size)
    w = f.measureText(s)
    dx = {"l": 0, "c": -w / 2, "r": -w}[align]
    c.save()
    c.translate(x, y)
    if rot:
        c.rotate(rot)
    if scale != 1.0:
        c.scale(scale, scale)
    if outline:
        c.drawString(s, dx, 0, f, paint(outline_col, outline * 2, a))
    if bold:
        c.drawString(s, dx, 0, f, paint(col, bold, a))
    c.drawString(s, dx, 0, f, paint(col, a=a))
    c.restore()
    return w


def static_layer(cache, key, draw, w=W, h=H):
    """Lớp không đổi chỉ vẽ một lần."""
    if key not in cache:
        s = skia.Surface(w, h)
        draw(s.getCanvas())
        cache[key] = s.makeImageSnapshot()
    return cache[key]


class Pen:
    """Nét mực vẽ tay: hơi lệch, đổi nét vài lần mỗi giây cho có cảm giác từng khung được vẽ lại."""

    def __init__(self, c, t=0.0, wobble=1.6, rate=7.0, width=7.0, col=INK):
        self.c, self.wobble, self.width, self.col = c, wobble, width, col
        self.rng = random.Random(int(t * rate) * 7919 + 13)

    def j(self, k=1.0):
        return self.rng.uniform(-1, 1) * self.wobble * k

    def path(self, pts, closed=False):
        p = skia.Path()
        pts = [(x + self.j(), y + self.j()) for x, y in pts]
        p.moveTo(*pts[0])
        for q in pts[1:]:
            p.lineTo(*q)
        if closed:
            p.close()
        return p

    def poly(self, pts, fill=None, width=None, col=None, closed=True):
        p = self.path(pts, closed)
        if fill is not None:
            self.c.drawPath(p, paint(fill))
        self.c.drawPath(p, paint(col or self.col, width or self.width))

    def line(self, *pts, width=None, col=None):
        self.poly(pts, None, width, col, closed=False)

    def curve(self, a, m, b, width=None, col=None):
        p = skia.Path()
        p.moveTo(a[0] + self.j(), a[1] + self.j())
        p.quadTo(m[0] + self.j(), m[1] + self.j(), b[0] + self.j(), b[1] + self.j())
        self.c.drawPath(p, paint(col or self.col, width or self.width))

    def rect(self, x, y, w, h, fill=None, r=0, width=None, col=None):
        if r:
            rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x + self.j(.5), y + self.j(.5), w + self.j(.5), h + self.j(.5)), r, r)
            if fill is not None:
                self.c.drawRRect(rr, paint(fill))
            self.c.drawRRect(rr, paint(col or self.col, width or self.width))
        else:
            self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill, width, col)

    def oval(self, x, y, rx, ry, fill=None, width=None, col=None, rot=0):
        self.c.save()
        self.c.translate(x + self.j(.4), y + self.j(.4))
        self.c.rotate(rot)
        r = skia.Rect.MakeLTRB(-rx + self.j(.4), -ry + self.j(.4), rx + self.j(.4), ry + self.j(.4))
        if fill is not None:
            self.c.drawOval(r, paint(fill))
        if width != 0:
            self.c.drawOval(r, paint(col or self.col, width or self.width))
        self.c.restore()

    def arrow(self, a, m, b, k=1.0, width=None, col=None, head=26):
        """Mũi tên cong, k = phần đã vẽ xong (0..1)."""
        if k <= 0:
            return
        pts = []
        for i in range(25):
            u = i / 24 * k
            pts.append(((1 - u) ** 2 * a[0] + 2 * u * (1 - u) * m[0] + u * u * b[0],
                        (1 - u) ** 2 * a[1] + 2 * u * (1 - u) * m[1] + u * u * b[1]))
        p = skia.Path()
        p.moveTo(*pts[0])
        for q in pts[1:]:
            p.lineTo(*q)
        pt = paint(col or self.col, width or self.width)
        self.c.drawPath(p, pt)
        ang = math.atan2(pts[-1][1] - pts[-3][1], pts[-1][0] - pts[-3][0])
        for da in (2.6, -2.6):
            x, y = pts[-1]
            self.c.drawLine(x, y, x + head * math.cos(ang + da), y + head * math.sin(ang + da), pt)


# --------------------------------------------------------------------------- tư thế

FACES = {
    "calm": dict(brow=0, by=0, eye=1, mc=.15, mo=0, mw=.3),
    "happy": dict(brow=-.05, by=.12, eye=1, mc=.9, mo=.32, mw=.42),
    "smug": dict(brow=.25, by=.05, eye=.75, mc=.8, mo=0, mw=.42),
    "worry": dict(brow=-.45, by=.08, eye=1.05, mc=-.45, mo=0, mw=.3),
    "shock": dict(brow=-.35, by=.32, eye=1.35, mc=-.1, mo=.62, mw=.27),
    "scared": dict(brow=-.6, by=.22, eye=1.3, mc=-.55, mo=.3, mw=.36),
    "angry": dict(brow=.55, by=-.08, eye=.9, mc=-.6, mo=.12, mw=.4),
    "tired": dict(brow=-.3, by=-.02, eye=.45, mc=-.35, mo=0, mw=.3),
    "dead": dict(brow=0, by=-.05, eye=.35, mc=0, mo=0, mw=.38),
    "grin": dict(brow=.3, by=.1, eye=1.25, mc=1.25, mo=0, mw=.62),
}
STAND = dict(x=0, hy=-3.12, lean=0, tilt=0, lhx=-.75, lhy=2.35, rhx=.75, rhy=2.35, lfx=-.55, lfy=0, rfx=.55, rfy=0,
             le=1, re=-1, lk=-1, rk=1, dir=0, look=0, sweat=0, tears=0, **FACES["calm"])
SIT = dict(STAND, hy=-1.75, lfx=.95, rfx=1.35, lk=1, rk=1, lhx=.8, lhy=1.5, rhx=1.1, rhy=1.5, le=1, re=1, dir=.6)


def pose(base, face=None, **kw):
    return {**base, **(FACES[face] if face else {}), **kw}


def flip(p):
    """Soi gương tư thế (quay mặt sang bên kia)."""
    neg = {"lhx", "rhx", "lfx", "rfx", "dir", "look", "lean", "tilt", "le", "re", "lk", "rk"}
    return {k: -v if k in neg else v for k, v in p.items()}


def track(t, start, *keys):
    """keys: (mốc giây, thời lượng, {thay đổi}[, 'back']). Mỗi mốc kéo tư thế từ chỗ đang có sang giá trị mới."""
    cur = dict(start)
    for key in keys:
        t0, d, ch = key[:3]
        if t <= t0:
            continue
        k = back_out((t - t0) / d) if len(key) > 3 else ramp(t, t0, d)
        for n, v in ch.items():
            cur[n] = lerp(cur[n], v, k)
    return cur


def walk(p, dist, stride=.95, lift=.42):
    """Bước chân theo quãng đường đã đi (đơn vị đầu) nên bàn chân không trượt trên sàn."""
    ph = math.pi * dist / (2 * stride)
    d = 1 if p["dir"] >= 0 else -1
    out = dict(p)
    for f, off in (("l", 0.0), ("r", math.pi)):
        u = (ph + off) % (2 * math.pi)
        if u < math.pi:  # chân trụ: đứng yên so với sàn
            fx, fy = stride * (1 - 2 * u / math.pi), 0.0
        else:
            v = (u - math.pi) / math.pi
            fx, fy = stride * (-1 + 2 * smooth(v)), -lift * math.sin(math.pi * v)
        out[f + "fx"], out[f + "fy"] = d * fx, fy
        out[f + "k"] = d
    out["hy"] = p["hy"] - .1 * abs(math.sin(ph))
    return out


def ik(a, b, l1, l2, sign):
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = math.hypot(dx, dy) or 1e-6
    m = (l1 + l2) * .999
    if d > m:
        b = (a[0] + dx * m / d, a[1] + dy * m / d)
        dx, dy, d = b[0] - a[0], b[1] - a[1], m
    q = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, l1 * l1 - q * q)) * sign
    return (a[0] + dx * q / d - dy * h / d, a[1] + dy * q / d + dx * h / d), b


class Figure:
    """Người que. Vẽ theo lớp: back() -> body() -> front() để chen đồ vật vào giữa."""

    def __init__(self, c, p, x, ground, s, style="b1", t=0.0, talk=0.0, look=None, abs_hands=None, rim=None):
        self.c, self.p, self.s, self.style, self.t, self.talk = c, p, s, style, t, talk
        self.extra = look or {}
        self.rim = rim
        self.pen = Pen(c, t, 1.5 if style == "b1" else 0.0, width=max(4.5, s * (.075 if style == "b1" else .1)))
        self.limb = self.pen.width if style == "b1" else s * .2
        self.d = 1 if p["dir"] >= 0 else -1
        ox = x + p["x"] * s
        self.hip = (ox, ground + p["hy"] * s)
        a = math.radians(p["lean"])
        up = (math.sin(a), -math.cos(a))
        self.neck = (self.hip[0] + up[0] * TORSO * s, self.hip[1] + up[1] * TORSO * s)
        self.sh = (self.hip[0] + up[0] * (TORSO - .32) * s, self.hip[1] + up[1] * (TORSO - .32) * s)
        b = a + math.radians(p["tilt"])
        self.head_rot = math.degrees(b)
        self.head = (self.neck[0] + math.sin(b) * (1 + NECK) * s, self.neck[1] - math.cos(b) * (1 + NECK) * s)
        self.arm, self.leg = {}, {}
        abs_hands = abs_hands or {}
        for k in "lr":
            tgt = abs_hands.get(k) or (self.sh[0] + p[k + "hx"] * s, self.sh[1] + p[k + "hy"] * s)
            self.arm[k] = ik(self.sh, tgt, UPPER * s, FORE * s, p[k + "e"] or 1)
            foot = (x + p["x"] * s + p[k + "fx"] * s, ground + p[k + "fy"] * s)
            self.leg[k] = ik(self.hip, foot, THIGH * s, SHIN * s, -(p[k + "k"] or 1))

    def hand(self, k):
        return self.arm[k][1]

    def _limb(self, a, j, b):
        r = .22
        p = skia.Path()
        n = self.pen
        p.moveTo(a[0], a[1])
        p.lineTo(lerp(j[0], a[0], r) + n.j(.6), lerp(j[1], a[1], r) + n.j(.6))
        p.quadTo(j[0] + n.j(.6), j[1] + n.j(.6), lerp(j[0], b[0], r), lerp(j[1], b[1], r))
        p.lineTo(b[0], b[1])
        if self.style == "b4" and self.rim:
            self.c.drawPath(p, paint(self.rim, self.limb + self.s * .09, .55))
        self.c.drawPath(p, paint(INK if self.style == "b1" else 0xFF15131A, self.limb))

    def _glove(self, k):
        (jx, jy), (x, y) = self.arm[k]
        s, c = self.s, self.c
        ang = math.degrees(math.atan2(y - jy, x - jx))
        grip = self.extra.get(k + "grip", 0)
        if self.style == "b1":
            self.pen.oval(x, y, s * .17, s * .13, 0xFFFFFFFF, rot=ang)
            if grip == "point":
                a = math.radians(ang)
                self.pen.line((x + s * .15 * math.cos(a), y + s * .15 * math.sin(a)),
                              (x + s * .42 * math.cos(a), y + s * .42 * math.sin(a)))
            return
        side = 1 if k == "l" else -1
        fingers = [((.12, .0), (.2, .0))]
        if grip == "point":
            fingers = [((.15, -.1), (.5, -.12)), ((.15, .02), (.24, .04)), ((.12, .13), (.2, .15))]
        elif grip == "hold":
            fingers = [((.12, -.12), (.24, -.1)), ((.14, 0), (.27, .02)), ((.12, .12), (.23, .13))]
        else:
            fingers = [((.15, -.13), (.36, -.17)), ((.17, 0), (.42, 0)), ((.15, .13), (.35, .18))]
        thumb = ((0, side * .12), (.17, side * .32))
        c.save()
        c.translate(x, y)
        c.rotate(ang)
        c.scale(s, s)
        for w, col in ((.27, 0xFF15131A), (.17, 0xFFF7F5EF)):
            for f in [thumb, *fingers]:
                c.drawLine(f[0][0], f[0][1], f[1][0], f[1][1], paint(col, w))
            r = .22 if w > .2 else .17
            c.drawOval(skia.Rect.MakeLTRB(-.15 - r * .4, -r, .15 + r * .6, r), paint(col))
        c.drawLine(-.2, -.14, -.2, .14, paint(0xFF15131A, .16))
        c.drawLine(-.2, -.13, -.2, .13, paint(0xFFF7F5EF, .07))
        c.restore()

    def _foot(self, k):
        (jx, jy), (x, y) = self.leg[k]
        s = self.s
        d = self.extra.get("foot_dir") or (1 if self.p["dir"] > .15 else -1 if self.p["dir"] < -.15 else (-1 if k == "l" else 1))
        fill = 0xFFFFFFFF if self.style == "b1" else 0xFF15131A
        self.pen.oval(x + d * s * .17, y - s * .06, s * .29, s * .12, fill, rot=clamp((self.p[k + "fy"]) * -30 * d, -35, 35))

    def back(self):
        k = "r" if self.d < 0 else "l"
        self._limb(self.hip, *self.leg[k])
        self._foot(k)
        self._limb(self.sh, *self.arm[k])
        self._glove(k)
        return self

    def body(self):
        top = (lerp(self.neck[0], self.head[0], .14), lerp(self.neck[1], self.head[1], .14))
        self.c.drawLine(*self.hip, *top, paint(INK if self.style == "b1" else 0xFF15131A, self.limb))
        k = "l" if self.d < 0 else "r"
        self._limb(self.hip, *self.leg[k])
        self._foot(k)
        if self.extra.get("tie"):
            (nx, ny), s = self.neck, self.s
            sw = math.sin(self.t * 5) * .05
            self.pen.poly([(nx - .13 * s, ny + .1 * s), (nx + .13 * s, ny + .1 * s), (nx + .06 * s, ny + .3 * s),
                           (nx + (.2 + sw) * s, ny + 1.05 * s), (nx + sw * s, ny + 1.3 * s), (nx - (.2 - sw) * s, ny + 1.05 * s),
                           (nx - .06 * s, ny + .3 * s)], self.extra["tie"], width=self.pen.width * .7)
        self.draw_head()
        if self.extra.get("scarf"):
            (nx, ny), s = self.neck, self.s
            n = self.pen
            n.poly([(nx + .1 * s, ny + .1 * s), (nx + .5 * s, ny + .85 * s), (nx + .2 * s, ny + .95 * s), (nx - .05 * s, ny + .2 * s)], self.extra["scarf"])
            n.rect(nx - .42 * s, ny - .08 * s, .84 * s, .3 * s, self.extra["scarf"], r=.14 * s)
        return self

    def front(self):
        k = "l" if self.d < 0 else "r"
        self._limb(self.sh, *self.arm[k])
        self._glove(k)
        return self

    def draw(self):
        return self.back().body().front()

    def draw_head(self):
        c, s, p, e = self.c, self.s, self.p, self.extra
        c.save()
        c.translate(*self.head)
        c.rotate(self.head_rot)
        if self.style == "b1":
            self.pen.oval(0, 0, s, s, 0xFFFFFFFF)
            self.pen.oval(self.pen.j(1.5), self.pen.j(1.5), s * 1.02, s * .985, None, width=self.pen.width * .35)
        else:
            if self.rim:
                c.drawCircle(0, 0, s * 1.06, paint(self.rim, a=.8, blur=s * .12))
            c.save()
            c.clipPath(skia.Path().addCircle(0, 0, s), True)
            c.drawCircle(0, 0, s, paint(e.get("shade", 0xFFB4B6CC)))
            c.drawCircle(e.get("light", -.25) * s, -.2 * s, s * 1.02, paint(e.get("skin", 0xFFF4F1EA)))
            c.restore()
            c.drawCircle(0, 0, s, paint(0xFF15131A, s * .085))
        self._hair()
        self._face()
        c.restore()

    def _hair(self):
        s, e, n = self.s, self.extra, self.pen
        hair, w = e.get("hair", "tuft"), n.width
        ink = INK if self.style == "b1" else 0xFF15131A
        sway = math.sin(self.t * 3.1) * .05 * s

        def blob(*pts):  # mảng tóc: điểm đầu rồi các cặp (điểm kéo, điểm tới)
            p = skia.Path()
            p.moveTo(pts[0][0] * s, pts[0][1] * s)
            for a, b in zip(pts[1::2], pts[2::2]):
                p.quadTo(a[0] * s + n.j(.5), a[1] * s + n.j(.5), b[0] * s, b[1] * s)
            p.close()
            self.c.drawPath(p, paint(e.get("hair_color", ink)))
            self.c.drawPath(p, paint(ink, w))
        if hair in ("bun", "ponytail", "long"):
            fringe = ((-1.0, -.1), (-1.02, -.75), (-.5, -.92), (0, -1.25), (.5, -.92), (1.02, -.75), (1.0, -.1),
                      (.85, -.6), (.15, -.72), (-.6, -.7), (-1.0, -.1))
        if hair == "tuft":
            for a, m, b in (((-.05, -.98), (-.05, -1.42), (.42, -1.5)), ((-.12, -.97), (-.3, -1.3), (.02, -1.42))):
                n.curve((a[0] * s, a[1] * s), (m[0] * s, m[1] * s), (b[0] * s + sway, b[1] * s), width=w)
        elif hair == "spiky":
            for x in (-.6, -.3, 0, .3, .6):
                y = -math.sqrt(1 - x * x)
                n.line((x * s, y * s), (x * 1.35 * s + sway, (y - .38) * s), width=w * 1.1)
        elif hair == "short":
            blob((-.97, -.25), (-.98, -1.1), (-.1, -1.12), (.9, -1.2), (.97, -.25), (.8, -.62), (.3, -.68), (-.5, -.6), (-.97, -.25))
        elif hair == "curly":
            for i in range(9):
                a = math.radians(-172 + i * 20.5)
                n.oval(math.cos(a) * s * 1.0, math.sin(a) * s * 1.0, s * .25, s * .25, e.get("hair_color", ink), col=ink, width=w * .5)
        elif hair == "bun":
            n.oval(0, -1.25 * s, .36 * s, .33 * s, e.get("hair_color", ink), col=ink)
            blob(*fringe)
        elif hair == "ponytail":
            d = -1 if self.p["dir"] >= 0 else 1
            blob((d * .8, -.6), (d * 1.5, -.95), (d * 1.45, -.1), (d * 1.5 + sway / s, .35), (d * 1.2 + sway / s, .5), (d * 1.25, -.1), (d * .8, -.6))
            blob(*fringe)
        elif hair == "long":
            for d in (-1, 1):
                blob((d * .7, -.7), (d * 1.25, -.7), (d * 1.17, .2), (d * 1.2, .8), (d * 1.02, 1.05), (d * .8, .9), (d * .87, .4), (d * .98, 0), (d * .7, -.7))
            blob(*fringe)
        elif hair == "boss":  # đầu hói vuốt mấy sợi ngang + tóc hai bên
            for y0, y1 in ((-1.0, -1.12), (-.96, -1.02), (-.9, -.93)):
                n.curve((-.62 * s, (y0 + .22) * s), (0, (y1 - .12) * s), (.55 * s, (y0 + .16) * s), width=w * .8)
            for sg in (-1, 1):
                for k in range(3):
                    n.curve((sg * (.98 - .02 * k) * s, (-.28 + .16 * k) * s), (sg * 1.12 * s, (-.3 + .16 * k) * s),
                            (sg * 1.13 * s, (-.14 + .16 * k) * s), width=w * .8)
        acc = e.get("accent", RED)
        if e.get("hat"):  # mũ lưỡi trai
            d = 1 if self.p["dir"] >= 0 else -1
            p = skia.Path()
            p.moveTo(-.95 * s, -.48 * s)
            p.cubicTo(-.95 * s, -1.5 * s, .95 * s, -1.5 * s, .95 * s, -.48 * s)
            p.close()
            self.c.drawPath(p, paint(acc))
            self.c.drawPath(p, paint(ink, w))
            n.line((d * .3 * s, -.48 * s), (d * 1.5 * s, -.42 * s), width=w * 2.2)
        if e.get("helmet"):
            p = skia.Path()
            p.moveTo(-1.12 * s, -.42 * s)
            p.cubicTo(-1.05 * s, -1.6 * s, 1.05 * s, -1.6 * s, 1.12 * s, -.42 * s)
            p.close()
            self.c.drawPath(p, paint(0xFFFFC93C))
            self.c.drawPath(p, paint(ink, w))
            n.line((-1.25 * s, -.42 * s), (1.25 * s, -.42 * s), width=w * 1.6)

    def _face(self):
        c, s, p, n = self.c, self.s, self.p, self.pen
        dx = p["dir"] * .3 * s
        gaze = p["look"] * .1 * s
        eh = .2 * p["eye"] * s
        blink = ((self.t + 1.3) % 3.1) < .12 and p["eye"] > .6 and not self.extra.get("noblink")
        ink = paint(0xFF15131A)
        ey = -.12 * s
        for sg in (-1, 1):
            ex = dx + sg * .3 * s * (1 - .22 * abs(p["dir"])) + gaze
            if blink or p["eye"] < .2:
                c.drawLine(ex - .1 * s, ey, ex + .1 * s, ey, paint(0xFF15131A, n.width * .9))
            elif self.extra.get("hollow"):  # mắt đen loang, đốm đỏ
                c.drawOval(skia.Rect.MakeLTRB(ex - .19 * s, ey - eh * 1.15, ex + .19 * s, ey + eh * 1.15), ink)
                c.drawCircle(ex, ey, .06 * s, paint(0xFFFF3B2F))
            elif p["eye"] > 1.2:  # trợn mắt: lòng trắng to, con ngươi nhỏ
                r = .2 * s * p["eye"] / 1.3
                c.drawOval(skia.Rect.MakeLTRB(ex - r * .85, ey - r, ex + r * .85, ey + r), paint(0xFFFFFFFF))
                c.drawOval(skia.Rect.MakeLTRB(ex - r * .85, ey - r, ex + r * .85, ey + r), paint(0xFF15131A, n.width * .75))
                c.drawCircle(ex + p["look"] * .07 * s, ey, .07 * s, ink)
            else:
                c.drawOval(skia.Rect.MakeLTRB(ex - .085 * s, ey - eh, ex + .085 * s, ey + eh), ink)
                if p["eye"] < .6:
                    c.drawLine(ex - .15 * s, ey - eh, ex + .15 * s, ey - eh, paint(0xFF15131A, n.width * .8))
            by = ey - (.36 + p["by"] * .55) * s
            sl = p["brow"] * .2 * s * sg
            n.line((ex - .15 * s, by + sl), (ex + .15 * s, by - sl), width=n.width * .95)
        if self.extra.get("glasses"):
            for sg in (-1, 1):
                ex = dx + sg * .3 * s * (1 - .22 * abs(p["dir"]))
                n.rect(ex - .24 * s, ey - .22 * s, .48 * s, .44 * s, r=.1 * s, width=n.width * .7)
            n.line((dx - .06 * s, ey), (dx + .06 * s, ey), width=n.width * .7)
        if self.extra.get("beard"):
            bd = skia.Path()
            bd.moveTo(dx - .55 * s, .5 * s)
            bd.cubicTo(dx - .5 * s, 1.45 * s, dx + .5 * s, 1.45 * s, dx + .55 * s, .5 * s)
            bd.quadTo(dx, .95 * s, dx - .55 * s, .5 * s)
            c.drawPath(bd, paint(0xFFD9DADF))
            c.drawPath(bd, paint(0xFF15131A, n.width * .8))
        if self.extra.get("mustache"):
            for sg in (-1, 1):
                n.curve((dx, .2 * s), (dx + sg * .22 * s, .1 * s), (dx + sg * .36 * s, .3 * s), width=n.width * 1.7)
        if p.get("tears"):
            for i in range(4):
                u = (self.t * 1.3 + i * .25) % 1
                sg = -1 if i % 2 else 1
                c.drawOval(skia.Rect.MakeXYWH(dx + sg * (.32 + .2 * u) * s - .07 * s, (.05 + .75 * u) * s, .14 * s, .2 * s), paint(0xFF6DB9EC, a=p["tears"]))
        # miệng
        mx, my = dx * 1.1, .42 * s
        mo = max(p["mo"], self.talk * .5)
        mw, mc = p["mw"] * s * (1 - .15 * self.talk), p["mc"] * .3 * s
        path = skia.Path()
        path.moveTo(mx - mw, my - mc * .5)
        if mo > .05:
            h = mo * s
            path.cubicTo(mx - mw * .6, my + mc * .55 - h * .42, mx + mw * .6, my + mc * .55 - h * .42, mx + mw, my - mc * .5)
            path.cubicTo(mx + mw * 1.05, my + mc * .4 + h * .85, mx - mw * 1.05, my + mc * .4 + h * .85, mx - mw, my - mc * .5)
            c.drawPath(path, paint(0xFF2A1518 if self.style == "b4" else 0xFFFFFFFF))
            if self.style == "b1" and mo > .25:
                c.save()
                c.clipPath(path, True)
                c.drawOval(skia.Rect.MakeLTRB(mx - mw * .6, my + h * .22, mx + mw * .6, my + h * .95), paint(0xFFEB7A6E))
                c.restore()
            c.drawPath(path, paint(0xFF15131A, n.width * .9))
        else:
            path.quadTo(mx, my + mc, mx + mw, my - mc * .5)
            c.drawPath(path, paint(0xFF15131A, n.width))
            if self.extra.get("teeth"):
                path = skia.Path()
                path.moveTo(mx - mw, my - mc * .5)
                path.quadTo(mx, my - mc * .05, mx + mw, my - mc * .5)
                path.quadTo(mx, my + mc * 1.5, mx - mw, my - mc * .5)
                c.drawPath(path, paint(0xFFFFFFFF))
                c.save()
                c.clipPath(path, True)
                for i in range(-4, 5):
                    c.drawLine(mx + i * mw * .22, my - mc, mx + i * mw * .22, my + mc, paint(0xFF15131A, n.width * .45))
                c.restore()
                c.drawPath(path, paint(0xFF15131A, n.width * .9))
        for i in range(int(round(p["sweat"] * 3))):  # mồ hôi chảy
            u = (self.t * .9 + i * .37) % 1
            sx = (.8 if i % 2 else -.78) * s
            sy = (-.55 + u * .75) * s
            d = skia.Path()
            d.moveTo(sx, sy - .15 * s)
            d.cubicTo(sx + .13 * s, sy + .06 * s, sx + .06 * s, sy + .14 * s, sx, sy + .14 * s)
            d.cubicTo(sx - .06 * s, sy + .14 * s, sx - .13 * s, sy + .06 * s, sx, sy - .15 * s)
            c.drawPath(d, paint(0xFF9FD4F2, a=1 - u * .6))
            c.drawPath(d, paint(0xFF15131A, n.width * .5, a=1 - u * .6))


# --------------------------------------------------------------------------- phụ đề, giấy

def split_caption(sentence, words, max_chars=22):
    """Tách câu thành từng dòng ngắn, mỗi chữ kèm giây bắt đầu. words: [(chữ, bắt đầu, dài)]."""
    toks = sentence.split()
    n = len(toks)
    if len(words) == n:
        st = [w[1] for w in words]
    else:
        st = [words[min(len(words) - 1, int(i * len(words) / n))][1] for i in range(n)]
    lines, cur = [], []
    for w, s in zip(toks, st):
        if cur and len(" ".join(x[0] for x in cur)) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = []
        cur.append((w, s))
        if w[-1] in ".!?:," and len(" ".join(x[0] for x in cur)) >= 8:
            lines.append(cur)
            cur = []
    if cur:
        if lines and len(cur) <= 2 and lines[-1][-1][0][-1] not in ".!?" and len(" ".join(x[0] for x in lines[-1] + cur)) <= max_chars + 8:
            lines[-1] += cur
        else:
            lines.append(cur)
    return lines


def caption(c, lines, t, y, style, width=W, screen=0):
    """width: bề ngang dành cho chữ (video ngang rộng hơn). screen: bề ngang khung hình nếu khác width."""
    cur = None
    for ln in lines:
        if t >= ln[0][1] - .06:
            cur = ln
    if not cur:
        return
    name, size = ("hand", 82) if style == "b1" else ("round", 74)
    if width > W:
        size -= 12
    while text_width(" ".join(w for w, _ in cur), name, size) > width - 170:
        size -= 3
    sp = text_width(" ", name, size)
    x = ((screen or width) - text_width(" ".join(w for w, _ in cur), name, size)) / 2
    for i, (w, s) in enumerate(cur):
        on = t >= s - .03 and (i == len(cur) - 1 or t < cur[i + 1][1] - .03)
        if style == "b1":
            text(c, w, x, y, size, name, RED if on else 0xFF4A504B, "l", bold=1.5)
        else:
            text(c, w, x, y, size, name, 0xFFFFD628 if on else 0xFFFFF8EC, "l", outline=8)
        x += text_width(w, name, size) + sp


def paper(c, cache):
    def draw(k):
        k.clear(0xFFFDFDFC)
        g = paint(0x124C5A69, 1.4)
        for x in range(27, W, 54):
            k.drawLine(x, 0, x, H, g)
        for y in range(27, H, 54):
            k.drawLine(0, y, W, y, g)
    c.drawImage(static_layer(cache, "paper", draw), 0, 0)
