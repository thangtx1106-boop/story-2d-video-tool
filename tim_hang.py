"""Tìm hàng đang bán chạy cho AI bán hàng: lấy các video bán hàng đang hot ở Việt Nam, xem sản phẩm gắn trong đó (số đã bán, hoa hồng, còn hàng),
xếp theo lượt mua, rồi thêm cái được chọn vào trang trưng bày của kênh.

Mọi số đều từ CreatOK. CreatOK không cho biểu đồ 7 ngày như trong app TikTok, nên máy tự ghi số đã bán mỗi ngày để biết cái nào đang tăng.
Lượt tra video hot dùng chung hạn mức mỗi ngày với việc đọc lượt xem (TroLy.xin_luot).
"""
import json
import math
import re
import time
from datetime import datetime, timedelta, timezone

from creatok import CreatOKLoi, do_uong_bo

MUA_IT = 1000                # bán ít hơn thì không coi là hàng nhiều người mua
MOI = 12 * 3600              # danh sách vừa tìm còn dùng lại chừng này
GIU, GIU_NGAY = 60, 14 * 86400
HAN = 80                     # giây cho một lần tìm, hết giờ thì dùng những món đã xem được
XEM = 14                     # số sản phẩm nhiều nhất hỏi thông tin trong một lần tìm
THEM_NGAY = 10               # số sản phẩm nhiều nhất thêm vào trang trưng bày một ngày
TU_THEM = 2                  # chế độ mỗi ngày tự thêm nhiều nhất chừng này


# Mã ngành hàng cấp 1 của TikTok Shop. CreatOK không tìm theo chữ được, chỉ lọc theo ngành.
NGANH = {"thực phẩm và đồ uống": "700437", "đồ gia dụng": "600001", "đồ bếp": "600024", "chăn ga, đồ vải trong nhà": "600154", "điện gia dụng": "600942", "thời trang nữ": "601152", "thời trang nam": "824328",
         "thời trang trẻ em": "802184", "giày dép": "601352", "túi xách, vali": "824584", "phụ kiện thời trang": "605248", "làm đẹp": "601450", "điện thoại, điện tử": "601739", "mẹ và bé": "602284", "đồ chơi": "604206",
         "thể thao, dã ngoại": "603014", "thú cưng": "602118", "sửa nhà, dụng cụ": "604968", "ô tô, xe máy": "605196"}
TET = {2027: (2, 6), 2028: (1, 26), 2029: (2, 13), 2030: (2, 3)}      # mùng 1 Tết Nguyên đán


def con_tet(nay: datetime) -> str:
    """"Tết Nguyên đán 06/02, còn 34 ngày", rỗng khi còn xa."""
    ngay = TET.get(nay.year)
    con = (datetime(nay.year, *ngay).date() - nay.date()).days if ngay else -1
    return f"Mùng 1 Tết Nguyên đán là {ngay[1]:02d}/{ngay[0]:02d}, còn {con} ngày." if 0 <= con <= 75 else ""


def ten_gon(ten: str, dai: int = 48) -> str:
    """Tên ngắn để nói chuyện: bỏ phần trong ngoặc ở đầu, cắt ở chỗ hết chữ."""
    ten = " ".join(re.sub(r"^\s*(?:[\[【(][^\]】)]*[\]】)]\s*)+", "", ten).split()) or ten
    ten = re.split(r"\s+[-|–]\s+|,", ten)[0] if len(ten) > dai else ten
    return ten if len(ten) <= dai else ten[:dai + 1].rsplit(" ", 1)[0]


def cac_video(d) -> list:
    """Mọi mục có sản phẩm gắn kèm, nằm ở đâu trong câu trả lời cũng được."""
    if isinstance(d, list):
        return [v for x in d for v in cac_video(x)]
    if not isinstance(d, dict):
        return []
    return [d] if "video_products" in d else [v for x in d.values() for v in cac_video(x)]


def ma_sp(v: dict) -> list:
    return list(dict.fromkeys(re.findall(r"(?<!\d)\d{15,22}(?!\d)", json.dumps(v.get("video_products")))))


def so(x) -> int:
    try:
        return max(0, int(float(x)))
    except (TypeError, ValueError):
        return 0


def ghi_moc(moc: list, gio: float, ban: int) -> list:
    """Nhớ số đã bán theo ngày, để tính mức tăng."""
    if not ban or moc and gio - moc[-1][0] < 18 * 3600:
        return moc
    return [*moc, [int(gio), ban]][-8:]


def tang(moc: list, ban: int, gio: float) -> int | None:
    """Số đơn mỗi ngày gần đây. None nếu chưa theo dõi đủ một ngày."""
    cu = next((m for m in moc if 18 * 3600 <= gio - m[0] <= 8 * 86400), None)
    return max(0, round((ban - cu[1]) / ((gio - cu[0]) / 86400))) if cu else None


def gon(n: int) -> str:
    return f"{n:,}".replace(",", ".")


class TimHang:
    def __init__(self, tl):
        self.tl, self.b = tl, tl.b
        self.d = tl.d
        for k, v in (("hot", {}), ("hot_ds", []), ("hot_luc", 0), ("them_ngay", ["", 0]), ("tu_tim", True), ("tu_tim_ngay", "")):
            self.d.setdefault(k, v)
        self.d["hot_ds"] = [p for p in self.d["hot_ds"] if p in self.d["hot"] and self.dung_duoc(self.d["hot"][p])]

    def diem(self, x: dict) -> float:
        """Nhiều lượt mua đứng đầu: đơn gần đây rồi tới tổng đã bán. Hoa hồng chỉ cộng thêm chút ít."""
        gan = max((tang(x.get("moc") or [], x["ban"], time.time()) or 0) * 7, x.get("don", 0))
        return 1.5 * math.log10(gan + 1) + math.log10(x["ban"] + 1) + .3 * math.log10(x["tien_hh"] + 1)

    def dung_duoc(self, x: dict) -> bool:
        return x["ban"] >= MUA_IT and x["hh"] > 0 and x.get("con") is not False and not do_uong_bo(x["ten"])

    def ghi(self, pid: str, x: dict, **them):
        cu = self.d["hot"].get(pid, {})
        gio = time.time()
        self.d["hot"][pid] = {**cu, **x, **them, "moc": ghi_moc(cu.get("moc") or [], gio, x["ban"]), "luc": gio}

    def con_moi(self, moi: bool, nganh=(), chu_de: str = "") -> bool:
        """Vừa tìm đúng thứ này rồi, dùng lại được."""
        d = self.d
        return not moi and bool(d["hot_ds"]) and time.time() - d["hot_luc"] < MOI and [chu_de.lower(), sorted(nganh)] == d.get("hot_de", ["", []])

    def tim(self, moi: bool = False, nganh=(), chu_de: str = "", loc=None) -> list:
        """Danh sách mã sản phẩm, nhiều lượt mua đứng trước. Mới tìm xong thì dùng lại để đỡ tốn lượt.
        nganh: mã các ngành cần tìm. loc(ds): giữ lại món hợp dịp chủ kênh nói (chu_de)."""
        ck, gio, d = self.b.creatok, time.time(), self.d
        if not ck.connected:
            raise CreatOKLoi("chưa nối CreatOK. Bạn mở app, mục Bán hàng, bấm Kết nối CreatOK nhé")
        if self.con_moi(moi, nganh, chu_de):
            return d["hot_ds"]
        het, gom, tu = gio + HAN, {}, (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y-%m-%dT00:00:00Z")
        for lan, (trang, ma) in enumerate([(1, m) for m in nganh] or [(1, ""), (2, "")]):
            if not self.tl.xin_luot():
                if not lan:
                    raise CreatOKLoi("hôm nay đã dùng hết lượt tra cứu miễn phí của CreatOK, 7 giờ sáng có lượt mới")
                break
            try:
                r = ck.goi("research", "video", "list", "--region", "VN", "--published-after", tu, "--timezone", "Asia/Ho_Chi_Minh", "--page-size", "10", "--page", str(trang), *(["--product-category-id", ma] if ma else []), timeout=35)
            except CreatOKLoi as e:
                self.tl.het_luot(e)
                print("Tìm hàng, CreatOK báo:", str(e)[:200], flush=True)
                if gom:
                    break
                if nganh and ma != nganh[-1] and e.loai not in ("goi", "auth", "rate_limit") and time.time() < het - 40:
                    continue
                raise
            self.tl.dong_bo_luot(r)
            for v in cac_video(r):
                for pid in ma_sp(v):
                    g = gom.setdefault(pid, {"don": 0, "xem": 0})
                    g["don"] = max(g["don"], so(v.get("total_video_sale_cnt")))
                    g["xem"] = max(g["xem"], so(v.get("total_views_cnt")))
            if len(gom) >= 8 and not nganh:
                break
        xem = 0
        for pid, g in sorted(gom.items(), key=lambda x: (-x[1]["don"], -x[1]["xem"]))[:XEM + 8 * (len(nganh) > 1)]:
            if time.time() > het:
                break
            try:
                x = ck.xem_hang(pid, 15)
                xem += 1
            except CreatOKLoi as e:
                if e.loai in ("auth", "goi", "rate_limit"):
                    if any(d["hot"].get(p, {}).get("luc", 0) >= gio for p in gom):
                        break
                    raise
                continue
            if x:
                self.ghi(pid, x, **g)
        print(f"Tìm hàng: {len(gom)} món trong video hot, xem được {xem}, {time.time() - gio:.0f}s", flush=True)
        if gom and not xem:
            raise CreatOKLoi("CreatOK đang trả lời chậm quá nên chưa xem được món nào, bạn thử lại sau ít phút nhé")
        with self.tl.khoa:
            cu = sorted(d["hot"], key=lambda p: -d["hot"][p]["luc"])
            for p in cu:
                if gio - d["hot"][p]["luc"] > GIU_NGAY or p in cu[GIU:]:
                    del d["hot"][p]
            d["hot_ds"] = sorted((p for p in d["hot"] if self.dung_duoc(d["hot"][p]) and (p in gom or not nganh)), key=lambda p: -self.diem(d["hot"][p]))[:20 if loc else 12]
        if loc and d["hot_ds"]:                # hỏi AI ngoài lúc giữ khoá
            d["hot_ds"] = loc(list(d["hot_ds"]))[:12]
        with self.tl.khoa:
            d["hot_luc"], d["hot_de"] = gio, [chu_de.lower(), sorted(nganh)]
            self.tl.luu()
        return d["hot_ds"]

    def dong(self, pid: str, gon_lai: bool = False) -> str:
        x = self.d["hot"][pid]
        tg = tang(x.get("moc") or [], x["ban"], time.time())
        if gon_lai:
            return f"{x['ten'][:45]}: đã bán {gon(x['ban'])}" + (f", mỗi ngày {gon(tg)} đơn" if tg else f", 1 video hot ra {gon(x['don'])} đơn" if x.get("don") else "") + (f", kiếm {gon(x['tien_hh'])}đ mỗi đơn" if x["tien_hh"] else "")
        return " | ".join(v for v in (x["ten"][:100], f"đã bán {x['ban']}", f"mỗi ngày thêm {tg} đơn" if tg is not None else "", f"một video hot ra {x['don']} đơn" if x.get("don") else "",
                                      f"hoa hồng {x['hh'] / 100:g}%" + (f", {x['tien_hh']}đ mỗi đơn" if x["tien_hh"] else ""), f"giá {x['gia']}" if x["gia"] else "", "đã có trong gian hàng" if self.b.creatok.san_pham(pid) else "") if v)

    def the(self, pid: str) -> str:
        """Chữ dưới ảnh sản phẩm."""
        x, sp = self.d["hot"].get(pid) or {}, self.b.creatok.san_pham(pid)
        s = self.b.creatok.conf.get("so_sp", {}).get(pid) or {}
        ban, hh, tien = x.get("ban") or s.get("ban"), x.get("hh") or s.get("hh"), x.get("tien_hh")
        tg = tang(x.get("moc") or s.get("moc") or [], ban or 0, time.time())
        gia = "Giá: " + " - ".join(gon(so(g)) + "đ" for g in sp["gia"].split(" - ")) if sp.get("gia") and sp.get("tien") == "VND" else f"Giá niêm yết: {x['gia']}" if x.get("gia") else ""
        return "\n".join(v for v in ((sp.get("ten") or x.get("ten") or "Sản phẩm")[:120], gia, f"Đã bán: {gon(ban)}" + (f", mỗi ngày {gon(tg)} đơn" if tg else f", riêng 1 video ra {gon(x['don'])} đơn" if x.get("don") else "") if ban else "",
                                     f"Hoa hồng: {hh / 100:g}%" + (f", khoảng {gon(tien)}đ mỗi đơn" if tien else "") if hh else "") if v)

    def gui_anh(self, ds: list, nut: bool = False):
        """Gửi ảnh từng sản phẩm cho chủ kênh xem. Không lấy được ảnh thì vẫn gửi chữ."""
        ck = self.b.creatok
        for n, pid in enumerate(ds[:5], 1):
            if pid in self.d["hot"] and not self.d["hot"][pid].get("anh") and not ck.san_pham(pid):    # tìm từ bản cũ, chưa nhớ ảnh
                try:
                    self.ghi(pid, ck.xem_hang(pid) or self.d["hot"][pid])
                except CreatOKLoi:
                    pass
            chu = (f"{n}. " if nut else "") + self.the(pid)
            kem = {"reply_markup": {"inline_keyboard": [[{"text": "Làm video này", "callback_data": f"lh:{pid}"}]]}} if nut else {}
            try:
                anh = ck.anh_sp(pid)
            except (FileNotFoundError, OSError):
                anh = b""
            if not anh or not self.b.gui_anh(anh, chu, **kem):
                self.b.say(chu, **kem)

    def bang(self) -> str:
        return "\n".join(f"h{n}. {self.dong(p)}" for n, p in enumerate(self.d["hot_ds"], 1) if p in self.d["hot"]) or "(không có)"

    def lay(self, h) -> str:
        m = re.fullmatch(r"h?(\d+)", str(h).strip().lower())
        if not m or not 1 <= int(m[1]) <= len(self.d["hot_ds"]):
            raise CreatOKLoi(f"không có hàng số {h} trong danh sách vừa tìm")
        return self.d["hot_ds"][int(m[1]) - 1]

    def them(self, ds: list) -> tuple:
        """Thêm vào trang trưng bày. Trả về (mã đã có trong gian hàng, mã TikTok chưa nhận)."""
        ck, nay = self.b.creatok, f"{datetime.now(timezone(timedelta(hours=7))):%Y-%m-%d}"
        ds = list(dict.fromkeys(ds))
        moi = [p for p in ds if not ck.san_pham(p)]
        if moi:
            if self.d["them_ngay"][0] != nay:
                self.d["them_ngay"] = [nay, 0]
            if self.d["them_ngay"][1] + len(moi) > THEM_NGAY:
                raise CreatOKLoi(f"mỗi ngày máy chỉ thêm tối đa {THEM_NGAY} sản phẩm vào trang trưng bày")
            self.d["them_ngay"][1] += len(moi)
            self.tl.luu()
            ck.them_gian(moi)
        with ck.cv:
            for p in moi:
                if p in self.d["hot"] and ck.san_pham(p):
                    x = self.d["hot"][p]
                    ck.dat_ten(p, x["ten"])
                    ck.conf.setdefault("so_sp", {})[p] = {"luc": x["luc"], "hh": x["hh"], "ban": x["ban"], "con": x.get("con"), "moc": x.get("moc") or []}
            ck.luu()
        return [p for p in ds if ck.san_pham(p)], [p for p in ds if not ck.san_pham(p)]

    def nhip(self):
        """Mỗi 5 phút: xem lại số đã bán của một sản phẩm đang theo dõi. Mỗi sáng, nếu bật tự làm: tự tìm và thêm hàng."""
        ck, d, gio = self.b.creatok, self.d, time.time()
        if not ck.connected or ck.ban:
            return
        if gio > d.get("hot_nghi", 0) and (p := next((p for p in d["hot_ds"] if p in d["hot"] and gio - d["hot"][p]["luc"] > 20 * 3600), None)):
            try:
                if x := ck.xem_hang(p):
                    self.ghi(p, x)
                else:
                    d["hot_ds"].remove(p)
            except CreatOKLoi:
                d["hot_nghi"] = gio + 6 * 3600
            self.tl.luu()
        nay = datetime.now(timezone(timedelta(hours=7)))
        if not self.b.lich.d["lam"] or not d["tu_tim"] or nay.hour < 4 or d["tu_tim_ngay"] == f"{nay:%Y-%m-%d}":
            return
        d["tu_tim_ngay"] = f"{nay:%Y-%m-%d}"
        self.tl.luu()
        try:
            self.tim()
            ung = [p for p in d["hot_ds"] if not ck.san_pham(p)]
            if not ung:
                return
            r = self.b.run_task({"task": "tro_ly_hang", "n": TU_THEM, "boi_canh": self.tl.kinh_nghiem() + "\n\nHàng đang nhiều người mua:\n" + self.bang()})
            chon = []
            for h in r.get("h") or []:
                try:
                    if (p := self.lay(h)) in ung:
                        chon.append(p)
                except CreatOKLoi:
                    continue
            co, _ = self.them(chon[:TU_THEM]) if chon else ([], [])
        except CreatOKLoi as e:
            print("Tự tìm hàng chưa được:", str(e)[:200], flush=True)
            return
        if co:
            self.b.lich.lam({"action": "chon", "ds": [*self.b.lich.d["sp"], *co]})
            self.tl.noi("Mình vừa tìm được hàng nhiều người mua, đã thêm vào trang trưng bày và sẽ làm video:\n" + "\n".join(self.dong(p, True) for p in co))
            self.gui_anh(co)
