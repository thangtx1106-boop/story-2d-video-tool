"""Tải một video nền từ link người dùng dán vào app: file chia sẻ trên Google Drive, Dropbox, hoặc link thẳng tới file video.

Không tải từ YouTube, TikTok, Facebook... vì đó thường là video của người khác, và không tải hộ từ các kho cấm máy tự động.
VPS mở đúng địa chỉ người ta dán nên mọi chặng đều phải là máy ngoài internet: địa chỉ thật được kiểm lại sau khi nối, trước khi gửi yêu cầu.
"""
import html
import ipaddress
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, unquote, urlencode, urljoin, urlsplit, urlunsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool

OTHERS = ("youtube.com", "youtu.be", "youtube-nocookie.com", "googlevideo.com", "tiktok.com", "tiktokv.com", "tiktokcdn.com", "tiktokcdn-us.com", "douyin.com",
          "facebook.com", "fb.watch", "fb.com", "fbcdn.net", "instagram.com", "cdninstagram.com", "threads.net", "threads.com", "x.com", "twitter.com",
          "twimg.com", "vimeo.com", "vimeocdn.com", "dailymotion.com", "bilibili.com", "bilibili.tv", "kuaishou.com", "kwai.com", "capcut.com")
NO_BOTS = ("mixkit.co", "pixabay.com")   # điều khoản cấm tải bằng máy
STOCK = ("pexels.com", "coverr.co")
TRIES, HOPS, LIMIT = 6, 8, 3 * 3600      # số lần nối lại, số lần chuyển hướng, giây
SHARE = "bạn dùng link chia sẻ Google Drive, Dropbox hoặc link thẳng tới file video, hoặc bấm Thêm video để đưa file lên"


class LinkError(Exception):
    """Lỗi báo thẳng cho người dùng."""


def outside(ip: str) -> bool:
    """Địa chỉ trên internet, không phải mạng nội bộ hay chính máy này."""
    a = ipaddress.ip_address(ip.split("%")[0])
    a = getattr(a, "ipv4_mapped", None) or a
    return a.is_global and not a.is_multicast


class _Checked:
    def _new_conn(self):
        sock = super()._new_conn()
        if not outside(sock.getpeername()[0]):
            sock.close()
            raise LinkError("link này trỏ vào mạng nội bộ nên máy không mở")
        return sock


class _Http(_Checked, HTTPConnection):
    pass


class _Https(_Checked, HTTPSConnection):
    pass


class _HttpPool(HTTPConnectionPool):
    ConnectionCls = _Http


class _HttpsPool(HTTPSConnectionPool):
    ConnectionCls = _Https


class _Adapter(HTTPAdapter):
    def init_poolmanager(self, *a, **k):
        super().init_poolmanager(*a, **k)
        self.poolmanager.pool_classes_by_scheme = {"http": _HttpPool, "https": _HttpsPool}


def session() -> requests.Session:
    s = requests.Session()
    s.trust_env = False   # không đi qua proxy: proxy sẽ che mất địa chỉ thật
    s.headers.update({"User-Agent": "Mozilla/5.0 (compatible; story-video)", "Accept-Encoding": "identity"})
    for scheme in ("http://", "https://"):
        s.mount(scheme, _Adapter())
    return s


def of(host: str, sites) -> bool:
    return any(host == s or host.endswith("." + s) for s in sites)


def check(url: str, mang_xa_hoi: bool = False) -> str:
    """Địa chỉ được phép mở, nếu không thì LinkError nói rõ lý do. Dùng cho link người dùng dán và cả từng lần chuyển hướng.
    mang_xa_hoi: chỉ đọc trang (doc_link.py), không tải video, nên mở được cả TikTok."""
    try:
        u = urlsplit(url)
        host, port = (u.hostname or "").rstrip(".").lower(), u.port
    except ValueError:
        host = ""
    if not host or u.scheme not in ("http", "https") or u.username or u.password:
        raise LinkError("link này không đúng, bạn chép lại cả link nhé")
    if not mang_xa_hoi and of(host, OTHERS):
        raise LinkError("máy không tải video từ YouTube, TikTok, Facebook và các mạng xã hội, vì đó thường là video của người khác. "
                        "Nếu là video của bạn thì bấm Thêm video để đưa file gốc lên")
    if of(host, NO_BOTS) and host != "cdn.pixabay.com":   # máy chủ file của Pixabay: link từng video do API đưa (tim_video.py)
        raise LinkError("trang này không cho máy tải tự động. Bạn tìm ở ô Tìm video nền, hoặc tải video về điện thoại rồi bấm Thêm video nhé")
    try:
        inside = not outside(host)
    except ValueError:
        inside = host == "localhost" or host.isdecimal() or host.endswith((".local", ".localhost", ".internal"))
    if inside:
        raise LinkError("link này trỏ vào mạng nội bộ nên máy không mở")
    if "." not in host.strip("[]") and ":" not in host or port not in (None, 80, 443):
        raise LinkError("link này không đúng, bạn chép lại cả link nhé")
    return host


def direct(url: str) -> str:
    """Link chia sẻ thành link tải file. Báo ngay những link chắc chắn không dùng được."""
    url = url.strip()
    if not re.match(r"[a-z][a-z0-9+.-]*:", url, re.I):
        url = "https://" + url
    if re.search(r"\s", url):
        raise LinkError("bạn dán mỗi lần một link nhé")
    host, u = check(url), urlsplit(url)
    if host in ("drive.google.com", "docs.google.com", "drive.usercontent.google.com"):
        q = parse_qs(u.query)
        if "/folders/" in u.path:
            raise LinkError("đây là link thư mục, bạn mở đúng file video trong đó rồi chép link của file nhé")
        m = re.search(r"/file/(?:u/\d+/)?d/([\w-]{10,})", u.path)
        code = m[1] if m else q.get("id", [""])[0]
        if not re.fullmatch(r"[\w-]{10,}", code):
            raise LinkError("link Google Drive này không phải link của một file video")
        more = {"resourcekey": q["resourcekey"][0]} if q.get("resourcekey") else {}
        return "https://drive.usercontent.google.com/download?" + urlencode({"id": code, "export": "download", "confirm": "t", **more})
    if of(host, ("dropbox.com",)):
        if "/scl/fo/" in u.path or u.path.startswith("/sh/"):
            raise LinkError("đây là link thư mục, bạn mở đúng file video trong đó rồi chép link của file nhé")
        q = [(k, v) for k, v in parse_qsl(u.query) if k not in ("dl", "raw", "st", "e")]
        return urlunsplit((u.scheme, u.netloc, u.path, urlencode([*q, ("dl", "1")]), ""))
    return urlunsplit(u._replace(fragment=""))


def confirm(page: str) -> str:
    """File lớn trên Drive: trang báo "không quét được virus" có nút tải, lấy địa chỉ của nút đó."""
    form = re.search(r'<form[^>]*id="download-form"[^>]*action="([^"]+)".*?</form>', page, re.S)
    if not form:
        return ""
    fields = {}
    for tag in re.findall(r"<input[^>]*>", form[0]):
        at = dict(re.findall(r'(\w+)="([^"]*)"', tag))
        if at.get("type") == "hidden" and at.get("name"):
            fields[at["name"]] = html.unescape(at.get("value", ""))
    return html.unescape(form[1]).split("?")[0] + "?" + urlencode(fields)


def file_name(r) -> str:
    said = r.headers.get("Content-Disposition") or ""
    m = re.search(r"filename\*=(?:UTF-8|utf-8)''([^;]+)", said)
    name = unquote(m[1]) if m else ""
    if not name and (m := re.search(r'filename="?([^";]+)', said)):
        name = m[1]
        try:
            name = name.encode("latin-1").decode("utf-8")
        except UnicodeError:
            pass
    return re.sub(r"\.\w{2,4}$", "", name or unquote(urlsplit(r.url).path.rsplit("/", 1)[-1]))[:80]


def open_file(s, url: str, have: int):
    """Đi hết các lần chuyển hướng tới đúng file. have: đã có ngần này byte thì xin phần còn lại."""
    asked = False
    for _ in range(HOPS):
        host = check(url)
        r = s.get(url, stream=True, timeout=(20, 60), allow_redirects=False, headers={"Range": f"bytes={have}-"} if have else {})
        if r.is_redirect:
            url = urljoin(url, r.headers["Location"])
            r.close()
            if of(urlsplit(url).hostname or "", ("accounts.google.com",)):
                raise LinkError("file Drive này chưa được chia sẻ. Bạn chọn \"Bất kỳ ai có đường liên kết\" rồi thử lại nhé")
            continue
        if r.status_code == 416 and have:
            return r
        if r.status_code in (401, 403, 404, 410):
            r.close()
            raise LinkError("không mở được file này. Link đã hết hạn, đã xoá hoặc chưa chia sẻ công khai")
        if r.status_code >= 400:
            r.close()
            raise requests.HTTPError(f"mã {r.status_code}")
        if "html" in (r.headers.get("Content-Type") or "").lower():
            page = r.raw.read(300_000, decode_content=True).decode("utf-8", "replace")
            r.close()
            if host.endswith("google.com"):
                if not asked and (url2 := confirm(page)):
                    url, asked = url2, True
                    continue
                raise LinkError("Drive không cho tải file này. Bạn chọn \"Bất kỳ ai có đường liên kết\", nếu đã chọn rồi thì file đang quá lượt tải, mai thử lại nhé")
            if of(host, STOCK):
                raise LinkError("đây là trang xem video, không phải file. Bạn bấm nút tải trên trang đó về điện thoại rồi bấm Thêm video nhé")
            raise LinkError(f"link này mở ra một trang web, không phải file video. {SHARE[0].upper()}{SHARE[1:]}")
        return r
    raise LinkError("link này chuyển hướng quá nhiều lần")


def is_video(head: bytes) -> bool:
    """Nhìn mấy byte đầu của file. Danh sách phát (m3u8) và các file chữ bị loại vì có thể trỏ sang file khác."""
    return (head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip") or head[:4] in (b"\x1aE\xdf\xa3", b"\x00\x00\x01\xba")
            or head[:4] == b"RIFF" and head[8:12] == b"AVI " or head[:1] == b"\x47" and head[188:189] == b"\x47")


def download(link: str, out: Path, most: int, room, told, wanted=lambda: True) -> bool:
    """Tải vào file out, đứt giữa chừng thì nối tiếp. most: nặng nhất. room(byte): còn đủ chỗ trên ổ đĩa không.
    told(tên, đã tải, tổng) để báo tiến độ. wanted(): False thì bỏ dở. Trả về False nếu bị bỏ dở."""
    url, start, bad = direct(link), time.time(), 0
    too_big = LinkError(f"video này nặng quá {most // 1024 ** 3} GB")
    with session() as s:
        while True:
            have = out.stat().st_size if out.exists() else 0
            try:
                with open_file(s, url, have) as r:
                    if r.status_code == 416:   # đã đủ hoặc file bên kia đã đổi
                        whole = re.fullmatch(r"bytes \*/(\d+)", r.headers.get("Content-Range") or "")
                        if whole and int(whole[1]) == have:
                            return True
                        out.unlink()
                        raise requests.ConnectionError("tải lại từ đầu")
                    if r.status_code != 206:
                        have = 0
                    left = int(r.headers.get("Content-Length") or 0)
                    total = have + left if left else 0
                    if total > most:
                        raise too_big
                    if not room(left):
                        raise LinkError("ổ đĩa của VPS không đủ chỗ cho video này")
                    name, seen = file_name(r), 0.0
                    with open(out, "ab" if have else "wb") as f:
                        for part in r.iter_content(256 * 1024):
                            if not have and not is_video(part):
                                raise LinkError(f"link này không phải file video. {SHARE[0].upper()}{SHARE[1:]}")
                            f.write(part)
                            have += len(part)
                            bad = 0
                            if have > most:
                                raise too_big
                            if time.time() - seen > 1:
                                seen = time.time()
                                told(name, have, total)
                                if not wanted():
                                    return False
                                if seen - start > LIMIT:
                                    raise LinkError("trang này gửi file quá chậm nên máy đã dừng")
                                if not total and not room(0):
                                    raise LinkError("ổ đĩa của VPS không đủ chỗ cho video này")
                    if not have:
                        raise LinkError("file này trống")
                    if total and have < total:
                        raise requests.ConnectionError("thiếu dữ liệu")
                    told(name, have, total)
                    return True
            except requests.RequestException as e:
                bad += 1
                print("Tải video nền bị đứt:", type(e).__name__, flush=True)
                if bad >= TRIES:
                    raise LinkError("không tải được từ link này, bạn thử lại sau nhé") from None
                time.sleep(min(20, 2 * bad))
            if not wanted():
                return False
