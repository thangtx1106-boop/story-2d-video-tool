"""Đăng video lên Trang Facebook của chủ máy qua Graph API của Meta.

- Chỉ đăng được lên Trang (Page), Meta không cho ứng dụng đăng lên trang cá nhân.
- Mã ứng dụng và mã Trang chỉ nằm trên VPS (data/facebook.json, chỉ tài khoản chạy tool đọc được).
- Người dùng dán mã đăng nhập ngắn hạn, bot đổi lấy mã Trang không ghi ngày hết hạn rồi bỏ mã đăng nhập đi.
- Tới 90 giây đăng dạng Reels (/video_reels), dài hơn đăng dạng video của Trang (/videos, gửi từng đoạn).
- Hẹn giờ là của Facebook: video được tải lên ngay, tới giờ Facebook tự đăng, kể cả khi VPS đang tắt.
- Rớt mạng hay khởi động lại thì tải tiếp đúng video đó; trước khi gửi lại lệnh đăng luôn hỏi Facebook đã đăng chưa.
"""
import json
import os
import re
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from youtube_post import MISSED
from youtube_title import FILL_TAGS

GRAPH = os.environ.get("FB_GRAPH") or "https://graph.facebook.com/v25.0"
APPS_URL = "https://developers.facebook.com/apps/"
EXPLORER_URL = "https://developers.facebook.com/tools/explorer/"
PRIVACY_URL = "https://github.com/thangtx1106-boop/story-2d-video-tool/blob/claude/project-thread-xqaawd/quyen-rieng-tu.md"
SCOPES = ("pages_show_list", "pages_read_engagement", "pages_manage_posts")
REEL_MAX = 90            # giây
CHUNK = 8 * 1024 * 1024  # đoạn lớn nhất gửi một lần cho /videos
TRIES = 8
KEEP = 200               # số lần đăng được nhớ
WAIT_READY = 20 * 60     # chờ Facebook xử lý video tối đa chừng này rồi mới báo
POLL = 10
LEAD = 20 * 60           # Facebook cần hẹn trước 10 phút, chừa thêm thời gian tải lên
SOON = 15 * 60           # giờ chọn từ lúc tạo video mà làm xong còn ít hơn chừng này thì coi như lỡ giờ
LATE = 11 * 60           # tải xong mà còn ít hơn chừng này thì Facebook không nhận giờ hẹn nữa
MAX_AHEAD = 28 * 86400   # Reels hẹn trước được khoảng 29 ngày
VN = timezone(timedelta(hours=7))


class FacebookError(Exception):
    """Lỗi báo thẳng cho người dùng."""


class Refused(FacebookError):
    """Facebook từ chối, kèm mã lỗi để xử lý riêng."""

    def __init__(self, err: dict, status: int):
        self.code, self.sub = err.get("code"), err.get("error_subcode")
        self.data = err.get("error_data") or {}
        if isinstance(self.data, str):
            try:
                self.data = json.loads(self.data)
            except ValueError:
                self.data = {}
        self.temporary = status >= 500 or bool(err.get("is_transient")) or self.code in (1, 2, 4)
        super().__init__(self.words(err, status))

    def words(self, err: dict, status: int) -> str:
        if self.code == 190:
            return "quyền đăng đã hết hạn hoặc bị gỡ (hay gặp sau khi đổi mật khẩu), bạn mở app, mục Video để kết nối lại"
        if self.code in (10, 200, 283):
            return "ứng dụng thiếu quyền đăng lên Trang, bạn kết nối lại và cho đủ 3 quyền"
        if self.code == 368:
            return "Facebook đang tạm chặn Trang này đăng bài, bạn mở Facebook xem thông báo"
        if self.code in (32, 613):
            return "đã hết lượt đăng Facebook cho phép (30 Reels trong 24 giờ), mai bạn bấm đăng lại"
        text = str(err.get("error_user_msg") or err.get("message") or f"mã lỗi {status}")
        return f"Facebook từ chối: {text[:200].rstrip('.')}"


def when(at: float) -> str:
    return datetime.fromtimestamp(at, VN).strftime("%H:%M ngày %d/%m")


def duration(path: Path) -> float:
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                    capture_output=True, text=True, timeout=60).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise FacebookError("không đọc được độ dài video") from None


def answer(r) -> dict:
    try:
        got = r.json()
    except ValueError:
        got = None
    if not isinstance(got, dict):
        got = {}
    if r.status_code >= 400 or got.get("error"):
        err = got.get("error")
        raise Refused(err if isinstance(err, dict) else {"message": err or (got.get("debug_info") or {}).get("message")},
                      r.status_code)
    return got


class Rest:
    """Phần còn lại của file, đọc tới đâu báo tiến độ tới đó."""

    def __init__(self, fh, at: int, size: int, seen):
        fh.seek(at)
        self.fh, self.left, self.size, self.seen = fh, size - at, size, seen

    def __len__(self):
        return self.left

    def __iter__(self):
        return iter(lambda: self.read(1 << 16), b"")

    def read(self, n: int = -1) -> bytes:
        data = self.fh.read(n)
        self.seen(int(self.fh.tell() * 100 / self.size))
        return data


class Facebook:
    def __init__(self, bot, data: Path, videos: Path, read_json, write_json):
        self.b, self.videos, self.write = bot, videos, write_json
        self.file, self.posts_file = data / "facebook.json", data / "facebook_posts.json"
        self.conf = read_json(self.file, {})         # app_id, app_secret, pages: [{id, name, token}], page: mã Trang đang chọn
        self.posts = read_json(self.posts_file, {})  # {mã video: {state: wait|up|check|done|error, ...}}
        self.cv = threading.Condition(threading.RLock())

    def save(self):
        with self.cv:
            self.write(self.file, self.conf)

    def save_posts(self):
        with self.cv:
            for k in sorted(self.posts, key=int)[:-KEEP]:
                if self.posts[k]["state"] in ("done", "error"):
                    del self.posts[k]
            self.write(self.posts_file, self.posts)

    def page(self, pid: str = "") -> dict:
        pid = pid or self.conf.get("page")
        return next((p for p in self.conf.get("pages", []) if p["id"] == pid), {})

    @property
    def connected(self) -> bool:
        return bool(self.page())

    # --- kết nối Trang ---------------------------------------------------

    @staticmethod
    def ask(path: str, **params) -> dict:
        """Hỏi Facebook lúc kết nối. Không để lộ địa chỉ trong lỗi vì địa chỉ có mã."""
        try:
            return answer(requests.get(f"{GRAPH}/{path}", params=params, timeout=30))
        except requests.RequestException as e:
            raise FacebookError(f"Không kết nối được Facebook ({type(e).__name__}). Bạn thử lại nhé.") from None

    def set_client(self, app_id: str, secret: str):
        app_id, secret = app_id.strip(), secret.strip()
        if not re.fullmatch(r"\d{10,20}", app_id):
            raise FacebookError("App ID chưa đúng, đó là một dãy số.")
        if not re.fullmatch(r"[0-9a-fA-F]{32}", secret):
            raise FacebookError("App secret chưa đúng, nó gồm 32 chữ và số. Bạn bấm Show rồi chép lại nhé.")
        try:
            self.ask("oauth/access_token", client_id=app_id, client_secret=secret, grant_type="client_credentials")
        except Refused:
            raise FacebookError("Facebook báo App ID và App secret không khớp. Bạn chép lại nhé.") from None
        with self.cv:
            self.conf = {"app_id": app_id, "app_secret": secret}
            self.save()

    def finish(self, token: str):
        """Đổi mã đăng nhập ngắn hạn lấy mã của các Trang."""
        c, token = dict(self.conf), re.sub(r"\s", "", token)
        if not c.get("app_id"):
            raise FacebookError("Bạn lưu App ID và App secret trước nhé.")
        if not re.fullmatch(r"\w{40,}", token):
            raise FacebookError("Mã chưa đúng. Bạn chép cả dòng trong ô Access Token, thường bắt đầu bằng EAA.")
        app = f"{c['app_id']}|{c['app_secret']}"
        try:
            info = self.ask("debug_token", input_token=token, access_token=app).get("data") or {}
        except Refused:
            info = {}
        if not info.get("is_valid") or str(info.get("app_id")) != c["app_id"]:
            raise FacebookError("Mã đã hết hạn hoặc thuộc ứng dụng khác. Bạn chọn đúng ứng dụng ở mục Meta App rồi lấy mã mới nhé.")
        if info.get("type") == "PAGE":
            raise FacebookError("Đây là mã của Trang. Ở mục User or Page, bạn chọn User Token rồi lấy lại mã nhé.")
        lack = [s for s in SCOPES if s not in info.get("scopes", [])]
        if lack:
            raise FacebookError(f"Mã còn thiếu quyền {', '.join(lack)}. Bạn thêm quyền rồi bấm Generate Access Token lại nhé.")
        try:
            long = self.ask("oauth/access_token", grant_type="fb_exchange_token", client_id=c["app_id"],
                            client_secret=c["app_secret"], fb_exchange_token=token)["access_token"]
            pages = self.ask("me/accounts", fields="id,name,access_token,tasks", limit=100, access_token=long).get("data", [])
            seen = {p["id"] for p in pages}
            # Trang thuộc Business có khi không hiện trong me/accounts dù đã được chọn
            for pid in {str(i) for g in info.get("granular_scopes", []) if g.get("scope") == "pages_manage_posts"
                        for i in g.get("target_ids", [])} - seen:
                try:
                    pages.append(self.ask(pid, fields="id,name,access_token", access_token=long))
                except Refused:
                    pass
            pages = [{"id": p["id"], "name": p.get("name") or p["id"], "token": p["access_token"]} for p in pages
                     if p.get("access_token") and ("tasks" not in p or "CREATE_CONTENT" in p["tasks"])]
            if not pages:
                raise FacebookError("Không thấy Trang nào bạn được quyền đăng bài. Khi Facebook hỏi, bạn nhớ tích chọn Trang nhé.")
            until = self.ask("debug_token", input_token=pages[0]["token"], access_token=app).get("data", {}).get("expires_at") or 0
        except Refused as e:
            raise FacebookError(f"Chưa kết nối được: {e}.") from None
        with self.cv:
            old = self.conf.get("page")
            self.conf.update(pages=pages, until=until, page=old if old in {p["id"] for p in pages} else pages[0]["id"])
            self.save()

    def choose(self, pid: str):
        with self.cv:
            if not self.page(pid):
                raise FacebookError("Không có Trang này.")
            self.conf["page"] = pid
            self.save()

    def disconnect(self):
        with self.cv:
            self.conf = {}
            self.save()

    # --- đăng video ------------------------------------------------------

    def status(self, vid: str) -> dict:
        p = self.posts.get(vid)
        return {k: p[k] for k in ("state", "percent", "url", "error", "at", "page_name") if p.get(k)} if p else {}

    @staticmethod
    def parse_time(text: str, lead: int = LEAD) -> int:
        """Giờ người dùng chọn trong app, luôn hiểu là giờ Việt Nam."""
        try:
            at = int(datetime.strptime(text[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=VN).timestamp())
        except ValueError:
            raise FacebookError("Bạn chọn ngày và giờ trước nhé.") from None
        if at < time.time() + lead:
            raise FacebookError(f"Giờ hẹn phải cách lúc này ít nhất {lead // 60} phút.")
        if at > time.time() + MAX_AHEAD:
            raise FacebookError(f"Facebook chỉ cho hẹn trước khoảng {MAX_AHEAD // 86400} ngày.")
        return at

    def add(self, vid: str, info: dict, pick: str = "now", planned: bool = False):
        """Xếp video vào hàng chờ đăng. pick: "now" là đăng ngay, còn lại là giờ hẹn.
        planned: giờ chọn từ lúc tạo video, sát giờ vẫn nhận nhưng tải lên xong mà lỡ giờ thì báo chứ không đăng."""
        with self.cv:
            old = self.posts.get(vid, {})
            if old.get("state") in ("wait", "up", "check", "done"):
                return
            page = self.page()
            if not page:
                raise FacebookError("Chưa kết nối Trang Facebook. Bạn mở app, vào mục Video để kết nối.")
            if not (self.videos / f"{vid}.mp4").exists():
                raise FacebookError("Video này không còn trong máy.")
            at = 0 if pick == "now" else self.parse_time(pick, SOON if planned else LEAD)
            title, post = info.get("title") or "Video", info.get("post") or {}
            new = {"state": "wait", "title": title, "page": page["id"], "page_name": page["name"], "at": at, "strict": planned,
                   "text": post.get("caption") or f"{title}\n\n{' '.join(FILL_TAGS[:5])}"}
            if old.get("page") == page["id"]:  # lần trước rớt giữa chừng: tiếp tục đúng video đó, không tạo bài thứ hai
                new.update({k: old[k] for k in ("kind", "video", "upload", "session", "sent", "asked", "offset", "end") if k in old})
            self.posts[vid] = new
            self.save_posts()
            self.cv.notify_all()

    def miss(self, vid: str, title: str, why: str):
        """Video hẹn giờ từ lúc tạo mà không hẹn được: ghi lý do lên thẻ video để chủ máy chọn giờ khác."""
        with self.cv:
            if self.posts.get(vid, {}).get("state") not in ("wait", "up", "check", "done"):
                self.posts[vid] = {"state": "error", "title": title, "error": why}
                self.save_posts()

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            with self.cv:
                while not (vid := next((k for k, p in self.posts.items() if p["state"] in ("wait", "up", "check")), None)):
                    self.cv.wait()
                p = self.posts[vid]
            try:
                self.upload(vid, p)
                end = {"state": "done"}
            except FacebookError as e:
                end = {"state": "error", "error": str(e)}
            except Exception as e:  # không in nội dung: có thể kèm mã bí mật
                print("Lỗi đăng Facebook:", type(e).__name__, flush=True)
                end = {"state": "error", "error": f"máy gặp lỗi {type(e).__name__}"}
            with self.cv:
                p.update(end)
                if end["state"] == "done":
                    for k in ("text", "upload", "session", "sent", "asked", "percent"):
                        p.pop(k, None)
                self.save_posts()
            try:
                self.tell(vid, p)
            except Exception as e:
                print("Lỗi báo kết quả đăng Facebook:", type(e).__name__, flush=True)

    def tell(self, vid: str, p: dict):
        if p["state"] == "error":
            self.b.say(f"Chưa đăng được \"{p['title']}\" lên Facebook: {p['error']}.",
                       reply_markup={"inline_keyboard": [[{"text": "Đăng lại ngay", "callback_data": f"fb:{vid}"}]]})
            return
        slow = "\nFacebook vẫn đang xử lý hình, lát nữa bạn mở link kiểm tra nhé." if p.get("slow") else ""
        if p.get("at"):
            self.b.say(f"Đã tải lên Facebook và hẹn đăng lúc {when(p['at'])} trên Trang {p['page_name']}: \"{p['title']}\"\n"
                       f"Muốn đổi giờ thì mở ứng dụng Meta Business Suite.{slow}")
        else:
            late = "\nTải lên xong thì đã sát giờ hẹn nên mình đăng luôn." if p.get("late") else ""
            self.b.say(f"Đã đăng lên Trang {p['page_name']}: \"{p['title']}\"\n{p['url']}{late}{slow}")

    def mark(self, p: dict, **fields):
        with self.cv:
            p.update(fields)
            self.save_posts()

    def token(self, p: dict) -> str:
        token = self.page(p["page"]).get("token")
        if not token:
            raise FacebookError("Trang này đã ngắt kết nối")
        return token

    def get(self, p: dict, fields: str) -> dict:
        return answer(requests.get(f"{GRAPH}/{p['video']}", params={"fields": fields, "access_token": self.token(p)}, timeout=30))

    def post(self, p: dict, edge: str, files=None, **data) -> dict:
        return answer(requests.post(f"{GRAPH}/{p['page']}/{edge}", data={**data, "access_token": self.token(p)}, files=files,
                                    timeout=(20, 300)))

    def upload(self, vid: str, p: dict):
        """Tải lên, ra lệnh đăng, chờ xử lý. Mỗi bước xong đều được ghi lại nên thử lại là làm tiếp."""
        path, fails = self.videos / f"{vid}.mp4", 0
        if not p.get("sent") and not path.exists():
            raise FacebookError("video không còn trong máy")
        if not p.get("kind"):
            self.mark(p, kind="reel" if 3 <= duration(path) <= REEL_MAX else "video")
        self.mark(p, state="check" if p.get("sent") else "up")
        while True:
            before = p.get("offset", 0)
            try:
                if not p.get("sent"):
                    with open(path, "rb") as fh:
                        (self.send_reel if p["kind"] == "reel" else self.send_video)(p, fh, os.fstat(fh.fileno()).st_size)
                    self.mark(p, sent=True, state="check", percent=100)
                self.publish(p)
                return self.ready(p)
            except requests.RequestException as e:
                why = f"mạng chập chờn ({type(e).__name__})"
            except Refused as e:
                if not e.temporary:
                    if not p.get("asked"):  # chưa ra lệnh đăng nên lần sau tải lại từ đầu cũng không bị trùng bài
                        self.forget_upload(p)
                    raise
                why = str(e)
            fails = 1 if p.get("offset", 0) > before else fails + 1
            if fails >= TRIES:
                raise FacebookError(f"{why}, đã thử {TRIES} lần")
            time.sleep(min(2 ** fails, 60))

    def send_reel(self, p: dict, fh, size: int):
        at = 0
        if p.get("upload"):  # làm tiếp: hỏi Facebook đã nhận tới đâu
            up = (self.get(p, "status").get("status") or {}).get("uploading_phase") or {}
            if up.get("status") == "complete":
                return
            at = int(up.get("bytes_transfered") or up.get("bytes_transferred") or 0)
            at = at if at < size else 0
        else:
            got = self.post(p, "video_reels", upload_phase="start")
            self.mark(p, video=str(got["video_id"]), upload=got["upload_url"])
        p["offset"] = at
        answer(requests.post(p["upload"], data=Rest(fh, at, size, lambda n: p.update(percent=n)), timeout=(20, 300), headers={
            "Authorization": f"OAuth {self.token(p)}", "offset": str(at), "file_size": str(size),
            "Content-Type": "application/octet-stream"}))

    def send_video(self, p: dict, fh, size: int):
        if not p.get("session"):
            got = self.post(p, "videos", upload_phase="start", file_size=size)
            self.mark(p, session=str(got["upload_session_id"]), video=str(got["video_id"]),
                      offset=int(got["start_offset"]), end=int(got["end_offset"]))
        while p["offset"] < p["end"]:
            fh.seek(p["offset"])
            data = fh.read(min(p["end"] - p["offset"], CHUNK))
            try:
                got = self.post(p, "videos", files={"video_file_chunk": ("video.mp4", data, "application/octet-stream")},
                                upload_phase="transfer", upload_session_id=p["session"], start_offset=p["offset"])
            except Refused as e:  # lần trước Facebook đã nhận mà câu trả lời bị rớt: nó báo chỗ cần gửi tiếp
                if "start_offset" not in e.data or int(e.data["start_offset"]) == p["offset"]:
                    raise
                got = {"end_offset": size, **e.data}
            self.mark(p, offset=int(got["start_offset"]), end=int(got["end_offset"]),
                      percent=int(int(got["start_offset"]) * 100 / size))

    def published(self, p: dict) -> bool:
        """Facebook đã nhận lệnh đăng của lần trước chưa."""
        got = self.get(p, "published,scheduled_publish_time,status")
        phase = ((got.get("status") or {}).get("publishing_phase") or {}).get("status")
        return bool(got.get("scheduled_publish_time")) or phase in ("complete", "in_progress") or (
            p["kind"] == "video" and got.get("published") is True and not p.get("at"))

    def publish(self, p: dict):
        if p.get("asked") == "ok" or p.get("asked") and self.published(p):
            return
        if p.get("at") and p["at"] < time.time() + LATE:  # tải lên quá lâu nên lỡ giờ hẹn
            if p.get("strict"):
                raise FacebookError(MISSED)
            self.mark(p, at=0, late=True)
        first = not p.get("asked")
        self.mark(p, asked="maybe")
        try:
            self.order(p)
        except Refused as e:
            if first and not e.temporary:  # chắc chắn chưa đăng
                p.pop("asked")
            raise
        self.mark(p, asked="ok")

    def order(self, p: dict):
        """Ra lệnh đăng, hoặc hẹn giờ đăng."""
        if p["kind"] == "reel":
            when_ = {"video_state": "SCHEDULED", "scheduled_publish_time": p["at"]} if p.get("at") else {"video_state": "PUBLISHED"}
            self.post(p, "video_reels", upload_phase="finish", video_id=p["video"], title=p["title"][:200],
                      description=p["text"], **when_)
        else:
            when_ = {"published": "false", "scheduled_publish_time": p["at"],
                     "unpublished_content_type": "SCHEDULED"} if p.get("at") else {"published": "true"}
            self.post(p, "videos", upload_phase="finish", upload_session_id=p["session"], title=p["title"][:200],
                      description=p["text"], **when_)

    def ready(self, p: dict):
        """Chờ Facebook xử lý xong hình, để báo đúng là đăng được hay hỏng. Lệnh đăng đã được nhận rồi,
        nên không hỏi được tình trạng thì cũng không báo là chưa đăng."""
        end, url, ok = time.time() + WAIT_READY, "", False
        while not ok and time.time() < end:
            try:
                got = self.get(p, "status,permalink_url")
            except Refused as e:
                if not e.temporary:
                    break
                got = {}
            except requests.RequestException:
                got = {}
            url, st = got.get("permalink_url") or url, got.get("status") or {}
            for phase in ("processing_phase", "publishing_phase"):
                part = st.get(phase) or {}
                if part.get("status") == "error" or part.get("error"):
                    self.forget_upload(p)
                    err = part.get("error") or (part.get("errors") or [{}])[0]
                    raise FacebookError(f"Facebook xử lý video bị lỗi: {str(err.get('message') or 'không rõ lý do')[:200].rstrip('.')}")
            state = st.get("video_status")
            if state in ("error", "upload_failed", "expired"):
                self.forget_upload(p)
                raise FacebookError("Facebook xử lý video bị lỗi")
            ok = state in ("ready", "published", "scheduled") or (st.get("processing_phase") or {}).get("status") == "complete"
            if not ok:
                time.sleep(POLL)
        url = url if url.startswith("https://") else "https://www.facebook.com" + (
            url or (f"/reel/{p['video']}" if p["kind"] == "reel" else f"/watch/?v={p['video']}"))
        self.mark(p, url=url, slow=not ok)

    def forget_upload(self, p: dict):
        """Video này Facebook không dùng được: bấm đăng lại thì tải lên từ đầu."""
        with self.cv:
            for k in ("video", "upload", "session", "sent", "asked", "offset", "end"):
                p.pop(k, None)
