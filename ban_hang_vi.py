"""Mùi hương, thành phần và những thứ hay được gọi tên trong mô tả sản phẩm: bưởi, chanh dây, bạc hà, mật ong, con mèo... tự vẽ bằng SVG.

TEN là cách nhận ra chúng trong lời đọc, để cảnh nào nhắc tên thứ gì thì hiện đúng thứ đó (ban_hang_viet.dung_ten)."""
from __future__ import annotations

import re
from math import cos, pi, sin

import ban_hang_hinh as B
from ban_hang_hinh import dam, day, el, g, hop, khoi, nhat, p, rnd

LA = "#4fa84c"


def _tron(x, y, r, mau, ry=0) -> str:
    ry = ry or r
    return khoi(f"M{x - r:.0f} {y}A{r:.0f} {ry:.0f} 0 0 1 {x + r:.0f} {y}A{r:.0f} {ry:.0f} 0 0 1 {x - r:.0f} {y}Z", mau)


def _la(x, y, r=0.0, s=1.0, mau=LA) -> str:
    """Chiếc lá mọc từ (x, y), dài khoảng 120."""
    return g(khoi("M0 0C-46 -30 -44 -92 0 -124C44 -92 46 -30 0 0Z", mau) + day("M0 -6V-96", dam(mau, .3), 5), x, y, s, r)


def _lat(x, y, r, vo, cui, thit, so=9) -> str:
    """Nửa quả có múi, cắt ngang."""
    out = el(x, y, r, r, vo) + el(x, y, r * .91, r * .91, cui, 0)
    for i in range(so):
        a, b = (i + .07) / so * 2 * pi, (i + .93) / so * 2 * pi
        q = [(x + k * r * cos(u), y + k * r * sin(u)) for k, u in ((.12, (a + b) / 2), (.8, a), (.8, b))]
        out += (f'<path d="M{q[0][0]:.1f} {q[0][1]:.1f}L{q[1][0]:.1f} {q[1][1]:.1f}A{r * .8:.1f} {r * .8:.1f} 0 0 1 {q[2][0]:.1f} {q[2][1]:.1f}Z" fill="{thit}" stroke="{thit}" stroke-width="{r * .05:.1f}" stroke-linejoin="round"/>'
                + day(f"M{x + r * .34 * cos((a + b) / 2):.1f} {y + r * .34 * sin((a + b) / 2):.1f}L{x + r * .62 * cos((a + b) / 2):.1f} {y + r * .62 * sin((a + b) / 2):.1f}", nhat(thit, .5), r * .05))
    return out


def _mat(ve, mood, t, talk, x, y, s=.62) -> str:
    """Hình kèm khuôn mặt đặt trên phần quả còn nguyên."""
    return ve + (B.mat(mood, t, talk, s, y, x) if mood else "")


def buoi(mau="#c9d65a", mood="", t=0.0, talk=0.0):
    return _mat(_la(-66, -160, -28, .8) + _la(-60, -160, 40, .8) + khoi("M-70 -178C-20 -180 0 -120 40 -60C76 0 60 150 -70 156C-200 150 -214 0 -178 -60C-140 -120 -120 -176 -70 -178Z", mau) + _lat(104, 78, 118, mau, "#fff6dc", "#f58a93", 10), mood, t, talk, -88, 6)


def chanh_day(mau="#6b2a63", mood="", t=0.0, talk=0.0):
    x, y = 100, 74
    hat = "".join(g(el(0, 0, 17, 21, "#f4a71d", 0) + el(0, 2, 7, 11, "#2a1a12", 0), x + r * cos(a), y + r * sin(a), 1, a * 57 + 90) for r, so in ((0, 1), (36, 6), (70, 11)) for a in (i / so * 2 * pi + r for i in range(so)))
    return _mat(day("M-84 -150V-196", "#6d8b3a", 14) + _la(-80, -168, 62, .8) + _tron(-84, -10, 146, mau) + el(x, y, 122, 122, mau) + el(x, y, 108, 108, "#fbeedd", 0) + el(x, y, 92, 92, "#ffc53a", 0) + hat, mood, t, talk, -98, -6)


def _qua_mui(vo, cui, thit):
    def ve(mau="", mood="", t=0.0, talk=0.0):
        v = mau or vo
        return _mat(_la(-80, -140, 34, .85) + _tron(-78, -4, 146, v) + el(-78, -138, 12, 7, dam(v, .4), 0) + _lat(108, 78, 114, v, cui, nhat(v, .2) if mau else thit), mood, t, talk, -92, 0)
    return ve


def dua(mau="#8a5a34", mood="", t=0.0, talk=0.0):
    return _mat(_tron(-76, -40, 140, mau) + "".join(el(-120 + i * 36, -128 + (i == 1) * 16, 11, 11, dam(mau, .5), 0) for i in range(3)) + khoi("M-60 40H196C196 150 140 200 68 200S-60 150 -60 40Z", mau) + el(68, 42, 130, 46, "#fffdf6") + el(68, 46, 102, 32, "#e6f3f4", 0), mood, t, talk, -86, -34)


def dua_hau(mau="#ef4a55", mood="", t=0.0, talk=0.0):
    hat = "".join(g(el(0, 0, 9, 15, "#2a1a1a", 0), x, y, 1, x * .2) for x, y in ((-120, -40), (-60, 60), (120, -40), (60, 60), (0, 118), (-150, -56), (150, -56)))
    return _mat(khoi("M-220 -90H220C210 90 110 200 0 200S-210 90 -220 -90Z", "#3f9a4a") + khoi("M-196 -90H196C186 70 100 172 0 172S-186 70 -196 -90Z", "#f3f9dc") + khoi("M-178 -90H178C168 56 90 152 0 152S-168 56 -178 -90Z", mau) + hat, mood, t, talk, 0, -8, .75)


def dua_thom(mau="#f4b62f", mood="", t=0.0, talk=0.0):
    la = "".join(_la((i - 2) * 26, -92 - (2 - abs(i - 2)) * 8, (i - 2) * 24, 1.05, LA if i % 2 else "#3d8f45") for i in (0, 4, 1, 3, 2))
    o = "".join(day(f"M{-150 + i * 62} -90L{-20 + i * 62} 210M{150 - i * 62} -90L{20 - i * 62} 210", dam(mau, .28), 7) for i in range(4))
    than = "M0 -104C96 -104 128 -40 128 50C128 150 84 206 0 206S-128 150 -128 50C-128 -40 -96 -104 0 -104Z"
    return la + _mat(f'<clipPath id="dt"><path d="{than}"/></clipPath>' + khoi(than, mau) + f'<g clip-path="url(#dt)">{o}</g>', mood, t, talk, 0, 40, .8)


def tao(mau="#e6404a", mood="", t=0.0, talk=0.0):
    return _mat(day("M4 -120Q10 -176 34 -196", "#6d4a2c", 15) + _la(18, -140, 62, .95) + khoi("M0 -112C70 -162 176 -128 172 -4C168 116 96 186 40 180Q0 170 -40 180C-96 186 -168 116 -172 -4C-176 -128 -70 -162 0 -112Z", mau), mood, t, talk, 0, 16, .95)


def nho(mau="#7b3fa8", mood="", t=0.0, talk=0.0):
    qua = "".join(_tron(x, y, 56, mau) for y, xs in ((-84, (-126, -42, 42, 126)), (-14, (-84, 0, 84)), (56, (-42, 42)), (126, (0,))) for x in xs)
    return day("M0 -120V-196", "#6d4a2c", 14) + _la(8, -150, 74, 1.1) + _mat(qua, mood, t, talk, 0, -20, .72)


def dau_tay(mau="#ee3f52", mood="", t=0.0, talk=0.0):
    hat = "".join(el(x, y, 6, 10, "#ffe08a", 0) for x, y in ((-104, -40), (104, -40), (-60, -76), (60, -76), (0, -92), (-90, 40), (90, 40), (-46, 100), (46, 100), (0, 150)))
    return khoi("M0 -122C90 -152 170 -100 150 0C130 100 60 196 0 204C-60 196 -130 100 -150 0C-170 -100 -90 -152 0 -122Z", mau) + hat + "".join(_la(0, -112, r, .8) for r in (-100, 100, -56, 56, 0)) + (B.mat(mood, t, talk, .85, 10) if mood else "")


def chuoi(mau="#ffd43b", mood="", t=0.0, talk=0.0):
    qua = khoi("M-150 -150C-130 40 0 160 170 120C196 112 200 146 176 160C20 240 -190 120 -186 -140Z", mau)
    return g(qua, 34, -44, .92, -14) + g(qua, 0, 0) + khoi("M-196 -178H-138L-146 -126H-190Z", "#7a5a2b") + (B.mat(mood, t, talk, .55, 92, -46) if mood else "")


def bo(mau="#5d8a3a", mood="", t=0.0, talk=0.0):
    d = "M0 -200C70 -196 78 -90 122 -10C168 90 100 200 0 200S-168 90 -122 -10C-78 -90 -70 -196 0 -200Z"
    return khoi(d, dam(mau, .25)) + g(khoi(d, "#d9e88f"), 0, 4, .87) + _mat(_tron(0, 76, 74, "#8a5630"), mood, t, talk, 0, 72, .5)


def xoai(mau="#ffb52e", mood="", t=0.0, talk=0.0):
    return _mat(day("M70 -150L92 -190", "#6d4a2c", 15) + _la(84, -166, 74, .95) + khoi("M80 -152C176 -118 190 20 120 110C40 208 -130 196 -168 90C-196 0 -110 -60 -40 -108C0 -138 34 -166 80 -152Z", mau), mood, t, talk, 6, 26, .95)


def dua_leo(mau="#5fae4e", mood="", t=0.0, talk=0.0):
    lat = lambda x, y, r: el(x, y, r, r, mau) + el(x, y, r * .87, r * .87, "#e4f5c4", 0) + "".join(g(el(0, 0, r * .05, r * .13, "#a8cc79", 0), x + r * .45 * cos(a), y + r * .45 * sin(a), 1, a * 57 + 90) for a in (i / 9 * 2 * pi for i in range(9)))  # noqa: E731
    return g(khoi("M-200 -56Q-200 -118 -130 -118H130Q206 -118 206 -56T130 6H-130Q-200 6 -200 -56Z", mau) + "".join(day(f"M-150 {y}H150", dam(mau, .22), 6) for y in (-84, -30)), 0, -30, 1, -16) + lat(-70, 96, 98) + lat(104, 110, 86) + (B.mat(mood, t, talk, .7, 94, -70) if mood else "")


def ca_rot(mau="#ff8a2a", mood="", t=0.0, talk=0.0):
    return "".join(_la(0, -110, r, .95) for r in (-40, 40, 0)) + _mat(khoi("M0 -130C80 -140 116 -90 96 -20C76 70 30 180 0 208C-30 180 -76 70 -96 -20C-116 -90 -80 -140 0 -130Z", mau) + day("M-70 26H-30M36 74H60M-46 116H-20", dam(mau, .25), 8), mood, t, talk, 0, -40, .8)


def ca_chua(mau="#ec4234", mood="", t=0.0, talk=0.0):
    return _mat(_tron(0, 20, 184, mau, 162), mood, t, talk, 0, 36, 1) + "".join(_la(0, -116, r, .66) for r in (-108, 108, -54, 54, 0))


def bac_ha(mau="#3fbf83", mood="", t=0.0, talk=0.0):
    def la(x, y, r, s):
        rang = "M0 0C-24 -14 -40 -20 -50 -44L-66 -56L-62 -84L-74 -104L-58 -130L-58 -156L-34 -170L0 -214L34 -170L58 -156L58 -130L74 -104L62 -84L66 -56L50 -44C40 -20 24 -14 0 0Z"
        return g(khoi(rang, mau) + day("M0 -10V-180M0 -50L-40 -80M0 -50L40 -80M0 -100L-38 -130M0 -100L38 -130", dam(mau, .28), 6), x, y, s, r)
    d = sin(t * 2) * 3
    return day("M0 200Q-8 90 0 -30", dam(mau, .3), 14) + la(0, 96, -78 + d, .95) + la(0, 96, 78 - d, .95) + la(0, -10, -46 + d, .8) + la(0, -10, 46 - d, .8) + la(0, 0, d, .92) + (B.mat(mood, t, talk, .52, -78) if mood else "")


def tra_xanh(mau="#6cae3e", mood="", t=0.0, talk=0.0):
    return (day("M0 40V-90", dam(mau, .3), 12) + _la(0, -20, -58, 1.35, mau) + _la(0, -20, 58, 1.35, mau) + _la(0, -50, 0, 1.25, nhat(mau, .2)) + khoi("M-150 40H150C150 150 90 196 0 196S-150 150 -150 40Z", "#f3f0e6") + day("M148 70C214 66 210 150 128 150", "#e3dece", 22)
            + el(0, 42, 150, 30, "#e7e2d2") + el(0, 44, 128, 21, "#a9c654", 0) + (B.mat(mood, t, talk, .7, 112) if mood else ""))


def nha_dam(mau="#57b37c", mood="", t=0.0, talk=0.0):
    def la(r, s):
        gai = "".join(day(f"M{k * (44 - i * 7)} {-60 - i * 52}l{k * 16} -10", nhat(mau, .55), 8) for i in range(5) for k in (-1, 1))
        return g(khoi("M-52 0C-58 -120 -30 -260 0 -340C30 -260 58 -120 52 0Z", mau) + gai, 0, 150, s, r)
    return la(-58, .8) + la(58, .8) + la(-30, .95) + la(30, .95) + la(0, 1) + khoi("M-130 120H130L104 206H-104Z", "#d98f5a") + (B.mat(mood, t, talk, .5, 156) if mood else "")


def _cu(mau0, lat):
    def ve(mau="", mood="", t=0.0, talk=0.0):
        m = mau or mau0
        return _mat(khoi("M-190 10C-196 -50 -130 -76 -90 -56C-90 -130 -20 -160 20 -120C44 -96 34 -66 30 -50C90 -86 150 -60 170 -20C196 40 150 84 96 78C80 130 10 146 -30 104C-90 120 -180 90 -190 10Z", m) + "".join(day(d, dam(m, .24), 6) for d in ("M-150 -20q20 34 4 70", "M-20 -110q26 20 44 4", "M112 -46q-14 40 6 86")) + el(116, 116, 74, 58, m) + el(116, 116, 58, 43, lat, 0) + el(116, 116, 34, 24, nhat(lat, .3), 0), mood, t, talk, -40, 10, .75)
    return ve


def toi(mau="#f6efe6", mood="", t=0.0, talk=0.0):
    return _mat(khoi("M-14 -200H16Q14 -130 50 -96C140 -56 180 20 160 96C140 176 60 186 0 180S-140 176 -160 96C-180 20 -140 -56 -50 -96Q-14 -130 -14 -200Z", mau) + day("M-20 -90C-90 -20 -90 100 -50 170M20 -90C90 -20 90 100 50 170", "#cdb3c4", 7) + day("M-44 186l-8 16M0 184v20M44 186l8 16", "#b79a7a", 7), mood, t, talk, 0, 50, .95)


def sa(mau="#a9c96a", mood="", t=0.0, talk=0.0):
    cong = khoi("M-30 200Q-40 60 -16 -40L-10 -230H12L18 -40Q40 60 30 200Q0 214 -30 200Z", mau) + khoi("M-30 200Q-38 110 -26 60H28Q38 110 30 200Q0 214 -30 200Z", "#f3eedb")
    return "".join(g(cong, x, 0, 1, r) for x, r in ((-60, -14), (60, 14), (0, 0))) + g(hop(-86, 20, 172, 30, 12, "#d9a35c"), 0, 0)


def que(mau="#a9683a", mood="", t=0.0, talk=0.0):
    thanh = khoi("M-34 -190H34V190H-34Z", mau) + "".join(day(f"M{x} -180V180", dam(mau, .22), 5) for x in (-12, 14)) + el(0, -190, 36, 15, nhat(mau, .3)) + el(0, -190, 16, 7, dam(mau, .4), 0)
    return "".join(g(thanh, x, 0, 1, r) for x, r in ((-70, -12), (70, 12), (0, 0))) + hop(-118, -16, 236, 34, 14, "#e8d2a6")


def mat_ong(mau="#ffb020", mood="", t=0.0, talk=0.0):
    return (g(day("M0 -40V-210", "#b9824a", 20) + "".join(el(0, 30 - i * 26, 40 - abs(i - 1.5) * 6, 13, "#d9a35c") for i in range(4)), 96, -150, 1, 28) + _mat(khoi("M-130 -100C-190 -40 -186 200 -110 200H110C186 200 190 -40 130 -100Z", mau) + hop(-136, -140, 272, 52, 18, "#fff3d6") + khoi("M-110 -100H110Q108 -40 74 -46T34 -10T-10 -40T-60 6T-110 -60Z", nhat(mau, .4)), mood, t, talk, 0, 80, .95))


def hoa(mau="#ff9fc0", mood="", t=0.0, talk=0.0):
    q = sin(t * 1.4) * 5
    return _la(-70, 176, -66, 1) + _la(70, 176, 66, 1) + g("".join(g(khoi("M0 0C-74 -40 -70 -170 0 -190C70 -170 74 -40 0 0Z", mau), 0, 0, 1, i * 60) for i in range(6)), 0, 0, 1, q) + _mat(_tron(0, 0, 76, "#ffd34d"), mood, t, talk, 0, -8, .52)


def hoa_hong(mau="#e8375c", mood="", t=0.0, talk=0.0):
    return (day("M0 90V214", "#3d8f45", 16) + _la(0, 190, 70, 1) + _la(0, 170, -70, 1) + khoi("M-150 -60C-170 60 -90 126 0 126S170 60 150 -60C110 -30 90 -110 0 -130C-90 -110 -110 -30 -150 -60Z", mau) + khoi("M-104 -90C-110 20 -50 60 0 60S110 20 104 -90C60 -160 -60 -160 -104 -90Z", nhat(mau, .12))
            + day("M-56 -84C-40 -140 60 -136 58 -76C56 -20 -30 -24 -26 -66C-22 -96 26 -92 22 -66", dam(mau, .3), 9) + (B.mat(mood, t, talk, .62, 66) if mood else ""))


def oai_huong(mau="#9b7be0", mood="", t=0.0, talk=0.0):
    def canh(r, s):
        return g(day("M0 220V-60", "#5b9a5e", 11) + "".join(el(k * 24, -190 + i * 34, 22, 19, mau if (i + (k > 0)) % 2 else nhat(mau, .22), 0) for i in range(7) for k in (-1, 1)) + el(0, -214, 18, 22, nhat(mau, .3), 0), 0, 0, s, r)
    d = sin(t * 1.6) * 3
    return "".join(canh(r + d, s) for r, s in ((-34, .9), (34, .9), (-16, 1), (16, 1), (0, 1.05))) + hop(-60, 120, 120, 34, 14, "#ffd6e4")


def _hat(mau0, rx, ry, chia):
    def ve(mau="", mood="", t=0.0, talk=0.0):
        m, hat = mau or mau0, ""
        for i, (x, y) in enumerate(((-140, 60), (140, 60), (-70, 90), (70, 90), (0, 110), (-100, 10), (100, 10), (-36, 30), (36, 30), (0, -30), (-60, -20), (60, -20))):
            hat += g(el(0, 0, rx, ry, m if i % 3 else nhat(m, .2)) + (day(f"M0 {-ry * .6:.0f}V{ry * .6:.0f}", dam(m, .3), 5) if chia else ""), x, y - 30, 1, rnd(i) * 160)
        return hat + khoi("M-200 60H200C196 160 120 200 0 200S-196 160 -200 60Z", "#b9783f") + (B.mat(mood, t, talk, .8, 122) if mood else "")
    return ve


def yen_mach(mau="#e0b45c", mood="", t=0.0, talk=0.0):
    def bong(r, s):
        return g(day("M0 210V-120", dam(mau, .2), 10) + "".join(g(khoi("M0 0C-26 -16 -26 -54 0 -76C26 -54 26 -16 0 0Z", mau), k * 6, -20 - i * 40, 1, k * 32) for i in range(5) for k in (-1, 1)) + g(khoi("M0 0C-24 -16 -24 -54 0 -76C24 -54 24 -16 0 0Z", nhat(mau, .2)), 0, -190), 0, 0, s, r)
    return bong(-24, .92) + bong(24, .92) + bong(0, 1) + hop(-52, 110, 104, 30, 12, "#c98b3f")


def than(mau="#3a3a44", mood="", t=0.0, talk=0.0):
    cuc = lambda x, y, s, r: g(khoi("M-90 -30L-40 -86L46 -78L96 -14L70 66L-20 84L-84 40Z", mau) + "<path d='M-40 -86L-10 -20L46 -78ZM-10 -20L70 66L96 -14Z' fill='#ffffff' opacity='.12'/>", x, y, s, r)  # noqa: E731
    return cuc(-104, 90, 1.05, 10) + cuc(106, 96, 1, -30) + _mat(cuc(0, -40, 1.45, 0), mood, t, talk, 0, -40, .8)


def muoi(mau="#ffffff", mood="", t=0.0, talk=0.0):
    hat = "".join(g(hop(-9, -9, 18, 18, 3, "#ffffff", 0), (rnd(i) - .5) * 300, -30 + rnd(i + 9) * 60, .7 + rnd(i + 3) * .7, i * 31) for i in range(26))
    return khoi("M-180 60Q-90 -150 0 -160T180 60Z", mau) + hat + khoi("M-200 50H200C196 150 120 196 0 196S-196 150 -200 50Z", "#6fa8dc") + (B.mat(mood, t, talk, .8, 114) if mood else "")


def sua(mau="#ffffff", mood="", t=0.0, talk=0.0):
    return _mat(khoi("M-56 -170H56V-110Q110 -70 110 0V180Q110 206 84 206H-84Q-110 206 -110 180V0Q-110 -70 -56 -110Z", mau) + hop(-66, -204, 132, 44, 14, "#4c9be8") + khoi("M-110 20Q-60 -10 -20 20T60 20T110 10V110Q50 130 0 110T-110 110Z", "#9fd0f7"), mood, t, talk, 0, 66, .75)


def vien_nang(mau="#ff9f2e", mood="", t=0.0, talk=0.0):
    return g(khoi("M-90 0V-110A90 90 0 0 1 90 -110V0Z", mau) + khoi("M-90 0V110A90 90 0 0 0 90 110V0Z", "#fff8ea"), 0, 0, 1, 24) + (B.mat(mood, t, talk, .7, 4) if mood else "")


def trung(mau="#f6d3ad", mood="", t=0.0, talk=0.0):
    return _mat(khoi("M0 -200C110 -200 156 -20 156 60C156 150 90 200 0 200S-156 150 -156 60C-156 -20 -110 -200 0 -200Z", mau), mood, t, talk, 0, 40, .95)


def ca(mau="#5fb2e6", mood="", t=0.0, talk=0.0):
    v = sin(t * 6) * 10
    return g(khoi("M0 0L110 -84Q90 0 110 84Z", dam(mau, .12)), 118, 0, 1, v) + khoi("M-200 0C-150 -120 40 -140 150 0C40 140 -150 120 -200 0Z", mau) + khoi("M-40 -96Q20 -170 70 -84Z", dam(mau, .12)) + day("M-70 -70Q-30 0 -70 70", dam(mau, .25), 8) + el(-128, -18, 20, 22, "#ffffff", 0) + el(-132, -16, 10, 12, "#2a1a1e", 0) + day("M-176 30Q-156 48 -132 40", dam(mau, .45), 8)


def _thu(mau0, tai):
    def ve(mau="", mood="", t=0.0, talk=0.0):
        m = mau or mau0
        duoi = g(day("M0 0C80 -10 96 -90 60 -140", m, 36), 96, 170, 1, sin(t * 4) * 9)
        than_ = khoi("M-110 210C-130 90 -80 30 0 30S130 90 110 210Z", m) + el(0, 170, 56, 60, nhat(m, .55), 0) + el(-60, 206, 40, 20, nhat(m, .5)) + el(60, 206, 40, 20, nhat(m, .5))
        if tai == "nhon":
            ta = "".join(khoi(f"M{k * 146} -70L{k * 138} -214L{k * 44} -150Z", m) + p(f"M{k * 124} -100L{k * 122} -176L{k * 74} -142Z", "#ffb3c1", 0) for k in (-1, 1))
            them = day("M-190 -20L-110 -12M-186 24L-110 12M190 -20L110 -12M186 24L110 12", dam(m, .35), 5)
        else:
            ta, them = "", "".join(khoi(f"M{k * 110} -130C{k * 210} -140 {k * 214} 20 {k * 158} 30C{k * 120} 24 {k * 130} -60 {k * 96} -90Z", dam(m, .25)) for k in (-1, 1))
        dau = _tron(0, -40, 158, m, 128) + el(0, 16, 62, 44, nhat(m, .6), 0) + p("M-16 -4H16L0 14Z", "#3a2320", 0)
        return duoi + than_ + ta + dau + them + B.mat(mood or "vui", t, talk, .82, -40)
    return ve


def khay_cat(mau="#7fb7e6", mood="", t=0.0, talk=0.0):
    hat = "".join(el((rnd(i) - .5) * 380, -6 - rnd(i + 40) * 40, 9 + rnd(i + 7) * 6, 8, ("#e9dcc0", "#d6c39c", "#f5ecd6")[i % 3], 0) for i in range(60))
    return khoi("M-210 20Q-120 -70 0 -66T210 20Z", "#e2d2ae") + hat + khoi("M-240 0H240L206 150Q200 170 176 170H-176Q-200 170 -206 150Z", mau) + hop(-256, -16, 512, 38, 18, nhat(mau, .3)) + (B.mat(mood, t, talk, .8, 86) if mood else "")


def chan(mau="#8fb4f0", mood="", t=0.0, talk=0.0):
    """Cái chăn (mền): tấm vải dày xếp nếp, viền gấp, ô chần bông."""
    v = 8 * sin(t * 3)
    d = f"M-250 -150Q-130 -186 0 -152T250 -150Q262 0 {240 + v:.0f} 150Q180 186 120 152T0 160T-120 156T{-240 + v:.0f} 150Q-262 0 -250 -150Z"
    o = "".join(day(f"M{x} -150Q{x + 10} 0 {x + v * .5:.0f} 146", dam(mau, .2), 5) for x in (-150, 150)) + day("M-248 40Q0 70 248 40", dam(mau, .2), 5)
    return khoi(d, mau) + o + p("M-250 -150Q-130 -186 0 -152T250 -150L252 -96Q130 -100 0 -100T-252 -96Z", nhat(mau, .6)) + day("M-200 100l24 24m0 -24l-24 24M190 96l24 24m0 -24l-24 24", nhat(mau, .5), 7) + (B.mat(mood, t, talk, 1.0, 0) if mood else "")


def vi_tien(mau="#a8643a", mood="", t=0.0, talk=0.0):
    return p("M-120 -150L60 -186L84 -70L-100 -60Z", "#8fd39a") + p("M-60 -140L130 -160L140 -60L-60 -50Z", "#a8e2b0") + khoi("M-200 -90Q-200 -112 -176 -112H176Q200 -112 200 -90V120Q200 146 174 146H-174Q-200 146 -200 120Z", mau) + day("M-180 -88H180M-180 122H180", nhat(mau, .4), 5) + hop(96, -14, 120, 66, 26, dam(mau, .2)) + el(130, 19, 13, 13, "#ffd45e") + (B.mat(mood, t, talk, .9, 10, -40) if mood else "")


def may_lanh(mau="#f4f7fb", mood="", t=0.0, talk=0.0):
    gio = "".join(day(f"M{x} 128q{-18 + 6 * sin(t * 6 + x):.0f} 34 0 64t0 {40 + 20 * abs(sin(t * 4 + x)):.0f}", "#8fd0ff", 12) for x in (-160, -55, 55, 160))
    return gio + khoi("M-270 -110Q-270 -140 -240 -140H240Q270 -140 270 -110V70Q270 110 230 110H-230Q-270 110 -270 70Z", mau) + hop(-230, 52, 460, 36, 14, "#4a5578") + day("M-210 70H210", "#8f9ec4", 6) + el(220, -100, 10, 10, "#5fd07a", 4) + (B.mat(mood, t, talk, .85, -30) if mood else "")


def quat(mau="#7fd0e0", mood="", t=0.0, talk=0.0):
    canh = g("".join(g(p("M0 0C-70 -40 -70 -150 0 -160C50 -150 40 -60 0 0Z", nhat(mau, .3), 7), 0, 0, 1, k * 120) for k in range(3)), 0, -110, 1, t * 500 % 360)
    return day("M0 60V200", dam(mau, .4), 34) + khoi("M-130 200Q0 150 130 200V236H-130Z", mau) + el(0, -110, 184, 184, "#ffffff", 14, 'fill-opacity=".55"') + canh + el(0, -110, 44, 44, mau) + (B.mat(mood, t, talk, .8, -110) if mood else "")


def xe_khach(mau="#ff8a5c", mood="", t=0.0, talk=0.0):
    kinh = "".join(hop(x, -116, 104, 92, 14, "#bfe6ff", 7) for x in (-270, -152, -34, 84))
    return khoi("M-310 -140Q-310 -172 -278 -172H250Q300 -172 312 -110L324 60Q324 122 290 122H-280Q-310 122 -310 90Z", mau) + p("M-308 40H322V72H-308Z", nhat(mau, .65), 0) + kinh + p("M206 -116H250Q276 -116 284 -80L296 -10H206Z", "#dff4ff", 7) + "".join(el(x, 122, 52, 52, "#3a3550") + el(x, 122, 22, 22, "#cfd6ea", 6) for x in (-190, 200)) + el(306, 56, 14, 18, "#ffe06a", 5) + (B.mat(mood, t, talk, .7, 26, 250) if mood else "")


def vali(mau="#ff9f5c", mood="", t=0.0, talk=0.0):
    return day("M-60 -150V-230H60V-150", dam(mau, .4), 22) + khoi("M-170 -160H170Q200 -160 200 -130V170Q200 200 170 200H-170Q-200 200 -200 170V-130Q-200 -160 -170 -160Z", mau) + day("M-120 -158V198M120 -158V198", dam(mau, .25), 14) + el(-130, 214, 24, 24, "#3a3550") + el(130, 214, 24, 24, "#3a3550") + (B.mat(mood, t, talk, .95, 10) if mood else "")


THEM = {  # hàm, ngang, cao, mô tả cho AI, có khuôn mặt
    "buoi": (buoi, 440, 400, "quả bưởi", 1), "chanh_day": (chanh_day, 460, 420, "chanh dây (chanh leo)", 1), "cam_tuoi": (_qua_mui("#ff9a2e", "#fff0d2", "#ffb347"), 450, 420, "quả cam", 1),
    "chanh": (_qua_mui("#8cc63e", "#f6fbdc", "#cfe67a"), 450, 420, "quả chanh (vàng thì đổi mau)", 1), "dua": (dua, 420, 420, "quả dừa", 1), "dua_hau": (dua_hau, 450, 310, "dưa hấu", 1), "dua_thom": (dua_thom, 290, 460, "quả dứa", 1),
    "tao": (tao, 360, 400, "quả táo", 1), "nho": (nho, 370, 400, "chùm nho", 1), "dau_tay": (dau_tay, 330, 420, "dâu tây", 1), "chuoi": (chuoi, 420, 420, "quả chuối", 1), "bo": (bo, 310, 420, "quả bơ", 1), "xoai": (xoai, 380, 410, "quả xoài", 1),
    "dua_leo": (dua_leo, 440, 420, "dưa leo cắt lát", 1), "ca_rot": (ca_rot, 260, 460, "củ cà rốt", 1), "ca_chua": (ca_chua, 380, 400, "cà chua", 1), "bac_ha": (bac_ha, 420, 440, "bạc hà", 1), "tra_xanh": (tra_xanh, 400, 430, "trà xanh", 1),
    "nha_dam": (nha_dam, 480, 420, "nha đam", 1), "gung": (_cu("#dcb06a", "#ffe08a"), 400, 340, "củ gừng", 1), "nghe": (_cu("#d98a2a", "#ffab1f"), 400, 340, "củ nghệ", 1), "toi": (toi, 350, 420, "củ tỏi", 1), "sa": (sa, 270, 460, "cây sả", 0),
    "que": (que, 300, 420, "thanh quế", 0), "mat_ong": (mat_ong, 380, 520, "hũ mật ong", 1), "hoa": (hoa, 400, 400, "bông hoa: hoa cúc, hoa nhài, anh đào (đổi mau)", 1), "hoa_hong": (hoa_hong, 340, 370, "hoa hồng", 1),
    "oai_huong": (oai_huong, 360, 480, "hoa oải hương", 0), "dau_nanh": (_hat("#ecc873", 36, 31, False), 410, 380, "bát đậu nành, các loại đậu (đổi mau)", 1), "gao": (_hat("#fbf6e6", 14, 34, False), 410, 380, "bát gạo", 1), "hat": (_hat("#c98a4c", 26, 38, True), 410, 380, "bát hạt: hạnh nhân, óc chó, điều", 1),
    "yen_mach": (yen_mach, 300, 480, "bông yến mạch, lúa mì", 0), "than": (than, 400, 380, "than hoạt tính", 1), "muoi": (muoi, 410, 370, "bát muối", 1), "sua": (sua, 230, 420, "chai sữa tươi", 1), "vien_nang": (vien_nang, 270, 410, "viên vitamin, viên nang (đổi mau)", 1),
    "chan": (chan, 520, 340, "cái chăn, cái mền (đổi mau)", 1), "vi_tien": (vi_tien, 410, 340, "cái ví, bóp tiền", 1), "may_lanh": (may_lanh, 560, 420, "máy lạnh, điều hoà đang thổi", 1), "quat": (quat, 380, 540, "quạt máy đang quay", 1),
    "xe_khach": (xe_khach, 650, 350, "xe khách, xe buýt", 1), "vali": (vali, 410, 470, "vali, hành lý", 1),
    "trung": (trung, 320, 410, "quả trứng", 1), "ca": (ca, 440, 260, "con cá", 0), "meo": (_thu("#f2a65a", "nhon"), 400, 460, "con mèo", 1), "cho": (_thu("#d9a066", "cup"), 420, 420, "con chó", 1), "khay_cat": (khay_cat, 520, 260, "khay cát vệ sinh của mèo", 1),
}

_VI = r"(?:hương|vị|mùi|quả|trái|nước|vỏ|tinh dầu|chiết xuất(?: từ)?|tinh chất|lá|bột|và|từ) "
TEN = [(re.compile(rf"(?<!\w)(?:{a})(?!\w)"), b, m) for a, b, m in (   # cụm chữ trong lời, hình, màu; cụm dài đứng trước. Chữ dễ lẫn (cam kết, táo bón, công nghệ) thì phải có từ dẫn
    (r"chăn(?! nuôi)|cái mền|đắp mền|mền mỏng", "chan", ""), (r"cái ví|chiếc ví|ví tiền|bóp tiền|(?:giấu|đựng|để|cất|mất|móc|rút|nhét) (?:ví|bóp)(?! dụ)", "vi_tien", ""), ("máy lạnh|máy điều hoà|máy điều hòa|điều hoà|điều hòa", "may_lanh", ""), ("quạt máy|cái quạt|quạt điện|quạt trần", "quat", ""), ("xe khách|xe giường nằm|xe đò", "xe_khach", ""), ("vali|va li", "vali", ""),
    ("chanh dây|chanh leo|chanh giây", "chanh_day", ""), ("bưởi", "buoi", ""), ("chanh vàng", "chanh", "#ffd83a"), ("chanh", "chanh", ""), (rf"cam tươi|cam sành|cam ngọt|{_VI}cam(?! kết)", "cam_tuoi", ""), (rf"{_VI}(?:quýt|quất)", "cam_tuoi", "#ffa928"),
    ("dưa hấu", "dua_hau", ""), ("dưa leo|dưa chuột", "dua_leo", ""), ("dừa", "dua", ""), ("dứa", "dua_thom", ""), (rf"{_VI}táo(?! bón)|táo xanh|táo đỏ", "tao", ""), (rf"{_VI}nho(?! nhỏ)|hạt nho", "nho", ""), ("dâu tây", "dau_tay", ""), ("việt quất", "nho", "#4a5fb8"), ("dâu tằm", "nho", "#5a2142"),
    ("chuối", "chuoi", ""), (rf"{_VI}bơ", "bo", ""), ("xoài", "xoai", ""), ("cà rốt", "ca_rot", ""), ("cà chua", "ca_chua", ""), ("bạc hà", "bac_ha", ""), ("trà xanh|chè xanh|lá trà|lá chè", "tra_xanh", ""), ("nha đam|lô hội", "nha_dam", ""), ("gừng", "gung", ""),
    (rf"củ nghệ|nghệ vàng|nghệ tươi|{_VI}nghệ", "nghe", ""), ("tỏi", "toi", ""), (r"cây sả|sả chanh|tinh dầu sả|hương sả|lá sả|củ sả", "sa", ""), ("vỏ quế|hương quế|bột quế|tinh dầu quế|quế", "que", ""), ("mật ong", "mat_ong", ""), ("hoa hồng", "hoa_hong", ""),
    ("oải hương|la ven đơ|lavender", "oai_huong", ""), ("hoa cúc|cúc la mã", "hoa", "#ffffff"), ("hoa nhài|hoa lài", "hoa", "#fffdf2"), ("hoa anh đào|anh đào", "hoa", "#ffb7d0"), ("đậu nành", "dau_nanh", ""), ("đậu đỏ", "dau_nanh", "#a8323a"), ("đậu xanh", "dau_nanh", "#8bb04a"), ("đậu đen", "dau_nanh", "#3a3038"),
    (rf"{_VI}gạo|cám gạo|gạo lứt", "gao", ""), ("hạnh nhân|óc chó|hạt điều|mắc ca", "hat", ""), ("yến mạch|lúa mì|lúa mạch", "yen_mach", ""), ("than hoạt tính|than tre", "than", ""), ("muối", "muoi", ""), ("sữa tươi|sữa dê|sữa bò|đạm sữa|sữa non", "sua", ""),
    (r"vi ta min(?: \w)?|vitamin(?: \w\d*)?", "vien_nang", ""), ("trứng gà|trứng muối|lòng trắng trứng", "trung", ""), ("dầu cá|cá hồi|cá thu", "ca", ""), ("khay cát|cát vệ sinh|khay mèo", "khay_cat", ""), ("mèo", "meo", ""), ("chó", "cho", ""), ("cà phê", "ly_ca_phe", ""), ("trà sữa", "tra_sua", ""))]


def nhac_toi(cau: str) -> list:
    """[(tên hình, cụm chữ trong lời, màu)] những thứ có tên mà câu này nhắc tới, theo thứ tự đọc."""
    con, ra = cau.lower(), []
    for mau_chu, vat, mau in TEN:
        for m in mau_chu.finditer(con):
            ra.append((m.start(), vat, m.group(0), mau))
            con = con[:m.start()] + "\x00" * (m.end() - m.start()) + con[m.end():]
            break
    out = []
    for _, vat, chu, mau in sorted(ra):
        if vat not in [q[0] for q in out]:
            out.append((vat, chu, mau))
    return out
