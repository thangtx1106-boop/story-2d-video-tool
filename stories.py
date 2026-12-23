"""Sổ truyện nhiều tập: mỗi truyện có cốt truyện, nhân vật, chi tiết phải nhớ và các tập đã làm, để tập sau nối đúng.

Lưu ở data/stories.json. Người dùng xem và sửa trong mục "Truyện" của giao diện web. Phần ghi nhớ do AI viết sau mỗi tập
(story_task.py, việc "remember"); chỗ người dùng tự sửa được giữ lại.
"""
import re
import secrets
import time
from collections import Counter

FIELDS = ("plot", "cast", "facts", "open")  # cốt truyện, nhân vật, chi tiết phải nhớ, chuyện đang bỏ lửng
FIELD_MAX = 4000
PAST_MAX = 20000   # lời các tập cũ do người dùng tự dán
NAME_MAX = 60


def episode(series) -> int:
    """Số tập đang viết; 0 nếu là video lẻ."""
    if series is None:
        return 0
    return series["past"][-1]["ep"] + 1 if series.get("past") else series.get("start") or 1


def label_number(text: str) -> int:
    """Số tập trong chữ người dùng ghi ("Tập 3"); 0 nếu không có."""
    m = re.search(r"\b(?:tập|phần)\s*(\d{1,3})\b", text or "", re.I)
    return int(m[1]) if m else 0


def base_name(title: str) -> str:
    return re.sub(r"\s*-\s*Tập \d+( \(cuối\))?$", "", title or "").strip()[:NAME_MAX] or "Truyện"


def script_text(script: dict) -> str:
    """Lời cả tập, ghi rõ ai nói."""
    return "\n".join(s["text"] if (s.get("speaker") or "narrator") == "narrator" else f"{s['speaker']} nói: {s['text']}"
                     for s in script["shots"])


def new(name: str, opts: dict, plot: str = "", topic: str = "") -> dict:
    now = time.time()
    return {"id": secrets.token_hex(4), "name": name.strip()[:NAME_MAX] or "Truyện", "created": now, "updated": now,
            "topic": topic[:6000], "plot": plot[:FIELD_MAX], "cast": "", "facts": "", "open": "", "characters": [],
            "episodes": [], "opts": {**opts, "chars": list(opts["chars"]), "series": True}, "voice": "", "style": "",
            "done": False}


def series(st: dict, last: bool = False, want: str = "") -> dict:
    """Những gì AI cần biết để viết tập kế tiếp. Tập ngay trước đưa nguyên lời, các tập cũ hơn đưa bản tóm tắt."""
    eps = st["episodes"]
    past = [{"ep": e["ep"], "recap": e.get("recap", ""), "places": e.get("places", []),
             "text": e["text"] if e is eps[-1] or not e.get("recap") else ""} for e in eps]
    return {"past": past, "name": st["name"], "characters": st["characters"], "voice": st["voice"], "style": st["style"],
            "memory": {k: st[k] for k in FIELDS}, "topic": st["topic"], "last": bool(last), "want": want, "start": st.get("start")}


def add_episode(st: dict, ep: int, script=None, text: str = "", last: bool = False) -> dict:
    """Ghi thêm một tập đã làm. Giữ lại phần ghi nhớ trước đó để làm lại tập này được."""
    e = {"ep": ep, "title": (script or {}).get("title", ""), "text": script_text(script) if script else text[:PAST_MAX],
         "before": {k: st[k] for k in ("cast", "facts", "open", "characters", "opts", "done", "voice", "style")}}
    if script:
        e["places"] = [p for p, _ in Counter(s["place"] for s in script["shots"] if s.get("place")).most_common(8)]
        e["characters"] = script["characters"]
        st["style"] = script.get("style") or ""
    st["episodes"].append(e)
    st["done"], st["updated"] = bool(last), time.time()
    return e


def drop_last(st: dict):
    """Quên tập mới nhất, trở về lúc chưa làm tập đó."""
    e = st["episodes"].pop()
    st.update(e.get("before") or {}, start=e["ep"])
    st["updated"] = time.time()


def learn(st: dict, e: dict, asked: dict, got: dict):
    """Ghi kết quả AI rút ra từ một tập. asked: phần ghi nhớ lúc hỏi; chỗ người dùng vừa sửa trong lúc chờ thì giữ."""
    e["recap"] = got["recap"]
    for k in FIELDS:
        if got.get(k) and st[k] == asked[k] and not (k == "plot" and st[k].strip()):  # cốt truyện đã có thì không đổi
            st[k] = got[k][:FIELD_MAX]
    chars = {c["name"].lower(): c for c in st["characters"]}
    for c in got.get("characters") or []:
        old = chars.get(c["name"].lower()) or {}
        chars[c["name"].lower()] = {**c, **{k: v for k, v in old.items() if v}}  # gặp lần đầu ra sao thì giữ vậy
    st["characters"] = list(chars.values())
    st["updated"] = time.time()
