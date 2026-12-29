"""Đăng video lên TikTok của chủ máy qua Buffer (buffer.com, gói miễn phí dùng được).

TikTok không duyệt công cụ chỉ đăng lên kênh của chính mình, nên bot không gọi thẳng TikTok được. Buffer là dịch vụ
đã được TikTok duyệt: bot tải video cho Buffer kèm mô tả, hashtag và giờ đăng, tới giờ Buffer đăng công khai, kể cả khi
VPS đang tắt.

- Khoá API Buffer chỉ nằm trên VPS (data/tiktok.json, chỉ tài khoản chạy tool đọc được).
- Có hai kết nối riêng: kênh truyện và kênh bán hàng (mục Bán hàng). Một khoá Buffer nối được nhiều kênh TikTok, nhưng một kênh
  không dùng được cho cả hai, để video bán hàng không bao giờ lên kênh truyện và ngược lại.
- Lệnh tạo bài không bao giờ tự gửi lại khi không rõ kết quả, để khỏi đăng trùng.
"""
import base64
import json
import os
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from youtube_post import MISSED, VN, next_slot, when
from youtube_title import FILL_TAGS

API = os.environ.get("BUFFER_API") or "https://api.buffer.com"
UPLOADS = os.environ.get("BUFFER_UPLOADS") or "https://uploads.buffer.com"
KEY_URL = "https://publish.buffer.com/settings/api"
CHANNELS_URL = "https://publish.buffer.com/settings/channels"
HOME = "https://publish.buffer.com"
CAPTION_MAX = 2200
MAX_SECONDS = 600           # Buffer chỉ nhận video TikTok tới 10 phút
ONE_SHOT = 90 * 1024 * 1024  # một lần gửi phải dưới 100 MB, lớn hơn thì chia đoạn
CHUNK = 32 * 1024 * 1024
TRIES = 6
LEAD = 10 * 60   # giờ hẹn cách lúc này ít nhất chừng này, để kịp tải video lên
SOON = 5 * 60    # giờ chọn từ lúc tạo video mà làm xong còn ít hơn chừng này thì coi như lỡ giờ
MAX_TIMES = 6
CHECKS = 9       # số lần hỏi kết quả sau giờ đăng, thưa dần (tổng khoảng 4 giờ)
KEEP = 200
UNSURE = ("mất kết nối đúng lúc gửi lệnh đăng nên không rõ Buffer đã nhận chưa. Bạn xem trong Buffer trước, "
          "chưa có video này thì hãy đăng lại")


class TikTokError(Exception):
    """Lỗi báo thẳng cho người dùng."""


class Busy(Exception):
    """Lỗi tạm thời, chờ rồi thử lại được."""


def caption_of(title: str, post: dict) -> str:
    """Mô tả kèm hashtag. Dài quá thì rút phần mô tả, giữ hashtag."""
    text = (post.get("caption") or f"{title}\n\n{' '.join(FILL_TAGS[:5])}").strip()
    if len(text) <= CAPTION_MAX:
        return text
    body, _, tags = text.rpartition("\n\n")
    if not body or len(tags) > 500:
        return text[:CAPTION_MAX]
    return body[:CAPTION_MAX - len(tags) - 3].rstrip() + "…\n\n" + tags


def seconds(f: Path) -> float:
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                    capture_output=True, text=True, timeout=30).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0  # không đo được thì để Buffer kiểm tra


class TikTok:
    def __init__(self, bot, data: Path, videos: Path, read_json, write_json, ten: str = "tiktok", cho: str = "mục Video", kia=None, auto: bool = False):
        """ten: tên file giữ kết nối. cho: chỗ trong app để kết nối. kia: kết nối còn lại, kênh của nó không được chọn ở đây."""
        self.ten, self.cho, self.kia, self.tim = ten, cho, kia, {}   # tim: {key, kenh} khi khoá có nhiều kênh, chờ người dùng chọn
        if kia:
            kia.kia = self
        self.b, self.videos, self.write = bot, videos, write_json
        self.file, self.posts_file = data / f"{ten}.json", data / f"{ten}_posts.json"
        self.conf = {"auto": auto, "times": [], "ai": False, **read_json(self.file, {})}
        self.posts = read_json(self.posts_file, {})  # {mã video: {state: wait|up|sched|done|error, ...}}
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

    @property
    def connected(self) -> bool:
        return bool(self.conf.get("key"))

    # --- gọi Buffer ------------------------------------------------------

    def ask(self, query: str, variables: dict | None = None, key: str = "") -> dict:
        """Gọi GraphQL của Buffer. Lỗi tạm thời ném Busy; lỗi trong requests có thể chứa địa chỉ nên không in ra."""
        try:
            r = requests.post(API, json={"query": query, "variables": variables or {}}, timeout=60,
                              headers={"Authorization": f"Bearer {key or self.conf.get('key', '')}"})
        except requests.RequestException as e:
            raise Busy(f"không kết nối được Buffer ({type(e).__name__})") from None
        self.check(r)
        try:
            got = r.json()
        except ValueError:
            raise Busy("Buffer trả lời không đọc được") from None
        if got.get("errors"):
            err = got["errors"][0]
            code = (err.get("extensions") or {}).get("code")
            if code == "UNAUTHORIZED":
                raise TikTokError("khoá Buffer không đúng hoặc đã bị xoá, bạn tạo khoá mới rồi kết nối lại")
            if code in ("UNEXPECTED", "RATE_LIMIT_EXCEEDED"):
                raise Busy("Buffer đang quá tải" if code == "UNEXPECTED" else "Buffer báo gọi quá nhiều lần")
            raise TikTokError(f"Buffer từ chối: {str(err.get('message'))[:200]}")
        return got["data"]

    @staticmethod
    def check(r):
        if r.status_code in (401, 403):
            raise TikTokError("khoá Buffer không đúng, đã bị xoá hoặc thiếu quyền, bạn tạo khoá mới rồi kết nối lại")
        if r.status_code == 429 or r.status_code >= 500:
            raise Busy(f"Buffer đang bận (mã {r.status_code})")
        if r.status_code == 413:
            raise TikTokError("video nặng quá mức Buffer nhận")
        if r.status_code >= 400:
            raise TikTokError(f"Buffer từ chối (mã {r.status_code})")

    # --- kết nối ---------------------------------------------------------

    def connect(self, key: str, channel: str = "") -> str:
        """Kiểm tra khoá và tìm kênh TikTok đã nối trong Buffer. Trả về tên kênh, rỗng nếu có nhiều kênh nên phải chọn.
        Khoá để trống thì dùng khoá vừa dán hoặc khoá của kết nối kia."""
        key = key.strip() or (channel and self.tim.get("key")) or (self.kia.conf.get("key", "") if self.kia else "")
        if not re.fullmatch(r"[\x21-\x7e]{10,500}", key):
            raise TikTokError("Khoá chưa đúng. Bạn chép lại cả khoá trong trang API của Buffer nhé.")
        try:
            found = [(o["id"], c) for o in self.ask("{account{organizations{id}}}", key=key)["account"]["organizations"]
                     for c in self.ask("{channels(input:{organizationId:%s}){id name service isDisconnected}}"
                                       % json.dumps(o["id"]), key=key)["channels"] if c["service"] == "tiktok"]
        except Busy as e:
            raise TikTokError(f"Chưa kết nối được: {e}. Bạn thử lại nhé.") from None
        if not found:
            raise TikTokError("Trong Buffer chưa có kênh TikTok. Bạn làm bước 1 rồi bấm Kết nối lại nhé.")
        cua_kia = self.kia.conf.get("channel") if self.kia else None
        con = [x for x in found if x[1]["id"] != cua_kia]
        if not con:
            raise TikTokError(f"Trong Buffer mới có kênh {found[0][1].get('name') or 'TikTok'}, kênh này đang dùng ở {self.kia.cho}. "
                              "Bạn nối thêm tài khoản TikTok khác vào Buffer rồi bấm lại nhé.")
        if channel:
            con = [x for x in con if x[1]["id"] == channel]
            if not con:
                raise TikTokError("Kênh này không còn trong Buffer, bạn tìm lại nhé.")
        elif len(con) > 1:
            with self.cv:
                self.tim = {"key": key, "kenh": [{"id": x[1]["id"], "name": x[1].get("name") or "TikTok"} for x in con]}
            return ""
        org, ch = con[0]
        if ch.get("isDisconnected"):
            raise TikTokError("Buffer báo kênh TikTok đã mất kết nối. Bạn vào trang kênh của Buffer nối lại nhé.")
        with self.cv:
            if self.kia and self.kia.conf.get("channel") == ch["id"]:
                raise TikTokError(f"Kênh này đang dùng ở {self.kia.cho}, bạn chọn kênh khác nhé.")
            self.tim = {}
            self.conf.update(key=key, org=org, channel=ch["id"], name=ch.get("name") or "TikTok")
            self.save()
        return self.conf["name"]

    def disconnect(self):
        with self.cv:
            for k in ("key", "org", "channel", "name"):
                self.conf.pop(k, None)
            for p in self.posts.values():
                if p["state"] == "sched":  # không còn khoá để hỏi kết quả
                    p.update(state="done", unsure=True)
            self.save()
            self.save_posts()

    def set_opts(self, auto=None, times=None, ai=None):
        with self.cv:
            if isinstance(auto, bool):
                self.conf["auto"] = auto
            if isinstance(ai, bool):
                self.conf["ai"] = ai
            if isinstance(times, list):
                good = {t for t in times if isinstance(t, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t)}
                if len(good) > MAX_TIMES:
                    raise TikTokError(f"Mỗi ngày tối đa {MAX_TIMES} khung giờ.")
                self.conf["times"] = sorted(good)
            self.save()

    def next_at(self, skip: str = "") -> int:
        """Khung giờ hằng ngày còn trống gần nhất, 0 là đăng ngay."""
        with self.cv:
            if not (self.conf["auto"] and self.conf["times"]):
                return 0
            return next_slot(self.conf["times"], [p["at"] for k, p in self.posts.items()
                                                  if p.get("at") and k != skip and p["state"] != "error"])

    # --- hàng chờ --------------------------------------------------------

    def status(self, vid: str) -> dict:
        p = self.posts.get(vid)
        return {k: p[k] for k in ("state", "url", "error", "at", "unsure") if p.get(k)} if p else {}

    @staticmethod
    def parse_time(text: str, lead: int = LEAD) -> int:
        """Giờ người dùng chọn trong app, luôn hiểu là giờ Việt Nam."""
        try:
            at = int(datetime.strptime(text[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=VN).timestamp())
        except ValueError:
            raise TikTokError("Bạn chọn ngày và giờ trước nhé.") from None
        if at < time.time() + lead:
            raise TikTokError(f"Giờ hẹn phải cách lúc này ít nhất {lead // 60} phút.")
        if at > time.time() + 365 * 86400:
            raise TikTokError("Giờ hẹn xa quá, bạn chọn trong vòng một năm nhé.")
        return at

    def add(self, vid: str, info: dict, pick: str = "", planned: bool = False):
        """Xếp video vào hàng chờ đăng. pick: rỗng là theo lựa chọn chung, "now" là đăng ngay, còn lại là giờ riêng.
        planned: giờ chọn từ lúc tạo video, sát giờ vẫn nhận nhưng tải lên xong mà lỡ giờ thì báo chứ không đăng."""
        with self.cv:
            if self.posts.get(vid, {}).get("state") in ("wait", "up", "sched", "done"):
                return
            if not self.connected:
                raise TikTokError(f"Chưa kết nối TikTok. Bạn mở app, vào {self.cho} để kết nối.")
            f = self.videos / f"{vid}.mp4"
            if not f.exists():
                raise TikTokError("Video này không còn trong máy.")
            at = self.parse_time(pick, SOON if planned else LEAD) if pick not in ("", "now") else 0
            if seconds(f) > MAX_SECONDS:
                raise TikTokError("Video dài hơn 10 phút nên Buffer không đăng lên TikTok được. Bạn tải video về rồi đăng tay nhé.")
            slot = 0 if pick else self.next_at(vid)
            title = info.get("title") or "Video"
            self.posts[vid] = {"state": "wait", "title": title, "at": at or slot, "slot": bool(slot), "strict": planned,
                               "text": caption_of(title, info.get("post") or {})}
            self.save_posts()
            self.cv.notify_all()

    def cancel(self, vid: str):
        """Bỏ lịch hẹn: xoá bài trong Buffer khi chưa tới giờ."""
        with self.cv:
            p = self.posts.get(vid) or {}
            if p.get("state") != "sched" or p.get("at", 0) <= time.time():
                raise TikTokError("Video này không còn chờ tới giờ đăng nữa.")
            try:
                got = self.ask("mutation{deletePost(input:{id:%s}){... on DeletePostSuccess{id} ... on MutationError{message}}}"
                               % json.dumps(p["post"]))["deletePost"]
            except Busy as e:
                raise TikTokError(f"Chưa bỏ hẹn được: {e}. Bạn thử lại nhé.") from None
            if not got.get("id"):
                raise TikTokError(f"Buffer chưa bỏ hẹn được: {str(got.get('message'))[:200]}")
            del self.posts[vid]
            self.save_posts()

    def miss(self, vid: str, title: str, why: str):
        """Video hẹn giờ từ lúc tạo mà không hẹn được: ghi lý do lên thẻ video để chủ máy chọn giờ khác."""
        with self.cv:
            if self.posts.get(vid, {}).get("state") not in ("wait", "up", "sched", "done"):
                self.posts[vid] = {"state": "error", "title": title, "error": why}
                self.save_posts()

    def start(self):
        with self.cv:
            for p in self.posts.values():
                if p["state"] == "up":  # máy khởi động lại giữa chừng
                    p.update({"state": "error", "error": UNSURE} if p.pop("sending", None) else {"state": "wait"})
            self.save_posts()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            with self.cv:
                vid = next((k for k, p in self.posts.items() if p["state"] == "wait"), None)
                if vid is None:
                    due = min(((p["check"], k) for k, p in self.posts.items() if p["state"] == "sched"), default=None)
                    if due is None or due[0] > time.time():
                        self.cv.wait(min(due[0] - time.time(), 3600) if due else None)
                        continue
                    vid = due[1]
                p = self.posts[vid]
                new = p["state"] == "wait"
                if new:
                    p["state"] = "up"
                    self.save_posts()
            try:
                end = self.send(vid, p) if new else self.result(p)
            except TikTokError as e:
                end = {"state": "error", "error": str(e)}
            except Exception as e:
                print("Lỗi đăng TikTok:", type(e).__name__, flush=True)
                end = {"state": "error", "error": UNSURE if p.get("sending") else f"máy gặp lỗi {type(e).__name__}"}
            with self.cv:
                if self.posts.get(vid) is not p or (not new and p["state"] != "sched"):
                    continue  # vừa bị bỏ hẹn hoặc ngắt kết nối trong lúc hỏi
                p.pop("sending", None)
                p.update(end)
                if p["state"] in ("done", "error"):
                    p.pop("text", None)
                self.save_posts()
            if new or p["state"] != "sched":
                try:
                    self.tell(vid, p)
                except Exception as e:
                    print("Lỗi báo kết quả đăng TikTok:", type(e).__name__, flush=True)

    def tell(self, vid: str, p: dict):
        t = f"\"{p['title']}\""
        if p["state"] == "sched" and p.get("at"):
            self.b.say(f"Đã hẹn đăng TikTok lúc {when(p['at'])}: {t}. Muốn đổi giờ thì mở app, mục Video, bấm Bỏ hẹn rồi chọn lại.")
        elif p["state"] == "done" and p.get("unsure"):
            self.b.say(f"Buffer chưa báo kết quả đăng TikTok của {t}. Bạn xem trong TikTok hoặc {HOME} nhé.")
        elif p["state"] == "done":
            self.b.say(f"Đã đăng lên TikTok: {t}" + (f"\n{p['url']}" if p.get("url") else ""))
        elif p["state"] == "error":
            self.b.say(f"Chưa đăng được {t} lên TikTok: {p['error']}.",
                       reply_markup={"inline_keyboard": [[{"text": "Đăng lại TikTok ngay", "callback_data": f"tk:{vid}"}]]})

    # --- đăng một video --------------------------------------------------

    @staticmethod
    def again(work):
        """Làm lại khi gặp lỗi tạm thời, chờ lâu dần."""
        for i in range(1, TRIES + 1):
            try:
                return work()
            except Busy as e:
                if i == TRIES:
                    raise TikTokError(f"{e}, đã thử {TRIES} lần") from None
                time.sleep(min(2 ** i, 60))

    def send(self, vid: str, p: dict) -> dict:
        asset = self.again(lambda: self.upload(self.videos / f"{vid}.mp4"))
        for i in range(12):
            if asset["status"] != "processing":
                break
            time.sleep(min(5 * 2 ** i, 60))
            got = self.again(lambda: self.ask("{assets(input:{organizationId:%s,ids:[%s]}){edges{node{id status}}}}" % (
                json.dumps(self.conf["org"]), json.dumps(asset["id"]))))["assets"]["edges"]
            asset = got[0]["node"] if got else {**asset, "status": "failed"}
        if asset["status"] != "ready":
            raise TikTokError("Buffer không xử lý được video này")
        with self.cv:
            if p["slot"] and p["at"] < time.time() + 60:  # tải lâu quá nên lỡ khung giờ: lấy khung kế tiếp
                p["at"] = self.next_at(vid)
            if p.get("strict") and p["at"] < time.time() + 60:
                raise TikTokError(MISSED)
            if p["at"] < time.time() + 60:
                p["at"] = 0  # đã tới giờ: đăng luôn
            p["sending"] = True
            self.save_posts()
        post = {"channelId": self.conf["channel"], "text": p["text"], "schedulingType": "automatic", "needsApproval": False,
                "mode": "customScheduled" if p["at"] else "shareNow", "assets": [{"video": {"id": asset["id"]}}],
                "metadata": {"tiktok": {"isAiGenerated": self.conf["ai"]}}}
        if p["at"]:
            post["dueAt"] = datetime.fromtimestamp(p["at"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        try:
            got = self.ask("mutation($input:CreatePostInput!){createPost(input:$input){... on PostActionSuccess{post{id}} "
                           "... on MutationError{message}}}", {"input": post})["createPost"]
        except Busy:
            raise TikTokError(UNSURE) from None
        if not got.get("post"):
            raise TikTokError(f"Buffer từ chối: {str(got.get('message'))[:200]}")
        return {"state": "sched", "post": got["post"]["id"], "check": (p["at"] or time.time()) + 30, "checks": 0}

    def result(self, p: dict) -> dict:
        """Sau giờ đăng: hỏi Buffer video đã lên chưa."""
        n = p["checks"] + 1
        try:
            got = self.ask("{post(input:{id:%s}){status dueAt externalLink error{message}}}" % json.dumps(p["post"]))["post"]
        except Busy:
            got = {"status": "sending"}
        if got["status"] == "sent":
            link = got.get("externalLink") or ""
            return {"state": "done", "url": link if link.startswith("https://") else ""}
        if got["status"] == "error":
            raise TikTokError(f"TikTok hoặc Buffer báo lỗi: {str((got.get('error') or {}).get('message'))[:200].rstrip('.')}")
        if got["status"] == "scheduled" and got.get("dueAt"):  # người dùng đổi giờ ngay trong Buffer
            due = int(datetime.fromisoformat(got["dueAt"].replace("Z", "+00:00")).timestamp())
            if due > time.time() + 60:
                return {"at": due, "check": due + 30, "checks": 0}
        if n >= CHECKS:
            return {"state": "done", "unsure": True}
        return {"checks": n, "check": time.time() + 30 * 2 ** n}

    def upload(self, f: Path) -> dict:
        """Tải video cho Buffer (giao thức tus), trả về {id, status}. Gửi lại từ đầu không gây trùng bài."""
        try:
            fh = open(f, "rb")
        except OSError:
            raise TikTokError("video không còn trong máy") from None
        b64 = lambda s: base64.b64encode(s.encode()).decode()  # noqa: E731
        with fh:
            size = os.fstat(fh.fileno()).st_size
            auth = {"Authorization": f"Bearer {self.conf.get('key', '')}", "Tus-Resumable": "1.0.0"}
            body = {"Content-Type": "application/offset+octet-stream"}
            head = {**auth, "Upload-Length": str(size),
                    "Upload-Metadata": f"filename {b64(f.name)},organizationId {b64(self.conf.get('org', ''))}"}
            try:
                if size <= ONE_SHOT:
                    r = requests.post(f"{UPLOADS}/uploads", data=fh, headers={**head, **body}, timeout=(20, 600))
                    self.check(r)
                else:
                    r = requests.post(f"{UPLOADS}/uploads", headers=head, timeout=60)
                    self.check(r)
                    url = requests.compat.urljoin(f"{UPLOADS}/uploads", r.headers["Location"])
                    if not url.startswith(UPLOADS + "/"):  # không gửi khoá đi nơi khác
                        raise TikTokError("Buffer trả về địa chỉ tải lên lạ")
                    at = 0
                    while at < size:
                        fh.seek(at)
                        r = requests.patch(url, data=fh.read(CHUNK), timeout=(20, 600),
                                           headers={**auth, **body, "Upload-Offset": str(at)})
                        self.check(r)
                        at = min(at + CHUNK, size)
                got = r.json()
                return {"id": got["id"], "status": got.get("status") or "ready"}
            except (requests.RequestException, ValueError, KeyError) as e:
                raise Busy(f"tải video cho Buffer bị lỗi ({type(e).__name__})") from None
