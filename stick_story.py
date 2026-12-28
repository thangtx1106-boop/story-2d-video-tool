"""Video người que: kịch bản, dựng hình, trộn tiếng. Hai kiểu: b1 (nét vẽ tay) và b4 (hồi hộp).

Kịch bản là JSON giống kịch bản thường (title, characters, shots...) nhưng có thêm "style", và mỗi câu chọn sẵn nơi chốn,
tư thế, đồ vật trong stick_scenes.py nên không phải vẽ ảnh. Chỉ khi truyện cần thứ chưa có ("draw") mới vẽ một ảnh bằng AI,
vẽ rồi lưu lại dùng cho video sau.
"""
import io
import json
import os
import random
import re
import subprocess
import tempfile
import time
import wave
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import app
import audio_story
import khung_vien
import loi_chao
import nen_nau_an

STYLES = {"b1": "nét vẽ tay tối giản trên giấy trắng, hợp chuyện công sở, đời thường, hài",
          "b4": "hồi hộp, nền đêm, hợp truyện bí ẩn, rùng rợn, sinh tồn, đếm ngược"}
SFX = {"knock": "gõ cửa", "ring": "chuông điện thoại", "message": "tin nhắn đến", "doorbell": "chuông cửa", "bang": "rầm",
       "slam": "sập cửa", "shatter": "vỡ", "thunder": "sấm", "rain": "mưa", "money": "tiền về", "steps": "bước chân",
       "scream": "tiếng hét", "slap": "tát", "heartbeat": "tim đập", "tick": "đồng hồ tích tắc", "boom": "tiếng trầm rợn người",
       "whoosh": "vút"}
HAIRS = ("tuft", "short", "spiky", "curly", "bun", "ponytail", "long", "boss", "bald")
EXTRAS = ("glasses", "tie", "mustache", "beard", "hat", "helmet", "scarf")
ACCENTS = {"red": 0xFFE0402F, "blue": 0xFF3E7FD0, "green": 0xFF3FA76A, "yellow": 0xFFF3B544, "purple": 0xFF8B5FC7, "orange": 0xFFF08A3C}
MAX_DRAWS = {"ngan": 2, "vua": 3, "dai": 5}  # số ảnh AI tối đa mỗi video
MAX_DRAWS_LONG = 12
TEXT_MAX_AUDIO = 420  # truyện audio: mỗi khung hình đi với một hai câu kể dài
LONG_PARTS = {"10": 6, "15": 8, "20": 11}  # câu ngắn hơn kiểu cũ (khoảng 3 giây) nên cần nhiều phần hơn cho đủ phút


def _menu(d: dict, k: int) -> str:
    return "; ".join(f"{n} ({v[k]})" for n, v in d.items())


def prompt(style: str) -> str:
    """Câu lệnh cho AI viết. style: b1, b4 hoặc que (AI tự chọn)."""
    from stick_scenes import ITEMS, MOODS, PLACES, POSES

    pick = ('"style": "b1 | b4", ' if style == "que" else "")
    how = ("Chọn style hợp truyện nhất: " + "; ".join(f"{k} = {v}" for k, v in STYLES.items()) + "."
           if style == "que" else f"Phong cách: {STYLES[style]}.")
    return f"""Bạn là biên kịch kiêm đạo diễn phân cảnh cho video người que kể chuyện TikTok tiếng Việt. Mỗi câu kể ngắn (khoảng 2 giây) đi kèm MỘT khung hình riêng, cắt nhanh liên tục, hình phải diễn đúng điều câu đó nói.
{how}
Chỉ trả về MỘT object JSON hợp lệ, không thêm chữ nào khác:
{{
  "title": "tiêu đề ngắn, gây tò mò", {pick}
  "genre": "hien_dai | co_trang | kinh_di",
  "characters": [
    {{"name": "tên", "gender": "male | female", "age": 25, "hair": "{' | '.join(HAIRS)}", "extra": "{' | '.join(EXTRAS)} hoặc chuỗi rỗng", "color": "{' | '.join(ACCENTS)}"}}
  ],
  "shots": [
    {{
      "text": "một câu kể hoặc câu thoại NGẮN, 5-14 chữ, đọc thành tiếng và hiện làm phụ đề",
      "speaker": "narrator hoặc đúng tên nhân vật nếu là câu nhân vật nói",
      "emotion": "{' | '.join(MOODS)}",
      "highlight": "MỘT từ nằm trong text: đúng lúc đọc tới từ này thì nhân vật phản ứng, đồ vật hiện ra, tiếng động vang lên",
      "cast": ["tên nhân vật có mặt trong khung, tối đa 3, nhân vật chính của câu đứng đầu"],
      "view": "wide | close | item",
      "place": "một mã trong danh sách NƠI CHỐN",
      "poses": {{"tên nhân vật": "một mã trong danh sách TƯ THẾ"}},
      "item": "một mã trong danh sách ĐỒ VẬT, hoặc chuỗi rỗng",
      "item_text": "chữ tiếng Việt ngắn hiện trên đồ vật, tối đa 6 từ, hoặc chuỗi rỗng",
      "title": "chữ lớn trên đầu khung, 1-5 từ, hoặc chuỗi rỗng",
      "sound": "một mã trong danh sách TIẾNG ĐỘNG, hoặc chuỗi rỗng",
      "draw": ""
    }}
  ]
}}
NƠI CHỐN: {_menu(PLACES, 1)}
TƯ THẾ: {_menu(POSES, 1)}
ĐỒ VẬT: {_menu(ITEMS, 1)}
TIẾNG ĐỘNG: {"; ".join(f"{k} ({v})" for k, v in SFX.items())}
Quy tắc:
- {app.STORY_SIZE_LINE}. Giọng kể cuốn, chi tiết đời thường cụ thể (giờ giấc, con số, đồ vật), có cao trào và twist ở cuối, câu cuối kêu gọi theo dõi.
- 1 đến 4 nhân vật, mỗi người một kiểu tóc khác nhau để dễ phân biệt. Sếp hoặc người lớn tuổi hợp với boss, tie, mustache, beard.
- Câu có speaker là nhân vật thì text chỉ gồm đúng lời người đó nói, không ghi tên, không có "nói:", không dấu nháy. Câu tả hay thuật lại thì speaker là narrator.
- Tư thế phải đúng hành động trong câu và đổi liên tục, không để hai câu liền nhau vừa cùng tư thế vừa cùng khung nhìn. Đổi nơi chốn mỗi khi truyện cho phép. "walk" là đi vào khung, "leave" là bỏ đi. "creepy" chỉ dùng cho ma, kẻ giả mạo, lúc lộ mặt thật.
- view: "wide" thấy cả người và nơi chốn (khoảng một nửa số khung); "close" cận mặt khi nói câu quan trọng hoặc phản ứng mạnh; "item" chỉ có đồ vật cận cảnh (tối đa 1/4 số khung), cast để rỗng.
- item cũng dùng được với wide: đồ vật hiện nhỏ cạnh nhân vật như đang nhắc tới nó. Chỉ thêm khi câu có nhắc.
- title: chỉ khoảng 1/5 số khung, lúc có con số, mốc giờ hoặc ý quan trọng; không chép lại cả câu. Khung đầu tiên bắt buộc có title gây sốc.
- emotion đúng nét mặt nhân vật: happy vui, tired mệt, smug đắc ý, shock giật mình, scared sợ hãi.
- "draw": chỉ khi câu cần một thứ RẤT quan trọng mà cả ba danh sách trên không có (mỗi lần tốn tiền), ghi MỘT câu tiếng Anh tả thứ đó, không có chữ trong tranh, và để view là "item". Bình thường để chuỗi rỗng, cả truyện không quá 2 lần.
- Không emoji."""


LONG_NOTE = ("Đây là video người que: \"place\" luôn lấy MÃ trong danh sách NƠI CHỐN, không chép câu tiếng Anh trong dàn ý. "
             "Không dùng các trường image, reuse, same_as, kind. Trong dàn ý, mỗi nhân vật ghi thêm "
             f"hair ({', '.join(HAIRS)}), extra ({', '.join(EXTRAS)} hoặc để trống), color ({', '.join(ACCENTS)}); "
             "và ghi thêm style: b1 (chuyện đời thường, hài) hoặc b4 (bí ẩn, rùng rợn, sinh tồn).")


# ---------------------------------------------------------------------------
# Chuẩn hoá
# ---------------------------------------------------------------------------

def _code(v, table, alias=None, default=""):
    v = re.sub(r"[^a-z0-9_]", "", str(v or "").strip().lower().split("(")[0])
    v = (alias or {}).get(v, v)
    return v if v in table else default


def _place(v) -> str:
    from stick_scenes import PLACE_WORDS, PLACES

    got = _code(v, PLACES)
    if got:
        return got
    low = str(v or "").lower()
    return next((p for p, words in PLACE_WORDS.items() if any(re.search(rf"\b{w}", low) for w in words)), "none")


def pick_style(data: dict, want: str) -> str:
    """b1, b4 thì giữ nguyên; que thì theo AI chọn, AI quên ghi thì theo thể loại."""
    for v in (want, data.get("style")):
        if v in STYLES:
            return v
    return "b4" if str(data.get("genre") or "").strip().lower() == "kinh_di" else "b1"


def normalize(data, want: str = "que") -> dict:
    """JSON của AI (hoặc đã lưu) -> kịch bản sạch, dạng để lưu. Chạy lại nhiều lần vẫn ra như cũ."""
    from stick_scenes import ITEMS, MOODS, POSE_ALIAS, POSES

    if isinstance(data, list):
        data = {"shots": data}
    raw = [c for c in data.get("characters") or [] if isinstance(c, dict)]
    chars, used = [], set()
    for i, c in enumerate(app.normalize_characters(data)):
        src = raw[i] if i < len(raw) else {}
        pool = [h for h in (("tuft", "short", "spiky", "curly") if c["gender"] != "female" else ("long", "bun", "ponytail", "curly"))
                if h not in used] or ["short"]
        hair = _code(src.get("hair"), HAIRS) or pool[0]
        used.add(hair)
        chars.append({"name": c["name"], "gender": c["gender"], "age": c["age"], "hair": hair, "extra": _code(src.get("extra"), EXTRAS),
                      "color": _code(src.get("color"), ACCENTS) or list(ACCENTS)[app._h(c["name"]) % len(ACCENTS)]})
    shots = []
    for s in data.get("shots") or []:
        if not isinstance(s, dict):
            continue
        text = re.sub(r"\s+", " ", str(s.get("text") or "")).strip()[:TEXT_MAX_AUDIO if data.get("audio") else 220]
        if not text:
            continue
        mood = _code(s.get("emotion"), MOODS, default="normal")
        if mood == "normal":  # AI hay để normal cho câu mệt mỏi, hoảng sợ
            mood = next((m for m, ws in app.EMO_WORDS.items() if any(w in f" {text.lower()} " for w in ws)), mood)
        sc = {"speaker": s.get("speaker"), "cast": s.get("cast") or []}
        app.normalize_cast(sc, chars)
        if sc["speaker"] != "narrator":  # "Minh: 'Dạ em hiểu'" -> chỉ giữ lời nói, vì đọc bằng giọng của Minh
            said = (re.fullmatch(r"[^:'\"“”]{1,30}:\s*['\"“](.{4,})['\"”]\.?", text)
                    or re.fullmatch(rf"(?i:giọng )?(?i:{re.escape(sc['speaker'])}|Anh ta|Cô ta|Bà ta|Ông ta|Hắn|Cô ấy|Anh ấy)\b[^:]{{0,25}}:\s*(.{{4,}})", text))
            text = said[1] if said else text
        cast = sc["cast"] if (s.get("cast") or sc["speaker"] != "narrator") else []
        poses = s.get("poses") if isinstance(s.get("poses"), dict) else {}
        poses = {str(k).strip().lower(): v for k, v in poses.items()}
        view = _code(s.get("view"), ("wide", "close", "item"), default="wide")
        item, draw = _code(s.get("item"), ITEMS), str(s.get("draw") or "").strip()[:300]
        if view == "item" and not item and not draw:
            view = "wide"
        if view != "item" and not cast:
            if item or draw:
                view = "item"
            else:
                cast = [chars[0]["name"]]
        if view == "item":
            cast = []
        elif item and s.get("title") and view == "close":
            view = "wide"  # cận mặt thì không đủ chỗ cho cả chữ lớn lẫn đồ vật
        if view != "item" and (item == "eyes" or item == "door" and not s.get("item_text")):
            item = ""  # cánh cửa trơn, đôi mắt trong bóng tối bay cạnh người trông lạc lõng
        out = {"text": text, "speaker": sc["speaker"], "emotion": mood, "highlight": str(s.get("highlight") or "").strip()[:30],
               "cast": cast, "view": view, "place": _place(s.get("place")),
               "poses": {n: _code(poses.get(n.lower()), POSES, POSE_ALIAS, "stand") for n in cast},
               "item": item, "item_text": str(s.get("item_text") or "").strip()[:60], "title": str(s.get("title") or "").strip()[:40],
               "sign": str(s.get("sign") or "").strip()[:14], "sound": _code(s.get("sound"), SFX), "draw": draw if view == "item" else "", "chapter": str(s.get("chapter") or "").strip()[:60]}
        shots.append({k: v for k, v in out.items() if v not in ("", [], {})})
    if not shots:
        raise ValueError("Kịch bản rỗng: AI không trả về khung hình nào.")
    long = len(app.chapter_starts(shots)) > 1
    shots = shots[:app.AUDIO_MAX_SHOTS if data.get("audio") else app.LONG_MAX_SHOTS if long else app.STORY_MAX_SHOTS]
    seen = []
    for sc in shots:  # chặn AI đòi vẽ quá nhiều
        if sc.get("draw") and sc["draw"] not in seen:
            if len(seen) >= (MAX_DRAWS_LONG if long else MAX_DRAWS["dai"]):
                del sc["draw"]
                sc.setdefault("item", "question")
                continue
            seen.append(sc["draw"])
    genre = str(data.get("genre") or "").strip().lower()
    return {"title": str(data.get("title") or "").strip() or shots[0]["text"][:60], "style": pick_style(data, want),
            "genre": genre if genre in app.GENRES else "", "characters": chars, "shots": shots, **({"audio": True} if data.get("audio") else {})}


def limit_draws(story: dict, length: str) -> dict:
    """Video ngắn thì ít ảnh AI hơn."""
    left = MAX_DRAWS.get(length, MAX_DRAWS_LONG)
    seen = set()
    for sc in story["shots"]:
        d = sc.get("draw")
        if d and d not in seen:
            if len(seen) >= left:
                del sc["draw"]
                sc.setdefault("item", "question")
            else:
                seen.add(d)
    return story


def generate(topic: str, setting: str, style: str, length: str, hint: str, key: str, base_url: str, model: str) -> dict:
    system = prompt(style)
    if length in audio_story.PARTS:
        return limit_draws(audio_story.generate(topic, setting, style, length, hint, key, base_url, model), length)
    if length in LONG_PARTS:
        story = normalize(app.generate_long_story(topic, setting, key, base_url, model, hint + "\n" + LONG_NOTE, length,
                                                  prompt=system, clean=lambda d: normalize(d, style), parts=LONG_PARTS[length]), style)
    else:
        system = system.replace(app.STORY_SIZE_LINE, app.STORY_LENGTHS.get(length, app.STORY_SIZE_LINE))
        story = normalize(app.llm_json(system, f"Bối cảnh: {setting}.\nChủ đề / nội dung: {topic}\n{hint}\nViết JSON theo đúng cấu trúc.", key, base_url, model), style)
    return limit_draws(story, length)


# ---------------------------------------------------------------------------
# Ảnh AI cho thứ chưa có sẵn
# ---------------------------------------------------------------------------

DRAW_STYLE = {
    "b1": "Minimal hand-drawn illustration: thin slightly irregular black ink pen outlines, flat light accents of yellow, red and blue only, "
          "single centered subject, pure white background #FFFFFF, no shadow, no texture, no text, no letters, no numbers",
    "b4": "2D cartoon illustration at night: bold black outlines, flat muted navy blue and purple colors with restrained cel shading, people are "
          "stick figures with round white heads, simple black bodies and white cartoon gloves, vertical 9:16, tense mood, keep the bottom 25% "
          "calm, no text, no letters, no numbers",
}


def find_drawn(style: str, what: str):
    """Ảnh đã vẽ cho đúng thứ này ở video trước."""
    try:
        items = [m for m in (app.shots_store.get(k) for k in app.shots_store.keys()) if isinstance(m, dict) and m.get("stick") == style]
    except Exception:
        return None
    for m in sorted(items, key=lambda m: -m.get("created", 0)):
        f = Path(app.ASSETS_DIR, app.SHOT_DIR, f"{m['id']}.jpg")
        if (m["what"] == what or app._same_picture(m["what"], what)) and f.exists():
            return str(f)
    return None


def new_images(story: dict) -> int:
    return len({sc["draw"] for sc in story["shots"] if sc.get("draw") and not find_drawn(story["style"], sc["draw"])})


def draw_missing(story: dict, key: str, service: str, log=print) -> dict:
    """{mô tả: file ảnh}. Vẽ lỗi thì bỏ qua, khung đó dùng đồ vật có sẵn."""
    import hashlib

    style, out = story["style"], {}
    folder = Path(app.ASSETS_DIR, app.SHOT_DIR)

    def one(what):
        try:
            data = app.topapi_image(key, f"{what}. {DRAW_STYLE[style]}", aspect="1:1" if style == "b1" else "9:16", service=service, log=log)
            sid = hashlib.md5(f"{style}|{what}".encode()).hexdigest()[:8]
            folder.mkdir(parents=True, exist_ok=True)
            app.Image.open(io.BytesIO(data)).convert("RGB").save(folder / f"{sid}.jpg", quality=92)
            app.shots_store[sid] = {"id": sid, "stick": style, "what": what, "created": time.time()}
            return what, str(folder / f"{sid}.jpg"), None
        except Exception as e:
            return what, None, e
    todo = []
    for what in dict.fromkeys(sc["draw"] for sc in story["shots"] if sc.get("draw")):
        f = find_drawn(style, what)
        if f:
            out[what] = f
        else:
            todo.append(what)
    if todo:
        with ThreadPoolExecutor(max_workers=4) as ex:
            for what, path, err in ex.map(one, todo):
                if path:
                    out[what] = path
                else:
                    log(f"Không vẽ được \"{what[:60]}\", dùng hình có sẵn: {type(err).__name__}: {str(err)[:150]}")
    return out


# ---------------------------------------------------------------------------
# Dựng hình từng câu
# ---------------------------------------------------------------------------

SLOTS = {1: (((470, 1),), 92), 2: (((300, 1), (780, -1)), 84), 3: (((210, 1), (560, 1), (880, -1)), 74)}
CACHE = {}


class Shot:
    """Dữ liệu dựng một câu: mốc chữ, độ to của giọng, thời điểm nhấn."""

    def __init__(self, i, sc, style, words, env, adur, chars, image, first, last, same_title, audio=False, part=0, fps=0):
        self.i, self.sc, self.style, self.rms, self.image = i, sc, style, env, image
        self.chars, self.first, self.same_title = chars, first, same_title
        self.audio, self.part = audio, part  # truyện audio: khung ngang, số thứ tự phần nếu là câu mở đầu một phần
        self.fps = fps or (audio_story.FPS if audio else app.FPS)
        self.nen = None  # các đoạn quay thật làm nền (nen_nau_an.py), None là vẽ người que
        self.vien = None  # thư mục chứa hình khung viền hai bên đã vẽ sẵn (khung_vien.loop)
        self.at = 0.0      # câu này bắt đầu ở giây thứ mấy của video
        self.bare = False  # nền quay thật không kèm phụ đề và tên phần
        self.words = [(w["text"], w["start"], w["end"] - w["start"]) for w in words]
        end = min(adur, self.words[-1][1] + self.words[-1][2] + .3) if self.words else adur
        self.voice_end = end
        self.talking = False
        toks = [re.sub(r"\W", "", w).lower() for w in sc["text"].split()]
        want = [re.sub(r"\W", "", w).lower() for w in sc.get("highlight", "").split()]
        at = next((k for k in range(len(toks)) if want and toks[k:k + len(want)] == want), None)
        self.cue = self.words[min(at, len(self.words) - 1)][1] if at is not None and self.words else .35
        extra = (audio_story.GAP if audio else .12) + (1.2 if part > 1 else 0) + (.5 if sc.get("greeting") else 0) + (.45 if sc["emotion"] in ("shock", "scared") else 0) + (.5 if "fall" in sc.get("poses", {}).values() else 0)
        need = self.cue + (1.1 if sc.get("sound") in ("knock", "ring", "scream", "boom") else .7)
        self.frames = round(max(end + extra + (.9 if last else 0), need) * self.fps)
        self.dur = self.frames / self.fps

    def env(self, t):
        k = int(t * 100)
        part = self.rms[max(0, k - 2):k + 3]
        return min(1.0, 1.4 * sum(part) / len(part)) if len(part) else 0.0


class Painter:
    def __init__(self, S: Shot):
        import skia

        import stick_scenes as ss
        import stickman as sm

        self.S, self.ss, self.sm, self.skia = S, ss, sm, skia
        sc = S.sc
        self.lines = sm.split_caption(sc["text"], S.words or [("", 0, .3)])
        self.rng = random.Random(S.i)
        self.actors = []
        cast = sc.get("cast", [])
        slots, size = SLOTS[max(1, len(cast))]
        for (x, d), name in zip(slots, cast):
            c = S.chars[name]
            col = ACCENTS[c["color"]]
            look = dict(hair=c["hair"], accent=col, **({c["extra"]: col if c["extra"] in ("tie", "scarf") else True} if c["extra"] else {}))
            what = sc["poses"].get(name, "stand")
            lead = name == (sc["speaker"] if sc["speaker"] != "narrator" else cast[0])
            mood = sc["emotion"] if lead or sc["emotion"] in ("shock", "scared", "happy") else "normal"
            if len(cast) == 1 and what in ("walk", "leave", "run", "sleep", "fall", "creepy", "cheer"):
                x = 540
            if what == "leave" and len(cast) > 1:
                d = -1 if x < 540 else 1  # bỏ đi ra phía mép gần, không đi xuyên người khác
            if what == "run":
                d = 1  # chạy cùng một phía
            if len(cast) == 1 and sc.get("item") and sc["view"] == "wide":
                x = 380  # chừa chỗ cho đồ vật bên phải
            if what == "sneak" and len(cast) > 1:
                x += 60 * d
            self.actors.append(ss.Actor(name, what, x, size, d, mood, look, sc["speaker"] == name, lead))
        self.img = None
        if S.image:
            self.img = skia.Image.open(S.image)

    def camera(self, c, t):
        """Đẩy máy chậm; cận cảnh thì phóng vào mặt nhân vật chính của câu."""
        S = self.S
        p = self.sm.smooth(t / max(.6, S.dur))
        z, fx, fy, ty = 1 + .05 * (p if S.i % 3 else 1 - p), 540, 1150, 1150
        if S.sc["view"] == "close" and self.actors:
            a = next((a for a in self.actors if a.lead), self.actors[0])
            hx, hy = a.head_at()
            z, fx, fy, ty = (2.05 + .12 * p) * 88 / a.s, hx, hy + .9 * a.s, 960
            if a.what in ("walk", "leave", "run", "sneak"):
                z = 1.25
                fx = 540
        shake = 0.0
        if S.sc.get("sound") in ("bang", "slam", "thunder", "shatter", "slap", "boom", "scream") or S.sc["emotion"] == "shock":
            shake = 15 * max(0.0, 1 - (t - S.cue) / .4) if t > S.cue else 0.0
        c.translate(540 + shake * self.sm.math.sin(t * 91), ty + shake * self.sm.math.cos(t * 77))
        c.scale(z, z)
        c.translate(-fx, -fy)

    def frame(self, c, t):
        ss, S, sc = self.ss, self.S, self.S.sc
        style, skia = S.style, self.skia
        c.clear(0xFFFDFDFC if style == "b1" else 0xFF14182F)
        k = ss.Kit(c, style, t)
        title = sc.get("title", "")
        c.save()
        if sc["view"] == "item":
            self.item_frame(c, k, t)
        else:
            self.camera(c, t)
            if style == "b1" and sc["view"] == "close":
                self.sm.paper(c, CACHE)  # cận mặt trên giấy trơn cho rõ
                c.saveLayerAlpha(None, 110)
                ss.draw_place(c, style, sc["place"], CACHE)
                c.restore()
            else:
                ss.draw_place(c, style, sc["place"], CACHE)
            if sc.get("sound") == "rain" and (sc["place"] in ss.OUTDOOR or sc["place"] == "car"):
                c.save()
                c.clipRect(skia.Rect.MakeLTRB(0, 0, 1080, ss.GROUND) if sc["place"] != "car" else skia.Rect.MakeLTRB(70, 650, 1010, 1095))
                ss.rain(k, t)
                c.restore()
            for a in sorted(self.actors, key=lambda a: a.lead):
                a.draw(k, t, S)
            if sc["place"] == "car":
                ss.car_front(k)
        c.restore()
        if sc["view"] != "item" and sc.get("item"):
            q = self.sm.pop(t, max(.05, S.cue - .12))
            if q:
                n = len(self.actors)
                x, y, z = (850, 830, .44) if n == 1 else (540, 690 if title else 640, .36)
                if n == 1 and self.actors[0].furn:
                    x, y = 800, 690
                if sc["view"] == "close":
                    x, y, z = 850, 330, .4
                r = 1.18 * 350 * z
                if style == "b4":  # vòng sáng sau đồ vật cho nổi trên nền tối
                    c.drawCircle(x, y, r * 1.25 * q, self.sm.paint(0xFFBFD4F5, a=.28, blur=30))
                ss.draw_item(k, sc["item"], sc.get("item_text", ""), x, y, max(.001, z * q), t, S)
        if style == "b4":
            ss.vignette(c)
            if sc["view"] == "close":  # nền tối sau phụ đề cho dễ đọc
                c.drawRect(skia.Rect.MakeLTRB(0, 1380, 1080, 1920), self.sm.gradient(0, 1380, 0, 1560, [0x00101430, 0xF0101430]))
        else:  # dải giấy trơn dưới phụ đề khi cận cảnh
            if sc["view"] == "close":
                c.drawRect(skia.Rect.MakeLTRB(0, 1470, 1080, 1920), self.sm.paint(0xFFFDFDFC))
                k.line((50, 1470), (1030, 1467))
        if title:
            ss.draw_title(c, style, title, t + (9 if S.same_title else 0), poster=S.first)
        if sc.get("sign") and not title:  # "TẬP 2" ở đầu video nhiều tập
            ss.draw_title(c, style, sc["sign"], t)
        self.sm.caption(c, self.lines if t < S.voice_end + .15 else [], t, 1610, style)

    def item_frame(self, c, k, t):
        ss, S, sc, sm, skia = self.ss, self.S, self.S.sc, self.sm, self.skia
        z = 1 + .06 * sm.smooth(t / max(.6, S.dur))
        if self.img is not None:
            w, h = self.img.width(), self.img.height()
            q = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
            if S.style == "b1":
                sm.paper(c, CACHE)
                f = 860 / max(w, h) * max(.001, sm.pop(t, 0)) * z
                p = skia.Paint(AntiAlias=True)
                p.setBlendMode(skia.BlendMode.kMultiply)  # nền trắng của tranh hoà vào giấy
                c.drawImageRect(self.img, skia.Rect.MakeXYWH(540 - w * f / 2, 960 - h * f / 2, w * f, h * f), q, p)
            else:
                f = max(1080 / w, 1920 / h) * z
                c.drawImageRect(self.img, skia.Rect.MakeXYWH(540 - w * f / 2, 960 - h * f / 2, w * f, h * f), q)
            return
        if S.style == "b1":
            sm.paper(c, CACHE)
        else:
            ss.draw_place(c, "b4", "none", CACHE)
            c.drawRect(skia.Rect.MakeWH(1080, 1920), sm.gradient(0, 0, 0, 1920, [0xFF171D40, 0xFF3F4C86]))
            c.drawCircle(540, 940, 560, sm.paint(0xFF7FC9F0, a=.16, blur=110))
        size = 1.0 if sc.get("title") else 1.12
        ss.draw_item(k, sc.get("item") or "question", sc.get("item_text", ""), 540, 990 if sc.get("title") else 900,
                     max(.001, size * z * sm.back_out(min(1, t / .25 + .35))), t, S)


def render_shot(job) -> str:
    """Chạy trong tiến trình riêng."""
    S, out, marks, first = job
    import numpy as np
    import skia

    if len(CACHE) > 14:
        CACHE.clear()  # nền đã vẽ chiếm 8 MB mỗi cái
    W, H = audio_story.SIZE if S.audio else (app.W, app.H)
    if S.nen:
        paint = audio_story.FootagePainter(S, marks, first)
    else:
        px = np.zeros((H, W, 4), np.uint8)
        surf = skia.Surface(px, colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kPremul_AlphaType)  # vẽ thẳng vào px, khỏi chép ra
        paint = (audio_story.WidePainter if S.audio else Painter)(S)
    rate = ["-crf", "28", "-maxrate", "1500k", "-bufsize", "3M", "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709"] if S.nen else ["-crf", "27" if S.audio else "20"]  # cảnh quay thật nặng hơn nhiều
    signs = [(m, skia.Image.fromarray(np.array(m[0]), colorType=skia.kRGBA_8888_ColorType)) for m in marks]
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p" if S.nen else "rgba", "-s", f"{W}x{H}", "-r", str(S.fps),
                          "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", *rate, "-threads", "1", "-g", str(2 * S.fps),
                          "-pix_fmt", "yuv420p", "-video_track_timescale", "15360", out], stdin=subprocess.PIPE)
    try:
        for planes in paint.frames() if S.nen else ():
            for plane in planes:
                p.stdin.write(plane)
        for i in range(0 if S.nen else S.frames):
            c = surf.getCanvas()
            c.save()
            paint.frame(c, i / S.fps)
            c.restore()
            for m, im in signs:
                c.drawImage(im, *app.logo.place(m, first + i * app.FPS // S.fps, S.audio))
            p.stdin.write(px)
        p.stdin.close()
    except BrokenPipeError:
        pass
    if p.wait():
        raise RuntimeError(f"FFmpeg lỗi khi dựng câu {S.i + 1}")
    return out


# ---------------------------------------------------------------------------
# Tiếng
# ---------------------------------------------------------------------------

SR = app.MUSIC_SR
MUSIC_VOL = {"b1": .16, "b4": .34}


def sound(kind: str):
    import numpy as np

    n = lambda d: np.arange(int(d * SR)) / SR  # noqa: E731
    if kind == "heartbeat":
        y = np.zeros(int(1.4 * SR))
        for at, v in ((0, 1), (.22, .7), (.72, 1), (.94, .7)):
            b, i = app._kick(SR, v), int(at * SR)
            y[i:i + len(b)] += b[: len(y) - i]
    elif kind == "tick":
        y = np.zeros(int(1.6 * SR))
        for q in range(3):
            t = n(.03)
            y[int(q * .5 * SR):][: len(t)] += np.sin(2 * np.pi * 2300 * t) * np.exp(-t * 150)
    elif kind == "boom":
        y = app.sfx_boom()
    elif kind == "whoosh":
        y = app.sfx_whoosh()
    elif kind == "pop":
        t = n(.09)
        y = np.sin(2 * np.pi * np.cumsum(420 + 900 * t / .09) / SR) * np.exp(-t * 22)
    elif kind == "typing":
        y, x, rng = np.zeros(int(2.2 * SR)), 0.0, random.Random(3)
        while x < 2.1:
            t = n(.03)
            y[int(x * SR):][: len(t)] += app._noise(len(t), 2, 5) * np.exp(-t * 160) * rng.uniform(.5, 1)
            x += rng.uniform(.07, .16)
    elif kind == "thud":
        y = app.sfx_for("bang")
    elif kind == "footsteps":
        y = np.zeros(int(1.6 * SR))
        for q in range(4):
            t = n(.1)
            y[int(q * .33 * SR):][: len(t)] += np.sin(2 * np.pi * 95 * t) * np.exp(-t * 38)
    else:
        y = app.sfx_for(kind)
    return y / (np.abs(y).max() + 1e-9)


SFX_VOL = {"tick": .2, "typing": .12, "footsteps": .3, "pop": .16, "whoosh": .16, "rain": .3, "heartbeat": .42, "message": .32, "ring": .3,
           "boom": .5, "scream": .35}


def shot_sounds(S: Shot) -> list:
    """[(giây, loại)]: tiếng AI chọn, rồi tiếng tự có theo hình."""
    sc, out = S.sc, []
    kind = sc.get("sound") or next((k for _, k in app.detect_events({"voice_text": sc["text"]}) if k in SFX), "")
    if kind:
        out.append((S.cue if kind != "rain" else 0, kind))
    poses = set(sc.get("poses", {}).values())
    if "type" in poses:
        out.append((.05, "typing"))
    if poses & {"walk", "leave", "run"} and kind != "steps":
        out.append((.05, "footsteps"))
    if "fall" in poses:
        out.append((.4, "thud"))
    if "knock" in poses and kind != "knock":
        out.append((S.cue, "knock"))
    if "creepy" in poses and kind != "boom":
        out.append((max(0, S.cue - .05), "boom"))
    if sc.get("item") and not kind:
        out.append((0.02 if sc["view"] == "item" else max(0, S.cue - .12), "tick" if sc["item"] == "clock" else "pop"))
    if S.audio:  # nghe lâu nên bớt tiếng lặt vặt, chỉ giữ tiếng có trong truyện
        return [(at, k) for at, k in out if k not in ("pop", "tick", "typing", "footsteps")]
    if S.first and S.style == "b4" and kind != "boom":
        out.append((.16, "boom"))
    return out


def moods(shots: list, style: str) -> list:
    """Nhạc theo cảm xúc, mỗi đoạn ít nhất 8 giây để không đổi liên tục."""
    base = {"b1": {"shock": "shock", "scared": "shock", "angry": "angry", "sad": "sad", "tired": "sad"},
            "b4": {"angry": "shock", "shock": "shock"}}[style]
    default = "normal" if style == "b1" else "horror"
    out, cur, age = [], None, 0.0
    for S in shots:
        m = base.get(S.sc["emotion"], default)
        if cur is None or (m != cur and age >= (45 if S.audio else 8)):
            cur, age = m, 0.0
        out.append(cur)
        age += S.dur
    return out


def mix(shots: list, audio: list, style: str, out: str, music_on: bool, pick: str, log=print, assets: str = ""):
    """Trộn giọng, nhạc, tiếng động. Làm theo từng đoạn nhạc nên video 20 phút cũng không tốn RAM."""
    import numpy as np

    def decode(path):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True,
                             check=True).stdout
        return np.frombuffer(raw, np.int16).astype(np.float32) / 32768

    song = None
    folder = Path(assets or app.ASSETS_DIR, "music")
    if music_on and pick.startswith("file:"):
        f = folder / Path(pick[5:]).name
        if f.exists():
            song = decode(str(f))
        else:
            log("Không thấy file nhạc đã chọn, dùng nhạc tự động")
    tune = [pick[5:]] * len(shots) if pick.startswith("mood:") else moods(shots, style)
    cache, tail, song_at = {}, np.zeros(0, np.float32), 0
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        done, a = 0.0, 0
        while a < len(shots):
            b = a
            while b < len(shots) and tune[b] == tune[a] and b - a < 40:
                b += 1
            part = shots[a:b]
            start = done
            n0 = round(start * SR)
            done += sum(S.dur for S in part)
            n = round(done * SR) - n0
            y = np.zeros(n + 4 * SR, np.float32)  # chừa đuôi cho tiếng động ngân sang đoạn sau
            y[: len(tail)] += tail
            voice = np.zeros(n, np.float32)
            t = 0.0
            for S, path in zip(part, audio[a:b]):
                v = decode(path)[: int(S.voice_end * SR)]
                q = min(len(v), int(.04 * SR))
                v[len(v) - q:] *= np.linspace(1, 0, q)
                v *= .13 / (np.sqrt(np.mean(v ** 2)) + 1e-6)
                i = int(t * SR)
                voice[i:i + len(v)] += v[: n - i]
                for at, kind in shot_sounds(S):
                    if kind not in cache:
                        cache[kind] = sound(kind).astype(np.float32)
                    j = int((t + at) * SR)
                    s = cache[kind][: len(y) - j]
                    y[j:j + len(s)] += s * SFX_VOL.get(kind, .5) * .62
                t += S.dur
            y[:n] += voice
            if music_on:
                if song is not None:
                    m = np.take(song, np.arange(song_at, song_at + n), mode="wrap") * (.2 if part[0].audio else .3)
                    song_at += n
                else:
                    m = app.music_segment(tune[a], n / SR + .1, seed=a)[:n].astype(np.float32)
                    m *= MUSIC_VOL[style] * (.7 if part[0].audio else 1) / (np.abs(m).max() + 1e-6)
                    fade = np.minimum(1, np.minimum(np.arange(n) / SR / .35, (n - np.arange(n)) / SR / .5))
                    m = m * fade.astype(np.float32)
                w = int(.25 * SR)
                level = np.sqrt(np.convolve(voice[::50] ** 2, np.ones(w // 50) / (w // 50), "same"))
                m *= 1 - .5 * np.clip(np.repeat(level, 50)[:n] / .08, 0, 1)
                y[:n] += m
            tail = y[n:].copy()
            f.writeframes((np.tanh(y[:n] * 1.1) * 32000).astype(np.int16).tobytes())
            a = b
    return out


def make_audio(shots: list, audio: list, style: str, out: str, music_on: bool, pick: str, assets: str) -> list:
    """Chạy trong tiến trình riêng: trộn, chỉnh độ to, nén. Trả về các lời nhắn cho chủ máy."""
    notes, wav = [], out + ".wav"
    mix(shots, audio, style, wav, music_on, pick, notes.append, assets)
    app.run_ffmpeg(["-i", wav, "-af", "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo", "-c:a", "aac", "-b:a", "128k", out])
    os.remove(wav)
    return notes


# ---------------------------------------------------------------------------
# Dựng cả video
# ---------------------------------------------------------------------------

def voices(story: dict, voice: str, wd: str, tts) -> list:
    """Dùng chung cách đọc với phong cách cũ (mỗi nhân vật một giọng, đọc nhiều câu cùng lúc)."""
    tts_mood = {"happy": "normal", "smug": "normal", "scared": "shock", "tired": "sad"}
    return app.story_voices({"characters": story["characters"], "shots": [
        {"voice_text": s["text"], "speaker": "narrator" if s["speaker"].lower() == "tôi" else s["speaker"], "emotion": tts_mood.get(s["emotion"], s["emotion"])} for s in story["shots"]]},
        voice, wd, tts)


def build_shots(story: dict, wd: str, marks: list, images: dict, fps: int = 0) -> tuple:
    chars = {c["name"]: c for c in story["characters"]}
    shots, prev, part = [], "", 0
    audio = [os.path.join(wd, f"shot_{i:02d}", "voice.mp3") for i in range(len(story["shots"]))]
    with ThreadPoolExecutor(max_workers=app.parallel(4)) as ex:
        heard = list(ex.map(lambda path: (app.media_duration(path), app.audio_envelope(path)), audio))
    for i, (sc, (dur, env)) in enumerate(zip(story["shots"], heard)):
        words = app.pick_words(sc["text"], marks[i], env, dur)
        title = sc.get("title", "")
        part += bool(sc.get("chapter"))
        shots.append(Shot(i, sc, story["style"], words, env, dur, {n: chars[n] for n in sc.get("cast", [])}, images.get(sc.get("draw")),
                          i == 0, i == len(story["shots"]) - 1, bool(title) and title == prev, bool(story.get("audio")), part if sc.get("chapter") else 0, fps))
        prev = title
    return shots, audio


def render(story: dict, wd: str, marks: list, images: dict, music_on: bool = True, music_pick: str = "", log=print,
           label: str = "", label_pos: str = "tl", nen: dict | None = None) -> str:
    """nen: kho các đoạn quay thật làm nền thay cho hình người que (chỉ cho truyện audio)."""
    if nen:
        shots, audio = build_shots(story, wd, marks, images, nen_nau_an.FPS)
        at = 0
        plan, used = nen_nau_an.timeline(nen, [S.frames for S in shots])
        for S, parts in zip(shots, plan):
            S.vien, S.at = os.path.join(wd, "vien") if story.get("vien") else None, at
            at += S.frames / S.fps
            S.nen, S.bare = parts, bool(story.get("bare"))
        story["credit"] = nen_nau_an.credit(nen, used)
    else:
        shots, audio = build_shots(story, wd, marks, images)
    vien = nen and story.get("vien")
    marks_ = app.load_marks(log, label, label_pos, khung_vien.own_logo(app.ASSETS_DIR) if vien else None)
    jobs = [(S, os.path.join(wd, f"clip_{S.i:03d}.mp4"), marks_, sum(x.frames * app.FPS // x.fps for x in shots[:S.i])) for S in shots]
    clips = []
    workers, m4a = app.parallel(4), os.path.join(wd, "mix.m4a")
    with ProcessPoolExecutor(max_workers=workers + 1) as ex:  # thêm một để trộn tiếng trong lúc dựng hình
        sound_job = ex.submit(make_audio, shots, audio, story["style"], m4a, music_on, music_pick, str(app.ASSETS_DIR))
        if vien:
            khung_vien.loop(*vien, os.path.join(wd, "vien"), nen_nau_an.FPS, ex, workers)
        app.progress(f"đang dựng hình 0/{len(jobs)} câu")
        for i, path in enumerate(ex.map(render_shot, jobs), 1):
            clips.append(path)
            if i % 5 == 0 or i == len(jobs):
                app.progress(f"đang dựng hình {i}/{len(jobs)} câu")
        app.progress("đang trộn tiếng")
        for note in sound_job.result():
            log(note)
    app.progress("đang xuất video")
    lst = Path(wd, "clips.txt")
    lst.write_text("".join(f"file '{p}'\n" for p in clips))
    final = os.path.join(wd, "final.mp4")
    app.run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(lst), "-i", m4a, "-map", "0:v", "-map", "1:a", "-c", "copy",
                    "-movflags", "+faststart", final])
    return final


def run_job(job: dict, data: dict, started: float) -> dict:
    """Làm video từ kịch bản đã duyệt rồi gửi Telegram. Gọi từ app.run_story_job."""
    token, chat = job.get("telegram_bot_token", ""), job.get("telegram_chat_id", "")
    story = loi_chao.add(normalize(data), job.get("chao", ""))
    nen, notes = None, []
    if story.get("audio") and job.get("nen") in nen_nau_an.KINDS:
        nen = nen_nau_an.library(app.ASSETS_DIR, job["nen"])
        story["vien"] = (khung_vien.name(app.ASSETS_DIR), khung_vien.logo_image(app.ASSETS_DIR)) if job["nen"] == "cua_toi" else None
        story["bare"] = job.get("phu_de") == "off"
        if nen:  # hình người que không dùng tới, khỏi vẽ ảnh
            for sc in story["shots"]:
                sc.pop("draw", None)
        else:
            notes.append("Trong máy chưa có đoạn quay nào cho kiểu nền bạn chọn nên video này dùng hình người que. Mở app, mục Audio để thêm.")
    n = new_images(story)
    app.tg_send_message(token, chat, f"Kịch bản xong ({len(story['shots'])} câu), " + ("truyện audio, nền cảnh quay thật" if nen else "truyện audio" if story.get("audio") else "kiểu người que") + ". "
                        + (f"Đang vẽ {n} ảnh bằng TopAPI..." if n else "Không cần vẽ ảnh AI, đang dựng hình..."))
    with tempfile.TemporaryDirectory() as wd:
        voice = job.get("voice", "vi-VN-HoaiMyNeural")
        app.progress("đang đọc giọng")
        with ThreadPoolExecutor(max_workers=1) as ex:
            pics = ex.submit(draw_missing, story, (job.get("topapi_key") or "").strip(), job.get("tp_service") or "auto", notes.append)
            tts = app.make_tts(job, log=notes.append)
            if job.get("tts_provider") == "topapi":
                try:
                    tts = app.make_topapi_tts(story, voice, job["topapi_key"], log=notes.append,
                                              service=job.get("tp_tts_service") or "chatgpt-tts", narrator_pick=job.get("tp_voice") or "")
                except Exception as e:
                    notes.append(f"Không lấy được giọng TopAPI, dùng giọng Edge: {str(e)[:150]}")
            marks = voices(story, voice, wd, tts)
            images = pics.result()
        final = render(story, wd, marks, images, job.get("music", "on") != "off", job.get("music_pick") or "", notes.append,
                       job.get("label") or "", job.get("label_pos") or "tl", nen)
        app.progress("đang gửi video")
        if story.get("audio"):
            audio_story.deliver(final, wd, token, chat, story, notes, started, story.get("credit", ""))
            return {"ok": True, "title": story["title"], "shots": len(story["shots"])}
        final = app.fit_telegram(final, wd, notes.append, always=len(app.chapter_starts(story["shots"])) > 1)
        mb, dur = os.path.getsize(final) / 1024 / 1024, app.media_duration(final)
        if notes:
            app.tg_send_message(token, chat, "Lưu ý:\n" + "\n".join(notes)[:3500])
        if mb > app.TG_MAX_MB:
            raise RuntimeError(f"Video {mb:.1f}MB vượt giới hạn 50MB của Telegram.")
        app.tg_send_video(token, chat, final, f"{story['title']}\n{len(story['shots'])} câu • {dur:.0f}s • {mb:.1f}MB • người que, vẽ mới "
                          f"{n} ảnh • xong sau {time.time() - started:.0f}s")
    return {"ok": True, "title": story["title"], "shots": len(story["shots"])}
