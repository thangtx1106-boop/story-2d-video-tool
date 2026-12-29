"""Ghép tiêu đề và hashtag thành một dòng để dán vào ô tiêu đề YouTube (tối đa 100 ký tự, tính cả dấu cách)."""
import re
import unicodedata
from itertools import combinations

LIMIT = 100
TITLE_MAX = 75  # chừa chỗ cho hashtag
MAX_TAGS = 6
# Độ dài khác nhau để dễ ghép cho vừa khít
FILL_TAGS = ["#kechuyen", "#truyen", "#xuhuong", "#truyenhay", "#truyenngan", "#hoathinh2d", "#phimhoathinh",
             "#videokechuyen", "#chuyendoithuong"]
EPISODE = re.compile(r"[\s\-–:|,(]*\b(tập\s+\d+)\b\)?(\s*\(cuối\))?", re.I)


def clean(title: str) -> str:
    """Bỏ hashtag, emoji và dấu < > (YouTube không nhận); gộp dấu tiếng Việt để mỗi chữ chỉ tính một ký tự."""
    s = re.sub(r"#\w+|[<>]|[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f\u200d]", "", unicodedata.normalize("NFC", str(title)))
    return " ".join(s.split())


def fit(title: str, limit: int = TITLE_MAX) -> str:
    """Rút tiêu đề quá dài, ưu tiên dừng ở dấu câu, không cắt giữa chữ và luôn giữ số tập."""
    title = clean(title)
    if len(title) <= limit:
        return title
    ep = EPISODE.search(title)
    tail = f" - {ep[1]}{ep[2] or ''}" if ep else ""
    body = EPISODE.sub("", title) if ep else title
    room = limit - len(tail)
    if len(body) > room:
        stops = [m.end() for m in re.finditer(r"[.!?…](?=\s)|[,;:](?=\s)|\s[-–|](?=\s)", body[:room + 1])]
        if stops and stops[-1] >= room // 2:
            body = body[:stops[-1]].rstrip(" ,;:-–|")
        else:
            body = body[:room].rsplit(" ", 1)[0].rstrip(" ,;:-–|") + "…"
    return body + tail


def youtube_line(title: str, tags: list, fill=None) -> str:
    """Tiêu đề + hashtag, dài sát 100 ký tự nhất có thể và không bao giờ vượt. Hashtag đầu (sát nội dung nhất) được giữ."""
    title = fit(title)
    pool = []
    for i, t in enumerate(list(tags) + (FILL_TAGS if fill is None else fill)):
        t = unicodedata.normalize("NFC", str(t))
        if len(t) > 1 and t.lower() not in [x.lower() for _, x in pool]:
            pool.append((i, t))
    room = LIMIT - len(title)
    pool = [(i, t) for i, t in pool if len(t) + 1 <= room]
    if not pool:
        return title
    first, rest = pool[0], pool[1:]
    best = max(((first, *c) for n in range(MAX_TAGS) for c in combinations(rest, n)
                if sum(len(t) + 1 for _, t in (first, *c)) <= room),
               key=lambda c: (sum(len(t) + 1 for _, t in c), -sum(i for i, _ in c)))
    return " ".join([title, *(t for _, t in best)])
