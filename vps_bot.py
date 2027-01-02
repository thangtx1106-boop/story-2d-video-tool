"""Chạy tool trên VPS, điều khiển bằng Telegram: nhắn chủ đề hoặc ý tưởng, duyệt kịch bản, video gửi về ngay trong chat.

- `python vps_bot.py setup`: nhập key (chép từ Modal hoặc tự gõ), chép nhân vật/nền đã lưu. install.sh gọi lệnh này.
- `python vps_bot.py`: chạy bot (systemd service "story-video").
Bot chỉ gọi ra ngoài, không mở cổng nào trên VPS, và chỉ nghe đúng TELEGRAM_CHAT_ID của chủ máy.
Giao diện web mở trong Telegram (nút "Mở app") nằm ở vps_web.py, dùng chung nháp, hàng chờ và lựa chọn với chat.
Mỗi video chạy local_run.py, mỗi việc viết lách chạy story_task.py, đều trong tiến trình riêng: xong là trả lại RAM,
lỗi cũng không làm bot chết.
"""
import getpass
import hashlib
import html
import json
import os
import pickle
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

import creatok
import doi_thu
import hen_gio
import loi_chao
import logo
import may_phu
import nen_nau_an
import video_nen
import stories
import tien_do
import tiktok_post
import tro_ly
import tim_video
import ban_hang
import ban_hang_lich
import sao_luu
import vps_web
import facebook_post
import gemini
import giong_saydi
import giong_that
import giong_toi
import youtube_post

warnings.filterwarnings("ignore", message=".*Python 3.10.*")  # modal nhắc đổi bản Python, không ảnh hưởng

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("DATA_DIR") or HERE.parent / "data")
ASSETS = DATA / "assets"
KEYS_FILE = DATA / "keys.json"
STATE_FILE = DATA / "state.json"
STORIES_FILE = DATA / "stories.json"  # sổ truyện nhiều tập, xem stories.py
LOG_FILE = DATA / "last_job.log"
TMP = DATA / "tmp"
VIDEOS = DATA / "videos"     # video đã làm, để xem lại trong giao diện web
MAX_VIDEOS, MAX_VIDEO_BYTES = 30, 3 * 1024 ** 3
TG_API = os.environ.get("TG_API") or "https://api.telegram.org"
NICE = ["nice", "-n", "10"]  # viết truyện, làm video nhường CPU cho bot và app, để bấm nút không phải chờ
JOB_TIMEOUT = 90 * 60
TASK_TIMEOUT = 15 * 60
LONG_JOB_TIMEOUT = 5 * 3600   # video 10-20 phút
LONG_TASK_TIMEOUT = 60 * 60
AUDIO_JOB_TIMEOUT = 9 * 3600  # truyện audio 30-60 phút
AUDIO_TASK_TIMEOUT = 3 * 3600
IMAGE_PRICE = 45  # đồng mỗi ảnh, theo bảng giá TopAPI
MAX_DRAFTS = 20
MAX_WAITS = 3  # máy phụ bật lên mà vẫn không đọc được video thì chờ lại tối đa ngần này lần
HELPER_FIRST, AUDIO_WAIT = 20, 600  # máy phụ đang rảnh thì được nhận trước ngần này giây; truyện audio chờ máy phụ lâu hơn

# tên biến môi trường của local_run.py -> tên trong kho key của web
KEY_NAMES = {"LLM_API_KEY": "api_key", "LLM_BASE_URL": "base_url", "LLM_MODEL": "model", "TOPAPI_KEY": "topapi_key",
             "TELEGRAM_BOT_TOKEN": "telegram_bot_token", "TELEGRAM_CHAT_ID": "telegram_chat_id"}
REQUIRED = ("LLM_API_KEY", "TOPAPI_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")

HELP = ("Nhắn cho mình một chủ đề (ví dụ: công sở) hoặc ý tưởng video, rồi bấm nút:\n"
        "- Gợi ý 5 ý tưởng: mình nghĩ giúp, bạn chọn một.\n"
        "- Viết kịch bản: bạn đọc và sửa trước, ưng rồi mới làm video.\n"
        "- Trò chuyện thoải mái với mình, hỏi gì cũng được. Bảo \"hôm nay làm 5 video bán hàng\" thì mình tự chọn sản phẩm, làm, đăng kèm giỏ rồi báo lại.\n"
        "- Gửi link một video YouTube: mình đọc lời kể của video đó rồi viết lại thành kịch bản mới.\n"
        "Phong cách hình, giọng, độ dài, nhạc, nhân vật, một video hay truyện nhiều tập đều chọn ngay trên nút. Gửi file nhạc vào đây để dùng làm nhạc nền, gửi ảnh logo để gắn vào mọi video.\n\n"
        "/app: gửi nút mở giao diện web ngay trong Telegram\n"
        "/logo: xem và chỉnh logo gắn trên video\n"
        "/youtube: tự đăng video lên kênh YouTube của bạn\n"
        "/tiktok: tự đăng video lên TikTok của bạn\n"
        "/facebook: đăng video lên Trang Facebook của bạn\n"
        "/ytuong: gợi ý 5 ý tưởng, thêm chủ đề phía sau cũng được (/ytuong công sở)\n"
        "/maytinh: cho máy Windows ở nhà cùng làm video\n"
        "/saoluu: sao lưu dữ liệu, hoặc lấy lại dữ liệu từ bản sao lưu\n"
        "/trangthai: xem máy đang làm gì\n/huy: dừng việc đang làm và xoá hàng chờ")

ANY_TOPIC = "Chủ đề bất kỳ, chọn đề tài đời thường dễ thu hút người xem Việt Nam"
DEFAULT_OPTS = {"style": "2d", "voice": "auto", "length": "vua", "music": "auto", "chars": [], "series": False, "setting": "auto",
                "label": "", "label_pos": "tl", "nen": "que", "chu": False}  # nen: hình của truyện audio; chu: hiện phụ đề trên video nền của chủ máy; label: chữ ở góc video (số tập), ghi trong giao diện web
STYLES = {"2d": "Hoạt hình 2D (như trước giờ)", "que": "Người que (AI chọn kiểu)", "b1": "Người que, nét vẽ tay (công sở, đời thường)",
          "b4": "Người que, hồi hộp (bí ẩn, rùng rợn)"}
VOICES = {"auto": "Tự động", "kimoanh": "Nữ Kim Oanh", "quangminh": "Nam Quang Minh", "huuduc": "Nam Hữu Đức",
          "nu": "Nữ (giọng cũ)", "nam": "Nam (giọng cũ)"}
AUDIO_VOICES = {"auto": "Tự động", **{k: f"{'Nữ' if g == 'female' else 'Nam'} {name}" for k, (name, g) in giong_that.VOICES.items()},
                "nu": VOICES["nu"], "nam": VOICES["nam"]}  # mục Audio có đủ giọng ZeroTTS


def voices_changed():
    """Giọng của chủ máy vừa được nạp hoặc xoá."""
    for x in (VOICES, AUDIO_VOICES):
        giong_toi.them_vao(x)


LENGTHS = {"ngan": "Ngắn (~35 giây)", "vua": "Vừa (~1 phút)", "dai": "Dài (~1 phút 45)",
           "10": "10 phút", "15": "15 phút", "20": "20 phút"}
AUDIO_LENGTHS = {"30": "30 phút", "45": "45 phút", "60": "60 phút"}  # truyện audio (audio_story.py), chọn ở mục Audio trong app
BACKS = {"que": "Người que (diễn theo truyện)", "nau_an": "Nấu ăn (cảnh quay thật)", "cua_toi": "Video của bạn (tự cắt, xáo, ghép)"}  # hình của truyện audio
ALL_LENGTHS = {**LENGTHS, **{k: f"Truyện audio {v}" for k, v in AUDIO_LENGTHS.items()}}
LONG = ("10", "15", "20", *AUDIO_LENGTHS)
# chọn trong giao diện web; mã giống app.SETTINGS
SETTINGS = {"auto": "Tự chọn", "xuong_may": "Xưởng may", "mam_com": "Mâm cơm", "van_phong": "Văn phòng",
            "truong_hoc": "Trường học", "benh_vien": "Bệnh viện", "que": "Làng quê", "biet_thu": "Nhà giàu",
            "co_trang": "Cổ trang", "kinh_di": "Kinh dị"}
MUSICS = {"auto": "Tự đổi theo cảm xúc", "mood:normal": "Nhẹ nhàng", "mood:sad": "Buồn (piano)",
          "mood:angry": "Dồn dập", "mood:shock": "Hồi hộp", "mood:horror": "Kinh dị", "mood:ancient": "Đàn tranh",
          "off": "Không nhạc"}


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

def narrator(script: dict, series=None) -> tuple:
    """Giọng kể hợp với kịch bản: (kimoanh | quangminh, tên nhân vật chính). Nhân vật chính là người có mặt nhiều nhất;
    truyện nhiều tập giữ giọng của tập trước."""
    chars = script.get("characters") or [{}]
    seen = [n for s in script["shots"] for n in s.get("cast", [])]
    main = max(chars, key=lambda c: seen.count(c.get("name")))  # bằng nhau thì lấy người đứng trước
    voice = (series or {}).get("voice") or ("nam" if main.get("gender") == "male" else "nu")
    return {"nu": "kimoanh", "nam": "quangminh"}.get(voice, voice), main.get("name", "")


class Bot:
    """Mỗi ý tưởng là một "nháp" (draft) có một thẻ kèm nút trong chat:
    stage "idea" (vừa nhắn) -> "ideas" (5 gợi ý) -> "script" (đã có kịch bản, chờ duyệt) -> hàng chờ làm video.
    Truyện nhiều tập: làm xong một tập thì truyện được ghi vào self.stories và có nháp mới, stage "next". Nháp và video của
    truyện mang mã truyện "sid", kèm "last" (tập cuối) và "want" (người dùng dặn tập này kể gì).
    draft["busy"] là việc viết lách đang chờ hoặc đang chạy; khởi động lại máy thì tự làm tiếp.
    """

    def __init__(self):
        self.writing = None  # (mục, file log, lúc bắt đầu) của truyện audio đang viết, để hiện viết được mấy phần
        self.quiet = ThreadPoolExecutor(1)  # sửa thẻ, gỡ nút trong chat: làm ngầm lần lượt, nút trong app khỏi chờ Telegram
        self.keys = read_json(KEYS_FILE, {})
        self.token, self.chat = self.keys["TELEGRAM_BOT_TOKEN"], str(self.keys["TELEGRAM_CHAT_ID"]).strip()
        st = read_json(STATE_FILE, {})
        self.offset = st.get("offset")
        self.opts = {**DEFAULT_OPTS, **st.get("opts", {})}  # lựa chọn lần trước, dùng cho ý tưởng sau
        if not st.get("auto_voice"):  # bản trước chưa có giọng tự động: chuyển sang tự động một lần
            self.opts["voice"] = "auto"
        self.drafts = st.get("drafts", {})
        self.queue = st.get("queue", [])    # đã duyệt, chờ tới lượt
        self.interrupted = st.get("current")  # đang làm dở lúc máy tắt
        now = time.time()                   # việc máy phụ đang làm (may_phu.py), nó vẫn làm tiếp khi bot khởi động lại
        self.remote = {k: {**x, "beat": now, "given": now} for k, x in st.get("remote", {}).items()}
        self.editing = st.get("editing")    # nháp đang chờ người dùng nhắn điều muốn sửa
        self.seq = st.get("seq", 0)
        self.stories = read_json(STORIES_FILE, {})
        self.learning = set()               # truyện đang được đọc lại để ghi nhớ
        self.learn_lock = threading.Lock()  # đọc từng truyện một, và viết tập sau phải chờ đọc xong tập trước
        self.upgrade(st)
        self.current = None
        self.started = 0.0
        self.proc = None                    # tiến trình làm video
        self.task_proc = None               # tiến trình viết lách
        self.cancelled = False
        self.cv = threading.Condition(threading.RLock())
        self.app_msg = st.get("app_msg")            # tin nhắn có nút mở app gần nhất
        self.app_url = st.get("app_url", "")       # địa chỉ của nút đó
        self.logo_told = st.get("logo_told", False)  # đã báo cho người dùng biết video có logo
        self.logo_lock = threading.Lock()
        self.covers = {}  # ảnh bìa đang làm: {mã video: ""}, hoặc lý do lần vẽ gần nhất chưa được như ý
        self.youtube = youtube_post.YouTube(self, DATA, VIDEOS, read_json, write_json)
        self.tiktok = tiktok_post.TikTok(self, DATA, VIDEOS, read_json, write_json)
        self.tiktok_ban = tiktok_post.TikTok(self, DATA, VIDEOS, read_json, write_json, "tiktok_ban", "mục Bán hàng", self.tiktok, auto=True)   # kênh riêng cho video bán hàng
        self.facebook = facebook_post.Facebook(self, DATA, VIDEOS, read_json, write_json)
        self.reader = doi_thu.Reader(DATA, read_json, write_json)
        self.gemini = gemini.Khoa(DATA, read_json, write_json)   # AI viết chính, DeepSeek dự phòng
        self.saydi = giong_saydi.Khoa(DATA, read_json, write_json)   # giọng của mục Bán hàng
        self.clips = {}                     # video vừa gửi vào chat, chờ bấm nút: {số: file_id}
        self.kitchen = nen_nau_an.Kitchen(DATA, ASSETS, read_json, write_json, lambda: self.nen_sample("nau_an"))
        self.own = video_nen.OwnVideos(DATA, self.kitchen, read_json, write_json, self.own_done,
                                       lambda name, why: self.say(f"Chưa thêm được video nền \"{name}\": {why}."))
        self.finder = tim_video.Finder(DATA, self.kitchen, self.own, self.run_task, read_json, write_json)
        self.ban_hang = ban_hang.BanHang(self, DATA, ASSETS, read_json, write_json)
        self.creatok = creatok.CreatOK(self, DATA, VIDEOS, read_json, write_json)   # đăng video bán hàng kèm giỏ
        self.lich = ban_hang_lich.Lich(self, DATA, read_json, write_json)
        self.tro_ly = tro_ly.TroLy(self, DATA, read_json, write_json)   # AI bán hàng, nghe lệnh trong chat
        giong_toi.nap(ASSETS)
        voices_changed()
        self.sao_luu = sao_luu.SaoLuu(self, DATA, read_json, write_json, TG_API)
        self.web = vps_web.Web(self)
        self.helper = may_phu.Helper(self, DATA, ASSETS, VIDEOS, read_json, write_json)

    def upgrade(self, st: dict):
        """Dữ liệu của bản bot cũ (chỉ có ý tưởng và giọng): ý tưởng chờ nút, video đang xếp hàng."""
        for n, idea in st.get("ideas", {}).items():
            self.drafts.setdefault(n, {"stage": "idea", "text": idea, "opts": dict(self.opts)})
        old = [j for j in self.queue if "script" not in j]
        if self.interrupted and "script" not in self.interrupted:
            old.insert(0, self.interrupted)
            self.interrupted = None
        for x in [*self.drafts.values(), *self.queue, *([self.interrupted] if self.interrupted else [])]:
            s = x.pop("series", None)  # bản trước cất truyện ngay trong nháp
            if s and s.get("past"):
                story = stories.new(s["name"], {**DEFAULT_OPTS, **x["opts"]}, topic=x.get("text", ""))
                story.update(characters=s.get("characters") or [], voice=s.get("voice") or "", style=s.get("style") or "",
                             episodes=[{"ep": p["ep"], "title": f"{s['name']} - Tập {p['ep']}", "text": p["text"]} for p in s["past"]])
                self.stories[story["id"]] = story
                x.update(sid=story["id"], last=bool(s.get("last")))
                self.save_stories()
        self.queue = [j for j in self.queue if "script" in j]
        for j in old:  # đã bấm làm video rồi: viết kịch bản xong thì làm luôn
            self.seq += 1
            self.drafts[str(self.seq)] = {"stage": "idea", "text": j["idea"], "busy": {"task": "write"}, "auto": True,
                                          "opts": {**self.opts, "voice": j.get("voice", "nu")}}

    def save(self):
        with self.cv:
            write_json(STATE_FILE, {"offset": self.offset, "opts": self.opts, "drafts": self.drafts,
                                    "queue": self.queue, "current": self.current, "remote": self.remote, "editing": self.editing,
                                    "seq": self.seq, "auto_voice": True, "app_msg": self.app_msg,
                                    "app_url": self.app_url, "logo_told": self.logo_told})

    def save_stories(self):
        write_json(STORIES_FILE, self.stories)

    def say(self, text: str, **kw):
        r = tg_call(self.token, "sendMessage", chat_id=self.chat, text=text[:4000], **kw)
        if not r.get("ok"):
            print("Telegram:", r.get("description"), flush=True)
        return r

    # --- kho nhân vật, nhạc ----------------------------------------------

    @staticmethod
    def chars() -> dict:
        """Nhân vật đã vẽ xong: {mã: thông tin}, mỗi tên một người (mới nhất)."""
        try:
            metas = pickle.loads((ASSETS / "_chars.pkl").read_bytes()).values()
        except Exception:
            return {}
        out = {}
        for m in sorted(metas, key=lambda m: -m.get("created", 0)):
            if m.get("status") == "ready":
                out.setdefault(m["name"].strip().lower(), m)
        return {m["id"]: m for m in out.values()}

    @staticmethod
    def musics() -> dict:
        """{mã ngắn cho nút bấm: (giá trị, tên)}. Nút Telegram chỉ chứa được 64 byte nên không dùng thẳng tên file."""
        items = list(MUSICS.items()) + [(f"file:{f.name}", f.stem) for f in sorted((ASSETS / "music").glob("*.mp3"))]
        return {hashlib.md5(v.encode()).hexdigest()[:8]: (v, name) for v, name in items}

    def music_name(self, value: str) -> str:
        return next((name for v, name in self.musics().values() if v == value), MUSICS["auto"])

    def char_names(self, ids: list) -> str:
        have = self.chars()
        return ", ".join(have[c]["name"] for c in ids if c in have) or "AI tự chọn"

    def add_voice(self, f: dict):
        """File giọng của chủ máy (giong_toi.py)."""
        try:
            if (f.get("file_size") or 0) > giong_toi.MAX:
                raise ValueError("file quá lớn")
            r = tg_call(self.token, "getFile", file_id=f["file_id"])
            data = requests.get(f"{TG_API}/file/bot{self.token}/{r['result']['file_path']}", timeout=120)
            data.raise_for_status()
            giong_toi.luu(ASSETS, data.content)
        except Exception as e:  # không in nội dung lỗi: địa chỉ tải có chứa token
            print("Không thêm được giọng:", type(e).__name__, flush=True)
            self.say("Mình không dùng được file giọng này. Bot chỉ nhận file giọng đã được kiểm tra lời đồng ý của người nói. Nếu đúng file đó thì bạn cập nhật bot rồi gửi lại nhé.")
            return
        voices_changed()
        self.say(f"Đã thêm \"{giong_toi.NHAN}\". Bạn chọn giọng này ở nút Giọng trong chat hoặc trong app. Muốn xoá khỏi máy thì nhắn /xoagiong.")

    def add_music(self, f: dict):
        if (f.get("file_size") or 0) > 20 * 1024 * 1024:
            self.say("File nhạc quá 20 MB, Telegram không cho bot tải. Bạn gửi file nhỏ hơn nhé.")
            return
        name = Path(f.get("title") or f.get("file_name") or "Nhạc của bạn").name
        name = re.sub(r"\.(mp3|m4a|wav|ogg|aac|flac)$", "", name, flags=re.I)
        name = re.sub(r"[^\w \-]", "", name).strip()[:40] or "Nhạc của bạn"
        out = ASSETS / "music" / f"{name}.mp3"
        r = tg_call(self.token, "getFile", file_id=f["file_id"])
        try:
            data = requests.get(f"{TG_API}/file/bot{self.token}/{r['result']['file_path']}", timeout=120)
            data.raise_for_status()
            out.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory() as d:
                src, mp3 = Path(d, "in"), Path(d, "out.mp3")
                src.write_bytes(data.content)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-b:a", "128k", str(mp3)],
                               check=True, timeout=120)
                shutil.copyfile(mp3, out)
        except Exception as e:  # không in nội dung lỗi: địa chỉ tải có chứa token
            print("Không lưu được nhạc:", type(e).__name__, flush=True)
            self.say("Mình không đọc được file nhạc này. Bạn thử file MP3 khác nhé.")
            return
        with self.cv:
            self.opts["music"] = f"file:{out.name}"
            self.save()
        self.say(f"Đã lưu nhạc \"{name}\". Các ý tưởng bạn nhắn từ giờ sẽ dùng bài này, đổi lại ở nút Nhạc.")

    # --- logo ------------------------------------------------------------

    def add_logo(self, f: dict):
        """Ảnh gửi vào chat là logo mới: hỏi trước khi thay logo đang dùng."""
        if (f.get("file_size") or 0) > 20 * 1024 * 1024:
            self.say("Ảnh quá 20 MB, Telegram không cho bot tải. Bạn gửi ảnh nhỏ hơn nhé.")
            return
        r = tg_call(self.token, "getFile", file_id=f["file_id"])
        try:
            data = requests.get(f"{TG_API}/file/bot{self.token}/{r['result']['file_path']}", timeout=120)
            data.raise_for_status()
            with self.logo_lock:
                logo.save(ASSETS, data.content)
        except Exception as e:  # không in nội dung lỗi: địa chỉ tải có chứa token
            print("Không lưu được logo:", type(e).__name__, flush=True)
            self.say("Mình không dùng được ảnh này. Bạn gửi logo dạng PNG hoặc JPG nhé.")
            return
        self.say("Thay logo đang dùng bằng ảnh vừa gửi?", reply_markup={"inline_keyboard": [[
            {"text": "Thay logo", "callback_data": "lg:moi"}, {"text": "Thôi", "callback_data": "lg:thoi"}]]})

    def send_logo(self, edit=None):
        """Thẻ logo: ảnh xem trước và các nút chỉnh. edit: mã tin nhắn cần cập nhật."""
        with self.logo_lock:
            o, pic = logo.settings(ASSETS), logo.preview(ASSETS)
        name = lambda v: v if isinstance(v, str) else v[0]  # noqa: E731
        rows = [[{"text": ("✓ " if o[k] == v else "") + name(label), "callback_data": f"lg:{k}:{v}"}
                 for v, label in choices.items()] for k, choices in logo.CHOICES.items()] if o["on"] else []
        rows.append([{"text": "Tắt logo" if o["on"] else "Bật logo", "callback_data": f"lg:on:{int(not o['on'])}"}])
        text = ("Logo đang bật: mọi video làm từ giờ đều có logo"
                + (", chạy chậm khắp vùng giữa khung để khó bị cắt hay che." if o["pos"] == "run" else " như trong ảnh.") + " Muốn đổi logo thì gửi ảnh khác vào đây."
                if o["on"] else "Logo đang tắt: video làm từ giờ sẽ không có logo.")
        data = {"chat_id": self.chat, "reply_markup": json.dumps({"inline_keyboard": rows}, ensure_ascii=False)}
        if edit:
            data.update(message_id=edit, media=json.dumps({"type": "photo", "media": "attach://photo", "caption": text}))
        else:
            data["caption"] = text
        try:
            r = requests.post(f"{TG_API}/bot{self.token}/{'editMessageMedia' if edit else 'sendPhoto'}", timeout=60,
                              data=data, files={"photo": ("logo.jpg", pic, "image/jpeg")}).json()
        except Exception as e:
            r = {"ok": False, "description": type(e).__name__}
        if not r.get("ok"):
            print("Không gửi được thẻ logo:", r.get("description"), flush=True)
            if not edit:
                self.say(text)

    def on_logo_button(self, what: str, arg: str, mid):
        if what in ("moi", "thoi"):
            if mid:
                self.strip(mid)
            if what == "thoi":
                self.say("Giữ logo cũ.")
                return
            with self.logo_lock:
                ok = logo.use_pending(ASSETS)
            if ok:
                self.send_logo()
            else:
                self.say("Nút này đã dùng rồi. Bạn gửi lại ảnh logo nhé.")
            return
        if what == "on" or arg in logo.CHOICES.get(what, {}):
            with self.logo_lock:
                logo.choose(ASSETS, **{what: arg == "1" if what == "on" else arg})
        self.send_logo(edit=mid)

    def send_char_photos(self):
        for cid, m in list(self.chars().items())[:10]:
            f = next((p for p in (ASSETS / "ai_chars" / cid / x for x in ("stand.raw.png", "stand.png"))
                      if p.exists()), None)
            if f:
                try:
                    with open(f, "rb") as fh:
                        requests.post(f"{TG_API}/bot{self.token}/sendPhoto", timeout=60, files={"photo": fh},
                                      data={"chat_id": self.chat, "caption": m["name"]})
                except Exception as e:
                    print("Không gửi được ảnh nhân vật:", type(e).__name__, flush=True)

    # --- thẻ và nút ------------------------------------------------------

    def card(self, n: str, d: dict) -> tuple:
        """Nội dung và các nút của thẻ, theo trạng thái hiện tại của nháp."""
        o = d["opts"]
        btn = lambda text, act, arg="": {"text": text, "callback_data": f"{act}:{n}" + (f":{arg}" if arg else "")}  # noqa: E731
        if d.get("busy"):
            if d["busy"]["task"] == "write" and o["length"] in LONG:
                return (f"Đang viết kịch bản {o['length']} phút, viết lần lượt từng phần nên mất khoảng "
                        f"{'25-60' if o['length'] in AUDIO_LENGTHS else '2-5'} phút. "
                        f"Xong mình nhắn...\n\n{d['text'][:300]}", [])
            what = {"ideas": "Đang nghĩ ý tưởng", "write": "Đang viết kịch bản", "edit": "Đang sửa kịch bản"}
            return f"{what[d['busy']['task']]}, chờ mình khoảng 1-2 phút...\n\n{d['text'][:300]}", []
        if d.get("menu") == "music":
            rows = [[btn(("✓ " if v == o["music"] else "") + name, "mu", k)] for k, (v, name) in self.musics().items()]
            return "Chọn nhạc nền. Muốn dùng nhạc riêng thì gửi file nhạc vào đây.", rows + [[btn("Quay lại", "back")]]
        if d.get("menu") == "length":
            rows = [[btn(("✓ " if v == o["length"] else "") + name, "ld", v)] for v, name in LENGTHS.items()]
            return ("Chọn độ dài. Video 10-20 phút là một truyện trọn vẹn chia nhiều phần, làm lâu hơn nhiều.",
                    rows + [[btn("Quay lại", "back")]])
        if d.get("menu") == "style":
            rows = [[btn(("✓ " if v == o.get("style", "2d") else "") + name, "pd", v)] for v, name in STYLES.items()]
            return ("Chọn phong cách hình. Người que vẽ bằng máy nên gần như không tốn tiền ảnh, không dùng nhân vật đã lưu.",
                    rows + [[btn("Quay lại", "back")]])
        if d.get("menu") == "chars":
            rows = []
            for cid, m in self.chars().items():
                info = ", ".join(x for x in ({"male": "nam", "female": "nữ"}.get(m.get("gender"), ""),
                                             f"{m['age']} tuổi" if m.get("age") else "") if x)
                rows.append([btn(("✓ " if cid in o["chars"] else "") + m["name"] + (f" ({info})" if info else ""),
                                 "ch", cid)])
            text = ("Chọn tối đa 3 nhân vật, người chọn trước là nhân vật chính. Không chọn ai thì AI tự chọn."
                    if rows else "Chưa có nhân vật nào được lưu. Nhân vật mới sẽ tự được vẽ và lưu lại khi làm video.")
            return text, rows[:30] + ([[btn("Xem ảnh nhân vật", "anh")]] if rows else []) + [[btn("Xong", "back")]]
        voice, music = btn(f"Giọng: {AUDIO_VOICES.get(o['voice'], 'Tự động')}", "vo"), btn(f"Nhạc: {self.music_name(o['music'])}", "mm")
        if d["stage"] == "script":
            sc = d["script"]
            if o["voice"] == "auto":
                v, main = narrator(sc, self.series_of(d))
                voice["text"] = f"Giọng: Tự động ({VOICES[v]}{', theo ' + main if main else ''})"
            money = f"{d['new_images'] * IMAGE_PRICE:,}".replace(",", ".")
            kind = f", {STYLES[sc['style']].split(' (')[0].lower()}" if sc.get("style") else ""
            cost = f"Cần vẽ mới khoảng {d['new_images']} ảnh (~{money}đ)" if d["new_images"] else "Không cần vẽ ảnh mới"
            if d["new_chars"]:
                cost += f", tính cả nhân vật mới: {', '.join(d['new_chars'])}"
            intro = d.get("note") or "Kịch bản đã xong, bạn xem ở trên."
            if plan := self.plan_of(d):
                cost += f". Hẹn đăng {hen_gio.text(plan)}"
            return (f"{intro}\n\n\"{sc['title']}\", {len(sc['shots'])} câu{kind}. {cost}.",
                    [[btn("Làm video", "go")], [btn("Sửa", "sua"), btn("Viết bản khác", "viet")],
                     [voice], [music], [btn("Bỏ", "bo")]])
        style = o.get("style", "2d")
        settings = [[btn(f"Phong cách: {STYLES[style].split(' (')[0]}", "ph")],
                    [voice, btn(f"Dài: {ALL_LENGTHS[o['length']]}", "le")], [music]]
        if style == "2d":
            settings.append([btn(f"Nhân vật: {self.char_names(o['chars'])}", "mc")])
        if d["stage"] == "next":
            s = self.series_of(d)
            ep = stories.episode(s)
            return (d.get("note") or f"Truyện \"{s['name']}\" đã xong tập {ep - 1}. Viết tiếp tập {ep} không?\n\nMuốn tự chọn "
                    f"chuyện xảy ra trong tập {ep} thì trả lời (reply) tin này. Xem và sửa cốt truyện đã nhớ: mở app, mục Truyện.",
                    [[btn(f"Viết tập {ep}", "viet")], [btn(f"Viết tập {ep} và kết thúc truyện", "cuoi")],
                     *settings, [btn("Dừng ở đây", "bo")]])
        if d.get("source"):
            settings.insert(0, [btn("Viết lại: " + ("Chuyện khác, chỉ học cách làm" if d["source"]["mode"] == "moi" else "Giữ mạch chuyện"), "cv")])
        settings.append([btn("Kiểu: " + ("Truyện nhiều tập" if o.get("series") else "Một video trọn vẹn"), "tap")])
        if d["stage"] == "ideas":
            lines = []
            for i, x in enumerate(d["ideas"], 1):
                lines.append(f"{i}. {x['title']}" + (f"\nMở đầu: \"{x['hook']}\"" if x.get("hook") else "")
                             + f"\n{x['idea']}")
            pick = [btn(str(i), "pick", str(i)) for i in range(1, len(d["ideas"]) + 1)]
            return ("Bấm số để mình viết kịch bản:\n\n" + "\n\n".join(lines),
                    [pick, [btn("5 ý tưởng khác", "goiy")], *settings, [btn("Bỏ", "bo")]])
        short = d["text"] if len(d["text"]) <= 600 else d["text"][:600] + "..."
        return (d.get("note", "Làm gì với ý này?") + f"\n\n{short}",
                [[btn("Gợi ý 5 ý tưởng", "goiy")], [btn("Viết kịch bản cho mình duyệt", "viet")],
                 [btn("Làm video luôn, khỏi duyệt", "luon")], *settings, [btn("Bỏ", "bo")]])

    def show(self, n: str, new: bool = False):
        """Cập nhật thẻ của nháp n; new=True thì gửi thẻ mới xuống cuối chat và gỡ nút ở thẻ cũ."""
        with self.cv:
            d = self.drafts.get(n)
            if d is None or d.get("web"):  # nháp tạo trong giao diện web thì xem ở đó, không gửi thẻ vào chat
                return
            text, rows = self.card(n, d)
            old = d.get("msg")
        markup = {"inline_keyboard": rows}
        if old and not new:
            self.quiet.submit(tg_call, self.token, "editMessageText", chat_id=self.chat, message_id=old, text=text[:4000],
                              reply_markup=markup)
            return
        if old:
            self.strip(old)
        r = self.say(text, reply_markup=markup)
        with self.cv:
            d["msg"] = (r.get("result") or {}).get("message_id")
            self.save()

    def strip(self, message_id):
        """Gỡ nút khỏi một tin nhắn để không bấm nhầm lần hai."""
        self.quiet.submit(tg_call, self.token, "editMessageReplyMarkup", chat_id=self.chat, message_id=message_id,
                          reply_markup={"inline_keyboard": []})

    def new_draft(self, **fields) -> str:
        with self.cv:
            self.seq += 1
            n = str(self.seq)
            self.drafts[n] = {"stage": "idea", "opts": dict(self.opts), **fields}
            idle = [k for k, d in self.drafts.items() if not d.get("busy")]
            for old in idle[:max(0, len(self.drafts) - MAX_DRAFTS)]:
                if old != n:
                    del self.drafts[old]
            self.save()
        return n

    def on_button(self, cq: dict):
        tg_call(self.token, "answerCallbackQuery", callback_query_id=cq["id"])
        act, n, arg = ((cq.get("data") or "") + "::").split(":")[:3]
        mid = (cq.get("message") or {}).get("message_id")
        if act == "lg":
            self.on_logo_button(n, arg, mid)
            return
        if act == "na":
            f = self.clips.pop(n, None)
            if mid:
                self.strip(mid)
            if f:
                threading.Thread(target=self.add_clip, args=(f,), daemon=True).start()
            elif n != "thoi":
                self.say("Nút này đã dùng rồi. Bạn gửi lại video nhé.")
            return
        if act == "sl":
            if mid:
                self.strip(mid)
            self.sao_luu.nut(n, arg)
            return
        if act == "tt":
            self.continue_video(n)
            return
        if act == "may":
            if n == "ngat":
                self.helper.unpair()
                self.say("Đã ngắt máy Windows. VPS làm tất cả video như trước.")
            else:
                self.send_helper(new=True)
            return
        if act == "fb":
            try:
                self.post_facebook(n)
                self.say("Đang đăng lên Facebook, xong mình gửi link.")
            except facebook_post.FacebookError as e:
                self.say(str(e))
            return
        if act == "yt":
            try:
                self.post_youtube(n)
                self.say("Đang đăng lên YouTube, xong mình gửi link.")
            except youtube_post.YouTubeError as e:
                self.say(str(e))
            return
        if act == "lh":
            if mid:
                self.strip(mid)
            threading.Thread(target=self.tro_ly.nut_lam, args=(n,), daemon=True).start()
            return
        if act == "tl":
            if mid:
                self.strip(mid)
            self.tro_ly.nut_dung(n)
            return
        if act == "tk":
            try:
                self.post_tiktok(n, "now")
                self.say("Đang gửi video để đăng TikTok, xong mình báo.")
            except tiktok_post.TikTokError as e:
                self.say(str(e))
            return
        with self.cv:
            d = self.drafts.get(n)
            if d is None:
                gone = True
            elif d.get("busy"):
                return  # bấm hai lần liền
            else:
                gone = False
                d["msg"] = mid or d.get("msg")
        if gone:
            if mid:
                self.strip(mid)
            self.say("Nút này đã dùng rồi. Bạn nhắn lại ý tưởng nhé.")
        elif act in ("nu", "nam"):  # nút của bản bot cũ
            d["opts"]["voice"] = act
            self.start_task(n, "write", auto=True)
        elif act == "bo":
            with self.cv:
                del self.drafts[n]
                if self.editing == n:
                    self.editing = None
                self.save()
            self.strip(mid)
            self.say("Đã bỏ.")
        elif act == "thoi":
            with self.cv:
                self.editing = None
                self.save()
            self.show(n, new=True)
        elif act == "goiy":
            self.start_task(n, "ideas")
        elif act == "cuoi" and d["stage"] == "next":
            d["last"] = True
            self.start_task(n, "write")
        elif act in ("viet", "luon"):
            if d["stage"] == "next":
                d["last"] = False
            self.start_task(n, "write", auto=act == "luon")
        elif act == "pick" and d["stage"] == "ideas" and arg.isdigit() and 1 <= int(arg) <= len(d["ideas"]):
            self.pick_idea(n, d["ideas"][int(arg) - 1])
        elif act == "sua" and d["stage"] == "script":
            with self.cv:
                self.editing = n
                self.save()
            self.strip(mid)
            self.say("Bạn nhắn điều muốn sửa, ví dụ:\n- câu 3: Sếp nhìn đồng hồ rồi thở dài.\n- bỏ câu 7\n"
                     "- đoạn kết bất ngờ hơn, giọng kể hài hơn",
                     reply_markup={"inline_keyboard": [[{"text": "Thôi, giữ nguyên", "callback_data": f"thoi:{n}"}]]})
        elif act == "go" and d["stage"] == "script":
            self.enqueue(n)
        elif act == "anh":
            self.send_char_photos()
            self.show(n, new=True)
        else:
            self.set_option(d, act, arg)
            self.show(n)

    def pick_idea(self, n: str, x: dict):
        self.drafts[n].pop("source", None)  # ý tưởng đã là chuyện mới, không viết theo video gốc nữa
        self.drafts[n]["text"] = "\n".join(
            t for t in (x["title"], x.get("hook") and f"Câu mở đầu: {x['hook']}", x["idea"]) if t)
        self.start_task(n, "write")

    def set_option(self, d: dict, act: str, arg: str):
        def after(options, value):
            keys = list(options)
            return keys[(keys.index(value) + 1) % len(keys)] if value in keys else keys[0]
        with self.cv:
            o = d["opts"]
            if act == "vo":
                o["voice"] = after(AUDIO_VOICES if o["length"] in AUDIO_LENGTHS else VOICES, o["voice"])
            elif act == "le":
                d["menu"] = "length"
            elif act == "ld":
                o["length"] = arg if arg in LENGTHS else o["length"]
                if o["length"] in LENGTHS and o["voice"] not in VOICES:  # giọng chỉ có ở mục Audio
                    o["voice"] = "auto"
                d.pop("menu", None)
            elif act == "ph":
                d["menu"] = "style"
            elif act == "pd":
                o["style"] = arg if arg in STYLES else o.get("style", "2d")
                d.pop("menu", None)
            elif act == "cv" and d.get("source"):
                d["source"]["mode"] = "giu" if d["source"]["mode"] == "moi" else "moi"
            elif act == "tap":
                o["series"] = not o.get("series")
            elif act == "mm":
                d["menu"] = "music"
            elif act == "mc":
                d["menu"] = "chars"
            elif act == "back":
                d.pop("menu", None)
            elif act == "mu":
                o["music"] = self.musics().get(arg, (o["music"], ""))[0]
                d.pop("menu", None)
            elif act == "ch":
                have = self.chars()
                chosen = [c for c in o["chars"] if c in have]
                if arg in chosen:
                    chosen.remove(arg)
                elif arg in have and len(chosen) < 3:
                    chosen.append(arg)
                o["chars"] = chosen
            if o["length"] in AUDIO_LENGTHS:  # lựa chọn của truyện audio không dùng cho video thường
                self.save()
                return
            self.opts = {**o, "chars": list(o["chars"]), "label": "",  # số tập chỉ cho video này
                         **({"series": self.opts["series"]} if d.get("sid") else {})}
            self.save()

    def on_text(self, text: str, reply_to=None):
        cmd = text.split()[0].split("@")[0].lower()
        if cmd == "/trangthai":
            with self.cv:
                writing = sum(1 for d in self.drafts.values() if d.get("busy"))
                if self.running():
                    s = "\n".join(f"Đang làm video ({int((time.time() - x['started']) / 60)} phút"
                                  + (f", {x['where']}" if self.helper.paired else "") + f"): {x['job']['script']['title']}"
                                  + f"\nĐược {x['pct']}%, " + (f"còn {tien_do.spoken(max(30, x['left'] - (time.time() - x['at'])))}" if x["left"] else "chưa đủ số đo để tính còn bao lâu")
                                  + (f"\nBước hiện tại: {x['step']}" if x["step"] else "") for x in self.running())
                    s += f"\nHàng chờ: {len(self.queue)}"
                elif writing:
                    s = "Đang viết ý tưởng hoặc kịch bản."
                else:
                    s = "Máy đang rảnh. Nhắn chủ đề hoặc ý tưởng để làm video."
                if self.queue and not self.running():
                    s = ("Đang viết ý tưởng hoặc kịch bản.\n" if writing else "") + f"Hàng chờ: {len(self.queue)} video, sắp làm: {self.queue[0]['script']['title']}"
                    s += f"\n{note}" if (note := self.yielding(self.queue[0])) else ""
                if self.helper.paired:
                    s += f"\nMáy Windows: {self.helper.status}"
            self.say(s)
        elif cmd == "/huy":
            with self.cv:
                stopped = [n for n, d in self.drafts.items() if any([d.pop("busy", None), d.pop("waiting", None)])]
                away = list(self.remote)
                had = bool(self.current or away or self.queue or stopped)
                self.queue.clear()
                self.editing = None
                self.cancelled = bool(self.current)
                self.kill(self.proc)
                self.kill(self.task_proc)
                self.save()
            for vid in away:
                self.helper.cancel(vid)
            self.say("Đã dừng." if had else "Không có việc gì đang làm.")
            for n in stopped:
                self.show(n)
        elif cmd == "/app":
            self.web.send_button()
        elif cmd == "/maytinh":
            self.send_helper()
        elif cmd == "/xoagiong":
            gone = giong_toi.xoa(ASSETS)
            voices_changed()
            self.say("Đã xoá giọng của bạn khỏi máy này." if gone else "Trong máy không có giọng của bạn.")
        elif cmd == "/saoluu":
            self.sao_luu.the()
        elif cmd == "/logo":
            self.send_logo()
        elif cmd == "/youtube":
            self.send_youtube()
        elif cmd == "/tiktok":
            self.send_tiktok()
        elif cmd == "/facebook":
            self.send_facebook()
        elif youtube_post.YouTube.is_answer(text):  # dán địa chỉ đăng nhập vào chat thay vì vào app
            try:
                self.say(f"Đã kết nối kênh YouTube \"{self.youtube.finish(text)}\".")
                self.send_youtube()
            except youtube_post.YouTubeError as e:
                self.say(str(e))
        elif cmd in ("/ai", "/banhang"):
            lenh = " ".join(text.split()[1:])
            if lenh:
                self.tro_ly.nhan(lenh, chac=True)
            else:
                self.say("Bạn nhắn thẳng cho mình, ví dụ:\nHôm nay làm 5 video bán hàng\nVì sao video ít người xem?\nDừng hết")
        elif cmd == "/ytuong":
            topic = " ".join(text.split()[1:])[:1000] or ANY_TOPIC
            with self.cv:
                self.editing = None
                seen = [t for d in self.drafts.values() for t in d.get("seen", [])][-30:]  # gõ lại thì ra ý khác
            self.start_task(self.new_draft(text=topic, seen=seen), "ideas", new=True)
        elif cmd.startswith("/"):
            self.say(HELP)
        else:
            with self.cv:
                n = self.editing or next((k for k, d in self.drafts.items() if reply_to and d["stage"] in ("script", "next")
                                          and reply_to in (d.get("msg"), *d.get("body", []))), None)
                self.editing = None
                ready = n in self.drafts and not self.drafts[n].get("busy")
            if ready and self.drafts[n]["stage"] == "next":
                self.drafts[n].update(want=text[:2000], last=False)
                self.start_task(n, "write", new=True)
            elif ready:
                self.start_task(n, "edit", new=True, request=text[:2000])
            elif doi_thu.video_id(text) or not self.tro_ly.nhan(text, reply_to, lambda: self.y_tuong(text)):
                self.y_tuong(text)

    def dang_go(self):
        """Hiện "đang nhập" trong chat khi trợ lý đang nghĩ."""
        tg_call(self.token, "sendChatAction", chat_id=self.chat, action="typing")

    def y_tuong(self, text: str):
        """Tin nhắn là ý tưởng hoặc link video cho kênh truyện."""
        src = doi_thu.new_source(text, note=doi_thu.without_link(text)[:2000]) if doi_thu.video_id(text) else {}
        n = self.new_draft(**({"text": doi_thu.label(src), "source": src, "note": "Làm gì với video này?"} if src
                                 else {"text": text}))
        self.show(n, new=True)
        return n

    # --- YouTube ---------------------------------------------------------

    def send_youtube(self):
        y = self.youtube
        text = "Chưa kết nối kênh YouTube. Bạn mở app, vào mục Video, bấm \"Tự đăng lên YouTube\" rồi làm theo từng bước."
        if y.connected:
            text = (f"Kênh YouTube: {y.conf.get('channel')}\n"
                    + ("Video làm xong sẽ tự đăng" if y.conf["auto"] else "Bạn tự chọn giờ đăng cho từng video")
                    + f", chế độ {youtube_post.PRIVACY[y.conf['privacy']].lower()}"
                    + (f", hẹn giờ {', '.join(y.conf['times'])} (giờ Việt Nam)" if y.next_at() else "") + ". Đổi trong app, mục Video.")
        self.say(text, **({"reply_markup": self.web.button()} if self.web.url else {}))

    def post_youtube(self, vid: str, pick: str = ""):
        """Đăng một video đã làm, kèm tiêu đề và hashtag đã viết."""
        info = read_json(VIDEOS / f"{vid}.json", None) if re.fullmatch(r"\d{1,20}", vid) else None
        if not info:
            raise youtube_post.YouTubeError("Video này không còn trong máy.")
        if (info.get("script") or {}).get("ban_hang"):
            raise youtube_post.YouTubeError("Video bán hàng chỉ đăng lên kênh TikTok bán hàng, không lên YouTube.")
        self.youtube.add(vid, info, pick)

    # --- ảnh bìa YouTube -------------------------------------------------

    def make_cover(self, vid: str):
        """Vẽ ảnh bìa cho một truyện audio đã xong rồi gửi vào chat. Hỏng thì video vẫn đăng được, chỉ không có ảnh bìa."""
        info, out = read_json(VIDEOS / f"{vid}.json", None), VIDEOS / f"{vid}.jpg"
        with self.cv:
            if not info or not (info.get("script") or {}).get("audio") or self.covers.get(vid) == "":
                return
            self.covers[vid] = ""
        why = "máy gặp lỗi"
        try:
            tmp = VIDEOS / f"{vid}.jpg.moi"
            res = self.run_task({"task": "cover", "script": info["script"], "title": info["title"], "video": str(VIDEOS / f"{vid}.mp4"),
                                 "out": str(tmp), "channel": self.youtube.conf.get("channel") or ""})
            if res.get("ok") and (VIDEOS / f"{vid}.mp4").exists():  # video có thể vừa bị xoá
                tmp.replace(out)
                why = "" if res["ai"] else f"chưa vẽ được tranh ({res['why']}) nên dùng tạm một cảnh trong video"
            else:
                why = res.get("error") or "video không còn trong máy"
            tmp.unlink(missing_ok=True)
        except Exception as e:
            print("Lỗi làm ảnh bìa:", type(e).__name__, e, flush=True)
        finally:
            with self.cv:
                self.covers.pop(vid, None)
                if why:
                    self.covers[vid] = why
        if out.exists() and (not why or "dùng tạm" in why):
            self.send_photo(out, f"Ảnh bìa YouTube: \"{info['title']}\". " + (f"Lần này {why}. " if why else "")
                            + "Muốn hình khác thì mở app, mục Video, bấm Vẽ lại ảnh bìa.")
        else:
            self.say(f"Chưa làm được ảnh bìa cho \"{info['title']}\": {why}. Mở app, mục Video để thử lại.")

    def gui_anh(self, anh: bytes, chu: str, reply_markup: dict | None = None) -> bool:
        """Ảnh sản phẩm kèm chữ và nút, không kêu chuông vì đi sau một tin đã kêu."""
        try:
            r = requests.post(f"{TG_API}/bot{self.token}/sendPhoto", files={"photo": ("san-pham.jpg", anh, "image/jpeg")}, timeout=60,
                              data={"chat_id": self.chat, "caption": chu[:1000], "disable_notification": "true", **({"reply_markup": json.dumps(reply_markup)} if reply_markup else {})}).json()
        except (requests.RequestException, ValueError) as e:  # không in nội dung lỗi: địa chỉ có chứa token
            print("Không gửi được ảnh sản phẩm:", type(e).__name__, flush=True)
            return False
        return bool(r.get("ok"))

    def send_photo(self, path: Path, caption: str):
        try:
            with open(path, "rb") as f:
                r = requests.post(f"{TG_API}/bot{self.token}/sendPhoto", files={"photo": ("anh-bia.jpg", f, "image/jpeg")}, timeout=120,
                                  data={"chat_id": self.chat, "caption": caption[:1000]}).json()
            if not r.get("ok"):
                print("Không gửi được ảnh:", r.get("description"), flush=True)
        except Exception as e:  # không in nội dung lỗi: địa chỉ có chứa token
            print("Không gửi được ảnh:", type(e).__name__, flush=True)

    # --- TikTok ----------------------------------------------------------

    def send_tiktok(self):
        t = self.tiktok
        text = "Chưa kết nối TikTok. Bạn mở app, vào mục Video, bấm \"Tự đăng lên TikTok\" rồi làm theo từng bước."
        if t.connected:
            how = "Bạn tự chọn giờ đăng cho từng video"
            if t.conf["auto"]:
                how = "Video làm xong sẽ tự đăng" + (f" vào khung {', '.join(t.conf['times'])} (giờ Việt Nam)" if t.conf["times"] else " ngay")
            text = f"TikTok: {t.conf['name']}\n{how}. Đổi trong app, mục Video."
        self.say(text, **({"reply_markup": self.web.button()} if self.web.url else {}))

    def tiktok_cua(self, info: dict):
        """Kết nối TikTok dùng cho video này: video bán hàng chỉ lên kênh bán hàng, video khác không bao giờ lên kênh đó."""
        return self.tiktok_ban if (info.get("script") or {}).get("ban_hang") else self.tiktok

    @staticmethod
    def doc_video(vid: str):
        """Thông tin một video đã làm, None nếu không còn."""
        return read_json(VIDEOS / f"{vid}.json", None) if re.fullmatch(r"\d{1,20}", vid) else None

    def post_gio(self, vid: str, pid: str = "", pick: str = "now"):
        """Đăng một video bán hàng kèm giỏ hàng, qua CreatOK."""
        info = self.doc_video(vid)
        if not info or not (info.get("script") or {}).get("ban_hang"):
            raise creatok.CreatOKLoi("Video này không còn trong máy hoặc không phải video bán hàng.")
        if self.tiktok_ban.status(vid).get("state") in ("wait", "up", "sched", "done"):
            raise creatok.CreatOKLoi("Video này đã đăng hoặc hẹn đăng qua Buffer rồi, đăng nữa là bị trùng.")
        pid = pid or self.ban_hang.sp_cua(vid, info)
        if not pid:
            raise creatok.CreatOKLoi("Bạn chọn sản phẩm để gắn vào giỏ trước nhé.")
        self.creatok.add(vid, info, pid, pick)

    def post_tiktok(self, vid: str, pick: str = ""):
        info = read_json(VIDEOS / f"{vid}.json", None) if re.fullmatch(r"\d{1,20}", vid) else None
        if not info:
            raise tiktok_post.TikTokError("Video này không còn trong máy.")
        if self.creatok.status(vid).get("state") in (*creatok.CHO_DANG, "done"):
            raise tiktok_post.TikTokError("Video này đã đăng hoặc hẹn đăng kèm giỏ rồi, đăng nữa là bị trùng.")
        self.tiktok_cua(info).add(vid, info, pick)

    # --- Facebook --------------------------------------------------------

    def send_facebook(self):
        f = self.facebook
        text = "Chưa kết nối Trang Facebook. Bạn mở app, vào mục Video, bấm \"Đăng lên Facebook\" rồi làm theo từng bước."
        if f.connected:
            text = f"Trang Facebook: {f.page()['name']}\nBạn chọn giờ đăng cho từng video trong app, mục Video."
        self.say(text, **({"reply_markup": self.web.button()} if self.web.url else {}))

    def post_facebook(self, vid: str, pick: str = "now"):
        """Đăng một video đã làm lên Trang, kèm mô tả và hashtag đã viết."""
        info = read_json(VIDEOS / f"{vid}.json", None) if re.fullmatch(r"\d{1,20}", vid) else None
        if not info:
            raise facebook_post.FacebookError("Video này không còn trong máy.")
        if (info.get("script") or {}).get("ban_hang"):
            raise facebook_post.FacebookError("Video bán hàng chỉ đăng lên kênh TikTok bán hàng, không lên Facebook.")
        self.facebook.add(vid, info, pick)

    # --- giờ đăng chọn từ lúc tạo video ----------------------------------

    @staticmethod
    def plan_of(x: dict):
        """Giờ đăng đã chọn của một nháp hoặc một video trong hàng chờ, None nếu không có. Bỏ TikTok khi video dài quá."""
        p = x.get("plan")
        to = [k for k in p["to"] if k != "tk" or x["opts"].get("length") not in LONG] if p else []
        return {**p, "to": to} if to else None

    def set_plan(self, x: dict, plan):
        """Gọi khi đang giữ self.cv."""
        x.pop("plan", None)
        if plan:
            x["plan"] = plan
        self.save()

    def run_plan(self, vid: str):
        """Video đã xong: hẹn đăng theo giờ chọn từ lúc tạo. Trễ rồi thì nhắn để chọn giờ khác, không tự đăng."""
        f = VIDEOS / f"{vid}.json"
        info = read_json(f, None)
        plan = (info or {}).get("plan")
        if not plan:
            return
        why = {}
        for k in plan["to"]:
            m = {"yt": self.youtube, "tk": self.tiktok, "fb": self.facebook}[k]
            if hen_gio.at(plan) < time.time() + hen_gio.SOON[k]:
                why[k] = f"video làm xong thì đã trễ giờ hẹn {youtube_post.when(hen_gio.at(plan))}"
            else:
                try:
                    m.add(vid, info, plan["when"], planned=True)
                except (youtube_post.YouTubeError, tiktok_post.TikTokError, facebook_post.FacebookError) as e:
                    why[k] = str(e).rstrip(".")
            if k in why:
                m.miss(vid, info["title"], why[k])
        write_json(f, {k: v for k, v in read_json(f, info).items() if k != "plan"})
        if why:
            self.say(f"\"{info['title']}\" đã xong nhưng chưa hẹn đăng được:\n"
                     + "\n".join(f"- {hen_gio.PLACES[k]}: {w}." for k, w in why.items())
                     + "\n\nMình chưa đăng gì ở đó. Bạn mở app, mục Video, chọn giờ mới nhé.",
                     **({"reply_markup": {"inline_keyboard": [[{"text": "Chọn giờ mới", "web_app": {"url": self.web.url + "/?p=videos"}}]]}}
                        if self.web.url else {}))

    def resume_plans(self):
        """Máy khởi động lại đúng lúc video vừa xong mà chưa kịp hẹn đăng: làm nốt."""
        for f in sorted(VIDEOS.glob("*.json")):
            try:
                info = read_json(f, {})
                if info.get("plan"):
                    if not info.get("post"):
                        post = self.send_post(info["script"], vid=f.stem, plan=info["plan"])
                        write_json(f, {**read_json(f, info), "post": post})
                    self.run_plan(f.stem)
            except Exception as e:
                print("Lỗi hẹn đăng video cũ:", type(e).__name__, e, flush=True)

    # --- viết lách -------------------------------------------------------

    def series_of(self, d: dict):
        """Những gì cần nhớ của truyện nhiều tập, cho một nháp hoặc một video; None nếu là video lẻ hoặc truyện đã xoá."""
        if d.get("sid"):
            st = self.stories.get(d["sid"])
            return stories.series(st, d.get("last"), d.get("want", "")) if st else None
        if not d["opts"].get("series"):
            return None
        return {"past": [], "start": stories.label_number(d["opts"].get("label", "")) or 1}

    def story_busy(self, sid: str) -> str:
        """Tập đang viết, chờ duyệt hoặc đang làm video của truyện này; rỗng nếu không có."""
        jobs = [*self.queue, *(x["job"] for x in self.running())]
        if any(j.get("sid") == sid for j in jobs):
            return "video"
        return "draft" if any(d.get("sid") == sid and (d["stage"] != "next" or d.get("busy"))
                              for d in self.drafts.values()) else ""

    def drop_next(self, sid: str):
        """Gỡ lời mời viết tập sau của một truyện."""
        with self.cv:
            gone = [k for k, d in self.drafts.items() if d.get("sid") == sid and d["stage"] == "next" and not d.get("busy")]
            old = [self.drafts.pop(k).get("msg") for k in gone]
            self.save()
        for mid in old:
            if mid:
                self.strip(mid)

    def write_episode(self, sid: str, last: bool, want: str, plan=None):
        """Viết tập kế tiếp của một truyện, từ mục Truyện trong giao diện web."""
        self.drop_next(sid)
        st = self.stories[sid]
        ep = stories.episode(self.series_of({"sid": sid}))
        n = self.new_draft(text=f"{st['name']}, tập {ep}" + (f": {want}" if want else ""), sid=sid, last=last, want=want,
                           opts={**st["opts"], "chars": list(st["opts"]["chars"])}, web=True, **({"plan": plan} if plan else {}))
        self.start_task(n, "write")

    def learn(self, sid: str):
        """Đọc các tập chưa ghi nhớ của một truyện. Lỗi thì thôi, lần viết tập sau sẽ thử lại."""
        with self.learn_lock:
            while True:
                with self.cv:
                    st = self.stories.get(sid)
                    e = next((x for x in st["episodes"] if not x.get("recap")), None) if st else None
                    if not e:
                        return
                    asked = {k: st[k] for k in stories.FIELDS}
                    task = {"task": "remember", "name": st["name"], "topic": st["topic"], "memory": asked, "ep": e["ep"],
                            "text": e["text"], "style": st["style"], "script_characters": e.get("characters") or
                            (st["characters"] if len(st["episodes"]) == 1 else None)}
                    self.learning.add(sid)
                try:
                    res = self.run_task(task)
                except Exception as x:
                    res = {"ok": False, "error": type(x).__name__}
                with self.cv:
                    self.learning.discard(sid)
                    st = self.stories.get(sid)
                    if not res.get("ok"):
                        print("Chưa ghi nhớ được truyện:", res.get("error"), flush=True)
                        return
                    if st and any(x is e for x in st["episodes"]):  # có thể vừa bị xoá trong lúc chờ
                        stories.learn(st, e, asked, res)
                        self.save_stories()

    def finish_episode(self, job: dict, vid: str):
        """Làm xong một tập: ghi vào sổ truyện, rồi mời viết tập sau, trừ khi vừa làm tập cuối."""
        script, s = job["script"], self.series_of(job)
        if not s:
            return
        o = job["opts"]
        with self.cv:
            st = self.stories.get(job.get("sid"))
            if not st:
                st = stories.new(stories.base_name(script["title"]), o, topic=job["text"])
                self.stories[st["id"]] = st
            stories.add_episode(st, stories.episode(s), script, last=s.get("last"))
            st["voice"] = st["voice"] or narrator(script)[0]
            st["opts"] = {**o, "chars": list(o["chars"]), "series": True, "label": logo.next_label(o.get("label", ""))}
            self.save_stories()
        self.tag_video(vid, st["id"])
        if not s.get("last"):
            self.show(self.new_draft(stage="next", text=job["text"], sid=st["id"], opts=dict(st["opts"])), new=True)
        self.learn(st["id"])

    @staticmethod
    def tag_video(vid: str, sid: str):
        f = VIDEOS / f"{vid}.json"
        info = read_json(f, None)
        if info:
            write_json(f, {**info, "sid": sid})

    def story_from_video(self, vid: str) -> str:
        """Truyện của một video đã làm. Video lẻ thì lập truyện mới, coi video đó là tập đã kể. Trả về mã truyện, rỗng nếu
        video cũ không còn lưu kịch bản."""
        info = read_json(VIDEOS / f"{vid}.json", {}) if re.fullmatch(r"\d{1,20}", vid) else {}
        script = info.get("script")
        with self.cv:
            if info.get("sid") in self.stories:
                return info["sid"]
            if not script:
                return ""
            o = {**DEFAULT_OPTS, **info.get("opts", {})}
            st = stories.new(stories.base_name(script["title"]), o, topic=info.get("text", ""))
            ep = stories.label_number(o["label"]) or stories.label_number(script["title"]) or 1
            stories.add_episode(st, ep, script)
            st["voice"] = narrator(script)[0]
            st["opts"]["label"] = logo.next_label(o["label"])
            self.stories[st["id"]] = st
            self.save_stories()
        self.tag_video(vid, st["id"])
        return st["id"]

    def continue_video(self, vid: str):
        """Nút "Viết tập tiếp theo" dưới một video trong chat."""
        sid = self.story_from_video(vid)
        if not sid:
            self.say("Video này không còn trong máy. Bạn mở app, vào mục Truyện, bấm \"Truyện mới\" rồi kể lại tập đã làm nhé.")
        elif self.story_busy(sid):
            self.say("Tập tiếp theo của truyện này đang được viết hoặc đang làm rồi.")
        else:
            self.drop_next(sid)
            st = self.stories[sid]
            self.show(self.new_draft(stage="next", text=st["name"], sid=sid,
                                     opts={**st["opts"], "chars": list(st["opts"]["chars"])}), new=True)

    def start_task(self, n: str, task: str, auto: bool = False, new: bool = False, **extra):
        with self.cv:
            d = self.drafts[n]
            d["busy"], d["auto"] = {"task": task, **extra}, auto
            for k in ("menu", "note", "waiting"):
                d.pop(k, None)
            self.save()
            self.cv.notify_all()
        self.show(n, new=new)

    @staticmethod
    def last_step() -> str:
        """Dòng tiến độ mới nhất trong log của video đang làm."""
        return tien_do.last(tien_do.tail(LOG_FILE))

    def child_env(self) -> dict:
        return {**os.environ, **{k: v for k, v in self.keys.items() if v}, **({giong_saydi.BIEN: self.saydi.key} if self.saydi.key else {}), **self.gemini.env(), "ASSETS": str(ASSETS),
                "PYTHONUNBUFFERED": "1"}

    def run_task(self, task: dict, current=None, n: str = "") -> dict:
        """Chạy story_task.py. current: hàm kiểm tra việc còn cần làm không (đã /huy thì thôi). n: mục đang viết, để theo dõi tiến độ."""
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d, "in.json"), Path(d, "out.json")
            src.write_text(json.dumps(task, ensure_ascii=False), encoding="utf-8")
            with self.cv:
                if current and not current():
                    return {"ok": False, "error": "đã dừng"}
                log = Path(d, "log.txt")
                with open(log, "w", encoding="utf-8") as f:
                    proc = subprocess.Popen([*NICE, sys.executable, str(HERE / "story_task.py"), str(src), str(out)], cwd=HERE,
                                            env=self.child_env(), start_new_session=True, **({"stdout": f} if n else {}))
                if n:
                    self.writing = (n, log, time.time())
                if current:
                    self.task_proc = proc
            try:
                proc.wait(timeout=AUDIO_TASK_TIMEOUT if task.get("length") in AUDIO_LENGTHS else LONG_TASK_TIMEOUT if task.get("length") in LONG else TASK_TIMEOUT)
            except subprocess.TimeoutExpired:
                self.kill(proc)
                proc.wait()
                return {"ok": False, "error": "AI trả lời quá lâu"}
            finally:
                if n:
                    self.writing = None
                    print(log.read_text(encoding="utf-8", errors="replace").strip(), flush=True)
            return read_json(out, {"ok": False, "error": "chương trình dừng đột ngột"})

    def read_source(self, d: dict, still) -> dict:
        """Lấy lời kể của video gốc nếu chưa có. VPS bị YouTube chặn thì hỏi Supadata, rồi nhờ máy Windows. Trả về lỗi, rỗng nếu đã xong."""
        src = d.get("source")
        if not src or src.get("text"):
            return {}
        vps = lambda: self.run_task({"task": "source", "vid": src["vid"]}, still)  # noqa: E731
        others = [lambda: self.reader.read(src["vid"], still), lambda: self.helper.read(src["vid"], still)]
        res, said, asked = {}, [], False
        for way in ([*others, vps] if src.get("blocked") else [vps, *others]):  # đã biết VPS bị chặn thì để VPS sau cùng
            if not still():
                return {"ok": False, "error": "đã dừng"}
            got = way()
            if not got:
                continue  # chưa có khoá, hoặc máy phụ đang tắt
            res = got
            if res.get("ok") or not res.get("retry"):
                asked = True
                break
            print("Chưa đọc được video YouTube:", res.get("error"), flush=True)
            said.append(res.get("error") or "")
            if way is vps:
                src["blocked"] = True
        if not asked:
            res = {"ok": False, "error": ", ".join(dict.fromkeys(said))}
            if self.helper.paired and src.get("waits", 0) < MAX_WAITS:
                src["waits"] = src.get("waits", 0) + self.helper.online  # máy đang tắt thì chờ bao lâu cũng được
                res["wait"] = True
            else:
                res["error"] += (", máy Windows cũng không trả lời" if self.helper.paired else "") + (
                    ". Bạn dán lời kể của video vào app nhé" if self.reader.connected else
                    ". Bạn dán khoá Supadata hoặc dán lời kể của video vào app nhé")
        if not res.get("ok"):
            return res
        with self.cv:
            src.update({k: res[k] for k in ("title", "channel", "seconds", "text")})
            d["text"] = doi_thu.label(src)
            self.save()
        return {}

    def resume_waiting(self):
        """Máy phụ vừa gọi về hoặc vừa có khoá Supadata: viết tiếp các nháp đang chờ nó đọc video."""
        with self.cv:
            todo = [(n, d.pop("waiting")) for n, d in self.drafts.items() if d.get("waiting") and not d.get("busy")]
        for n, w in todo:
            self.start_task(n, w["task"], auto=w["auto"])

    def writer(self):
        while True:
            with self.cv:
                while True:
                    n = next((k for k, d in self.drafts.items() if d.get("busy")), None)
                    if n:
                        break
                    self.cv.wait()
                d = self.drafts[n]
                busy = d["busy"]
            if d.get("sid"):  # tập trước phải được ghi nhớ xong đã
                self.learn(d["sid"])
            still = lambda: d.get("busy") is busy  # noqa: B023, E731
            try:
                res = self.read_source(d, still) if busy["task"] != "edit" else {}
                with self.cv:
                    task = {**busy, "topic": d["text"], "chars": list(d["opts"]["chars"]), "length": d["opts"]["length"],
                            "setting": d["opts"].get("setting", "auto"), "style": d["opts"].get("style", "2d"),
                            "script": d.get("script"), "avoid": d.get("seen", []), "source": d.get("source"),
                            "series": self.series_of(d)}
                res = res or self.run_task(task, still, n if busy["task"] == "write" and task["length"] in AUDIO_LENGTHS else "")
            except Exception as e:
                res = {"ok": False, "error": type(e).__name__}
            try:
                self.task_done(n, d, busy, res)
            except Exception as e:
                print("Lỗi gửi kết quả:", type(e).__name__, e, flush=True)

    def task_done(self, n: str, d: dict, busy: dict, res: dict):
        with self.cv:
            if d.get("busy") is not busy:
                return  # đã /huy trong lúc chờ
            del d["busy"]
            if d.get("source") and res.get("brief"):
                d["source"]["brief"] = res["brief"]
            if res.get("wait"):
                d["waiting"] = {"task": busy["task"], "auto": bool(d.get("auto"))}
                d["note"] = (f"Chưa đọc được video này: {res['error'][:200]}. Bạn " if self.reader.connected else
                             "YouTube chặn VPS. Muốn đọc được cả khi máy Windows tắt, bạn mở mục Viết lại từ video YouTube và dán khoá Supadata. Không thì ") + (
                    "bật máy Windows lên là mình tự viết tiếp, bạn không cần bấm lại. Không muốn chờ thì tạo mục mới và dán lời kể của video.")
            elif not res.get("ok"):
                print("Lỗi viết:", res.get("error"), flush=True)
                d["note"] = f"Chưa viết được ({res.get('error', '')[:200]}). Bạn bấm thử lại nhé."
            elif busy["task"] == "ideas":
                d.update(stage="ideas", ideas=res["ideas"])
                d["seen"] = (d.get("seen", []) + [x["title"] for x in res["ideas"]])[-30:]
            else:
                d.update(stage="script", script=res["script"], new_images=res["new_images"],
                         new_chars=res["new_chars"])
                if res.get("shared"):
                    d["note"] = f"Câu {', '.join(map(str, res['shared'][:15]))} còn giống lời video gốc, bạn nên sửa trước khi làm."
                if res.get("dark_look"):
                    d["note"] = (d.get("note", "") + " Bạn đang chọn kiểu Người que, hồi hộp nên hình sẽ tối như truyện rùng rợn. Truyện này không "
                                 "thuộc loại đó, muốn hình sáng thì đổi Phong cách rồi viết lại.").strip()
            self.save()
        if d.get("web"):
            if res.get("ok") and d.get("auto"):
                self.enqueue(n)
            elif not self.web.watching():  # đã đóng giao diện: nhắn một câu cho biết
                self.say("Ý tưởng đã có, bạn mở app để chọn." if res.get("ok") and busy["task"] == "ideas" else
                         f"Kịch bản \"{d['script']['title']}\" đã xong, bạn mở app để duyệt." if res.get("ok") else d["note"])
            return
        if d["stage"] == "ideas" and d.get("note"):  # thẻ gợi ý không có chỗ ghi lỗi
            self.say(d.pop("note"))
        if res.get("ok") and busy["task"] != "ideas":
            if d.get("auto"):
                self.enqueue(n)
                return
            self.send_script(d)
        self.show(n, new=True)

    def send_script(self, d: dict):
        """Gửi lời kịch bản, chia nhỏ nếu dài quá một tin nhắn."""
        parts = [f"KỊCH BẢN: {d['script']['title']}\n"]
        part = 0
        for i, s in enumerate(d["script"]["shots"], 1):
            if s.get("chapter"):
                part += 1
                head = f"PHẦN {part}: {s['chapter']}\n"
                if part == 1:
                    parts[-1] += "\n" + head
                else:
                    parts.append(head)
            who = s.get("speaker") or "narrator"
            line = f"\n{i}. " + ("" if who == "narrator" else f"[{who}] ") + s["text"]
            if len(parts[-1]) + len(line) > 3900:
                parts.append("")
            parts[-1] += line
        ids = [(self.say(p).get("result") or {}).get("message_id") for p in parts]
        with self.cv:
            d["body"] = [i for i in ids if i]

    def send_post(self, script: dict, series=None, vid: str = "", credit: str = "", plan=None) -> dict:
        """Nội dung đăng YouTube/TikTok: chạm là chép được. Nơi nào đã hẹn giờ sẵn (plan) thì không mời đăng nữa."""
        to = (plan or {}).get("to", [])
        res = self.run_task({"task": "post", "script": script, "series": series})
        if not res.get("ok"):
            print("Không viết được nội dung đăng:", res.get("error"), flush=True)
            return {"credit": credit} if credit else {}
        caption = (res["description"] + (f"\n{credit}" if credit else "") + "\n\n" + " ".join(res["hashtags"])).strip()
        copy = [[{"text": label, "copy_text": {"text": t}}] for label, t in
                (("Chép tiêu đề + hashtag YouTube", res["youtube"]), ("Chép mô tả và hashtag", caption)) if len(t) <= 256]
        ban, tk = bool(script.get("ban_hang")), self.tiktok_cua({"script": script})
        if ban:
            copy = copy[-1:] if len(caption) <= 256 else []
        if vid and not ban and self.youtube.connected and "yt" not in to and (plan or not self.youtube.conf["auto"]):
            copy.append([{"text": "Đăng YouTube ngay", "callback_data": f"yt:{vid}"},
                         *([{"text": "Chọn giờ đăng", "web_app": {"url": self.web.url + "/?p=videos"}}] if self.web.url else [])])
        if vid and tk.connected and not (ban and self.creatok.connected) and "tk" not in to and (plan or not tk.conf["auto"]) and not script.get("audio"):
            copy.append([{"text": "Đăng TikTok ngay", "callback_data": f"tk:{vid}"},
                         *([{"text": "Chọn giờ đăng TikTok", "web_app": {"url": self.web.url + "/?p=videos"}}] if self.web.url else [])])
        if vid and not ban and self.facebook.connected and "fb" not in to:
            copy.append([{"text": "Đăng Facebook ngay", "callback_data": f"fb:{vid}"},
                         *([{"text": "Chọn giờ đăng", "web_app": {"url": self.web.url + "/?p=videos"}}] if self.web.url else [])])
        if vid and not script.get("ban_hang") and (not series or series.get("last")):  # tập giữa truyện thì đã có lời mời viết tập sau
            copy.append([{"text": "Viết tập tiếp theo của video này", "callback_data": f"tt:{vid}"}])
        self.say("Nội dung đăng, chạm vào chữ để chép:\n\n"
                 + ("" if ban else f"Tiêu đề + hashtag YouTube ({len(res['youtube'])}/100 ký tự):\n<code>{html.escape(res['youtube'])}</code>\n\n") +
                 f"Mô tả và hashtag:\n<code>{html.escape(caption)}</code>",
                 parse_mode="HTML", reply_markup={"inline_keyboard": copy})
        return {"title": res["title"], "youtube": res["youtube"], "caption": caption, **({"credit": credit} if credit else {})}

    def enqueue(self, n: str):
        with self.cv:
            d = self.drafts.pop(n)
            self.queue.append({"id": n, "at": time.time(), "script": d["script"], "opts": d["opts"], "text": d["text"],
                               "new_images": d["new_images"], "new_chars": d["new_chars"],
                               **{k: d[k] for k in ("sid", "last", "want", "source", "plan") if k in d}})
            idle = (0 if self.current else 1) + self.helper.room()
            ahead = 0 if len(self.queue) <= idle else len(self.queue) - 1 + len(self.running())
            self.save()
            self.cv.notify_all()
        if d.get("msg"):
            self.strip(d["msg"])
        if ahead:
            self.say(f"Đã xếp hàng \"{d['script']['title']}\", còn {ahead} video phía trước.")

    def retry(self, job: dict, note: str, log: str | None = None):
        """Video dừng giữa chừng: đưa lại thẻ kịch bản để bấm làm lại, khỏi viết lại. log: nhật ký nếu không phải do VPS vừa làm."""
        if job.get("ban_hang"):  # video bán hàng có thẻ riêng ở mục Bán hàng
            self.say(f"Video bán hàng \"{job['script']['title']}\": " + self.ban_hang.sau(job, "", note.replace("Kịch bản vẫn còn", "Lời và ảnh vẫn còn ở mục Bán hàng"), tien_do.tail(LOG_FILE) if log is None else log))
            return
        job = {k: v for k, v in job.items() if k not in ("at", "lost")}
        self.show(self.new_draft(**{**job, "stage": "script", "note": note}), new=True)

    def handle(self, up: dict):
        cq, msg = up.get("callback_query"), up.get("message")
        chat = ((cq or {}).get("message") or msg or {}).get("chat", {}).get("id")
        if str(chat) != self.chat:
            return  # người lạ nhắn bot: bỏ qua
        if cq:
            self.on_button(cq)
        elif msg and (msg.get("text") or "").strip():
            self.on_text(msg["text"].strip(), (msg.get("reply_to_message") or {}).get("message_id"))
        elif msg and self.sao_luu.nhan_file(msg):
            pass
        elif msg and (msg.get("audio") or str((msg.get("document") or {}).get("mime_type")).startswith("audio/")):
            self.add_music(msg.get("audio") or msg["document"])
        elif msg and str((msg.get("document") or {}).get("file_name")).lower().endswith(".json"):
            self.add_voice(msg["document"])
        elif msg and (msg.get("photo") or str((msg.get("document") or {}).get("mime_type")).startswith("image/")):
            self.add_logo(msg["photo"][-1] if msg.get("photo") else msg["document"])  # ảnh cuối là bản to nhất
        elif msg and (msg.get("video") or str((msg.get("document") or {}).get("mime_type")).startswith("video/")):
            self.ask_clip(msg.get("video") or msg["document"])
        elif msg:
            self.say("Mình chỉ đọc được chữ, file nhạc, ảnh logo và video nền. Bạn nhắn ý tưởng bằng chữ nhé.")

    # --- máy phụ ---------------------------------------------------------

    def send_helper(self, new: bool = False):
        """Thẻ của máy Windows ở nhà: đang bật hay tắt, hoặc cách cài và mã ghép."""
        h = self.helper
        if h.paired and not new:
            self.say(f"Đã ghép máy {h.name}, {h.status}.",
                     reply_markup={"inline_keyboard": [[{"text": "Lấy mã để ghép lại", "callback_data": "may:moi"}],
                                                       [{"text": "Ngắt máy này", "callback_data": "may:ngat"}]]})
            return
        if not self.web.tunnel:
            self.say(f"Chưa lấy được mã: {self.web.error}. Bạn thử lại sau một phút nhé.")
            return
        self.say("Cho máy Windows ở nhà cùng làm video:\n\n"
                 "1. Trên máy đó, bấm nút Start, gõ <b>powershell</b> rồi bấm Enter.\n"
                 f"2. Dán dòng này vào, bấm Enter:\n<code>{html.escape(may_phu.INSTALL.format(h.new_code(self.web.tunnel)), quote=False)}</code>\n\n"
                 "Máy tự cài rồi tự nhận video. Dòng trên có mã riêng của bạn, dùng được một lần trong 1 giờ, đừng gửi cho người khác.", parse_mode="HTML")

    def running(self) -> list:
        """Mọi video đang làm, trên cả hai máy."""
        mine = [{"job": self.current, "started": self.started, **tien_do.parse(self.last_step()), "where": "VPS", "vid": ""}] if self.current else []
        return mine + [{"job": x["job"], "started": x["started"], **tien_do.parse(x["step"]), "at": int(x.get("step_at") or 0), "where": "máy Windows", "vid": k}
                       for k, x in self.remote.items()]

    def here_only(self, job: dict) -> bool:
        """Việc chỉ VPS được làm: video đọc bằng giọng của chủ máy (file giọng không rời VPS). Video bán hàng thì VPS đọc giọng rồi máy Windows
        dựng hình; giọng của tool đọc rất tốn RAM nên chỉ làm vậy khi VPS không bận video khác, giọng Saydi thì lúc nào cũng được."""
        if job.get("ban_hang"):
            return job["viec"]["giong"] not in giong_saydi.VOICES and bool(self.current)
        return (job.get("opts") or {}).get("voice") == "toi"

    def next_job(self, helper: bool = False):
        """Lấy một video khỏi hàng chờ cho máy đang hỏi, None nếu chưa có việc hợp. Gọi khi đang giữ self.cv.
        Máy phụ khoẻ hơn nên được nhận trước, và nhận truyện audio trước; VPS lo phần còn lại."""
        audio = lambda j: bool(j["script"].get("audio")) and not self.here_only(j)  # noqa: E731
        if helper:
            can = sorted((j for j in self.queue if j.get("lost", 0) < 2 and not self.here_only(j)), key=lambda j: not audio(j))
        else:
            room, now = self.helper.room(), time.time()
            theirs = sorted((j for j in self.queue if j.get("lost", 0) < 2 and not self.here_only(j)), key=lambda j: not audio(j))[:room]
            ban = [j for j in theirs if j.get("ban_hang")][0 if any(x["job"].get("ban_hang") for x in self.remote.values()) else 1:]
            theirs = [j for j in theirs if not any(j is x for x in ban)]   # nhiều video bán hàng thì mỗi máy làm một cái
            can = [j for j in self.queue if now - j.get("at", 0) >= (AUDIO_WAIT if audio(j) and self.helper.ready else HELPER_FIRST)
                   or not (any(j is x for x in theirs) or (audio(j) and self.helper.ready))]
        if not can:
            return None
        self.queue[:] = [j for j in self.queue if j is not can[0]]
        return can[0]

    def yielding(self, job: dict) -> str:
        """Câu giải thích khi VPS rảnh mà truyện audio vẫn chờ, rỗng nếu không phải đang nhường máy phụ."""
        left = AUDIO_WAIT - (time.time() - job.get("at", 0))
        if self.current or not job["script"].get("audio") or self.here_only(job) or not self.helper.ready or left <= 0:
            return ""
        return f"Đang nhường máy Windows làm vì máy đó khoẻ hơn. Khoảng {int(left // 60) + 1} phút nữa mà nó chưa nhận thì VPS tự làm."

    def new_vid(self) -> tuple:
        """(mã video, giờ bắt đầu), không trùng với video nào đang làm."""
        t = time.time()
        while int(t) in [int(x["started"]) for x in self.running()]:
            t += 1
        return str(int(t * 1000)), t

    @staticmethod
    def time_limit(script: dict) -> int:
        return (AUDIO_JOB_TIMEOUT if script.get("audio") else LONG_JOB_TIMEOUT if any(s.get("chapter") for s in script["shots"])
                else JOB_TIMEOUT)

    def send_video(self, path: Path, caption: str, size: list) -> bool:
        """Gửi vào chat video do máy phụ nộp về, trả về đã gửi được chưa. Không gửi được thì video vẫn còn trong app."""
        for wait in (5, 30, 0):
            try:
                with open(path, "rb") as f:
                    r = requests.post(f"{TG_API}/bot{self.token}/sendVideo", files={"video": ("story.mp4", f, "video/mp4")}, timeout=600,
                                      data={"chat_id": self.chat, "caption": caption[:1000], "supports_streaming": "true",
                                            "width": str(size[0]), "height": str(size[1])}).json()
                if r.get("ok"):
                    return True
                why = r.get("description")
            except Exception as e:
                why = type(e).__name__
            print("Không gửi được video:", why, flush=True)
            time.sleep(wait)
        self.say("Video đã xong nhưng chưa gửi được vào chat. Bạn mở app, mục Video để xem và tải về nhé.")
        return False

    # --- làm video -------------------------------------------------------

    @staticmethod
    def keep_video(vid: str, **info):
        """Ghi thông tin video đã lưu, rồi xoá bớt video cũ cho khỏi đầy ổ đĩa."""
        if not (VIDEOS / f"{vid}.mp4").exists():
            return
        write_json(VIDEOS / f"{vid}.json", info)
        total = 0
        for i, f in enumerate(sorted(VIDEOS.glob("*.mp4"), key=lambda f: -f.stat().st_mtime)):
            total += f.stat().st_size
            if i and (i >= MAX_VIDEOS or total > MAX_VIDEO_BYTES):
                f.unlink()
                f.with_suffix(".json").unlink(missing_ok=True)
                f.with_suffix(".jpg").unlink(missing_ok=True)

    @staticmethod
    def kill(proc):
        if proc and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)  # cả ffmpeg con
            except ProcessLookupError:
                pass

    def job_env(self, job: dict, where: str = "") -> dict:
        """Lựa chọn của một video cho local_run.py. where: tên máy phụ nếu làm ở đó."""
        script, o = job["script"], {**DEFAULT_OPTS, **job["opts"]}
        voice = narrator(script, self.series_of(job))[0] if o["voice"] == "auto" or o["voice"] not in AUDIO_VOICES else o["voice"]
        two = self.helper.paired
        at = " trên " + (where or "VPS") if two else ""
        return {"VOICE": {"female": "nu", "male": "nam"}.get(giong_that.VOICES.get(voice, ("", ""))[1], voice),
               "GIONG": voice if voice in giong_that.VOICES else "edge",
               "NEN": o["nen"] if script.get("audio") else "",
               "PHU_DE": "off" if o["nen"] == "cua_toi" and not o["chu"] else "",
               "CHAO": loi_chao.line(ASSETS) if script.get("audio") else "",
               "MUSIC": "off" if o["music"] == "off" else "on", "MUSIC_PICK": o["music"],
               "LABEL": o["label"], "LABEL_POS": o["label_pos"], "CHAR_IDS": ",".join(o["chars"]), "QUIET_START": "1",
               "START_MSG": f"Bắt đầu làm video \"{script['title']}\"{at}. " + (
                   "Truyện audio dài nên máy phải đọc và dựng lâu. Gõ /trangthai để xem đang tới đâu." if script.get("audio") and two else
                   "Truyện audio dài nên máy phải đọc và dựng khoảng 1 đến 3 tiếng, trong lúc đó các video khác phải chờ. Gõ /trangthai để xem đang tới đâu."
                   if script.get("audio") else
                   f"Video {o['length']} phút nên phải chờ lâu, có thể hơn nửa tiếng. Gõ /trangthai để xem đang tới đâu."
                   if any(s.get("chapter") for s in script["shots"]) else
                   "Kiểu người que thường xong trong vài phút." if script.get("style") else
                   "Thường mất khoảng 10 phút, lâu hơn nếu phải vẽ nhân vật mới.")}

    def run_job(self, job: dict, vid: str) -> int:
        shutil.rmtree(TMP, ignore_errors=True)
        TMP.mkdir(parents=True, exist_ok=True)
        script_file = TMP / "script.json"
        script_file.write_text(json.dumps(job["script"], ensure_ascii=False), encoding="utf-8")
        env = {**self.child_env(), **({} if job.get("ban_hang") else self.job_env(job)), "SCRIPT_FILE": str(script_file), "TMPDIR": str(TMP),
               "VIDEO_OUT": str(VIDEOS / f"{vid}.mp4"), "NHAT_KY": str(LOG_FILE)}
        VIDEOS.mkdir(parents=True, exist_ok=True)
        cmd = self.ban_hang.lenh(job, vid, TMP, VIDEOS) if job.get("ban_hang") else [sys.executable, str(HERE / "local_run.py")]
        if self.ban_hang.may.acquire(timeout=300):  # đang đọc thử giọng thì chờ xong, hai bộ đọc cùng chạy là hết RAM
            self.ban_hang.may.release()
        with open(LOG_FILE, "w", encoding="utf-8") as log:
            with self.cv:
                if self.cancelled:
                    return -1
                self.proc = subprocess.Popen([*NICE, *cmd], cwd=HERE, env=env,
                                             stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                return self.proc.wait(timeout=self.time_limit(job["script"]))
            except subprocess.TimeoutExpired:
                self.kill(self.proc)
                self.proc.wait()
                return -100
            finally:
                shutil.rmtree(TMP, ignore_errors=True)

    def worker(self):
        while True:
            with self.cv:
                while not (job := self.next_job()):
                    self.cv.wait(5 if self.queue else None)  # có việc nhưng đang nhường máy phụ: lát nữa xem lại
                vid, self.started = self.new_vid()
                self.current, self.cancelled = job, False
                self.save()
            try:
                rc = self.run_job(job, vid)
            except Exception as e:
                print("Lỗi chạy video:", type(e).__name__, e, flush=True)
                rc = 1
            with self.cv:
                cancelled, self.current = self.cancelled, None
                self.save()
            self.after_job(job, vid, self.started, rc, cancelled, {**tien_do.times(tien_do.tail(LOG_FILE)), "where": "VPS"})

    def ask_clip(self, f: dict):
        """Video gửi vào chat: hỏi có lưu làm nền truyện audio không."""
        if (f.get("file_size") or 0) > 20 * 1024 * 1024:
            self.say("Video quá 20 MB, Telegram không cho bot tải. Bạn mở app, mục Audio, bấm Thêm video hoặc dán link Google Drive nhé, ở đó nhận tới 2 GB.")
            return
        self.seq += 1
        n = str(self.seq)
        self.clips[n] = f["file_id"]
        self.say("Lưu video này làm nền truyện audio? Chỉ thêm video bạn quay hoặc được phép dùng.",
                 reply_markup={"inline_keyboard": [[{"text": "Thêm vào nền", "callback_data": f"na:{n}"}, {"text": "Thôi", "callback_data": "na:thoi"}]]})

    def add_clip(self, file_id: str):
        try:
            r = tg_call(self.token, "getFile", file_id=file_id)
            data = requests.get(f"{TG_API}/file/bot{self.token}/{r['result']['file_path']}", timeout=120)
            data.raise_for_status()
            new = self.own.add_bytes(data.content, time.strftime("Video gửi %d/%m %H:%M"))
        except nen_nau_an.KitchenError as e:
            self.say(f"Chưa thêm được: {e}.")
            return
        except Exception as e:  # không in nội dung lỗi: địa chỉ tải có chứa token
            print("Không thêm được video nền:", type(e).__name__, flush=True)
            self.say("Mình không dùng được video này. Bạn thử video khác nhé.")
            return
        self.say("Đã lưu, mình đang cắt nhỏ video này." if new else "Video này đã có trong máy rồi.")

    def own_done(self, names: list, first: bool):
        """Cắt xong video nền của chủ máy, họ có thể đã đóng app."""
        s = self.own.status()
        self.say((f"Đã cắt xong video nền \"{names[0]}\". " if len(names) == 1 else f"Đã cắt xong {len(names)} video nền. ") + (
            f"Trong máy có {s['have']} đoạn, dài {max(1, round(s['sec'] / 60))} phút. Vào app, mục Audio, chọn Video của bạn để dùng." if s["ready"] else
            f"Mới có {s['sec']} giây, cần ít nhất {s['need']} giây, bạn thêm video nữa nhé."))
        if first:
            self.nen_sample("cua_toi")

    def nen_sample(self, nen: str):
        """Gửi một đoạn ngắn với nền quay thật vào chat. Không phải video thật nên không vào hàng chờ, không lưu, không tự đăng."""
        tmp = DATA / f"xem_thu_{nen}"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        write_json(tmp / "script.json", {**nen_nau_an.SAMPLE, "title": "Xem thử nền " + ("video của bạn" if nen == "cua_toi" else "nấu ăn")})
        env = {**self.child_env(), "SCRIPT_FILE": str(tmp / "script.json"), "TMPDIR": str(tmp), "NEN": nen, "PHU_DE": "off" if nen == "cua_toi" else "", "VOICE": "nu", "GIONG": "edge",
               "MUSIC": "on", "QUIET_START": "1", "START_MSG": "Đã có đủ cảnh quay làm nền. Mình làm một đoạn ngắn cho bạn xem thử kiểu hình này."}
        env.pop("VIDEO_OUT", None)
        try:
            with open(tmp / "log.txt", "w", encoding="utf-8") as log:
                rc = subprocess.run([sys.executable, str(HERE / "local_run.py")], cwd=HERE, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=1800).returncode
            if rc:
                print("Không làm được đoạn xem thử:", (tmp / "log.txt").read_text(encoding="utf-8", errors="replace")[-500:], flush=True)
        except (OSError, subprocess.SubprocessError) as e:
            print("Không làm được đoạn xem thử:", type(e).__name__, flush=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def after_job(self, job: dict, vid: str, started: float, rc: int, cancelled: bool = False, times: dict | None = None, log: str | None = None):
        """Việc sau khi một video dừng hoặc xong, dù làm ở VPS hay ở máy phụ (log: nhật ký của máy phụ)."""
        info = {"title": job["script"]["title"], "created": int(started), "script": job["script"],
                "opts": job["opts"], "text": job["text"], "sid": job.get("sid", ""),
                **({"times": times} if times and times.get("tong") else {})}
        print(f"Video xong, mã {rc}, {time.time() - started:.0f}s", flush=True)
        with self.cv:
            plan = self.plan_of(job)
        self.keep_video(vid, **info, **({"plan": plan} if plan and not rc and not cancelled else {}))
        if cancelled:
            self.retry(job, "Đã dừng video này. Kịch bản vẫn còn, muốn thì bấm làm lại.", log)
        elif rc:
            why = {-100: "quá lâu chưa xong nên mình đã dừng",
                   -9: "máy hết RAM nên video bị dừng"}.get(rc, "xem tin báo lỗi phía trên, nếu có")
            self.retry(job, f"Video chưa làm được ({why}). Kịch bản vẫn còn, thử lại không?", log)
        else:
            credit = ""
            if job["script"].get("audio") and job["opts"].get("nen") == "nau_an":
                credit = self.kitchen.credit()
                self.kitchen.grow()
            elif job["script"].get("audio") and job["opts"].get("nen") == "cua_toi":
                credit = self.own.credit()
            if job.get("ban_hang"):
                self.ban_hang.sau(job, vid, log=tien_do.tail(LOG_FILE) if log is None else log)
            self.make_cover(vid)  # trước nút đăng và trước khi tự đăng, để video lên là có ảnh bìa
            try:
                self.keep_video(vid, **info, post=self.send_post(job["script"], self.series_of(job), vid, credit, plan),
                                **({"plan": plan} if plan else {}))
                if plan:  # đã chọn nơi đăng cho riêng video này nên không theo lựa chọn tự đăng chung
                    self.run_plan(vid)
                if job.get("ban_hang"):  # chỉ lên kênh TikTok bán hàng, không theo lựa chọn tự đăng của kênh truyện
                    self.ban_hang.tu_dang(job["ban_hang"], vid)
                    return
                if not plan and self.youtube.connected and self.youtube.conf["auto"]:
                    try:
                        self.post_youtube(vid)
                    except youtube_post.YouTubeError as e:
                        self.say(f"Chưa đăng được lên YouTube: {e}")
                if not plan and self.tiktok.connected and self.tiktok.conf["auto"] and not job["script"].get("audio"):  # TikTok không hợp video ngang dài
                    try:
                        self.post_tiktok(vid)
                    except tiktok_post.TikTokError as e:
                        self.say(f"Chưa đăng được lên TikTok: {e}")
                self.finish_episode(job, vid)
            except Exception as e:
                print("Lỗi sau khi gửi video:", type(e).__name__, e, flush=True)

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
            {"command": "app", "description": "Mở giao diện web"},
            {"command": "ytuong", "description": "Gợi ý 5 ý tưởng video"},
            {"command": "logo", "description": "Xem và chỉnh logo trên video"},
            {"command": "youtube", "description": "Tự đăng video lên YouTube"},
            {"command": "tiktok", "description": "Tự đăng video lên TikTok"},
            {"command": "facebook", "description": "Đăng video lên Trang Facebook"},
            {"command": "maytinh", "description": "Cho máy Windows ở nhà cùng làm video"},
            {"command": "saoluu", "description": "Sao lưu hoặc lấy lại dữ liệu"},
            {"command": "trangthai", "description": "Xem máy đang làm gì"},
            {"command": "huy", "description": "Dừng việc đang làm"}])
        if self.interrupted:
            self.retry(self.interrupted, "Máy vừa khởi động lại nên video này bị dừng giữa chừng. Làm lại không?")
        threading.Thread(target=self.worker, daemon=True).start()
        threading.Thread(target=self.writer, daemon=True).start()
        self.youtube.start()
        self.tiktok.start()
        self.tiktok_ban.start()
        self.ban_hang.tach_lai()
        self.creatok.start()
        self.lich.start()
        self.tro_ly.start()
        self.facebook.start()
        self.kitchen.start()
        self.own.start()
        self.web.start()
        threading.Thread(target=self.resume_plans, daemon=True).start()
        threading.Thread(target=self.helper.watch, daemon=True).start()
        threading.Thread(target=self.sao_luu.loop, daemon=True).start()
        if not self.logo_told:
            self.say("Mới: từ giờ mọi video đều có logo của bạn chạy trong khung. Xem trước, đổi cỡ, đổi chỗ hoặc tắt bằng "
                     "lệnh /logo.")
            self.logo_told = True
            self.save()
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
    note = sao_luu.ap_dung(DATA, write_json)  # trước khi bot đọc dữ liệu
    bot = Bot()
    if note:
        bot.say(note)
    bot.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
