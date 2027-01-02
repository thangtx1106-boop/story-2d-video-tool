"""Dựng video bán hàng: danh sách cảnh (JSON do AI chọn) + giọng đọc có mốc từng chữ -> video dọc 1080×1920.

AI chỉ chọn hình, bối cảnh, biểu cảm, nhãn cho từng đoạn lời; vị trí, chuyển động, chuyển cảnh, phụ đề, tiếng động đều do file này lo,
nên AI chọn dở thì cảnh vẫn không vỡ. Mỗi khung là một chuỗi SVG, resvg vẽ ra ảnh, ffmpeg ghép; nhiều tiến trình cùng vẽ các khúc khác nhau.
"""
import base64
import bisect
import json
import math
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import ban_hang_hinh as B
import ban_hang_mem as M
import ban_hang_vi

W, H, FPS = 1080, 1920, 25
XT = .28          # giây chuyển cảnh
sin, pi = math.sin, math.pi
CU_DONG = {"": "", "lac": "lắc lư", "nhay": "nhảy tưng tưng", "rung": "rung bần bật", "bay_vao": "bay từ ngoài vào", "roi": "rơi từ trên xuống", "phong_to": "to dần lên", "xoay": "xoay tròn", "troi": "trôi lơ lửng", "tan_cong": "lao vào hình chính"}
CHUYEN = ("cat", "truot", "tron", "quet")
B.VAT.update(ban_hang_vi.THEM)
BAN = {"o_dan": "bẩn, ố dần trong lúc đọc", "sach_dan": "đang bẩn rồi sạch bóng khi đọc tới cụm chữ doi", "ban_san": "bẩn, ố sẵn suốt cảnh"}
XAU = {"vet_ban", "vi_khuan", "bui", "con_gian", "con_muoi"}   # tự nó là thứ bẩn: "sạch dần" nghĩa là biến mất
SP = ("ra_mat", "can_canh", "nhieu", "canh_vat", "dien")
BO_PHAN = {"mieng": (0, 92, 118), "mui": (0, 46, 96), "mat": (0, 14, 170), "tran": (0, -84, 130), "toc": (0, -176, 170), "co": (0, 214, 130), "bung": (0, 560, 190), "nach": (190, 420, 130)}


def bot_dau(s: str) -> str:
    """Chữ thường, bỏ dấu, bỏ ký hiệu: để so hai cách viết của cùng một lời."""
    s = unicodedata.normalize("NFD", str(s).lower().replace("đ", "d"))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in s if not unicodedata.combining(c))).split())


# --- dọn dữ liệu AI trả về -------------------------------------------------------

def _mau(x):
    x = str(x or "").strip().lower()
    return x if re.fullmatch(r"#[0-9a-f]{6}", x) else B.MAU[x][0] if x in B.MAU else ""


TUC = re.compile(r"(?<!\w)(?:địt|đụ|đéo|lồn|cặc|buồi|đĩ|nứng|dâm|chịch|xoạc|vú|cứt|ỉa)(?!\w)|(?<!\w)(?:nhét|đút|thọc|chọc|cắm|thụt|ngoáy)(?: \w+){0,6} lỗ(?!\w)(?! (?:tai|mũi|khoá|khóa|kim|cắm))", re.I)
HAI_NGHIA = re.compile(r"(?<!\w)(?:nhét|đút|thọc|thụt|liếm|sờ|sướng|cu|đít|háng|lên đỉnh|ra nước|banh ra|dạng chân|nện|phang|(?<!bình )bú(?! sữa)|lỗ(?! (?:chân lông|tai|mũi|thoát|thông|treo|khoá|khóa|kim|cắm|sạc|vốn|hổng|thủng|hút|rò)))(?!\w)", re.I)


def tho(s: str, loi: bool = False) -> bool:
    """Chữ tục hoặc dễ hiểu sang nghĩa tục. Chữ ngắn nằm một mình trên hình thì chặt tay hơn; loi=True là một câu trọn nghĩa trong lời đọc."""
    s = unicodedata.normalize("NFC", str(s or ""))
    return bool(TUC.search(s) or not loi and HAI_NGHIA.search(s))


def chu_sach(x, n: int) -> str:
    """Như _chu, cho chữ AI tự đặt lên hình: thô tục hoặc hai nghĩa thì bỏ hẳn."""
    s = _chu(x, n)
    if s and tho(s):
        print(f"Bỏ chữ dễ hiểu sai trên hình: {s}", flush=True)
        return ""
    return s


def _chu(x, n: int) -> str:
    """Chữ hiện trên hình: bỏ emoji và ký tự phông không có."""
    s = re.sub(r"\s*[\u2010-\u2015\u2212~]\s*(?=\d)", "-", unicodedata.normalize("NFC", str(x or "")))   # "5–7 cm" mà mất gạch là thành "57 cm"
    s = " ".join(re.sub(r"[^\w\s.,:;!?/()&+%'\"°-]", " ", s).split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0]


def _list(x) -> list:
    return x if isinstance(x, list) else [x] if x else []


def sach_vat(x, ve=()) -> dict:
    x = {"loai": x} if isinstance(x, str) else x
    if not isinstance(x, dict):
        return {}
    loai = str(x.get("loai") or "").strip()
    if loai == "nguoi" or loai in B.NGUOI:
        kieu = loai if loai in B.NGUOI else str(x.get("kieu") or "nu")
        out = {"loai": "nguoi", "kieu": kieu if kieu in B.NGUOI else "nu", "tay": x.get("tay") if x.get("tay") in B.TAY else "buong"}
    elif loai in B.VAT:
        out = {"loai": loai}
    elif loai == "ve" and str(x.get("ten") or "") in ve:
        out = {"loai": "ve", "ten": str(x["ten"])}
    else:
        return {}
    for k in ("mood", "mood2"):
        if x.get(k) in B.MOODS:
            out[k] = x[k]
    if x.get("cu_dong") in CU_DONG:
        out["cu_dong"] = x["cu_dong"]
    if x.get("co") in ("nho", "vua", "to"):
        out["co"] = x["co"]
    if x.get("ban") in BAN and out["loai"] != "nguoi":
        out["ban"] = x["ban"]
    if x.get("vong_do") is True and out["loai"] != "nguoi":
        out["vong_do"] = True
    for k in ("luc", "doi", "het"):
        if x.get(k):
            out[k] = str(x[k])[:60]
    if c := _mau(x.get("mau")):
        out["mau"] = c
    try:
        so = int(x.get("so_luong") or 1)
    except (TypeError, ValueError):
        so = 1
    if so > 1 and out["loai"] != "nguoi":
        out["so_luong"] = min(9, so)
    for k in ("cam", "kinh_lup"):
        if x.get(k) is True and out["loai"] != "nguoi":
            out[k] = True
    if x.get("khoanh") in BO_PHAN and out["loai"] == "nguoi":
        out["khoanh"] = x["khoanh"]
    if t := _chu(x.get("thoai"), 44):
        out["thoai"] = t
    return out


def sach_canh(x, ve=()) -> dict:
    """Một cảnh hợp lệ từ thứ AI viết; thiếu hay sai gì thì bỏ phần đó."""
    x = x if isinstance(x, dict) else {}
    out = {"nen": x.get("nen") if x.get("nen") in B.NEN else "", "mau": x.get("mau") if x.get("mau") in B.MAU else "", "chuyen": x.get("chuyen") if x.get("chuyen") in CHUYEN else ""}
    hinh = [v for v in (sach_vat(q, ve) for q in _list(x.get("hinh"))) if v][:4]
    nguoi = [v for v in hinh if v["loai"] == "nguoi"]
    out["hinh"] = [v for v in hinh if v["loai"] != "nguoi" or v in nguoi[:2]]
    nh = []
    for q in _list(x.get("nhan"))[:2]:
        q = {"chu": q} if isinstance(q, str) else q if isinstance(q, dict) else {}
        if t := _chu(q.get("chu"), 26):
            nh.append({"chu": t.upper(), "kieu": q.get("kieu") if q.get("kieu") in B.KIEU_NHAN else "do", **({"luc": str(q["luc"])[:60]} if q.get("luc") else {})})
    out["nhan"] = nh
    out["hieu_ung"] = [q for q in _list(x.get("hieu_ung")) if q in B.HIEU_UNG][:2]
    out["can_canh"] = x.get("can_canh") is True and len(out["hinh"]) == 1
    ss = [q for q in _list(x.get("so_sanh")) if isinstance(q, dict)][:2]
    if len(ss) == 2 and all(sach_vat(q.get("hinh"), ve) for q in ss):
        out["so_sanh"] = [{"dung": bool(q.get("dung")), "chu": _chu(q.get("chu"), 22), "hinh": sach_vat(q.get("hinh"), ve)} for q in ss]
    out["rung"] = x.get("rung") is True
    if x.get("sp") in SP:
        out["sp_chon"] = x["sp"]
    return out


NEN_XOAY = ("cham_bi", "tia_sang", "phong_khach", "lan_song", "bep", "den_roi")


def hoan_thien(canh: list) -> list:
    """Lấp chỗ trống, không cho hai cảnh liền nhau trùng bối cảnh, đổi kiểu chuyển cảnh."""
    truoc, mau = "", list(B.MAU)
    for i, c in enumerate(canh):
        if not c.get("nen"):
            c["nen"] = next(q for q in NEN_XOAY[i % 6:] + NEN_XOAY if q != truoc)
        key = c["nen"] + c.get("mau", "")
        if key == truoc and not c.get("sp"):
            c["mau"] = next(q for q in mau[i % len(mau):] + mau if c["nen"] + q != truoc and q != "xam")
            key = c["nen"] + c["mau"]
        truoc = key
        if not c.get("chuyen"):
            c["chuyen"] = "cat" if i % 3 else ("truot", "tron", "quet")[i // 3 % 3]
        if not c.get("hinh") and not c.get("so_sanh") and not c.get("sp"):
            c["hinh"] = [{"loai": "nguoi", "kieu": "nu", "tay": "gai", "mood": "lo"}, {"loai": "cham_hoi"}]
    return canh


# --- bố cục một cảnh ---------------------------------------------------------------

def _tim(phrase: str, words: list, dau: int, cuoi: int):
    """Thời điểm một cụm chữ được đọc trong đoạn, hoặc None."""
    p = bot_dau(phrase).split()
    if not p:
        return None
    nghe = [(q, words[i]["start"]) for i in range(dau, cuoi) for q in bot_dau(words[i]["text"]).split()]
    for n in range(len(p), 0, -1):
        if n < len(p) and len(" ".join(p[:n])) < 3:
            break
        for k in range(len(nghe) - n + 1):
            if [q[0] for q in nghe[k:k + n]] == p[:n]:
                return nghe[k][1]
    return None


def _vat(v, ve):
    """(hàm vẽ quanh gốc, bề ngang, bề cao) của một hình."""
    if v["loai"] == "ve":
        uri, w, h = ve[v["ten"]]
        return lambda mood, t, talk: anh(uri, w, h), w, h
    f, w, h, _, co_mat = B.VAT[v["loai"]]
    kw = {"mau": v["mau"]} if v.get("mau") else {}
    if co_mat:
        return lambda mood, t, talk: f(mood=mood or "", t=t, talk=talk, **kw), w, h
    return lambda mood, t, talk: f(t=t, **kw), w, h


def anh(uri, w, h, x=None, y=None) -> str:
    return f'<image href="{uri}" x="{-w / 2 if x is None else x:.1f}" y="{-h / 2 if y is None else y:.1f}" width="{w}" height="{h}"/>'


CO = {"nho": .66, "vua": .85, "to": 1.0}


def bo_cuc(c: dict, i: int) -> list:
    """Chỗ đứng cho từng hình: [(hình, x, y, khung vừa, là phụ)]. Người thì khung là tỉ lệ phóng."""
    hinh = c["hinh"]
    ng, vat = [v for v in hinh if v["loai"] == "nguoi"], [v for v in hinh if v["loai"] != "nguoi"]
    lat = 1 if i % 2 else -1
    noi = any(v.get("thoai") for v in hinh)
    out = []
    if c.get("can_canh") and ng:
        px, py, _ = BO_PHAN[ng[0].get("khoanh", "mui")]
        return [(ng[0], 540 - px * 1.5, 860 - py * 1.5, 2.1, 0)]
    if ng and not vat:
        if len(ng) == 1:
            return [(ng[0], 540, 1000 if noi else 900, 1.12 if noi else 1.3, 0)]
        return [(ng[0], 285, 1010, .84, 0), (ng[1], 795, 1010, .84, 0)]
    if ng:
        v0 = vat[0]
        if len(ng) == 2:
            out = [(ng[0], 270, 1090, .78, 0), (ng[1], 810, 1090, .78, 0)]
            return out + [(v0, 540, 620, 300, 0)]
        if ng[0].get("tay") in ("cam", "om_bung") and not v0.get("so_luong"):
            out = [(ng[0], 540, 840, 1.08, 0), (v0, 540, 1322, 330, 2)]
            return out + [(v, 540 + k * 350, 640, 250, 0) for v, k in zip(vat[1:3], (-1, 1))]
        if len(vat) == 1 and not v0.get("so_luong"):
            if ng[0].get("tay") in ("chi_trai", "chi_phai", "chi_san_pham"):
                lat = -1 if ng[0]["tay"] == "chi_phai" else 1
            return [(ng[0], 540 + lat * 235, 1050, 1.0, 0), (v0, 540 - lat * 262, 930 if noi else 800, 440, 0)]
        out = [(ng[0], 540, 1060, 1.02, 0)]
        if len(vat) == 1:
            return out + [(v0, 540, 1000, 200, 3)]
        return out + [(v, 540 + k * 345, y, 300, 0) for v, k, y in zip(vat[:3], (-1, 1, 1), (640, 640, 1180))]
    if B.But.mem and (q := _bo_cuc_mem(vat)):
        return q
    chinh, dan = [v for v in vat if not v.get("so_luong")], [v for v in vat if v.get("so_luong")]
    if dan and not chinh:
        return [(dan[0], 540, 890, 300 if dan[0]["so_luong"] < 5 else 240, 4)] + [(v, 540, 890, 170, 3) for v in dan[1:2]]
    if dan:
        out = [(v, 540, 900, 190, 3) for v in dan[:1]]
    if len(chinh) == 1:
        return [(chinh[0], 540, 890, 560 if dan else 700, 0)] + out
    if len(chinh) == 2:
        if chinh[0]["loai"] == "mui_ten" or chinh[1]["loai"] in ("dau_dung", "dau_sai", "cham_hoi", "cham_than", "tia_set"):
            a, b = (chinh[1], chinh[0]) if chinh[0]["loai"] == "mui_ten" else chinh
            return [(a, 540, 900, 620, 0), (b, 800, 640, 250, 1)] + out
        return [(chinh[0], 295, 800, 460, 0), (chinh[1], 785, 990, 460, 0)] + out
    if chinh[1]["loai"] == "mui_ten":
        return [(chinh[0], 240, 890, 370, 0), (chinh[1], 540, 890, 180, 0), (chinh[2], 840, 890, 370, 0)]
    return [(chinh[0], 540, 610, 370, 0), (chinh[1], 285, 1080, 390, 0), (chinh[2], 795, 1080, 390, 0)] + ([(chinh[3], 540, 880, 220, 1)] if len(chinh) > 3 else [])


def _bo_cuc_mem(vat: list) -> list:
    """Kiểu mềm: một vật chính ở giữa, các vật khác kéo tới đứng quanh nó; bàn chải thì chà ngay trên vật chính."""
    if any(v.get("so_luong") for v in vat) or vat[0]["loai"] in ("ban_chai", "mui_ten"):
        return []
    c, phu = vat[0], vat[1:]
    if c["loai"] == "nu_cuoi":
        return [(c, 540, 960, 1920, 5)] + [(v, 560, 1190, 620, 6) for v in phu if v["loai"] == "ban_chai"][:1]
    if not phu or any(v["loai"] in ("mui_ten", "dau_dung", "dau_sai", "cham_hoi", "cham_than", "tia_set") for v in phu):
        return []
    if len(phu) == 1 and phu[0]["loai"] != "ban_chai" and c.get("ban") != "o_dan":
        return [(c, 300, 940, 500, 0), (phu[0], 780, 940, 480, 0)]
    out, cho = [(c, 540, 980, 640, 0)], [(200, 690, 390, 1), (880, 690, 390, 1), (226, 1310, 340, 1)]
    for v in phu:
        out.append((v, 590, 800, 480, 6) if v["loai"] == "ban_chai" else (v, *cho.pop(0)))
    return out


def nay(k: float) -> float:
    """Bật ra quá tay một chút rồi về đúng cỡ."""
    if k <= 0:
        return 0
    if k >= 1:
        return 1
    return 1 + 2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2


def em(k: float) -> float:
    k = min(1, max(0, k))
    return 1 - (1 - k) ** 3


def bong(rong, y) -> str:
    return f'<ellipse cx="0" cy="{y:.0f}" rx="{rong:.0f}" ry="{rong * .13:.0f}" fill="#2b1140" opacity=".16"/>'


class Canh:
    """Một cảnh đã xếp chỗ; ve(t) cho SVG của cảnh ở giây t (giờ của cả video)."""

    def __init__(self, c: dict, i: int, plan: dict, kho: dict):
        self.c, self.i, self.dau, self.cuoi, self.kho = c, i, c["tu_giay"], c["den_giay"], kho
        words, a, b = plan["words"], c["tu"], c["den"]
        luc = lambda s, mac_dinh: q if (q := _tim(s, words, a, b)) is not None else mac_dinh  # noqa: E731
        self.sk = []           # tiếng động: (giây, loại)
        self.dien = []
        dai = self.cuoi - self.dau
        cho = [] if not c.get("hinh") else self._quanh_sp() if B.But.mem and c.get("sp") in ("canh_vat", "dien") else [(c["hinh"][0], 795, 930, 470, 0)] if c.get("sp") == "canh_vat" else bo_cuc(c, i)
        for k, (v, x, y, khung, phu) in enumerate(cho):
            vao = max(self.dau, luc(v["luc"], self.dau + .12) - .08) if v.get("luc") else self.dau + k * min(.3, dai * .12)
            vao = min(vao, self.cuoi - .7) if dai > .8 else self.dau
            if k == 0:
                vao = self.dau   # hình đầu tiên có mặt ngay, cảnh không bao giờ trống
            self.dien.append({"v": v, "x": x, "y": y, "khung": khung, "phu": phu, "vao": vao, "doi": luc(v["doi"], self.dau + dai * .5) if v.get("doi") else self.dau + dai * .5, "het": luc(v["het"], None) if v.get("het") else None, "k": k})
            if vao > self.dau + .15:
                self.sk.append((vao, "pop"))
        self.nhan = []
        nh = c.get("nhan") or []
        for k, q in enumerate(nh):
            t0 = max(self.dau + .15, luc(q["luc"], self.dau + .2 + k * dai / 2) - .05) if q.get("luc") else self.dau + .2 + k * dai / 2
            self.nhan.append([min(t0, self.cuoi - .6), self.cuoi + 1, q])
        for k in range(len(self.nhan) - 1):
            self.nhan[k][1] = self.nhan[k + 1][0]
        self.sk += [(q[0], "ding" if q[2]["kieu"] in ("xanh_la", "vang") else "bup") for q in self.nhan]
        if any(d["v"]["loai"] in ("dau_sai",) or d["v"].get("cam") for d in self.dien):
            self.sk.append((min(self.dau + .3, self.cuoi), "sai"))
        if c.get("sp"):
            self.sk.append((self.dau + .1, "lung_linh"))

    def _ngang(self) -> bool:
        """Ảnh sản phẩm bè ngang thì chiếm nửa dưới khung, còn cao thì chiếm nửa trái."""
        _, w, h, _ = self.kho["anh"][self.c.get("anh", 0) % len(self.kho["anh"])]
        return w > .8 * h

    def _goc(self) -> bool:
        """Cảnh gương mặt phủ kín khung có sản phẩm ở góc phải dưới, nên nhãn phải né sang trái."""
        return self.c.get("sp") == "dien" and any(v["loai"] == "nu_cuoi" for v in self.c.get("hinh") or [])

    def _quanh_sp(self) -> list:
        """Kiểu mềm: chỗ đứng của các hình đi cùng ảnh thật. Sản phẩm luôn là thứ to nhất, xem _san_pham."""
        hinh = self.c["hinh"]
        if any(v["loai"] == "nu_cuoi" for v in hinh):
            return _bo_cuc_mem([v for v in sorted(hinh, key=lambda v: v["loai"] != "nu_cuoi") if v["loai"] != "nguoi"])
        ng, vat = [v for v in hinh if v["loai"] == "nguoi"][:1], [v for v in hinh if v["loai"] != "nguoi"][:3]
        if self._ngang():
            if ng:
                return [(ng[0], 540, 700, .72, 0)] + [(v, x, 640, 270, 1) for v, x in zip(vat, (190, 890))]
            return [(v, x, 640, (400, 380, 310)[len(vat) - 1], 0) for v, x in zip(vat, ((540,), (290, 790), (205, 540, 875))[min(3, len(vat)) - 1])]
        if ng:
            return [(ng[0], 800, 960, .8, 0)] + [(v, 850, 1290, 260, 2) for v in vat[:1]]
        return [(v, 800, y, (430, 400, 300)[len(vat) - 1], 0) for v, y in zip(vat, ((900,), (700, 1140), (620, 930, 1240))[min(3, len(vat)) - 1])]

    # - từng loại hình
    def _nguoi(self, d, t, talk):
        v = d["v"]
        mood = v.get("mood", "vui") if t < d["doi"] or not v.get("mood2") else v["mood2"]
        noi = talk if v.get("thoai") or self.c.get("sp") else 0
        s = B.nguoi(v["kieu"], mood, t + d["k"], noi, v.get("tay", "buong"), ao=v.get("mau"))
        if v.get("khoanh"):
            px, py, r = BO_PHAN[v["khoanh"]]
            k = nay((t - self.dau - .35) / .35)
            s += f'<g transform="translate({px} {py}) scale({k * (1 + .05 * sin(t * 7)):.3f})">' + f'<circle r="{r}" fill="none" stroke="#ffffff" stroke-width="26"/><circle r="{r}" fill="none" stroke="#ff2d46" stroke-width="15"/></g>'
        return s

    def _dong(self, v, t, vao, phase):
        """(dx, dy, góc, phóng) của chuyển động."""
        cd, dx, dy, r, s = v.get("cu_dong", ""), 0, sin(t * 2.1 + phase) * 7, sin(t * 1.7 + phase) * 1.8, 1
        if cd == "lac":
            r = sin(t * 6 + phase) * 9
        elif cd == "nhay":
            dy = -abs(sin(t * 5.4 + phase)) * 62
        elif cd == "rung":
            dx, r = sin(t * 52 + phase) * 8, sin(t * 43 + phase) * 2.4
        elif cd == "xoay":
            r = t * 150
        elif cd == "troi":
            dx, dy = sin(t * 1.3 + phase) * 40, sin(t * 1.9 + phase) * 34
        elif cd == "phong_to":
            s = 1 + .16 * em((t - vao) / 2.4)
        return dx, dy, r, s

    def _ban(self, d, t):
        """Mức ố bẩn của một hình lúc t."""
        k, dai = d["v"].get("ban"), self.cuoi - self.dau
        if k == "o_dan":
            return min(1, max(0, (t - self.dau - .25) / max(.5, dai * .8)))
        if k == "sach_dan":
            return 1 - em((t - d["doi"]) / .9)
        return 1 if k else 0

    def _mot(self, d, t, talk):
        xau = d["v"]["loai"] in XAU
        B.But.ban = 0 if xau else self._ban(d, t)
        B.But.nhan = em((t - d["doi"]) / .7) if d["v"]["loai"] == "banh_mau" else 0
        out = self._mot0(d, t, talk)
        B.But.ban = B.But.nhan = 0
        if out and xau and d["v"].get("ban") == "sach_dan":
            out = B.g(B.g(out, -d["x"], -d["y"]), d["x"], d["y"], max(.001, 1 - em((t - d["doi"]) / .8)))
            if t > d["doi"] + .6:    # chỗ vừa sạch hiện dấu đúng, để khung hình không trống một bên
                f, w, _ = _vat({"loai": "dau_dung"}, self.kho["ve"])
                out += B.g(f("", t, 0), d["x"], d["y"], d["khung"] * .62 / w * nay((t - d["doi"] - .6) / .35))
        if out and d["v"].get("vong_do"):
            to = d["v"]["loai"] == "nu_cuoi"
            k = em((t - max(d["vao"], self.dau) - .35) / .55)
            out += B.g(M.vong(350 if to else d["khung"] * .5, 200 if to else d["khung"] * .46, k, t), d["x"], d["y"] + (245 if to else 0))
        if out and d["v"].get("ban") == "sach_dan" and t > d["doi"] + .3 and d["v"]["loai"] != "nu_cuoi":
            out += B.g(B.lap_lanh(t, 300, 7), d["x"], d["y"], em((t - d["doi"] - .3) / .3))
        return out

    def _mot0(self, d, t, talk):
        v, x, y, khung = d["v"], d["x"], d["y"], d["khung"]
        qua = t - d["vao"]
        if qua < 0:
            return ""
        hien = 1 if d["k"] == 0 and d["vao"] <= self.dau and self.c["chuyen"] != "cat" else nay(.45 + qua / .3 if d["k"] == 0 else qua / .34)
        if d["het"] is not None and t > d["het"]:
            hien *= max(0, 1 - (t - d["het"]) / .25)
        if v["loai"] == "nguoi":
            dx, dy, r, s = self._dong(v, t, d["vao"], d["k"] * 2)
            vao_y = (1 - em(qua / .35)) * 260 if d["k"] or self.c["chuyen"] == "cat" else 0
            out = B.g(self._nguoi(d, t, talk), x + dx, y + abs(dy) * .5 + vao_y, khung * s, r * .5)
        else:
            f, w, h = _vat(v, self.kho["ve"])
            if d["phu"] == 5:    # gương mặt cận cảnh phủ kín khung
                return B.g(f(v.get("mood", ""), t, talk), x, y, 1.04 + .05 * em((t - self.dau) / 3))
            if d["phu"] == 6:    # bàn chải chà trên vật chính, có bọt
                qua = em(qua / .3)
                return B.g(M.bot(t, 230, 22, "#efe6ff" if v.get("mau") else "#ffffff"), x - 40, y, qua) + B.g(f("", t, 0), x + 130 + (1 - qua) * 500 + sin(t * 9) * 46, y - 10, khung / w)
            s = min(khung / w, khung / h) * CO.get(v.get("co", "to"), 1) * (1.12 if w > h * 1.9 else 1)
            mood = v.get("mood") or ("gian" if B.But.mem and v["loai"] in XAU and not v.get("cam") else "")
            mood = mood if t < d["doi"] or not v.get("mood2") else v["mood2"]
            f0 = lambda m, tt, tk: f(m, tt, tk if v.get("thoai") else 0) + (cam(w, h) if v.get("cam") else "")  # noqa: E731
            if d["phu"] in (3, 4):
                return self._dan(d, f0, s, t, talk, mood)
            dx, dy, r, k = self._dong(v, t, d["vao"], d["k"] * 2)
            if v.get("cu_dong") == "bay_vao":
                dx -= (1 - em(qua / .5)) * (900 if x <= 540 else -900)
            elif v.get("cu_dong") == "roi":
                dy -= (1 - nay(qua / .55)) * 900
            elif v.get("cu_dong") == "tan_cong":
                kk = abs(sin(t * 4)) * .4
                dx, dy = (540 - x) * kk, (900 - y) * kk * .5
            if v.get("cu_dong") in ("bay_vao", "roi"):
                hien = 1 if d["het"] is None or t < d["het"] else hien
            than = f0(mood, t + d["k"] * .7, talk)
            if v.get("kinh_lup"):
                than, s = kinh_lup(than, w, h), khung / 700
            elif not self.c["nen"] in ("tia_sang", "cham_bi", "den_roi", "ban_dem") and not v.get("cu_dong") in ("troi", "nhay") and d["phu"] == 0:
                out0 = B.g(bong(w * .44, h * .5 + 14), x + dx, y, s * hien)
                return out0 + B.g(than, x + dx, y + dy, s * k * hien, r)
            out = B.g(than, x + dx, y + dy, s * k * hien, r)
        return out

    def _dan(self, d, f, s, t, talk, mood):
        """Một đàn cùng loại: vây quanh hình chính (3) hoặc xếp đầy khung (4)."""
        v, out, so = d["v"], "", d["v"]["so_luong"] if d["v"].get("so_luong") else 3
        for j in range(so):
            qua = t - d["vao"] - j * .09
            if qua < 0:
                continue
            hien = nay(qua / .3)
            if d["het"] is not None and t > d["het"] + j * .05:
                hien *= max(0, 1 - (t - d["het"] - j * .05) / .22)
            if d["phu"] == 3:
                a = -pi / 2 + (j + .5) / so * 2 * pi
                gan = 1 - (.24 * abs(sin(t * 3.4 + j)) if v.get("cu_dong") == "tan_cong" else 0)
                x, y = d["x"] + math.cos(a) * 385 * gan, d["y"] - 30 + sin(a) * 440 * gan
            else:
                cot = 2 if so < 5 else 3
                hang = math.ceil(so / cot)
                trong = min(cot, so - j // cot * cot)
                x, y = 540 + (j % cot - (trong - 1) / 2) * (430 if cot == 2 else 310), d["y"] + (j // cot - (hang - 1) / 2) * (400 if cot == 2 else 330)
            dx, dy, r, k = self._dong({**v, "cu_dong": "" if v.get("cu_dong") in ("bay_vao", "roi", "tan_cong") else v.get("cu_dong", "")}, t, d["vao"], j * 1.7)
            out += B.g(f(mood, t + j * .6, talk), x + dx * .6, y + dy, s * k * hien * (.9 + .2 * B.rnd(j)), r + (B.rnd(j + 3) - .5) * 16)
        return out

    def _so_sanh(self, t, talk):
        out = ""
        for k, q in enumerate(self.c["so_sanh"]):
            qua = t - self.dau - k * min(.45, (self.cuoi - self.dau) * .25)
            mau = "#26b36a" if q["dung"] else "#f0384f"
            s = B.hop(-232, -400, 464, 800, 44, "#ffffff", 10) + B.hop(-212, -380, 424, 560, 30, B.nhat(mau, .78), 0)
            v = q["hinh"]
            mood = v.get("mood") or ("vui" if q["dung"] else "buon")
            if v["loai"] == "nguoi":
                s += '<svg x="-212" y="-380" width="424" height="560" viewBox="-300 -330 600 792">' + B.nguoi(v["kieu"], mood, t + k, 0, v.get("tay", "buong"), ao=v.get("mau")) + "</svg>"
            else:
                f, w, h = _vat(v, self.kho["ve"])
                s += B.g(f(mood, t + k, 0), 0, -100, min(340 / w, 420 / h), sin(t * 2 + k) * 2)
            s += B.g(B.dau_dung() if q["dung"] else B.dau_sai(), 0, 186, .56 * nay((qua - .25) / .3))
            if q["chu"]:
                a = _hai_dong(q["chu"], 400, 58)
                s += "".join(B.chu(x, 0, (330 if len(a[0]) == 1 else 304) + j * a[1] * 1.05, a[1], B.dam(mau, .3)) for j, x in enumerate(a[0]))
            out += B.g(s, 285 + k * 510, 880, .97 * nay(.35 + qua / .35) if qua > 0 else 0, -1.5 + k * 3)
        return out

    def phong(self, t) -> float:
        """Máy quay tiến hoặc lùi rất chậm suốt cảnh."""
        k = (t - self.dau) / max(.1, self.cuoi - self.dau)
        return 1 + (.06 * k if self.i % 2 == 0 else .06 * (1 - k))

    def _san_pham(self, t, talk):
        """Ảnh thật của sản phẩm, luôn là hình lớn nhất cảnh và không bị vẽ lại."""
        c, n = self.c, self.c["sp"]
        uri, w, h, khung = self.kho["anh"][c.get("anh", 0) % len(self.kho["anh"])]
        qua, y = t - self.dau, 860
        if B.But.mem and n != "ra_mat" and n != "keu_goi":
            return self._sp_to(t, qua, uri, w, h, khung)
        if n == "nhieu":
            out, s = "", min(290 / w, 430 / h)
            for j in range(6):
                k = nay((qua - j * .1) / .32)
                out += B.g(bong(w * .4, h / 2 + 8) + _anh_sp(uri, w, h, khung), 210 + j % 3 * 330, 700 + j // 3 * 490 + sin(t * 2 + j) * 8, s * k, (B.rnd(j) - .5) * 9)
            return out
        if n in ("canh_vat", "dien"):
            to = n == "canh_vat"
            s = min(((460 if to else 300) / w), ((780 if to else 460) / h))
            x0, y0 = (300, 930) if to else (865, 1500)
            return B.g(bong(w * .42, h / 2 + 8), x0, y0, s) + B.g(_anh_sp(uri, w, h, khung), x0, y0 + sin(t * 2.2) * 7, s * nay(.4 + qua / .35), sin(t * 1.4) * 1.5)
        if n == "keu_goi":
            be = B.But.mem and self._ngang()
            s = min(880 / w, 520 / h) if be else min((560 if B.But.mem else 470) / w, (860 if B.But.mem else 760) / h)
            sp = _anh_sp(uri, w, h, khung)
            x0, y = (540, 740) if be else (305, y)
            out = B.g(B.HIEU_UNG["lap_lanh"][0](t, 330), x0, y) + ("" if khung == "cat" else B.g(bong(w * .42, h / 2 + 8), x0, y, s)) + B.g(sp, x0, y + sin(t * 2.4) * 8, s * nay(.5 + qua / .35))
            out += B.g(B.nguoi(self.kho.get("nguoi", "nu"), "cuoi", t, talk, "chi_san_pham"), 815, (1290 if be else 1010) + (1 - em(qua / .4)) * 500, .74 if be else .82)
            k = nay((qua - .35) / .35) * (1 + .035 * sin(t * 8))
            nut = M.nut("BẤM GIỎ HÀNG") if B.But.mem else B.nhan("BẤM GIỎ HÀNG", 84, "do", 760)[0] + B.g(B.gio_hang("#ffd23f"), 0, -150, .5, sin(t * 6) * 5)
            return out + B.g(nut, 440 if be else 500, 1500 if be else 1440, k)
        to = n == "can_canh"
        s = min((760 if to else 900 if B.But.mem else 640) / w, (880 if to else 800) / h) * (1 + .05 * em(qua / 3))
        buc = "" if to else B.el(540, 1318, 370, 74, "#ffffff") + B.hop(170, 1318, 740, 64, 0, "#ffffff", 0) + B.el(540, 1382, 370, 74, B.nhat("#e9e2f5", .1)) + B.el(540, 1318, 370, 74, "#ffffff")
        if B.But.mem and not to and w * s > 700:   # sản phẩm bè ngang thì bục cũng phải rộng ra
            buc = B.g(buc, 540 * (1 - w * s / 640), 0, sx=w * s / 640)
        cy = y + 20 if to else 1322 - h * s / 2
        rot = (1 - em(qua / .5)) * -700 if n == "ra_mat" else 0
        sang = "".join(f'<circle r="{r}" fill="#ffffff" opacity=".16"/>' for r in (520, 430, 340))
        out = B.g(sang, 540, 860, 1 + .03 * sin(t * 2)) + buc
        out += B.g(B.HIEU_UNG["lap_lanh"][0](t, 430, 10), 540, 840)
        return out + B.g(_anh_sp(uri, w, h, khung), 540, cy + rot + (sin(t * 2.2) * 7 if to else 0), s * (1 if n == "ra_mat" else nay(.5 + qua / .35)), (sin(t * 1.4) * 1.2 if to else 0))

    def _sp_to(self, t, qua, uri, w, h, khung) -> str:
        """Kiểu mềm: ảnh thật chiếm phần lớn khung hình ở mọi cảnh sản phẩm."""
        n, sp, ngang = self.c["sp"], _anh_sp(uri, w, h, khung), w > .8 * h
        chan = "" if khung == "cat" else bong(w * .42, h / 2 + 8)
        if n == "nhieu":
            cho = [(290 + j % 2 * 500, 640 + j // 2 * 320) for j in range(6)] if ngang else [(200 + j % 3 * 340, 740 + j // 3 * 510) for j in range(6)]
            s = min(470 / w, 290 / h) if ngang else min(320 / w, 480 / h)
            return "".join(B.g(chan + sp, x, y + sin(t * 2 + j) * 8, s * nay((qua - j * .1) / .32), (B.rnd(j) - .5) * (0 if khung == "cat" else 7)) for j, (x, y) in enumerate(cho))
        nhun = sin(t * 2.2) * 7
        if n == "can_canh":
            s = min(960 / w, 910 / h) * (1 + .05 * em(qua / 3))
            sang = "".join(f'<circle r="{r}" fill="#ffffff" opacity=".16"/>' for r in (520, 430, 340))
            return B.g(sang, 540, 940, 1 + .03 * sin(t * 2)) + B.g(B.HIEU_UNG["lap_lanh"][0](t, 430, 10), 540, 900) + B.g(chan + sp, 540, 940 + nhun, s * nay(.5 + qua / .35), sin(t * 1.4) * 1.2)
        if any(v["loai"] == "nu_cuoi" for v in self.c.get("hinh") or []):   # gương mặt phủ kín khung: sản phẩm đứng góc dưới, chừa miệng
            x, y, s = 805, 1500, min(500 / w, 560 / h)
        elif ngang:
            x, y, s = 540, 1085, min(920 / w, 620 / h)
        else:
            x, y, s = 320, 940, min(570 / w, 960 / h)
        return B.g(chan, x, y, s) + B.g(sp, x, y + nhun, s * nay(.4 + qua / .35), sin(t * 1.4) * (.6 if ngang else 1.2))

    def ve(self, t, talk, logo="", trong=False) -> str:
        """trong: không vẽ phần nền đứng yên. logo: ở cảnh sản phẩm thì nằm sau sản phẩm, để không che nhãn."""
        c = self.c
        qua, z = t - self.dau, self.phong(t)
        rung = (sin(t * 71) * 9, sin(t * 59) * 9) if c.get("rung") and qua < .5 else (0, 0)
        m = B.MAU.get(c.get("mau") or "")
        nen = B.g(M.nen(c["nen"], c.get("mau") or "", t, trong) if B.But.mem else B.NEN[c["nen"]][0](t, m), 540 * (1 - (1 + (z - 1) * .5)), 960 * (1 - (1 + (z - 1) * .5)), 1 + (z - 1) * .5)
        sau = truoc = ""
        for q in c.get("hieu_ung") or []:
            if c.get("sp") and q == "lap_lanh":
                continue   # cảnh sản phẩm đã có sẵn
            s = B.HIEU_UNG[q][0](t)
            s = B.g(s, 540, 860)
            if q in ("lap_lanh", "gio", "tim_bay", "phao_giay") and not c.get("sp"):   # không che nhãn sản phẩm
                truoc += s
            else:
                sau += s
        if c.get("sp"):
            canh = "".join(self._mot(d, t, talk) for d in self.dien) if c["sp"] in ("canh_vat", "dien") else ""
            if B.But.mem and self._ngang() and any(v["loai"] == "nguoi" for v in c.get("hinh") or []) and canh:   # người đứng sau sản phẩm bè ngang: không để lộ chân bên dưới
                canh = f'<clipPath id="sausp"><rect x="-100" y="-100" width="1280" height="1240"/></clipPath><g clip-path="url(#sausp)">{canh}</g>'
            giua = (canh + logo if c["sp"] == "dien" else logo + canh) + self._san_pham(t, talk)
        elif c.get("so_sanh"):
            giua = self._so_sanh(t, talk)
        else:
            giua = "".join(self._mot(d, t, talk) for d in sorted(self.dien, key=lambda d: (d["v"]["loai"] != "nguoi", d["phu"])))
        out = nen + B.g(sau + giua + truoc, 540 * (1 - z) + rung[0], 900 * (1 - z) + rung[1], z)
        for d in self.dien:
            if d["v"].get("thoai") and t > d["vao"] + .2:
                out += self._thoai(d, t)
        for t0, t1, q in self.nhan:
            if t0 <= t < t1:
                s = nay((t - t0) / .28)
                nh = (M.nhan(q["chu"], 78, q["kieu"], 600 if self._goc() else 940) if B.But.mem else B.nhan(q["chu"], 104 if len(q["chu"]) < 13 else 88, q["kieu"], 900))[0]
                out += B.g(nh, 330 if B.But.mem and self._goc() else 540, 1500 if B.But.mem else 1425, s * (1 + .012 * sin(t * 6)), 0 if B.But.mem else -3 if self.i % 2 else 2.5)
        return out

    def _thoai(self, d, t):
        x, y, v = d["x"], d["y"], d["v"]
        cao = 262 * d["khung"] if v["loai"] == "nguoi" else d["khung"] * .5
        mot = len(self.dien) == 1
        s = B.bong_thoai(v["thoai"], 60 if mot else 50)
        r = max(B.rong_chu(v["thoai"], 60 if mot else 50) / 2 + 60, 150)
        cx = x if mot else min(1040 - min(r, 480), max(40 + min(r, 480), x))
        return B.g(s, cx + (60 if mot else 0), max(500, y - cao - 105), nay((t - d["vao"] - .2) / .28), sin(t * 2) * 1.2)


def cam(w, h) -> str:
    r = max(w, h) * .56
    k = r * .7
    v = f'<circle r="{r:.0f}" fill="none"/><path d="M{-k:.0f} {-k:.0f}L{k:.0f} {k:.0f}"/>'
    return (f'<g stroke="{B.MUC}" stroke-width="{r * .26:.0f}" fill="none">{v}</g>' if B.But.vien else "") + f'<g stroke="#f0384f" stroke-width="{r * .17:.0f}" fill="none">{v}</g>'


def kinh_lup(than, w, h) -> str:
    s = 430 / max(w, h)
    return (f'<path d="M190 200L330 350" stroke="{B.MUC}" stroke-width="86" stroke-linecap="round"/><path d="M200 210L326 346" stroke="#c98a4b" stroke-width="60" stroke-linecap="round"/>'
            '<clipPath id="lup"><circle r="262"/></clipPath><circle r="262" fill="#e9f8ff"/>' + f'<g clip-path="url(#lup)">{B.g(than, 0, 0, s)}</g>'
            + f'<circle r="272" fill="none" stroke="{B.MUC}" stroke-width="44"/><circle r="272" fill="none" stroke="#ffd23f" stroke-width="26"/>' + B.day("M-196 -84Q-164 -170 -84 -196", "#ffffff", 20))


def _anh_sp(uri, w, h, khung) -> str:
    """Ảnh thật giữ nguyên. Ảnh không tách nền thì nằm trong khung bo góc."""
    if khung == "cat":   # ảnh nguồn bị che hoặc cắt mất phần đáy: cho đứng sau thành một cái kệ, không để lộ vết cắt
        r, cao = w * 1.1, max(h * .13, w * .07)
        y = h / 2 - cao * .38
        return (anh(uri, w, h) + f'<ellipse cx="0" cy="{y + cao * 1.08:.0f}" rx="{r * .5:.0f}" ry="{cao * .22:.0f}" fill="#2b1140" opacity=".2"/>'
                '<linearGradient id="ke" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#d9d2ea"/></linearGradient>'
                f'<rect x="{-r / 2:.0f}" y="{y:.0f}" width="{r:.0f}" height="{cao:.0f}" rx="{cao * .3:.0f}" fill="url(#ke)"/><rect x="{-r / 2 + cao * .2:.0f}" y="{y + cao * .1:.0f}" width="{r - cao * .4:.0f}" height="{cao * .12:.0f}" rx="{cao * .06:.0f}" fill="#ffffff"/>')
    if not khung:
        return anh(uri, w, h)
    b = max(w, h) * .03
    return (f'<rect x="{-w / 2 - b:.0f}" y="{-h / 2 - b:.0f}" width="{w + 2 * b:.0f}" height="{h + 2 * b:.0f}" rx="{b * 2.2:.0f}" fill="#fff" stroke="{B.MUC}" stroke-width="{b * .5:.0f}"/>'
            f'<clipPath id="khung"><rect x="{-w / 2}" y="{-h / 2}" width="{w}" height="{h}" rx="{b * 1.4:.0f}"/></clipPath><g clip-path="url(#khung)">{anh(uri, w, h)}</g>')


def _hai_dong(s: str, rong: float, size: float) -> tuple:
    words = s.split()
    cut = [(words[:k], words[k:]) for k in range(1, len(words))]
    a = [s]
    if B.rong_chu(s, size) > rong and cut:
        a = [" ".join(q) for q in min(cut, key=lambda q: max(B.rong_chu(" ".join(z), size) for z in q))]
    return a, min(size, size * rong / max(B.rong_chu(x, size) for x in a))


# --- phụ đề -----------------------------------------------------------------------

TU_GHEP = set("""vi khuan|san pham|gio hang|soi vai|mo hoi|dau mo|kho chiu|thu pham|sinh soi|may giat|nuoc xa|nuoc giat|bot giat|da day|tieu hoa|mat ong|thuc an|mui hoi|da mat|da dau|kem chong|chong nang|cham soc|nguyen nhan|bong bong|dien thoai|suc khoe|qua dem|ve sinh|nam moc|am uot|hien tuong|buoi sang|buoi toi|xuong khop|mat ngu|giac ngu|ban chai|kem danh|danh rang|rua chen|nha bep|bon cau|con nit|tre em|tu nhien|thanh phan|cong dung|huong dan|bao quan|huong thom|diu nhe|don gian|thoai mai|kho thoang|thong thoang|binh thuong|xem ky|mang bam|ke rang|thoi quen|con lai|bui ban|bui min""".split("|"))


def cat_phu_de(words: list, rong: float = 900, size: float = 78, nhieu: int = 6) -> list:
    """Từng cụm vừa một dòng; ngắt ở dấu câu, không để cụm cuối còn một chữ lẻ."""
    cau, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.!?…,;:]$", w["text"]):
            cau.append(cur)
            cur = []
    if cur:
        cau.append(cur)
    out = []
    for c in cau:
        tong = B.rong_chu(" ".join(w["text"] for w in c), size)
        so = max(1, math.ceil(tong / rong), math.ceil(len(c) / nhieu))
        i = 0
        for k in range(so):
            n = math.ceil((len(c) - i) / (so - k))
            if 1 < n < len(c) - i and bot_dau(c[i + n - 1]["text"] + " " + c[i + n]["text"]) in TU_GHEP:
                n -= 1   # "vi | khuẩn": đẩy cả từ sang dòng sau
            if n:
                out.append(c[i:i + n])
            i += n
    return out


def phu_de(cum: list, bat_dau: list, t: float) -> str:
    i = bisect.bisect_right(bat_dau, t + .04) - 1
    if i < 0 or t > cum[i][-1]["end"] + .5:
        return ""
    if B.But.mem:
        return M.phu_de(cum[i], t)
    c, size = cum[i], 78.0
    chu = [w["text"].strip().rstrip(",;:.…") if k == len(c) - 1 else w["text"] for k, w in enumerate(c)]
    size = min(size, size * 960 / max(1, B.rong_chu(" ".join(chu), size)))
    cach, x, vien, mat = B.rong_chu(" ", size), 540 - B.rong_chu(" ".join(chu), size) / 2, "", ""
    dang = max((k for k, w in enumerate(c) if w["start"] <= t + .04), default=0)
    for k, s in enumerate(chu):
        r = B.rong_chu(s, size)
        mau = "#ffe03a" if k == dang else "#ffffff"
        if B.But.vien:
            vien += B.chu(s, x, 296, size, B.MUC, "start", f'stroke="{B.MUC}" stroke-width="20" stroke-linejoin="round"')
        mat += B.chu(s, x, 296, size, mau, "start")
        x += r + cach
    if not B.But.vien:
        r = B.rong_chu(" ".join(chu), size)
        vien = f'<rect x="{540 - r / 2 - 34:.0f}" y="216" width="{r + 68:.0f}" height="112" rx="30" fill="#231a35" opacity=".86"/>'
    return vien + mat


# --- cả video ----------------------------------------------------------------------

class Phim:
    def __init__(self, plan: dict):
        B.But.vien, B.But.mem = plan.get("kieu") not in ("phang", "mem"), plan.get("kieu") == "mem"
        if B.But.mem:   # chuyển cảnh êm: trượt hoặc mờ dần
            for c in plan["canh"]:
                c["chuyen"] = {"quet": "truot", "tron": "mo"}.get(c["chuyen"], c["chuyen"])
        self.plan, self.dai = plan, plan["dai"]
        kho = {"anh": [], "ve": {}, "nguoi": plan.get("nguoi", "nu")}
        for p in plan["anh"]:
            kho["anh"].append((*uri(p["file"], 1000, p.get("khung", False)), p.get("khung", False) or ("cat" if cat_day(p["file"]) else False)))
        for ten, f in (plan.get("ve") or {}).items():
            kho["ve"][ten] = uri(f, 700)
        self.canh = [Canh(c, i, plan, kho) for i, c in enumerate(plan["canh"])]
        self.moc = [c.dau for c in self.canh]
        self.cum = cat_phu_de(plan["words"], 1240, M.CO_CHU, 9) if B.But.mem else cat_phu_de(plan["words"])
        self.cum0 = [c[0]["start"] for c in self.cum]
        self.logo = None
        if plan.get("assets") and plan.get("logo"):   # logo là của kênh truyện, còn video bán hàng đăng kênh riêng nên mặc định không gắn
            import logo
            if m := logo.mark(plan["assets"]):
                import io
                buf = io.BytesIO()
                m[0].save(buf, "PNG")
                self.logo = (m, "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())

    def chuan_bi(self):
        self.khung(0)

    def su_kien(self) -> list:
        out = [e for c in self.canh for e in c.sk]
        return out + [(c.dau - .08, "vut") for c in self.canh[1:] if c.c["chuyen"] != "cat"] + [(c.dau, "pop") for c in self.canh[1:] if c.c["chuyen"] == "cat"]

    def noi(self, t) -> float:
        e, k = self.plan["env"], int(t * 100)
        return min(1, max(e[max(0, k - 2):k + 3], default=0) * 1.1) if e else 0

    def anh(self, f: int):
        """Khung hình f dạng mảng RGB, cho kiểu mềm: nền đứng yên lấy sẵn trong bộ nhớ, chỉ vẽ phần cử động rồi ghép lên."""
        import cv2
        import numpy as np

        c = self.canh[max(0, bisect.bisect_right(self.moc, f / FPS) - 1)]
        roi = f / FPS - c.dau >= XT or c.c["chuyen"] == "cat" or c is self.canh[0]
        im = cv2.imdecode(np.frombuffer(anh_khung(self.khung(f, roi)), np.uint8), cv2.IMREAD_UNCHANGED)
        if not roi or im.shape[2] == 3:
            return cv2.cvtColor(im, cv2.COLOR_BGRA2RGB if im.shape[2] == 4 else cv2.COLOR_BGR2RGB)
        z = 1 + (c.phong(f / FPS) - 1) * .5
        nen = cv2.warpAffine(M.mang_nen(c.c["nen"], *M.mau_nen(c.c["nen"], c.c.get("mau") or "")), np.float32([[z, 0, 540 * (1 - z) - 90 * z], [0, z, 960 * (1 - z) - 90 * z]]), (W, H), flags=cv2.INTER_LINEAR)
        a = cv2.cvtColor(im[..., 3], cv2.COLOR_GRAY2RGB)
        return cv2.add(cv2.multiply(cv2.cvtColor(im, cv2.COLOR_BGRA2RGB), a, scale=1 / 255), cv2.multiply(nen, 255 - a, scale=1 / 255))

    def khung(self, f: int, trong: bool = False) -> str:
        t = f / FPS
        i = max(0, bisect.bisect_right(self.moc, t) - 1)
        c, talk = self.canh[i], self.noi(t)
        dau = ""
        if self.logo:
            import logo
            m, u = self.logo
            x, y = logo.place(m, round(t * 30), area=(60, 760, 1570, 1800) if B.But.mem else (36, 930, 400, 1250))  # chừa phụ đề, cột nút bên phải; kiểu mềm thì ở dưới hình để không che mặt nhân vật
            dau = anh(u, m[0].width, m[0].height, x, y)
        than = c.ve(t, talk, dau, trong)
        k = (t - c.dau) / XT
        if i and k < 1 and c.c["chuyen"] != "cat":
            cu, e = self.canh[i - 1].ve(t, 0, dau), k * k * (3 - 2 * k)
            than = than.replace('id="', 'id="n')
            than = re.sub(r"url\(#", "url(#n", than)
            if c.c["chuyen"] == "truot":
                than = f'<g transform="translate({-W * e:.0f} 0)">{cu}</g><g transform="translate({W * (1 - e):.0f} 0)"><clipPath id="cc"><rect width="{W}" height="{H}"/></clipPath><g clip-path="url(#cc)">{than}</g></g>'
            elif c.c["chuyen"] == "mo":
                than = f'{cu}<g opacity="{e:.3f}">{than}</g>'
            elif c.c["chuyen"] == "tron":
                than = f'{cu}<clipPath id="cc"><circle cx="540" cy="900" r="{1150 * e:.0f}"/></clipPath><g clip-path="url(#cc)">{than}</g><circle cx="540" cy="900" r="{1150 * e:.0f}" fill="none" stroke="#fff" stroke-width="26"/>'
            else:
                x = -700 + (W + 1400) * e
                than = f'{cu}<clipPath id="cc"><path d="M-900 0H{x + 200:.0f}L{x - 200:.0f} {H}H-900Z"/></clipPath><g clip-path="url(#cc)">{than}</g><path d="M{x - 60:.0f} 0H{x + 420:.0f}L{x + 20:.0f} {H}H{x - 460:.0f}Z" fill="#ffd23f"/><path d="M{x + 330:.0f} 0H{x + 470:.0f}L{x + 70:.0f} {H}H{x - 70:.0f}Z" fill="#ff4d6d"/>'
        tren = phu_de(self.cum, self.cum0, t)
        if self.plan.get("ghi_chu"):
            gy = 432 if B.But.mem else 368
            tren += B.chu(self.plan["ghi_chu"], 540, gy, 30, "#ffffff", more=f'stroke="{B.MUC}" stroke-width="7" stroke-linejoin="round" opacity=".9"') + B.chu(self.plan["ghi_chu"], 540, gy, 30, "#ffffff")
        if not c.c.get("sp"):
            than += dau
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{than}{tren}</svg>'


def cat_day(path: str) -> bool:
    """Ảnh tách nền có được ghi dấu là sản phẩm bị cụt phần đáy không (xem ban_hang_viet.cut_day)."""
    from PIL import Image

    with Image.open(path) as im:
        return im.info.get("day") == "cat"


def uri(path: str, canh: int, nen: bool = False) -> tuple:
    """(ảnh dạng data URI, ngang, cao), thu nhỏ vừa đủ dùng."""
    import io
    from PIL import Image

    im = Image.open(path)
    im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
    if nen and im.mode == "RGBA":   # ảnh gốc trong khung: chỗ trong suốt thành nền trắng như trên trang shop
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("RGB")
    im.thumbnail((canh, canh), Image.LANCZOS)
    buf = io.BytesIO()
    if im.mode == "RGB":
        im.save(buf, "JPEG", quality=93)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(), im.width, im.height
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(), im.width, im.height


def anh_khung(svg: str, rong: int = 0) -> bytes:
    import resvg_py

    return bytes(resvg_py.svg_to_bytes(svg_string=svg, skip_system_fonts=True, font_files=B.FONT_FILES, **({"width": rong} if rong else {})))


def lam_phim(plan: dict):
    """Bộ dựng hình hợp với kiểu của video."""
    if plan.get("kieu") == "truyen":
        from ban_hang_truyen import PhimTruyen
        return PhimTruyen(plan)
    return Phim(plan)


def ve_doan(plan_file: str, a: int, b: int, out: str):
    phim = lam_phim(json.loads(Path(plan_file).read_text(encoding="utf-8")))
    mem = B.But.mem
    vao = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-framerate", str(FPS)] if mem else ["-f", "image2pipe", "-framerate", str(FPS), "-c:v", "png"]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", *vao, "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                           "-pix_fmt", "yuv420p", "-r", str(FPS), "-threads", "1", "-video_track_timescale", "12800", out], stdin=subprocess.PIPE)
    for f in range(a, b):
        ff.stdin.write(phim.anh(f).tobytes() if mem else anh_khung(phim.khung(f)))
        if (f - a) % 10 == 9 or f == b - 1:
            print("+", f - a + 1, flush=True)
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg không ghép được khung hình")


# --- tiếng ---------------------------------------------------------------------------

def tieng_dong(su_kien: list, dai: float, out: str, sr: int = 44100):
    """Tiếng động tự tạo bằng công thức, không dùng file của ai."""
    import wave

    import numpy as np

    y, rng = np.zeros(int((dai + 1.5) * sr)), np.random.default_rng(5)

    def truc(d):
        return np.arange(int(d * sr)) / sr

    def tao(loai):
        if loai == "pop":
            t = truc(.11)
            return np.sin(2 * pi * (380 * t + 2600 * t ** 2)) * np.exp(-t * 34) * .55
        if loai == "bup":
            t = truc(.2)
            return np.sin(2 * pi * (210 * t - 260 * t ** 2)) * np.exp(-t * 17) * .8
        if loai == "vut":
            t = truc(.3)
            n = np.convolve(rng.standard_normal(len(t)), np.ones(9) / 9, "same")
            return n * np.sin(pi * t / .3) ** 2 * .8
        if loai == "ding":
            t = truc(.7)
            return (np.sin(2 * pi * 1319 * t) + .5 * np.sin(2 * pi * 1976 * t)) * np.exp(-t * 7) * .34
        if loai == "sai":
            t = truc(.34)
            return np.sign(np.sin(2 * pi * 150 * t)) * np.exp(-t * 6) * .16 * (t % .17 < .12)
        if loai == "coi":   # còi xe máy, mỗi lần một nốt khác nhau
            d, f = rng.choice([.12, .17, .24]), rng.choice([390, 430, 470, 520])
            t = truc(d)
            return np.convolve(np.sign(np.sin(2 * pi * f * t)) + np.sign(np.sin(2 * pi * f * 1.26 * t)), np.ones(12) / 12, "same") * np.minimum(1, np.minimum(t, d - t) * 90) * .1
        if loai == "tuyt":   # còi cảnh sát
            t = truc(.42)
            return np.sin(2 * pi * (2350 * t + 3 * np.sin(2 * pi * 34 * t))) * np.minimum(1, np.minimum(t, .42 - t) * 60) * .2
        if loai == "dong_co":
            t = truc(1.7)
            return np.convolve(np.sign(np.sin(2 * pi * (62 * t + 9 * t ** 2))) * (.6 + .4 * np.sin(2 * pi * 17 * t)), np.ones(40) / 40, "same") * np.sin(pi * t / 1.7) ** .6 * .2
        if loai in ("do", "rao"):   # đồ đổ ầm xuống; bước chân lao xao
            t = truc(.7 if loai == "do" else 1.2)
            return np.convolve(rng.standard_normal(len(t)), np.ones(60 if loai == "do" else 24) / (60 if loai == "do" else 24), "same") * (np.exp(-t * 6) * (1 + np.sin(2 * pi * 13 * t)) * 2.2 if loai == "do" else np.maximum(0, np.sin(2 * pi * 7 * t)) ** 3 * np.sin(pi * t / 1.2) * .8)
        if loai in ("chum", "phinh"):   # tụt xuống, phình lên
            t = truc(.6)
            f = 900 * np.exp(-t * 2.2) if loai == "chum" else 160 + 700 * t
            return np.sin(2 * pi * np.cumsum(f) / sr) * np.exp(-t * 3 if loai == "chum" else -t * 1.2) * np.minimum(1, (.6 - t) * 20) * .3
        if loai == "buoc":
            t = truc(.07)
            return np.sin(2 * pi * 170 * t) * np.exp(-t * 50) * .5
        if loai == "rinh":   # rón rén: ba nốt trầm
            t = truc(.9)
            return sum(np.where(t > k * .24, np.sin(2 * pi * f * t) * np.exp(-np.maximum(0, t - k * .24) * 11), 0) for k, f in enumerate((196, 185, 175))) * .4
        t = truc(1.1)  # lung_linh
        return sum(np.where(t > k * .08, np.sin(2 * pi * f * t) * np.exp(-np.maximum(0, t - k * .08) * 6), 0) for k, f in enumerate((1047, 1319, 1568, 2093, 2637))) * .16
    truoc = -9
    for t, loai in sorted(su_kien):
        if t < 0 or t > dai or (loai == "pop" and t - truoc < .25):
            continue
        s, i = tao(loai), int(t * sr)
        y[i:i + len(s)] += s[:len(y) - i]
        truoc = t
    pcm = (np.clip(y, -1, 1) * 32767).astype(np.int16)
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(pcm.tobytes())


def ghep_ff(buoc: str, *lenh: str):
    """Chạy ffmpeg. Lỗi thì in nguyên văn vào log, còn người dùng chỉ thấy tên bước hỏng."""
    r = subprocess.run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", *lenh], capture_output=True, text=True, errors="replace", timeout=900)
    if r.returncode:
        print(f"ffmpeg hỏng ở bước {buoc} (mã {r.returncode}): {' '.join(lenh)}\n{r.stderr[-3000:]}", flush=True)
        raise RuntimeError(f"bước {buoc} bị lỗi")


def tron_tieng(giong: str, nhac: str, dong: str, dai: float, out: str):
    # Máy chủ dùng ffmpeg 4.4: sau aresample phải nói rõ kiểu kênh, nếu không nó báo "Cannot select channel layout". Mọi luồng đều có điểm dừng, để không bản nào chạy mãi.
    st = "aformat=sample_rates=44100:channel_layouts=stereo"
    du = f"apad,atrim=duration={dai:.3f}"
    vao, fc = ["-i", giong, "-i", dong], f"[1:a]aresample=44100,volume=0.4,{st},{du}[d];[0:a]aresample=44100,{st},{du}"
    if nhac:
        vao += ["-stream_loop", "-1", "-i", nhac]
        vol = .17 if nhac.endswith(".mp3") else .5
        fc += f",asplit=2[g][k];[2:a]aresample=44100,volume={vol:.2f},{st},atrim=duration={dai:.3f}[n0];[n0][k]sidechaincompress=threshold=0.05:ratio=3:attack=30:release=500[n];[g][d][n]amix=inputs=3"
    else:
        fc += "[g];[g][d]amix=inputs=2"
    fc += f":duration=first:dropout_transition=0:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=44100,{st},afade=t=out:st={dai - .5:.2f}:d=0.5[a]"
    ghep_ff("trộn tiếng", *vao, "-filter_complex", fc, "-map", "[a]", "-t", f"{dai:.3f}", "-c:a", "aac", "-b:a", "160k", out)


def dung(plan: dict, giong: str, nhac: str, out: str, workdir: str, tell=print):
    """Vẽ mọi khung bằng nhiều tiến trình, trộn tiếng, ghép thành out."""
    os.makedirs(workdir, exist_ok=True)
    pf = os.path.join(workdir, "plan.json")
    Path(pf).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    phim, tong = lam_phim(plan), round(plan["dai"] * FPS)
    phim.chuan_bi()   # hỏng gì thì báo lỗi ngay, khỏi đợi các tiến trình vẽ
    tieng_dong(phim.su_kien(), plan["dai"], os.path.join(workdir, "dong.wav"))
    tron_tieng(giong, nhac, os.path.join(workdir, "dong.wav"), plan["dai"], os.path.join(workdir, "tieng.m4a"))
    so = min(int(os.environ.get("SONG_SONG") or 0) or os.cpu_count() or 1, 16, max(1, tong // 40))
    moc = [round(tong * k / so) for k in range(so + 1)]
    lam, t0 = [], time.time()
    for k in range(so):
        log = open(os.path.join(workdir, f"doan{k}.log"), "w", encoding="utf-8")
        lam.append((subprocess.Popen([sys.executable, os.path.abspath(__file__), pf, str(moc[k]), str(moc[k + 1]), os.path.join(workdir, f"doan{k}.mp4")], stdout=log, stderr=subprocess.STDOUT), log))
    try:
        while any(q.poll() is None for q, _ in lam):
            time.sleep(1)
            if any(q.poll() for q, _ in lam):
                break
            xong = sum(int(m[-1]) if (m := re.findall(r"^\+ (\d+)", Path(f.name).read_text(encoding="utf-8"), re.M)) else 0 for _, f in lam)
            tell(xong, tong, time.time() - t0)
        for q, f in lam:
            if q.poll():
                print("Vẽ hình bị lỗi:", Path(f.name).read_text(encoding="utf-8")[-3000:], flush=True)
                raise RuntimeError("bước vẽ hình bị lỗi")
    finally:
        for q, f in lam:
            if q.poll() is None:
                q.kill()
                q.wait()
            f.close()
    ds = os.path.join(workdir, "ds.txt")
    Path(ds).write_text("".join(f"file 'doan{k}.mp4'\n" for k in range(so)), encoding="utf-8")
    ghep_ff("ghép video", "-f", "concat", "-safe", "0", "-i", ds, "-i", os.path.join(workdir, "tieng.m4a"), "-map", "0:v", "-map", "1:a", "-c", "copy", "-movflags", "+faststart", out)


if __name__ == "__main__":
    ve_doan(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
