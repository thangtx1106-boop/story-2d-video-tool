"""Lịch tự động của mục Bán hàng: mỗi ngày tự chọn sản phẩm trong danh sách chờ, viết lời, làm video, hẹn đăng kèm giỏ.

Mỗi giờ đăng là một "khe": lam (tạo thẻ) -> viet -> video -> gui (CreatOK giữ lịch) -> xong | xem (chờ người dùng) | loi.
Hai công tắc riêng, mặc định đều tắt: tu_lam (tự làm video) và tu_dang (tự đăng, người dùng không xem trước).
"""
import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import ban_hang
import creatok
from tiktok_post import VN, TikTokError, when

GIO = {1: ["19:00"], 2: ["11:30", "19:30"], 3: ["11:30", "17:30", "20:30"], 4: ["07:00", "11:30", "17:30", "20:30"], 5: ["07:00", "11:30", "16:00", "19:00", "21:30"]}
LAM_TRUOC = 150 * 60         # bắt đầu làm trước giờ đăng chừng này
SAT = 25 * 60                # còn ít hơn thì không kịp làm, bỏ khe đó
CACH = 90 * 60               # hai giờ đăng cách nhau ít nhất chừng này
NGHI = 3 * 86400             # một sản phẩm không quay lại trước chừng này
BAO_CAO = "22:45"
GIU_THE = 100                # thẻ máy tự tạo đã xong còn giữ
GIU_KHE = 14 * 86400
XONG = ("xong", "xem", "loi")
SAYDI = {k: v for k, v in ban_hang.KY_TU.items()}


def luc(ngay: datetime, gio: str) -> int:
    h, m = map(int, gio.split(":"))
    return int(ngay.replace(hour=h, minute=m, second=0, microsecond=0).timestamp())


class Lich:
    def __init__(self, bot, data: Path, read, write):
        self.b, self.file, self.write = bot, data / "ban_hang_lich.json", write
        self.d = {"lam": False, "dang": False, "gio": list(GIO[2]), "sp": {}, "khe": {}, "nhac": "", "bao": "", **read(self.file, {})}
        self.cv = threading.Condition(threading.RLock())

    def luu(self):
        with self.cv:
            self.write(self.file, self.d)

    # - trang
    def xem(self) -> dict:
        d, gio = self.d, time.time()
        with self.cv:
            tat = list(d["khe"].values())
        khe = [{"at": k["at"], "buoc": k["buoc"], "ten": k.get("ten", ""), "the": k.get("the", ""), "vid": k.get("vid", ""), "loi": k.get("loi", "")}
               for k in sorted(tat, key=lambda k: -k["at"]) if k["at"] > gio - 2 * 86400][:16]
        return {"lam": d["lam"], "dang": d["dang"], "gio": d["gio"], "so": len(d["gio"]), "sp": {i: {"luc": int(x.get("luc", 0)), "tin": x.get("tin", "")} for i, x in d["sp"].items()},
                "khe": khe, "saydi": SAYDI["40"], "mac_dinh": {str(k): v for k, v in GIO.items()}}

    def lam(self, q: dict):
        """Thao tác từ trang."""
        what, ck = q.get("action"), self.b.creatok
        with self.cv:
            d = self.d
            if what == "gio":
                gio = q.get("gio")
                if not isinstance(gio, list) or not 1 <= len(gio) <= 5:
                    raise creatok.CreatOKLoi("Mỗi ngày chọn từ 1 đến 5 video nhé.")
                try:
                    gio = sorted({datetime.strptime(str(g), "%H:%M").strftime("%H:%M") for g in gio})
                except ValueError:
                    raise creatok.CreatOKLoi("Giờ chưa đúng, bạn chọn lại nhé.") from None
                phut = [int(g[:2]) * 60 + int(g[3:]) for g in gio]
                if any((b - a) * 60 < CACH for a, b in zip(phut, [*phut[1:], phut[0] + 1440])) and len(gio) > 1 or len(gio) != len(q["gio"]):
                    raise creatok.CreatOKLoi("Hai giờ đăng cần cách nhau ít nhất 1 tiếng rưỡi, để máy kịp làm và TikTok không coi là đăng dồn.")
                d["gio"] = gio
            elif what == "bat":
                bat, k = q.get("bat") is True, q.get("k")
                if k not in ("lam", "dang"):
                    raise creatok.CreatOKLoi("Thao tác không đúng.")
                if bat and not ck.connected:
                    raise creatok.CreatOKLoi("Bạn kết nối CreatOK trước nhé.")
                if bat and k == "lam" and not d["sp"]:
                    raise creatok.CreatOKLoi("Danh sách chờ đang trống. Bạn chọn vài sản phẩm trước nhé.")
                if bat and k == "dang" and not ck.conf["thu"]:
                    raise creatok.CreatOKLoi("Bạn đăng thử 1 video kèm giỏ trước, thấy lên đúng rồi hãy bật tự đăng nhé.")
                d[k] = bat
            elif what == "chon":                        # thay cả danh sách chờ bằng các mã vừa tích
                ds = q.get("ds")
                if not isinstance(ds, list):
                    raise creatok.CreatOKLoi("Thao tác không đúng.")
                co = {x["id"] for x in ck.conf["sp"]}
                moi = [i for i in dict.fromkeys(map(str, ds)) if i in co or i in d["sp"]]
                d["sp"] = {i: d["sp"].get(i, {"luc": 0, "tin": ""}) for i in moi}
                if not moi:
                    d["lam"] = False
            elif what == "tin":
                x = d["sp"].get(str(q.get("id")))
                if not x:
                    raise creatok.CreatOKLoi("Sản phẩm này không có trong danh sách chờ.")
                x["tin"] = str(q.get("tin") or "").strip()[:ban_hang.TIN_MAX]
            elif what == "bo_khe":                      # bỏ một video sắp làm hoặc đang làm
                k = next((k for k in d["khe"].values() if k["at"] == q.get("at") and k["buoc"] in ("lam", "viet", "video")), None)
                if not k:
                    raise creatok.CreatOKLoi("Video này đã làm xong hoặc đã bỏ rồi.")
                k.update(buoc="loi", loi="bạn đã bỏ", bo=True)
            else:
                raise creatok.CreatOKLoi("Thao tác không đúng.")
            self.luu()
            self.cv.notify_all()

    # - chạy
    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                self.nhip()
            except Exception as e:
                print("Lỗi lịch bán hàng:", type(e).__name__, e, flush=True)
            with self.cv:
                self.cv.wait(20 if any(k["buoc"] not in XONG for k in self.d["khe"].values()) else 60)

    def nhip(self, gio: float | None = None):
        """Một nhịp: mở khe tới giờ, đẩy từng khe thêm một bước, báo cáo cuối ngày."""
        gio = gio or time.time()
        nay = datetime.fromtimestamp(gio, VN)
        with self.cv:
            for m in [m for m, k in self.d["khe"].items() if k["at"] < gio - GIU_KHE and k["buoc"] in XONG]:
                del self.d["khe"][m]
            if self.d["lam"]:
                for ngay in (nay, nay + timedelta(days=1)):
                    for g in self.d["gio"]:
                        at, ma = luc(ngay, g), f"{ngay:%Y-%m-%d} {g}"
                        if SAT <= at - gio <= LAM_TRUOC and ma not in self.d["khe"] and not any(abs(k["at"] - at) < CACH and not k.get("bo") for k in self.d["khe"].values()):
                            self.d["khe"][ma] = {"at": at, "buoc": "lam", "thu": 0}
                            self.luu()
            dang = [(m, k) for m, k in sorted(self.d["khe"].items()) if k["buoc"] not in XONG]
        for _, k in dang:
            cu = json.dumps(k, sort_keys=True)
            try:
                buoc = {"lam": self.b_lam, "viet": self.b_viet, "video": self.b_video, "gui": self.b_gui}[k["buoc"]]
                buoc(k, gio)
            except (ban_hang.LoiBanHang, TikTokError) as e:
                self.hong(k, str(e))
            except Exception as e:
                print("Lỗi một video tự động:", type(e).__name__, e, flush=True)
                self.hong(k, f"máy gặp lỗi {type(e).__name__}")
            if json.dumps(k, sort_keys=True) != cu:
                self.luu()
        self.bao_cao(nay)
        self.don()

    def hong(self, k: dict, vi: str):
        """Dừng khe này và nói cho người dùng biết."""
        vi = vi.strip().replace(" Bạn bấm lại nhé.", "").replace("Chưa làm được: ", "").rstrip(".")
        k.update(buoc="loi", loi=vi[:300])
        self.b.say(f"Video tự động cho giờ {when(k['at'])}" + (f" (\"{k['ten']}\")" if k.get("ten") else "") + f" bị dừng: {vi}.")

    def chon_sp(self, gio: float) -> str:
        """Sản phẩm lâu chưa làm nhất, ngang nhau thì cái bán chạy hơn. Rỗng nếu cái nào cũng vừa làm."""
        ck, dang = self.b.creatok, {k.get("pid") for k in self.d["khe"].values() if k["buoc"] not in XONG}
        ds = [(x.get("luc", 0), -ck.san_pham(i)["ban"], i) for i, x in self.d["sp"].items() if i not in dang and ck.san_pham(i) and gio - x.get("luc", 0) > NGHI]
        return min(ds)[2] if ds else ""

    def b_lam(self, k: dict, gio: float):
        bh, ck = self.b.ban_hang, self.b.creatok
        if k.get("the"):                                 # thẻ mới lập, đang đọc link hoặc tách nền
            x = bh.lay(k["the"])
            if x.get("ban") or any(a.get("ban") for a in x["anh"]):
                return
            with bh.khoa:
                self.du_tin(k, x)
                bh.viet({"id": k["the"]})
            k["buoc"] = "viet"
            return
        pid = k.get("pid") or self.chon_sp(gio)
        if not pid:
            ngay = f"{datetime.fromtimestamp(gio, VN):%Y-%m-%d}"
            k.update(buoc="loi", loi="hết sản phẩm mới để làm", bo=True)
            if self.d["nhac"] != ngay:
                self.d["nhac"] = ngay
                self.b.say("Danh sách chờ hết sản phẩm để làm video mới, vì cái nào cũng vừa làm trong 3 ngày qua. Bạn mở app, mục Bán hàng, tích thêm sản phẩm nhé.")
            return
        k.update(pid=pid, ten=ck.san_pham(pid)["ten"][:80])
        k["the"] = self.the(pid)

    def the(self, pid: str) -> str:
        """Thẻ mới cho lần này. Người dùng đã có thẻ gắn sản phẩm đó thì lấy ảnh và thông tin của thẻ ấy."""
        bh, ck = self.b.ban_hang, self.b.creatok
        with bh.khoa:
            co = [(not x.get("tu_dong"), x["luc"], i) for i, x in bh.sp.items() if x.get("sp_tiktok") == pid and x["anh"] and len(x["thong_tin"]) >= 10 and not x.get("ban")]
            if co:
                i = bh.nhan_ban(max(co)[2])
                bh.sp[i].update(tu_dong=True, luc=time.time())
                tin = self.d["sp"].get(pid, {}).get("tin")
                if tin and max(co)[0] is False:
                    bh.sp[i]["thong_tin"] = tin
                bh.luu(i)
                return i
        sp = ck.san_pham(pid)
        try:
            anh = ck.anh_sp(pid)
        except FileNotFoundError:
            raise creatok.CreatOKLoi("máy không lấy được ảnh sản phẩm từ CreatOK") from None
        tin = self.d["sp"].get(pid, {}).get("tin") or ""
        return bh.tu_gian_hang(pid, sp["ten"], tin, anh, "" if tin else ck.link_sp(pid))

    @staticmethod
    def du_tin(k: dict, x: dict):
        """Trang sản phẩm không đọc được thì chỉ dùng tên đầy đủ trên shop, AI không được nói gì hơn."""
        ten = k.get("ten") or x["ten"]
        if x["ten"] in ban_hang.TEN_TAM:
            x["ten"] = ten[:ban_hang.TEN_MAX]
        if len(x["thong_tin"]) < 10:
            x["thong_tin"] = f"Tên đầy đủ trên shop: {ten}. Shop không đưa thêm thông tin nào khác."
        x["note"] = ""

    def b_viet(self, k: dict, gio: float):
        bh = self.b.ban_hang
        x = bh.lay(k["the"])
        if x.get("ban"):
            return
        if not x["dong"]:
            if k["thu"] >= 1:
                return self.hong(k, x.get("note") or "AI chưa viết được lời")
            k["thu"] += 1
            bh.viet({"id": k["the"]})
            return
        with bh.khoa:
            bh.video({"id": k["the"]})
        k.update(buoc="video", thu=0)
        with self.cv:                                    # chỉ tính là đã dùng khi lời đã viết xong
            if k["pid"] in self.d["sp"]:
                self.d["sp"][k["pid"]]["luc"] = gio

    def b_video(self, k: dict, gio: float):
        bh, ck = self.b.ban_hang, self.b.creatok
        x = bh.lay(k["the"])
        if bh.dang_lam(k["the"]):
            return
        if not x.get("vid"):
            if k["thu"] >= 1:
                return self.hong(k, x.get("note") or "video chưa làm được")
            k["thu"] += 1
            bh.video({"id": k["the"]})
            return
        info = self.b.doc_video(x["vid"])
        if not info:                                     # file thông tin ghi sau thẻ vài giây tới vài phút
            k["cho"] = k.get("cho", 0) + 1
            return self.hong(k, "video làm xong nhưng không còn trong máy") if k["cho"] > 45 else None
        k["vid"] = x["vid"]
        if not self.d["dang"] or gio > k["at"] + creatok.TRE or not ck.connected:
            k["buoc"] = "xem"
            vi = "" if not self.d["dang"] else " Video xong trễ quá giờ nên máy không tự đăng." if ck.connected else " CreatOK đang mất kết nối nên máy không tự đăng."
            self.b.say(f"Video \"{info.get('title') or x['ten']}\" đã xong, chờ bạn xem.{vi} Ưng thì mở app, mục Video, bấm đăng kèm giỏ.")
            return
        ck.add(x["vid"], info, k["pid"], at=k["at"])
        k["buoc"] = "gui"

    def b_gui(self, k: dict, gio: float):
        p = self.b.creatok.status(k["vid"])
        if not p:
            k.update(buoc="xem", loi="bạn đã bỏ hẹn đăng")
        elif p["state"] == "done":
            k["buoc"] = "xong"
        elif p["state"] == "error":                      # creatok.py đã nhắn lý do rồi
            k.update(buoc="loi", loi=p.get("error", ""))

    # - báo cáo, dọn
    def bao_cao(self, nay: datetime):
        ngay = f"{nay:%Y-%m-%d}"
        if self.d["bao"] == ngay or f"{nay:%H:%M}" < BAO_CAO:
            return
        dau = luc(nay, "00:00")
        ck, trong = self.b.creatok, lambda t: dau <= t < dau + 86400
        khe = [k for k in self.d["khe"].values() if trong(k["at"]) and not k.get("bo")]
        bai = [p for p in list(ck.posts.values()) if trong(p.get("at") or p.get("luc", 0))]
        self.d["bao"] = ngay
        self.luu()
        if not khe and not bai:
            return
        dang, hong = [p for p in bai if p["state"] == "done"], [k for k in khe if k["buoc"] == "loi"]
        cho = [p for p in bai if p["state"] in creatok.CHO_DANG]
        dong = [f"Báo cáo bán hàng ngày {nay:%d/%m}", f"Video máy tự làm: {sum(bool(k.get('vid')) for k in khe)} trên {len(khe)}", f"Đã đăng kèm giỏ: {len(dang)}"]
        dong += [f"  {p['title']}" + (" (chưa rõ kết quả)" if p.get("unsure") else "") + (f"\n  {p['url']}" if p.get("url") else "") for p in dang]
        if cho:
            dong.append(f"Còn chờ đăng: {len(cho)}")
        if n := sum(k["buoc"] == "xem" for k in khe):
            dong.append(f"Chờ bạn xem: {n}")
        loi = [f"  {(k.get('ten') or 'Video')[:50]}: {k.get('loi') or 'không rõ'}" for k in hong]
        loi += [f"  {p['title']}: {p.get('error')}" for p in bai if p["state"] == "error" and not any(k.get("vid") and ck.posts.get(k["vid"]) is p for k in hong)]
        if loi:
            dong += [f"Bị lỗi: {len(loi)}", *loi]
        con = sum(1 for i, x in self.d["sp"].items() if nay.timestamp() - x.get("luc", 0) > NGHI)
        dong.append(f"Danh sách chờ còn {con} sản phẩm làm được ngay." + (f" Với {len(self.d['gio'])} video một ngày, bạn nên tích thêm." if self.d["lam"] and con < 2 * len(self.d["gio"]) else ""))
        self.b.say("\n".join(dong))

    def don(self):
        """Xoá bớt thẻ cũ máy tự tạo, video và thẻ của người dùng giữ nguyên."""
        bh = self.b.ban_hang
        dung = {k.get("the") for k in self.d["khe"].values() if k["buoc"] not in ("xong", "loi")}
        with bh.khoa:
            cu = sorted((x["luc"], i) for i, x in bh.sp.items() if x.get("tu_dong") and i not in dung and not x.get("ban") and not bh.dang_lam(i))
            for _, i in cu[:-GIU_THE]:
                bh.xoa({"id": i})
