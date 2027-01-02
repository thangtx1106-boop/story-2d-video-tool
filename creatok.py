"""Đăng video bán hàng lên TikTok kèm giỏ hàng, qua CreatOK (dịch vụ có quyền API của TikTok Shop).

Máy dùng chương trình dòng lệnh chính thức của CreatOK, tải một lần đúng bản đã ghi dưới đây và kiểm tra mã trước khi chạy.
Người dùng tự đăng nhập trong trình duyệt; quyền nằm ở DATA/creatok/ trên VPS, không vào bản sao lưu, không in ra nhật ký.
Một video: gửi file lên -> đổi thành mã video của TikTok Shop -> nộp bài kèm mã sản phẩm và giờ đăng -> hỏi kết quả.
Nộp bài mà không rõ kết quả thì chỉ hỏi lại theo mã riêng của bài, không nộp lại, để kênh không bị đăng hai lần.
"""
import base64
import hashlib
import html
import io
import json
import os
import platform
import re
import signal
import subprocess
import tarfile
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import requests

from tiktok_post import TikTok, TikTokError, caption_of, when

BAN = "1.2.35"
GOI = {"x86_64": ("x64", "6jkeUBiiJ2TF4TTq1vvecEGReP8JsGYPlXQljBxTrVSiLPzm4iA6GJqp3r56vh16J0hrFS2uNCvkwd6laBcHdA=="),
       "aarch64": ("arm64", "NPB3h/Kfz3279gPzzU2UvEbkgRFtqdSF661vHulOCJMtaY1Fx5XgcRSJ2cyYAsIRjVKQVrmzmvVb7Ww0NRSpxQ==")}
TRANG = "https://www.creatok.ai/"
CHO_NHAP = 15 * 60           # chờ người dùng đăng nhập rồi dán địa chỉ
TRE = 90 * 60                # quá giờ hẹn chừng này thì không tự đăng nữa
GIU_BAI = 300                # số bài đã xong còn nhớ
THU = 4                      # số lần thử khi lỗi tạm thời
HOI_TOI_DA = 14
CHO_DANG, XONG = ("wait", "up", "sched", "check"), ("done", "error")
KHONG_RO = "CreatOK chưa báo rõ video đã lên hay chưa. Bạn mở TikTok xem trước, chưa thấy thì hãy đăng lại"


class CreatOKLoi(TikTokError):
    """Lỗi nói thẳng cho người dùng. ro: biết chắc bài chưa được nộp. tam: thử lại được."""

    def __init__(self, text: str, tam: bool = False, ro: bool = True, loai: str = "", ma: str = ""):
        super().__init__(text)
        self.tam, self.ro, self.loai, self.ma = tam, ro, loai, ma


def ten_gio(ten: str) -> str:
    """Tên hiện trên giỏ hàng: tối đa 30 ký tự, chỉ chữ, số và dấu cách."""
    ten = re.sub(r"^\s*(?:[\[【(][^\]】)]*[\]】)]\s*)+", "", ten) or ten      # lời rao trong ngoặc ở đầu
    ten = " ".join(re.sub(r"[^\w\s]|_", " ", ten).split())
    if len(ten) > 30:
        ten = ten[:31].rsplit(" ", 1)[0] if " " in ten[:31] else ten[:30]
    return ten.strip()[:30] or "Xem sản phẩm"


def hop_ten_gio(ngan: str, ten: str) -> str:
    """Tên giỏ AI rút gọn, rỗng nếu không dùng được: quá dài, quá ngắn, hoặc có chữ mà shop không ghi."""
    chu = lambda t: re.findall(r"\w+", unicodedata.normalize("NFC", t).lower())  # noqa: E731
    co, moi = set(chu(ten)), chu(ngan)
    ngan = " ".join(re.sub(r"[^\w\s]|_", " ", unicodedata.normalize("NFC", ngan)).split())
    return ngan if 2 <= len(moi) and len(ngan) <= 30 and all(c in co for c in moi) else ""


KHONG_TEN = "Sản phẩm"        # CreatOK không đưa tên


def ten_trong(x: dict) -> str:
    return str(next((v for k in ("product_name", "title", "name", "product_title") if (v := x.get(k))), KHONG_TEN))



# Đồ uống bổ sung, thuốc: luật bắt quảng cáo phải có lời khuyến cáo và giấy xác nhận của hãng, nên máy không tự chọn.
SK_CHAC = re.compile(r"thực phẩm (chức năng|bảo vệ sức kh|bổ sung)|\b(tpcn|tpbvsk)\b|viên (uống|nhai|sủi|nang|ngậm|bổ)|si ?rô|siro|men vi sinh|lợi khuẩn|probiotic|giảm cân|tăng (cân|chiều cao)|sinh lý|giải rượu|đông trùng|glucosamine|melatonin|bổ (não|gan|thận|máu|khớp)|hỗ trợ (điều trị|tiêu h|giấc ngủ|xương|sinh)", re.I)
SK_NGO = re.compile(r"vitamin|canxi|calcium|\bkẽm\b|omega|\bdha\b|collagen|thuốc|nhân sâm", re.I)
SK_KHONG = re.compile(r"serum|\bkem\b|sữa (rửa|tắm|dưỡng)|mặt nạ|toner|dầu gội|nhuộm|hộp|\btủ\b|\btúi\b|\bson\b|xịt|nước hoa hồng|dưỡng (da|tóc|ẩm)|lăn khử", re.I)
KHUYEN_CAO = "Thực phẩm này không phải là thuốc và không có tác dụng thay thế thuốc chữa bệnh."


def do_uong_bo(ten: str) -> bool:
    """Tên cho thấy đây là thực phẩm chức năng, vitamin uống hoặc thuốc. Mỹ phẩm có vitamin thì không tính."""
    ten = unicodedata.normalize("NFC", ten)
    return bool(SK_CHAC.search(ten) or SK_NGO.search(ten) and not SK_KHONG.search(ten) or re.search(r"vitamin.{0,40}\b\d+ viên|\b\d+ viên", ten, re.I) and SK_NGO.search(ten))


def doc_sp(x: dict):
    """Một sản phẩm CreatOK trả về, rút gọn. None nếu thiếu mã."""
    i = str(x.get("product_id") or "")
    if not re.fullmatch(r"\d{5,30}", i):
        return None
    lo, hi = (str(x.get(k) or "") for k in ("price_min", "price_max"))
    anh = next((u for u in (x.get("image_url"), *(x.get("image_options") or [])) if isinstance(u, str) and u.startswith("https://")), "")
    ban = x.get("sales_count")
    return {"id": i, "ten": " ".join(html.unescape(ten_trong(x)).split())[:300], "anh": anh,
            "gia": " - ".join(dict.fromkeys(v for v in (lo, hi) if v))[:40], "tien": str(x.get("currency") or "")[:5], "ban": ban if isinstance(ban, int) else 0}


def doc_hang(x: dict) -> dict:
    """Một sản phẩm tiếp thị liên kết: tên, giá, hoa hồng (phần vạn), tiền mỗi đơn, số đã bán, còn hàng."""
    def so(v):
        try:
            return float(str(v).split(" - ")[0])      # "13582.80 - 13582.80"
        except ValueError:
            return 0.0
    hh = x.get("commission")
    hh = hh if isinstance(hh, dict) else {"rate": hh}
    ty = int(next((so(v) for k, v in hh.items() if "rate" in k), 0))
    ty = ty if 0 < ty <= 9000 else 0
    tien = so(hh.get("amount"))
    cac = next((c for k in ("sales_price", "original_price") if (c := [v for m in ("minimum_amount", "maximum_amount") if so(v := (x.get(k) or {}).get(m))])), [])
    return {"ten": " ".join(html.unescape(ten_trong(x)).split())[:300], "hh": ty, "tien_hh": int(tien or (so(cac[0]) * ty / 10000 if cac else 0)),
            "gia": " - ".join(dict.fromkeys(f"{int(so(v)):,}đ".replace(",", ".") for v in cac[:1] + cac[-1:])), "ban": int(so(x.get("units_sold"))), "anh": u if (u := str(x.get("main_image_url") or "")).startswith("https://") else "", "con": x.get("has_inventory") if isinstance(x.get("has_inventory"), bool) else None}


def ly_do(e: dict) -> CreatOKLoi:
    """Đổi lỗi của CreatOK thành câu cho người dùng."""
    msg, loai = " ".join(str(e.get("message") or "").split())[:220].rstrip("."), str(e.get("kind") or "")
    ma = str(e.get("reason") or e.get("code") or "")
    ro = not e.get("result_unknown")
    if loai == "auth" or "unauthor" in msg.lower():
        return CreatOKLoi("CreatOK báo máy đã mất quyền đăng nhập, bạn mở mục Bán hàng rồi kết nối lại nhé", ro=ro, loai="auth", ma=ma)
    if re.search(r"\bplan\b|subscri|upgrade|entitle|insufficient.credit|quota", f"{msg} {ma}", re.I):
        return CreatOKLoi(f"CreatOK báo gói hiện tại hoặc hạn mức của bạn chưa cho đăng ({msg})", ro=ro, loai="goi", ma=ma)
    return CreatOKLoi(f"CreatOK báo: {msg or ma or 'lỗi không rõ'}", tam=bool(e.get("retryable") or e.get("retriable") or loai in ("network", "rate_limit")), ro=ro, loai=loai, ma=ma)


class CreatOK:
    def __init__(self, bot, data: Path, videos: Path, read, write):
        self.b, self.nha, self.videos, self.write = bot, data / "creatok", videos, write
        self.file, self.bai_file = data / "creatok.json", data / "creatok_bai.json"
        self.conf = {"on": False, "kenh": None, "ds": [], "sp": [], "sp_luc": 0, "thu": False, **read(self.file, {})}
        self.posts = read(self.bai_file, {})
        self.cv = threading.Condition(threading.RLock())
        self.mot = threading.Lock()       # mỗi lúc chỉ chạy một lệnh, để hai lệnh không cùng đổi mã đăng nhập
        self.ban = self.loi = ""          # việc đang làm ngoài hàng chờ (noi, sp), lỗi lần gần nhất
        self.dn = None                    # lần đăng nhập đang chờ: {url, proc}

    # - giữ dữ liệu
    def luu(self):
        with self.cv:
            self.write(self.file, self.conf)

    def luu_bai(self):
        with self.cv:
            for k in sorted((k for k, p in self.posts.items() if p["state"] in XONG), key=lambda k: self.posts[k].get("luc", 0))[:-GIU_BAI]:
                del self.posts[k]
            self.write(self.bai_file, self.posts)

    @property
    def connected(self) -> bool:
        return bool(self.conf["on"] and self.conf["kenh"])

    def san_pham(self, pid: str) -> dict:
        return next((x for x in self.conf["sp"] if x["id"] == str(pid)), {})

    def ten_sp(self, pid: str) -> str:
        """Tên thật của sản phẩm, danh sách thiếu tên thì hỏi riêng. Rỗng nếu vẫn không biết."""
        sp = self.san_pham(pid)
        if not sp or sp["ten"] != KHONG_TEN:
            return sp.get("ten", "")
        for hoi in (lambda: self.dat_ten(pid, self.xem_hang(pid).get("ten") or KHONG_TEN), self._sp):     # món vừa thêm thì danh sách có khi chưa kịp có tên, chép lại là có
            try:
                hoi()
            except CreatOKLoi as e:
                print("Chưa hỏi được tên sản phẩm:", e, flush=True)
            if (ten := self.san_pham(pid).get("ten") or KHONG_TEN) != KHONG_TEN:
                return ten
        return ""

    def ten_ngan(self, pid: str) -> str:
        """Tên trên giỏ hàng, người mua đọc là biết món gì. AI rút gọn một lần rồi nhớ; AI bận thì cắt tên shop."""
        ten, nho = self.ten_sp(pid) or KHONG_TEN, self.conf.setdefault("gio_ngan", {})
        if cu := nho.get(str(pid)):
            return cu
        try:
            ngan = hop_ten_gio(self.b.tro_ly.ten_gio(ten), ten) if ten != KHONG_TEN else ""
        except Exception as e:
            print("Lỗi rút tên giỏ:", type(e).__name__, flush=True)
            ngan = ""
        if ngan:
            with self.cv:
                nho[str(pid)] = ngan
                self.luu()
        return ngan or ten_gio(ten)

    def dat_ten(self, pid: str, ten: str) -> str:
        with self.cv:
            sp = self.san_pham(pid)
            if sp and sp["ten"] == KHONG_TEN and ten != KHONG_TEN:
                sp["ten"] = ten
                self.luu()
        return ten

    def status(self, vid: str) -> dict:
        p = self.posts.get(vid)
        return {k: p[k] for k in ("state", "at", "url", "error", "unsure", "pid", "sp") if p.get(k)} if p else {}

    def xem(self) -> dict:
        """Cho trang. Không gửi gì bí mật: link đăng nhập chỉ dùng được một lần với lần chờ hiện tại."""
        c = self.conf
        return {"on": self.connected, "nhap": c["on"], "kenh": (c["kenh"] or {}).get("ten", ""), "ds": c["ds"] if c["on"] and not c["kenh"] else [], "sp": [{k: x[k] for k in ("id", "ten", "gia", "tien", "ban")} for x in c["sp"]],
                "sp_luc": int(c["sp_luc"]), "thu": bool(c["thu"]), "ban": self.ban, "loi": self.loi, "url": (self.dn or {}).get("url", ""), "trang": TRANG}

    # - chạy chương trình của CreatOK
    def cli(self) -> str:
        """Đường dẫn chương trình, chưa có thì tải đúng bản BAN và kiểm tra mã."""
        f = self.nha / f"creatok-{BAN}"
        if f.exists():
            return str(f)
        goi = GOI.get(platform.machine())
        if not goi:
            raise CreatOKLoi("máy chủ này không thuộc loại CreatOK hỗ trợ")
        try:
            r = requests.get(f"https://registry.npmjs.org/@creatok/cli-linux-{goi[0]}/-/cli-linux-{goi[0]}-{BAN}.tgz", timeout=(20, 180))
            r.raise_for_status()
        except requests.RequestException as e:
            raise CreatOKLoi(f"chưa tải được chương trình của CreatOK ({type(e).__name__}), bạn thử lại nhé", tam=True) from None
        if base64.b64encode(hashlib.sha512(r.content).digest()).decode() != goi[1]:
            raise CreatOKLoi("chương trình tải về không đúng bản đã kiểm tra nên máy không chạy")
        with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz") as t:
            du = t.extractfile("package/bin/creatok").read()
        self.nha.mkdir(parents=True, exist_ok=True)
        tam = f.with_suffix(".tmp")
        tam.write_bytes(du)
        tam.chmod(0o700)
        tam.replace(f)
        return str(f)

    def env(self) -> dict:
        """Chỉ đưa những biến cần để chạy, không đưa khoá nào khác của bot."""
        nha = self.nha / "nha"
        nha.mkdir(parents=True, exist_ok=True)
        nha.chmod(0o700)
        giu = ("PATH", "LANG", "TMPDIR", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR")
        return {**{k: os.environ[k] for k in giu if k in os.environ}, "HOME": str(nha), "CREATOK_HOME": str(nha / "creatok"), "CREATOK_AUTO_UPDATE": "off"}

    def goi(self, *lenh, timeout: int = 120) -> dict:
        cli = self.cli()
        if not self.mot.acquire(timeout=timeout):      # đang tải một video lên chẳng hạn
            raise CreatOKLoi("CreatOK đang bận việc khác, bạn chờ vài phút nhé", tam=True)
        try:
            try:
                r = subprocess.run([cli, *lenh], env=self.env(), cwd=self.nha, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                raise CreatOKLoi("CreatOK trả lời quá lâu", tam=True, ro=False) from None
            except OSError as e:
                raise CreatOKLoi(f"không chạy được chương trình của CreatOK ({type(e).__name__})") from None
        finally:
            self.mot.release()
        for dong in reversed(r.stdout.strip().splitlines()):
            try:
                got = json.loads(dong)
            except ValueError:
                continue
            if isinstance(got, dict) and "ok" in got:
                break
        else:
            try:
                got = json.loads(r.stdout)
            except ValueError:
                got = None
        if not isinstance(got, dict):
            raise CreatOKLoi("CreatOK trả lời không đọc được", tam=True, ro=False)
        if not got.get("ok"):
            raise ly_do(got.get("error") or {})
        return got.get("data") or {}

    # - kết nối
    def nen(self, viec: str, lam):
        """Chạy một việc lâu ở luồng riêng, trang xem self.ban và self.loi."""
        with self.cv:
            if self.ban:
                raise CreatOKLoi("Máy đang làm việc trước, chờ một chút nhé.")
            self.ban, self.loi = viec, ""

        def chay():
            loi = ""
            try:
                lam()
            except CreatOKLoi as e:
                loi = str(e)
            except Exception as e:
                print("Lỗi CreatOK:", type(e).__name__, flush=True)
                loi = f"máy gặp lỗi {type(e).__name__}"
            with self.cv:
                self.ban, self.loi, self.dn = "", loi, None
        threading.Thread(target=chay, daemon=True).start()

    def noi(self):
        """Bắt đầu đăng nhập: lấy link để người dùng mở, rồi chờ họ dán địa chỉ quay về."""
        self.nen("noi", self._noi)

    def _noi(self):
        cli, han = self.cli(), time.time() + CHO_NHAP
        proc = subprocess.Popen([cli, "auth", "login", "--no-browser"], env=self.env(), cwd=self.nha, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        hen = threading.Timer(CHO_NHAP, lambda: self._dung(proc))
        hen.daemon = True
        hen.start()
        loi = None
        try:
            for dong in proc.stdout:
                if m := re.search(r"https://www\.creatok\.ai/\S*authorize\?\S+", dong):
                    with self.cv:
                        doi = self.dn and self.dn.get("dan")    # CreatOK không nhận mã vừa dán và đưa link mới
                        self.dn = {"url": m[0], "proc": proc}
                        self.loi = "CreatOK chưa nhận địa chỉ vừa dán. Bạn mở lại trang đăng nhập và làm lại một lần nữa nhé" if doi else ""
                elif '"ok"' in dong:
                    try:
                        loi = (json.loads(dong[dong.index("{"):]) or {}).get("error")
                    except ValueError:
                        pass
            proc.wait(timeout=30)
        finally:
            hen.cancel()
            self._dung(proc)
        if time.time() >= han:
            raise CreatOKLoi("hết giờ chờ đăng nhập, bạn bấm Kết nối lại nhé")
        if proc.returncode:
            raise CreatOKLoi("chưa đăng nhập được CreatOK" + (f" ({str(loi.get('message'))[:160]})" if isinstance(loi, dict) else ""))
        with self.cv:
            self.dn, self.loi = None, ""
        if self.goi("auth", "status").get("credential_kind") != "oauth":
            raise CreatOKLoi("CreatOK chưa giữ được đăng nhập, bạn thử lại nhé")
        self._kenh()
        if self.conf["kenh"]:
            self._sp()

    @staticmethod
    def _dung(proc):
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def dan(self, url: str):
        """Địa chỉ 127.0.0.1 người dùng chép từ trình duyệt sau khi đồng ý."""
        url = url.strip()
        with self.cv:
            dn = self.dn
            if not dn:
                raise CreatOKLoi("Lần đăng nhập này đã hết hạn, bạn bấm Kết nối lại nhé.")
            try:
                u = urlsplit(url)
                q = parse_qs(u.query)
                dung = u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost")
            except ValueError:
                q, dung = {}, False
            if not dung or len(url) > 4000 or re.search(r"\s", url):
                raise CreatOKLoi("Chưa đúng địa chỉ. Bạn chép cả dòng bắt đầu bằng http://127.0.0.1 trên thanh địa chỉ nhé.")
            if q.get("error"):
                raise CreatOKLoi("Bạn chưa đồng ý cho kết nối. Mở lại trang đăng nhập rồi bấm đồng ý nhé.")
            if not q.get("code") or q.get("state") != parse_qs(urlsplit(dn["url"]).query).get("state"):
                raise CreatOKLoi("Địa chỉ này thuộc lần đăng nhập khác. Bạn mở lại trang đăng nhập từ nút ở bước 1 nhé.")
            dn["dan"] = True
            try:
                dn["proc"].stdin.write(url + "\n")
                dn["proc"].stdin.flush()
            except OSError:
                raise CreatOKLoi("Lần đăng nhập này đã hết hạn, bạn bấm Kết nối lại nhé.") from None

    def thoi(self):
        """Bỏ lần đăng nhập đang chờ."""
        if self.dn:
            self._dung(self.dn["proc"])

    def _kenh(self):
        ds = [c for c in self.goi("publish", "connection", "list").get("connections") or [] if isinstance(c, dict) and c.get("connection_uid")]
        shop = [c for c in ds if "shop" in str(c.get("platform")).lower()] or ds
        ds = [{"uid": str(c["connection_uid"]), "ten": str(c.get("username") or c.get("display_name") or c.get("remark") or "Kênh TikTok")[:80]} for c in shop]
        if not ds:
            raise CreatOKLoi("tài khoản CreatOK này chưa nối kênh TikTok nào. Bạn nối kênh trong CreatOK trước, rồi bấm Kết nối lại")
        with self.cv:
            cu = (self.conf["kenh"] or {}).get("uid")
            self.conf.update(on=True, chan="", ds=ds, kenh=next((c for c in ds if c["uid"] == cu), None) or (ds[0] if len(ds) == 1 else None))
            self.luu()

    def chon(self, uid: str):
        with self.cv:
            k = next((c for c in self.conf["ds"] if c["uid"] == uid), None)
            if not k:
                raise CreatOKLoi("Kênh này không còn trong CreatOK.")
            self.conf.update(kenh=k, sp=[], sp_luc=0)
            self.luu()
        self.lay_sp()

    def ngat(self):
        """Ngắt: bài đã hẹn trong CreatOK vẫn nằm ở đó nên phải bỏ hẹn trước."""
        with self.cv:
            if any(p["state"] in ("wait", "up", "sched") for p in self.posts.values()):
                raise CreatOKLoi("Còn video đang chờ đăng kèm giỏ. Bạn bỏ hẹn hết rồi ngắt nhé.")
            self.conf.update(on=False, kenh=None, ds=[], sp=[], sp_luc=0)
            self.luu()

        def thoat():
            try:
                self.goi("auth", "logout", timeout=40)
            finally:
                import shutil

                shutil.rmtree(self.nha / "nha", ignore_errors=True)
        self.nen("ngat", thoat)

    # - sản phẩm trong gian hàng
    def lay_sp(self):
        self.nen("sp", lambda: self._sp(True))

    def _sp(self, moi: bool = False):
        """Chép danh sách sản phẩm đăng được. moi: bảo CreatOK lấy lại từ TikTok trước."""
        uid = self.conf["kenh"]["uid"]
        if moi:
            try:
                ma = str(self.goi("publish", "product", "sync", "--connection", uid, "--source", "showcase", "--operation-id", uuid.uuid4().hex).get("tracking_id") or "")
                for cho in (5, 10, 20, 30, 45) if ma else ():
                    time.sleep(cho)
                    if self.goi("publish", "product", "sync-status", "--tracking-id", ma).get("status") not in ("queued", "syncing"):
                        break
            except CreatOKLoi as e:
                if e.loai == "auth":
                    raise
        sp, trang = [], ""
        for _ in range(10):
            got = self.goi("publish", "product", "list", "--connection", uid, "--page-size", "100", *(["--page-token", trang] if trang else []))
            sp += [x for p in got.get("products") or [] if isinstance(p, dict) and (x := doc_sp(p))]
            trang = str(got.get("next_page_token") or "")
            if not trang:
                break
        with self.cv:
            if (self.conf["kenh"] or {}).get("uid") == uid:
                ten = {x["id"]: x["ten"] for x in self.conf["sp"] if x["ten"] != KHONG_TEN}      # tên đã hỏi được thì giữ, kẻo lần chép sau lại mất
                for x in sp:
                    x["ten"] = ten.get(x["id"], KHONG_TEN) if x["ten"] == KHONG_TEN else x["ten"]
                cu = {x["id"]: n for n, x in enumerate(self.conf["sp"])}      # giữ thứ tự cũ, vì AI và người dùng gọi sản phẩm theo số
                self.conf.update(sp=sorted({x["id"]: x for x in sp}.values(), key=lambda x: cu.get(x["id"], len(cu))), sp_luc=time.time())
                self.luu()
        if not sp:
            raise CreatOKLoi("CreatOK chưa thấy sản phẩm nào trong gian hàng của kênh")

    def doc_so_sp(self):
        """Hoa hồng, số đã bán, còn hàng của một sản phẩm chưa có số hoặc số đã cũ. Mỗi lần gọi chỉ hỏi một cái cho nhẹ."""
        so, gio = self.conf.setdefault("so_sp", {}), time.time()
        pid = next((x["id"] for x in self.conf["sp"] if gio - so.get(x["id"], {}).get("luc", 0) > 3 * 86400), None)
        if not pid or not self.connected or self.ban or gio < getattr(self, "nghi", 0):
            return
        try:
            from tim_hang import ghi_moc

            x = self.xem_hang(pid)
        except CreatOKLoi:
            self.nghi = gio + 3600
            return
        with self.cv:
            moc = ghi_moc(so.get(pid, {}).get("moc") or [], gio, x.get("ban", 0))
            so[pid] = {"luc": gio, "hh": x.get("hh", 0), "ban": x.get("ban", 0), "con": x.get("con"), "moc": moc}
            self.luu()

    def xem_hang(self, pid: str, timeout: int = 25) -> dict:
        """Thông tin tiếp thị của một sản phẩm bất kỳ trên TikTok Shop. {} nếu sản phẩm không cho tiếp thị."""
        try:
            r = self.goi("publish", "product", "affiliate", "get", pid, "--connection", self.conf["kenh"]["uid"], timeout=timeout)
        except CreatOKLoi as e:
            if re.search("not.?found|404", f"{e.loai} {e.ma} {e}", re.I):
                return {}
            raise
        return doc_hang(r.get("product") or {})

    def them_gian(self, ds: list):
        """Thêm sản phẩm vào trang trưng bày của kênh rồi chép lại danh sách."""
        uid = self.conf["kenh"]["uid"]
        r = self.goi("publish", "showcase", "add", "--connection", uid, "--operation-id", uuid.uuid4().hex, *(v for p in ds for v in ("--product-id", p)))
        ma = list(dict.fromkeys(re.findall(r'"tracking_ids?": \[?"([^"]+)"', json.dumps(r))))
        for cho in (4, 8, 15, 30) if ma else ():
            time.sleep(cho)
            try:
                x = self.goi("publish", "showcase", "sync-status", *(v for m in ma for v in ("--tracking-id", m)))
            except CreatOKLoi:
                continue
            if not re.search(r'"(queued|syncing|pending|running|processing)"', json.dumps(x), re.I):
                break
        self._sp(True)

    def link_sp(self, pid: str) -> str:
        """Link trang sản phẩm, để đọc thêm mô tả. Rỗng nếu không có."""
        try:
            x = self.goi("publish", "product", "affiliate", "get", pid, "--connection", self.conf["kenh"]["uid"]).get("product") or {}
        except CreatOKLoi:
            return ""
        link = str(x.get("detail_link") or "")
        return link if link.startswith("https://") else ""

    def anh_sp(self, pid: str) -> bytes:
        """Ảnh sản phẩm, tải một lần rồi giữ lại."""
        f, url = self.nha / "anh" / f"{pid}.jpg", self.san_pham(pid).get("anh") or self.b.tro_ly.d["hot"].get(pid, {}).get("anh")
        if f.exists():
            return f.read_bytes()
        if not url:
            raise FileNotFoundError
        from PIL import Image

        try:
            with requests.get(url, timeout=(10, 30), stream=True) as r:
                r.raise_for_status()
                du = b""
                for m in r.iter_content(65536):
                    du += m
                    if len(du) > 15 * 2 ** 20:
                        raise ValueError
            im = Image.open(io.BytesIO(du))
            if im.width * im.height > 60_000_000:
                raise ValueError
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("RGB")
        except (requests.RequestException, OSError, ValueError):
            raise FileNotFoundError from None
        im.thumbnail((1600, 1600))
        f.parent.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=92)
        f.write_bytes(buf.getvalue())
        return buf.getvalue()

    def anh_nho(self, pid: str) -> bytes:
        """Ảnh nhỏ cho trang."""
        f = self.nha / "anh" / f"{pid}-nho.jpg"
        if not self.san_pham(pid):
            raise FileNotFoundError
        if not f.exists():
            from PIL import Image

            im = Image.open(io.BytesIO(self.anh_sp(pid)))
            im.thumbnail((200, 200))
            im.save(f, "JPEG", quality=85)
        return f.read_bytes()

    # - hàng chờ đăng
    def file_gui(self, vid: str) -> Path:
        return self.nha / "gui" / f"{vid}.mp4"

    def add(self, vid: str, info: dict, pid: str, pick: str = "now", at: int = 0, im: bool = False):
        """Xếp video vào hàng chờ đăng kèm giỏ. pick: "now" hoặc giờ người dùng chọn. at: giờ do lịch tự động đặt. im: không nhắn lúc hẹn xong, vì nơi gọi tự tổng kết."""
        self.ten_sp(pid)
        with self.cv:
            if not self.connected:
                raise CreatOKLoi("Chưa kết nối CreatOK. Bạn mở app, vào mục Bán hàng để kết nối.")
            cu = self.posts.get(vid) or {}
            if cu.get("state") in (*CHO_DANG, "done"):
                raise CreatOKLoi("Video này đã đăng hoặc đang chờ đăng kèm giỏ rồi.")
            sp = self.san_pham(pid)
            if not sp:
                raise CreatOKLoi("Sản phẩm này không còn trong gian hàng của kênh. Bạn bấm Cập nhật danh sách rồi chọn lại nhé.")
            src = self.videos / f"{vid}.mp4"
            if not src.exists():
                raise CreatOKLoi("Video này không còn trong máy.")
            at = at or (TikTok.parse_time(pick) if pick not in ("", "now") else 0)
            if at > time.time() + 29 * 86400:
                raise CreatOKLoi("CreatOK chỉ hẹn trước được 29 ngày, bạn chọn ngày gần hơn nhé.")
            g = self.file_gui(vid)            # giữ riêng một bản, kẻo video bị dọn trước khi gửi xong
            g.parent.mkdir(parents=True, exist_ok=True)
            g.unlink(missing_ok=True)
            os.link(src, g)
            title = info.get("title") or "Video"
            self.posts[vid] = {"state": "wait", "title": title, "at": at, "pid": str(pid), "sp": sp["ten"][:120], "gio": ten_gio(sp["ten"]), "kenh": self.conf["kenh"]["uid"],
                               "text": self.mo_ta_bai(title, info.get("post") or {}, sp["ten"]), "im": im, "luc": time.time(), "key": cu["key"] if cu.get("giu_ma") else f"xom-{vid}-{uuid.uuid4().hex[:12]}"}
            self.luu_bai()
            self.cv.notify_all()

    @staticmethod
    def mo_ta_bai(title: str, post: dict, ten: str) -> str:
        """Mô tả bài bán hàng. Chưa có mô tả thì dùng tiêu đề với hashtag mua sắm, không dùng hashtag kể chuyện."""
        post = post if post.get("caption") else {"caption": f"{title}\n\n#meohay #hoathinh #review #muasam #xuhuong"}
        if do_uong_bo(ten) and KHUYEN_CAO not in post["caption"]:
            than, _, the = post["caption"].rpartition("\n\n")
            post = {"caption": f"{than or the}\n{KHUYEN_CAO}" + (f"\n\n{the}" if than else "")}
        return caption_of(title, post)

    def cancel(self, vid: str):
        with self.cv:
            p = self.posts.get(vid) or {}
            if p.get("state") == "wait":      # chưa gửi gì đi
                del self.posts[vid]
                self.file_gui(vid).unlink(missing_ok=True)
                self.luu_bai()
                return
            if p.get("state") != "sched" or p.get("at", 0) <= time.time() + 30:
                raise CreatOKLoi("Video này đang được đăng hoặc đã đăng nên không bỏ hẹn được nữa.")
        try:
            self.goi("publish", "job", "cancel", str(p["job"]), timeout=40)
        except CreatOKLoi as e:
            raise CreatOKLoi(f"Chưa bỏ hẹn được: {e}. Bạn thử lại nhé.") from None
        with self.cv:
            if self.posts.get(vid) is p:
                del self.posts[vid]
                self.luu_bai()

    def start(self):
        with self.cv:
            for p in self.posts.values():
                if p["state"] == "up":        # máy khởi động lại giữa chừng: đã nộp thì chỉ hỏi kết quả, chưa nộp thì gửi lại
                    p.update(state="check", check=0, checks=0) if p.get("nop") else p.update(state="wait")
            self.luu_bai()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            with self.cv:
                vid = next((k for k, p in self.posts.items() if p["state"] == "wait"), None)
                if vid is None:
                    han = min(((p.get("check", 0), k) for k, p in self.posts.items() if p["state"] in ("sched", "check")), default=None)
                    if han is None or han[0] > time.time():
                        self.cv.wait(min(han[0] - time.time(), 3600) if han else None)
                        continue
                    vid = han[1]
                p = self.posts[vid]
                cu = p["state"]
                if cu == "wait":
                    p["state"] = "up"
                    self.luu_bai()
            try:
                moi = self.gui(vid, p) if cu == "wait" else self.hoi(p)
            except CreatOKLoi as e:
                if e.loai == "goi":               # gói không cho đăng: lịch ngừng gửi thêm cho tới khi có bài lên được
                    self.conf["chan"] = str(e)
                    self.luu()
                moi = {"state": "check", "check": time.time() + 30, "checks": 0} if p.get("nop") and not e.ro else {"state": "error", "error": str(e)}
            except Exception as e:
                print("Lỗi đăng qua CreatOK:", type(e).__name__, flush=True)
                moi = {"state": "check", "check": time.time() + 60, "checks": p.get("checks", 0) + 1} if p.get("nop") else {"state": "error", "error": f"máy gặp lỗi {type(e).__name__}"}
            with self.cv:
                if self.posts.get(vid) is not p:
                    continue                  # vừa bị bỏ hẹn
                p.update(moi)
                if p["state"] in ("sched", "check", *XONG):
                    self.file_gui(vid).unlink(missing_ok=True)
                if p["state"] in XONG:
                    for k in ("text", "obj", "fid"):
                        p.pop(k, None)
                if p["state"] == "done" and not p.get("unsure") and (not self.conf["thu"] or self.conf.get("chan")):
                    self.conf.update(thu=True, chan="")   # đã có ít nhất một bài kèm giỏ lên thật
                    self.luu()
                self.luu_bai()
            if p["state"] != cu and p["state"] in ("sched", *XONG):
                try:
                    self.bao(p, cu)
                except Exception as e:
                    print("Lỗi báo kết quả CreatOK:", type(e).__name__, flush=True)

    def bao(self, p: dict, cu: str):
        t = f"\"{p['title']}\" kèm giỏ \"{p['gio']}\""
        if p["state"] == "sched" and p.get("im"):
            return
        if p["state"] == "sched":
            self.b.say(f"Đã hẹn đăng TikTok lúc {when(p['at'])}: {t}. Xem thấy chưa ưng thì mở app, mục Video, bấm Bỏ hẹn.")
        elif p["state"] == "done" and p.get("unsure"):
            self.b.say(f"{KHONG_RO}: {t}.")
        elif p["state"] == "done":
            self.b.say(f"Đã đăng lên TikTok: {t}" + (f"\n{p['url']}" if p.get("url") else "") + ("" if self.conf.get("nhac_gio") else "\nBạn mở video xem giỏ hàng đã hiện đúng sản phẩm chưa nhé."))
            self.conf["nhac_gio"] = True
            self.luu()
        else:
            self.b.say(f"Chưa đăng được {t}: {p['error']}.")

    # - gửi một bài
    @staticmethod
    def lai(viec):
        """Làm lại khi lỗi tạm thời. Chỉ dùng cho các bước chưa đăng gì."""
        for i in range(1, THU + 1):
            try:
                return viec()
            except CreatOKLoi as e:
                if i == THU or not e.tam:
                    raise
            time.sleep(15 * 2 ** i)

    def gui(self, vid: str, p: dict) -> dict:
        f = self.file_gui(vid)
        if not f.exists():
            raise CreatOKLoi("video không còn trong máy")
        if not p.get("obj"):
            a = self.lai(lambda: self.goi("assets", "create", "--type", "video", "--file", str(f), "--purpose", "tiktok_shop_publish", timeout=1200)).get("asset") or {}
            if not a.get("object_key"):
                raise CreatOKLoi("CreatOK không trả về mã video sau khi tải lên")
            p["obj"] = {"object_key": a["object_key"], "file_size": a.get("file_size") or f.stat().st_size, "file_name": a.get("file_name") or f.name, "content_type": a.get("content_type") or "video/mp4"}
            self.luu_bai()
        m = self.lai(lambda: self.goi("publish", "video", "prepare", "--connection", p["kenh"], "--json", json.dumps(p["obj"]), timeout=900))
        m = m.get("media") or m
        if not m.get("file_id"):
            raise CreatOKLoi("CreatOK chưa chuyển được video sang TikTok Shop")
        p["gio"] = self.ten_ngan(p["pid"])
        gio = time.time()
        if p["at"] and p["at"] < gio - TRE:
            raise CreatOKLoi(f"gửi xong thì đã quá giờ hẹn {when(p['at'])} lâu rồi nên máy không tự đăng. Bạn chọn giờ khác nhé")
        hen = p["at"] if p["at"] > gio + 90 else 0
        bai = {"kind": "tiktok_shop_video", "idempotency_key": p["key"], "connection_uid": p["kenh"],
               "media": {"file_id": m["file_id"], "file_kind": m.get("file_kind") or "video_file"},
               "provider_options": {"product_id": p["pid"], "product_title": p["gio"], "title": p["text"], "is_ai_generated": True},
               **({"timezone": "ICT", "schedule": {"at": int(hen * 1000)}} if hen else {})}
        with self.cv:
            p["nop"], p["at"] = True, hen     # từ đây trở đi không nộp lại nếu không rõ kết quả
            self.luu_bai()
        try:
            j = self.goi("publish", "job", "submit", "--json", json.dumps(bai, ensure_ascii=False), timeout=180)
        except CreatOKLoi as e:
            if e.ro:
                p["nop"] = False
            raise
        return self.doc(j.get("job") or j, p)

    def hoi(self, p: dict) -> dict:
        n = p.get("checks", 0) + 1
        try:
            j = self.goi("publish", "job", "get", *([str(p["job"])] if p.get("job") else ["--idempotency-key", p["key"]]))
        except CreatOKLoi as e:
            if not p.get("job") and re.search("not.?found", f"{e.loai} {e.ma} {e}", re.I) and n >= 4:
                # CreatOK chắc chắn chưa có bài này. Giữ nguyên mã bài để lần đăng lại không thể thành hai bài.
                return {"state": "error", "error": "CreatOK chưa nhận được bài này, bạn bấm đăng lại nhé", "nop": False, "giu_ma": True}
            if n >= HOI_TOI_DA:
                return {"state": "done", "unsure": True}
            return {"checks": n, "check": time.time() + min(30 * 2 ** n, 1800)}
        return self.doc(j.get("job") or j, p, n)

    @staticmethod
    def doc(j: dict, p: dict, n: int = 0) -> dict:
        """Trạng thái bài trong CreatOK -> trạng thái ở đây."""
        st, gio = str(j.get("state") or "").lower(), time.time()
        ma = {"job": j["job_id"]} if j.get("job_id") is not None else {}
        url = next((u for u in j.get("platform_content_urls") or [] if isinstance(u, str) and u.startswith("https://")), "")
        # lần đăng thật đầu tiên: TikTok trả link trong khi CreatOK vẫn ghi "running", nên có link một lúc mà không báo lỗi là đã lên
        if st in ("posted", "succeeded", "completed") or url and n >= 4 and "fail" not in st and st != "canceled":
            return {**ma, "state": "done", "url": url}
        if st in ("post_failed", "precheck_failed", "failed", "canceled"):
            vi = "; ".join(str(i.get("message") if isinstance(i, dict) else i) for i in (j.get("issues") or [])[:2])
            return {**ma, "state": "error", "error": "bài đã bị huỷ trong CreatOK" if st == "canceled" else "TikTok từ chối: " + (str(j.get("fail_reason") or j.get("reason") or vi or "không nêu lý do")[:220].rstrip("."))}
        if p["at"] > gio + 60 and st in ("scheduled", "draft", "precheck_pending", "precheck_processing", ""):
            som = st.startswith("precheck")      # còn đang duyệt trước: hỏi sớm để biết nếu bị từ chối
            return {**ma, "state": "sched", "check": gio + 300 if som else min(p["at"] + 60, gio + 6 * 3600), "checks": 0}
        if n >= HOI_TOI_DA:
            return {**ma, "state": "done", "unsure": True}
        return {**ma, "state": "check", "checks": n, "check": gio + min(20 * 2 ** n, 1800)}
