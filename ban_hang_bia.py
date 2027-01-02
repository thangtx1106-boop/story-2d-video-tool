"""Khung tiêu đề ở đầu video bán hàng: dải tím đậm mờ dần, dòng nhỏ chữ trắng, dòng lớn in hoa chữ vàng, nhãn trắng nghiêng với câu gây tò mò.

Hiện từ khung hình đầu tiên trong hơn một giây, nên TikTok lấy làm ảnh bìa. Lưới video trên trang cá nhân chỉ cho thấy phần giữa
tỉ lệ 3:4 (từ y 240 tới 1680) và số lượt xem nằm đè góc dưới trái, nên chữ nằm gọn trong phần đó, nhãn đặt cao hơn số lượt xem.
"""
import json
import re

import ban_hang_dung as D
import ban_hang_hinh as B
import ban_hang_truyen_ve as V
from ban_hang_truyen_ve import O, chu, g, r

DAI = 1.6    # giây, kể từ khung đầu
DO_DAI = {"nho": 24, "lon": 17, "nhan": 40}
TAY = ("om_ma", "nghi", "cham_ma", "om_dau", "nhun_vai")   # mỗi video một dáng
MAT = ("ngac", "lo", "ngac")
VIET = """Bạn viết chữ cho ảnh bìa của một video bán hàng ngắn trên TikTok. Người lướt qua chỉ nhìn một giây rồi quyết định có xem không.
Ba dòng, tiếng Việt đời thường, đúng chính tả, không emoji:
- "nho": 3 đến 5 chữ, tối đa 22 ký tự, việc ai cũng làm hoặc hoàn cảnh của người trong chuyện, thường kết bằng "mà".
- "lon": 2 đến 4 chữ, tối đa 15 ký tự, cú ngược đời xảy ra ngay sau dòng nhỏ. Đọc liền hai dòng phải thành MỘT câu trọn nghĩa. Kết bằng ? hoặc !
- "nhan": 5 đến 9 chữ, tối đa 36 ký tự, câu úp mở về nguyên nhân hoặc câu nói vui trong chuyện. KHÔNG nói ra đáp án, KHÔNG nhắc tên sản phẩm.
Chỉ dùng chuyện có trong lời đọc. Không hứa công dụng, không thêm con số, không doạ bệnh, không chê cơ thể người xem. Tránh chữ thô hoặc hiểu được sang nghĩa tục ("nhét", "lỗ", "sướng"...).
Ví dụ về nhịp, đừng chép lại: "Mới lau nhà xong mà" / "CHÂN VẪN DÍNH?" / "thủ phạm nằm ngay trong xô nước".
Trả về JSON: {"nho": "...", "lon": "...", "nhan": "..."}"""


def sach(q) -> dict | None:
    """Ba dòng chữ dùng được, hoặc None. Dùng cho cả chữ AI viết và chữ người dùng tự gõ."""
    if not isinstance(q, dict):
        return None
    x = {k: D._chu(q.get(k), n).strip() for k, n in DO_DAI.items()}
    return x if x["lon"] else None


def viet(hoi, t: dict, dong: list, hien) -> dict | None:
    """AI viết chữ ảnh bìa theo lời đọc. None khi không viết được, lúc đó video không có khung tiêu đề chứ không bị hỏng."""
    loi = "\n".join(hien(x["cau"]) for x in dong)
    nhac = ""
    for _ in range(2):
        try:
            q = hoi(VIET, f"Sản phẩm: {t['ten']}\nLời đọc của video:\n{loi}{nhac}", .8)
        except Exception as x:
            print("Không viết được chữ ảnh bìa:", type(x).__name__, str(x)[:150], flush=True)
            return None
        q = q if isinstance(q, dict) else {}
        che = [f'"{k}" dài quá {n} ký tự' for k, n in DO_DAI.items() if len(str(q.get(k) or "")) > n] + [f'thiếu "{k}"' for k in DO_DAI if not str(q.get(k) or "").strip()]
        so = set(re.findall(r"\d+", " ".join(str(q.get(k) or "") for k in DO_DAI))) - set(re.findall(r"\d+", loi))
        if so:
            che.append("có con số không nằm trong lời: " + ", ".join(sorted(so)))
        if any(D.tho(q.get(k)) for k in DO_DAI):
            che.append("có chữ thô hoặc hiểu được sang nghĩa tục")
        if not che:
            return sach(q)
        nhac = f"\nBản trước: {json.dumps(q, ensure_ascii=False)}\nBị chê: {'; '.join(che)}. Viết lại."
    return None


def het(plan: dict) -> float:
    """Giây khung tiêu đề biến mất; 0 là video không có khung."""
    if not plan.get("bia"):
        return 0
    b = plan["canh"][0]["den_giay"]
    return round(min(DAI, max(.8, b - 1)), 2) if b > 1.1 else 0


def _hai_dong(s: str) -> list:
    """Câu dài thì chia làm hai dòng gần bằng nhau."""
    w = s.split()
    if B.rong_chu(s, 58) < 430 or len(w) < 4:
        return [s]
    k = min(range(1, len(w)), key=lambda k: abs(B.rong_chu(" ".join(w[:k]), 58) - B.rong_chu(" ".join(w[k:]), 58)))
    return [" ".join(w[:k]), " ".join(w[k:])]


def chu_bia(bia: dict, t: float = 0.0) -> str:
    """Dải tiêu đề phía trên và nhãn trắng phía dưới."""
    V.DEF["bia"] = '<linearGradient id="bia" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a0f66"/><stop offset=".76" stop-color="#2a0f66"/><stop offset=".86" stop-color="#2a0f66" stop-opacity=".82"/><stop offset="1" stop-color="#2a0f66" stop-opacity="0"/></linearGradient>'
    nho, lon = bia.get("nho") or "", bia["lon"].upper()
    s = '<rect x="-10" y="-10" width="1100" height="790" fill="url(#bia)"/>'
    co = min(176, 980 / max(1, B.rong_chu(lon, 1)))
    s += chu(nho, 540, 352, min(88, 960 / max(1, B.rong_chu(nho, 1))), "#fff") if nho else ""
    s += chu(lon, 540, (478 if nho else 430) + co * .48, co, "#ffd93b", "middle", "#1b0847", 10)
    if nhan := bia.get("nhan"):
        ds = _hai_dong(nhan)
        co = min(60, 820 / max(B.rong_chu(x, 1) for x in ds))
        w, h = max(B.rong_chu(x, co) for x in ds) + 76, len(ds) * co * 1.16 + 50
        s += g(r(-w / 2, -h / 2 + 14, w, h, "#2a0f66", 24, 0) + r(-w / 2, -h / 2, w, h, "#fff", 24, 0)
               + "".join(chu(x, 0, -h / 2 + 25 + co * (.93 + 1.16 * i), co, "#1d1440") for i, x in enumerate(ds)), 560, 1440, 1 + .012 * V.sin(t * 5), -3)
    return s


def _vat_chinh(phim):
    """Thứ gây chuyện để đứng cạnh người trong ảnh bìa: điện thoại hết pin, kẻ gây rối, không có thì chính sản phẩm."""
    vai = phim.plan["vai"]
    if phim.plan.get("la_sac"):
        return "pin"
    return next((k for k in sorted(phim.ra_mat, key=phim.ra_mat.get) if k in vai and vai[k]["loai"] not in ("nguoi", "san_pham")), "")


def canh_bia(phim, t: float) -> str:
    """Cả khung hình của ảnh bìa: nền tia, người chính hốt hoảng, thứ gây chuyện bên cạnh."""
    so, c, vc = int((phim.plan.get("bo") or {}).get("so", 0)), phim.canh[0], phim.chinh()
    nen = (("#cfeeff", "#7cc4f0"), ("#ffe3ec", "#f59ab8"), ("#d6f5ea", "#74cdb4"), ("#e6dcff", "#a58cec"), ("#fff0c2", "#f8c04e"))[so % 5]
    s = V.tia(*nen, t * .15, 540, 1060)
    k = 1.0 + .05 * t
    vat = _vat_chinh(phim)
    if vat == "pin":
        noi = r(-296, -580, 592, 1160, V.G("#fff0e0", "#ffc9b8"), 50, 6) + r(-90, -566, 180, 36, "#241c4a", 18, 0) + r(-150, -330, 300, 480, "none", 44, 16, O) + r(-54, -372, 108, 40, O, 12, 0) + r(-124, 50, 248, 74, "#ff4a3d", 22, 0) + chu("15%", 0, 330, 150, O)
        v = g(V.dien_thoai(noi), 258, 1110, .62, -7)
    elif vat:
        v = g(phim.vat(phim.plan["vai"][vat], "gian", t, "chong_nanh"), 250, 1340, 1.3, -4)
    else:
        v = g(phim.anh_sp(560), 262, 1080, 1, -6)
    nguoi = phim.plan["vai"].get(vc) or {}
    be = nguoi.get("kieu") == "be"
    ng = g(c.ve({"vai": vc}, t, MAT[so // 5 % len(MAT)], "", nhin=(-.5, .2), lich=[(-9, TAY[so // 7 % len(TAY)])]), 745, 1040 + 900 * .78 * (1.45 if be else 1.72), 1.72)
    s += g(ng + v, 540 * (1 - k), 1000 * (1 - k), k)
    return s


def khung(phim, t: float) -> str:
    """Khung hình giây t khi ảnh bìa đang hiện."""
    ghi = phim.plan.get("ghi_chu")
    return canh_bia(phim, t) + chu_bia(phim.plan["bia"], t) + (chu(ghi, 540, 1742, 28, "#fff", "middle", O, 7) if ghi else "")
