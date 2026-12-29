"""Kiểu "mềm" của mục Bán hàng: đồ vật cho cảnh chăm sóc răng, đồ uống..., gương mặt cận cảnh, bối cảnh chuyển màu, nhãn và phụ đề trên ô xanh đậm.

Cách tô bóng mềm của các hình có sẵn nằm trong ban_hang_hinh.py (B.But.mem). Mọi hình ở đây đều tự vẽ bằng SVG, là hàm thuần của thời gian t.
B.But.ban (0 sạch .. 1 ố bẩn) cho biết hình đang vẽ bẩn tới đâu, để cảnh "ố dần" và "sạch dần" chạy được trên mọi vật.
"""
import base64
import io
from functools import lru_cache

import ban_hang_hinh as B
from ban_hang_hinh import chu, dam, day, el, g, hop, khoi, mat, mix, n, nhat, pi, rnd, sin

CHU_O, NEN_O = "#ffffff", "#0f2440"


# --- đồ vật ------------------------------------------------------------------------

def _nghieng(than, m, t, talk, y=0.0, s=1.0, x=0.0, gap=46):
    return g(than + (mat(m, t, talk, s, y, x, gap) if m else ""), r=sin(t * 1.9) * 1.6)


def hoi_nuoc(t, y=-210, mau="#ffffff"):
    out = ""
    for i, x in enumerate((-44, 0, 44)):
        k = (t * .55 + i * .33) % 1
        out += f'<g opacity="{.75 * sin(k * pi):.2f}">' + day(f"M{x} {n(y - k * 60)}q20 -24 0 -48t0 -48", mau, 11) + "</g>"
    return out


def ly_ca_phe(mau="#f4f1ee", mood="", t=0.0, talk=0.0):
    return hoi_nuoc(t, -196) + _nghieng(khoi("M-112 -140H112L84 196Q0 214 -84 196Z", mau) + khoi("M-100 -30H100L90 78H-90Z", "#7a4a2c") + hop(-128, -172, 256, 42, 18, "#4a2d20") + hop(-104, -200, 208, 34, 14, "#5d3a29")
                                        + ("" if mood else chu("CÀ PHÊ", 0, 42, 46, "#fff3e2")), mood, t, talk, 22, .8)


def tra_sua(mau="#d9a877", mood="", t=0.0, talk=0.0):
    tran = "".join(el(-62 + (i % 5) * 31 + (i // 5 % 2) * 12, 176 - (i // 5) * 30 + sin(t * 3 + i) * 2, 14, 14, "#33201a", 0) for i in range(13))
    return _nghieng(day("M22 -160L58 -330", "#ff6f9c", 22) + khoi("M-106 -150H106L80 206Q0 222 -80 206Z", mau) + tran + '<path d="M-104 -150H104L100 -96Q0 -74 -100 -96Z" fill="#fff7ea" opacity=".75"/>' + hop(-120, -178, 240, 38, 18, "#f6fbff"), mood, t, talk, 6, .82)


def thuoc_la(mau="#ffffff", mood="", t=0.0, talk=0.0):
    khoi_bay = "".join(el(214 + sin(t * 2 + i) * 16, -20 - ((t * .5 + i * .25) % 1) * 190, 16 + ((t * .5 + i * .25) % 1) * 30, 14 + ((t * .5 + i * .25) % 1) * 26, "#ffffff", 0, f'opacity="{.42 * sin(((t * .5 + i * .25) % 1) * pi):.2f}"') for i in range(4))
    return khoi_bay + g(hop(-220, -26, 130, 52, 8, "#d98f3f") + hop(-92, -26, 286, 52, 6, mau) + hop(190, -26, 30, 52, 8, mix("#ff5a2a", "#ffb03a", .5 + .5 * sin(t * 7)), 0), r=-8)


def tuyp_kem(mau="#dfe6ee", mood="", t=0.0, talk=0.0):
    return _nghieng(khoi("M-92 -220H92L74 150H-74Z", mau) + hop(-100, -246, 200, 40, 6, dam(mau, .12)) + hop(-44, 146, 88, 70, 12, nhat(mau, .5)) + khoi("M-84 -120H84L76 60H-76Z", "#e5484d")
                    + ("" if mood else chu("KEM", 0, -46, 52, "#ffffff") + chu("THƯỜNG", 0, 10, 40, "#ffffff")), mood, t, talk, -30, .66)


def ghe_nha_khoa(mau="#35b39a", mood="", t=0.0, talk=0.0):
    return (day("M250 260V-250Q250 -300 190 -300H110", "#c9d6de", 20) + khoi("M20 -330H130Q150 -286 76 -270Q0 -286 20 -330Z", "#f1f6f9") + el(76, -272, 46, 12, "#fffbd8", 0) + '<path d="M34 -262L-150 60H220L118 -262Z" fill="#fffbe0" opacity=".16"/>'
            + hop(-46, 130, 60, 130, 10, "#9fb2bd") + el(-16, 268, 170, 26, "#7f939f") + khoi("M-250 -190Q-214 -214 -184 -180L-110 40H190Q222 44 214 84Q204 116 170 116H-140Q-172 112 -186 78L-262 -150Q-268 -176 -250 -190Z", mau) + khoi("M-120 -10H20Q44 6 30 30H-108Z", nhat(mau, .3)))


def banh_mau(mau="", mood="", t=0.0, talk=0.0):
    """Vòng tròn màu: tím nằm đối diện vàng. But.nhan từ 0 tới 1 thì các màu khác mờ đi."""
    ds = ("#ffd21f", "#ff9f1c", "#ff6a2a", "#e8323c", "#c22a78", "#8a3fc4", "#6d3fd1", "#3f55d6", "#2f8fe0", "#1fb0a6", "#3fbb58", "#a8d63a")
    k, out = B.But.nhan, ""
    for i, c in enumerate(ds):
        a0, a1 = i / 12 * 2 * pi - pi / 12, (i + 1) / 12 * 2 * pi - pi / 12
        noi = i in (0, 6)
        r = 220 + (26 * k if noi else 0)
        out += f'<path d="M0 0L{r * B.cos(a0):.1f} {r * sin(a0):.1f}A{r:.0f} {r:.0f} 0 0 1 {r * B.cos(a1):.1f} {r * sin(a1):.1f}Z" fill="{c if noi else mix(c, "#ffffff", .72 * k)}" stroke="#ffffff" stroke-width="5"/>'
    out = g(out, r=-20 + (1 - k) * 30 * sin(t * .9))
    if k > .05:
        out += g(f'<path d="M-168 0H{-168 + 336 * k:.0f}" stroke="#14213a" stroke-width="10" stroke-dasharray="22 16" stroke-linecap="round"/>', r=-20)
    return el(0, 0, 238, 238, "#ffffff", 0) + out + el(0, 0, 62, 62, "#ffffff", 0)


def giot_khien(mau="#8a55e6", mood="vui", t=0.0, talk=0.0):
    return B.giot(mau, mood or "vui", t, talk) + g(B.khien("#f4f6ff" if mau != "#f4f6ff" else "#4c9be8"), 104, 74, .34, sin(t * 3) * 6) + day("M58 60L92 70", dam(mau, .2), 20)


def chong_tien(mau="#ffc93c", mood="", t=0.0, talk=0.0):
    so = 9
    return "".join(g(khoi("M-120 -14V14A120 34 0 0 0 120 14V-14Z", dam(mau, .18)) + el(0, -14, 120, 34, mau) + el(0, -14, 84, 22, nhat(mau, .35), 0), sin(i * 2.1) * 8, 160 - i * 38 - abs(sin(t * 2.4 + i * .35)) * 5) for i in range(so))


def nu_cuoi(mau="#e9b48c", mood="", t=0.0, talk=0.0):
    """Gương mặt cận cảnh phủ kín khung, miệng cười thấy rõ hàm răng. Răng ngả vàng theo B.But.ban."""
    ban, da = B.But.ban, mau if mau else "#e9b48c"
    chop = .1 if (t % 3.1) > 2.98 else 1
    toc, moi = "#3a2320", "#c9566a"
    out = (f'<radialGradient id="damat" cx=".5" cy=".42" r=".62"><stop offset="0" stop-color="{nhat(da, .22)}"/><stop offset=".7" stop-color="{da}"/><stop offset="1" stop-color="{dam(da, .2)}"/></radialGradient>'
           f'<linearGradient id="datoc" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{nhat(toc, .16)}"/><stop offset="1" stop-color="{toc}"/></linearGradient>'
           f'<path d="M-700 -1100H700V1300H-700Z" fill="url(#datoc)"/><path d="M-230 480V1200H230V480Z" fill="{dam(da, .2)}"/><path d="M-700 960Q-300 800 -210 780Q0 900 210 780Q300 800 700 960V1400H-700Z" fill="#5a86c9"/>'
           f'<path d="M-436 -180Q-520 -200 -500 -60Q-484 60 -412 60ZM436 -180Q520 -200 500 -60Q484 60 412 60Z" fill="{dam(da, .1)}"/>'
           '<path d="M-436 -700Q-470 90 -318 400Q-160 620 0 620T318 400Q470 90 436 -700Q0 -1000 -436 -700Z" fill="url(#damat)"/>'
           f'<path d="M-318 400Q-160 620 0 620T318 400Q160 560 0 560T-318 400Z" fill="{dam(da, .22)}" opacity=".35"/>'
           '<path d="M-560 -1100H560V-120Q470 -300 420 -470Q250 -500 120 -700Q-40 -520 -400 -452Q-470 -300 -560 -120Z" fill="url(#datoc)"/>'
           + "".join(day(d, nhat(toc, .3), 9) for d in ("M96 -690Q-60 -560 -380 -500", "M60 -730Q-120 -600 -430 -540", "M150 -690Q260 -560 410 -520", "M-520 -300Q-560 100 -590 500", "M520 -300Q560 100 590 500"))
           + '<radialGradient id="ma"><stop offset="0" stop-color="#ff6f7c" stop-opacity=".42"/><stop offset="1" stop-color="#ff6f7c" stop-opacity="0"/></radialGradient>')
    for k in (-1, 1):
        out += (f'<g transform="translate({k * 215} -290) scale(1 {chop})">' + el(0, 0, 92, 58, "#ffffff", 0) + el(0, 2, 47, 47, "#6b4028", 0) + el(0, 2, 24, 24, "#1c1010", 0) + el(-14, -14, 12, 12, "#ffffff", 0) + "</g>"
                + day(f"M{k * 112} -300Q{k * 210} -386 {k * 318} -282", "#2a1716", 15) + day(f"M{k * 100} -412Q{k * 220} -470 {k * 336} -400", toc, 30)
                + day(f"M{k * 300} -300l{k * 34} -26M{k * 312} -276l{k * 38} -14", "#2a1716", 9) + f'<ellipse cx="{k * 278}" cy="40" rx="140" ry="112" fill="url(#ma)"/>')
    out += f'<path d="M-22 -270Q-34 -90 -66 -20Q-60 20 0 24T66 -20Q34 -90 22 -270Z" fill="{dam(da, .1)}" opacity=".5"/>' + day("M-58 -14Q-40 22 0 18T58 -14", dam(da, .34), 9)
    mo = 1 + .1 * sin(t * 1.7)
    ho = f"M-262 150Q0 {n(196 * mo)} 262 150Q196 {n(352 * mo)} 0 {n(360 * mo)}T-262 150Z"
    out += f'<path d="{ho}" fill="#5b1622"/><clipPath id="mieng"><path d="{ho}"/></clipPath><g clip-path="url(#mieng)">'
    vang = mix("#fdfdfb", "#dba62c", min(1, ban) * .86)
    for hang, (y, cao, so) in enumerate(((150, 118, 10), (286, 90, 10))):
        for i in range(so):
            u = (i + .5) / so * 2 - 1
            w = 60 - 14 * abs(u)
            x, y0 = u * 268 * (1 - .06 * abs(u)), y + (1 - u * u) * (22 if not hang else 24) - (20 if hang else 14)
            c = mix(vang, "#b9811d", ban * .4 * rnd(i + hang * 13))
            out += f'<rect x="{x - w / 2:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{cao}" rx="{15 if not hang else 13}" fill="{c}" stroke="{mix(c, "#5b1622", .38)}" stroke-width="5"/><rect x="{x - w * .28:.1f}" y="{y0 + 16:.1f}" width="{w * .2:.1f}" height="{cao * .5:.0f}" rx="6" fill="#ffffff" opacity="{.75 - .55 * ban:.2f}"/>'
    if ban > .25:
        out += "".join(el((rnd(i) - .5) * 440, 176 + rnd(i + 5) * 150, 7 + rnd(i + 2) * 9, 5 + rnd(i + 3) * 8, "#7c4a16", 0, f'opacity="{.55 * ban:.2f}"') for i in range(16))
    out += "</g>" + f'<path d="{ho}" fill="none" stroke="{moi}" stroke-width="34" stroke-linejoin="round"/><path d="M-250 142Q0 {n(188 * mo)} 250 142" fill="none" stroke="{nhat(moi, .35)}" stroke-width="7" opacity=".7" stroke-linecap="round"/>'
    out += day("M-316 118Q-296 150 -306 186M316 118Q296 150 306 186", dam(da, .25), 9)
    if ban < .12:
        out += "".join(g('<path d="M0 -60Q8 -8 60 0Q8 8 0 60Q-8 8 -60 0Q-8 -8 0 -60Z" fill="#ffffff"/>', x, y, .4 + .7 * abs(sin(t * 3 + i))) for i, (x, y) in enumerate(((150, 210), (-120, 240), (40, 190))))
    return out


THEM = {
    "ly_ca_phe": (ly_ca_phe, 260, 420, "ly cà phê mang đi", 1), "tra_sua": (tra_sua, 260, 540, "ly trà sữa trân châu", 1), "thuoc_la": (thuoc_la, 460, 140, "điếu thuốc lá đang cháy", 0),
    "tuyp_kem": (tuyp_kem, 210, 470, "tuýp kem thường chung chung (KHÔNG dùng thay sản phẩm)", 1), "ghe_nha_khoa": (ghe_nha_khoa, 540, 620, "ghế nha khoa, phòng khám", 0),
    "nu_cuoi": (nu_cuoi, 1080, 1920, "gương mặt cận cảnh đang cười lộ hàm răng, phủ kín khung; đứng một mình hoặc kèm ban_chai", 0),
    "banh_mau": (banh_mau, 480, 480, "vòng tròn màu, tím đối diện vàng: chỉ dùng khi nói về màu tím trung hoà màu vàng", 0),
    "giot_khien": (giot_khien, 270, 350, "giọt hoạt chất cầm khiên bảo vệ (đổi mau)", 1), "chong_tien": (chong_tien, 250, 380, "chồng đồng tiền, tốn kém", 0),
}
B.VAT.update(THEM)


# --- bối cảnh chuyển màu -------------------------------------------------------------

TONG = {"phong_khach": ("#ffe9cc", "#f0b983"), "phong_tam": ("#d9f0fa", "#8fc4e4"), "bep": ("#fff0cf", "#eebd74"), "phong_ngu": ("#e6defa", "#a899da"), "ngoai_troi": ("#d8f3ff", "#7cc7ee"), "ban_dem": ("#3b478c", "#161a45"),
        "den_roi": ("#3d3a78", "#12132e"), "tia_sang": ("#8d5ae0", "#33176e"), "cham_bi": ("#ffe0e8", "#ec9db4"), "lan_song": ("#cdefff", "#6fb6e3")}
TONG_MAU = {"vang": ("#fff0c4", "#f1bb4e"), "cam": ("#ffe3c8", "#ee9f5e"), "do": ("#ffd2cc", "#df6f66"), "hong": ("#ffe0ea", "#ee94b2"), "tim": ("#9a68ea", "#3a1a7c"), "xanh_duong": ("#d3eafc", "#74ace0"),
            "xanh_la": ("#dcf5dc", "#7fc388"), "ngoc": ("#4fc4ac", "#125a52"), "xam": ("#e8e9f0", "#a3a6ba")}


def _nen_tinh(ten: str, a: str, b: str) -> str:
    out = (f'<radialGradient id="nm" cx=".5" cy=".46" r=".75"><stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></radialGradient><rect x="-90" y="-90" width="1260" height="2100" fill="url(#nm)"/>'
           '<radialGradient id="may"><stop offset="0" stop-color="#fff" stop-opacity=".2"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>')
    out += "".join(f'<ellipse cx="{rnd(i) * 1080:.0f}" cy="{rnd(i + 7) * 1920:.0f}" rx="{300 + rnd(i + 3) * 260:.0f}" ry="{180 + rnd(i + 5) * 180:.0f}" fill="url(#may)"/>' for i in range(7))
    if ten == "phong_tam":
        out += '<path d="' + "".join(f"M{x} -90V2010" for x in range(-90, 1200, 180)) + "".join(f"M-90 {y}H1170" for y in range(0, 2000, 180)) + '" stroke="#ffffff" stroke-width="6" opacity=".35"/>'
    elif ten == "ngoai_troi":
        out += el(900, 480, 210, 210, "#fff6c9", 0, 'opacity=".55"') + el(900, 480, 120, 120, "#fff3a8", 0, 'opacity=".9"') + '<path d="M-90 1400Q240 1270 560 1370T1170 1320V2010H-90Z" fill="#8fcf8a" opacity=".8"/>'
    elif ten == "den_roi":
        out += '<path d="M430 -90H650L960 1500H120Z" fill="#ffffff" opacity=".07"/>'
    elif ten == "ban_dem":
        out += el(210, 560, 80, 80, "#fff2c0", 0, 'opacity=".9"')
    elif ten == "tia_sang":
        out += '<g transform="translate(540 900) rotate(8)" opacity=".09">' + "".join(f'<path transform="rotate({i * 30})" d="M0 0L-120 -1500H120Z" fill="#ffffff"/>' for i in range(12)) + "</g>"
    elif ten not in ("cham_bi", "lan_song"):   # mặt bàn, sàn nhạt
        out += f'<linearGradient id="san" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{nhat(b, .25)}"/><stop offset="1" stop-color="{dam(b, .12)}"/></linearGradient><rect x="-90" y="1430" width="1260" height="600" fill="url(#san)" opacity=".7"/>'
    return out + '<linearGradient id="toi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0b1830" stop-opacity=".34"/><stop offset="1" stop-color="#0b1830" stop-opacity="0"/></linearGradient><rect x="-90" y="-90" width="1260" height="560" fill="url(#toi)"/>'


def mau_nen(ten: str, mau: str) -> tuple:
    return TONG_MAU.get(mau) or TONG.get(ten) or TONG["phong_khach"]


@lru_cache(6)
def mang_nen(ten: str, a: str, b: str):
    """Phần nền đứng yên, 1260x2100 kể cả lề 90, vẽ một lần rồi dùng lại: vẽ và nén lại nền chuyển màu ở từng khung thì chậm gấp ba."""
    import numpy as np
    import resvg_py
    from PIL import Image

    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="1260" height="2100" viewBox="-90 -90 1260 2100">{_nen_tinh(ten, a, b)}</svg>'
    return np.asarray(Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg)))).convert("RGB"))


@lru_cache(6)
def _anh_nen(ten: str, a: str, b: str) -> str:
    from PIL import Image

    buf = io.BytesIO()
    Image.fromarray(mang_nen(ten, a, b)).save(buf, "JPEG", quality=94, subsampling=0)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def nen(ten: str, mau: str, t: float, trong: bool = False) -> str:
    """trong: bỏ phần đứng yên, chỉ vẽ các hạt bay (phần kia được ghép sau, xem ban_hang_dung.Phim.anh)."""
    out = "" if trong else f'<image href="{_anh_nen(ten, *mau_nen(ten, mau))}" x="-90" y="-90" width="1260" height="2100"/>'
    if ten in ("den_roi", "ban_dem"):
        out += "".join(el(rnd(i) * 1080, 1800 - (rnd(i + 8) * 1700 + t * 30) % 1700, 4 + rnd(i + 2) * 4, 4 + rnd(i + 2) * 4, "#ffffff", 0, 'opacity=".4"') for i in range(20))
    elif ten == "tia_sang":
        out += "".join(g('<path d="M0 -20Q3 -3 20 0Q3 3 0 20Q-3 3 -20 0Q-3 -3 0 -20Z" fill="#ffffff"/>', rnd(i) * 1080, 380 + rnd(i + 4) * 1200, .4 + .8 * abs(sin(t * 1.6 + i * 2)), 0, .75) for i in range(16))
    elif ten == "cham_bi":
        out += "".join(el(rnd(i) * 1080, 300 + rnd(i + 5) * 1400 + sin(t + i) * 18, 24 + rnd(i + 3) * 58, 24 + rnd(i + 3) * 58, "#ffffff", 0, 'opacity=".17"') for i in range(18))
    elif ten == "lan_song":
        out += "".join(f'<path d="M-90 {900 + i * 260}q155 {-60 - i * 6} 310 0t310 0t310 0t310 0V2050H-90Z" transform="translate({sin(t * .9 + i) * 40:.1f} 0)" fill="#fff" opacity=".13"/>' for i in range(4))
    return out


# --- nhãn, vòng khoanh, bọt ------------------------------------------------------------

def nhan(s: str, size=80.0, kieu="do", toi_da=860.0) -> tuple:
    size = min(size, size * (toi_da - 200) / max(1, B.rong_chu(s, size)))
    dau = kieu in ("xanh_la", "do")
    w, h = B.rong_chu(s, size) + size * (1.9 if dau else 1.0), size * 1.46
    nen_, mau = ("#ffffff", "#14213a") if dau or kieu == "trang" else (NEN_O, "#ffd75e" if kieu in ("vang", "toi") else "#ffffff")
    out = f'<rect x="{-w / 2:.0f}" y="{-h / 2 + 12:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{size * .4:.0f}" fill="#000000" opacity=".18"/><rect x="{-w / 2:.0f}" y="{-h / 2:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{size * .4:.0f}" fill="{nen_}" opacity="{1 if dau or kieu == "trang" else .88}"/>'
    if dau:
        out += g((B.dau_dung if kieu == "xanh_la" else B.dau_sai)(), -w / 2 + size * .82, 0, size * .0036)
    return out + chu(s, size * .45 if dau else 0, size * .34, size, mau), w, h


def nut(s: str, size=84.0) -> str:
    w, h = B.rong_chu(s, size) + size * 2.5, size * 1.7
    return (f'<linearGradient id="nut" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff5a7d"/><stop offset="1" stop-color="#e01f4f"/></linearGradient><rect x="{-w / 2:.0f}" y="{-h / 2 + 14:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{h / 2:.0f}" fill="#000" opacity=".22"/>'
            f'<rect x="{-w / 2:.0f}" y="{-h / 2:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{h / 2:.0f}" fill="url(#nut)"/>' + g(day("M-190 -120H-142L-92 80H122L160 -70H-128M-62 130v1M96 130v1", "#ffffff", 34), -w / 2 + size * .95, 0, size * .0029) + chu(s, size * .5, size * .34, size, "#ffffff"))


def vong(rx: float, ry: float, k: float, t: float) -> str:
    """Vòng đỏ tự vẽ quanh chỗ cần nhìn, k từ 0 tới 1."""
    if k <= 0:
        return ""
    d, dai = f"M{-rx * .2:.0f} {-ry * 1.02:.0f}C{rx * .9:.0f} {-ry * 1.12:.0f} {rx * 1.12:.0f} {-ry * .3:.0f} {rx:.0f} {ry * .2:.0f}C{rx * .8:.0f} {ry * 1.1:.0f} {-rx * .7:.0f} {ry * 1.14:.0f} {-rx * .98:.0f} {ry * .2:.0f}C{-rx * 1.1:.0f} {-ry * .6:.0f} {-rx * .5:.0f} {-ry * 1.05:.0f} {rx * .16:.0f} {-ry * .94:.0f}", 7 * max(rx, ry)
    net = f'fill="none" stroke-linecap="round" stroke-dasharray="{dai:.0f}" stroke-dashoffset="{dai * (1 - min(1, k)):.0f}"'
    return g(f'<path d="{d}" stroke="#ffffff" stroke-width="26" opacity=".7" {net}/><path d="{d}" stroke="#ff2440" stroke-width="15" {net}/>', s=1 + .02 * sin(t * 6))


def bot(t: float, rong=250.0, so=24, mau="#ffffff") -> str:
    return "".join(el((rnd(i) - .5) * 2 * rong + sin(t * 3 + i) * 10, (rnd(i + 9) - .5) * rong * .8, 16 + rnd(i + 4) * 26, 16 + rnd(i + 4) * 26, mau, 0, 'opacity=".85"') + el((rnd(i) - .5) * 2 * rong + sin(t * 3 + i) * 10 - 7, (rnd(i + 9) - .5) * rong * .8 - 8, 6, 6, "#ffffff", 0) for i in range(so))


# --- phụ đề ---------------------------------------------------------------------------

CO_CHU, RONG_DONG = 66.0, 760


def hai_dong(c: list) -> list:
    """Chia một cụm phụ đề thành một hoặc hai dòng cân nhau: [[chỉ số chữ]]."""
    dai = lambda a, b: B.rong_chu(" ".join(w["text"] for w in c[a:b]), CO_CHU)  # noqa: E731
    if dai(0, len(c)) <= RONG_DONG or len(c) < 2:
        return [list(range(len(c)))]
    k = min(range(1, len(c)), key=lambda k: max(dai(0, k), dai(k, len(c))) + (12 if k < len(c) - k else 0))
    return [list(range(k)), list(range(k, len(c)))]


def phu_de(c: list, t: float) -> str:
    out, cach = "", B.rong_chu(" ", CO_CHU)
    dang = max((k for k, w in enumerate(c) if w["start"] <= t + .04), default=0)
    dong = hai_dong(c)
    y0 = 300 if len(dong) == 1 else 262
    for j, ds in enumerate(dong):
        chu_ = [c[k]["text"].strip() for k in ds]
        if j == len(dong) - 1:
            chu_[-1] = chu_[-1].rstrip(",;:.…")
        r = B.rong_chu(" ".join(chu_), CO_CHU)
        x, y = 540 - r / 2, y0 + j * 100
        out += f'<rect x="{x - 26:.0f}" y="{y - 64:.0f}" width="{r + 52:.0f}" height="90" rx="22" fill="{NEN_O}" opacity=".92"/>'
        for k, s in zip(ds, chu_):
            out += chu(s, x, y, CO_CHU, "#ffe06a" if k == dang else CHU_O if k < dang else "#8ea6c6", "start")
            x += B.rong_chu(s, CO_CHU) + cach
    return out
