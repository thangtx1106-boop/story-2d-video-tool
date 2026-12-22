"""Hai đoạn mẫu người que: B1 "Năm phút của sếp" và B4 "Cuộc gọi lúc nửa đêm".

  python stickman_demo.py <thư mục giọng> <b1|b4> <file ra>          dựng cả đoạn
  python stickman_demo.py <thư mục giọng> <b1|b4> <file ra.png> 1.2 5 ...   xuất vài khung để xem

Thư mục giọng có <mã câu>.mp3 và words.json (mốc từng chữ của edge-tts).
"""
import json
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import app
from stickman import *  # noqa: F403

CACHE = {}
SR = 44100
YEL, GRN, BLU, SKYB = 0xFFFFE08A, 0xFF7CC48A, 0xFF8FC7E8, 0xFFBFE3F5
BLACK = 0xFF15131A
CORAL = 0xFFFF5A47


def shake(t, t0, amp, d=.4):
    if t < t0 or t > t0 + d:
        return 0.0, 0.0
    k = amp * (1 - (t - t0) / d)
    return k * math.sin(t * 91), k * math.cos(t * 77)


# =========================================================================== B1

def clock(n, x, y, r, hh, mm, fill=0xFFFFFFFF, ringing=0.0):
    n.oval(x, y, r, r, fill)
    for i in range(12):
        a = math.radians(i * 30)
        n.line((x + r * .8 * math.sin(a), y - r * .8 * math.cos(a)), (x + r * .9 * math.sin(a), y - r * .9 * math.cos(a)), width=5)
    for a, l, w, col in ((hh * 30 + mm / 2, .48, 10, INK), (mm * 6, .72, 7, RED)):
        a = math.radians(a)
        n.line((x, y), (x + r * l * math.sin(a), y - r * l * math.cos(a)), width=w, col=col)
    n.oval(x, y, 6, 6, INK)


def desk(n, x, y, w, h=300, lift=0.0):
    y -= lift
    n.poly([(x, y), (x + w, y), (x + w + 30, y + 34), (x - 30, y + 34)], 0xFFF1DDBB)
    for lx in (x + 5, x + w - 5):
        n.line((lx, y + 38), (lx, y + h))


def papers(n, x, y, count, w=190, tilt=0.0):
    rng = random.Random(4)
    for i in range(count):
        dx = rng.uniform(-14, 14) + tilt * i
        n.rect(x - w / 2 + dx, y - 21 * (i + 1), w, 21, [0xFFFFFFFF, 0xFFFFF3C4, 0xFFFFFFFF, 0xFFDCEEF8][i % 4], width=5)


def backpack(n, f, s, bounce=0.0):
    """Ba lô sau lưng, nhân vật quay mặt sang phải."""
    x, y = f.sh[0] - .62 * s, f.sh[1] + (.1 - bounce) * s
    n.rect(x - .5 * s, y, 1.02 * s, 1.55 * s, 0xFFF3B544, r=.32 * s)
    n.rect(x - .32 * s, y + .75 * s, .66 * s, .55 * s, 0xFFFFD27A, r=.12 * s, width=5)
    n.curve((x - .1 * s, y), (x, y - .25 * s), (x + .16 * s, y), width=6)


def sparks(n, x, y, r0, r1, k, count=8, col=INK, a0=0.0):
    if 0 < k < 1:
        for i in range(count):
            a = a0 + i * 2 * math.pi / count
            u = r0 + (r1 - r0) * k
            v = u + (r1 - r0) * .5 * (1 - k)
            n.line((x + u * math.cos(a), y + u * math.sin(a)), (x + v * math.cos(a), y + v * math.sin(a)), width=6, col=col)


def underline(n, x0, x1, y, k, col=RED):
    if k > 0:
        x = lerp(x0, x1, k)
        n.curve((x0, y + 4), ((x0 + x) / 2, y - 8), (x, y + 2), width=9, col=col)


def b1_1(c, t, S):
    n = Pen(c, t)
    text(c, "4 GIỜ 55", 100, 330, 150, bold=6, align="l", a=ramp(t, S.w(0) - .05, .12))
    k = ramp(t, S.w(4) - .03, .15)
    text(c, "CHIỀU THỨ SÁU", 100, 455, 104, col=RED, bold=4, align="l", a=k)
    underline(n, 100, 690, 490, ramp(t, S.w(6), .3))
    clock(n, 850, 640, 120, 4, 55 + t * .4)
    s, g = 96, 1400
    n.line((130, g + 8), (950, g + 6), width=6)
    hop = S.w(8) - .1
    p = track(t, pose(STAND, "calm", dir=.7, look=1, lhx=.35, lhy=.75, rhx=.4, rhy=.95, le=1, re=1, tilt=-6),
              (.5, .3, dict(FACES["smug"], tilt=-10)),
              (S.w(6), .3, dict(FACES["happy"], look=0, tilt=2)),
              (hop, .16, dict(hy=-2.75, lean=6)), (hop + .16, .2, dict(hy=-3.9, lfy=-.7, rfy=-.7)),
              (hop + .36, .16, dict(hy=-2.85, lfy=0, rfy=0)), (hop + .55, .25, dict(hy=-3.12, lean=0)),
              (S.w(12), .3, dict(rhx=1.5, rhy=-1.5, **FACES["happy"])))
    if t < hop:
        p["rfy"] = -.2 * max(0, math.sin(t * 13))  # nhịp chân sốt ruột
    elif t > S.w(12) + .3:
        p["rhx"] += .28 * math.sin(t * 15)
    x = 430
    f = Figure(c, p, x, g, s, "b1", t)
    air = max(0.0, math.sin((t - hop - .16) / .36 * math.pi)) if hop + .16 < t < hop + .52 else 0
    backpack(n, f, s, air * .25)
    f.draw()
    n.curve((f.sh[0] - .1 * s, f.sh[1] - .05 * s), (f.sh[0] + .5 * s, f.sh[1] + .5 * s), (f.sh[0] - .15 * s, f.sh[1] + 1.2 * s), width=6)
    c.clipRect(skia.Rect.MakeLTRB(0, 0, W, g + 4))  # tia bụi không đè lên phụ đề
    sparks(n, x, g - 10, 90, 220, (t - hop - .5) / .3, 7, a0=math.pi)


def boss_fig(c, p, x, g, s, t, talk=0.0, **kw):
    return Figure(c, p, x, g, s, "b1", t, talk, look=dict(hair="boss", tie=RED, glasses=1, **kw.pop("look", {})), **kw)


def b1_2(c, t, S):
    hit = S.w(8) - .02
    ox, oy = shake(t, hit, 20)
    c.translate(ox, oy)
    n = Pen(c, t)
    text(c, "“CHỜ CHÚT ĐÃ…”", W / 2, 350, 118, bold=4, scale=pop(t, S.w(1)) or .001)
    s, g = 90, 1420
    n.line((60, g + 8), (1020, g + 6), width=6)
    # sếp đi vào từ bên phải, mắt nhìn sang trái
    stop = S.w(4)
    u = clamp(t / stop)
    dist = 5.6 * (u - .12 * u * u) / .88
    bx = 830 + (5.6 - dist) * s
    bp = flip(pose(STAND, "smug", dir=.9, lhx=.95, lhy=1.15, rhx=1.05, rhy=1.2, le=1, re=1, lean=3))
    if u < 1:
        bp = walk(bp, dist)
    else:
        bp = track(t, dict(bp, lfx=-.5, rfx=.45),
                   (stop, .3, dict(lhy=.35, rhy=.4, lhx=-1.5, rhx=-1.6, lean=-6)),
                   (hit - .14, .13, dict(lhy=1.28, rhy=1.3, lhx=-1.85, rhx=-1.9, lean=-13)),
                   (hit + .3, .3, dict(lhx=-.7, rhx=.6, lhy=1.6, rhy=1.6, lean=4, **FACES["happy"])))
    jump = 26 * math.exp(-(t - hit) * 9) * abs(math.sin((t - hit) * 22)) if t > hit else 0
    deskx, desky, deskw = 400, 1130, 280
    # nhân vật chính
    p = track(t, pose(STAND, "happy", dir=.8, look=1, lhx=.3, lhy=.8, rhx=.5, rhy=1.9, le=1, re=1),
              (S.w(1), .25, dict(FACES["worry"], tilt=6)),
              (hit, .1, dict(FACES["shock"], hy=-3.2, lean=-14, lhx=-1.5, lhy=-.35, rhx=1.75, rhy=-.2, le=-1, re=1, tilt=-6, sweat=1)),
              (hit + .5, .4, dict(FACES["worry"], hy=-3.0, lean=5, lhx=-.2, lhy=2.3, rhx=.35, rhy=2.3, le=1)))
    f = Figure(c, p, 235, g, s, "b1", t)
    backpack(n, f, s, .3 if hit < t < hit + .15 else 0)
    f.draw()
    b = boss_fig(c, bp, bx, g, s, t)
    b.back()
    b.body()
    desk(n, deskx, desky, deskw, g - desky, 0)
    hx, hy = (b.hand("l")[0] + b.hand("r")[0]) / 2, (b.hand("l")[1] + b.hand("r")[1]) / 2
    if t < hit:
        papers(n, hx - 40, hy + 12, 9)
    else:
        papers(n, 540, desky + 14 - jump, 9)
    b.front()
    sparks(n, 540, desky - 60, 130, 260, (t - hit) / .3, 9, col=RED, a0=math.pi)


def b1_3(c, t, S):
    n = Pen(c, t, 2.0, width=11)
    talk = S.env(t)
    s = 200
    wag = math.sin(t * 11) * .14
    p = track(t, pose(STAND, "smug", dir=-.35, lhx=-1.55, lhy=.35, rhx=.9, rhy=1.7, le=-1, re=-1, tilt=-4),
              (S.w(4) - .08, .2, dict(FACES["happy"], tilt=7, lhx=-1.6, lhy=-.35)),
              (S.w(7), .25, dict(FACES["smug"], tilt=-3, brow=.3)))
    p["lhy"] += wag
    z = 1 + .05 * smooth(t / S.dur)
    c.save()
    c.translate(W / 2, 1100)
    c.scale(z, z)
    c.translate(-W / 2, -1100)
    boss_fig(c, p, 640, 960 + 6.6 * s, s, t, talk, look=dict(lgrip="point")).draw()
    c.restore()
    c.drawRect(skia.Rect.MakeLTRB(0, 1440, W, H), paint(0xFFFDFDFC))
    n.line((60, 1440), (1020, 1436), width=6)
    k = pop(t, S.w(4) - .05)
    if k:
        c.save()
        c.translate(430, 400)
        c.scale(k, k)
        b = skia.Path()
        b.moveTo(20, 130)
        b.lineTo(120, 215)
        b.lineTo(120, 125)
        n.oval(0, 0, 360, 150, YEL)
        c.drawPath(b, paint(YEL))
        n.line((28, 146), (120, 218), (118, 140))
        text(c, "5 PHÚT", 0, 40, 170, bold=7, col=RED)
        c.restore()
    k = pop(t, S.w(7) - .03)
    if k:
        text(c, "là xong!", 200, 700, 100, bold=3, scale=k, rot=-8)


def b1_4(c, t, S):
    n = Pen(c, t)
    text(c, "5 PHÚT CỦA SẾP", W / 2, 320, 112, bold=4, a=ramp(t, S.w(0) - .05, .12))
    k = pop(t, S.w(4) + .1)
    if k:
        text(c, "= 4 TIẾNG CỦA TÔI", W / 2, 455, 118, col=RED, bold=5, scale=k)
        underline(n, 170, 910, 495, ramp(t, S.w(6), .3))
    prog = smooth((t - .3) / (S.dur - .8))
    hour = 17 + 4 * prog
    clock(n, 810, 740, 125, hour % 12, (hour % 1) * 60)
    # cửa sổ: chiều -> tối
    sky = [0xFFFFD9A0, 0xFFE9A07A, 0xFF46527E, 0xFF2A3154]
    q = prog * 3
    i = min(2, int(q))
    mix = lambda a, b, u: 0xFF000000 | sum(int(lerp((a >> sh) & 255, (b >> sh) & 255, u)) << sh for sh in (0, 8, 16))
    n.rect(130, 600, 290, 330, mix(sky[i], sky[i + 1], q - i))
    c.save()
    c.clipRect(skia.Rect.MakeXYWH(134, 604, 282, 322))
    sy = 700 + 330 * prog * 1.4
    n.oval(275, sy, 48, 48, 0xFFFFB02E, width=5)
    my = 1050 - 370 * clamp(prog * 1.5 - .5)
    n.oval(300, my, 40, 40, 0xFFFFF6D6, width=5)
    if prog > .6:
        for sx, syy in ((180, 660), (230, 760), (370, 650), (380, 830), (170, 860)):
            c.drawCircle(sx, syy, 4, paint(0xFFFFFFFF, a=(prog - .6) * 2.5))
    c.restore()
    n.line((275, 600), (275, 930), width=6)
    n.line((130, 765), (420, 765), width=6)
    s, g = 92, 1430
    n.line((60, g + 8), (1020, g + 6), width=6)
    # ghế
    n.rect(215, g - 1.65 * s, 200, 24, 0xFFE8C9A0)
    for lx in (235, 395):
        n.line((lx, g - 1.65 * s + 26), (lx, g))
    n.line((222, g - 1.65 * s), (205, g - 4.0 * s))
    face = track(t, dict(FACES["calm"], sweat=0), (.6, .4, FACES["worry"]), (1.5, .5, dict(FACES["scared"], sweat=1)), (S.dur - .9, .5, FACES["tired"]))
    kx, ky = 640, g - 3.12 * s
    ty = lambda ph: 11 * max(0, math.sin(t * 27 + ph))
    p = dict(pose(SIT, hy=-1.75, lean=lerp(6, 24, prog), tilt=lerp(0, 10, prog), look=1, dir=.9, x=0), **face)
    f = Figure(c, p, 320, g, s, "b1", t, abs_hands={"l": (kx - 88, ky - 14 - ty(0)), "r": (kx - 50, ky - 12 - ty(2.4))})
    f.back().body()
    desk(n, 520, ky, 440, g - ky)
    papers(n, 865, ky + 16, 3 + int(prog * 9), 150)
    n.poly([(kx - 110, ky + 10), (kx + 45, ky + 10), (kx + 60, ky - 4), (kx - 100, ky - 4)], 0xFFDDE3EA)
    n.poly([(kx + 52, ky - 4), (kx + 100, ky - 140), (kx + 112, ky - 136), (kx + 66, ky)], 0xFFC5CFDA)
    f.front()
    for i in range(3):  # tiếng gõ phím
        u = (t * 2.2 + i / 3) % 1
        text(c, "tạch", kx - 60 + i * 46, ky - 60 - 90 * u, 40, col=0xFF7A7F86, a=1 - u, rot=-10 + 10 * i)


def bubble(c, n, x, y, w, h, label, fill, size=58, k=1.0, right=False):
    if k <= 0:
        return
    c.save()
    c.translate(x + (w if right else 0), y + h)
    c.scale(k, k)
    c.translate(-(x + (w if right else 0)), -(y + h))
    n.rect(x, y, w, h, fill, r=34, width=5)
    text(c, label, x + w / 2, y + h / 2 + size * .33, size, bold=1.5)
    c.restore()


def b1_5(c, t, S):
    n = Pen(c, t)
    text(c, "9 GIỜ TỐI", W / 2, 320, 140, bold=5, a=ramp(t, 0, .12))
    c.save()
    k = back_out(t / .4)
    c.translate(0, 500 * (1 - k))
    n.rect(255, 420, 570, 1010, 0xFF2B2E36, r=70)
    n.rect(283, 460, 514, 930, 0xFFF3F7FA, r=44, width=4)
    n.oval(355, 535, 38, 38, 0xFFFFFFFF, width=5)
    c.save()
    c.translate(355, 535)
    for sg in (-1, 1):
        c.drawCircle(sg * 12, -4, 4, paint(INK))
    n.curve((-12, 12), (0, 22), (12, 12), width=4)
    for yy in (-37, -31):
        n.curve((-20, yy + 6), (0, yy - 6), (20, yy + 6), width=3)
    c.restore()
    text(c, "Sếp", 415, 556, 60, align="l", bold=2)
    n.line((290, 595), (790, 595), width=3)
    sent = S.w(4)
    bubble(c, n, 395, 640, 370, 105, "Em gửi file ạ", 0xFFBFE6C5, k=pop(t, sent), right=True)
    if t > sent + .2:
        text(c, "21:00 đã xem", 755, 790, 40, "hand", 0xFF7A7F86, "r", a=ramp(t, S.w(6), .2))
    k = pop(t, S.w(7))
    if k:
        c.save()
        c.translate(315, 960)
        c.scale(k, k)
        n.rect(0, -110, 190, 95, 0xFFFFFFFF, r=34, width=5)
        for i in range(3):
            c.drawCircle(55 + i * 40, -62 - 14 * max(0, math.sin(t * 9 - i * .9)), 10, paint(0xFF7A7F86))
        c.restore()
    c.restore()
    # nhân vật ló đầu nhìn điện thoại
    s = 118
    p = track(t, pose(STAND, "tired", dir=-.7, look=-1, tilt=8, lean=-10),
              (sent, .3, dict(FACES["happy"], tilt=-6)), (S.w(7), .4, dict(FACES["worry"], tilt=2, sweat=.7)))
    x = lerp(1330, 985, back_out((t - .7) / .4))
    c.save()
    c.clipRect(skia.Rect.MakeLTRB(0, 0, W, 1436))
    Figure(c, p, x, 1980, s, "b1", t, look=dict()).draw()
    c.restore()
    n.line((60, 1438), (1020, 1436), width=6)


def b1_6(c, t, S):
    fall = S.w(5) + .55
    land = fall + .42
    ox, oy = shake(t, land, 26)
    c.translate(ox, oy)
    n = Pen(c, t)
    k = pop(t, .02)
    if k:
        c.save()
        c.translate(W / 2, 480)
        c.scale(k, k)
        n.rect(-440, -165, 880, 260, 0xFFFFFFFF, r=60)
        n.poly([(150, 98), (235, 175), (235, 98)], 0xFFFFFFFF, closed=False)
        text(c, "“THỨ HAI", 0, -40, 112, bold=5, col=RED, a=ramp(t, S.w(0), .1))
        text(c, "anh mới xem nhé”", 0, 60, 96, bold=2.5, a=ramp(t, S.w(2), .1))
        c.restore()
    s, g = 84, 1410
    n.line((60, g + 8), (1020, g + 6), width=6)
    x = 770
    if t < land:
        p = track(t, pose(STAND, "worry", dir=.4, look=.6, lhx=.5, lhy=.9, rhx=.95, rhy=.8, le=1, re=1, tilt=10),
                  (S.w(1) + .1, .15, dict(FACES["shock"])), (S.w(5), .25, dict(FACES["dead"], tilt=0)),
                  (S.w(5) + .3, .2, dict(lhx=-.3, rhx=.35, lhy=2.4, rhy=2.4)))
        ang = -90 * clamp((t - fall) / .42) ** 2.2
        c.save()
        c.translate(x, g - 8)
        c.rotate(ang)
        c.translate(-x, -(g - 8))
        f = Figure(c, p, x, g - 4, s, "b1", t, look=dict(noblink=1))
        f.back().body()
        if t < fall + .1:
            hx, hy = f.hand("r")
            n.rect(hx - 26, hy - 76, 58, 100, 0xFF2B2E36, r=12, width=5)
        f.front()
        c.restore()
    else:
        p = pose(STAND, "dead", dir=0, lhx=-.3, lhy=2.3, rhx=1.0, rhy=1.7, lfx=-.25, rfx=.6, look=0)
        p["rhx"] = lerp(1.7, .75, back_out((t - land) / .5))
        b = 14 * math.exp(-(t - land) * 8) * abs(math.sin((t - land) * 20))
        c.save()
        c.translate(x, g - 40 - b)
        c.rotate(-90)
        tw = .12 * math.exp(-(t - land) * 3) * math.sin((t - land) * 40)
        p["rfy"] = tw * 2
        Figure(c, p, 0, 0, s, "b1", t, look=dict(noblink=1)).draw()
        c.restore()
        # hồn bay lên
        u = clamp((t - land - .35) / 1.6)
        if u > 0:
            c.save()
            c.saveLayerAlpha(None, int(215 * min(1, u * 5)))
            gx, gy = 330 + 26 * math.sin(t * 4), 1290 - 330 * smooth(u)
            m = Pen(c, t, width=6)
            q = skia.Path()
            q.moveTo(gx - 60, gy + 95)
            q.cubicTo(gx - 85, gy - 110, gx + 85, gy - 110, gx + 60, gy + 95)
            for i in range(3):
                x1 = gx + 60 - 40 * i
                q.quadTo(x1 - 10, gy + 125, x1 - 20, gy + 98)
                q.quadTo(x1 - 30, gy + 72, x1 - 40, gy + 95)
            c.drawPath(q, paint(SKYB))
            c.drawPath(q, paint(INK, 6))
            for sg in (-1, 1):
                m.line((gx + sg * 24 - 10, gy - 10), (gx + sg * 24 + 10, gy - 10), width=6)
            m.curve((gx - 16, gy + 28), (gx, gy + 16), (gx + 16, gy + 28), width=5)
            c.restore()
            c.restore()


# =========================================================================== B4

def noise_lines(k, rng, x0, y0, x1, y1, count, col):
    for _ in range(count):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        k.drawLine(x, y, x + rng.uniform(20, 90), y + rng.uniform(-2, 2), paint(col, 4))


def ol(k, path_or_rect, fill, w=8):
    f = k.drawPath if isinstance(path_or_rect, skia.Path) else k.drawRect
    f(path_or_rect, fill if isinstance(fill, skia.Paint) else paint(fill))
    f(path_or_rect, paint(BLACK, w))


def R(x, y, w, h):
    return skia.Rect.MakeXYWH(x, y, w, h)


def poly_path(*pts):
    p = skia.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    return p


def bedroom(k):
    k.drawRect(R(0, 0, W, H), gradient(0, 0, 0, 1500, [0xFF232B52, 0xFF46548F]))
    for x in range(0, W, 120):  # giấy dán tường
        k.drawRect(R(x, 0, 56, 1330), paint(0xFF5A6AA8, a=.16))
    # cửa sổ
    ol(k, R(600, 640, 400, 430), 0xFF6B4A3C, 9)
    k.drawRect(R(632, 672, 336, 366), gradient(0, 672, 0, 1038, [0xFF11183A, 0xFF35508F]))
    k.save()
    k.clipRect(R(632, 672, 336, 366))
    k.drawCircle(870, 760, 110, paint(0xFFFFF1C2, a=.16, blur=22))
    k.drawCircle(870, 760, 52, paint(0xFFFFF1C2))
    k.drawCircle(850, 748, 9, paint(0xFFE3D19A))
    k.drawCircle(886, 778, 12, paint(0xFFE3D19A))
    rng = random.Random(3)
    x = 625
    while x < 980:
        w, h = rng.randint(44, 80), rng.randint(70, 190)
        k.drawRect(R(x, 1038 - h, w, h), paint(0xFF0E1430))
        for wy in range(1038 - h + 14, 1030, 26):
            for wx in range(x + 9, x + w - 12, 20):
                if rng.random() < .3:
                    k.drawRect(R(wx, wy, 9, 12), paint(0xFFFFC95E, a=.85))
        x += w + 3
    k.restore()
    k.drawRect(R(632, 672, 336, 366), paint(BLACK, 7))
    k.drawLine(800, 672, 800, 1038, paint(BLACK, 16))
    k.drawLine(800, 672, 800, 1038, paint(0xFF6B4A3C, 6))
    for sg, x in ((1, 575), (-1, 1025)):  # rèm
        p = skia.Path()
        p.moveTo(x, 615)
        p.lineTo(x + sg * 120, 615)
        p.cubicTo(x + sg * 110, 800, x + sg * 45, 900, x + sg * 70, 1130)
        p.lineTo(x - sg * 25, 1130)
        p.close()
        ol(k, p, 0xFF8E3B52, 8)
        for q in (30, 62):
            k.drawLine(x + sg * q, 625, x + sg * (q * .55), 1115, paint(0xFF6B2A3E, 5))
    k.drawLine(530, 612, 1070, 612, paint(BLACK, 20))
    k.drawLine(530, 612, 1070, 612, paint(0xFFB98A4A, 9))
    # sàn
    k.drawRect(R(0, 1330, W, H - 1330), gradient(0, 1330, 0, H, [0xFF5B4256, 0xFF2D2136]))
    k.drawRect(R(0, 1308, W, 30), paint(0xFF2E3765))
    k.drawLine(0, 1338, W, 1338, paint(BLACK, 7))
    for i, y in enumerate((1410, 1510, 1640, 1800)):
        k.drawLine(0, y, W, y, paint(0xFF3A2A40, 5))
        for x in range(-100 + 170 * (i % 2), W, 340):
            k.drawLine(x, y, x - 20, y + 120, paint(0xFF3A2A40, 5))


def bed_back(k):
    ol(k, skia.Path().addRRect(skia.RRect.MakeRectXY(R(-30, 1010, 130, 480), 40, 40)), 0xFF7A5142, 9)
    ol(k, R(-20, 1300, 720, 150), 0xFF7A5142, 9)
    ol(k, skia.Path().addRRect(skia.RRect.MakeRectXY(R(-20, 1215, 725, 130), 40, 40)), 0xFFE7E4F0, 9)
    ol(k, skia.Path().addRRect(skia.RRect.MakeRectXY(R(40, 1130, 190, 115), 46, 46)), 0xFFFFFFFF, 8)


def blanket(k, bump):
    p = skia.Path()
    p.moveTo(235, 1395)
    p.cubicTo(230, 1210, 300, 1185 - bump, 400, 1180 - bump)
    p.cubicTo(540, 1175, 640, 1180, 712, 1225)
    p.lineTo(720, 1420)
    p.cubicTo(600, 1450, 400, 1430, 235, 1395)
    ol(k, p, gradient(0, 1180, 0, 1430, [0xFF3F8C93, 0xFF25606B]), 9)
    for a in ((330, 1215, 300, 1380), (470, 1200, 455, 1415), (610, 1205, 620, 1420)):
        k.drawLine(*a, paint(0xFF1E4F59, 6))


def vignette(c, a=.55):
    c.drawRect(R(0, 0, W, H), radial(W / 2, 1000, 1150, [0x00000000, 0x00000000, color(0xFF05050F, a)], [0, .5, 1]))


def digits(c, s, x, y, size, a=1.0, scale=1.0):
    c.save()
    c.translate(x, y)
    c.scale(scale, scale)
    f = font("poster", size)
    w = f.measureText(s)
    c.drawString(s, -w / 2, 0, f, paint(0xFFFF2B2B, a=.75 * a, blur=22))
    c.drawString(s, -w / 2, 0, f, paint(BLACK, 12, a))
    c.drawString(s, -w / 2, 0, f, paint(0xFFFF4A3D, a=a))
    c.restore()


def phone_mini(c, x, y, h, rot, lit):
    c.save()
    c.translate(x, y)
    c.rotate(rot)
    if lit:
        c.drawCircle(0, 0, h * 1.5, paint(0xFF9BE7FF, a=.35, blur=40))
    r = skia.RRect.MakeRectXY(R(-h * .27, -h / 2, h * .54, h), h * .1, h * .1)
    c.drawRRect(r, paint(0xFF9BE7FF if lit else 0xFF2B2E36))
    c.drawRRect(r, paint(BLACK, 9))
    c.restore()


def poster(c, t, a, b, t0, t1):
    c.drawRect(R(0, 0, W, 760), gradient(0, 0, 0, 760, [0xE60A0C1C, 0xB00A0C1C, 0x000A0C1C], [0, .6, 1]))
    text(c, a, W / 2, 285, 92, "round", 0xFFFFF3DF, outline=7, a=ramp(t, t0, .15))
    if t >= t1:
        k = 1 + .12 * (1 - smooth((t - t1) / .2))
        c.save()
        c.translate(W / 2, 500)
        c.scale(k, k)
        f = font("poster", 196)
        w = f.measureText(b)
        q = min(1, (W - 130) / w)
        c.scale(q, q)
        c.drawString(b, -w / 2 + 9, 11, f, paint(BLACK, 16))
        c.drawString(b, -w / 2, 0, f, paint(BLACK, 14))
        c.drawString(b, -w / 2, 0, f, paint(CORAL))
        c.restore()


def b4_1(c, t, S):
    ring = S.w(6) - .05
    on = t > ring
    buzz = math.sin(t * 95) if on and (t - ring) % 1.0 < .62 else 0
    z = 1 + .05 * t / S.dur
    c.save()
    c.translate(W / 2, 1150)
    c.scale(z, z)
    c.translate(-W / 2, -1150)
    c.drawImage(static_layer(CACHE, "bedroom", bedroom), 0, 0)
    bed_back(c)
    s = 86
    p = track(t, pose(STAND, "tired", hy=-.0, x=0, lean=-28, tilt=10, dir=.5, look=0, eye=.1, lhx=-.2, lhy=1.7, rhx=.9, rhy=1.6, le=-1, re=1),
              (.55, .5, dict(eye=.6)),
              (ring, .13, dict(FACES["shock"], lean=4, tilt=0, look=1, dir=.7, lhx=-.9, lhy=1.6, rhx=1.0, rhy=.2)),
              (ring + .5, .4, dict(FACES["scared"], lean=20, tilt=6, rhx=2.0, rhy=.9)))
    f = Figure(c, p, 330, 1262, s, "b4", t, rim=0xFF9BE7FF if on else None, look=dict(noblink=1))
    f.leg = {k: ((330, 1262), (330, 1262)) for k in "lr"}
    f._limb(f.sh, *f.arm["l"])
    f._glove("l")
    c.drawLine(*f.hip, *f.neck, paint(BLACK, f.limb))
    f.draw_head()
    blanket(c, 0)
    # tủ đầu giường + đồng hồ
    ol(c, R(760, 1190, 250, 260), 0xFF8A5A3E, 9)
    ol(c, R(735, 1165, 300, 34), 0xFFA66F4C, 9)
    ol(c, R(785, 1235, 200, 85), 0xFF9C6747, 6)
    c.drawCircle(885, 1277, 10, paint(BLACK))
    ol(c, skia.Path().addRRect(skia.RRect.MakeRectXY(R(880, 1075, 145, 88), 16, 16)), 0xFF23202C, 8)
    f2 = font("poster", 52)
    if (t * 2) % 1 < .6 or on:
        c.drawString("00:00", 898, 1138, f2, paint(0xFFFF4A3D, a=.9, blur=8))
    c.drawString("00:00", 898, 1138, f2, paint(0xFFFF6A5D))
    phone_mini(c, 805 + buzz * 5, 1146, 112, 90 + buzz * 3, on)
    if on:
        for i in range(3):
            u = (t * 1.6 + i / 3) % 1
            for sg in (-1, 1):
                c.drawArc(R(805 - 90 - 50 * u, 1140 - 90 - 50 * u, 180 + 100 * u, 180 + 100 * u), -90 + sg * 45 - 18, 36, False, paint(0xFFBFF0FF, 7, 1 - u))
    f._limb(f.sh, *f.arm["r"])
    f._glove("r")
    c.restore()
    vignette(c)
    poster(c, t, "ĐỪNG BAO GIỜ", "NGHE CUỘC GỌI NÀY", .0, .18)


def b4_2(c, t, S):
    c.drawRect(R(0, 0, W, H), gradient(0, 0, 0, H, [0xFF161B3A, 0xFF39447C]))
    c.drawCircle(540, 900, 640, paint(0xFF7FC9F0, a=.22, blur=120))
    ring = (t % 1.0) < .6
    j = math.sin(t * 95) * 5 if ring else 0
    z = 1 + .1 * smooth((t - S.w(6)) / .5)
    c.save()
    c.translate(540 + j, 900)
    c.scale(z, z)
    c.rotate(j * .12 - 3)
    # cánh tay + bàn tay phía sau
    c.drawLine(80, 1100, 60, 520, paint(BLACK, 105))
    for w, col in ((190, BLACK), (166, 0xFFF7F5EF)):
        c.drawLine(40, 470, 40, 300, paint(col, w * 1.25))
    body = skia.RRect.MakeRectXY(R(-265, -520, 530, 960), 70, 70)
    c.drawRRect(body, paint(0xFF23252F))
    c.drawRRect(body, paint(BLACK, 14))
    scr = skia.RRect.MakeRectXY(R(-235, -488, 470, 896), 48, 48)
    c.drawRRect(scr, gradient(0, -490, 0, 410, [0xFF24407A, 0xFF101A3C]))
    text(c, "Cuộc gọi đến", 0, -402, 44, "round", 0xFFBFD4F5)
    a = pop(t, S.w(5) - .1)
    text(c, "SỐ CỦA TÔI", 0, -300, 74, "round", 0xFFFFFFFF, scale=max(.001, a))
    for i in range(2):
        u = (t * 1.0 + i / 2) % 1
        c.drawCircle(0, -70, 130 + 70 * u, paint(0xFF9BE7FF, 6, (1 - u) * .8))
    evil = t > S.w(7) + .22
    c.save()
    c.translate(0, -70)
    c.drawCircle(0, 0, 134, paint(0xFF4B5E9A if not evil else 0xFF7A1F2B))
    c.clipPath(skia.Path().addCircle(0, 0, 134), True)
    p = pose(STAND, "grin" if evil else "calm", tilt=12 * smooth((t - S.w(7) - .22) / .3) if evil else 0)
    f = Figure(c, p, 0, (3.12 + TORSO + 1.12) * 98 + 4, 98, "b4", t, look=dict(hollow=evil, teeth=evil, noblink=1))
    f.draw_head()
    c.restore()
    c.drawCircle(0, -70, 134, paint(BLACK, 9))
    for x, col, rot in ((-120, 0xFFE5484D, 135), (120, 0xFF3FBF6B, 0)):
        k = 1 + (.08 * math.sin(t * 12) if x > 0 else 0)
        c.save()
        c.translate(x, 265)
        c.scale(k, k)
        c.drawCircle(0, 0, 62, paint(col))
        c.drawCircle(0, 0, 62, paint(BLACK, 8))
        c.rotate(rot)
        c.drawArc(R(-30, -34, 66, 66), 95, 85, False, paint(0xFFFFFFFF, 15))
        c.restore()
    c.restore()
    for y, fx in ((180, 1), (40, 1), (-90, 1)):  # ngón tay ôm mép trái, ngón cái mép phải
        for w, col in ((78, BLACK), (58, 0xFFF7F5EF)):
            c.drawLine(262 + j, 900 + y, 318 + j, 896 + y, paint(col, w))
    for w, col in ((92, BLACK), (72, 0xFFF7F5EF)):
        c.drawLine(842 + j, 1180, 800 + j, 1010, paint(col, w))
    vignette(c, .7)


def wallback(k):
    k.drawRect(R(0, 0, W, H), gradient(0, 0, 0, H, [0xFF20284F, 0xFF4A5894]))
    for x in range(0, W, 180):
        k.drawRect(R(x, 0, 84, H), paint(0xFF6476B5, a=.15))


def closeup(c, t, S, p, talk=0.0, rim=0xFF9BE7FF, s=270, wave=0.0, shadow=0.0):
    c.drawImage(static_layer(CACHE, "wall", wallback), 0, 0)
    if shadow > 0:  # bóng người sau lưng nhô lên dần
        x = lerp(1250, 860, shadow)
        c.drawCircle(x, 690, 170, paint(0xFF0B0D1E, a=.8, blur=14))
        c.drawLine(x, 850, x, 1700, paint(0xFF0B0D1E, 70, .8, blur=14))
        c.drawLine(x, 960, x - 190, 1250, paint(0xFF0B0D1E, 46, .8, blur=14))
        for sg in (-1, 1):
            c.drawCircle(x - 20 + sg * 48, 670, 11, paint(0xFFFF3B2F, a=clamp(shadow * 2 - 1)))
    tr = math.sin(t * 47) * 3.5
    g = 1010 + 6.6 * s
    f = Figure(c, p, 470 + tr, g, s, "b4", t, talk, rim=rim, look=dict(noblink=1, rgrip="hold", lgrip="hold"),
               abs_hands={"r": (470 + tr + 1.02 * s, g - (3.12 + TORSO + .75) * s)})
    f.back()
    f.body()
    hx, hy = f.hand("r")
    phone_mini(c, hx - 22, hy - 60, 330, 12, False)
    f.front()
    if wave > 0:
        for i in range(3):
            u = (t * 1.8 + i / 3) % 1
            c.drawArc(R(hx - 30 - 90 * u - 60, hy - 130 - 90 * u - 60, 180 * u + 120, 180 * u + 120), -55, 90, False, paint(CORAL, 11, (1 - u) * wave))
    return f


def b4_3(c, t, S):
    z = 1 + .07 * t / S.dur
    c.save()
    c.translate(500, 900)
    c.scale(z, z)
    c.translate(-500, -900)
    p = track(t, pose(STAND, "worry", dir=.25, look=.7, sweat=.4, re=1, tilt=4),
              (S.w(5), .15, dict(FACES["shock"], look=.9)), (S.w(7), .3, dict(FACES["scared"], sweat=1, tilt=-3)),
              (S.w(8), .3, dict(look=-.8)), (S.w(9), .2, dict(look=.8)))
    p["hy"] += .02 * math.sin(t * 16)
    closeup(c, t, S, p, wave=1.0, shadow=0)
    c.restore()
    vignette(c, .75)


def b4_4(c, t, S):
    z = 1.08 + .14 * t / S.dur
    c.save()
    ox, oy = shake(t, S.w(0), 16, .5)
    c.translate(500 + ox, 900 + oy)
    c.scale(z, z)
    c.translate(-500, -900)
    p = track(t, pose(STAND, "scared", dir=.25, look=.8, sweat=1, re=1),
              (S.w(0), .1, dict(FACES["shock"], tilt=-6)), (S.w(3) - .4, .3, dict(FACES["scared"], look=-.6, tilt=3)),
              (S.w(6), .3, dict(look=1, eye=1.45)))
    closeup(c, t, S, p, wave=.4 + S.env(t), shadow=smooth((t - .6) / (S.dur - 1)))
    c.restore()
    vignette(c, .8)
    if t > S.w(3) - .05:
        left = 10 - max(0, t - S.w(3)) * 1.0
        digits(c, f"00:00:{int(math.ceil(left)):02d}", W / 2, 420, 170, scale=pop(t, S.w(3) - .05) * (1 + .05 * max(0, 1 - ((t - S.w(3)) % 1) * 5)))
    else:
        text(c, "“ĐỪNG MỞ CỬA!”", W / 2, 400, 104, "round", CORAL, outline=11, scale=pop(t, .05) or .001)


def hall(k):
    k.drawRect(R(0, 0, W, H), paint(0xFF2A3360))
    ol(k, poly_path((0, 0), (270, 330), (270, 1290), (0, 1700)), gradient(0, 0, 270, 0, [0xFF1B2146, 0xFF3A477F]), 7)
    ol(k, poly_path((W, 0), (810, 330), (810, 1290), (W, 1700)), gradient(W, 0, 810, 0, [0xFF1B2146, 0xFF3A477F]), 7)
    ol(k, R(270, 330, 540, 960), 0xFF4C5A97, 7)
    ol(k, poly_path((0, 0), (270, 330), (810, 330), (W, 0)), 0xFF1D2347, 7)
    ol(k, poly_path((0, 1700), (270, 1290), (810, 1290), (W, 1700), (W, H), (0, H)), gradient(0, 1290, 0, H, [0xFF5E4359, 0xFF2A1E33]), 7)
    for x in (150, 380, 540, 700, 930):
        k.drawLine(540 + (x - 540) * .55, 1290, 540 + (x - 540) * 1.75, H, paint(0xFF3A2A40, 5))
    for sg in (-1, 1):  # tranh treo hai bên
        x = 540 + sg * 400
        q = 540 + sg * 330
        ol(k, poly_path((x + sg * 30, 640), (q, 690), (q, 900), (x + sg * 30, 905)), 0xFFB98A4A, 7)
        ol(k, poly_path((x + sg * 15, 675), (q + sg * 14, 712), (q + sg * 14, 878), (x + sg * 15, 872)), 0xFF6F83B4, 4)


def door(c, x, y, w, h, jx=0.0, knob=0.0):
    ol(c, R(x - 26, y - 26, w + 52, h + 26), 0xFF5A3A30, 9)
    c.save()
    c.translate(jx, 0)
    ol(c, R(x, y, w, h), gradient(x, 0, x + w, 0, [0xFF9A6446, 0xFF7C4C38]), 9)
    for yy, hh in ((.07, .36), (.52, .38)):
        for i in range(2):
            r = R(x + w * (.1 + .43 * i), y + h * yy, w * .37, h * hh)
            c.drawRect(r, paint(0xFF6A3F30))
            c.drawRect(r, paint(BLACK, 6))
    c.drawCircle(x + w / 2, y + h * .24, w * .035, paint(0xFFFFD98A))
    c.drawCircle(x + w / 2, y + h * .24, w * .035, paint(BLACK, 6))
    kx, ky = x + w * .88, y + h * .475
    c.save()
    c.translate(kx, ky)
    c.drawCircle(0, 0, w * .055, paint(0xFFE0B04E))
    c.drawCircle(0, 0, w * .055, paint(BLACK, 7))
    c.rotate(knob)
    for ww, col in ((w * .075, BLACK), (w * .045, 0xFFFFD27A)):
        c.drawLine(0, 0, -w * .15, 0, paint(col, ww))
    c.restore()
    c.restore()


KNOCKS = (.62, 1.05, 1.48)


def b4_5(c, t, S):
    one = S.w(6)
    kn = [one + k for k in KNOCKS]
    hits = [math.exp(-(t - k) * 13) for k in kn if t >= k]
    hit = max(hits, default=0)
    c.save()
    z = 1 + .10 * smooth(t / S.dur) + .02 * hit
    c.translate(540 + 12 * hit * math.sin(t * 80), 900)
    c.scale(z, z)
    c.translate(-540, -900)
    c.drawImage(static_layer(CACHE, "hall", hall), 0, 0)
    door(c, 385, 520, 310, 766, 7 * hit * math.sin(t * 120))
    # ánh sáng dưới khe cửa + hai bóng chân
    c.drawRect(R(385, 1276, 310, 13), paint(0xFFFFE9A8))
    c.drawPath(poly_path((388, 1290), (692, 1290), (860, 1560), (220, 1560)), gradient(0, 1290, 0, 1560, [0x88FFE9A8, 0x00FFE9A8]))
    k = smooth((t - S.w(5) + .1) / .45)
    if k > 0:
        for x in (478, 602):
            dx = (1 - k) * 160
            c.save()
            c.clipRect(R(388, 1270, 304, 300))
            c.drawRect(R(x - 34 + dx, 1274, 68, 17), paint(0xFF0B0A12))
            c.restore()
            c.drawPath(poly_path((x - 34 + dx * .8, 1291), (x + 34 + dx * .8, 1291), (540 + (x + 52 - 540) * 2 + dx, 1550), (540 + (x - 52 - 540) * 2 + dx, 1550)),
                       gradient(0, 1290, 0, 1560, [color(0xFF0B0A12, .85 * k), 0x000B0A12]))
    for kk in kn:  # vòng rung khi gõ
        u = (t - kk) / .4
        if 0 < u < 1:
            c.drawCircle(540, 760, 90 + 230 * u, paint(0xFFFFF3DF, 12 * (1 - u) + 2, 1 - u))
    c.restore()
    # nhân vật đứng quay lưng ở tiền cảnh, giật mình lùi lại
    s = 128
    p = track(t, pose(STAND, "scared", lhx=-.75, rhx=.8, lhy=2.2, rhy=2.1, lean=0, x=0),
              (S.w(4), .15, dict(lean=-2)), (S.w(5), .25, dict(lhx=-1.1, lhy=1.6, rhx=1.0, rhy=1.5, x=-.12)),
              (kn[0], .1, dict(hy=-3.35, lhx=-1.5, lhy=.2, rhx=1.5, rhy=.2, x=-.35, lean=-6)),
              (kn[0] + .25, .2, dict(hy=-2.9)), (kn[2], .1, dict(hy=-3.2, x=-.5, lean=-9)))
    p["x"] += .012 * math.sin(t * 41)
    f = Figure(c, p, 290, 1700, s, "b4", t, rim=0xFFFFE9A8)
    f._face = lambda: None  # nhìn từ phía sau
    f.draw()
    vignette(c, .75)
    for i, word in ((4, "3"), (5, "2"), (6, "1")):
        t0 = S.w(i) - .03
        t1 = S.w(i + 1) - .1 if i < 6 else kn[0] - .02
        if t0 <= t < t1:
            u = t - t0
            digits(c, word, W / 2, 470, 330, a=1, scale=1 + .5 * (1 - smooth(u / .16)))
    for i, kk in enumerate(kn):
        if t >= kk:
            k = pop(t, kk, .18)
            text(c, "CỐC!", (230, 545, 850)[i], (330, 460, 330)[i], 136, "round", 0xFFFFF3DF, outline=13, scale=k, rot=(-10, 4, 11)[i])


def b4_6(c, t, S):
    c.save()
    z = 1 + .06 * t / S.dur
    c.translate(540, 900)
    c.scale(z, z)
    c.translate(-540, -900)
    c.drawRect(R(0, 0, W, H), gradient(0, 0, 0, H, [0xFF232B52, 0xFF46548F]))
    c.drawRect(R(0, 1440, W, 480), gradient(0, 1440, 0, H, [0xFF5B4256, 0xFF2D2136]))
    c.drawLine(0, 1440, W, 1440, paint(BLACK, 8))
    turn = S.w(7)
    jig = -24 * abs(math.sin((t - turn) * 11)) if t > turn else 0
    door(c, 560, 460, 440, 980, 3 * math.sin(t * 60) if t > turn else 0, jig)
    c.drawRect(R(560, 1428, 440, 12), paint(0xFFFFE9A8))
    for x in (690, 850):
        c.drawRect(R(x, 1426, 70, 15), paint(0xFF0B0A12))
    s = 104
    p = track(t, pose(STAND, "worry", dir=.8, look=1, lean=10, lhx=.5, lhy=1.6, rhx=1.7, rhy=.2, le=1, re=1, lfx=-.8, rfx=.6, x=0),
              (S.w(5), .2, dict(FACES["shock"])), (S.w(8), .15, dict(FACES["scared"], sweat=1, lean=-10, lhx=.62, lhy=-.75, rhx=.95, rhy=-.6)))
    if t > S.w(8):
        d = min(1.5, (t - S.w(8)) * 1.5)
        q = walk(p, -d, .6, .25)
        p.update({k: q[k] for k in ("lfx", "lfy", "rfx", "rfy")})
        p["x"] = -d * .7
    Figure(c, p, 345, 1560, s, "b4", t, rim=0xFFFFE9A8, look=dict(noblink=1)).draw()
    for i in range(3):  # giọng nói vọng qua cửa
        u = (t * 1.3 + i / 3) % 1
        c.drawArc(R(700 - 260 * u, 700 - 160 * u, 160 + 260 * u, 200 + 320 * u), 140, 80, False, paint(CORAL, 11, (1 - u) * ramp(t, S.w(5), .3)))
    c.restore()
    vignette(c, .75)


def b4_7(c, t, S):
    end = S.dur - 1.75
    lunge = end - .28
    if t >= end:
        c.clear(0xFF07070D)
        u = t - end
        text(c, "THỨ GÌ ĐANG Ở NGOÀI?", W / 2, 800, 78, "round", 0xFFFFF3DF, a=ramp(u, .1, .2))
        k = 1 + .12 * (1 - smooth((u - .45) / .2))
        if u > .45:
            text(c, "XEM TẬP 2", W / 2, 1090, 220, "poster", CORAL, scale=k)
        return
    c.clear(0xFF07070D)
    r = 440
    c.save()
    c.clipPath(skia.Path().addCircle(W / 2, 880, r), True)
    c.drawRect(R(0, 0, W, H), gradient(0, 440, 0, 1320, [0xFF20305A, 0xFF6C7DAE]))
    for i, x in enumerate((-1, 1)):  # hành lang cong qua mắt thần
        p = skia.Path()
        p.moveTo(540 + x * 460, 400)
        p.quadTo(540 + x * 170, 880, 540 + x * 460, 1360)
        c.drawPath(p, paint(0xFF35457A))
        c.drawPath(p, paint(BLACK, 8))
    c.drawOval(R(150, 1140, 780, 420), paint(0xFF5B4256))
    c.drawOval(R(150, 1140, 780, 420), paint(BLACK, 8))
    fl = .55 if (t * 7.3) % 1 < .14 or (t * 3.1) % 1 < .08 else 1
    c.drawOval(R(470, 455, 140, 40), paint(0xFFFFF1C2, a=fl))
    s = 118 + 14 * t / S.dur
    look_up = S.w(4) - .1
    p = track(t, pose(STAND, "worry", eye=1, dir=0, tilt=0, lhx=-.6, rhx=.6, lhy=1.6, rhy=1.6),
              (look_up, .12, dict(FACES["grin"], tilt=16)))
    ev = t > look_up
    if ev:
        p["tilt"] += 3 * math.sin(t * 30)
    y = 1540
    if t > lunge:
        q = smooth((t - lunge) / .26)
        s = lerp(s, 640, q)
        y = lerp(y, 880 + 6.6 * 640, q)
    Figure(c, p, 540, y, s, "b4", t, S.env(t) if not ev else 0, rim=CORAL if ev else None,
           look=dict(hollow=ev, teeth=ev, noblink=1, shade=0xFFB4B6CC)).draw()
    c.drawRect(R(0, 0, W, H), radial(W / 2, 880, r, [0, 0, 0xE607070D], [0, .62, 1]))
    c.restore()
    c.drawCircle(W / 2, 880, r + 8, paint(0xFFB98A4A, 26))
    c.drawCircle(W / 2, 880, r + 24, paint(BLACK, 8))
    if fl < 1:
        c.drawRect(R(0, 0, W, H), paint(0xFF000000, a=.3))


# =========================================================================== lời, tiếng, dựng

STORIES = {
    "b1": dict(captions=1590, music=("normal", .10), shots=[
        (b1_1, "Bốn giờ năm lăm, chiều thứ Sáu. Tôi đã đeo ba lô sẵn.", .12),
        (b1_2, "Thì sếp bước tới, đặt lên bàn một chồng hồ sơ.", .35),
        (b1_3, "Em xem giúp anh, năm phút là xong!", .1),
        (b1_4, "Năm phút của sếp, là bốn tiếng của tôi.", .55),
        (b1_5, "Chín giờ tối, tôi gửi xong. Sếp nhắn lại đúng một câu:", .1),
        (b1_6, "Thứ Hai anh mới xem nhé.", 2.3)]),
    "b4": dict(captions=1590, music=("horror", .24), shots=[
        (b4_1, "Đúng nửa đêm, điện thoại tôi đổ chuông.", .25),
        (b4_2, "Số gọi đến, là số của chính tôi.", .4),
        (b4_3, "Đầu dây bên kia là giọng tôi, đang thở gấp:", 0),
        (b4_4, "Đừng mở cửa! Mười giây nữa, nó sẽ gõ.", .1),
        (b4_5, "Tôi nhìn ra cửa. Ba. Hai. Một.", 1.25),
        (b4_6, "Rồi từ ngoài cửa, tôi nghe thấy giọng của chính mình:", .1),
        (b4_7, "Mở cửa cho tôi với.", 2.3)]),
}
FX = {"b4_4": "highpass=f=420,lowpass=f=3100,acompressor=threshold=0.05:ratio=6:makeup=3,volume=1.1",
      "b4_7": "lowpass=f=1500,aecho=0.8:0.6:45|90:0.35|0.2,volume=1.5"}


class Shot:
    def __init__(self, vdir, name, fn, line, extra, words):
        self.name, self.fn, self.line, self.words = name, fn, line, words
        fx = ["-af", FX[name]] if name in FX else []
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{vdir}/{name}.mp3", *fx, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        a = np.frombuffer(raw, np.float32)
        end = words[-1][1] + words[-1][2] + .3  # bỏ khoảng lặng dài ở cuối câu
        self.audio = a[: int(end * SR)].copy()
        n = min(len(self.audio), int(.05 * SR))
        self.audio[-n:] *= np.linspace(1, 0, n)
        self.frames = round((end + extra) * FPS)
        self.dur = self.frames / FPS
        hop = SR // 100
        rms = np.sqrt([np.mean(self.audio[i:i + hop] ** 2) for i in range(0, len(self.audio) - hop, hop)])
        self.rms = rms / (rms.max() + 1e-9)
        self.lines = split_caption(line, words)

    def w(self, i):
        return self.words[i][1]

    def env(self, t):
        i = int(t * 100)
        return float(min(1, self.rms[max(0, i - 2):i + 3].mean() * 1.5)) if 0 <= i < len(self.rms) else 0.0


def load(vdir, sid):
    words = json.load(open(f"{vdir}/words.json"))
    return [Shot(vdir, f"{sid}_{i + 1}", fn, line, ex, words[f"{sid}_{i + 1}"])
            for i, (fn, line, ex) in enumerate(STORIES[sid]["shots"])]


def draw_frame(surf, sid, S, i):
    c = surf.getCanvas()
    t = i / FPS
    c.save()
    if sid == "b1":
        paper(c, CACHE)
    S.fn(c, t, S)
    c.restore()
    caption(c, S.lines if t < len(S.audio) / SR + .15 else [], t, STORIES[sid]["captions"], sid)


def render_shot(args):
    vdir, sid, k, out = args
    S = load(vdir, sid)[k]
    surf = skia.Surface(W, H)
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-threads", "1", "-pix_fmt", "yuv420p",
                          "-video_track_timescale", "15360", out], stdin=subprocess.PIPE)
    for i in range(S.frames):
        draw_frame(surf, sid, S, i)
        p.stdin.write(surf.toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f"ffmpeg lỗi ở {S.name}")
    return out


def sfx_list(sid, shots):
    """[(giây trong cả đoạn, tín hiệu, âm lượng)]"""
    at, t = {}, 0.0
    for S in shots:
        at[S.name] = t
        t += S.dur
    n_ = app._noise

    def dec(d, k):
        return np.exp(-np.arange(int(d * SR)) / SR * k)

    thud = app.sfx_for("bang")
    ding = app.sfx_for("message")
    pops = np.sin(2 * np.pi * np.cumsum(420 + 900 * np.linspace(0, 1, int(.09 * SR))) / SR) * dec(.09, 22)[: int(.09 * SR)]
    click = n_(int(.03 * SR), 2, 5) * dec(.03, 160)
    tick = np.sin(2 * np.pi * 2300 * np.arange(int(.03 * SR)) / SR) * dec(.03, 150)
    whoosh = app.sfx_whoosh() * 4
    boom = app.sfx_boom()
    step = np.sin(2 * np.pi * 95 * np.arange(int(.1 * SR)) / SR) * dec(.1, 38)
    tb = np.arange(int(.6 * SR)) / SR
    vib = np.sin(2 * np.pi * 155 * tb) * (.6 + .4 * np.sign(np.sin(2 * np.pi * 24 * tb))) * np.minimum(1, (0.6 - tb) * 20)
    mel = np.concatenate([np.sin(2 * np.pi * f * np.arange(int(.12 * SR)) / SR) * dec(.12, 9) for f in (988, 1319, 988, 1319, 988)])
    ring = vib * .7 + .5 * np.pad(mel, (0, max(0, len(vib) - len(mel))))[: len(vib)]
    knock = np.sin(2 * np.pi * 150 * np.arange(int(.3 * SR)) / SR) * dec(.3, 26) + .8 * n_(int(.3 * SR), 10, 3) * dec(.3, 45)
    beat = np.zeros(int(.6 * SR))
    for a, v in ((0, 1), (.22, .7)):
        k = app._kick(SR, v)
        i = int(a * SR)
        beat[i:i + len(k)] += k[: len(beat) - i]
    out = []

    def add(shot, t, sig, vol):
        out.append((at[shot] + t, sig / (np.abs(sig).max() + 1e-9), vol))

    by = {S.name: S for S in shots}
    if sid == "b1":
        a, b, d, e, f, g = (by[f"b1_{i}"] for i in range(1, 7))
        for i in range(int(a.dur)):
            add("b1_1", i + .02, tick, .16)
        add("b1_1", a.w(8) + .42, step, .5)
        add("b1_1", a.w(12), whoosh, .18)
        for i in range(4):
            add("b1_2", .08 + i * b.w(4) / 4, step, .4)
        add("b1_2", b.w(8) - .02, thud, .75)
        add("b1_3", d.w(4) - .05, pops, .3)
        add("b1_3", d.w(7) - .03, pops, .25)
        rng = random.Random(1)
        x = .2
        while x < e.dur - .1:
            add("b1_4", x, click, rng.uniform(.1, .2))
            x += rng.uniform(.07, .15)
        add("b1_4", e.w(4) + .1, pops, .3)
        add("b1_5", f.w(4), whoosh, .25)
        add("b1_5", f.w(4) + .1, pops, .22)
        add("b1_6", 0.0, ding, .4)
        add("b1_6", g.w(5) + .55, whoosh, .3)
        add("b1_6", g.w(5) + .97, thud, .8)
        slide = np.sin(2 * np.pi * np.cumsum(np.linspace(330, 880, int(1.2 * SR)) + 14 * np.sin(np.linspace(0, 45, int(1.2 * SR)))) / SR) * np.sin(np.linspace(0, np.pi, int(1.2 * SR)))
        add("b1_6", g.w(5) + 1.4, slide, .12)
    else:
        a, b, d, e, f, g, h = (by[f"b4_{i}"] for i in range(1, 8))
        add("b4_1", .18, boom, .5)
        for k in (0, 1.0):
            add("b4_1", a.w(6) - .05 + k, ring, .3)
        for k in range(int(b.dur) + 1):
            if k + .6 < b.dur:
                add("b4_2", k, ring, .24)
        add("b4_2", b.w(7) + .22, boom, .55)
        for nm, S in (("b4_3", d), ("b4_4", e), ("b4_6", g)):
            x = 0.0
            while x < S.dur - .5:
                add(nm, x, beat, .4)
                x += .82 if nm == "b4_3" else .68
        for k in range(3):
            if e.w(3) + k < e.dur:
                add("b4_4", e.w(3) + k, tick, .3)
        for i in (4, 5, 6):
            add("b4_5", f.w(i) - .03, beat, .75)
        for k in KNOCKS:
            add("b4_5", f.w(6) + k, knock, .95)
        for k in range(4):
            add("b4_6", g.w(7) + k * .28, click, .3)
        add("b4_7", h.w(4) - .1, boom, .5)
        add("b4_7", h.dur - 1.75 - .28, whoosh, .5)
        add("b4_7", h.dur - 1.75 - .06, boom, .9)
    return out


def mix(sid, shots, out):
    total = sum(S.dur for S in shots)
    n = int(total * SR)
    voice = np.zeros(n)
    t = 0.0
    for S in shots:
        i = int(t * SR)
        v = S.audio / (np.sqrt(np.mean(S.audio ** 2)) + 1e-9) * .13
        voice[i:i + len(v)] += v[: n - i]
        t += S.dur
    mood, vol = STORIES[sid]["music"]
    m = app.music_segment(mood, total, seed=2)[:n]
    m = m / np.abs(m).max()
    k = int(.25 * SR)
    lv = np.sqrt(np.maximum(0, np.cumsum(np.pad(voice ** 2, (k, 0)))[k:] - np.cumsum(np.pad(voice ** 2, (k, 0)))[:-k]) / k)
    duck = 1 - .5 * np.clip(lv / .08, 0, 1)
    y = voice + m * vol * 1.6 * duck * np.minimum(1, (total - np.arange(n) / SR) / .8)
    for at, sig, v in sfx_list(sid, shots):
        i = int(at * SR)
        y[i:i + len(sig)] += (sig * v * .62)[: max(0, n - i)]
    y = np.tanh(y * 1.1)
    y = y / np.abs(y).max() * .95
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((y * 32767).astype(np.int16).tobytes())


def main():
    vdir, sid, out, *times = sys.argv[1:]
    shots = load(vdir, sid)
    if times:
        ims = []
        surf = skia.Surface(W, H)
        for x in map(float, times):
            for S in shots:
                if x < S.dur or S is shots[-1]:
                    break
                x -= S.dur
            draw_frame(surf, sid, S, min(S.frames - 1, int(x * FPS)))
            ims.append(surf.makeImageSnapshot())
        cols = 6
        rows = -(-len(ims) // cols)
        sh = skia.Surface(cols * 324, rows * 576)
        for i, im in enumerate(ims):
            sh.getCanvas().drawImageRect(im, R(i % cols * 324, i // cols * 576, 320, 572), skia.SamplingOptions(skia.CubicResampler.Mitchell()))
        sh.makeImageSnapshot().save(out)
        return
    jobs = [(vdir, sid, k, f"{out}.{k}.mp4") for k in range(len(shots))]
    with ProcessPoolExecutor(4) as ex:
        parts = list(ex.map(render_shot, jobs))
    mix(sid, shots, out + ".wav")
    with open(out + ".txt", "w") as f:
        f.writelines(f"file '{os.path.abspath(p)}'\n" for p in parts)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", out + ".txt", "-i", out + ".wav", "-c:v", "copy",
                    "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-ar", str(SR), "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out], check=True)
    for p in [*parts, out + ".wav", out + ".txt"]:
        os.remove(p)


if __name__ == "__main__":
    main()
