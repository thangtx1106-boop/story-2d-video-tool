"""Cử chỉ của người trong truyện hài: đọc tới chữ nào thì tay, thân, đầu làm theo chữ đó, chữ không gợi gì thì theo tâm trạng.

Cả phim được xếp một lần (lich) nên dáng không lặp ở các cảnh gần nhau, và mọi tiến trình dựng hình ra giống hệt nhau.
"""
import random
import re
from math import exp, sin

import ban_hang_truyen_ve as V

# chữ trong lời đọc -> dáng; dòng trên được ưu tiên
CHU = [(re.compile(rf"\b(?:{a})\b"), b) for a, b in (
    ("đau cổ|mỏi cổ|vẹo cổ|cứng cổ|cứng đơ|gáy|cái cổ|cổ (?!họng|tay|chân|điển|phiếu|áo)", ("xoa_co",)),
    ("đau đầu|nhức đầu|chóng mặt|mệt|kiệt sức|buồn ngủ|mất ngủ|thở dài", ("dau_dau",)),
    ("ngó|nhìn lên|trên trần", ("chi",)),
    ("kéo khoá|kéo khóa|mặc vào|khoác|cài nút", ("dat_nguc",)),
    ("túi", ("dut_tui",)),
    ("đau bụng|cái bụng|dạ dày|đói|no căng|buồn nôn", ("om_bung",)),
    ("hôi|thối|nặng mùi|bốc mùi|có mùi", ("bit_mui",)),
    ("trời ơi|hết hồn|giật mình|á á|cứu", ("tay_ngang", "om_dau")),
    ("xấu hổ|ngại|quê quá|muối mặt", ("che_mat",)),
    ("ngứa|gãi|mái tóc|gàu|rụng tóc", ("gai",)),
    ("mụn|da mặt|khuôn mặt|trên mặt|gương mặt|cái má|răng", ("cham_ma",)),
    ("lạnh|rét|run|mặc kệ|chờ|đợi", ("khoanh_tay",)),
    ("đừng|dừng|khoan|cấm|thôi nha|thôi nhé", ("can",)),
    ("tại sao|vì sao|sao lại|làm sao|thế nào|hỏi", ("tay_ngang",)),
    ("không biết|ai ngờ|hoá ra|hóa ra|chịu thua|bó tay", ("nhun_vai",)),
    ("nghĩ|tưởng|tính|thử hỏi|nhớ ra", ("nghi",)),
    ("cảm ơn|xin|làm ơn|năn nỉ|tha cho", ("chap_tay",)),
    ("chào|tạm biệt|bye|hẹn gặp|gửi cho|rủ", ("vay",)),
    ("giỏ hàng|ngay đây|đây nè|đây này|nó đây|mời|có ngay|xem nè|coi nè", ("moi",)),
    ("thủ phạm|nó kìa|bên kia|đằng kia|kẻ|đứa", ("chi_ngang",)),
    ("quyết|nhất định|cố lên|phải|từ nay|bắt đầu", ("quyet_tam",)),
    ("dễ chịu|êm|nhẹ nhàng|yêu|thơm|yên tâm|thoải mái|thở phào", ("dat_nguc",)),
    ("tuyệt|chuẩn|xịn|ngon|đỉnh|đã quá|hay quá|hết ý|ổn", ("thich",)),
    ("vui|mừng|thắng|hoan hô|tự do", ("hoan_ho",)),
    ("nhìn|thấy|xem|coi", ("chi",)),
)]
LAC = re.compile(r"\b(?:không|chẳng|đừng|chưa|hết|chả|khỏi)\b")
GAT = re.compile(r"\b(?:đúng|vâng|dạ|ừ|được|chuẩn|rồi|luôn)\b")
TAM = {"vui": ("chong_nanh", "moi", "dut_tui", "chi", "dat_nguc", "khoanh_tay"), "cuoi": ("thich", "quyet_tam", "moi", "vay", "dat_nguc", "chong_nanh"), "dau": ("dau_dau", "xoa_co", "tay_ngang", "om_bung", "om_dau"),
       "lo": ("chap_tay", "gai", "cham_ma", "nghi", "khoanh_tay"), "met": ("dau_dau", "dut_tui", "nghi", "tay_ngang"), "gian": ("chong_nanh", "khoanh_tay", "chi_ngang", "quyet_tam"),
       "ngac": ("tay_ngang", "cham_ma", "nhun_vai", "om_ma"), "buon": ("dut_tui", "nhun_vai", "khoanh_tay", "nghi"), "yeu": ("dat_nguc", "chap_tay", "cham_ma")}
# dáng -> thân: nghiêng (độ, dương là sang phải), cúi 0..1, xoay vai -1..1
THAN = {"chi": (3, 0, .3), "chi_xuong": (4, .5, .4), "vay": (4, 0, .2), "om_dau": (0, .7, 0), "om_ma": (0, 0, 0), "om_bung": (0, 1.3, 0), "bit_mui": (-6, 0, -.6), "nghi": (-3, .2, -.4), "hoan_ho": (0, -.6, 0), "gai": (-4, .2, -.3),
        "thich": (4, 0, .4), "nhun_vai": (0, -.3, 0), "che_mat": (0, .9, 0), "khoanh_tay": (-3, -.2, -.5), "dut_tui": (-2, .3, .2), "moi": (6, .2, .7), "chap_tay": (0, .8, 0), "dat_nguc": (-2, .2, 0), "quyet_tam": (3, -.3, .3),
        "dau_dau": (5, .8, .3), "xoa_co": (6, .4, .4), "chi_ngang": (6, 0, .9), "tay_ngang": (0, .1, 0), "can": (-5, 0, -.3), "cham_ma": (4, .1, .3), "chong_nanh": (0, -.2, 0)}
MOOD = {"buon": .7, "met": .8, "dau": .5, "lo": .3, "vui": -.1, "cuoi": -.2, "gian": -.1}
MOI = 1.9      # giây giữ một dáng khi lời không gợi gì
NHANH = .24    # giây tay đi từ dáng này sang dáng kia


def cum_chu(words: list, a: float, b: float) -> tuple:
    """(lời của cảnh, viết thường, bỏ dấu câu; giờ bắt đầu của từng chữ theo vị trí trong lời)."""
    chu, luc = "", []
    for w in words:
        if a - .05 <= w["start"] < b:
            q = re.sub(r"[^\w%]", "", w["text"].lower())
            if q:
                luc.append((len(chu), w["start"]))
                chu += q + " "
    return chu, luc


def _gio(luc: list, vt: int) -> float:
    return next((t for k, t in reversed(luc) if k <= vt), 0.0)


def moc_chu(chu: str, luc: list) -> list:
    """[(giờ, các dáng hợp)]: những chỗ lời gợi ra cử chỉ, cách nhau ít nhất 0,9 giây."""
    out = []
    for i, (mau, ds) in enumerate(CHU):
        out += [(_gio(luc, q.start()), i, ds) for q in mau.finditer(chu)]
    giu = []
    for t, i, ds in sorted(out, key=lambda q: q[1]):
        if all(abs(t - u) >= .9 for u, _ in giu):
            giu.append((t, ds))
    return sorted(giu)


def lich(phim) -> tuple:
    """({(cảnh, vai): [(giờ, dáng)]}, {cảnh: [(giờ, "lac" hoặc "gat")]}) cho cả phim."""
    R = random.Random((phim.plan.get("bo") or {}).get("so", 7))
    giu, words = set(phim.plan.get("giu_dang") or []), phim.plan["words"]
    ra, dau, qua, cao = {}, {}, {}, []   # qua: dáng mỗi vai vừa dùng; cao: những lúc hai tay ôm đầu

    def chon(ma, ds, t, ep=False):
        gan = qua.setdefault(ma, [])
        dc = [d for d in ds if d not in gan[-3:] and not (d in V.HAI_TAY_CAO and (len(cao) >= 3 or cao and t - cao[-1] < 7))]
        if not dc and ep:
            return None
        d = (dc[0] if ep else R.choice(dc)) if dc else next((d for d in ("chong_nanh", "dut_tui", "nhun_vai", "moi") if d not in gan[-2:]), "chong_nanh")
        gan.append(d)
        if d in V.HAI_TAY_CAO:
            cao.append(t)
        return d + ("~" if R.random() < .5 else "")
    for c in phim.canh:
        chu, luc = cum_chu(words, c.a, c.b)
        dau[c.i] = [(_gio(luc, q.start()), k) for k, mau in (("lac", LAC), ("gat", GAT)) for q in mau.finditer(chu)]
        dau[c.i].sort()
        nguoi = [v for v in c.c.get("ai") or [] if phim.vai(v["vai"])["loai"] == "nguoi"] or [{"vai": phim.chinh()}]
        for j, v in enumerate(nguoi):
            if (c.i, v["vai"]) in ra:
                continue
            doi = [(c.T(v.get("doi") or v.get("luc") or c.c.get("luc") or "", .5), None)] if v.get("mood2") else []
            if c.c["man"] == "giat_minh":
                tl = c.luc(.6)
                doi = [(tl if c.i else min(tl, c.a + 1.2), None)]
            moc = sorted((moc_chu(chu, luc) if not j else []) + doi, key=lambda q: q[0])
            ds, t = [], c.a - 1
            dau_ = v.get("dang") or ""
            if dau_ and dau_ not in ("buong", "cam", "gio_len") and dau_ in V.DANG and (c.i in giu or (dau_ not in V.HAI_TAY_CAO and dau_ not in qua.get(v["vai"], [])[-3:])):
                ds.append((t, dau_))
                qua.setdefault(v["vai"], []).append(dau_)
                moc = [] if c.i in giu else [q for q in moc if q[0] > c.a + .7]
            elif not moc or moc[0][0] > c.a + .45:
                ds.append((t, chon(v["vai"], TAM.get(c.mood(v, c.a), TAM["vui"]), c.a)))
            for tm, hop in moc:
                d = chon(v["vai"], hop, tm, True) if hop else None
                if not hop:
                    m = (v.get("mood2") or "ngac") if c.c["man"] == "giat_minh" else v.get("mood2") or "vui"
                    d = chon(v["vai"], TAM.get(m, TAM["vui"]), tm)
                if d:
                    ds.append((max(c.a - 1 if not ds else c.a, tm - .1), d))
            them = []
            for k, (tm, _) in enumerate(ds):   # chỗ trống dài thì đổi dáng cho khỏi đứng im
                het = ds[k + 1][0] if k + 1 < len(ds) else c.b
                u = max(tm, c.a) + MOI
                while het - u > .8 and c.i not in giu:
                    them.append((u, chon(v["vai"], TAM.get(c.mood(v, u), TAM["vui"]), u)))
                    u += MOI
            ra[c.i, v["vai"]] = sorted(ds + them) or [(c.a - 1, "chong_nanh")]
    return ra, dau


def _tron(a, b, u, d):
    """Một tay đang đi từ a tới b."""
    nghi = ((d * 268, 430), (d * 246, 610), "nam", 0)
    if u >= 1 or a == b:
        return b
    x, y = a or nghi, b or nghi
    q = lambda m, n: m + (n - m) * u   # noqa: E731
    vong = 60 * sin(3.14159 * u) * d   # bàn tay đi vòng ra ngoài chứ không xuyên qua người
    return (q(x[0][0], y[0][0]) + vong, q(x[0][1], y[0][1])), (q(x[1][0], y[1][0]) + vong * .6, q(x[1][1], y[1][1])), (x if u < .5 else y)[2] or "nam", q(x[3], y[3])


def _than(d: str) -> tuple:
    q, cui, xoay = THAN.get(d.rstrip("~"), (0, 0, 0))
    return (-q, cui, -xoay) if d.endswith("~") else (q, cui, xoay)


def luc_nay(ds: list, t: float) -> tuple:
    """(hai tay, thân) ở giây t theo lịch của vai trong cảnh."""
    i = max((k for k, q in enumerate(ds) if q[0] <= t), default=0)
    moi, cu = ds[i][1], ds[i - 1][1] if i else ds[i][1]
    x = min(1.0, max(0.0, (t - ds[i][0]) / NHANH))
    u = x * x * (3 - 2 * x)
    a, b = V._tay_dang(cu, t), V._tay_dang(moi, t)
    tay = tuple(_tron(p, q, u, d) for p, q, d in zip(a, b, (-1, 1)))
    dt = t - ds[i][0]
    nay = 1 + .35 * exp(-dt * 5) * sin(dt * 16) if dt > 0 else 1   # tới nơi thì thân lắc nhẹ rồi dừng
    return tay, tuple(p + (q - p) * u * nay for p, q in zip(_than(cu), _than(moi)))


def than_nguoi(than: tuple, mood: str, t: float, i: int, dau: list, noi: float) -> dict:
    """Thở, nghiêng, cúi, xoay vai và đầu của người ở giây t."""
    q, cui, xoay = than
    lac = gat = 0.0
    for tm, k in dau:
        dt = t - tm
        if 0 <= dt < .75:
            v = sin(dt * 17) * sin(3.14159 * dt / .75)
            lac, gat = (lac + v, gat) if k == "lac" else (lac, gat + abs(v))
    tho = {"met": 1.9, "buon": 1.8, "dau": 4.2, "lo": 4.4, "gian": 4.0, "ngac": 4.6}.get(mood, 2.6)
    return {"q": q + 1.6 * sin(t * 1.25 + i), "cui": cui + MOOD.get(mood, 0), "xoay": xoay + .22 * sin(t * .9 + i * 2), "tho": sin(t * tho + i), "dx": 15 * lac, "dy": 14 * gat - 9 * noi, "dq": 3.5 * lac + (q + 0.0) * .5}
