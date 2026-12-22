"""Giao diện web của bot, mở ngay trong Telegram bằng nút "Mở app" cạnh ô nhập chữ (Telegram Mini App).

- Máy chủ web chỉ nghe trên 127.0.0.1. cloudflared (Cloudflare Quick Tunnel, miễn phí, không cần tài khoản hay tên
  miền) gọi ra ngoài và cho một địa chỉ https://....trycloudflare.com, nên VPS vẫn không mở cổng nào.
- Địa chỉ đổi mỗi lần đường hầm chạy lại; bot tự gắn địa chỉ mới vào nút.
- Ai biết địa chỉ cũng tải được trang trống, nhưng mọi dữ liệu và thao tác đều cần chữ ký do Telegram cấp cho đúng
  TELEGRAM_CHAT_ID (login bên dưới). Ảnh và video dùng link có chữ ký riêng, có hạn.
"""
import hashlib
import hmac
import io
import json
import os
import pickle
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, quote, urlsplit

import requests

HERE = Path(__file__).resolve().parent
CF_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-"
SDK_URL = "https://telegram.org/js/telegram-web-app.js"
LOGIN_MAX_AGE = 24 * 3600   # chữ ký của Telegram cũ hơn thì phải mở lại app
SESSION = 12 * 3600
MAX_BODY = 64 * 1024
MAX_PHOTO = 4 * 1024 * 1024  # trang đã thu nhỏ ảnh trước khi gửi
MAX_TEXT = 6000
CHUNK = 256 * 1024


class Bad(Exception):
    """Lỗi báo thẳng cho người dùng."""

    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


def check_init_data(raw: str, token: str, chat: str, now=None) -> bool:
    """Chữ ký Telegram gửi kèm khi mở app: đúng bot này, còn mới, và đúng người chủ."""
    try:
        data = dict(parse_qsl(raw, keep_blank_values=True, strict_parsing=True))
        got = data.pop("hash")
        text = "\n".join(f"{k}={data[k]}" for k in sorted(data))
        key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(hmac.new(key, text.encode(), hashlib.sha256).hexdigest().encode(), got.encode()):
            return False
        age = (now or time.time()) - int(data["auth_date"])
        return -300 < age < LOGIN_MAX_AGE and str(json.loads(data["user"])["id"]) == chat
    except (KeyError, ValueError, TypeError):
        return False


class Web:
    def __init__(self, bot):
        self.b, self.vb = bot, sys.modules[type(bot).__module__]  # vps_bot (tên là __main__ khi chạy thẳng)
        self.secret = secrets.token_bytes(32)  # khởi động lại thì phiên cũ hết hiệu lực
        self.act_lock = threading.Lock()
        self.seen = 0.0
        self.url, self.error = "", "đang bật, chờ khoảng một phút"
        self.sdk = b""
        self.port = 0
        self.lib = []                    # việc thêm vào kho đang chạy hoặc bị lỗi: [{id, kind, name, error}]
        self.lib_lock = threading.Lock()  # làm từng việc một cho nhẹ máy

    # --- chữ ký ----------------------------------------------------------

    def sign(self, what: str, ttl: int = SESSION, now=None) -> str:
        exp = str(int((now or time.time()) + ttl))
        return exp + "." + hmac.new(self.secret, f"{what}|{exp}".encode(), hashlib.sha256).hexdigest()

    def valid(self, what: str, sig: str) -> bool:
        exp, _, mac = (sig or "").partition(".")
        if not exp.isdecimal() or int(exp) < time.time():
            return False
        want = hmac.new(self.secret, f"{what}|{exp}".encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(want.encode(), mac.encode())

    def link(self, path: str) -> str:
        """Link ảnh/video có chữ ký. Hạn làm tròn theo giờ để link không đổi mỗi lần hỏi (khỏi tải lại)."""
        return f"{path}?k={self.sign(path, now=time.time() // 3600 * 3600)}"

    # --- dữ liệu cho trang -----------------------------------------------

    def watching(self) -> bool:
        return time.time() - self.seen < 25

    def options(self) -> dict:
        vb, b = self.vb, self.b
        return {"styles": vb.STYLES, "voices": vb.VOICES, "lengths": vb.LENGTHS, "settings": vb.SETTINGS, "lib": [dict(x) for x in self.lib],
                "price": vb.IMAGE_PRICE,
                "bgs": [{"id": k, "name": m["place"], "img": self.link(f"/media/bg/{k}")} for k, m in self.own_bgs()],
                "musics": [[v, name] for v, name in b.musics().values()],
                "chars": [{"id": c, "name": m["name"], "gender": {"male": "nam", "female": "nữ"}.get(m.get("gender"), ""),
                           "age": str(m.get("age") or ""), "img": self.link(f"/media/char/{c}")}
                          for c, m in b.chars().items()]}

    def own_bgs(self) -> list:
        try:
            shots = pickle.loads((self.vb.ASSETS / "_shots.pkl").read_bytes())
        except Exception:
            return []
        return sorted(((k, m) for k, m in shots.items() if isinstance(m, dict) and m.get("own")),
                      key=lambda x: -x[1].get("created", 0))

    def videos(self) -> list:
        out = []
        for f in sorted(self.vb.VIDEOS.glob("*.mp4"), reverse=True):
            info = self.vb.read_json(f.with_suffix(".json"), None)
            if info:  # chưa có file thông tin là chưa làm xong
                out.append({"id": f.stem, "title": info.get("title") or "Video", "created": info.get("created", 0),
                            "mb": round(f.stat().st_size / 1048576, 1), "post": info.get("post") or {},
                            "src": self.link(f"/media/video/{f.stem}")})
        return out

    def draft(self, n: str, d: dict) -> dict:
        out = {"n": n, "stage": d["stage"], "text": d["text"], "opts": d["opts"], "note": d.get("note", ""),
               "busy": (d.get("busy") or {}).get("task", "")}
        if d["stage"] == "ideas":
            out["ideas"] = d["ideas"]
        elif d["stage"] == "script":
            sc = d["script"]
            voice, main = self.vb.narrator(sc, d.get("series"))
            out.update(title=sc["title"], style=self.vb.STYLES.get(sc.get("style"), "").split(" (")[0], new_images=d["new_images"], new_chars=d["new_chars"],
                       cost=d["new_images"] * self.vb.IMAGE_PRICE, auto_voice=voice, main=main,
                       shots=[{"t": s["text"], "c": s.get("chapter") or "",
                               "s": "" if (s.get("speaker") or "narrator") == "narrator" else s["speaker"]}
                              for s in sc["shots"]])
        elif d["stage"] == "next":
            out.update(name=d["series"]["name"], ep=len(d["series"]["past"]) + 1)
        return out

    def state(self) -> dict:
        b = self.b
        with b.cv:
            cur = b.current
            st = {"opts": b.opts, "drafts": [self.draft(n, d) for n, d in reversed(list(b.drafts.items()))],
                  "job": cur and {"title": cur["script"]["title"], "started": int(b.started), "step": b.last_step()},
                  "queue": [{"id": str(j.get("id", "")), "title": j["script"]["title"]} for j in b.queue]}
            text = json.dumps(st, ensure_ascii=False)  # chép ra trong lúc còn giữ khoá
        return {**json.loads(text), **self.options(), "videos": self.videos()}

    # --- thao tác --------------------------------------------------------

    def clean_opts(self, o, old: dict) -> dict:
        if not isinstance(o, dict):
            return dict(old)
        have, musics = self.b.chars(), {v for v, _ in self.b.musics().values()}
        chars = o.get("chars") if isinstance(o.get("chars"), list) else old["chars"]
        pick = lambda k, allowed: o[k] if isinstance(o.get(k), str) and o[k] in allowed else old[k]  # noqa: E731
        return {**old, "style": o["style"] if o.get("style") in list(self.vb.STYLES) else old.get("style", "2d"),
                "voice": pick("voice", self.vb.VOICES), "length": pick("length", self.vb.LENGTHS),
                "music": pick("music", musics), "setting": o["setting"] if o.get("setting") in list(self.vb.SETTINGS) else old.get("setting", "auto"),
                "series": bool(o.get("series", old.get("series"))),
                "chars": [c for c in dict.fromkeys(str(c) for c in chars) if c in have][:3]}

    def remember(self, opts: dict):
        self.b.opts = {**opts, "chars": list(opts["chars"]), "setting": "auto"}  # chat không có nút Bối cảnh

    def act(self, path: str, q: dict):
        with self.act_lock:  # bấm hai lần liền: lần sau thấy trạng thái mới
            {"/api/new": self.new, "/api/draft": self.on_draft, "/api/job": self.on_job,
             "/api/video": self.on_video, "/api/library": self.on_library}[path](q)

    def new(self, q: dict):
        b, what = self.b, q.get("action")
        text = str(q.get("text") or "").strip()[:MAX_TEXT]
        if what not in ("ideas", "write", "auto"):
            raise Bad("Thao tác không đúng.")
        if not text and what != "ideas":
            raise Bad("Bạn nhập ý tưởng trước nhé.")
        with b.cv:
            opts = self.clean_opts(q.get("opts"), b.opts)
            self.remember(opts)
            seen = [t for d in b.drafts.values() for t in d.get("seen", [])][-30:]
        n = b.new_draft(text=text or self.vb.ANY_TOPIC, opts=opts, web=True, seen=seen)
        b.start_task(n, "ideas" if what == "ideas" else "write", auto=what == "auto")

    def on_draft(self, q: dict):
        b, n, what, arg = self.b, str(q.get("n")), q.get("action"), q.get("arg")
        with b.cv:
            d = b.drafts.get(n)
            if d is None:
                raise Bad("Mục này không còn nữa.", 409)
            if d.get("busy"):
                if what == "stop":
                    del d["busy"]
                    b.save()
                    return
                raise Bad("Mục này đang được viết, chờ chút nhé.", 409)
            if isinstance(q.get("opts"), dict):
                d["opts"] = self.clean_opts(q["opts"], d["opts"])
                self.remember(d["opts"])
                b.save()
        stage = d["stage"]
        if what == "opts":
            b.show(n)
        elif what == "ideas" and stage in ("idea", "ideas"):
            b.start_task(n, "ideas")
        elif what == "pick" and stage == "ideas" and isinstance(arg, int) and 0 <= arg < len(d["ideas"]):
            b.pick_idea(n, d["ideas"][arg])
        elif what in ("write", "last"):
            if stage == "next":
                d["series"]["last"] = what == "last"
            b.start_task(n, "write")
        elif what == "edit" and stage == "script" and str(arg or "").strip():
            b.start_task(n, "edit", request=str(arg).strip()[:2000])
        elif what == "go" and stage == "script":
            b.enqueue(n)
        elif what == "drop":
            with b.cv:
                b.drafts.pop(n, None)
                if b.editing == n:
                    b.editing = None
                b.save()
            if d.get("msg"):
                b.strip(d["msg"])
        else:
            raise Bad("Thao tác không đúng.")

    def on_job(self, q: dict):
        b = self.b
        with b.cv:
            if q.get("action") == "stop":
                if b.current and int(b.started) == q.get("started"):  # đúng video đang thấy trên màn hình
                    b.cancelled = True
                    b.kill(b.proc)
            elif q.get("action") == "unqueue":
                job = next((j for j in b.queue if str(j.get("id", "")) == str(q.get("id"))), None)
                if job:
                    b.queue.remove(job)
                    b.new_draft(**{**job, "stage": "script", "web": True, "note": "Đã lấy ra khỏi hàng chờ."})
            else:
                raise Bad("Thao tác không đúng.")

    def on_video(self, q: dict):
        vid = str(q.get("id"))
        if q.get("action") != "delete" or not re.fullmatch(r"\d{1,20}", vid):
            raise Bad("Thao tác không đúng.")
        for ext in (".mp4", ".json"):
            (self.vb.VIDEOS / (vid + ext)).unlink(missing_ok=True)

    def on_library(self, q: dict):
        """Thêm hoặc xoá nhân vật, ảnh nền của người dùng. Chạy ngầm, trang tự thấy khi xong."""
        what, name = q.get("action"), " ".join(str(q.get("name") or "").split())
        if what == "dismiss":
            self.lib = [x for x in self.lib if x["id"] != q.get("id") or not x["error"]]
            return
        if sum(not x["error"] for x in self.lib) >= 5:
            raise Bad("Đang có nhiều việc chờ, bạn thử lại sau nhé.", 409)
        if what == "char":
            name = name[:24]
            age = str(q.get("age") or "").strip()
            if not name:
                raise Bad("Bạn nhập tên nhân vật nhé.")
            if name.lower() in [m["name"].strip().lower() for m in self.b.chars().values()]:
                raise Bad(f"Đã có nhân vật tên {name}, bạn đặt tên khác nhé.")
            task = {"task": "char", "name": name, "gender": "female" if q.get("gender") == "female" else "male",
                    "age": age if age.isdecimal() and len(age) < 4 else "", "desc": str(q.get("desc") or "").strip()[:600]}
        elif what == "bg":
            name = name[:60]
            if not name or not q.get("data"):
                raise Bad("Bạn chọn ảnh và đặt tên nơi chốn nhé.")
            task = {"task": "bg", "name": name, "data": str(q["data"])}
        elif what in ("del_char", "del_bg"):
            kind, cid = what[4:], str(q.get("id"))
            if cid not in (self.b.chars() if kind == "char" else dict(self.own_bgs())):
                raise Bad("Mục này không còn nữa.", 409)
            if self.b.current:
                raise Bad("Đang làm video, bạn chờ xong rồi xoá nhé.", 409)
            res = self.b.run_task({"task": "delete", "kind": kind, "id": cid})
            if not res.get("ok"):
                raise Bad("Chưa xoá được, bạn thử lại nhé.")
            return
        else:
            raise Bad("Thao tác không đúng.")
        item = {"id": secrets.token_hex(4), "kind": what, "name": name, "error": ""}
        self.lib = [*self.lib, item]
        threading.Thread(target=self.run_library, args=(task, item), daemon=True).start()

    def run_library(self, task: dict, item: dict):
        with self.lib_lock:
            try:
                res = self.b.run_task(task)
            except Exception as e:
                res = {"ok": False, "error": type(e).__name__}
        if res.get("ok"):
            self.lib = [x for x in self.lib if x is not item]
        else:
            print("Lỗi thêm vào kho:", res.get("error"), flush=True)
            item["error"] = str(res.get("error") or "không rõ lý do")[:200]
        if not self.watching():
            what = "nhân vật" if item["kind"] == "char" else "ảnh nền"
            self.b.say(f"Chưa thêm được {what} {item['name']}: {item['error']}" if item["error"] else
                       f"Đã thêm {what} {item['name']}.")

    def image(self, kind: str, cid: str) -> bytes:
        """Ảnh nhỏ của nhân vật hoặc nền, làm một lần rồi giữ lại."""
        folder = self.vb.ASSETS / ("ai_chars" if kind == "char" else "bg_tp")
        names = [f"{cid}/stand.png", f"{cid}/stand.raw.png"] if kind == "char" else [f"{cid}.png"]
        src = next((folder / x for x in names if (folder / x).exists()), None)
        if not src:
            raise Bad("Không có ảnh", 404)
        out = self.vb.DATA / "thumbs" / f"{cid}.png"
        if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
            from PIL import Image

            im = Image.open(src).convert("RGBA")
            im.thumbnail((300, 300))
            buf = io.BytesIO()
            im.save(buf, "PNG")
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix(f".{threading.get_ident()}")
            tmp.write_bytes(buf.getvalue())
            tmp.replace(out)
        return out.read_bytes()

    # --- máy chủ và đường hầm --------------------------------------------

    def help(self) -> str:
        if self.url:
            return "Bấm nút \"Mở app\" ở góc trái ô nhập chữ để mở giao diện. Không thấy nút hoặc app không tải được thì nhắn /app."
        return f"Giao diện web chưa sẵn sàng: {self.error}. Trong lúc chờ bạn vẫn nhắn ý tưởng ở đây được."

    def button(self) -> dict:
        return {"inline_keyboard": [[{"text": "Mở app", "web_app": {"url": self.url + "/"}}]]}

    def send_button(self):
        """Lệnh /app: nút mở app nằm ngay trong tin nhắn, luôn là địa chỉ đang dùng."""
        b = self.b
        if not self.url:
            b.say(self.help())
            return
        r = b.say("Bấm nút dưới đây để mở app.", reply_markup=self.button())
        with b.cv:
            b.app_msg = (r.get("result") or {}).get("message_id")
            b.save()

    def start(self):
        try:
            self.serve()
        except OSError as e:  # không có giao diện thì bot vẫn chạy
            self.error = f"không bật được máy chủ web ({type(e).__name__})"
            print("Giao diện web:", self.error, flush=True)
            return
        threading.Thread(target=self.tunnel, daemon=True).start()

    def serve(self) -> int:
        web = self
        srv = ThreadingHTTPServer(("127.0.0.1", 0), type("H", (Handler,), {"web": web}))
        srv.daemon_threads = True
        self.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        threading.Thread(target=self.load_sdk, daemon=True).start()
        return self.port

    def load_sdk(self):
        """Thư viện của Telegram, tải về rồi phát lại từ đây: mạng ở Việt Nam có nơi chặn telegram.org.
        Thiếu nó thì trang vẫn chạy, chỉ kém vài tiện ích."""
        for wait in (0, 10, 60, 600):
            time.sleep(wait)
            try:
                r = requests.get(SDK_URL, timeout=20)
                r.raise_for_status()
                self.sdk = r.content
                return
            except requests.RequestException as e:
                print("Chưa tải được thư viện Telegram:", type(e).__name__, flush=True)

    def cloudflared(self) -> Path:
        """Chương trình đường hầm, lấy bản mới nhất từ trang phát hành chính thức; quá 60 ngày thì tải lại."""
        exe = self.vb.DATA / "bin" / "cloudflared"
        if exe.exists() and time.time() - exe.stat().st_mtime < 60 * 86400:
            return exe
        arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(os.uname().machine, os.uname().machine)
        tmp = exe.with_suffix(".tmp")
        try:
            exe.parent.mkdir(parents=True, exist_ok=True)
            with requests.get(CF_URL + arch, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for part in r.iter_content(1 << 20):
                        f.write(part)
            tmp.chmod(0o755)
            subprocess.run([str(tmp), "--version"], check=True, capture_output=True, timeout=30)  # tải thiếu là lỗi
            tmp.replace(exe)
        except Exception:
            tmp.unlink(missing_ok=True)
            if not exe.exists():
                raise
        return exe

    def tunnel(self):
        """Giữ đường hầm luôn chạy: chết hoặc mất kết nối thì mở cái mới. Mở quá dày sẽ bị Cloudflare từ chối."""
        wait = 15
        while True:
            t0 = time.time()
            try:
                self.run_tunnel(self.cloudflared())
            except Exception as e:
                self.error = f"chưa tải hoặc chạy được chương trình kết nối ({type(e).__name__}), máy đang tự thử lại"
                print("Giao diện web:", type(e).__name__, str(e)[:200], flush=True)
            self.url = ""
            wait = 15 if time.time() - t0 > 600 else min(wait * 2, 240)
            time.sleep(wait)

    def run_tunnel(self, exe: Path):
        self.error = "đang kết nối, chờ khoảng một phút"
        proc = subprocess.Popen([str(exe), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{self.port}"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace",
                                env={k: v for k, v in os.environ.items() if not k.startswith("TUNNEL_")})
        found, ready, last = [], threading.Event(), []

        def read():
            for line in proc.stderr:
                last[:] = [*last, line.strip()][-5:]
                m = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
                if m and not found:
                    found.append(m.group())
                if "Registered tunnel connection" in line:
                    ready.set()
        threading.Thread(target=read, daemon=True).start()
        try:
            if not ready.wait(150) or not found:
                self.error = "chưa kết nối được tới Cloudflare, máy đang tự thử lại"
                print("Không mở được đường hầm:", " | ".join(last)[-600:], flush=True)
                return
            time.sleep(5)  # chờ địa chỉ mới có hiệu lực
            fails, worked = 0, False
            while proc.poll() is None:
                if not self.url:
                    self.publish(found[0])  # Telegram chưa nhận thì vòng sau gắn lại
                got = self.probe(found[0])
                worked = worked or got is True
                # Không gọi được (None) từ lần đầu thường do VPS nhớ nhầm địa chỉ mới là chưa có, chứ đường hầm vẫn thông
                fails = 0 if got or (got is None and not worked) else fails + 1
                if fails >= 4:
                    print("Đường hầm không còn thông, mở lại.", flush=True)
                    return
                time.sleep(20 if fails or not self.url else 60)
            print("Đường hầm dừng:", " | ".join(last)[-600:], flush=True)
        finally:
            proc.kill()
            proc.wait()

    def probe(self, url: str):
        """Thử vào app từ ngoài internet: True là được, False là Cloudflare báo đường hầm hỏng, None là không gọi được."""
        try:
            return requests.get(url + "/health", timeout=20).text == self.health()
        except requests.RequestException:
            return None

    def health(self) -> str:
        return hashlib.sha256(self.secret).hexdigest()[:16]

    def publish(self, url: str):
        """Gắn địa chỉ mới vào nút "Mở app" cạnh ô nhập chữ."""
        b = self.b
        r = self.vb.tg_call(b.token, "setChatMenuButton", chat_id=b.chat,
                            menu_button={"type": "web_app", "text": "Mở app", "web_app": {"url": url + "/"}})
        if not r.get("ok"):
            self.error = "Telegram chưa nhận nút Mở app, máy đang tự thử lại"
            print("Không gắn được nút Mở app:", r.get("description"), flush=True)
            return
        self.url = url
        print("Giao diện web đã sẵn sàng", flush=True)
        if b.app_msg:  # nút trong tin nhắn /app gần nhất cũng phải theo địa chỉ mới
            self.vb.tg_call(b.token, "editMessageReplyMarkup", chat_id=b.chat, message_id=b.app_msg,
                            reply_markup=self.button())
        if not b.web_told:
            b.say("Tool đã có giao diện để bấm chọn ngay trong Telegram. " + self.help())
            with b.cv:
                b.web_told = True
                b.save()


class Handler(BaseHTTPRequestHandler):
    web: Web
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *a):
        pass  # địa chỉ có chứa chữ ký, không ghi log

    def reply(self, code: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8", **headers):
        self.send_response(code)
        head = {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                **{k.replace("_", "-"): v for k, v in headers.items()}}
        for k, v in head.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, data, code: int = 200):
        self.reply(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        u = urlsplit(self.path)
        try:
            if u.path == "/":
                self.reply(200, (HERE / "vps_web.html").read_bytes(), "text/html; charset=utf-8",
                           Content_Security_Policy="default-src 'none'; script-src 'self' 'unsafe-inline'; "
                           "style-src 'unsafe-inline'; img-src 'self' blob:; media-src 'self'; connect-src 'self'; "
                           "base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org")
            elif u.path == "/tg.js":
                self.reply(200, self.web.sdk, "text/javascript; charset=utf-8")
            elif u.path == "/health":
                self.reply(200, self.web.health().encode())
            elif u.path.startswith("/media/"):
                self.media(u.path, parse_qs(u.query))
            else:
                self.reply(404)
        except Bad as e:
            self.reply(e.code, str(e).encode())
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    do_HEAD = do_GET

    def media(self, path: str, q: dict):
        if not self.web.valid(path, q.get("k", [""])[0]):
            raise Bad("Link đã hết hạn, bạn mở lại app nhé.", 403)
        m = re.fullmatch(r"/media/(char|bg|video)/(\w{1,40})", path)
        if not m:
            raise Bad("Không có file này", 404)
        if m[1] != "video":
            self.reply(200, self.web.image(m[1], m[2]), "image/png", Cache_Control="private, max-age=3600")
            return
        f = self.web.vb.VIDEOS / f"{m[2]}.mp4"
        try:
            fh = open(f, "rb")
        except OSError:
            raise Bad("Video này đã bị xoá", 404)
        with fh:
            self.send_file(fh, os.fstat(fh.fileno()).st_size, f, "dl" in q)

    def send_file(self, fh, size: int, f: Path, download: bool):
        """Có hỗ trợ Range: iPhone chỉ phát video khi máy chủ trả được từng đoạn."""
        a, b, code = 0, size - 1, 200
        r = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if r and (r[1] or r[2]):
            a = int(r[1]) if r[1] else max(0, size - int(r[2]))
            b = min(int(r[2]), size - 1) if r[1] and r[2] else size - 1
            if a > b:
                self.reply(416, Content_Range=f"bytes */{size}")
                return
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(b - a + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, max-age=3600")
        if code == 206:
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        if download:
            title = self.web.vb.read_json(f.with_suffix(".json"), {}).get("title") or "video"
            name = quote(re.sub(r"[^\w \-]", "", title).strip()[:80] or "video")
            self.send_header("Content-Disposition", f"attachment; filename=\"video.mp4\"; filename*=UTF-8''{name}.mp4")
            self.send_header("Access-Control-Allow-Origin", "https://web.telegram.org")
        self.end_headers()
        if self.command == "HEAD":
            return
        fh.seek(a)
        left = b - a + 1
        while left > 0:
            part = fh.read(min(CHUNK, left))
            if not part:
                self.close_connection = True
                break
            self.wfile.write(part)
            left -= len(part)

    def do_POST(self):
        w = self.web
        try:
            size = int(self.headers.get("Content-Length") or -1)
            if not 0 <= size <= (MAX_PHOTO if self.path == "/api/library" else MAX_BODY):
                self.close_connection = True
                raise Bad("Nội dung quá dài.", 413)
            try:
                q = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                q = None
            if not isinstance(q, dict):
                raise Bad("Yêu cầu không đúng.")
            if self.path == "/api/login":
                if not check_init_data(str(q.get("init") or ""), w.b.token, w.b.chat):
                    raise Bad("Giao diện này chỉ mở được từ nút \"Mở app\" trong bot Telegram của chủ máy.", 403)
                self.json({"token": w.sign("session")})
                return
            if not w.valid("session", self.headers.get("X-Session") or ""):
                raise Bad("Hết phiên", 401)
            w.seen = time.time()
            if self.path in ("/api/new", "/api/draft", "/api/job", "/api/video", "/api/library"):
                w.act(self.path, q)
            elif self.path != "/api/state":
                raise Bad("Không có", 404)
            st = w.state()
            v = hashlib.md5(json.dumps(st, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            self.json({"v": v} if q.get("v") == v else {"v": v, **st})
        except Bad as e:
            self.json({"error": str(e)}, e.code)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            print("Lỗi giao diện web:", type(e).__name__, str(e)[:200], flush=True)
            self.json({"error": "Máy gặp lỗi, bạn thử lại nhé."}, 500)
