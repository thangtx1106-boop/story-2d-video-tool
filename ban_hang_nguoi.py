"""Người của kiểu "mềm" ở mục Bán hàng: gương mặt có mắt, mũi, môi, tóc có sợi, tay thon có đủ ngón, quần áo có nếp.

Mọi nét tự vẽ bằng SVG, là hàm thuần của thời gian t. Gốc ở giữa mặt, cùng kích thước và cùng chỗ (miệng, mũi, tay...) với ban_hang_hinh.nguoi,
nên cách xếp cảnh không phải đổi. ban_hang_hinh.nguoi gọi vào đây khi B.But.mem.
"""
import math
from functools import lru_cache

from ban_hang_hinh import NGUOI, TAY, dam, el, g, mix, n, nhat, rnd

sin, cos, pi = math.sin, math.cos, math.pi
MI = "#2b1a1d"   # mi mắt, con ngươi
# thứ gì khác nhau giữa các nhân vật: rong (mặt tròn thêm), mat (cỡ mắt), moi, iris
NET = {"nu": dict(moi="#d9596b"), "ban_nu": dict(moi="#cf4f5c"), "ba": dict(moi="#bd6a6a", mat=.88), "nam": dict(moi="#b9695c", mat=.88), "ban_nam": dict(moi="#ad6152", mat=.88),
       "ong": dict(moi="#ab6a5e", mat=.82), "be": dict(moi="#d9686c", mat=1.12)}
MAT = "M-160 -30C-172 -240 172 -240 160 -30C160 46 150 98 114 136C80 170 42 190 0 190S-80 170 -114 136C-150 98 -160 46 -160 -30Z"
MAT_NAM = "M-160 -30C-172 -240 172 -240 160 -30C161 50 156 104 126 144C94 178 48 194 0 194S-94 178 -126 144C-156 104 -161 50 -160 -30Z"
MAT_BE = "M-166 -20C-178 -236 178 -236 166 -20C172 60 160 112 118 146C82 172 42 184 0 184S-82 172 -118 146C-160 112 -172 60 -166 -20Z"


def _gr(c: str, ngang=False) -> tuple:
    """Chuyển màu nhẹ từ trên xuống (hoặc từ trái sang)."""
    i = ("h" if ngang else "d") + c[1:]
    return f'<linearGradient id="{i}" x1="{0 if ngang else .2}" y1="0" x2="{1 if ngang else .6}" y2="{.25 if ngang else 1}"><stop offset="0" stop-color="{nhat(c, .16)}"/><stop offset=".55" stop-color="{c}"/><stop offset="1" stop-color="{dam(c, .13)}"/></linearGradient>', f"url(#{i})"


def _k(d: str, c: str, trong="", bong=1.0, ngang=False, gap=False) -> str:
    """Một mảng: chuyển màu, bóng mềm ở mép phải dưới, hình vẽ bên trong (bị cắt theo mảng), viền rất mảnh cùng tông."""
    dn, mau = _gr(c, ngang)
    i = f"n{abs(hash(d)) % 10 ** 9}"
    vien = f'<path d="{d}" fill="none" stroke="{dam(c, .42)}" stroke-width="{7 if gap else 3.5}" stroke-linejoin="round" stroke-opacity=".5"/>'   # ống gập khúc: viền nằm dưới để chỗ gập không lộ nét
    return (dn + (vien if gap else "") + f'<clipPath id="{i}"><path d="{d}"/></clipPath><path d="{d}" fill="{mau}"/><g clip-path="url(#{i})">'
            + (f'<path d="{d}" fill="none" stroke="{dam(c, .34)}" stroke-width="{n(46 * bong)}" transform="translate({n(9 * bong)} {n(11 * bong)})" stroke-opacity=".1"/><path d="{d}" fill="none" stroke="{dam(c, .34)}" stroke-width="{n(20 * bong)}" transform="translate({n(4 * bong)} {n(5 * bong)})" stroke-opacity=".14"/>' if bong else "")
            + trong + "</g>" + ("" if gap else vien))


def _net(d, c, w, o=1.0) -> str:
    return f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" stroke-opacity="{o}"/>'


# --- mặt -----------------------------------------------------------------------------

def mot_mat(k: int, mo=1.0, nhin=0.0, iris="#6a3f26", nu=True, to=1.0, cuop=0.0) -> str:
    """Một con mắt, k = -1 trái, 1 phải. mo: độ mở. cuop: mí trên sụp ở phía ngoài (buồn, mệt)."""
    if mo < .16:
        return g(_net("M-37 4Q0 24 38 0", MI, 8) + _net("M34 3l13 -6", MI, 6), s=to, sx=k)
    tr, d2 = 41 * mo, 25 * (.6 + .4 * mo)
    v = f"M-37 9C-28 {n(-tr)} 20 {n(-tr - 3 + cuop * 14)} 40 {n(-3 + cuop * 8)}C30 {n(d2)} -18 {n(d2 + 3)} -37 9Z"
    r, i = 25, f"e{k + 1}{int(mo * 100)}{int(cuop * 9)}"
    x = k * nhin   # hình lật theo k nên hướng nhìn phải lật lại
    out = (f'<clipPath id="{i}"><path d="{v}"/></clipPath><path d="{v}" fill="#fffdfb"/><g clip-path="url(#{i})">'
           f'<radialGradient id="i{iris[1:]}" cx=".5" cy=".68" r=".6"><stop offset="0" stop-color="{nhat(iris, .38)}"/><stop offset=".6" stop-color="{iris}"/><stop offset="1" stop-color="{dam(iris, .45)}"/></radialGradient>'
           f'<circle cx="{n(x)}" cy="-5" r="{r}" fill="url(#i{iris[1:]})"/><circle cx="{n(x)}" cy="-5" r="11.5" fill="#160d0e"/>'
           f'<circle cx="{n(x - k * 7)}" cy="-14" r="6.6" fill="#fff"/><circle cx="{n(x + k * 8)}" cy="5" r="3.2" fill="#fff" fill-opacity=".8"/>'
           f'<path d="M-44 {n(-tr - 8)}H46V{n(-tr * .42 + 3)}Q0 {n(-tr * .78)} -44 {n(-tr * .3 + 5)}Z" fill="#4b2a3a" fill-opacity=".16"/></g>')
    out += _net(f"M-38 10C-28 {n(-tr)} 20 {n(-tr - 3 + cuop * 14)} 41 {n(-4 + cuop * 8)}", MI, 7.5 if nu else 6)
    out += _net(f"M-22 {n(d2 * .62 + 5)}Q6 {n(d2 * .8 + 5)} 30 {n(d2 * .3 + 2)}", MI, 2.5, .35)
    out += _net(f"M-27 {n(-tr * .72 - 10)}Q4 {n(-tr - 12 + cuop * 6)} 36 {n(-tr * .5 - 9 + cuop * 10)}", MI, 3, .38)
    if nu:
        out += _net(f"M39 {n(-4 + cuop * 8)}l15 {n(-10 + cuop * 6)}M33 {n(-12 + cuop * 8)}l12 {n(-13 + cuop * 6)}", MI, 5)
    return g(out, s=to, sx=k)


def _may(k, trong, ngoai, cong, c, day_=11.0) -> str:
    """Lông mày thon dần ra ngoài; trong, ngoai: độ cao hai đầu."""
    return g(f'<path d="M-36 {n(trong)}Q2 {n(min(trong, ngoai) - cong)} 44 {n(ngoai)}Q4 {n(min(trong, ngoai) - cong + day_)} -34 {n(trong + day_)}Q-41 {n(trong + day_ / 2)} -36 {n(trong)}Z" fill="{c}"/>', sx=k)


def _mieng(mood, talk, moi, nu, t) -> str:
    """Miệng có môi; nói thì mở theo tiếng."""
    sam, mo = "#6e1a2a", talk
    if mood in ("cuoi", "yeu") or mood == "vui" and mo > .06:
        w, h = (42, 34 + mo * 20) if mood != "vui" else (31 + mo * 5, 10 + mo * 30)
        d = f"M{n(-w)} 0Q0 {n(9 + mo * 2)} {n(w)} 0Q{n(w * .82)} {n(h)} 0 {n(h + 3)}Q{n(-w * .82)} {n(h)} {n(-w)} 0Z"
        return (f'<clipPath id="g{abs(hash(d)) % 10 ** 9}"><path d="{d}"/></clipPath><path d="{d}" fill="{sam}"/><g clip-path="url(#g{abs(hash(d)) % 10 ** 9})"><path d="M{n(-w)} -4H{n(w)}V{n(5 + min(13, h * .36))}Q0 {n(11 + min(15, h * .4))} {n(-w)} {n(5 + min(13, h * .36))}Z" fill="#fff"/><ellipse cx="0" cy="{n(h + 5)}" rx="{n(w * .55)}" ry="{n(h * .36)}" fill="#ee7383"/></g>'
                + _net(d, moi, 6.5 if nu else 4.5) + _net(f"M{n(-w - 5)} -5q-3 4 0 8M{n(w + 5)} -5q3 4 0 8", dam(moi, .3), 3, .5))
    if mood == "gian":
        h = 13 + mo * 24
        d = f"M-30 {n(8)}Q0 -8 30 8Q27 {n(h + 8)} 0 {n(h + 6)}Q-27 {n(h + 8)} -30 8Z"
        return f'<clipPath id="g{abs(hash(d)) % 10 ** 9}"><path d="{d}"/></clipPath><path d="{d}" fill="{sam}"/><g clip-path="url(#g{abs(hash(d)) % 10 ** 9})"><path d="M-34 -8H34V8Q0 2 -34 8Z" fill="#fff"/></g>' + _net(d, moi, 6)
    if mood == "ngac" or mo > .15:
        rx, ry = (17, 23 + mo * 8) if mood == "ngac" else (17 + mo * 6, 7 + mo * 17)
        return f'<ellipse cx="0" cy="10" rx="{n(rx)}" ry="{n(ry)}" fill="{sam}"/><ellipse cx="0" cy="{n(10 + ry * .6)}" rx="{n(rx * .6)}" ry="{n(ry * .32)}" fill="#ee7383"/><ellipse cx="0" cy="10" rx="{n(rx)}" ry="{n(ry)}" fill="none" stroke="{moi}" stroke-width="{7 if nu else 5}"/>'
    # miệng khép: môi trên, môi dưới, đường giữa
    cuoi = {"vui": 11, "lo": -5, "buon": -11, "met": -6, "dau": -9}.get(mood, 0)
    w = {"vui": 31, "dau": 27}.get(mood, 24)
    giua = f"M{-w} {n(4 - cuoi * .5)}Q0 {n(4 + cuoi)} {w} {n(4 - cuoi * .5)}"
    if mood in ("dau", "lo"):
        giua = f"M{-w} 6q{n(w / 4)} -9 {n(w / 2)} -1t{n(w / 2)} 0t{n(w / 2)} 0t{n(w / 2)} 0"
        return _net(giua, dam(moi, .3), 6)
    out = (f'<path d="M{-w + 4} {n(4 - cuoi * .4)}Q-13 {n(-5 + cuoi * .2)} -5 {n(-4 + cuoi * .35)}Q0 {n(-1 + cuoi * .35)} 5 {n(-4 + cuoi * .35)}Q13 {n(-5 + cuoi * .2)} {w - 4} {n(4 - cuoi * .4)}Q0 {n(6 + cuoi)} {-w + 4} {n(4 - cuoi * .4)}Z" fill="{moi}"/>'
           f'<path d="M{-w + 7} {n(5 - cuoi * .3)}Q0 {n(4 + cuoi)} {w - 7} {n(5 - cuoi * .3)}Q0 {n(24 + cuoi * .8)} {-w + 7} {n(5 - cuoi * .3)}Z" fill="{nhat(moi, .2)}"/><ellipse cx="-2" cy="{n(11 + cuoi * .7)}" rx="8" ry="2.6" fill="#fff" fill-opacity=".45"/>' if nu else
           _net(f"M-10 {n(17 + cuoi * .6)}Q0 {n(20 + cuoi * .6)} 10 {n(17 + cuoi * .6)}", dam(moi, .1), 4, .5))
    return out + _net(giua, dam(moi, .42), 4.5) + (_net(f"M{-w - 4} {n(-3 - cuoi * .5)}q-3 4 1 8M{w + 4} {n(-3 - cuoi * .5)}q3 4 -1 8", dam(moi, .35), 3, .55) if mood == "vui" else "")


@lru_cache(8)
def _ma(da, dam_=.5) -> str:
    return f'<radialGradient id="h{int(dam_ * 100)}"><stop offset="0" stop-color="#ff6b78" stop-opacity="{dam_}"/><stop offset="1" stop-color="#ff6b78" stop-opacity="0"/></radialGradient><ellipse cx="-104" cy="66" rx="50" ry="36" fill="url(#h{int(dam_ * 100)})"/><ellipse cx="104" cy="66" rx="50" ry="36" fill="url(#h{int(dam_ * 100)})"/>'


def mat_nguoi(kieu, mood, t, talk, da, toc) -> str:
    q, nu = NET.get(kieu, NET["nu"]), kieu in ("nu", "ba", "ban_nu", "be")
    chop = (t % 3.3) > 3.17
    mo, cuop = {"buon": (.82, .7), "met": (.5, .8), "ngac": (1.22, 0), "gian": (.78, 0), "lo": (1.02, .35), "vui": (1, 0)}.get(mood, (1, 0))
    nhin = 0 if mood == "ngac" else sin(t * .8) * 4
    may = {"vui": (-60, -58, 13), "cuoi": (-66, -60, 17), "yeu": (-66, -60, 17), "buon": (-74, -50, 4), "lo": (-76, -54, 6), "dau": (-58, -44, 2), "ngac": (-78, -72, 18), "gian": (-42, -68, 2), "met": (-58, -50, 6)}.get(mood, (-60, -58, 13))
    mm = mix(toc, "#6b4a3a", .25) if kieu not in ("ba", "ong") else mix(toc, "#7d7480", .5)
    out = _ma(da, .42 if nu else .2)
    for k in (-1, 1):
        if mood == "cuoi":
            m = _net("M-36 9Q0 -31 38 6", MI, 8) + _net("M34 2l14 -7", MI, 5 if nu else 0) + _net("M-22 19Q2 11 25 17", dam(da, .4), 3, .5)
            m = g(m, sx=k)
        elif mood == "dau":
            m = g(_net("M-34 6Q0 20 36 -4", MI, 8) + _net("M-38 -8Q-20 4 -8 4M40 -14l10 -6", MI, 4, .7), sx=k)
        elif mood == "yeu":
            m = g('<path d="M0 30C-40 4 -34 -28 -13 -27Q-3 -26 0 -14Q3 -26 13 -27C34 -28 40 4 0 30Z" fill="#f2385f"/><ellipse cx="-13" cy="-12" rx="6" ry="4" fill="#fff" fill-opacity=".7" transform="rotate(-30 -13 -12)"/>', s=1 + .1 * sin(t * 8))
        else:
            m = mot_mat(k, .1 if chop else mo, nhin, "#6a3f26", nu, q.get("mat", 1), cuop)
        out += g(m, k * 68, 12) + g(_may(k, *may, mm, 9 if nu else 14), k * 70, 12)
    # mũi: bóng sống mũi, cánh mũi, đốm sáng
    out += _net("M-13 50Q-7 59 0 57Q7 59 13 50", dam(da, .42), 4.5, .8) + f'<path d="M9 14Q14 38 17 47Q12 52 7 50Q10 34 9 14Z" fill="{dam(da, .3)}" fill-opacity=".22"/><ellipse cx="-2" cy="42" rx="5" ry="6.5" fill="#fff" fill-opacity=".4"/>'
    out += g(_mieng(mood, talk, q["moi"], nu, t), 0, 96, 1.12)
    if kieu in ("ba", "ong"):
        out += _net("M-122 34q-14 -4 -20 -14M122 34q14 -4 20 -14M-60 66Q-74 90 -66 112M60 66Q74 90 66 112M-46 -92Q0 -102 46 -92", dam(da, .34), 3.5, .45)
    if mood in ("lo", "dau"):
        y = -74 + (t * 46) % 44
        out += f'<path d="M134 {n(y)}q17 25 0 33q-17 -8 0 -33Z" fill="#8bd4fb"/><path d="M129 {n(y + 20)}q1 7 6 7" fill="none" stroke="#fff" stroke-width="3" fill-opacity=".8"/>'
    if mood == "dau":
        out += "".join(f'<path d="M{k * 92} {n(28 + (t * 80 + i * 20) % 46)}q10 16 0 21q-10 -5 0 -21Z" fill="#8bd4fb"/>' for i, k in enumerate((-1, 1)))
    return out


# --- tóc -----------------------------------------------------------------------------

def _soi(ds, toc, w=4) -> str:
    """Sợi tóc và vệt bóng."""
    return "".join(_net(d, nhat(toc, .26) if i % 2 else dam(toc, .5), w, .42) for i, d in enumerate(ds))


def _bong(d, toc, w=26) -> str:
    return _net(d, nhat(toc, .45), w, .2) + _net(d, nhat(toc, .7), w * .35, .22)


def _toc(kieu, toc, t) -> tuple:
    """(phần sau đầu, phần trước trán)."""
    lay = sin(t * 1.7) * 5
    if kieu == "nu":   # tóc dài gợn sóng, mái lệch
        sau = _k(f"M-176 -30C-204 -296 204 -296 176 -30C190 70 {n(222 + lay)} 150 {n(210 + lay)} 250C{n(204 + lay)} 330 {n(244 + lay)} 380 {n(214 + lay)} 460C{n(172 + lay)} 500 116 470 100 400L-100 400C-116 470 {n(-172 + lay)} 500 {n(-214 + lay)} 460C{n(-244 + lay)} 380 {n(-204 + lay)} 330 {n(-210 + lay)} 250C{n(-222 + lay)} 150 -190 70 -176 -30Z", dam(toc, .12),
                 _soi((f"M-168 60Q-196 170 {n(-172 + lay)} 260T{n(-180 + lay)} 460", f"M168 60Q196 170 {n(172 + lay)} 260T{n(180 + lay)} 460", f"M-150 120Q-150 230 {n(-140 + lay)} 300T{n(-146 + lay)} 460", f"M150 120Q150 230 {n(140 + lay)} 300T{n(146 + lay)} 460"), toc, 6))
        truoc = _k("M-180 -10C-206 -292 206 -292 180 -10C186 44 184 100 170 146C150 104 158 46 148 0C138 -60 100 -108 56 -146C4 -92 -104 -72 -142 6C-152 50 -146 104 -166 152C-186 104 -186 44 -180 -10Z", toc,
                   _soi(("M52 -146C-10 -120 -130 -100 -164 20", "M40 -180C-40 -170 -150 -130 -172 -10", "M58 -150C110 -120 150 -70 162 20", "M66 -186C130 -160 164 -100 174 -10", "M46 -216C-30 -220 -120 -180 -160 -90", "M60 -216C110 -210 150 -170 168 -90"), toc)
                   + _bong("M-150 -92Q-92 -168 14 -176M96 -160Q134 -132 152 -92", toc))
        return sau, truoc
    if kieu == "ban_nu":   # tóc ngắn ôm cằm, mái bằng
        sau = _k("M-182 -20C-210 -290 210 -290 182 -20C192 60 206 120 196 196C160 222 120 214 96 196L-96 196C-120 214 -160 222 -196 196C-206 120 -192 60 -182 -20Z", dam(toc, .12))
        truoc = _k("M-182 -10C-210 -290 210 -290 182 -10C190 60 200 130 186 196C150 190 140 150 148 100C156 50 154 0 146 -44Q0 -84 -146 -44C-154 0 -156 50 -148 100C-140 150 -150 190 -186 196C-200 130 -190 60 -182 -10Z", toc,
                   _soi(("M-100 -56Q-104 -150 -60 -216", "M-50 -66Q-54 -150 -26 -222", "M0 -70V-226", "M50 -66Q54 -150 26 -222", "M100 -56Q104 -150 60 -216", "M-168 0Q-172 100 -170 190", "M168 0Q172 100 170 190"), toc) + _bong("M-152 -98Q0 -176 152 -98", toc))
        return sau, truoc
    if kieu == "ba":   # búi cao, tóc rẽ ngôi
        sau = _k("M-78 -206C-104 -312 104 -312 78 -206Q50 -168 0 -168T-78 -206Z", toc, _soi(("M-60 -210Q-30 -290 40 -276", "M-40 -196Q0 -270 62 -240", "M-10 -180Q40 -220 70 -206"), toc)) + _k("M-176 10C-204 -276 204 -276 176 10C170 40 160 60 150 70H-150C-160 60 -170 40 -176 10Z", dam(toc, .12))
        truoc = _k("M-178 24C-206 -278 206 -278 178 24C164 -30 140 -78 96 -112Q50 -142 0 -150Q-50 -142 -96 -112C-140 -78 -164 -30 -178 24Z", toc,
                   _soi(("M0 -150Q-90 -140 -160 -30", "M0 -176Q-100 -170 -168 -60", "M0 -150Q90 -140 160 -30", "M0 -176Q100 -170 168 -60", "M0 -200Q-70 -204 -130 -150", "M0 -200Q70 -204 130 -150"), toc) + _bong("M-146 -96Q-90 -168 -20 -182M20 -182Q90 -168 146 -96", toc, 18))
        return sau, truoc
    if kieu == "ong":
        return "", _k("M-174 40C-200 -60 -186 -140 -132 -176C-60 -216 60 -216 132 -176C186 -140 200 -60 174 40C160 20 158 -40 146 -76C120 -130 90 -146 40 -138Q0 -146 -40 -138C-90 -146 -120 -130 -146 -76C-158 -40 -160 20 -174 40Z", toc,
                      _soi(("M-40 -140Q-110 -160 -160 -60", "M40 -140Q110 -160 160 -60", "M-20 -170Q-90 -180 -140 -130", "M20 -170Q90 -180 140 -130"), toc))
    if kieu == "be":
        return "", _k("M-176 0C-206 -206 -140 -262 -20 -256Q0 -290 30 -286Q22 -266 40 -254C146 -250 206 -196 176 0C164 -50 154 -80 138 -98C110 -76 74 -78 52 -100C24 -72 -20 -74 -46 -100C-70 -74 -110 -72 -138 -96C-154 -76 -164 -46 -176 0Z", toc,
                      _soi(("M-46 -100Q-60 -180 0 -250", "M52 -100Q56 -180 20 -250", "M-138 -96Q-140 -170 -80 -226", "M138 -98Q140 -170 80 -226"), toc) + _bong("M-146 -130Q-60 -196 40 -190", toc))
    # nam: hai bên ngắn, mái vuốt lên có lọn
    lech = 1 if kieu == "nam" else -1
    sau = _k("M-174 30C-196 -170 196 -170 174 30L156 40V-60H-156V40Z", dam(toc, .06), bong=0)
    truoc = _k("M-170 -34C-196 -130 -184 -196 -128 -226C-92 -272 -10 -292 60 -276C150 -270 206 -186 170 -34C162 -66 154 -92 138 -112C104 -104 70 -112 40 -136C12 -108 -40 -98 -76 -118C-106 -114 -136 -98 -146 -84C-158 -70 -164 -54 -170 -34Z", toc,
               _soi(("M40 -136C0 -170 -20 -230 30 -270", "M-76 -118C-110 -160 -90 -230 -20 -262", "M138 -112C100 -150 90 -220 60 -270", "M-140 -90C-160 -150 -140 -200 -100 -230", "M90 -110C50 -160 60 -230 90 -262", "M-20 -110C-60 -160 -50 -230 0 -268"), toc) + _bong("M-134 -176Q-60 -236 40 -230", toc))
    return g(sau, sx=lech), g(truoc, sx=lech)


# --- tay -----------------------------------------------------------------------------

def _ngon(ds, da, w) -> str:
    """Các ngón tay vẽ chồng lên nhau, mỗi ngón có mép tối mảnh để tách ngón."""
    return "".join(_net(d, dam(da, .3), q + 5) + _net(d, mix(da, "#ffffff", .06), q) for d, q in zip(ds, w))


def ban_tay(dang: str, da: str) -> str:
    """Bàn tay, gốc ở cổ tay, ngón hướng +x, ngón cái phía -y. Rộng khoảng 60, dài khoảng 120."""
    long = "M-14 -24C6 -31 34 -35 56 -30C70 -24 72 22 58 30C36 36 6 30 -14 23Z"
    if dang == "tro":
        return (_ngon(("M50 -19L122 -23",), da, (17,)) + _k(long, da, bong=.5) + _ngon(("M58 0Q80 2 72 13Q62 18 48 13", "M56 14Q74 18 65 27Q54 30 42 25", "M22 -24Q44 -34 56 -14Q58 -3 46 1"), da, (17, 16, 16)))
    if dang == "xoe":
        return (_ngon(("M52 -21L108 -39", "M57 -7L122 -11", "M56 8L117 17", "M50 21L98 41", "M10 -20Q28 -46 54 -66"), da, (17, 17.5, 17, 14.5, 18)) + _k(long, da, bong=.5)
                + _net("M10 -14Q34 -12 40 12M52 -20Q46 2 52 20", dam(da, .3), 3, .4) + _net("M12 -15Q22 -32 36 -46", mix(da, "#ffffff", .06), 15))
    if dang == "nam":   # ngón khum lại như đang cầm, đang ôm
        return (_k(long, da, bong=.5) + _ngon(("M54 -20Q88 -22 84 -4", "M58 -6Q92 -4 84 11", "M56 9Q86 14 76 25", "M48 21Q72 28 62 35", "M14 -22Q38 -46 60 -40"), da, (17, 17, 16, 14, 17)))
    return (_ngon(("M46 21Q80 28 98 22", "M54 9Q92 15 114 9", "M56 -5Q96 -3 120 -6", "M52 -18Q88 -20 110 -20", ), da, (14.5, 16.5, 17, 16.5)) + _k(long, da, bong=.5) + _ngon(("M12 -20Q36 -40 64 -40",), da, (17,)))


def _ong(diem, r) -> str:
    """Đường bao của một ống cong đi qua các điểm, bán kính đổi dần."""
    trai, phai = [], []
    for i, (x, y) in enumerate(diem):
        a, b = diem[max(0, i - 1)], diem[min(len(diem) - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy) or 1
        trai.append((x - dy / d * r[i], y + dx / d * r[i]))
        phai.append((x + dy / d * r[i], y - dx / d * r[i]))
    q = trai + phai[::-1]
    # làm tròn: đi qua trung điểm, điểm bao làm điểm kéo
    m = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(q, q[1:] + q[:1])]
    return f"M{n(m[-1][0])} {n(m[-1][1])}" + "".join(f"Q{n(a[0])} {n(a[1])} {n(b[0])} {n(b[1])}" for a, b in zip(q, m)) + "Z"


HUONG = {  # tư thế: (dáng bàn tay, hướng ngón của tay phải tính bằng độ, lật ngón cái)
    "om_ma": ("tha", -104, 1), "om_dau": ("tha", -112, 1), "cam": ("nam", -150, 1), "gio_tay": ("xoe", -84, 1), "che_mui": ("tha", 200, 1), "vay": ("xoe", -80, 1), "om_bung": ("tha", 176, 1), "gai": ("nam", -120, 1), "thich": ("xoe", -72, 1)}


def _tay(k: int, hand, tay: str, ao: str, da: str, dai: bool, t: float, than: str) -> str:
    vx, vy = k * 170, 326
    if hand is None:   # buông xuôi
        dang, goc, lat, hx, hy = "tha", 90 + k * 3, -k, k * 236, 760
    elif len(hand) > 2:
        dang, goc, (hx, hy) = "tro", hand[2], hand[:2]
        lat = k if abs(cos(math.radians(goc))) < .3 else (1 if cos(math.radians(goc)) > 0 else -1)
    else:
        dang, goc, lat = HUONG.get(tay, ("tha", -90, 1))
        goc, lat, (hx, hy) = goc if k > 0 else 180 - goc, lat * k, {"om_ma": (k * 158, 128), "che_mui": (30, 74), "cam": (k * 122, 470)}.get(tay, hand)
        if tay == "vay":
            goc += sin(t * 9) * 12
    a = math.radians(goc)
    cx, cy = hx - cos(a) * 44, hy - sin(a) * 44   # cổ tay
    dx, dy = cx - vx, cy - vy
    d = min(math.hypot(dx, dy), 424) or 1
    cao = math.sqrt(max(0, min(214, max(146, d * .62)) ** 2 - (d / 2) ** 2))   # tay gập gần người thì ngắn lại như nhìn thẳng
    nx, ny = -dy / d, dx / d
    q = max(((nx, ny), (-nx, -ny)), key=lambda z: z[0] * k + z[1] * .8)   # khuỷu chìa ra ngoài và xuống dưới
    ex, ey = vx + dx / 2 + q[0] * cao, vy + dy / 2 + q[1] * cao
    diem, r = [], []
    for i in range(13):   # vai -> khuỷu -> cổ tay, khuỷu bo tròn
        u = i / 12
        if u < .4:
            z = u / .4 * .8
            x, y = vx + (ex - vx) * z, vy + (ey - vy) * z
        elif u > .6:
            z = .2 + (u - .6) / .4 * .8
            x, y = ex + (cx - ex) * z, ey + (cy - ey) * z
        else:
            z = (u - .4) / .2
            p0, p2 = (vx + (ex - vx) * .8, vy + (ey - vy) * .8), (ex + (cx - ex) * .2, ey + (cy - ey) * .2)
            x, y = ((1 - z) ** 2 * p0[j] + 2 * z * (1 - z) * e + z * z * p2[j] for j, e in enumerate((ex, ey)))
        diem.append((x, y))
        r.append(50 - 14 * min(1, u / .5) if u < .5 else 36 - 12 * (u - .5) / .5)
    het = 12 if dai else 6
    s = g(ban_tay(dang, da), cx, cy, 1.0, goc, sy=lat)
    s += _k(_ong(diem[max(0, het - 2):], r[max(0, het - 2):]), da, bong=.6, gap=True) if not dai else ""
    ao_d = diem[:het + 1]
    ao_r = [v + 9 for v in r[:het + 1]]
    x, y = ao_d[-1]
    x0, y0 = ao_d[-2]
    m = math.degrees(math.atan2(y - y0, x - x0))
    ao_r[0] *= .74
    o = _ong(ao_d, ao_r)
    s += _k(o, ao, bong=.8, gap=True)
    co = ao_r[-1] - 1
    s += (f'<radialGradient id="v{ao[1:]}"><stop offset=".45" stop-color="{ao}"/><stop offset="1" stop-color="{ao}" stop-opacity="0"/></radialGradient><clipPath id="w{abs(hash(o)) % 10 ** 9}"><path d="{o}"/><path d="{than}"/></clipPath>'
          f'<circle cx="{n(vx - k * 14)}" cy="{vy + 10}" r="86" fill="url(#v{ao[1:]})" clip-path="url(#w{abs(hash(o)) % 10 ** 9})"/>')   # vai liền với thân, không lộ khớp
    return s + g(_k(f"M-22 {n(-co)}Q-16 0 -22 {n(co)}L4 {n(co + 2)}Q11 0 4 {n(-co - 2)}Z", nhat(ao, .22), bong=0), x, y, 1, m)


# --- thân ----------------------------------------------------------------------------

def _dang_than(kieu) -> str:
    w = 0 if kieu in ("nu", "ba", "ban_nu") else 14
    return (f"M-62 234C-104 254 {-176 - w} 258 {-206 - w} 312C{-226 - w} 372 -204 460 {-178 - w} 550C{-164 - w} 640 -190 770 -210 900L-226 1500H226L210 900C190 770 {164 + w} 640 {178 + w} 550C204 460 {226 + w} 372 {206 + w} 312C{176 + w} 258 104 254 62 234Q0 262 -62 234Z")


def _than(kieu, ao, da) -> str:
    nu, d = kieu in ("nu", "ba", "ban_nu"), _dang_than(kieu)
    nep = _net("M-160 450Q-134 500 -140 570M160 450Q134 500 140 570M-150 660Q-90 700 -40 694M150 720Q100 752 50 746", dam(ao, .4), 6, .28) + _net("M-120 330Q-140 420 -120 520", nhat(ao, .6), 16, .2)
    if nu:   # cổ sơ mi, hàng nút
        them = _net("M0 372V1500", dam(ao, .4), 4, .4) + "".join(f'<circle cx="-13" cy="{y}" r="7.5" fill="#fff"/><circle cx="-13" cy="{y}" r="7.5" fill="none" stroke="{dam(ao, .4)}" stroke-width="2" stroke-opacity=".5"/>' for y in (430, 530, 630, 730, 830))
        co = f'<path d="M-58 226Q-30 300 0 372Q30 300 58 226L40 200H-40Z" fill="{dam(da, .06)}"/>' + "".join(g(_k("M-62 224C-88 236 -104 262 -108 292Q-70 326 -34 350Q-12 366 0 376Q-26 300 -52 232Z", "#ffffff" if kieu != "ba" else nhat(ao, .6), bong=.6), sx=k) for k in (1, -1))
    elif kieu in ("nam", "ong"):   # áo sơ mi mở cổ, áo phông trong
        them = _net("M0 380V1500", dam(ao, .4), 4, .45) + "".join(f'<circle cx="13" cy="{y}" r="7.5" fill="{nhat(ao, .7)}"/>' for y in (440, 550, 660, 770))
        co = f'<path d="M-60 226Q-30 320 0 384Q30 320 60 226L40 200H-40Z" fill="#f6f4f2"/><path d="M-54 218Q0 300 54 218L40 196H-40Z" fill="{dam(da, .08)}"/>' + "".join(g(_k("M-64 222C-88 234 -112 262 -114 300L-58 356L-40 326L0 384Q-34 306 -56 230Z", nhat(ao, .12), bong=.6), sx=k) for k in (1, -1))
    else:   # áo phông cổ tròn
        them = _net("M-88 236Q0 344 88 236", dam(ao, .4), 5, .4)
        co = f'<path d="M-62 222Q0 306 62 222L44 196H-44Z" fill="{dam(da, .08)}"/>' + _net("M-70 232Q0 318 70 232", nhat(ao, .18), 17)
    return _k(d, ao, nep + them, bong=1.5, ngang=True) + co


# --- mặt cận cảnh --------------------------------------------------------------------

def _nen_toc(c) -> str:
    """Tóc sau gáy phủ kín khung: tô thẳng, không cần cắt."""
    dn, mau = _gr(c)
    return f'{dn}<path d="M-600 -1040H600V1040H-600Z" fill="{mau}"/>'


def can_mat(da, ban, t) -> str:
    """Gương mặt phủ kín khung, cười hở răng. ban: răng ố tới đâu (0 đến 1)."""
    toc, moi, chop = "#3d2730", "#d65f70", (t % 3.1) > 2.98
    out = _nen_toc(dam(toc, .2)) + _soi([f"M{x} -700Q{x + (60 if x < 0 else -60)} 100 {x - (40 if x < 0 else -40)} 1200" for x in (-560, -510, -465, 465, 510, 560)], toc, 11)
    out += f'<path d="M-190 470C-180 700 -200 800 -330 880L-700 1000V1400H700V1000L330 880C200 800 180 700 190 470Z" fill="{dam(da, .1)}"/><path d="M-196 480H196V640Q0 850 -196 640Z" fill="{dam(da, .5)}" fill-opacity=".26"/>'
    out += _k("M-330 868L-720 990V1400H720V990L330 868Q180 1080 0 1080T-330 868Z", "#6fa8dc", bong=1.5)
    d = "M-430 -560C-440 -200 -432 60 -386 230C-340 400 -190 590 0 600C190 590 340 400 386 230C432 60 440 -200 430 -560Q0 -1000 -430 -560Z"
    trong = (f'<radialGradient id="cmb" cx=".46" cy=".45" r=".62"><stop offset=".55" stop-color="{dam(da, .4)}" stop-opacity="0"/><stop offset="1" stop-color="{dam(da, .4)}" stop-opacity=".42"/></radialGradient><path d="{d}" fill="url(#cmb)"/>'
             f'<path d="M-440 -900H440V-380Q300 -560 110 -640Q-120 -520 -330 -420L-440 -200Z" fill="{dam(da, .45)}" fill-opacity=".16"/>')
    out += _k(d, da, trong, bong=1.6) + '<radialGradient id="cma"><stop offset="0" stop-color="#ff6b78" stop-opacity=".45"/><stop offset="1" stop-color="#ff6b78" stop-opacity="0"/></radialGradient>'
    for k in (-1, 1):
        out += g(mot_mat(k, .1 if chop else 1, sin(t * .8) * 4, "#6a3f26", True, 2.75), k * 184, -226) + g(_may(k, -62, -58, 13, mix(toc, "#6b4a3a", .3), 9), k * 194, -262, 2.75) + f'<ellipse cx="{k * 272}" cy="30" rx="128" ry="98" fill="url(#cma)"/>'
    out += _net("M-34 -8Q-20 14 0 9Q20 14 34 -8", dam(da, .42), 10, .8) + _net("M-52 -34Q-66 -8 -44 2M52 -34Q66 -8 44 2", dam(da, .4), 8, .5) + f'<path d="M22 -150Q36 -60 44 -26Q30 -14 18 -18Q26 -80 22 -150Z" fill="{dam(da, .3)}" fill-opacity=".2"/><ellipse cx="-4" cy="-34" rx="13" ry="17" fill="#fff" fill-opacity=".45"/>'
    mo = 1 + .07 * sin(t * 1.7)   # miệng cười: môi, hàm răng, lưỡi
    h = f"M-236 150C-150 {n(176 * mo)} -70 {n(184 * mo)} 0 {n(184 * mo)}S150 {n(176 * mo)} 236 150C204 {n(286 * mo)} 110 {n(356 * mo)} 0 {n(358 * mo)}S-204 {n(286 * mo)} -236 150Z"
    out += f'<path d="M-262 138C-190 122 -90 104 -44 104Q-16 104 0 118Q16 104 44 104C90 104 190 122 262 138C226 {n(312 * mo)} 124 {n(398 * mo)} 0 {n(400 * mo)}S-226 {n(312 * mo)} -262 138Z" fill="{moi}"/>' + _net(f"M-120 {n(376 * mo)}Q0 {n(398 * mo)} 110 {n(377 * mo)}", "#ffffff", 9, .35)
    out += f'<path d="{h}" fill="#5b1622"/><clipPath id="cmm"><path d="{h}"/></clipPath><g clip-path="url(#cmm)"><ellipse cx="0" cy="{n(372 * mo)}" rx="120" ry="52" fill="#e0697a"/>'
    vang = mix("#fdfdfb", "#dba62c", min(1, ban) * .86)
    for hang, (y, cao, rong) in enumerate(((300, 60, (44, 44, 46, 44, 60)), (150, 112, (64, 54, 50, 42, 34)))):
        for k in (-1, 1):
            x = 0
            for i, w in enumerate(rong):
                c, y0 = mix(vang, "#b9811d", ban * .4 * rnd(i + hang * 13 + k)), y + 14 * (1 - (x / 236) ** 2)
                a, z, duoi = k * (x + 1.5), k * (x + w - 1.5), y0 + cao - i * 7 * hang
                out += (f'<path d="M{n(a)} {n(y0 - 40)}V{n(duoi - 12)}Q{n(a)} {n(duoi)} {n(a + k * 12)} {n(duoi)}H{n(z - k * 12)}Q{n(z)} {n(duoi)} {n(z)} {n(duoi - 12)}V{n(y0 - 40)}Z" fill="{c}" stroke="{mix(c, "#7d4a3a", .3)}" stroke-width="3"/>' if hang else
                        f'<rect x="{n(min(a, z))}" y="{n(y0 - 10)}" width="{w - 3}" height="90" rx="11" fill="{mix(c, "#7d4a3a", .1)}" stroke="{mix(c, "#7d4a3a", .3)}" stroke-width="3"/>')
                if hang:
                    out += _net(f"M{n(a + k * w * .26)} {n(y0 + 26)}V{n(duoi - 36)}", "#ffffff", n(w * .16), round(.8 - .6 * ban, 2))
                x += w
    if ban > .25:
        out += "".join(el((rnd(i) - .5) * 380, 184 + rnd(i + 5) * 84, 6 + rnd(i + 2) * 8, 4 + rnd(i + 3) * 7, "#7c4a16", 0, f'opacity="{.5 * ban:.2f}"') for i in range(14))
    out += '<path d="M-240 140H240V186Q0 226 -240 186Z" fill="#5b1622" fill-opacity=".16"/></g>' + _net("M-286 118Q-306 150 -290 186M286 118Q306 150 290 186", dam(da, .4), 9, .4)
    if ban < .12:
        out += "".join(g('<path d="M0 -60Q8 -8 60 0Q8 8 0 60Q-8 8 -60 0Q-8 -8 0 -60Z" fill="#ffffff"/>', x, y, .3 + .45 * abs(sin(t * 3 + i))) for i, (x, y) in enumerate(((168, 196), (-128, 214), (30, 206))))
    return out + _k("M-640 -1100H640V-60C560 -120 470 -260 432 -420C300 -480 170 -570 90 -700C-30 -560 -230 -470 -400 -430C-450 -250 -540 -120 -640 -60Z", toc,
                    _soi(("M84 -720Q-60 -570 -410 -480", "M70 -770Q-120 -620 -440 -540", "M100 -720Q220 -560 430 -480", "M120 -770Q280 -620 470 -540", "M60 -830Q-200 -700 -500 -560", "M-440 -420Q-500 -260 -600 -150", "M440 -420Q500 -260 600 -150"), toc, 9), bong=0)


# --- ghép ----------------------------------------------------------------------------

def nguoi(kieu="nu", mood="vui", t=0.0, talk=0.0, tay="buong", ao=None, cam="", nghieng=0.0) -> str:
    kieu = kieu if kieu in NGUOI else "nu"
    da, toc, ao0 = NGUOI[kieu]
    ao = ao or ao0
    tho, lac = sin(t * 2.2) * 3, sin(t * 1.3) * 2 + nghieng + {"buon": 3, "lo": -3, "met": 4, "yeu": -4}.get(mood, 0)
    sau, truoc = _toc(kieu, toc, t)
    d = {"be": MAT_BE, "nam": MAT_NAM, "ban_nam": MAT_NAM, "ong": MAT_NAM}.get(kieu, MAT)
    co = _k("M-46 110C-44 170 -46 204 -66 232Q0 290 66 232C46 204 44 170 46 110Z", dam(da, .05), f'<path d="M-60 120H60V176Q0 232 -60 176Z" fill="{dam(da, .45)}" fill-opacity=".3"/>', bong=.4)
    tai = "".join(g(_k("M150 -20C176 -44 198 -20 190 16C184 48 166 62 150 50Z", dam(da, .03), bong=.3) + _net("M164 -8Q182 -12 178 12Q176 28 164 34", dam(da, .42), 4, .5), sx=k) for k in (-1, 1)) if kieu != "ban_nu" else ""
    trong = f'<path d="M-170 -210H170V-40Q120 -96 40 -112Q-60 -104 -150 -10L-170 40Z" fill="{dam(da, .4)}" fill-opacity=".13"/>'   # bóng tóc đổ lên trán
    face = mat_nguoi(kieu, mood, t, talk, da, toc)
    if kieu in ("ba", "ong"):
        face += _net("M-112 14a44 40 0 1 0 88 0a44 40 0 1 0 -88 0M24 14a44 40 0 1 0 88 0a44 40 0 1 0 -88 0M-24 8q24 -14 48 0M-112 8L-156 -4M112 8L156 -4", "#6b4b57", 5.5) + _net("M-92 -4l16 -14M44 -4l16 -14", "#ffffff", 5, .6)
    if kieu == "ong":
        face += _k("M0 76Q-40 62 -62 90Q-30 98 0 88Q30 98 62 90Q40 62 0 76Z", toc, bong=.2)
    if kieu == "nu":   # khuyên tai nhỏ
        face += "".join(f'<circle cx="{k * 158}" cy="62" r="8" fill="#ffd56b"/>' for k in (-1, 1))
    L, R = TAY.get(tay, TAY["buong"])
    if tay == "vay":
        R = (R[0] + sin(t * 9) * 26, R[1])
    if tay in ("chi_len", "chi_trai", "chi_phai", "chi_san_pham"):
        L, R = (tuple([q[0] + sin(t * 4) * 6, *q[1:]]) if q else None for q in (L, R))
    if tay == "gai" and R:
        R = (R[0] + sin(t * 14) * 12, R[1] + cos(t * 14) * 8)
    dai = kieu in ("ba", "ong")
    canh = "".join(_tay(k, q, tay, ao, da, dai, t, _dang_than(kieu)) for k, q in sorted(((-1, L), (1, R)), key=lambda z: z[1] is not None))
    return g(sau, 0, tho, r=lac) + g(co + _than(kieu, ao, da), 0, tho * .4) + g(tai + _k(d, da, trong, bong=1.1) + face + truoc, 0, tho, r=lac) + cam + canh
