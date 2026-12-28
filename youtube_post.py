"""Đăng video lên kênh YouTube của chủ máy qua YouTube Data API.

- Mã ứng dụng Google và quyền đăng chỉ nằm trên VPS (data/youtube.json, chỉ tài khoản chạy tool đọc được).
- Đăng nhập kiểu ứng dụng máy tính: Google chuyển về http://localhost nên trình duyệt báo không mở được trang; người dùng
  chép địa chỉ trang đó dán vào app. Nhờ vậy không cần tên miền, và địa chỉ app đổi cũng không ảnh hưởng.
- Đăng theo phiên (resumable upload), mã phiên được lưu lại: rớt mạng hay khởi động lại thì tải tiếp phần còn thiếu,
  không đăng trùng.
- Hẹn giờ dùng tính năng của YouTube (status.publishAt): video được tải lên ngay ở chế độ riêng tư, tới giờ YouTube tự mở
  công khai, kể cả khi VPS đang tắt. Quyền đã xin không sửa được video đã đăng, nên đổi giờ sau đó thì làm trong YouTube Studio.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import requests

from nen_nau_an import CREDIT
from youtube_title import youtube_line

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
OAUTH = os.environ.get("YT_OAUTH") or "https://oauth2.googleapis.com"
API = os.environ.get("YT_API") or "https://www.googleapis.com"
REDIRECT = "http://localhost"
UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
SCOPES = UPLOAD_SCOPE + " https://www.googleapis.com/auth/youtube.readonly"  # readonly: để hiện đúng tên kênh
SETUP_URL = "https://console.cloud.google.com/auth/overview/personal?clientType=desktop"
PRIVACY = {"public": "Công khai", "unlisted": "Ai có link mới xem", "private": "Chỉ mình tôi"}
CATEGORY = "24"  # Giải trí
CHUNK = 8 * 1024 * 1024  # phải là bội số của 256 KB
TRIES = 8
COVER_TRIES = 4
KEEP = 200  # số lần đăng được nhớ
VN = timezone(timedelta(hours=7))
LEAD = 30 * 60  # hẹn cách lúc này ít nhất chừng này, để YouTube kịp xử lý video
SOON = 10 * 60  # giờ chọn từ lúc tạo video mà làm xong còn ít hơn chừng này thì coi như lỡ giờ
MISSED = "tải lên thì đã lỡ giờ hẹn nên mình không đăng, bạn chọn giờ khác trong app, mục Video"
MAX_TIMES = 6   # số khung giờ mỗi ngày

REASONS = {
    "quotaExceeded": "hôm nay đã hết lượt đăng Google cho phép, mai bạn bấm đăng lại",
    "dailyLimitExceeded": "hôm nay đã hết lượt đăng Google cho phép, mai bạn bấm đăng lại",
    "rateLimitExceeded": "đăng quá nhanh, chờ ít phút rồi bấm đăng lại",
    "uploadLimitExceeded": "kênh đã đăng quá số video YouTube cho phép trong ngày, mai bạn bấm đăng lại",
    "youtubeSignupRequired": "tài khoản Google này chưa có kênh YouTube",
    "accessNotConfigured": "chưa bật YouTube Data API",
    "SERVICE_DISABLED": "chưa bật YouTube Data API",
    "insufficientPermissions": "thiếu quyền đăng video, bạn ngắt kết nối rồi kết nối lại và tích đủ các ô quyền",
}


class YouTubeError(Exception):
    """Lỗi báo thẳng cho người dùng."""


class SessionGone(Exception):
    """Phiên tải lên đã hết hạn, phải bắt đầu lại."""


def reason(r) -> str:
    """Lý do Google từ chối, bằng lời dễ hiểu. Không chứa mã bí mật nào."""
    try:
        err = r.json()["error"]
        if isinstance(err, str):
            return err
        for x in [*err.get("errors", []), *err.get("details", [])]:
            if x.get("reason") in REASONS:
                return REASONS[x["reason"]]
        return str(err.get("message") or r.status_code)[:200]
    except (ValueError, KeyError, TypeError, AttributeError):
        return f"mã lỗi {r.status_code}"


def when(at: float) -> str:
    return datetime.fromtimestamp(at, VN).strftime("%H:%M ngày %d/%m")


def next_slot(times: list, taken, now=None) -> int:
    """Khung giờ gần nhất (giờ Việt Nam) còn trống."""
    now, taken = now or time.time(), {int(t) // 60 for t in taken}
    day = datetime.fromtimestamp(now, VN).replace(hour=0, minute=0, second=0, microsecond=0)
    while True:
        for t in sorted(times):
            at = int(day.timestamp()) + int(t[:2]) * 3600 + int(t[3:]) * 60
            if at >= now + LEAD and at // 60 not in taken:
                return at
        day += timedelta(days=1)


def metadata(title: str, post: dict, privacy: str) -> dict:
    """Chỉ có tiêu đề kèm hashtag. post là nội dung đăng do story_task viết. Chủ kênh muốn giống video tự đăng tay nên để
    trống mô tả (trừ dòng ghi nguồn cảnh quay), thẻ và mục "Đối tượng người xem" (selfDeclaredMadeForKids)."""
    line = post.get("youtube") or youtube_line(title, [])
    credit = {"description": post["credit"]} if post.get("credit") else {}  # nguồn cảnh quay bắt ghi (nen_nau_an.CREDIT)
    return {"snippet": {**credit, "title": re.sub(r"[<>]", "", line)[:100],  # YouTube không nhận hai dấu này
                        "categoryId": CATEGORY, "defaultLanguage": "vi", "defaultAudioLanguage": "vi"},
            "status": {"privacyStatus": privacy}}


class YouTube:
    def __init__(self, bot, data: Path, videos: Path, read_json, write_json):
        self.b, self.videos, self.read, self.write = bot, videos, read_json, write_json
        self.file, self.posts_file = data / "youtube.json", data / "youtube_posts.json"
        old = read_json(self.file, {})
        if "schedule" not in old:  # bản đầu tự đăng ngay; chủ máy muốn tự chọn giờ cho từng video
            old.pop("auto", None)
        self.conf = {"auto": False, "privacy": "public", "schedule": False, "times": ["19:00"], **old}
        self.posts = read_json(self.posts_file, {})  # {mã video: {state: wait|up|done|error, ...}}
        self.cv = threading.Condition(threading.RLock())
        self.access, self.access_until = "", 0.0

    def save(self):
        with self.cv:
            self.write(self.file, self.conf)

    def save_posts(self):
        with self.cv:
            for k in sorted(self.posts, key=int)[:-KEEP]:
                if self.posts[k]["state"] in ("done", "error"):
                    del self.posts[k]
            self.write(self.posts_file, self.posts)

    @property
    def connected(self) -> bool:
        return bool(self.conf.get("refresh_token"))

    # --- kết nối kênh ----------------------------------------------------

    def set_client(self, cid: str, secret: str):
        m = re.search(r"\d+-[\w-]+\.apps\.googleusercontent\.com", cid)
        secret = secret.strip()
        if not m:
            raise YouTubeError("Client ID chưa đúng, nó có đuôi .apps.googleusercontent.com.")
        if not re.fullmatch(r"[\w-]{10,200}", secret):
            raise YouTubeError("Client secret chưa đúng, thường bắt đầu bằng GOCSPX-.")
        with self.cv:
            self.forget()
            self.conf.update(client_id=m.group(), client_secret=secret, state=secrets.token_urlsafe(24),
                             verifier=secrets.token_urlsafe(64))
            self.save()

    def forget(self):
        for k in ("client_id", "client_secret", "refresh_token", "channel", "state", "verifier"):
            self.conf.pop(k, None)
        self.access = ""
        for p in self.posts.values():  # phiên tải dở thuộc về kênh cũ
            p.pop("session", None)

    def login_url(self) -> str:
        c = self.conf
        if not c.get("client_id") or self.connected:
            return ""
        digest = hashlib.sha256(c["verifier"].encode()).digest()
        return AUTH_URL + "?" + urlencode({
            "client_id": c["client_id"], "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPES,
            "access_type": "offline", "prompt": "consent", "state": c["state"], "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode()})

    def api_url(self) -> str:
        """Trang bật YouTube Data API của đúng dự án: phần số đầu Client ID là số dự án."""
        return ("https://console.cloud.google.com/apis/library/youtube.googleapis.com?project="
                + self.conf.get("client_id", "").split("-")[0])

    @staticmethod
    def is_answer(text: str) -> bool:
        return bool(re.match(r"\s*(https?://)?localhost/?\?\S*\b(code|error)=", text))

    def finish(self, text: str) -> str:
        """Nhận địa chỉ trang localhost người dùng dán vào, đổi lấy quyền đăng. Trả về tên kênh."""
        with self.cv:
            c = dict(self.conf)
        if not c.get("client_id"):
            raise YouTubeError("Bạn lưu Client ID và Client secret trước nhé.")
        q = parse_qs(urlsplit(text.strip()).query)
        if q.get("error"):
            raise YouTubeError("Google báo bạn chưa cho phép. Bạn bấm Đăng nhập lại và chọn Cho phép nhé.")
        if not q.get("code"):
            raise YouTubeError("Địa chỉ chưa đúng. Bạn chép cả dòng bắt đầu bằng http://localhost nhé.")
        if q.get("state", [""])[0] != c.get("state"):
            raise YouTubeError("Địa chỉ này của lần đăng nhập cũ. Bạn bấm Đăng nhập lại rồi chép địa chỉ mới nhé.")
        r = self.call("post", f"{OAUTH}/token", data={
            "client_id": c["client_id"], "client_secret": c["client_secret"], "code": q["code"][0],
            "code_verifier": c["verifier"], "redirect_uri": REDIRECT, "grant_type": "authorization_code"})
        if r.status_code != 200:
            why = reason(r)
            raise YouTubeError({"invalid_grant": "Mã đăng nhập đã hết hạn hoặc dùng rồi. Bạn bấm Đăng nhập lại nhé.",
                                "invalid_client": "Client ID hoặc Client secret không đúng. Bạn nhập lại nhé."}
                               .get(why, f"Google từ chối: {why}"))
        got = r.json()
        if UPLOAD_SCOPE not in got.get("scope", "").split() or not got.get("refresh_token"):
            raise YouTubeError("Thiếu quyền đăng video. Bạn bấm Đăng nhập lại và tích đủ các ô quyền nhé.")
        channel = self.channel(got["access_token"])
        with self.cv:
            self.conf.update(refresh_token=got["refresh_token"], channel=channel)
            self.conf.pop("state", None)
            self.conf.pop("verifier", None)
            self.access, self.access_until = got["access_token"], time.time() + int(got.get("expires_in", 3600)) - 120
            self.save()
        return channel

    def renew_login(self):
        """Lần đăng nhập mới, mã cũ hết tác dụng."""
        with self.cv:
            if self.conf.get("client_id") and not self.connected:
                self.conf.update(state=secrets.token_urlsafe(24), verifier=secrets.token_urlsafe(64))
                self.save()

    def channel(self, token: str) -> str:
        r = self.call("get", f"{API}/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                      headers={"Authorization": f"Bearer {token}"})
        if r.status_code != 200:
            self.renew_login()  # mã vừa dán đã dùng rồi
            raise YouTubeError(f"Chưa đọc được kênh: {reason(r)}. Bạn xử lý xong rồi bấm Đăng nhập lại nhé.")
        items = r.json().get("items") or []
        if not items:
            self.renew_login()
            raise YouTubeError("Tài khoản Google này chưa có kênh YouTube. Bạn tạo kênh rồi bấm Đăng nhập lại nhé.")
        return items[0]["snippet"]["title"]

    def disconnect(self):
        token = self.conf.get("refresh_token")
        with self.cv:
            self.forget()
            self.save()
        if token:
            try:
                requests.post(f"{OAUTH}/revoke", data={"token": token}, timeout=20)
            except requests.RequestException:
                pass  # quyền đã xoá khỏi máy, phần còn lại gỡ được trong tài khoản Google

    def next_at(self, skip: str = "") -> int:
        """Giờ công khai của video đăng kế tiếp, 0 là công khai ngay. skip: video đang được xếp lại."""
        with self.cv:
            c = self.conf
            if not (c["auto"] and c["schedule"] and c["times"] and c["privacy"] == "public"):
                return 0
            return next_slot(c["times"], [p["at"] for k, p in self.posts.items()
                                          if p.get("at") and k != skip and (p["state"] != "error" or p.get("session"))])

    def set_opts(self, auto=None, privacy=None, schedule=None, times=None):
        with self.cv:
            if isinstance(auto, bool):
                self.conf["auto"] = auto
            if privacy in list(PRIVACY):
                self.conf["privacy"] = privacy
            if isinstance(times, list):
                good = {t for t in times if isinstance(t, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t)}
                if not good:
                    raise YouTubeError("Cần ít nhất một khung giờ.")
                if len(good) > MAX_TIMES:
                    raise YouTubeError(f"Mỗi ngày tối đa {MAX_TIMES} khung giờ.")
                self.conf["times"] = sorted(good)
            if isinstance(schedule, bool):
                self.conf["schedule"] = schedule
            self.save()

    @staticmethod
    def call(method: str, url: str, **kw):
        try:
            return requests.request(method, url, timeout=kw.pop("timeout", 30), **kw)
        except requests.RequestException as e:  # nội dung lỗi có thể chứa địa chỉ kèm mã
            raise YouTubeError(f"Không kết nối được Google ({type(e).__name__}). Bạn thử lại nhé.") from None

    def token(self) -> str:
        with self.cv:
            if self.access and time.time() < self.access_until:
                return self.access
            c = dict(self.conf)
        if not c.get("refresh_token"):
            raise YouTubeError("chưa kết nối kênh YouTube")
        r = requests.post(f"{OAUTH}/token", timeout=30, data={
            "client_id": c["client_id"], "client_secret": c["client_secret"], "refresh_token": c["refresh_token"],
            "grant_type": "refresh_token"})
        if r.status_code >= 500:
            raise requests.ConnectionError("Google tạm lỗi")
        if r.status_code != 200:
            why = reason(r)
            if why == "invalid_grant":  # người dùng gỡ quyền hoặc đổi mật khẩu
                with self.cv:
                    if self.conf.get("refresh_token") == c["refresh_token"]:
                        self.conf.pop("refresh_token")
                        self.renew_login()
                raise YouTubeError("quyền đăng đã hết hạn hoặc bị gỡ, bạn mở app, mục Video để đăng nhập lại")
            raise YouTubeError(f"Google từ chối: {why}")
        got = r.json()
        with self.cv:
            self.access, self.access_until = got["access_token"], time.time() + int(got.get("expires_in", 3600)) - 120
            return self.access

    # --- đăng video ------------------------------------------------------

    def status(self, vid: str) -> dict:
        """Cho giao diện: không kèm mã phiên."""
        p = self.posts.get(vid)
        return {k: p[k] for k in ("state", "percent", "url", "error", "privacy", "at", "cover", "cover_error") if p.get(k)} if p else {}

    @staticmethod
    def parse_time(text: str, lead: int = LEAD) -> int:
        """Giờ người dùng chọn trong app, luôn hiểu là giờ Việt Nam."""
        try:
            at = int(datetime.strptime(text[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=VN).timestamp())
        except ValueError:
            raise YouTubeError("Bạn chọn ngày và giờ trước nhé.") from None
        if at < time.time() + lead:
            raise YouTubeError(f"Giờ hẹn phải cách lúc này ít nhất {lead // 60} phút.")
        if at > time.time() + 365 * 86400:
            raise YouTubeError("Giờ hẹn xa quá, bạn chọn trong vòng một năm nhé.")
        return at

    def add(self, vid: str, info: dict, pick: str = "", planned: bool = False):
        """Xếp video vào hàng chờ đăng. Đã đăng hoặc đang đăng thì thôi.
        pick: rỗng là theo lựa chọn chung, "now" là không hẹn giờ, còn lại là giờ riêng của video này.
        planned: giờ chọn từ lúc tạo video, sát giờ vẫn nhận nhưng tải lên xong mà lỡ giờ thì báo chứ không đăng."""
        with self.cv:
            old = self.posts.get(vid, {})
            if old.get("state") in ("wait", "up", "done"):
                return
            if not self.connected:
                raise YouTubeError("Chưa kết nối kênh YouTube. Bạn mở app, vào mục Video để kết nối.")
            if not (self.videos / f"{vid}.mp4").exists():
                raise YouTubeError("Video này không còn trong máy.")
            title = info.get("title") or "Video"
            at = self.parse_time(pick, SOON if planned else LEAD) if pick not in ("", "now") else 0
            if not pick and old.get("strict") and old.get("at", 0) > time.time() + SOON:  # bấm Đăng lại: vẫn giữ giờ đã hẹn
                at, planned = old["at"], True
            if pick:  # chọn giờ khác lần trước: không tải tiếp phiên cũ
                old.pop("session", None)
            if old.get("session"):  # lần trước rớt giữa chừng: tải tiếp đúng video đó
                self.posts[vid] = {**old, "state": "wait"}
            else:
                privacy = "public" if at else self.conf["privacy"]
                slot = 0 if pick or at else self.next_at(vid)
                self.posts[vid] = {"state": "wait", "title": title, "privacy": privacy, "at": at or slot, "slot": bool(slot), "strict": planned,
                                   "meta": metadata(title, info.get("post") or {}, privacy)}
            self.posts[vid].pop("error", None)
            self.save_posts()
            self.cv.notify_all()

    def miss(self, vid: str, title: str, why: str):
        """Video hẹn giờ từ lúc tạo mà không hẹn được: ghi lý do lên thẻ video để chủ máy chọn giờ khác."""
        with self.cv:
            if self.posts.get(vid, {}).get("state") not in ("wait", "up", "done"):
                self.posts[vid] = {"state": "error", "title": title, "error": why}
                self.save_posts()

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            with self.cv:
                while not (vid := next((k for k, p in self.posts.items() if p["state"] in ("wait", "up")), None)):
                    self.cv.wait()
                p = self.posts[vid]
                p.update(state="up", percent=p.get("percent", 0))
                self.save_posts()
            try:
                got = self.upload(vid, p)
                st = got.get("status") or {}
                real = st.get("privacyStatus") or p["privacy"]
                if p.get("at") and real == "private" and st.get("publishAt"):
                    real = p["privacy"]  # riêng tư chỉ là tạm, tới giờ sẽ công khai
                elif real != "public" or p.get("at", 0) > time.time():
                    p.pop("at", None)    # YouTube không nhận giờ hẹn
                end = {"state": "done", "url": f"https://youtu.be/{got['id']}", "privacy": real}
            except YouTubeError as e:
                end = {"state": "error", "error": str(e)}
            except Exception as e:  # không in nội dung: địa chỉ phiên là mã bí mật
                print("Lỗi đăng YouTube:", type(e).__name__, flush=True)
                end = {"state": "error", "error": f"máy gặp lỗi {type(e).__name__}"}
            asked = p["privacy"]
            with self.cv:
                p.update(end)
                if end["state"] == "done":
                    for k in ("session", "meta", "percent"):
                        p.pop(k, None)
                self.save_posts()
            if end["state"] == "done" and self.cover_id(vid):
                try:
                    self.set_cover(vid)
                except YouTubeError:
                    pass  # lý do đã ghi trong bài đăng, tell() sẽ báo
            try:
                self.tell(vid, p, asked)
            except Exception as e:
                print("Lỗi báo kết quả đăng YouTube:", type(e).__name__, flush=True)

    def cover_id(self, vid: str) -> int:
        """Dấu nhận biết ảnh bìa hiện có của video, đổi khi vẽ lại; 0 là chưa có ảnh."""
        try:
            return (self.videos / f"{vid}.jpg").stat().st_mtime_ns // 1_000_000
        except OSError:
            return 0

    def set_cover(self, vid: str):
        """Gắn ảnh bìa cho video đã đăng. Quyền đăng video đã xin dùng được cho việc này."""
        p, mark = self.posts.get(vid) or {}, self.cover_id(vid)
        if p.get("state") != "done" or not mark:
            raise YouTubeError("Video chưa đăng xong hoặc chưa có ảnh bìa.")
        try:
            self.send_cover(p["url"].rsplit("/", 1)[1], (self.videos / f"{vid}.jpg").read_bytes())
            why = ""
        except YouTubeError as e:
            why = str(e)
        except Exception as e:
            print("Lỗi gắn ảnh bìa:", type(e).__name__, flush=True)
            why = f"mạng chập chờn ({type(e).__name__})"
        with self.cv:
            p.update({"cover_error": why} if why else {"cover": mark})
            if not why:
                p.pop("cover_error", None)
            self.save_posts()
        if why:
            raise YouTubeError(f"Chưa gắn được ảnh bìa: {why}.")

    def send_cover(self, yid: str, data: bytes):
        for n in range(COVER_TRIES):
            try:
                r = requests.post(f"{API}/upload/youtube/v3/thumbnails/set", params={"videoId": yid, "uploadType": "media"}, data=data,
                                  timeout=120, headers={"Authorization": f"Bearer {self.token()}", "Content-Type": "image/jpeg"})
                if r.status_code == 403 and reason(r) not in REASONS.values():
                    raise YouTubeError("YouTube chưa cho kênh này dùng ảnh bìa riêng, thường là vì kênh chưa xác minh số điện thoại. "
                                       "Bạn xác minh ở https://www.youtube.com/verify rồi vào app bấm Gắn ảnh bìa")
                if r.status_code == 429:
                    raise YouTubeError("YouTube báo hôm nay đổi ảnh bìa nhiều quá, mai bạn bấm Gắn ảnh bìa trong app")
                self.check(r)
                return
            except requests.RequestException:
                if n == COVER_TRIES - 1:
                    raise
                time.sleep(2 ** (n + 1))

    def tell(self, vid: str, p: dict, asked: str):
        cover = f"\n\nVideo chưa có ảnh bìa: {p['cover_error']}." if p.get("cover_error") else ""
        if p["state"] == "done" and p.get("at", 0) > time.time():
            studio = p["url"].replace("https://youtu.be/", "https://studio.youtube.com/video/") + "/edit"
            self.b.say(f"Đã tải lên YouTube và hẹn công khai lúc {when(p['at'])}: \"{p['title']}\"\n{p['url']}\n\n"
                       f"Muốn đổi giờ thì mở YouTube Studio: {studio}{cover}")
        elif p["state"] == "done":
            note = ("" if p["privacy"] == asked else
                    f"\nBạn chọn {PRIVACY[asked].lower()} nhưng YouTube để thành {PRIVACY.get(p['privacy'], p['privacy']).lower()}. "
                    "Bạn kiểm tra trong YouTube Studio nhé.")
            self.b.say(f"Đã đăng lên YouTube ({PRIVACY.get(p['privacy'], p['privacy']).lower()}): \"{p['title']}\"\n{p['url']}{note}{cover}")
        else:
            self.b.say(f"Chưa đăng được \"{p['title']}\" lên YouTube: {p['error']}.",
                       reply_markup={"inline_keyboard": [[{"text": "Đăng ngay" if p["error"] == MISSED else "Đăng lại", "callback_data": f"yt:{vid}"}]]})

    @staticmethod
    def check_missed(p: dict):
        if p.get("strict") and p["at"] < time.time() + 60:
            p.pop("session", None)
            raise YouTubeError(MISSED)

    def upload(self, vid: str, p: dict) -> dict:
        """Tải video lên, trả về video YouTube vừa tạo. Lỗi mạng và lỗi tạm thời của Google thì thử lại phần còn thiếu."""
        self.check_missed(p)
        try:
            fh = open(self.videos / f"{vid}.mp4", "rb")
        except OSError:
            raise YouTubeError("video không còn trong máy")
        with fh:
            size, fails = os.fstat(fh.fileno()).st_size, 0
            at = None if p.get("session") else 0  # None: phải hỏi Google đã nhận tới đâu
            while True:
                try:
                    if not p.get("session"):
                        self.open_session(vid, p, size)
                        at = 0
                    done, at2 = self.send(p["session"], fh, at, size)
                    if done:
                        return done
                    asked, sent = at is None, at is not None and at2 > at
                    at = at2
                    p["percent"] = int(at * 100 / size)
                    if sent:
                        fails = 0
                    if sent or asked:
                        continue
                    why = "YouTube không nhận thêm dữ liệu"
                except SessionGone:
                    p.pop("session", None)
                    why = "phiên tải lên hết hạn"
                except requests.RequestException as e:
                    at, why = None, f"mạng chập chờn ({type(e).__name__})"
                fails += 1
                if fails >= TRIES:
                    raise YouTubeError(f"{why}, đã thử {TRIES} lần")
                time.sleep(min(2 ** fails, 60))

    def body(self, vid: str, p: dict) -> dict:
        """Thông tin gửi YouTube, kèm giờ công khai nếu còn ở phía trước."""
        now = time.time()
        for part, k in (("status", "selfDeclaredMadeForKids"), ("snippet", "description"), ("snippet", "tags")):
            if k != "description" or p["meta"][part].get(k) != CREDIT:
                p["meta"][part].pop(k, None)  # video xếp hàng từ bản trước
        if p.get("slot") and p["at"] < now + 5 * 60:  # chờ lâu quá nên lỡ khung giờ: lấy khung kế tiếp
            with self.cv:
                p["at"] = self.next_at(vid)
        self.check_missed(p)
        if p.get("at", 0) <= now:
            p.pop("at", None)
            return p["meta"]
        iso = datetime.fromtimestamp(p["at"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {**p["meta"], "status": {**p["meta"]["status"], "privacyStatus": "private", "publishAt": iso}}

    def open_session(self, vid: str, p: dict, size: int):
        r = requests.post(f"{API}/upload/youtube/v3/videos", params={"uploadType": "resumable", "part": "snippet,status"},
                          json=self.body(vid, p), timeout=60, headers={
                              "Authorization": f"Bearer {self.token()}", "X-Upload-Content-Type": "video/mp4",
                              "X-Upload-Content-Length": str(size)})
        self.check(r)
        with self.cv:
            p["session"] = r.headers["Location"]
            self.save_posts()

    def check(self, r):
        if r.status_code < 400:
            return
        if r.status_code >= 500 or r.status_code == 429:
            raise requests.ConnectionError("Google tạm lỗi")
        if r.status_code == 401:
            self.access = ""  # lần thử sau xin mã mới
            raise requests.ConnectionError("mã truy cập hết hạn")
        raise YouTubeError(reason(r))

    def send(self, session: str, fh, at, size: int) -> tuple:
        """Gửi một đoạn, hoặc hỏi tiến độ nếu at là None. Trả về (video đã tạo hoặc None, số byte Google đã nhận)."""
        if at is None or at >= size:
            data, span = b"", f"bytes */{size}"
        else:
            fh.seek(at)
            data = fh.read(CHUNK)
            span = f"bytes {at}-{at + len(data) - 1}/{size}"
        r = requests.put(session, data=data, timeout=(20, 300), allow_redirects=False,
                         headers={"Authorization": f"Bearer {self.token()}", "Content-Range": span})
        if r.status_code in (200, 201):
            return r.json(), size
        if r.status_code == 308:
            m = re.fullmatch(r"bytes=0-(\d+)", r.headers.get("Range") or "")
            return None, int(m[1]) + 1 if m else 0
        if r.status_code in (404, 410):
            raise SessionGone()
        self.check(r)
        raise YouTubeError(f"mã lỗi {r.status_code}")
