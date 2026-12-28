"""Câu chào mở đầu truyện audio, vd "Chào các bạn, các bạn đang nghe truyện audio ở kênh Mèo Lười Kể Chuyện."

Câu này do chủ máy đặt ở mục Audio, không do AI viết. Nó không nằm trong kịch bản mà được thêm lúc dựng video, nên kịch bản
viết từ trước cũng có và làm lại video không bị chào hai lần. Lưu trong ASSETS/vien cạnh tên kênh (khung_vien.py).
"""
import json
import re
import unicodedata

import khung_vien
import logo

SPOT = "{kênh}"  # chỗ của tên kênh trong câu đã lưu, để đổi tên kênh thì câu chào đổi theo
DEFAULT = f"Chào các bạn, các bạn đang nghe truyện audio ở kênh {SPOT}."
TEXT_MAX = 200


def _saved(assets) -> dict:
    try:
        d = json.loads(khung_vien._file(assets, "chao.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def settings(assets) -> dict:
    """on: có chào không, text: câu sẽ đọc, đã điền tên kênh. Chưa có tên kênh thì đọc "kênh của mình"."""
    d = _saved(assets)
    text = str(d.get("text") or DEFAULT).replace(SPOT, khung_vien.name(assets) or "của mình")
    return {"on": d.get("on", True) is not False, "text": text, "max": TEXT_MAX}


def save(assets, on: bool, text=None):
    """text None: giữ câu cũ. Câu trống thì về câu mặc định."""
    d = {**_saved(assets), "on": bool(on)}
    if text is not None:
        s = " ".join(unicodedata.normalize("NFC", str(text)).split())[:TEXT_MAX].strip()
        if s and s[-1] not in ".!?…":
            s += "."
        spot = re.compile(rf"(?<=\bkênh ){re.escape(khung_vien.name(assets) or 'của mình')}(?!\w)", re.I)
        d["text"] = spot.sub(SPOT, s, count=1) if re.search(r"\w", s) else ""
    logo._write(khung_vien._file(assets, "chao.json"), json.dumps(d, ensure_ascii=False).encode())


def line(assets) -> str:
    """Câu sẽ đọc ở đầu truyện, rỗng nếu chủ máy tắt."""
    s = settings(assets)
    return s["text"] if s["on"] else ""


def add(story: dict, text: str) -> dict:
    """Thêm câu chào vào đầu truyện audio (kịch bản đã qua stick_story.normalize). Truyện tự chào sẵn rồi thì thôi."""
    text = " ".join((text or "").split())
    first = story["shots"][0]
    if not text or not story.get("audio") or re.match(r"(xin )?(kính )?chào (mừng )?(tất cả )?(các bạn|quý vị|mọi người)", first["text"], re.I):
        return story
    who = story["characters"][0]["name"]
    shot = {"text": text, "speaker": "narrator", "emotion": "normal", "cast": [who], "view": "wide", "poses": {who: "wave"},
            "place": first.get("place", "none"), "greeting": True}
    return {**story, "shots": [shot, *story["shots"]]}
