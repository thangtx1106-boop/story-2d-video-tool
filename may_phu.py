"""Máy phụ: máy Windows ở nhà của người dùng cùng làm video với VPS. File này là phần chạy trong bot trên VPS.

VPS vẫn là máy chính: nhận lệnh, viết kịch bản, giữ hàng chờ, gửi video vào chat và đăng bài. Máy phụ (may_windows.py) tự gọi
về qua đường hầm của giao diện web, nhận cả một video để làm rồi nộp lại, nên máy phụ không phải mở cổng nào.
- Ghép máy bằng mã một lần (lệnh /maytinh). Sau đó mỗi lần gọi đều kèm mã bí mật riêng của máy phụ.
- Kho nhân vật, tranh, nhạc, logo được chép qua lại theo danh sách ở /may/kho.
- Video bán hàng: VPS đọc giọng, chọn cảnh rồi đóng gói (soan), máy phụ chỉ dựng hình, nên khoá Saydi và khoá AI không rời VPS.
- Máy phụ tắt giữa chừng thì sau LOST giây việc được trả về hàng chờ, VPS tự làm.
- Địa chỉ đường hầm đổi thì VPS để lại địa chỉ mới (đã mã hoá) trên ntfy.sh cho máy phụ đọc.
"""
import base64
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import requests

import ban_hang
import doi_thu
import giong_saydi
import tien_do
from kho import FileDict, khong_anh

HERE = Path(__file__).resolve().parent
NTFY = os.environ.get("NTFY") or "https://ntfy.sh"
INSTALL = ("$env:MAY_MA='{}'; irm https://raw.githubusercontent.com/thangtx1106-boop/story-2d-video-tool/"
           "claude/project-thread-xqaawd/install-windows.ps1 | iex")
CODE_TTL = 3600
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # bỏ các chữ dễ nhìn nhầm
TRIES = 10                   # nhập sai mã quá số lần này thì phải lấy mã mới
LOST = 240                   # mất liên lạc quá lâu thì coi như máy phụ đã tắt
WAIT = 20                    # máy phụ hỏi việc: chưa có thì chờ ngần này giây rồi mới trả lời
UPDATE_WAIT = 180          # máy phụ có ngần này giây để lên bản mới, quá thì VPS không chờ nó nữa
PART = 16 * 1024 * 1024      # Cloudflare chỉ nhận mỗi lần tối đa 100 MB
SOAN_MAX = 30 * 60          # đọc giọng và chọn cảnh cho một video bán hàng, quá ngần này giây thì dừng
MAX_FILE = 4 * 1024 ** 3
SKIP = {".lock", ".tmp", ".part", ".pkl"}
KEEP_BACK = 8 * 3600         # ntfy.sh giữ tin 12 giờ, nên nhắc lại địa chỉ trước đó
JOB_KEYS = ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "TOPAPI_KEY")  # không đưa key Telegram


def code_files(root: Path = HERE) -> list:
    """Xếp không phân biệt hoa thường như Windows, nếu không hai máy tính ra hai số phiên bản khác nhau cho cùng một bản."""
    files = [f for f in root.rglob("*") if f.is_file() and not any(p.startswith(".") or p == "__pycache__" for p in f.relative_to(root).parts)]
    return sorted(files, key=lambda f: [p.lower() for p in f.relative_to(root).parts])


def code_version(root: Path = HERE) -> str:
    h = hashlib.sha256()
    for f in code_files(root):
        h.update(f.relative_to(root).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()[:16]


def code_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in code_files():
            z.write(f, f.relative_to(HERE).as_posix())
    return buf.getvalue()


def topic(secret: str) -> str:
    """Tên hộp thư trên ntfy.sh, không đoán được nếu không có mã bí mật."""
    return "sv" + hmac.new(secret.encode(), b"hop thu", hashlib.sha256).hexdigest()[:40]


def _stream(secret: str, nonce: bytes, n: int) -> bytes:
    out = b"".join(hmac.new(secret.encode(), b"khoa" + nonce + bytes([i]), hashlib.sha256).digest() for i in range(n // 32 + 1))
    return out[:n]


def seal(secret: str, text: str) -> str:
    raw, nonce = text.encode(), secrets.token_bytes(16)
    body = nonce + bytes(a ^ b for a, b in zip(raw, _stream(secret, nonce, len(raw))))
    return base64.urlsafe_b64encode(body + hmac.new(secret.encode(), b"dau" + body, hashlib.sha256).digest()).decode()


def unseal(secret: str, sealed: str) -> str:
    raw = base64.urlsafe_b64decode(sealed)
    body, mac = raw[:-32], raw[-32:]
    if not hmac.compare_digest(mac, hmac.new(secret.encode(), b"dau" + body, hashlib.sha256).digest()):
        raise ValueError("sai dấu")
    return bytes(a ^ b for a, b in zip(body[16:], _stream(secret, body[:16], len(body) - 16))).decode()


def shared_file(assets: Path, name: str) -> Path:
    """Đường dẫn trong kho, chặn mọi tên trỏ ra ngoài kho hoặc vào file của riêng từng máy."""
    parts = name.split("/")
    if not 2 <= len(parts) <= 6 or any(not p or p.startswith(".") or re.search(r'[\\:*?"<>|\x00-\x1f]', p) for p in parts) \
            or Path(name).suffix.lower() in SKIP:
        raise ValueError("tên file không hợp lệ")
    return assets.joinpath(*parts)


def listing(assets: Path, cache: dict, young: float = 0) -> dict:
    """{tên file trong kho: mã nội dung}. cache để khỏi đọc lại file không đổi; young: bỏ qua file vừa ghi, có thể chưa xong."""
    out = {}
    for f in assets.rglob("*"):
        name = f.relative_to(assets).as_posix()
        try:
            shared_file(assets, name)
            st = f.stat()
            if not f.is_file() or (young and time.time() - st.st_mtime < young):
                continue
            key = (st.st_size, st.st_mtime_ns)
            if cache.get(name, (0, 0))[0] != key:
                cache[name] = (key, hashlib.md5(f.read_bytes()).hexdigest())
            out[name] = cache[name][1]
        except (ValueError, OSError):
            continue
    return out


class Helper:
    """Phần máy phụ của bot. bot.remote: {mã video: việc máy phụ đang làm}, được lưu cùng trạng thái của bot."""

    def __init__(self, bot, data: Path, assets: Path, videos: Path, read_json, write_json):
        self.b, self.assets, self.videos = bot, assets, videos
        self.file, self.inbox = data / "maytinh.json", data / "nop"
        self.read_json, self.write_json = read_json, write_json
        self.conf = read_json(self.file, {})
        self.code, self.code_until, self.tries = "", 0.0, 0
        self.seen, self.free = 0.0, 0      # lần gọi gần nhất, máy phụ còn nhận thêm được mấy video
        self.version = code_version()
        self.born, self.old_since = time.time(), 0.0  # old_since: máy phụ bắt đầu chạy khác bản với VPS từ lúc nào
        self.cache = {}
        self.cache_lock, self.up_lock = threading.Lock(), threading.Lock()
        self.told = ("", 0.0)
        self.soan_dang = {}                # video bán hàng VPS đang đọc giọng và chọn cảnh: {mã video: tiến trình, None khi chưa bật}
        self.reads = {}                    # video YouTube nhờ máy phụ đọc lời: {mã video: {"given", "res"}}

    # --- ghép máy ----------------------------------------------------------

    @property
    def paired(self) -> bool:
        return bool(self.conf.get("secret"))

    @property
    def online(self) -> bool:
        return self.paired and time.time() - self.seen < WAIT + 25

    @property
    def ready(self) -> bool:
        """Có đáng nhường việc cho máy phụ không. Vừa khởi động lại hoặc máy phụ đang lên bản mới thì chờ một lát."""
        now = time.time()
        if self.old_since:
            return self.online and now - self.old_since < UPDATE_WAIT
        return self.online or (self.paired and not self.seen and now - self.born < 90)

    @property
    def status(self) -> str:
        if not self.online:
            return "đang tắt hoặc mất mạng, VPS làm tất cả"
        if self.old_since:
            return "đang bật, đang lên bản mới" if self.ready else "đang bật nhưng chưa lên được bản mới nên chưa nhận video, VPS làm tất cả"
        return "đang bật và nhận video cùng VPS"

    @property
    def name(self) -> str:
        return self.conf.get("name") or "máy Windows"

    def new_code(self, url: str) -> str:
        """Mã ghép: địa chỉ hiện tại của VPS kèm mã một lần."""
        self.code, self.tries, self.code_until = "".join(secrets.choice(CODE_CHARS) for _ in range(12)), 0, time.time() + CODE_TTL
        return url.removeprefix("https://").removesuffix(".trycloudflare.com") + "." + self.code

    def pair(self, q: dict) -> dict:
        self.tries += 1
        ok = self.code and time.time() < self.code_until and self.tries <= TRIES \
            and hmac.compare_digest(self.code.encode(), str(q.get("code") or "").strip().upper().encode())
        if not ok:
            raise Denied("Mã không đúng hoặc đã hết hạn. Nhắn /maytinh cho bot để lấy mã mới.", 403)
        self.code = ""
        self.release_all()
        self.conf = {"secret": secrets.token_urlsafe(32), "name": re.sub(r"[^\w \-]", "", str(q.get("name") or ""))[:30]}
        self.write_json(self.file, self.conf)
        self.told = ("", 0.0)
        self.b.say(f"Đã ghép máy {self.name}. Từ giờ máy này bật lên là tự nhận video cùng VPS.")
        return {"secret": self.conf["secret"]}

    def unpair(self):
        self.conf, self.code, self.seen = {}, "", 0.0
        self.write_json(self.file, self.conf)
        self.release_all()

    # --- chia việc ---------------------------------------------------------

    def room(self) -> int:
        return self.free if self.online else 0

    def release(self, vid: str, why: str = "", lost: int = 1):
        """Trả một việc của máy phụ về đầu hàng chờ. lost: tính là hỏng mấy lần, đủ 2 thì chỉ VPS làm."""
        b = self.b
        with b.cv:
            slot = b.remote.pop(vid, None)
            if not slot:
                return
            b.queue.insert(0, {**slot["job"], "lost": slot["job"].get("lost", 0) + lost})
            b.save()
            b.cv.notify_all()
        self.clean(vid)
        if why:
            b.say(f"{why} \"{slot['job']['script']['title']}\" được làm lại từ đầu, bạn không cần đặt lại.")

    def release_all(self):
        for vid in list(self.b.remote):
            self.release(vid)

    def watch(self):
        """Máy phụ tắt hoặc mất mạng: trả việc về hàng chờ. Làm quá lâu: dừng như trên VPS. Báo địa chỉ mới cho máy phụ."""
        while True:
            time.sleep(10)
            try:
                for vid, slot in list(self.b.remote.items()):
                    if time.time() - slot["beat"] > LOST:
                        self.release(vid, f"{self.name} vừa tắt hoặc mất mạng nên video")
                    elif time.time() - slot["started"] > slot["limit"]:
                        self.finish(vid, -100)
                self.announce()
            except Exception as e:  # không để luồng này chết
                print("Máy phụ:", type(e).__name__, str(e)[:200], flush=True)

    def announce(self):
        url, (last, at) = self.b.web.tunnel, self.told
        if not self.paired or not url or (url == last and time.time() - at < KEEP_BACK):
            return
        if time.time() - at < 60:
            return
        self.told = ("", time.time())  # lỗi thì phút sau thử lại
        r = requests.post(f"{NTFY}/{topic(self.conf['secret'])}", data=seal(self.conf["secret"], url), timeout=20)
        r.raise_for_status()
        self.told = (url, time.time())

    def take(self, q: dict) -> dict:
        """Máy phụ hỏi việc. q: version, free (còn làm thêm được mấy video), have (các video đang làm)."""
        b = self.b
        if q.get("version") != self.version:
            self.free, self.old_since = 0, self.old_since or time.time()
            return {"update": self.version}
        self.old_since = 0.0
        b.resume_waiting()
        have = {str(x) for x in q.get("have") or []}
        end = time.time() + WAIT
        with b.cv:
            for vid, slot in list(b.remote.items()):  # máy phụ khởi động lại nên không còn giữ việc này
                if vid not in have and time.time() - slot["given"] > 60:
                    self.release(vid)
            self.free = max(0, min(8, int(q.get("free") or 0)))
            b.cv.notify_all()
            while True:
                self.seen = time.time()
                vid = next((k for k, x in self.reads.items() if not x["given"]), None)
                if vid:
                    self.reads[vid]["given"] = True
                    return {"read": vid}
                if not self.free:
                    break
                job = b.next_job(helper=True)
                if job:
                    vid, started = b.new_vid()
                    now = time.time()
                    b.remote[vid] = {"job": job, "started": started, "given": now, "beat": now, "limit": b.time_limit(job["script"]),
                                     "step": "", "step_at": now, "said": 0}
                    self.free -= 1
                    b.save()
                    b.cv.notify_all()
                    if job.get("ban_hang"):
                        return {"job": {"vid": vid, "env": {}, "script": {"title": job["script"]["title"]}, "goi": True}}
                    env = {**b.job_env(job, self.name), **{k: b.keys[k] for k in JOB_KEYS if b.keys.get(k)}}
                    return {"job": {"vid": vid, "env": env, "script": job["script"]}}
                left = end - time.time()
                if left <= 0:
                    break
                b.cv.wait(left)
        return {}

    def read(self, vid: str, still, wait: float = 120) -> dict:
        """Nhờ máy phụ đọc lời kể một video YouTube: mạng nhà không bị chặn như mạng máy chủ. Rỗng nếu không nhờ được."""
        if not self.online or self.old_since:
            return {}
        end, x = time.time() + wait, {"given": False, "res": {}}
        with self.b.cv:
            self.reads[vid] = x
            self.b.cv.notify_all()
            while not x["res"] and time.time() < end and still():
                self.b.cv.wait(2)
            self.reads.pop(vid, None)
        return x["res"]

    def read_done(self, q: dict) -> dict:
        with self.b.cv:
            x = self.reads.get(str(q.get("vid")))
            if x:
                text = lambda k, n: str(q.get(k) or "")[:n]  # noqa: E731
                x["res"] = {"ok": bool(q.get("ok")), "error": text("error", 300), "title": text("title", 200), "channel": text("channel", 100),
                            "seconds": int(q.get("seconds") or 0), "text": text("text", doi_thu.TEXT_MAX + 100)}
                self.b.cv.notify_all()
        return {}

    def beat(self, q: dict) -> dict:
        """Máy phụ báo đang làm tới đâu, kèm các tin cần nhắn vào chat. go=False: việc đã bị dừng hoặc giao lại."""
        b, vid = self.b, str(q.get("vid"))
        with b.cv:
            slot = b.remote.get(vid)
            if not slot:
                return {"go": False}
            step = str(q.get("step") or "")[:200]
            if vid in self.soan_dang:
                step = tien_do.last(tien_do.tail(self.inbox / f"{vid}.soan.txt")) or step
            if step != slot["step"]:
                slot["step_at"] = time.time()  # đồng hồ máy phụ có thể lệch, nên tính theo lúc VPS nhận
            slot["beat"], slot["step"] = time.time(), step
            msgs = [str(m) for m in q.get("msgs") or []]
            fresh, slot["said"] = msgs[slot["said"]:], max(slot["said"], len(msgs))
            if fresh:
                b.save()
        for m in fresh[:20]:
            b.say(m)
        return {"go": True}

    def goi(self, q: dict) -> dict:
        """Máy phụ hỏi gói dựng hình của một video bán hàng. Chưa ai soạn (kể cả khi bot vừa khởi động lại) thì soạn ngay."""
        vid = str(q.get("vid"))
        with self.b.cv:
            slot = self.b.remote.get(vid)
            if not slot or not slot["job"].get("ban_hang"):
                raise Denied("Việc này không còn nữa.", 409)
            if (self.inbox / f"{vid}.goi.zip").exists():
                return {"co": True}
            if vid not in self.soan_dang:
                self.soan_dang[vid] = None
                threading.Thread(target=self.soan, args=(vid, slot["job"]), daemon=True).start()
        return {"co": False}

    def soan(self, vid: str, job: dict):
        """Chạy phần đọc giọng và chọn cảnh trên VPS. Hỏng thì báo như một video hỏng, có lý do."""
        b, tmp, log, rc = self.b, self.inbox / f"{vid}.soan", self.inbox / f"{vid}.soan.txt", 1
        khoa = None if job["viec"]["giong"] in giong_saydi.VOICES else b.ban_hang.may   # giọng của tool: một lúc chỉ một bộ đọc
        if khoa:
            khoa.acquire()
        try:
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            env = {**b.child_env(), "TMPDIR": str(tmp), "NHAT_KY": str(log)}
            with open(log, "w", encoding="utf-8") as f:
                with b.cv:
                    if vid not in b.remote:   # vừa bị dừng
                        return
                    p = self.soan_dang[vid] = subprocess.Popen(["nice", "-n", "10", *b.ban_hang.lenh(job, vid, tmp, self.videos, str(self.inbox / f"{vid}.goi.zip"))],
                                                               cwd=HERE, env=env, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    rc = p.wait(SOAN_MAX)
                except subprocess.TimeoutExpired:
                    b.kill(p)
                    p.wait()
        except Exception as e:
            print("Lỗi soạn video bán hàng:", type(e).__name__, str(e)[:200], flush=True)
        finally:
            if khoa:
                khoa.release()
            shutil.rmtree(tmp, ignore_errors=True)
            with b.cv:
                self.soan_dang.pop(vid, None)
                con = vid in b.remote
            if con and rc:
                self.finish(vid, rc if rc > 0 else 1, {"soan": tien_do.tail(log)})
            elif not con:
                self.clean(vid)

    def finish(self, vid: str, rc: int, chat=None) -> bool:
        b = self.b
        with b.cv:
            slot = b.remote.pop(vid, None)
            if not slot:
                return False
            b.save()
            b.cv.notify_all()
        threading.Thread(target=self.wrap_up, args=(vid, slot, rc, chat), daemon=True).start()
        return True

    def wrap_up(self, vid: str, slot: dict, rc: int, chat):
        b, log = self.b, None
        try:
            if slot["job"].get("ban_hang"):
                log = str((chat or {}).get("soan") or "")
                full = self.inbox / f"{vid}.full.mp4"
                if rc != -100 and "soan" not in (chat or {}) and (rc or not chat or not full.exists()):   # máy phụ không dựng được: VPS tự làm, giọng đã đọc vẫn dùng lại
                    print(f"Máy phụ không dựng được video bán hàng, mã {rc}", flush=True)
                    with b.cv:
                        b.remote[vid] = slot
                        self.release(vid, lost=2)
                    return
            if rc == 0:
                full, clip = self.inbox / f"{vid}.full.mp4", self.inbox / f"{vid}.tg.mp4"
                if not full.exists() or not chat:
                    rc = 1
                else:
                    self.videos.mkdir(parents=True, exist_ok=True)
                    os.replace(full, self.videos / f"{vid}.mp4")
                    sent = b.send_video(self.videos / f"{vid}.mp4" if chat.get("same") else clip, str(chat.get("caption") or ""),
                                 chat.get("size") or [1080, 1920])
                    log = log if log is None else ban_hang.DA_GUI + "\n" if sent else ""
            b.after_job(slot["job"], vid, slot["started"], rc, times={**tien_do.clean_times((chat or {}).get("times")), "where": "máy Windows"}, log=log)
        except Exception as e:
            print("Lỗi nhận video từ máy phụ:", type(e).__name__, str(e)[:200], flush=True)
        self.clean(vid)

    def cancel(self, vid: str) -> bool:
        """Người dùng bấm dừng: bỏ ngay ở đây, máy phụ biết ở lần báo kế tiếp."""
        with self.b.cv:
            slot = self.b.remote.pop(vid, None)
            self.b.save()
        self.clean(vid)
        if slot:
            threading.Thread(target=self.b.after_job, args=(slot["job"], vid, slot["started"], -1, True, None, ""), daemon=True).start()
        return bool(slot)

    def clean(self, vid: str):
        self.b.kill(self.soan_dang.get(vid))
        for f in self.inbox.glob(f"{vid}.*"):
            if f.is_file():   # thư mục nháp thì soan() tự dọn
                f.unlink(missing_ok=True)

    # --- kho và file -------------------------------------------------------

    def store(self) -> dict:
        with self.cache_lock:
            files = listing(self.assets, self.cache)
        return {"files": files, **{k: khong_anh(FileDict(self.assets / f"_{k}.pkl")) for k in ("chars", "shots")}}

    def merge(self, q: dict) -> dict:
        for k in ("chars", "shots"):
            new = q.get(k)
            if isinstance(new, dict) and new:
                with FileDict(self.assets / f"_{k}.pkl").edit() as data:
                    data.update({str(a): {**{x: y for x, y in (data.get(a) or {}).items() if isinstance(y, bytes)}, **v} for a, v in new.items() if isinstance(v, dict)})
        return {}

    def upload(self, q: dict, body, size: int) -> dict:
        """Nhận một đoạn file: kind=kho (vào kho chung) hoặc full/tg (video của việc đang làm). Lệch chỗ thì báo để gửi lại."""
        kind, name, at = q.get("kind"), str(q.get("name")), int(q.get("at") or 0)
        if kind == "kho":
            out = shared_file(self.assets, name)
            part = self.inbox / ("kho." + hashlib.md5(name.encode()).hexdigest() + ".part")
        elif kind in ("full", "tg") and name in self.b.remote:
            out = self.inbox / f"{name}.{kind}.mp4"
            part = out.with_suffix(".part")
        else:
            raise Denied("Việc này không còn nữa.", 409)
        with self.up_lock:
            self.inbox.mkdir(parents=True, exist_ok=True)
            have = part.stat().st_size if at and part.exists() else 0
            if at != have or at + size > MAX_FILE:
                body.read(size)
                return {"at": have}
            with open(part, "r+b" if at else "wb") as f:
                f.seek(at)
                left = size
                while left:
                    x = body.read(min(left, 256 * 1024))
                    if not x:
                        raise ConnectionResetError("đứt giữa chừng")
                    f.write(x)
                    left -= len(x)
            if q.get("end") == "1":
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(part, out)
        return {"at": at + size}

    # --- yêu cầu từ máy phụ --------------------------------------------------

    def handle(self, h, method: str):
        """h: vps_web.Handler. Mọi địa chỉ /may/... đi qua đây."""
        u = urlsplit(h.path)
        size = int(h.headers.get("Content-Length") or 0)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            up = u.path == "/may/nop"
            if not 0 <= size <= (PART if up else 4 * 1024 * 1024):
                raise Denied("Nội dung quá dài.", 413)
            if u.path != "/may/ghep":
                got = (h.headers.get("X-May") or "").encode()
                if not self.paired or not hmac.compare_digest(got, self.conf["secret"].encode()):
                    raise Denied("Máy này chưa được ghép.", 401)
                self.seen = time.time()
            if method == "GET" and u.path == "/may/ma-nguon":
                h.reply(200, code_zip(), "application/zip", X_Version=self.version)
                return
            if method == "GET" and u.path == "/may/file":
                h.reply(200, shared_file(self.assets, q.get("name", "")).read_bytes(), "application/octet-stream")
                return
            if method == "GET" and u.path == "/may/goi":
                f = self.inbox / f"{q.get('vid')}.goi.zip"
                if q.get("vid") not in self.b.remote:
                    raise Denied("Việc này không còn nữa.", 409)
                h.reply(200, f.read_bytes(), "application/zip")
                return
            if method != "POST":
                raise Denied("Không có", 404)
            if up:
                self.b.remote.get(q.get("name"), {})["beat"] = time.time()
                h.json(self.upload(q, h.rfile, size))
                return
            d = json.loads(h.rfile.read(size) or b"{}")
            if u.path == "/may/xong":
                h.json({"go": self.finish(str(d.get("vid")), int(d.get("rc") or 0), d.get("chat"))})
                return
            act = {"/may/ghep": self.pair, "/may/viec": self.take, "/may/bao": self.beat, "/may/doc": self.read_done, "/may/goi": self.goi, "/may/kho": lambda _: self.store(),
                   "/may/gop": self.merge}.get(u.path)
            if not act:
                raise Denied("Không có", 404)
            h.json(act(d))
        except Denied as e:
            h.close_connection = True  # có thể còn phần chưa đọc
            h.json({"error": str(e)}, e.code)
        except FileNotFoundError:
            h.json({"error": "Không có file này"}, 404)
        except (ValueError, TypeError, AttributeError) as e:
            h.close_connection = True
            h.json({"error": f"Yêu cầu không đúng ({type(e).__name__})"}, 400)


class Denied(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code
