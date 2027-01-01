"""Bộ hình hoạt hình của mục Bán hàng: nhân vật, đồ vật có mặt, bối cảnh, nhãn chữ. Mọi thứ là SVG vẽ bằng code, không tốn tiền ảnh.

Mỗi hàm vẽ trả về chuỗi SVG quanh gốc (0, 0). Hình là hàm thuần của thời gian t nên chia khung cho nhiều tiến trình vẫn khớp nhau.
ban_hang_dung.py đặt các hình này vào khung và cho chúng cử động theo lời đọc.
"""
import math
from functools import lru_cache
from html import escape
from pathlib import Path

W, H = 1080, 1920
MUC = "#2d1b33"   # màu mực của mọi đường viền
FONTS = Path(__file__).resolve().parent / "fonts"
FONT_FILES = [str(FONTS / "Baloo2-700.ttf"), str(FONTS / "Baloo2-800.ttf")]
MOODS = {"vui": "vui", "cuoi": "cười tít mắt", "buon": "buồn", "dau": "đau, khổ sở", "ngac": "ngạc nhiên", "gian": "tức giận, gian ác", "lo": "lo lắng, đổ mồ hôi",
         "met": "mệt, lờ đờ", "yeu": "mê tít, mắt trái tim"}
sin, cos, pi = math.sin, math.cos, math.pi


# --- công cụ nhỏ -------------------------------------------------------------

def n(v) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def g(inner: str, x=0.0, y=0.0, s=1.0, r=0.0, o=1.0, sx=1.0, sy=1.0) -> str:
    if s <= .002 or o <= .004 or not inner:
        return ""
    return (f'<g transform="translate({x:.1f} {y:.1f}) rotate({r:.2f}) scale({s * sx:.4f} {s * sy:.4f})"'
            + (f' opacity="{min(1, o):.3f}"' if o < 1 else "") + f">{inner}</g>")


def mix(a: str, b: str, p: float) -> str:
    x, y = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b))
    return "#" + "".join(f"{round(u + (v - u) * p):02x}" for u, v in zip(x, y))


def dam(c, p=.22):
    return mix(c, "#2b1140", p)


def nhat(c, p=.35):
    return mix(c, "#ffffff", p)


def rnd(i) -> float:
    x = sin(i * 91.7 + 47.3) * 24634.6345
    return x - math.floor(x)


class But:
    """Bút vẽ: kiểu viền đậm (nhãn dán), phẳng (không viền) hoặc mềm (không viền, tô bóng chuyển màu).
    ban: hình đang vẽ ố bẩn tới đâu (0 đến 1). nhan: mức làm nổi, riêng cho vòng tròn màu.
    truyen: hàm vẽ mặt riêng của kiểu "Truyện hài" (vừa tô bóng vừa viền đậm); None là các kiểu khác."""
    vien, mem, ban, nhan, truyen = True, False, 0.0, 0.0, None


def _to(fill: str) -> tuple:
    """(khai báo, màu tô) chuyển màu nhẹ cho kiểu mềm; màu trong suốt hay "none" thì giữ nguyên."""
    if not But.mem or len(fill) != 7 or fill[0] != "#":
        return "", fill
    return (f'<linearGradient id="m{fill[1:]}" x1=".15" y1="0" x2=".7" y2="1"><stop offset="0" stop-color="{nhat(fill, .3)}"/><stop offset=".5" stop-color="{fill}"/><stop offset="1" stop-color="{dam(fill, .17)}"/></linearGradient>', f"url(#m{fill[1:]})")


def _o(level: float) -> str:
    """Vết ố lấm tấm, nhiều và đậm dần."""
    mau = ("#8a5a24", "#a9742c", "#6d4420", "#c08c3a")
    return "".join(f'<circle cx="{(rnd(i) - .5) * 460:.0f}" cy="{(rnd(i + 31) - .5) * 460:.0f}" r="{(9 + rnd(i + 57) * 24) * min(1, level * 1.5 - i / 60):.1f}" fill="{mau[i % 4]}" opacity="{.35 + rnd(i + 11) * .4:.2f}"/>' for i in range(int(min(1, level * 1.5) * 60)) if level * 1.5 - i / 60 > .02)


def net(w=9) -> str:
    return f'stroke="{MUC}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"' if But.vien else ""


def p(d, fill="none", w=9, more="") -> str:
    k, mau = _to(fill)
    return f'{k}<path d="{d}" fill="{mau}" {net(w)} {more}/>'


def day(d, color=MUC, w=9) -> str:
    """Đường nét luôn hiện, kể cả ở kiểu phẳng."""
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'


def el(cx, cy, rx, ry, fill, w=9, more="") -> str:
    k, mau = _to(fill) if w and min(rx, ry) > 24 else ("", fill)
    return f'{k}<ellipse cx="{n(cx)}" cy="{n(cy)}" rx="{n(rx)}" ry="{n(ry)}" fill="{mau}" {net(w) if w else ""} {more}/>'


def hop(x, y, w, h, r, fill, line=9, more="") -> str:
    k, mau = _to(fill) if line and min(w, h) > 24 else ("", fill)
    return f'{k}<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" rx="{n(r)}" fill="{mau}" {net(line) if line else ""} {more}/>'


def khoi(d, fill, w=9) -> str:
    """Một khối: màu nền, mảng bóng lệch phải dưới, vệt sáng, rồi viền."""
    key = f"c{abs(hash((d, fill))) % 10 ** 9}"
    if But.mem:
        if But.ban > .02:
            fill = mix(fill, "#c79a3a", .62 * But.ban)
        k, mau = _to(fill)
        return (f'{k}<clipPath id="{key}"><path d="{d}"/></clipPath><path d="{d}" fill="{mau}"/><g clip-path="url(#{key})">'
                f'<radialGradient id="sang" cx=".3" cy=".2" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient><path d="{d}" fill="url(#sang)"/>'
                f'<path d="{d}" fill="none" stroke="{dam(fill, .3)}" stroke-width="44" transform="translate(10 12)" opacity=".16"/><path d="{d}" fill="none" stroke="{dam(fill, .3)}" stroke-width="20" transform="translate(5 6)" opacity=".2"/>'
                + (_o(But.ban) if But.ban > .02 else "") + f'</g><path d="{d}" fill="none" stroke="{nhat(fill, .7)}" stroke-width="5" stroke-linejoin="round" opacity=".75"/>' + (p(d, "none", w) if But.truyen else ""))
    return (f'<clipPath id="{key}"><path d="{d}"/></clipPath><path d="{d}" fill="{fill}"/><g clip-path="url(#{key})">'
            f'<path d="{d}" fill="none" stroke="{dam(fill, .16)}" stroke-width="54" transform="translate(14 16)" opacity=".75"/>'
            f'<path d="{d}" fill="none" stroke="{nhat(fill, .55)}" stroke-width="16" transform="translate(-13 -13)" opacity=".8"/></g>'
            + (p(d, "none", w) if But.vien else ""))


# --- khuôn mặt, gắn được lên mọi vật -----------------------------------------

def mat(mood="vui", t=0.0, talk=0.0, s=1.0, y=0.0, x=0.0, gap=54, ma="#ff7f9b") -> str:
    if But.truyen:
        return g(But.truyen(mood, t, talk), x, y, s)
    chop = .12 if (t % 2.9) > 2.78 else 1
    out = el(-gap - 30, 34, 23, 13, ma, 0, 'opacity=".5"') + el(gap + 30, 34, 23, 13, ma, 0, 'opacity=".5"') if ma else ""

    def tron(cx, big=1.0, lech=(0, 0)):
        if But.mem:   # mắt có lòng trắng, liếc nhẹ qua lại
            nhin = sin(t * .9) * 5
            mi = f'<path d="M-29 -4A29 33 0 0 1 29 -4Z" fill="{MUC}" opacity=".16"/>' if mood in ("buon", "gian") else ""
            return (f'<g transform="translate({cx} 0) scale(1 {chop})">' + el(0, 0, 29, 33, "#ffffff", 0, 'stroke="#2d1b33" stroke-opacity=".28" stroke-width="3"') + el(nhin, 5, 15, 17, "#2a1a1e", 0) + el(nhin - 5, -2, 5, 6, "#ffffff", 0) + mi + "</g>")
        return (f'<g transform="translate({cx} 0) scale(1 {chop})">' + el(0, 0, 19 * big, 25 * big, MUC, 0)
                + el(-6 * big + lech[0], -9 * big + lech[1], 8 * big, 9 * big, "#fff", 0) + el(7 * big + lech[0], 9 * big + lech[1], 4 * big, 4 * big, "#fff", 0) + "</g>")
    if mood == "cuoi":
        out += day(f"M{-gap - 21} 8Q{-gap} -26 {-gap + 21} 8M{gap - 21} 8Q{gap} -26 {gap + 21} 8", w=11)
    elif mood == "dau":
        out += day(f"M{-gap - 19} -17L{-gap + 17} 0L{-gap - 19} 17M{gap + 19} -17L{gap - 17} 0L{gap + 19} 17", w=11)
    elif mood == "ngac":
        out += "".join(el(c, 0, 27, 31, "#fff", 6) + (el(c, 0, 27, 31, "none", 0, f'stroke="{MUC}" stroke-width="5"') if not But.vien else "") + el(c, 1, 11, 13, MUC, 0) for c in (-gap, gap))
    elif mood == "met":
        out += "".join(el(c, 5, 19, 20, MUC, 0) + el(c - 5, 9, 6, 6, "#fff", 0) + day(f"M{c - 26} -4H{c + 26}", w=12) for c in (-gap, gap)) + day(f"M{-gap - 16} 34q16 9 32 0M{gap - 16} 34q16 9 32 0", "#8b6f9c", 6)
    elif mood == "yeu":
        k = 1 + .12 * sin(t * 9)
        out += "".join(g(p("M0 26C-34 2 -28 -26 -10 -24Q-2 -23 0 -12Q2 -23 10 -24C28 -26 34 2 0 26Z", "#ff3d6e", 5), c, 0, k) for c in (-gap, gap))
    else:
        out += tron(-gap, lech=(5, -3) if mood == "lo" else (0, 0)) + tron(gap, lech=(5, -3) if mood == "lo" else (0, 0))
    may = {"buon": f"M{-gap - 24} -36Q{-gap} -52 {-gap + 20} -56M{gap + 24} -36Q{gap} -52 {gap - 20} -56", "dau": f"M{-gap - 24} -36L{-gap + 18} -54M{gap + 24} -36L{gap - 18} -54",
           "gian": f"M{-gap - 28} -58L{-gap + 24} -34M{gap + 28} -58L{gap - 24} -34", "ngac": f"M{-gap - 20} -56q20 -16 40 0M{gap - 20} -56q20 -16 40 0",
           "lo": f"M{-gap - 22} -40Q{-gap} -56 {-gap + 20} -54M{gap + 22} -40Q{gap} -56 {gap - 20} -54"}.get(mood)
    if may:
        out += day(may, w=10)
    mo = talk * 24
    if mood in ("vui", "cuoi", "yeu", "gian") and (mood != "vui" or talk > .08):
        w, h = (34, 26 + mo) if mood != "gian" else (32, 16 + mo)
        top = 40 if mood != "gian" else 46
        d = f"M{-w} {top}Q0 {top + (10 if mood != 'gian' else -10)} {w} {top}Q{w - 2} {n(top + h * 1.25)} 0 {n(top + h * 1.25)}Q{-w + 2} {n(top + h * 1.25)} {-w} {top}Z"
        out += f'<path d="{d}" fill="#8c1d3b"/>' + el(0, top + h * 1.05, w * .52, h * .34, "#ff7d92", 0) + day(d, w=8)
    elif mood == "vui":
        out += day("M-24 42Q0 68 24 42", w=10)
    elif mood == "ngac" or talk > .15:
        out += el(0, 58, 14 + talk * 6, (20 if mood == "ngac" else 7) + talk * 14, "#8c1d3b", 0) + el(0, 58, 14 + talk * 6, (20 if mood == "ngac" else 7) + talk * 14, "none", 0, f'stroke="{MUC}" stroke-width="8"')
    elif mood in ("buon", "met"):
        out += day("M-22 62Q0 42 22 62", w=10)
    else:  # đau, lo: miệng lượn sóng
        out += day("M-32 56q8 -14 16 0t16 0t16 0t16 0", w=9)
    if mood == "lo":
        out += p(f"M{gap + 52} {n(-52 + (t * 50) % 40)}q18 26 0 34q-18 -8 0 -34Z", "#7fd0ff", 5)
    if mood == "dau":
        out += "".join(p(f"M{c} {n(18 + (t * 90 + i * 20) % 44)}q11 17 0 22q-11 -5 0 -22Z", "#7fd0ff", 4) for i, c in enumerate((-gap - 12, gap + 12)))
    return g(out, x, y, s)


# --- người -------------------------------------------------------------------

NGUOI = {  # kiểu: da, tóc, áo
    "nu": ("#ffd9bd", "#4a2c3f", "#ff8fa8"), "nam": ("#f8cba6", "#33241f", "#4bb3a7"), "be": ("#ffdcc2", "#5a3726", "#ffc94d"),
    "ba": ("#f3c9a8", "#cfc9d6", "#a98bd6"), "ong": ("#eec09a", "#dcd8de", "#6f9bd1"), "ban_nu": ("#ffd2b0", "#2c2230", "#f2b134"), "ban_nam": ("#eebc93", "#231b22", "#e2725b")}
TAY = {  # vị trí hai bàn tay so với tâm mặt, và hướng ngón trỏ (độ) nếu có
    "buong": (None, None), "chi_len": (None, (262, 60, -90)), "chi_trai": ((-330, 210, 180), None), "chi_phai": (None, (330, 210, 0)), "om_ma": ((-138, 92), (138, 92)),
    "om_dau": ((-168, -78), (168, -78)), "cam": ((-128, 452), (128, 452)), "gio_tay": ((-292, -20), (292, -20)), "che_mui": (None, (36, 52)), "vay": (None, (286, -10)),
    "om_bung": ((-70, 520), (80, 500)), "gai": (None, (176, -96)), "thich": ((-292, 90), (292, 90)), "chi_san_pham": ((-330, 60, 190), None)}


def _tay(side: int, hand, ao: str, da: str, t: float) -> str:
    vx, vy = side * 188, 352
    hx, hy = hand[0], hand[1]
    dx, dy = hx - vx, hy - vy
    d = min(math.hypot(dx, dy), 418) or 1
    cao = math.sqrt(max(0, 210 ** 2 - (d / 2) ** 2))
    nx, ny = -dy / d, dx / d
    k = max(((1, nx, ny), (-1, -nx, -ny)), key=lambda q: q[1] * side * 1.0 + q[2] * .8)  # khuỷu chìa ra ngoài và xuống dưới
    ex, ey = vx + dx / 2 + k[1] * cao, vy + dy / 2 + k[2] * cao
    cx, cy = ex + (hx - ex) * .62, ey + (hy - ey) * .62
    ax, ay, bx, by = vx + (ex - vx) * .6, vy + (ey - vy) * .6, ex + (cx - ex) * .55, ey + (cy - ey) * .55
    ong, tay = f"M{n(vx)} {vy}L{n(ax)} {n(ay)}Q{n(ex)} {n(ey)} {n(bx)} {n(by)}L{n(cx)} {n(cy)}", f"M{n(bx)} {n(by)}L{n(hx)} {n(hy)}"
    out = (day(tay, MUC, 72) if But.vien else "") + day(tay, da, 54) + (day(ong, MUC, 104) if But.vien else "") + day(ong, dam(ao, .07), 86)
    if len(hand) > 2:
        a = math.radians(hand[2])
        f = f"M{n(hx)} {n(hy)}l{n(cos(a) * 86)} {n(sin(a) * 86)}"
        out += (day(f, MUC, 44) if But.vien else "") + day(f, da, 27)
    return out + el(hx, hy, 43, 41, da) + day(f"M{n(hx - 14)} {n(hy + 14)}q3 13 13 12M{n(hx + 6)} {n(hy + 15)}q4 11 13 7", dam(da, .3), 5)


def nguoi(kieu="nu", mood="vui", t=0.0, talk=0.0, tay="buong", ao=None, cam="", nghieng=0.0) -> str:
    """Bán thân, gốc ở giữa mặt, đầu cao khoảng 420, thân kéo dài hết khung."""
    if But.mem:
        import ban_hang_nguoi

        return ban_hang_nguoi.nguoi(kieu, mood, t, talk, tay, ao, cam, nghieng)
    da, toc, ao0 = NGUOI.get(kieu, NGUOI["nu"])
    ao, nu, gia = ao or ao0, kieu in ("nu", "ba", "ban_nu"), kieu in ("ba", "ong")
    tho, lac = sin(t * 2.2) * 4, sin(t * 1.5) * 1.5 + nghieng
    sau = truoc = ""
    if kieu == "nu":      # tóc đuôi ngựa, mái thưa
        sau = g(khoi("M0 0C70 -60 190 -10 176 130C168 214 120 262 92 300C96 220 60 150 0 110Z", toc), 118, -150, 1, sin(t * 2.4) * 4) + khoi("M-206 10C-226 -262 226 -262 206 10Q206 74 178 96H-178Q-206 74 -206 10Z", toc)
        truoc = khoi("M-204 6C-218 -254 218 -254 204 6Q188 -46 168 -86Q120 -74 84 -112Q60 -70 6 -72Q-20 -76 -34 -104Q-70 -56 -140 -58Q-184 -52 -204 6Z", toc)
        truoc += p("M112 -206q24 -34 52 -8q30 -14 34 22q-18 26 -48 14q-34 10 -38 -28Z", "#ff5c8a", 7)
    elif kieu == "ban_nu":  # tóc ngắn ngang vai
        sau = khoi("M-216 -10C-232 -270 232 -270 216 -10L232 176Q150 214 0 206Q-150 214 -232 176Z", toc)
        truoc = khoi("M-206 40C-240 -258 240 -258 206 40Q190 -24 172 -70Q0 -30 -172 -70Q-190 -24 -206 40Z", toc)
    elif kieu == "ba":    # búi tóc
        sau = khoi("M-86 -216C-100 -316 100 -316 86 -216Q60 -160 0 -160T-86 -216Z", toc)
        truoc = khoi("M-202 14C-226 -262 226 -262 202 14Q184 -58 120 -106Q60 -140 0 -142Q-60 -140 -120 -106Q-184 -58 -202 14Z", toc)
    elif kieu == "ong":
        truoc = khoi("M-206 30C-222 -60 -196 -118 -156 -134Q-166 -60 -178 22ZM206 30C222 -60 196 -118 156 -134Q166 -60 178 22Z", toc)
    elif kieu == "be":
        truoc = khoi("M-198 -8C-216 -214 -120 -262 -14 -254Q-10 -300 34 -300Q22 -274 42 -254C140 -246 214 -190 198 -8Q176 -70 140 -96Q60 -78 6 -108Q-60 -76 -142 -92Q-180 -66 -198 -8Z", toc)
    else:                 # nam: mái vuốt lệch
        truoc = khoi("M-202 -4C-234 -150 -186 -238 -86 -248Q-20 -300 90 -266C204 -240 226 -140 202 -4Q186 -66 160 -104Q74 -82 -30 -132Q-86 -92 -150 -92Q-186 -58 -202 -4Z", toc)
    than = khoi("M-78 208Q-208 238 -246 372L-286 1500H286L246 372Q208 238 78 208Q0 268 -78 208Z", ao)
    co = p("M-52 130V214Q0 268 52 214V130Z", dam(da, .13))
    if nu:
        than += p("M-84 210Q-40 300 0 300Q40 300 84 210L112 236Q70 344 0 344Q-70 344 -112 236Z", "#ffffff", 7)
    else:
        than += day("M-88 214Q0 316 88 214", dam(ao, .35), 16)
    tai = "".join(el(k * 190, 14, 31, 38, da) + day(f"M{k * 190} 2q{k * 12} 12 0 26", dam(da, .28), 6) for k in (-1, 1))
    dau = khoi("M-190 -24C-196 -226 196 -226 190 -24C190 118 106 192 0 192S-190 118 -190 -24Z", da)
    mui = day("M-8 36q8 9 16 0", dam(da, .38), 7)
    kinh = (day("M-118 6a48 46 0 1 0 96 0a48 46 0 1 0 -96 0M22 6a48 46 0 1 0 96 0a48 46 0 1 0 -96 0M-22 0q22 -16 44 0", "#6b5a78", 8) if gia else "")
    if kieu == "ong":
        kinh += p("M0 58Q-44 40 -70 78Q-30 92 0 74Q30 92 70 78Q44 40 0 58Z", toc, 6)
    L, R = TAY.get(tay, TAY["buong"])
    if tay == "vay":
        R = (R[0] + sin(t * 9) * 34, R[1])
    if tay in ("chi_len", "chi_trai", "chi_phai", "chi_san_pham"):
        L, R = (tuple([q[0] + sin(t * 5) * 7, *q[1:]]) if q else None for q in (L, R))
    if tay == "gai" and R:
        R = (R[0] + sin(t * 14) * 14, R[1] + cos(t * 14) * 9)
    canh = "".join(_tay(k, q or (k * 262, 744), ao, da, t) for k, q in ((-1, L), (1, R)))
    face = mat(mood, t, talk, 1.22, 14, gap=62)
    return g(sau, 0, tho, r=lac) + g(than + co, 0, tho * .4) + g(tai + dau + truoc + mui + face + kinh, 0, tho, r=lac) + cam + canh


# --- đồ vật. Mỗi hàm nhận mau, mood, t, talk; mood rỗng thì không có mặt --------

def _co_mat(than: str, m, t, talk, y=0.0, s=1.0, x=0.0, gap=54) -> str:
    k = sin(t * 4.6) * .016
    return g(than + (mat(m, t, talk, s, y, x, gap) if m else ""), sx=1 + k, sy=1 - k)


def ao(mau="#5fb4ee", mood="", t=0.0, talk=0.0):
    d = "M-92 -214Q0 -150 92 -214L206 -168L292 -14L206 42L170 -12V214Q0 244 -170 214V-12L-206 42L-292 -14L-206 -168Z"
    return _co_mat(khoi(d, mau) + p("M-92 -214Q0 -150 92 -214Q0 -98 -92 -214Z", dam(mau, .3), 7), mood, t, talk, 10, 1.1)


def giay(mau="#ff6f61", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-220 70V-120Q-160 -80 -90 -122L20 -8Q160 10 218 70Z", mau) + hop(-226, 62, 452, 56, 26, "#fff") + day("M-72 -92l44 -26M-34 -56l44 -28M6 -18l40 -30", "#fff", 14), mood, t, talk, 6, .72, -110)


def rang(mau="#ffffff", mood="", t=0.0, talk=0.0):
    d = "M-158 -96C-170 -206 -64 -214 0 -172C64 -214 170 -206 158 -96C152 -8 134 40 118 132C104 218 52 218 38 128Q28 76 0 76T-38 128C-52 218 -104 218 -118 132C-134 40 -152 -8 -158 -96Z"
    return _co_mat(khoi(d, mau), mood, t, talk, -56, 1.05)


def vi_khuan(mau="#8ccf4d", mood="gian", t=0.0, talk=0.0):
    tua = "".join(f'<g transform="rotate({a + sin(t * 5 + a) * 7:.1f})">' + (day("M0 -96Q14 -124 0 -150", MUC, 32) if But.vien else "") + day("M0 -96Q14 -124 0 -150", dam(mau, .12), 17) + "</g>" for a in range(0, 360, 40))
    d = "M-120 -6C-128 -86 -62 -126 6 -118C82 -122 126 -66 120 6C126 78 66 124 -4 118C-78 126 -116 72 -120 -6Z"
    return _co_mat(g(tua, r=sin(t * 1.7) * 9) + khoi(d, mau) + "".join(el(x, y, r, r * .8, dam(mau, .22), 0) for x, y, r in ((-70, -72, 13), (76, -60, 10), (66, 78, 14))), mood, t, talk, -8, .86, gap=46)


def giot(mau="#56b9f2", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M0 -168C34 -96 118 -36 118 52C118 128 64 172 0 172S-118 128 -118 52C-118 -36 -34 -96 0 -168Z", mau), mood, t, talk, 34, .9)


def lan_da(mau="#ffc7a3", mood="", t=0.0, talk=0.0):
    lo = "".join(el(x, y, 9, 6, dam(mau, .25), 0) for x, y in ((-160, -76), (-86, -104), (90, -100), (164, -70), (-168, 84), (170, 88)))
    return _co_mat(khoi("M-216 -84Q-200 -140 -140 -132Q-70 -116 0 -132T140 -132Q200 -140 216 -84V76Q210 132 150 130H-150Q-210 132 -216 76Z", mau) + lo, mood, t, talk, -14, 1.05)


def soi_toc(mau="#5a3b2e", mood="", t=0.0, talk=0.0):
    k = sin(t * 2.6) * 24
    return _co_mat(khoi(f"M-58 230C-74 60 {n(-66 + k)} -110 {n(k * 2)} -290C{n(66 + k)} -110 74 60 58 230Q0 268 -58 230Z", mau) + el(0, 244, 82, 40, "#ffc7a3"), mood, t, talk, 96, .72, gap=42)


def soi_vai(mau="#8ec5f0", mood="", t=0.0, talk=0.0):
    soc = "".join(hop(-190, y, 380, 44, 14, mau, 6) for y in range(-168, 150, 74))
    doc = "".join(hop(x, -190, 44, 380, 14, nhat(mau, .35), 6) for x in range(-168, 150, 74))
    de = "".join(hop(-168 + i * 74 - 8, -168 + j * 74, 60, 44, 8, mau, 0) + day(f"M{-176 + i * 74} {-168 + j * 74}h60m-60 44h60", MUC if But.vien else dam(mau, .2), 5) for i in range(5) for j in range(5) if (i + j) % 2)
    return _co_mat(soc + doc + de + (el(0, 4, 128, 96, nhat(mau, .6), 7) if mood else ""), mood, t, talk, -4, .9)


def da_day(mau="#ff9aa8", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-70 -210H-8Q-6 -128 40 -140C150 -170 216 -78 196 34C174 160 40 210 -70 178Q-150 152 -196 196L-222 132Q-170 70 -112 92C-40 118 -62 40 -78 -30Q-92 -110 -70 -210Z", mau), mood, t, talk, 10, .95, 66)


def nao(mau="#ffb3c4", mood="", t=0.0, talk=0.0):
    d = "M-180 40C-240 -20 -190 -110 -120 -112C-100 -180 -10 -186 14 -142C70 -190 160 -150 158 -84C230 -60 232 40 172 66C160 132 60 144 20 106C-30 150 -150 130 -180 40Z"
    return _co_mat(khoi(d, mau) + day("M10 -140Q-10 -100 20 -76M-116 -108Q-80 -100 -84 -70M158 -80Q120 -84 112 -54", dam(mau, .3), 8), mood, t, talk, 8, .95)


def tim(mau="#ff4d6d", mood="", t=0.0, talk=0.0):
    k = 1 + .05 * max(0, sin(t * 6))
    return g(khoi("M0 172C-196 36 -196 -132 -92 -146Q-26 -152 0 -84Q26 -152 92 -146C196 -132 196 36 0 172Z", mau) + (mat(mood, t, talk, .92, -28) if mood else ""), s=k)


def mat_troi(mau="#ffcf3f", mood="", t=0.0, talk=0.0):
    tia = "".join(f'<g transform="rotate({a})">' + p("M-24 -134Q0 -204 24 -134Z", "#ff9f2e", 7) + "</g>" for a in range(0, 360, 36))
    return g(tia, r=t * 16) + el(0, 0, 118, 118, mau) + (mat(mood, t, talk, .92, -8) if mood else "")


def dam_may(mau="#ffffff", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-150 74C-226 74 -224 -22 -150 -28C-150 -110 -40 -134 -4 -76C50 -124 140 -80 130 -16C206 -14 210 74 140 74Z", mau, 8), mood, t, talk, -4, .8)


def may_giat(mau="#f4f7fb", mood="", t=0.0, talk=0.0):
    rung = sin(t * 46) * 3
    ao_quay = g(ao("#5fb4ee") + g(ao("#ffb84d"), 120, 160, .8, 120), 0, 0, .3, t * 260)
    return g(khoi("M-246 -300Q-246 -330 -214 -330H214Q246 -330 246 -300V300Q246 330 214 330H-214Q-246 330 -246 300Z", mau) + hop(-210, -298, 150, 58, 14, "#cfdcec", 6) + el(150, -268, 27, 27, "#ff7d6b", 6) + el(76, -268, 20, 20, "#5fd18a", 6)
             + day("M-246 -210H246", dam(mau, .3), 7) + el(0, 60, 186, 186, "#cfdcec") + el(0, 60, 146, 146, "#3d6f9e") + g(ao_quay, 0, 60)
             + f'<path d="M-134 84Q-60 {60 + sin(t * 5) * 14:.0f} 0 84T134 84A146 146 0 0 1 -134 84Z" fill="#a9e0ff" opacity=".7"/>' + day("M-92 -12Q-58 -56 -8 -62", "#ffffff", 14)
             + (mat(mood, t, talk, .8, -10) if mood else ""), rung, 0)


def day_phoi(mau="", mood="vui", t=0.0, talk=0.0):
    out = day("M-520 -120Q0 -74 520 -120", "#7a5a44", 10)
    for i, (x, c) in enumerate(((-310, "#5fb4ee"), (0, "#ff9db5"), (310, "#ffd25e"))):
        y = -100 + 14 * (i == 1)
        out += g(g(ao(c, mood, t + i * .4), 0, 158, .62) + "".join(hop(k - 10, -26, 20, 58, 7, "#c98a4b", 5) for k in (-50, 50)), x, y, 1, sin(t * 2.2 + i) * 6)
    return out


def chai(mau="#7ac7a8", mood="", t=0.0, talk=0.0):
    return _co_mat(hop(-46, -260, 92, 66, 14, dam(mau, .3)) + khoi("M-40 -198H40V-160Q118 -140 118 -70V190Q118 226 82 226H-82Q-118 226 -118 190V-70Q-118 -140 -40 -160Z", mau) + hop(-92, -50, 184, 200, 18, "#fffaf0", 6), mood, t, talk, 34, .86, gap=46)


def coc(mau="#6cc8f3", mood="", t=0.0, talk=0.0):
    y = -40 + sin(t * 3) * 5
    nuoc = f"M-108 {n(y)}Q-54 {n(y + sin(t * 4) * 11)} 0 {n(y)}T108 {n(y)}L84 168Q0 186 -84 168Z"
    return _co_mat(f'<path d="M-126 -178H126L88 176Q0 194 -88 176Z" fill="#eefaff" opacity=".85"/><path d="{nuoc}" fill="{mau}"/>' + day("M-92 -140L-70 120", "#ffffff", 13) + p("M-126 -178H126L88 176Q0 194 -88 176Z") + ("" if But.vien else day("M-126 -178H126L88 176Q0 194 -88 176Z", "#ffffff", 7)), mood, t, talk, 48, .82, gap=44)


def dia(mau="#ffffff", mood="", t=0.0, talk=0.0):
    return _co_mat(el(0, 0, 204, 204, mau) + el(0, 0, 146, 146, "#eaf1f8", 6), mood, t, talk, -6, 1.05)


def chao(mau="#4a5568", mood="", t=0.0, talk=0.0):
    return _co_mat(hop(170, -26, 230, 50, 25, "#b07a4f") + el(0, 0, 204, 204, mau) + el(0, 0, 160, 160, nhat(mau, .16), 6), mood, t, talk, -8, 1.05, gap=58, x=0)


def noi(mau="#ef6a5b", mood="", t=0.0, talk=0.0):
    hoi = "".join(day(f"M{x} {n(-190 - (t * 60 + i * 30) % 70)}q18 -22 0 -44t0 -44", "#ffffff", 13) for i, x in enumerate((-70, 0, 70)))
    return hoi + _co_mat(hop(-264, -70, 80, 44, 20, dam(mau, .3)) + hop(184, -70, 80, 44, 20, dam(mau, .3)) + khoi("M-206 -110H206V90Q200 166 120 166H-120Q-200 166 -206 90Z", mau) + hop(-226, -146, 452, 46, 22, nhat(mau, .3)) + el(0, -158, 30, 20, dam(mau, .3)), mood, t, talk, 14, 1)


def bon_cau(mau="#ffffff", mood="", t=0.0, talk=0.0):
    return _co_mat(hop(-150, -236, 300, 166, 24, mau) + hop(-36, -262, 72, 28, 10, "#cfdcec", 6) + khoi("M-190 -60H190Q196 66 96 120L112 226H-112L-96 120Q-196 66 -190 -60Z", mau) + el(0, -58, 196, 46, "#e3edf7") + el(0, -56, 132, 26, "#8fd3f0", 6), mood, t, talk, 34, .9)


def goi(mau="#cbb8f2", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-210 -120Q0 -84 210 -120Q176 0 210 120Q0 84 -210 120Q-176 0 -210 -120Z", mau), mood, t, talk, -10, 1.05)


def sofa(mau="#f08f6a", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-210 40V-90Q-206 -150 -140 -150H140Q206 -150 210 -90V40Z", mau) + khoi("M-270 -10Q-270 -56 -224 -56T-178 -10V50H178V-10Q178 -56 224 -56T270 -10V140H-270Z", nhat(mau, .15)) + day("M-224 142v34M224 142v34", "#7a5a44", 18), mood, t, talk, -64, .9)


def san_nha(mau="#e9c9a1", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-190 -96H190L270 110H-270Z", mau) + day("M-64 -96L-92 110M64 -96L92 110M-222 0H222", dam(mau, .22), 7), mood, t, talk, -6, .9)


def dong_ho(mau="#ffffff", mood="", t=0.0, talk=0.0):
    chan = day("M-78 96L-112 150M78 96L112 150", "#ff6f61", 22) + el(-84, -122, 40, 30, "#ff6f61") + el(84, -122, 40, 30, "#ff6f61")
    vach = "".join(f'<g transform="rotate({a})">' + day("M0 -104v16", w=9) + "</g>" for a in range(0, 360, 90))
    return chan + el(0, 0, 142, 142, "#ff6f61") + el(0, 0, 116, 116, mau, 6) + vach + f'<g transform="rotate({t * 40:.0f})">' + day("M0 0V-50", w=13) + f'</g><g transform="rotate({t * 480:.0f})">' + day("M0 0V-80", "#ff4d6d", 8) + "</g>" + el(0, 0, 11, 11, MUC, 0)


PIN = [False, False]   # chuyện về sạc, pin: màn hình điện thoại là cục pin, không phải giỏ hàng; số sau: sản phẩm chưa ra, pin còn yếu


def dien_thoai(mau="#3a3550", mood="", t=0.0, talk=0.0):
    yeu, mood = PIN[1], "met" if mood and all(PIN) else mood
    pin = hop(-72, 76, 136, 76, 16, "#fff", 9) + hop(66, 98, 18, 32, 6, MUC, 0) + hop(-60, 88, 26 if yeu else 112, 52, 9, "#ff4d6d" if yeu else "#3ccf7a", 0)
    return _co_mat(hop(-142, -266, 284, 532, 44, mau) + hop(-120, -238, 240, 476, 24, "#eaf6ff", 0) + (pin if PIN[0] else g(gio_hang(), -6, 84, .5) + hop(-86, 160, 172, 46, 23, "#ff4d6d", 0)), mood, t, talk, -110, .74, gap=46)


def gio_hang(mau="#ff5c7a", mood="", t=0.0, talk=0.0):
    return _co_mat(day("M-190 -120H-142L-92 80H122", MUC, 30 if But.vien else 18) + day("M-190 -120H-142L-92 80H122", "#fff" if But.vien else "#5b4b72", 12) + khoi("M-132 -84H172L132 36H-102Z", mau) + "".join(el(x, 124, 27, 27, "#fff") + el(x, 124, 9, 9, MUC, 0) for x in (-62, 96)), mood, t, talk, -44, .62, 20, 44)


def hop_qua(mau="#ff7d9c", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-150 -50H150V160H-150Z", mau) + hop(-172, -96, 344, 62, 12, nhat(mau, .2)) + hop(-26, -96, 52, 256, 0, "#ffe07a", 6) + p("M0 -98C-120 -190 -130 -60 0 -98C130 -60 120 -190 0 -98Z", "#ffe07a"), mood, t, talk, 46, .8)


def dong_tien(mau="#ffd34d", mood="", t=0.0, talk=0.0):
    return g(el(0, 0, 130, 130, mau) + el(0, 0, 98, 98, nhat(mau, .3), 6) + (mat(mood, t, talk, .8, -6) if mood else chu("đ", 0, 48, 140, "#a86a00")), sx=max(.12, abs(cos(t * 1.8))) if not mood else 1)


def vet_ban(mau="#9a7b4f", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-150 20C-206 -10 -170 -86 -104 -74C-96 -142 -10 -150 22 -100C74 -146 150 -104 132 -44C196 -30 196 52 134 58C130 124 50 140 12 98C-32 144 -126 120 -112 60Q-136 50 -150 20Z", mau) + el(-196, 78, 20, 17, mau, 7) + el(184, -108, 16, 14, mau, 7), mood, t, talk, -8, .9)


def bui(mau="#b9aebf", mood="", t=0.0, talk=0.0):
    long = "".join(f'<g transform="rotate({a})">' + day(f"M0 -98q{12 if a % 60 else -12} -26 0 -48", MUC if But.vien else dam(mau), 9) + "</g>" for a in range(0, 360, 30))
    return _co_mat(long + el(0, 0, 112, 104, mau), mood, t, talk, -8, .84, gap=46)


def con_gian(mau="#a5562f", mood="", t=0.0, talk=0.0):
    k = sin(t * 18) * 8
    chan = "".join(day(f"M{s * 70} {y}q{s * 60} {n(-24 + k * s)} {s * 100} {n(26 + k)}", MUC, 13) for s in (-1, 1) for y in (-20, 50, 116))
    return day(f"M-26 -176Q-70 -260 {n(-140 + k)} -256M26 -176Q70 -260 {n(140 + k)} -256", MUC, 10) + chan + _co_mat(khoi("M0 -190C96 -190 124 -80 118 30C112 150 60 210 0 210S-112 150 -118 30C-124 -80 -96 -190 0 -190Z", mau) + day("M0 40V200", dam(mau, .4), 8), mood, t, talk, -82, .8, gap=46)


def con_muoi(mau="#7d7396", mood="", t=0.0, talk=0.0):
    k = sin(t * 60) * 12
    canh = g(el(0, -92, 44, 100, "#e8f4ff", 7, 'opacity=".85"'), -60, -30, 1, -38 + k) + g(el(0, -92, 44, 100, "#e8f4ff", 7, 'opacity=".85"'), 60, -30, 1, 38 - k)
    return canh + day("M-60 90l-52 92M-20 104l-16 98M20 104l16 98M60 90l52 92", MUC, 9) + _co_mat(khoi("M0 -96C74 -96 104 -40 100 14C94 84 48 116 0 116S-94 84 -100 14C-104 -40 -74 -96 0 -96Z", mau) + day("M0 70V176", MUC, 11), mood, t, talk, -8, .74, gap=44)


def la_cay(mau="#58b368", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M0 190C-160 110 -170 -80 0 -200C170 -80 160 110 0 190Z", mau) + ("" if mood else day("M0 180V-130M0 60L-66 6M0 60L66 6M0 -20L-52 -64M0 -20L52 -64", dam(mau, .25), 9)), mood, t, talk, 4, .9, gap=46)


def khien(mau="#4c9be8", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M0 -196Q90 -146 172 -146V-10C172 104 84 168 0 204C-84 168 -172 104 -172 -10V-146Q-90 -146 0 -196Z", mau) + ("" if mood else day("M-70 6L-16 60L82 -52", "#ffffff", 34)), mood, t, talk, -10, 1)


def ngon_lua(mau="#ff7a3d", mood="", t=0.0, talk=0.0):
    k = sin(t * 9) * 16
    return _co_mat(khoi(f"M{n(k)} -204C40 -110 146 -60 138 62C130 158 66 194 0 194S-130 158 -138 62C-142 -10 -92 -40 -84 -100Q-40 -80 -34 -44C-6 -90 -22 -150 {n(k)} -204Z", mau) + ("" if mood else el(0, 104, 62, 74, "#ffd34d", 0)), mood, t, talk, 66, .82, gap=46)


def cuc_da(mau="#a5e3fb", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-130 -90Q-130 -134 -86 -134H86Q130 -134 130 -90V90Q130 134 86 134H-86Q-130 134 -130 90Z", mau) + day("M-92 -52V-92H-52", "#ffffff", 14), mood, t, talk, 0, .9, gap=48)


def tia_set(mau="#ffd92e", mood="", t=0.0, talk=0.0):
    return g(khoi("M34 -170L-92 30H-14L-44 170L96 -44H16Z", mau), s=1 + .08 * sin(t * 16))


def mui_ten(mau="#ff4d6d", mood="", t=0.0, talk=0.0):
    return g(khoi("M-160 -36H26V-100L166 0L26 100V36H-160Z", mau), sin(t * 7) * 14)


def dau_dung(mau="#2fbf71", mood="", t=0.0, talk=0.0):
    return el(0, 0, 118, 118, mau) + day("M-56 4L-14 48L62 -40", "#ffffff", 30)


def dau_sai(mau="#f0384f", mood="", t=0.0, talk=0.0):
    return el(0, 0, 118, 118, mau) + day("M-42 -42L42 42M42 -42L-42 42", "#ffffff", 30)


def cham_hoi(mau="#ffb020", mood="", t=0.0, talk=0.0):
    return g(vien_chu("?", 0, 130, 380, mau), r=sin(t * 3) * 7)


def cham_than(mau="#f0384f", mood="", t=0.0, talk=0.0):
    return g(vien_chu("!", 0, 130, 380, mau), r=sin(t * 9) * 5)


def ngoi_nha(mau="#ffe3b3", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-150 -30H150V180H-150Z", mau) + khoi("M0 -196L206 -14H-206Z", "#ef6a5b") + ("" if mood else hop(-38, 66, 76, 114, 12, "#a86a4a")), mood, t, talk, 64, .86)


def thung_rac(mau="#7fa3b8", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-128 -110H128L102 176H-102Z", mau) + hop(-150, -150, 300, 46, 20, nhat(mau, .25)) + hop(-40, -180, 80, 34, 12, dam(mau, .2)), mood, t, talk, 24, .86)


def ban_chai(mau="#3cc0b0", mood="", t=0.0, talk=0.0):
    return g(hop(-210, -18, 420, 40, 20, mau) + hop(-204, -84, 128, 66, 10, "#ffffff", 7) + day("M-172 -80v56M-140 -80v56M-108 -80v56", "#a9d8f5", 9), sin(t * 11) * 16, 0, r=-14)


def cay_lau(mau="#ffb84d", mood="", t=0.0, talk=0.0):
    return g(day("M0 -260V90", MUC, 30 if But.vien else 0) + day("M0 -260V90", "#c98a4b", 17) + khoi("M-120 220Q-104 90 0 84Q104 90 120 220Q60 196 0 222Q-60 196 -120 220Z", mau), 0, 0, r=sin(t * 5) * 9)


def lich(mau="#ffffff", mood="", t=0.0, talk=0.0):
    o = "".join(hop(-112 + c * 60, -20 + r * 54, 40, 34, 8, "#ffd0d8" if (c + r) % 3 else "#ff7d9c", 0) for c in range(4) for r in range(3))
    return hop(-150, -130, 300, 290, 30, mau) + p("M-150 -60V-100Q-150 -130 -120 -130H120Q150 -130 150 -100V-60Z", "#f0384f") + o + day("M-80 -154v44M80 -154v44", w=16)


def bat_com(mau="#ffffff", mood="", t=0.0, talk=0.0):
    return _co_mat(khoi("M-150 -40C-170 -130 -70 -160 -40 -130C0 -180 80 -160 90 -120C160 -130 170 -60 150 -30Z", "#fffdf3") + khoi("M-196 -40H196Q180 130 70 150H-70Q-180 130 -196 -40Z", "#5f9fe0" if mau == "#ffffff" else mau), mood, t, talk, 34, .9)


# tên AI được gọi: (hàm, bề ngang, bề cao, mô tả cho AI, có mặt được không)
VAT = {
    "ao": (ao, 584, 440, "áo thun", 1), "giay": (giay, 450, 240, "giày", 1), "rang": (rang, 330, 420, "cái răng", 1), "vi_khuan": (vi_khuan, 310, 310, "vi khuẩn, mầm bệnh", 1),
    "giot": (giot, 236, 340, "giọt nước, dầu, mồ hôi, tinh chất (đổi mau)", 1), "lan_da": (lan_da, 432, 270, "mảng da", 1), "soi_toc": (soi_toc, 170, 560, "sợi tóc người (không phải sợi vải)", 1), "soi_vai": (soi_vai, 390, 390, "sợi vải dệt phóng to", 1), "da_day": (da_day, 420, 410, "dạ dày, bụng", 1),
    "nao": (nao, 420, 320, "bộ não", 1), "tim": (tim, 320, 320, "trái tim", 1), "mat_troi": (mat_troi, 400, 400, "mặt trời", 1), "dam_may": (dam_may, 420, 200, "đám mây", 1), "may_giat": (may_giat, 492, 660, "máy giặt đang quay", 1),
    "day_phoi": (day_phoi, 1000, 420, "dây phơi ba cái áo", 1), "chai": (chai, 236, 490, "chai lọ chung chung (KHÔNG dùng thay sản phẩm)", 1), "coc": (coc, 252, 360, "cốc nước", 1), "dia": (dia, 408, 408, "cái đĩa", 1),
    "chao": (chao, 600, 408, "cái chảo", 1), "noi": (noi, 520, 330, "cái nồi bốc hơi", 1), "bat_com": (bat_com, 392, 310, "bát cơm, đồ ăn", 1), "bon_cau": (bon_cau, 392, 490, "bồn cầu", 1), "goi": (goi, 420, 240, "gối, giấc ngủ", 1),
    "sofa": (sofa, 540, 330, "ghế sofa", 1), "san_nha": (san_nha, 540, 210, "sàn nhà", 1), "ngoi_nha": (ngoi_nha, 412, 380, "ngôi nhà", 1), "dong_ho": (dong_ho, 290, 300, "đồng hồ chạy, thời gian trôi", 0), "lich": (lich, 300, 320, "tờ lịch, nhiều ngày", 0),
    "dien_thoai": (dien_thoai, 284, 532, "điện thoại đang mua hàng", 1), "gio_hang": (gio_hang, 360, 270, "giỏ hàng", 1), "hop_qua": (hop_qua, 344, 340, "hộp quà", 1), "dong_tien": (dong_tien, 260, 260, "đồng tiền", 1),
    "vet_ban": (vet_ban, 400, 270, "vết bẩn, cặn, dầu mỡ, mốc (đổi mau)", 1), "bui": (bui, 290, 290, "hạt bụi, lông", 1), "con_gian": (con_gian, 380, 470, "con gián", 1), "con_muoi": (con_muoi, 320, 400, "con muỗi", 1),
    "la_cay": (la_cay, 320, 390, "chiếc lá, thảo mộc", 1), "khien": (khien, 344, 400, "tấm khiên bảo vệ", 1), "ngon_lua": (ngon_lua, 276, 400, "ngọn lửa, nóng, viêm", 1), "cuc_da": (cuc_da, 260, 268, "cục đá, mát lạnh", 1),
    "tia_set": (tia_set, 190, 340, "tia sét, đau nhói", 0), "mui_ten": (mui_ten, 330, 200, "mũi tên chỉ sang phải", 0), "dau_dung": (dau_dung, 240, 240, "dấu đúng", 0), "dau_sai": (dau_sai, 240, 240, "dấu sai", 0),
    "cham_hoi": (cham_hoi, 230, 330, "dấu hỏi lớn", 0), "cham_than": (cham_than, 130, 330, "dấu chấm than lớn", 0), "thung_rac": (thung_rac, 300, 360, "thùng rác", 1), "ban_chai": (ban_chai, 420, 130, "bàn chải đang chà", 0), "cay_lau": (cay_lau, 240, 480, "cây lau nhà", 0),
}


# --- hiệu ứng quanh hình -------------------------------------------------------

def mui_hoi(t, mau="#9ccc3c"):
    out = ""
    for i, x in enumerate((-330, -270, 270, 330)):
        k = (t * .6 + i * .27) % 1
        d = f"M{x} {n(40 - k * 220)}q36 -36 0 -72t0 -72"
        out += f'<g opacity="{sin(k * pi):.2f}">' + (day(d, MUC, 34) if But.vien else "") + day(d, mau, 19) + "</g>"
    return out


def lap_lanh(t, rong=330, so=8):
    out = ""
    for i in range(so):
        a, k = i / so * 2 * pi + .5, abs(sin(t * 2.3 + i * 1.9))
        out += g(p("M0 -42Q7 -7 42 0Q7 7 0 42Q-7 7 -42 0Q-7 -7 0 -42Z", "#fff3a6", 5), cos(a) * rong * (.85 + rnd(i) * .35), sin(a) * rong * (.85 + rnd(i + 9) * .35), k)
    return out


def bong_bong(t, so=12, rong=430, cao=820):
    out = ""
    for i in range(so):
        k, r = (t * (.18 + rnd(i) * .2) + rnd(i + 4)) % 1, 18 + rnd(i + 11) * 36
        out += g(el(0, 0, r, r, "#e2f6ff", 0, 'fill-opacity=".5" stroke="#ffffff" stroke-width="6"') + el(-r * .35, -r * .35, r * .22, r * .22, "#fff", 0),
                 (rnd(i + 2) - .5) * 2 * rong + sin(t * 2 + i) * 16, cao / 2 - k * cao, 1, 0, sin(k * pi))
    return out


def gio_thoi(t):
    out = ""
    for i in range(4):
        k = (t * .7 + i * .26) % 1
        out += f'<g opacity="{sin(k * pi):.2f}">' + day(f"M{n(-560 + k * 640)} {i * 130 - 200}h250q58 0 52 -44q-8 -34 -46 -18", "#ffffff", 15) + "</g>"
    return out


def roi_vun(t, mau="#8b7ad1", so=14):
    """Vụn rơi: tóc rụng, vảy, bụi."""
    return "".join(g(day("M-18 -26Q22 0 -10 30", mau, 9), (rnd(i) - .5) * 800, -460 + ((t * (.24 + rnd(i + 5) * .2) + rnd(i + 3)) % 1) * 960, 1, t * 90 + i * 50) for i in range(so))


def phao_giay(t, so=36):
    mau = ("#ff4d6d", "#ffd34d", "#4c9be8", "#2fbf71", "#c98bff")
    return "".join(g(f'<rect x="-12" y="-7" width="24" height="14" rx="3" fill="{mau[i % 5]}"/>', (rnd(i) - .5) * 1080, -760 + ((t * (.25 + rnd(i + 7) * .3) + rnd(i + 1)) % 1) * 1500, 1, t * 200 + i * 40) for i in range(so))


def trai_tim_bay(t, so=9):
    return "".join(g(tim(), (rnd(i) - .5) * 860, 420 - ((t * (.2 + rnd(i + 5) * .15) + rnd(i + 2)) % 1) * 900, .2 + rnd(i + 8) * .12, sin(t * 2 + i) * 14, .9) for i in range(so))


HIEU_UNG = {"mui_hoi": (mui_hoi, "mùi hôi bốc lên"), "lap_lanh": (lap_lanh, "lấp lánh, sạch thơm"), "bong_bong": (bong_bong, "bong bóng xà phòng, nước"), "gio": (gio_thoi, "gió thổi"),
            "roi_vun": (roi_vun, "vụn, tóc rụng"), "phao_giay": (phao_giay, "pháo giấy ăn mừng"), "tim_bay": (trai_tim_bay, "trái tim bay")}


# --- bối cảnh -------------------------------------------------------------------

def _nen(a, b) -> str:
    return (f'<linearGradient id="nen{a[1:]}{b[1:]}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>'
            f'<rect x="-90" y="-90" width="1260" height="2100" fill="url(#nen{a[1:]}{b[1:]})"/>')


def _san(y, c) -> str:
    return f'<rect x="-90" y="{y}" width="1260" height="{2050 - y}" fill="{c}"/><rect x="-90" y="{y}" width="1260" height="16" fill="{dam(c, .2)}"/>'


def _chau(x, y, t) -> str:
    la = "".join(f'<g transform="rotate({a + sin(t * 1.3 + a) * 2:.1f})">' + p("M0 0C-54 -60 -40 -160 0 -206C40 -160 54 -60 0 0Z", "#4fae6d" if i % 2 else "#3c9660", 6) + "</g>" for i, a in enumerate((-46, 46, -18, 18)))
    return g(la + p("M-64 -14H64L46 96H-46Z", "#f2a65a", 7), x, y)


def _cua_so(x, y, w, h, troi="#bfe8fb") -> str:
    return hop(x, y, w, h, 24, "#ffffff", 7) + hop(x + 20, y + 20, w - 40, h - 40, 12, troi, 0) + f'<path d="M{x + w / 2} {y + 14}V{y + h - 14}M{x + 14} {y + h / 2}H{x + w - 14}" stroke="#ffffff" stroke-width="14"/>'


def phong_khach(t, m):
    a, b, c = m or ("#ffeed8", "#ffd9b0", "#c98d5e")
    return _nen(a, b) + _cua_so(640, 400, 340, 400) + "".join(hop(110 + i * 170, 440 + (i % 2) * 40, 130, 150, 10, ("#f6a6b2", "#9ad0c2")[i], 7) for i in range(2)) + _san(1440, c) + el(540, 1640, 560, 120, nhat(c, .35), 0) + _chau(100, 1420, t)


def phong_tam(t, m):
    a, b, c = m or ("#dff6f4", "#b7e6e2", "#7fc4c0")
    gach = "".join(f"M{x} -90V1440" for x in range(-90, 1200, 150)) + "".join(f"M-90 {y}H1170" for y in range(0, 1440, 150))
    return _nen(a, b) + f'<path d="{gach}" stroke="#ffffff" stroke-width="7" opacity=".7"/>' + el(800, 620, 170, 210, "#f4fdff", 7) + day("M720 640L820 500M770 700L890 540", "#ffffff", 14) + _san(1440, c)


def bep(t, m):
    a, b, c = m or ("#fff5dc", "#ffe6ae", "#6fb3a4")
    tu = "".join(hop(x, 380, 300, 300, 18, c, 7) + el(x + (260 if x < 500 else 40), 640, 12, 12, "#ffe07a", 0) for x in (40, 740))
    return _nen(a, b) + tu + _cua_so(400, 400, 280, 270) + _san(1420, dam(c, .12)) + hop(-40, 1384, 1160, 54, 10, "#fffaf0", 7) + "".join(hop(60 + i * 340, 1480, 290, 420, 18, c, 7) for i in range(3))


def phong_ngu(t, m):
    a, b, c = m or ("#e9e2ff", "#cdc0f5", "#8d7cc4")
    return _nen(a, b) + _cua_so(90, 400, 320, 360, "#5a5aa8") + el(300, 500, 40, 40, "#ffefad", 0) + g(day("M0 0V160", "#8a6a55", 12) + p("M-90 0L-54 -120H54L90 0Z", "#ffd98a", 7), 880, 1000) + hop(760, 1150, 260, 290, 20, "#b58a6a", 7) + _san(1440, c)


def ngoai_troi(t, m):
    a, b, c = m or ("#7fd3fa", "#e6f9ff", "#86cf72")
    may = "".join(g(dam_may(), ((i * 520 + t * 24) % 1500) - 210, 470 + i * 170, .8 - i * .12) for i in range(3))
    return _nen(a, b) + g(mat_troi(t=t), 890, 470, .72) + may + f'<path d="M-90 1330Q200 1200 520 1310T1170 1250V2050H-90Z" fill="{nhat(c, .3)}"/>' + _san(1450, c)


def ban_dem(t, m):
    sao = "".join(el(rnd(i) * 1080, rnd(i + 60) * 1250, 3 + rnd(i + 20) * 4, 3 + rnd(i + 20) * 4, "#fff4c2", 0, f'opacity="{.3 + .7 * abs(sin(t * 1.4 + i)):.2f}"') for i in range(36))
    return _nen("#2a2560", "#5a4a9c") + sao + el(220, 540, 92, 92, "#fff0b3", 0) + el(256, 516, 78, 78, "#34306f", 0) + _san(1450, "#332c66")


def den_roi(t, m):
    a, b = (m or ("#3a2458", "#160d2b"))[:2]
    hat = "".join(el(rnd(i) * 1080, 1700 - (rnd(i + 8) * 1500 + t * 36) % 1500, 4 + rnd(i + 2) * 5, 4 + rnd(i + 2) * 5, nhat(a, .5), 0, 'opacity=".4"') for i in range(18))
    return (_nen(a, b) + '<radialGradient id="den"><stop offset="0" stop-color="#fff" stop-opacity=".34"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
            f'<path d="M470 -60H610L{940 + sin(t * .8) * 30:.0f} 1500H{140 + sin(t * .8) * 30:.0f}Z" fill="#fff" opacity=".07"/>' + '<ellipse cx="540" cy="900" rx="620" ry="700" fill="url(#den)"/>' + hat)


def tia_sang(t, m):
    a, b = (m or ("#ffcf4a", "#ffe28c"))[:2]
    tia = "".join(f'<path transform="rotate({i * 22.5})" d="M0 0L-148 -1500H148Z" fill="{b}"/>' for i in range(16))
    return (f'<rect x="-90" y="-90" width="1260" height="2100" fill="{a}"/><g transform="translate(540 900) rotate({t * 6:.2f})">{tia}</g>'
            '<radialGradient id="toa"><stop offset="0" stop-color="#fff" stop-opacity=".65"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient><circle cx="540" cy="900" r="720" fill="url(#toa)"/>')


def cham_bi(t, m):
    a, b = (m or ("#ffe1ea", "#ffc4d6"))[:2]
    return _nen(a, b) + "".join(el((i % 7) * 190 + (i // 7 % 2) * 95 - 60, ((i // 7) * 190 + t * 16) % 2090 - 100, 24, 24, "#fff", 0, 'opacity=".4"') for i in range(77))


def lan_song(t, m):
    a, b = (m or ("#c7ecff", "#93d2f7"))[:2]
    return _nen(a, b) + "".join(f'<path d="M-90 {760 + i * 230}q155 {-70 - i * 6} 310 0t310 0t310 0t310 0V2050H-90Z" transform="translate({sin(t * .9 + i) * 40:.1f} 0)" fill="#fff" opacity=".2"/>' for i in range(5))


NEN = {"phong_khach": (phong_khach, "phòng khách"), "phong_tam": (phong_tam, "phòng tắm"), "bep": (bep, "bếp"), "phong_ngu": (phong_ngu, "phòng ngủ"), "ngoai_troi": (ngoai_troi, "ngoài trời nắng"), "ban_dem": (ban_dem, "ban đêm"),
       "den_roi": (den_roi, "tối, có đèn rọi: thủ phạm, bí mật"), "tia_sang": (tia_sang, "tia toả: nhấn mạnh, giải pháp"), "cham_bi": (cham_bi, "chấm bi: giải thích"), "lan_song": (lan_song, "lượn sóng: nước, mát, sạch")}
MAU = {"vang": ("#ffcf4a", "#ffe28c", "#c98d5e"), "cam": ("#ff9d5a", "#ffbf8c", "#b8683c"), "do": ("#ff6b6b", "#ff9a94", "#a34444"), "hong": ("#ff9fbd", "#ffc6d8", "#c06a86"), "tim": ("#a58af0", "#c9b8fb", "#6d58ad"),
       "xanh_duong": ("#5cb8f2", "#97d5fa", "#4a7fa8"), "xanh_la": ("#6fcf7f", "#a9e6ae", "#4f8f5a"), "ngoc": ("#36b9ac", "#7edcd1", "#2c7f78"), "xam": ("#a9a6bd", "#c9c6d6", "#6e6a85")}


# --- chữ --------------------------------------------------------------------------

@lru_cache(None)
def _phong(size: int):
    from PIL import ImageFont

    return ImageFont.truetype(FONT_FILES[1], size)


@lru_cache(4096)
def rong_chu(s: str, size: float) -> float:
    return _phong(200).getlength(s) * size / 200


def chu(s, x=0.0, y=0.0, size=50.0, mau=MUC, neo="middle", more="") -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{neo}" font-family="Baloo" font-weight="800" font-size="{size:.1f}" fill="{mau}" {more}>{escape(str(s))}</text>'


def vien_chu(s, x, y, size, mau="#ffffff", w=None) -> str:
    """Chữ có viền dày, đọc được trên mọi nền."""
    return chu(s, x, y, size, MUC, more=f'stroke="{MUC}" stroke-width="{w or size * .24:.1f}" stroke-linejoin="round"') + chu(s, x, y, size, mau)


KIEU_NHAN = {"do": ("#f0384f", "#ffffff"), "vang": ("#ffd23f", "#3b1c00"), "xanh_la": ("#26b36a", "#ffffff"), "xanh_duong": ("#2f80e8", "#ffffff"), "hong": ("#ff9cc0", "#5b1236"), "trang": ("#ffffff", MUC), "toi": ("#2b2140", "#ffffff")}


def nhan(s: str, size=88.0, kieu="do", toi_da=860.0) -> tuple:
    """Nhãn dán: (svg, bề ngang, bề cao). Tự thu nhỏ cho vừa ngang."""
    nen, mau = KIEU_NHAN.get(kieu, KIEU_NHAN["do"])
    size = min(size, size * (toi_da - 90) / max(1, rong_chu(s, size)))
    w, h = rong_chu(s, size) + size * .95, size * 1.45
    r = size * .34 if But.vien else h / 2
    out = hop(-w / 2, -h / 2 + 12, w, h, r, dam(nen, .55) if But.vien else "#00000033", 9 if But.vien else 0) + hop(-w / 2, -h / 2, w, h, r, nen, 9)
    if But.vien:
        out += f'<path d="M{-w / 2 + r:.0f} {-h / 2 + 15:.0f}H{w / 2 - r:.0f}" stroke="#fff" stroke-width="7" stroke-linecap="round" opacity=".5"/>'
    return out + chu(s, 0, size * .34, size, mau), w, h


def bong_thoai(s: str, size=54.0) -> str:
    """Bong bóng lời nói, tối đa hai dòng."""
    words, a = s.split(), []
    cut = min(range(1, len(words) + 1), key=lambda k: max(rong_chu(" ".join(words[:k]), size), rong_chu(" ".join(words[k:]), size))) if len(words) > 2 else len(words)
    a = [x for x in (" ".join(words[:cut]), " ".join(words[cut:])) if x]
    w, h = max(rong_chu(x, size) for x in a) + 80, len(a) * size * 1.12 + 50
    return (p(f"M-30 {n(h / 2 - 8)}L-62 {n(h / 2 + 58)}L44 {n(h / 2 - 8)}Z", "#ffffff") + hop(-w / 2, -h / 2, w, h, 38, "#ffffff") + f'<path d="M-24 {n(h / 2 - 12)}H38" stroke="#fff" stroke-width="16"/>'
            + "".join(chu(x, 0, -h / 2 + 25 + size * .86 + i * size * 1.12, size) for i, x in enumerate(a)))
