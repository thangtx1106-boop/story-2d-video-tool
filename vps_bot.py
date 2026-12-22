"""Chạy tool trên VPS, điều khiển bằng Telegram: nhắn ý tưởng cho bot, bấm nút, video gửi về ngay trong chat.

- `python vps_bot.py setup`: nhập key (chép từ Modal hoặc tự gõ), chép nhân vật/nền đã lưu. install.sh gọi lệnh này.
- `python vps_bot.py`: chạy bot (systemd service "story-video").
Bot chỉ gọi ra ngoài, không mở cổng nào trên VPS, và chỉ nghe đúng TELEGRAM_CHAT_ID của chủ máy.
Mỗi video chạy local_run.py trong tiến trình riêng: xong là trả lại RAM, lỗi cũng không làm bot chết.
"""
import getpass
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import warnings
from pathlib import Path

import requests

warnings.filterwarnings("ignore", message=".*Python 3.10.*")  # modal nhắc đổi bản Python, không ảnh hưởng

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("DATA_DIR") or HERE.parent / "data")
ASSETS = DATA / "assets"
KEYS_FILE = DATA / "keys.json"
STATE_FILE = DATA / "state.json"
LOG_FILE = DATA / "last_job.log"
TMP = DATA / "tmp"
TG_API = os.environ.get("TG_API") or "https://api.telegram.org"
JOB_TIMEOUT = 90 * 60
MAX_IDEAS = 50

# tên biến môi trường của local_run.py -> tên trong kho key của web
KEY_NAMES = {"LLM_API_KEY": "api_key", "LLM_BASE_URL": "base_url", "LLM_MODEL": "model", "TOPAPI_KEY": "topapi_key",
             "TELEGRAM_BOT_TOKEN": "telegram_bot_token", "TELEGRAM_CHAT_ID": "telegram_chat_id"}
REQUIRED = ("LLM_API_KEY", "TOPAPI_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")

HELP = ("Nhắn cho mình ý tưởng video (một câu cũng được), rồi bấm chọn giọng đọc. Video xong sẽ gửi về đây.\n\n"
        "/trangthai: xem máy đang làm gì\n/huy: dừng video đang làm và xoá hàng chờ")


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # chỉ chủ file đọc được
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    tmp.replace(path)


def tg_call(token: str, method: str, http_timeout: int = 30, **params) -> dict:
    """Gọi Telegram. Không bao giờ để lộ token trong thông báo lỗi (địa chỉ có chứa token)."""
    try:
        return requests.post(f"{TG_API}/bot{token}/{method}", json=params, timeout=http_timeout).json()
    except Exception as e:
        return {"ok": False, "error_code": 0, "description": f"không kết nối được Telegram ({type(e).__name__})"}


# ---------------------------------------------------------------------------
# Cài đặt: nhập key
# ---------------------------------------------------------------------------

def ask(label: str, secret: bool = True, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    v = (getpass.getpass if secret else input)(f"{label}{hint}: ").strip()
    return v or default


def copy_from_modal() -> dict:
    """Chép key, nhân vật, nền, tranh đã lưu trên Modal. Token Modal chỉ dùng lúc này, không lưu lại."""
    print("\nChép key và nhân vật cũ từ Modal:")
    print("  Vào modal.com > Settings > API Tokens > New Token, chép cả dòng lệnh 'modal token set ...'")
    print("  rồi dán vào đây. Chữ dán vào sẽ KHÔNG hiện lên, cứ bấm Enter.")
    print("  Không có thì để trống, bấm Enter để tự nhập từng key.")
    raw = ask("Token Modal")
    ident, sec = re.search(r"ak-[A-Za-z0-9]+", raw), re.search(r"as-[A-Za-z0-9]+", raw)
    if not raw:
        return {}
    if ident and not sec:
        sec = re.search(r"as-[A-Za-z0-9]+", ask("Token Secret (as-...)"))
    if not ident or not sec:
        print("  Không thấy đủ token ak-... và as-..., chuyển sang tự nhập key.")
        return {}
    env = {**os.environ, "MODAL_TOKEN_ID": ident.group(), "MODAL_TOKEN_SECRET": sec.group(), "ASSETS": str(ASSETS)}
    got = DATA / "modal_keys.json"
    got.unlink(missing_ok=True)
    print("  Đang đọc từ Modal, chờ 1-3 phút...", flush=True)
    try:  # tiến trình riêng để mạng tới Modal có treo cũng không kẹt bộ cài
        subprocess.run([sys.executable, str(HERE / "vps_bot.py"), "modal-copy"], cwd=HERE, env=env, timeout=900)
    except subprocess.TimeoutExpired:
        print("  Modal trả lời quá lâu, bỏ qua phần còn lại.")
    saved = read_json(got, {})
    got.unlink(missing_ok=True)
    if not (ASSETS / ".pulled").exists():  # ảnh chưa về đủ: bỏ danh sách để không trỏ tới ảnh thiếu
        for n in ("_chars.pkl", "_shots.pkl"):
            (ASSETS / n).unlink(missing_ok=True)
        if saved:
            print("  Chưa chép được nhân vật cũ. Tool vẫn chạy, sẽ vẽ nhân vật mới khi cần.")
    if not saved:
        print("  Không đọc được key trên Modal (token sai hoặc đã xoá), chuyển sang tự nhập key.")
    return {env_name: str(saved[f]).strip() for env_name, f in KEY_NAMES.items() if saved.get(f)}


def modal_copy():
    """Chạy trong tiến trình riêng: ghi key ra file tạm, chép nhân vật/nền vào ASSETS."""
    import local_run

    saved = local_run.modal_dict("story-2d-keys").get("main", {}) or {}
    if saved:
        write_json(DATA / "modal_keys.json", saved)
        local_run.setup()
    sys.stdout.flush()
    os._exit(0)  # không chờ các luồng mạng còn treo


def check_keys(keys: dict) -> dict:
    """Thử từng key. Trả về {tên key: lỗi}."""
    bad = {}
    r = tg_call(keys["TELEGRAM_BOT_TOKEN"], "getMe")
    if not r.get("ok"):
        bad["TELEGRAM_BOT_TOKEN"] = r.get("description", "")
        bad["TELEGRAM_CHAT_ID"] = "chưa thử được"
    else:
        r = tg_call(keys["TELEGRAM_BOT_TOKEN"], "sendMessage", chat_id=keys["TELEGRAM_CHAT_ID"],
                    text="VPS đã kết nối được với Telegram.")
        if not r.get("ok"):
            bad["TELEGRAM_CHAT_ID"] = r.get("description", "")
    try:
        import app

        r = app.topapi_check_key(keys["TOPAPI_KEY"])
        if not r.get("ok"):
            bad["TOPAPI_KEY"] = str(r.get("error", ""))[:200]
    except Exception as e:
        bad["TOPAPI_KEY"] = type(e).__name__
    try:
        from openai import OpenAI

        OpenAI(api_key=keys["LLM_API_KEY"], base_url=keys["LLM_BASE_URL"], timeout=60, max_retries=1) \
            .chat.completions.create(model=keys["LLM_MODEL"], max_tokens=20,
                                     messages=[{"role": "user", "content": "Trả lời đúng một từ: OK"}])
    except Exception as e:
        bad["LLM_API_KEY"] = f"{type(e).__name__}: {str(e)[:200]}"
    return bad


def setup(force: bool = False) -> int:
    keys = read_json(KEYS_FILE, {})
    if all(keys.get(k) for k in REQUIRED) and not force:
        print("Dùng lại key đã lưu trên máy này.")
    else:
        keys = {**keys, **copy_from_modal()}
        if any(not keys.get(k) for k in REQUIRED):
            print("\nNhập key còn thiếu (dán vào sẽ không hiện chữ, cứ bấm Enter):")
        for k, label in (("LLM_API_KEY", "Key viết kịch bản (DeepSeek hoặc nơi bán key)"),
                         ("TOPAPI_KEY", "Key TopAPI (pk_...)"), ("TELEGRAM_BOT_TOKEN", "Token bot Telegram"),
                         ("TELEGRAM_CHAT_ID", "Chat ID Telegram (dãy số)")):
            if k == "TOPAPI_KEY":
                keys["LLM_BASE_URL"] = keys.get("LLM_BASE_URL") or ask("Base URL của key kịch bản", False,
                                                                       "https://api.deepseek.com")
                keys["LLM_MODEL"] = keys.get("LLM_MODEL") or ask("Tên model", False, "deepseek-flash")
            while not keys.get(k):
                keys[k] = ask(label, secret=k != "TELEGRAM_CHAT_ID")
        write_json(KEYS_FILE, keys)
    print("\nĐang thử các key...")
    bad = check_keys(keys)
    for k in REQUIRED:
        print(f"  {k}: " + (f"LỖI ({bad[k]})" if k in bad else "OK"))
    return 2 if bad else 0


# ---------------------------------------------------------------------------
# Bot
# ---------------------------------------------------------------------------

class Bot:
    def __init__(self):
        self.keys = read_json(KEYS_FILE, {})
        self.token, self.chat = self.keys["TELEGRAM_BOT_TOKEN"], str(self.keys["TELEGRAM_CHAT_ID"]).strip()
        st = read_json(STATE_FILE, {})
        self.offset = st.get("offset")
        self.ideas = st.get("ideas", {})    # ý tưởng chờ bấm nút
        self.queue = st.get("queue", [])    # đã bấm, chờ tới lượt
        self.interrupted = st.get("current")  # đang làm dở lúc máy tắt
        self.seq = st.get("seq", 0)
        self.current = None
        self.started = 0.0
        self.proc = None
        self.cancelled = False
        self.cv = threading.Condition(threading.RLock())

    def save(self):
        with self.cv:
            write_json(STATE_FILE, {"offset": self.offset, "ideas": self.ideas, "queue": self.queue,
                                    "current": self.current, "seq": self.seq})

    def say(self, text: str, **kw):
        r = tg_call(self.token, "sendMessage", chat_id=self.chat, text=text[:4000], **kw)
        if not r.get("ok"):
            print("Telegram:", r.get("description"), flush=True)
        return r

    def offer(self, idea: str, intro: str = "Làm video với ý tưởng này?"):
        """Hỏi lại trước khi làm, vì mỗi video tốn tiền vẽ ảnh."""
        with self.cv:
            self.seq += 1
            n = str(self.seq)
            self.ideas[n] = idea
            for old in list(self.ideas)[:-MAX_IDEAS]:
                del self.ideas[old]
            self.save()
        short = idea if len(idea) <= 300 else idea[:300] + "..."
        self.say(f"{intro}\n\n{short}", reply_markup={"inline_keyboard": [
            [{"text": "Giọng nữ", "callback_data": f"nu:{n}"}, {"text": "Giọng nam", "callback_data": f"nam:{n}"}],
            [{"text": "Bỏ", "callback_data": f"bo:{n}"}]]})

    def on_button(self, cq: dict):
        tg_call(self.token, "answerCallbackQuery", callback_query_id=cq["id"])
        act, _, n = (cq.get("data") or "").partition(":")
        with self.cv:
            idea = self.ideas.pop(n, None)
            if idea is not None and act in ("nu", "nam"):
                self.queue.append({"idea": idea, "voice": act})
                ahead = len(self.queue) - 1 + (1 if self.current else 0)
                self.cv.notify_all()
            self.save()
        msg = cq.get("message") or {}
        if msg.get("message_id"):  # gỡ nút để không bấm nhầm lần hai
            tg_call(self.token, "editMessageReplyMarkup", chat_id=self.chat, message_id=msg["message_id"],
                    reply_markup={"inline_keyboard": []})
        if idea is None:
            self.say("Nút này đã dùng rồi. Bạn nhắn lại ý tưởng nhé.")
        elif act == "bo":
            self.say("Đã bỏ.")
        elif ahead:
            self.say(f"Đã xếp hàng, còn {ahead} video phía trước.")

    def on_text(self, text: str):
        cmd = text.split()[0].split("@")[0].lower()
        if cmd == "/trangthai":
            with self.cv:
                if self.current:
                    m = int((time.time() - self.started) / 60)
                    s = f"Đang làm video ({m} phút): {self.current['idea'][:200]}\nHàng chờ: {len(self.queue)}"
                else:
                    s = "Máy đang rảnh. Nhắn ý tưởng để làm video."
            self.say(s)
        elif cmd == "/huy":
            with self.cv:
                had = bool(self.current or self.queue)
                self.queue.clear()
                self.cancelled = bool(self.current)
                self.kill()
                self.save()
            self.say("Đã dừng." if had else "Không có video nào đang làm.")
        elif cmd.startswith("/"):
            self.say(HELP)
        else:
            self.offer(text)

    def handle(self, up: dict):
        cq, msg = up.get("callback_query"), up.get("message")
        chat = ((cq or {}).get("message") or msg or {}).get("chat", {}).get("id")
        if str(chat) != self.chat:
            return  # người lạ nhắn bot: bỏ qua
        if cq:
            self.on_button(cq)
        elif msg and (msg.get("text") or "").strip():
            self.on_text(msg["text"].strip())
        elif msg:
            self.say("Mình chỉ đọc được chữ. Bạn nhắn ý tưởng bằng chữ nhé.")

    # --- làm video -------------------------------------------------------

    def kill(self):
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)  # cả ffmpeg con
            except ProcessLookupError:
                pass

    def run_job(self, job: dict) -> int:
        shutil.rmtree(TMP, ignore_errors=True)
        TMP.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, **{k: v for k, v in self.keys.items() if v}, "IDEA": job["idea"], "VOICE": job["voice"],
               "GIONG": "edge", "ASSETS": str(ASSETS), "TMPDIR": str(TMP), "PYTHONUNBUFFERED": "1",
               "START_MSG": "VPS bắt đầu làm video. Thường mất khoảng 10 phút, lâu hơn nếu phải vẽ nhân vật mới."}
        with open(LOG_FILE, "w", encoding="utf-8") as log:
            with self.cv:
                if self.cancelled:
                    return -1
                self.proc = subprocess.Popen([sys.executable, str(HERE / "local_run.py")], cwd=HERE, env=env,
                                             stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                return self.proc.wait(timeout=JOB_TIMEOUT)
            except subprocess.TimeoutExpired:
                self.kill()
                self.proc.wait()
                return -100
            finally:
                shutil.rmtree(TMP, ignore_errors=True)

    def worker(self):
        while True:
            with self.cv:
                while not self.queue:
                    self.cv.wait()
                job = self.current = self.queue.pop(0)
                self.started, self.cancelled = time.time(), False
                self.save()
            try:
                rc = self.run_job(job)
            except Exception as e:
                print("Lỗi chạy video:", type(e).__name__, e, flush=True)
                rc = 1
            with self.cv:
                cancelled, self.current = self.cancelled, None
                self.save()
            print(f"Video xong, mã {rc}, {time.time() - self.started:.0f}s", flush=True)
            if rc and not cancelled:
                why = {-100: "quá 90 phút chưa xong nên mình đã dừng",
                       -9: "máy hết RAM nên video bị dừng"}.get(rc, "xem tin báo lỗi phía trên, nếu có")
                self.offer(job["idea"], f"Video chưa làm được ({why}). Thử lại không?")

    def run(self):
        if self.offset is None:  # lần đầu: bỏ qua tin nhắn cũ còn đọng trong bot
            while True:
                r = tg_call(self.token, "getUpdates", offset=-1, timeout=0)
                if r.get("ok"):
                    break
                self.wait_error(r)
            self.offset = r["result"][-1]["update_id"] + 1 if r["result"] else 0
            self.save()
        tg_call(self.token, "setMyCommands", commands=[
            {"command": "trangthai", "description": "Xem máy đang làm gì"},
            {"command": "huy", "description": "Dừng video đang làm"}])
        if self.interrupted:
            self.offer(self.interrupted["idea"], "Máy vừa khởi động lại nên video này bị dừng giữa chừng. Làm lại không?")
            self.save()
        threading.Thread(target=self.worker, daemon=True).start()
        print("Bot đang chạy", flush=True)
        while True:
            r = tg_call(self.token, "getUpdates", http_timeout=65, timeout=50, offset=self.offset,
                        allowed_updates=["message", "callback_query"])
            if not r.get("ok"):
                self.wait_error(r)
                continue
            for up in r["result"]:
                self.offset = up["update_id"] + 1
                self.save()  # ghi trước khi xử lý: khởi động lại không làm trùng video
                try:
                    self.handle(up)
                except Exception as e:
                    print("Lỗi xử lý tin nhắn:", type(e).__name__, e, flush=True)

    def wait_error(self, r: dict):
        print("Telegram:", r.get("error_code"), r.get("description"), flush=True)
        time.sleep(30 if r.get("error_code") in (401, 404, 409) else 5)


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:2] == ["modal-copy"]:
        modal_copy()
    if sys.argv[1:2] == ["setup"]:
        return setup(force="key" in sys.argv[2:])
    if any(not read_json(KEYS_FILE, {}).get(k) for k in REQUIRED):
        print("Chưa có key. Chạy lại lệnh cài đặt.")
        return 1
    Bot().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
