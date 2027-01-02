"""Tự sao lưu mỗi ngày vào chính khung chat Telegram của chủ máy, và khôi phục lại, kể cả trên một VPS mới.

- Bản chính (sao-luu-<ngày>.zip) gửi và ghim mỗi ngày: mọi dữ liệu chữ (truyện, sản phẩm, nháp, lựa chọn, danh sách nhân vật)
  cùng noi_dung.json, là danh sách hình và nhạc kèm mã tải của từng gói.
- Gói hình (kho-hinh-*.zip): ảnh nhân vật, tranh, nền, ảnh sản phẩm, logo, nhạc. Mỗi hình chỉ gửi một lần; hôm sau chỉ gửi hình mới.
- KHÔNG có trong bản sao lưu: key và mã đăng nhập các kênh, giọng của chủ máy (chỉ nằm trên VPS), video đã làm, video nền.
- Máy chưa sao lưu lần nào mà trong chat đang ghim một bản (VPS mới, hoặc mất ổ đĩa) thì hỏi khôi phục trước, không gửi bản trống đè lên.
- Khôi phục chỉ thêm và thay, không xoá: thứ đang có mà bản sao lưu không có thì giữ, thứ bị thay thì cất ở data/truoc_khoi_phuc.
  Tải đủ và kiểm tra xong mới tắt bot; lúc bật lại, ap_dung() chép vào chỗ trước khi bot đọc dữ liệu.
"""
import base64
import hashlib
import io
import json
import os
import pickle
import re
import shutil
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import kho

VN = timezone(timedelta(hours=7))
GIO = (3, 30)                # giờ Việt Nam
GOI = 18 * 1024 * 1024       # Telegram chỉ cho bot tải lại file dưới 20 MB
NHO = 14                     # số bản cũ ghi trong danh sách để chọn
B64 = "__b64__"
FILE, TAM, CU = "sao_luu.json", "khoi_phuc_tam", "truoc_khoi_phuc"
KIEU, TEN = "sao-luu-story-video", re.compile(r"sao-luu-[\d-]+\.zip")
KHO_HINH = ("ai_chars", "bg_tp", "bg", "shots", "music", "logo", "vien", "ban_hang_vat")
BO = re.compile(r"(^|/)(giong/|nghe\.|doi-thu|\.)|\.(tmp|part|lock|wav|mp4|pkl)$")
# chỉ những lựa chọn này được chép ra khỏi file cài đặt, vì cùng file còn có khoá và mã đăng nhập
CAI_DAT = {"state.json": ("opts", "drafts", "seq"), "youtube.json": ("auto", "privacy", "schedule", "times"),
           "tiktok.json": ("auto", "times", "ai"), "tiktok_ban.json": ("auto", "times", "ai"),
           "tro_ly.json": ("nho", "bai_hoc", "thu", "gio_tot", "so", "tu_tim"), "ban_hang_lich.json": ("gio", "sp", "cu")}
SO = ("chars", "shots")      # assets/_<tên>.pkl; trong bản sao lưu là JSON vì mở pickle lạ không an toàn
DUOC = re.compile(r"(stories\.json|state\.json|youtube\.json|tiktok\.json|tiktok_ban\.json|tro_ly\.json|ban_hang_lich\.json|assets/_(chars|shots)\.json"
                  r"|ban_hang/.+|assets/(%s)/.+)" % "|".join(KHO_HINH))


class LoiSaoLuu(Exception):
    """Lỗi kèm câu cho người dùng."""


def hop_le(name: str) -> bool:
    parts = name.split("/")
    return bool(DUOC.fullmatch(name)) and not BO.search(name) and not any(p in ("", ".", "..") or re.search(r'[\\:\x00-\x1f]', p) for p in parts)


def ngay(t: float) -> str:
    return datetime.fromtimestamp(t, VN).strftime("%H:%M ngày %d/%m/%Y")


def doc(path: Path, default):
    """Chưa có file thì trả default, còn đọc lỗi thì báo lỗi: ổ đĩa hỏng không được biến thành một bản sao lưu trống."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return default
    return pickle.loads(raw) if path.suffix == ".pkl" else json.loads(raw)


def thuong(x):
    """Đổi kiểu dữ liệu JSON không có (số của numpy, tập hợp, đường dẫn) về kiểu thường."""
    if isinstance(x, bytes):  # lúc khôi phục thì tra_bytes() đổi ngược lại
        return {B64: base64.b64encode(x).decode()}
    return x.item() if hasattr(x, "item") else sorted(x) if isinstance(x, (set, frozenset)) else str(x)


def tra_bytes(d: dict):
    return base64.b64decode(d[B64]) if set(d) == {B64} else d


def ghi_duoc(x) -> bool:
    try:
        json.dumps(x, default=thuong)
        return True
    except (TypeError, ValueError):
        return False


def du_lieu(data: Path, hong: list) -> dict:
    """{tên: bytes} của mọi dữ liệu chữ. File lẻ của một sản phẩm không đọc được thì bỏ qua và ghi tên vào hong."""
    out = {"stories.json": doc(data / "stories.json", {})}  # quan trọng nhất: không đọc được thì báo lỗi chứ không bỏ qua
    for name, keys in CAI_DAT.items():
        try:
            out[name] = {k: v for k, v in doc(data / name, {}).items() if k in keys}
        except Exception as e:
            hong.append(f"{name} ({type(e).__name__})")
    for k in SO:
        try:
            # "sheet" là ảnh ghép xem trước, dạng bytes, ghép lại được từ các ảnh tư thế và VPS không dùng tới
            tat_ca = {i: {a: b for a, b in m.items() if a != "sheet"} if isinstance(m, dict) else m
                      for i, m in doc(data / "assets" / f"_{k}.pkl", {}).items()}
            out[f"assets/_{k}.json"] = tot = {i: m for i, m in tat_ca.items() if isinstance(m, dict) and ghi_duoc(m)}
            hong += [f"_{k}.pkl: {i}" for i in tat_ca if i not in tot]
        except Exception as e:  # file rỗng hoặc cụt sau khi ổ đĩa lỗi: vẫn sao lưu phần còn lại
            hong.append(f"_{k}.pkl ({type(e).__name__})")
    for name, f in cac_file(data):
        if f.suffix == ".json":
            try:
                out[name] = json.loads(f.read_bytes())
            except FileNotFoundError:  # vừa bị xoá trong app
                continue
            except (OSError, ValueError):
                hong.append(name)
    return {k: json.dumps(v, ensure_ascii=False, default=thuong).encode() for k, v in out.items()}


def cac_file(data: Path):
    for goc in (data / "ban_hang", *(data / "assets" / d for d in KHO_HINH)):
        for f in sorted(goc.rglob("*")):
            name = f.relative_to(data).as_posix()
            if hop_le(name) and not f.is_symlink() and f.is_file():
                yield name, f


def dem(chu: dict, files) -> dict:
    return {"truyen": len(json.loads(chu["stories.json"])), "sp": sum(bool(re.fullmatch(r"ban_hang/[^/]+/tin\.json", n)) for n in chu),
            "nv": sum(m.get("status") == "ready" for m in json.loads(chu.get("assets/_chars.json", "{}")).values()), "hinh": len(files)}


def ke(d: dict) -> str:
    return f"{d['truyen']} truyện, {d['sp']} sản phẩm, {d['nv']} nhân vật, {d['hinh']} file hình và nhạc"


class SaoLuu:
    def __init__(self, bot, data: Path, read_json, write_json, api: str):
        self.b, self.data, self.api, self.write = bot, data, api, write_json
        # luc: lần xong gần nhất; dau: dấu nội dung lần đó; files: {tên: [cỡ, mtime, sha, gói]}; goi: {gói: file_id};
        # lich_su: [{luc, id, dem}]; tin: tin đang ghim; hoi: bản lạ đang ghim, chờ chọn; ngoai: bản người dùng gửi lại
        self.st = read_json(data / FILE, {})
        self.khoa = threading.Lock()  # chỉ một việc sao lưu hoặc khôi phục một lúc
        self.hong = 0                 # số lần sao lưu hỏng liền nhau
        self.bao_dia = 0.0

    # --- Telegram --------------------------------------------------------

    def goi(self, method: str, files=None, **params) -> dict:
        """Gọi Telegram, thử lại khi mạng lỗi. Không để lộ địa chỉ vì nó chứa token."""
        why = ""
        for i in range(4):
            try:
                r = requests.post(f"{self.api}/bot{self.b.token}/{method}", data=params, files=files, timeout=300).json()
                if r.get("ok"):
                    return r["result"]
                why = str(r.get("description"))
                if r.get("error_code") == 400:
                    raise LoiSaoLuu(f"Telegram báo: {why}")
                wait = int((r.get("parameters") or {}).get("retry_after") or 5)
            except (requests.RequestException, ValueError) as e:
                why, wait = f"không kết nối được Telegram ({type(e).__name__})", 5 * (i + 1)
            if i < 3:
                time.sleep(min(wait, 60))
        raise ConnectionError(why)

    def gui(self, ten: str, raw: bytes, chu: str) -> dict:
        return self.goi("sendDocument", files={"document": (ten, raw, "application/zip")}, chat_id=self.b.chat, caption=chu,
                        disable_notification="true")

    def tai(self, file_id: str) -> bytes:
        for i in range(4):
            path = self.goi("getFile", file_id=file_id)["file_path"]
            try:
                r = requests.get(f"{self.api}/file/bot{self.b.token}/{path}", timeout=300)
                if r.status_code == 200:
                    return r.content
            except requests.RequestException:
                pass
            time.sleep(3 * (i + 1))
        raise ConnectionError("không tải được file từ Telegram")

    def nho(self):
        try:
            self.write(self.data / FILE, self.st)
        except OSError:
            self.dia_hong()

    def dia_hong(self):
        if time.time() - self.bao_dia > 86400:
            self.bao_dia = time.time()
            self.b.say("Cảnh báo: ổ đĩa của VPS không ghi được. Có thể ổ đĩa đang lỗi hoặc đã đầy. Bạn liên hệ nơi bán VPS nhờ kiểm tra ổ đĩa, "
                       "và đừng cài lại máy khi chưa xem lần sao lưu gần nhất bằng lệnh /saoluu nhé.")

    # --- sao lưu ---------------------------------------------------------

    def dang_ghim(self):
        """Bản sao lưu đang ghim trong chat, None nếu không có. Lỗi mạng thì ném lỗi để không gửi nhầm bản trống."""
        m = self.goi("getChat", chat_id=self.b.chat).get("pinned_message") or {}
        d = m.get("document") or {}
        if (m.get("from") or {}).get("is_bot") and TEN.fullmatch(d.get("file_name") or ""):
            return {"luc": m["date"], "id": d["file_id"], "tin": m["message_id"]}
        return None

    def can_hoi(self) -> bool:
        """Máy này chưa sao lưu lần nào mà trong chat đã có một bản: phải để chủ máy chọn trước."""
        if self.st.get("luc") or self.st.get("moi"):
            return False
        if not self.st.get("hoi"):
            if not (g := self.dang_ghim()):
                return False
            self.st["hoi"] = g
            self.nho()
            self.hoi()
        return True

    def hoi(self):
        g = self.st["hoi"]
        self.b.say(f"Máy này chưa có bản sao lưu nào, nhưng trong chat đang ghim bản lúc {ngay(g['luc'])}. Bạn muốn lấy lại dữ liệu từ bản đó không? "
                   "Trong lúc chờ bạn chọn thì mình chưa sao lưu bản mới.",
                   reply_markup={"inline_keyboard": [[{"text": "Khôi phục", "callback_data": f"sl:ok:{g['luc']}"}],
                                                     [{"text": "Không, bắt đầu mới", "callback_data": "sl:moi"}]]})

    def lam(self, bat_buoc: bool = False) -> bool:
        """Sao lưu một lần. False nếu không có gì mới từ lần trước. Gọi khi đang giữ self.khoa."""
        st, hong = self.st, []
        chu = du_lieu(self.data, hong)
        for k in ("files", "goi"):
            st.setdefault(k, {})
        for g, fid in list(st["goi"].items()):  # gói cũ không còn tải được thì gửi lại các hình trong đó
            try:
                self.goi("getFile", file_id=fid)
            except LoiSaoLuu:
                del st["goi"][g]
        co, moi, to = {}, [], 0
        for name, f in cac_file(self.data):
            if f.suffix == ".json":
                continue
            try:
                s = f.stat()
                old = st["files"].get(name)
                if old and old[3] in st["goi"] and old[:2] == [s.st_size, s.st_mtime_ns]:
                    co[name] = old
                elif s.st_size > GOI:
                    to += 1
                elif time.time() - s.st_mtime > 60:  # vừa ghi thì có thể chưa xong, để lần sau
                    moi.append((name, f, s))
            except FileNotFoundError:
                continue
        nhom, nang = [[]], 0
        for x in moi:
            if nhom[-1] and nang + x[2].st_size > GOI:
                nhom.append([])
                nang = 0
            nhom[-1].append(x)
            nang += x[2].st_size
        st["files"] = co
        for i, ds in enumerate(nhom if moi else []):
            buf, vao = io.BytesIO(), {}
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
                for name, f, s in ds:
                    try:
                        raw = f.read_bytes()
                    except FileNotFoundError:
                        continue
                    except OSError:  # chỗ hỏng trên ổ đĩa: một hình hỏng không được chặn cả bản sao lưu
                        hong.append(name)
                        continue
                    z.writestr(name, raw)
                    vao[name] = [s.st_size, s.st_mtime_ns, hashlib.sha256(raw).hexdigest()]
            if not vao:
                continue
            g = hashlib.sha256(buf.getvalue()).hexdigest()[:12]
            m = self.gui(f"kho-hinh-{g}.zip", buf.getvalue(), f"Kho hình đi kèm bản sao lưu ({i + 1}/{len(nhom)}). Bạn đừng xoá tin này.")
            st["goi"][g] = m["document"]["file_id"]
            st["files"].update({n: [*v, g] for n, v in vao.items()})
            self.nho()  # đứt giữa chừng thì lần sau chỉ gửi phần còn thiếu
        st["to"], st["hong"] = to, len(hong)
        if hong:
            print("Sao lưu bỏ qua file không đọc được:", ", ".join(hong[:20]), flush=True)
        dung = {v[3] for v in st["files"].values()}
        ds = {n: [v[2], v[3]] for n, v in sorted(st["files"].items())}
        dau = hashlib.sha256(json.dumps([ds, {k: hashlib.sha256(v).hexdigest() for k, v in sorted(chu.items())}]).encode()).hexdigest()
        now = int(time.time())
        if dau == st.get("dau") and not bat_buoc:
            st["luc"] = now
            self.nho()
            return False
        d, cu = dem(chu, ds), st.get("lich_su", [])[-NHO:]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("noi_dung.json", json.dumps({"kieu": KIEU, "ban": 1, "luc": now, "dem": d, "files": ds, "truoc": cu,
                                                    "goi": {g: st["goi"][g] for g in sorted(dung)}}, ensure_ascii=False))
            for name, raw in chu.items():
                z.writestr(name, raw)
        if len(buf.getvalue()) > GOI + 2 ** 20:
            raise LoiSaoLuu("phần dữ liệu chữ đã quá lớn so với mức Telegram cho phép")
        m = self.gui(f"sao-luu-{datetime.fromtimestamp(now, VN):%Y-%m-%d-%H%M}.zip", buf.getvalue(),
                     f"Bản sao lưu {ngay(now)}: {ke(d)}. Bạn đừng xoá tin này. Muốn lấy lại dữ liệu thì nhắn /saoluu.")
        truoc = st.get("tin")
        st.update(luc=now, dau=dau, tin=m["message_id"], lich_su=[*cu, {"luc": now, "id": m["document"]["file_id"], "dem": d}])
        st.pop("moi", None)
        self.nho()
        try:
            self.goi("pinChatMessage", chat_id=self.b.chat, message_id=m["message_id"], disable_notification="true")
            if truoc:
                self.goi("unpinChatMessage", chat_id=self.b.chat, message_id=truoc)
        except (LoiSaoLuu, ConnectionError) as e:  # đã gửi được bản sao lưu, chỉ thiếu ghim
            print("Không ghim được bản sao lưu:", e, flush=True)
        return True

    def den_gio(self) -> bool:
        now = datetime.now(VN)
        moc = now.replace(hour=GIO[0], minute=GIO[1], second=0, microsecond=0)
        return self.st.get("luc", 0) < (moc if now >= moc else moc - timedelta(days=1)).timestamp()

    def loop(self):
        time.sleep(60)
        while True:
            nghi = 600
            try:
                self.nho()  # cũng là phép thử ghi ổ đĩa
                if self.den_gio():
                    with self.khoa:
                        if not self.can_hoi():
                            dau_tien = not self.st.get("luc")
                            self.lam()
                            if dau_tien:
                                self.b.say(f"Đã sao lưu lần đầu: {ke(self.st['lich_su'][-1]['dem'])}. Từ giờ mỗi ngày khoảng 3 giờ 30 sáng mình tự sao lưu "
                                           "vào chat này, không kêu chuông. Xem hoặc lấy lại dữ liệu bằng lệnh /saoluu."
                                           + (f" Có {self.st['hong']} file bị hỏng từ trước nên bỏ qua." if self.st.get("hong") else ""))
                    self.hong = 0
            except Exception as e:
                self.hong, nghi = self.hong + 1, 1800
                print("Sao lưu lỗi:", type(e).__name__, "" if isinstance(e, requests.RequestException) else str(e)[:200], flush=True)
                if self.hong % 48 == (3 if self.st.get("luc") else 1):  # chưa có bản nào thì báo ngay lần hỏng đầu
                    self.b.say(f"Mình chưa sao lưu được dữ liệu hôm nay{self.vi_sao(e)}. Mình vẫn đang tự thử lại. Lần gần nhất: "
                               + (ngay(self.st["luc"]) if self.st.get("luc") else "chưa có") + ".")
            time.sleep(nghi)

    @staticmethod
    def vi_sao(e: Exception) -> str:
        if isinstance(e, (LoiSaoLuu, ConnectionError)):
            return f" ({e})"
        if isinstance(e, (OSError, ValueError, EOFError, pickle.UnpicklingError)):
            return " (không đọc được dữ liệu trên ổ đĩa)"
        return f" (lỗi {type(e).__name__})"

    # --- trong chat ------------------------------------------------------

    def the(self):
        if self.st.get("hoi"):
            self.hoi()
            return
        cu = self.st.get("lich_su") or []
        rows = [[{"text": "Sao lưu ngay", "callback_data": "sl:ngay"}]] + ([[{"text": "Khôi phục dữ liệu", "callback_data": "sl:chon"}]] if cu else [])
        to, hong = self.st.get("to"), self.st.get("hong")
        self.b.say((f"Lần sao lưu gần nhất: {ngay(self.st['luc'])}, có {ke(cu[-1]['dem'])}." if cu and self.st.get("luc") else "Chưa sao lưu lần nào.")
                   + (f" Có {to} file quá 18 MB nên không sao lưu được." if to else "")
                   + (f" Có {hong} file bị hỏng trên ổ đĩa, không đọc được nên bỏ qua." if hong else "")
                   + "\nMỗi ngày khoảng 3 giờ 30 sáng mình tự sao lưu vào chat này. Bản sao lưu không có key, mã đăng nhập các kênh, giọng của bạn, "
                   "video đã làm và video nền.", reply_markup={"inline_keyboard": rows})

    def nut(self, act: str, arg: str):
        """Nút bấm "sl:<việc>:<bản>"."""
        if act == "chon":
            cu = self.st.get("lich_su", [])[-6:][::-1]
            self.b.say("Bạn muốn lấy lại dữ liệu của lần nào?", reply_markup={"inline_keyboard": [
                [{"text": ngay(x["luc"]), "callback_data": f"sl:xem:{x['luc']}"}] for x in cu]})
        elif act == "xem":
            self.xac_nhan(int(arg))
        elif act == "moi":
            if self.st.pop("hoi", None):
                self.st["moi"] = True
                self.nho()
                self.b.say("Được, mình bắt đầu mới. Bản cũ vẫn nằm trong chat, cần thì bạn chuyển tiếp file đó cho mình.")
            threading.Thread(target=self.chay, args=(self.ngay_luon,), daemon=True).start()
        elif act == "ngay":
            if self.st.get("hoi"):
                self.hoi()
            else:
                threading.Thread(target=self.chay, args=(self.ngay_luon,), daemon=True).start()
        elif act == "ok":
            threading.Thread(target=self.chay, args=(self.khoi_phuc, int(arg)), daemon=True).start()

    def xac_nhan(self, luc: int):
        self.b.say(f"Lấy lại dữ liệu lúc {ngay(luc)}? Truyện và sản phẩm có trong bản đó sẽ trở về như lúc ấy, những gì làm thêm sau đó vẫn giữ. "
                   "Bot sẽ tắt khoảng một phút rồi tự bật lại.",
                   reply_markup={"inline_keyboard": [[{"text": "Khôi phục", "callback_data": f"sl:ok:{luc}"}, {"text": "Thôi", "callback_data": "sl:thoi"}]]})

    def nhan_file(self, msg: dict) -> bool:
        """Người dùng gửi lại hoặc chuyển tiếp một bản sao lưu cũ vào chat."""
        d = msg.get("document") or {}
        if not TEN.fullmatch(d.get("file_name") or ""):
            return False
        luc = int((msg.get("forward_origin") or {}).get("date") or msg.get("forward_date") or msg["date"])
        self.st.setdefault("ngoai", {})[str(luc)] = d["file_id"]
        self.nho()
        self.xac_nhan(luc)
        return True

    def chay(self, viec, *args):
        if not self.khoa.acquire(blocking=False):
            self.b.say("Mình đang sao lưu hoặc khôi phục rồi, bạn chờ xong nhé.")
            return
        try:
            viec(*args)
        except Exception as e:
            print("Sao lưu lỗi:", type(e).__name__, "" if isinstance(e, requests.RequestException) else str(e)[:200], flush=True)
            self.b.say(f"Chưa làm được{self.vi_sao(e)}. Dữ liệu trong máy vẫn như cũ, bạn thử lại sau nhé.")
        finally:
            self.khoa.release()

    def ngay_luon(self):
        if self.can_hoi():
            return
        self.b.say("Đang sao lưu, lần đầu có thể mất vài phút.")
        self.lam(bat_buoc=True)
        self.b.say(f"Đã sao lưu xong: {ke(self.st['lich_su'][-1]['dem'])}.")

    # --- khôi phục -------------------------------------------------------

    def ban_viec(self) -> bool:
        b = self.b
        return bool(b.current or b.queue or b.remote or any(d.get("busy") for d in b.drafts.values()) or any(x.get("ban") for x in b.ban_hang.sp.values()))

    def khoi_phuc(self, luc: int):
        ds = {x["luc"]: x["id"] for x in [*self.st.get("lich_su", []), *([self.st["hoi"]] if self.st.get("hoi") else [])]}
        fid = ds.get(luc) or self.st.get("ngoai", {}).get(str(luc))
        if not fid:
            raise LoiSaoLuu("không còn thấy bản này, bạn chuyển tiếp file sao-luu trong chat cho mình")
        if self.ban_viec():
            self.b.say("Máy đang có việc làm dở hoặc đang chờ. Bạn chờ xong, hoặc nhắn /huy để dừng, rồi bấm Khôi phục lại nhé.")
            return
        self.b.say("Đang tải bản sao lưu về và kiểm tra, có thể mất vài phút.")
        thieu = self.tai_ve(fid)
        with self.b.cv:
            if self.ban_viec():
                shutil.rmtree(self.data / TAM, ignore_errors=True)
                self.b.say("Vừa có việc mới nên mình chưa khôi phục. Bạn chờ xong rồi bấm lại nhé.")
                return
            (self.data / TAM / "xong").write_text(str(thieu))
            print("Tắt để khôi phục dữ liệu", flush=True)
            os._exit(0)  # systemd bật lại, lúc đó ap_dung() chép vào chỗ

    def tai_ve(self, fid: str) -> int:
        """Tải và kiểm tra cả bản vào thư mục tạm. Trả về số hình không lấy lại được."""
        tam = self.data / TAM
        shutil.rmtree(tam, ignore_errors=True)
        try:
            z = zipfile.ZipFile(io.BytesIO(self.tai(fid)))
            nd = json.loads(z.read("noi_dung.json"))
            if nd.get("kieu") != KIEU or nd.get("ban") != 1:
                raise ValueError
            chu = {n: json.loads(z.read(n)) for n in z.namelist() if n != "noi_dung.json"}
        except (zipfile.BadZipFile, KeyError, ValueError):
            raise LoiSaoLuu("file này không phải bản sao lưu của tool") from None
        if not all(hop_le(n) for n in [*chu, *nd["files"]]):
            raise LoiSaoLuu("file này không phải bản sao lưu của tool")
        for n, x in chu.items():
            (tam / "du_lieu" / n).parent.mkdir(parents=True, exist_ok=True)
            (tam / "du_lieu" / n).write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")
        files, thieu, goi = {}, 0, dict(nd["goi"])
        for g, gid in nd["goi"].items():
            can = {n: v[0] for n, v in nd["files"].items() if v[1] == g}
            if shutil.disk_usage(self.data).free < 2 ** 29:
                raise LoiSaoLuu("ổ đĩa sắp đầy, không đủ chỗ để khôi phục")
            try:
                goi_zip = zipfile.ZipFile(io.BytesIO(self.tai(gid)))
            except (LoiSaoLuu, zipfile.BadZipFile):  # Telegram không còn gói này; lỗi mạng thì dừng hẳn để thử lại sau
                thieu += len(can)
                goi.pop(g)
                continue
            for n, sha in can.items():
                try:
                    raw = goi_zip.read(n)
                except (KeyError, zipfile.BadZipFile):
                    raw = b""
                if hashlib.sha256(raw).hexdigest() != sha:
                    thieu += 1
                    continue
                f = tam / "du_lieu" / n
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(raw)
                files[n] = [sha, g]
        self.write(tam / "ban.json", {"luc": nd["luc"], "dem": nd["dem"], "goi": goi, "files": files, "id": fid, "truoc": nd.get("truoc", [])})
        return thieu


def _gop(data: Path, name: str, x: dict, write):
    """Gộp dữ liệu chữ của bản sao lưu vào dữ liệu đang có."""
    f = data / name
    if name in (f"assets/_{k}.json" for k in SO):
        with kho.FileDict(f.with_suffix(".pkl")).edit() as d:
            if "chars" in name:  # hình không lấy lại được thì bỏ nhân vật, để không trỏ tới ảnh thiếu
                x = {k: m for k, m in x.items() if m.get("status") != "ready" or any((data / "assets/ai_chars" / k).glob("stand*.png"))}
            x = json.loads(json.dumps(x), object_hook=tra_bytes)
            d.update({i: {**({"sheet": d[i]["sheet"]} if "sheet" in (d.get(i) or {}) else {}), **m} for i, m in x.items()})
        return
    try:
        cu = json.loads(f.read_bytes())
    except (OSError, ValueError):
        cu = {}
    if name == "state.json":  # việc đang viết dở không tự chạy lại; giữ "offset" để không đọc lại tin nhắn cũ
        for d in x.get("drafts", {}).values():
            d.pop("busy", None)
            d.pop("waiting", None)
        cu = {**cu, "opts": x.get("opts", {}), "drafts": {**x.get("drafts", {}), **cu.get("drafts", {})}, "seq": max(cu.get("seq", 0), x.get("seq", 0)), "auto_voice": True}
    elif name == "stories.json" or name in CAI_DAT:
        cu = {**cu, **x}
    else:
        cu = x
    write(f, cu)


def ap_dung(data: Path, write) -> str:
    """Gọi trước khi bot đọc dữ liệu. Trả về câu báo cho người dùng, rỗng nếu không có gì để khôi phục."""
    tam, goc = data / TAM, data / TAM / "du_lieu"
    if not (tam / "xong").exists():
        shutil.rmtree(tam, ignore_errors=True)
        return ""
    try:
        thieu, ban = int((tam / "xong").read_text() or 0), json.loads((tam / "ban.json").read_bytes())
        cat = data / CU / str(ban["luc"])
        ds = sorted((f for f in goc.rglob("*") if f.is_file()), key=lambda f: f.suffix == ".json")  # hình trước, danh sách sau
        for f in ds:
            name = f.relative_to(goc).as_posix()
            dich = data / name
            that = dich.with_suffix(".pkl") if dich.name in ("_chars.json", "_shots.json") else dich
            dich.parent.mkdir(parents=True, exist_ok=True)
            giu = cat / that.relative_to(data)
            if that.exists() and not giu.exists() and that.read_bytes() != f.read_bytes():  # đứt giữa chừng rồi làm lại thì giữ bản cất đầu tiên
                giu.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(that, giu)
            if f.suffix == ".json":
                _gop(data, name, json.loads(f.read_bytes()), write)
            else:
                shutil.copyfile(f, dich.with_name(dich.name + ".tmp"))
                os.replace(dich.with_name(dich.name + ".tmp"), dich)
        files = {}
        for n, (sha, g) in ban["files"].items():
            s = (data / n).stat()
            files[n] = [s.st_size, s.st_mtime_ns, sha, g]
        write(data / FILE, {"luc": ban["luc"], "goi": ban["goi"], "files": files,
                            "lich_su": [*ban["truoc"], {"luc": ban["luc"], "id": ban["id"], "dem": ban["dem"]}][-NHO:]})
        shutil.rmtree(tam, ignore_errors=True)
        return (f"Đã lấy lại dữ liệu lúc {ngay(ban['luc'])}: {ke(ban['dem'])}."
                + (f" Có {thieu} hình không lấy lại được." if thieu else "")
                + " Kênh YouTube, TikTok, Facebook và các khoá khác nếu chưa kết nối trên máy này thì bạn kết nối lại trong app nhé.")
    except Exception as e:
        print("Khôi phục lỗi:", type(e).__name__, e, flush=True)
        shutil.rmtree(tam, ignore_errors=True)
        return "Chưa khôi phục được trọn vẹn. Dữ liệu cũ của máy vẫn được cất lại, bạn nhắn /saoluu để thử lại nhé."
