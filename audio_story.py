"""Truyện audio: truyện dài 30-60 phút để nghe trên YouTube, khung ngang 1920×1080, hình người que đổi theo lời kể.

Dùng chung kịch bản, giọng đọc, nhạc và hình vẽ của stick_story.py. Khác ở chỗ: lời kể viết như văn để nghe (mỗi khung một
câu, khoảng 4-5 giây, để hình luôn đúng câu đang nghe), khung hình ngang, 15 khung mỗi giây cho nhẹ máy, và video quá lớn để gửi qua Telegram nên
giữ trong app, chỉ gửi vào chat một đoạn xem thử.
"""
import json
import os
import re
import subprocess
import time

import app
import khung_vien
import nen_nau_an

SIZE, FPS = (1920, 1080), 15
GAP = .28                                 # nghỉ giữa hai khung (giây)
PARTS = {"30": 6, "45": 9, "60": 12}      # số phút -> số phần, mỗi phần khoảng 5 phút
RATE = 200                                # số tiếng đọc được mỗi phút, tính cả chỗ nghỉ (đo trên truyện thật dài 43 phút)
ZOOM, TOP = 1.08, 560                     # khung ngang nhìn vào khoảng TOP..TOP+1000 của cảnh dọc
PREVIEW = 60                              # giây xem thử gửi vào chat

def prompt(style: str) -> str:
    from stick_scenes import ITEMS, MOODS, PLACES, POSES
    from stick_story import SFX, _menu

    return f"""Bạn là tác giả truyện audio tiếng Việt, văn kể ấm, cuốn, giàu hình ảnh, nghe bằng tai vẫn thấy cảnh. Bạn viết lời kể và chọn hình minh hoạ người que cho từng đoạn.
Chỉ trả về MỘT object JSON hợp lệ:
{{
  "shots": [
    {{
      "text": "MỘT câu kể 10-20 tiếng, chỉ có một hành động hoặc một ý, đọc nối các câu lại thành văn xuôi liền mạch",
      "speaker": "narrator hoặc đúng tên nhân vật nếu cả đoạn là lời người đó nói ra",
      "emotion": "{' | '.join(MOODS)}",
      "highlight": "MỘT từ nằm trong text, lúc đọc tới thì nhân vật phản ứng",
      "cast": ["tên nhân vật có mặt trong hình, tối đa 3, nhân vật chính của đoạn đứng đầu"],
      "view": "wide | close | item",
      "place": "một mã trong danh sách NƠI CHỐN",
      "poses": {{"tên nhân vật": "một mã trong danh sách TƯ THẾ"}},
      "item": "một mã trong danh sách ĐỒ VẬT, hoặc chuỗi rỗng",
      "item_text": "chữ ngắn hiện trên đồ vật, tối đa 6 từ, hoặc chuỗi rỗng",
      "sound": "một mã trong danh sách TIẾNG ĐỘNG, hoặc chuỗi rỗng"
    }}
  ]
}}
NƠI CHỐN: {_menu(PLACES, 1)}
TƯ THẾ: {_menu(POSES, 1)}
ĐỒ VẬT: {_menu(ITEMS, 1)}
TIẾNG ĐỘNG: {"; ".join(f"{k} ({v})" for k, v in SFX.items())}
Quy tắc lời kể:
- Đây là truyện để NGHE: kể thành cảnh, có tả nơi chốn, âm thanh, mùi, cử chỉ, suy nghĩ bên trong nhân vật, có đối thoại tự nhiên. Không tóm tắt lướt qua, không gạch đầu dòng, không giảng đạo lý.
- Khoảng 1/4 số đoạn là lời thoại, speaker là đúng tên nhân vật, text chỉ gồm lời nói ra, không ghi tên, không dấu nháy. Người không có trong danh sách nhân vật nói gì thì người kể thuật lại.
- Mỗi đoạn là một câu trọn, hết câu mới sang đoạn khác. Câu nào có hai hành động thì tách thành hai đoạn. Các câu nối nhau mượt như văn xuôi. Đoạn sau tiếp đúng đoạn trước, không lặp ý, không nhắc lại chuyện vừa kể.
- Viết số và ký hiệu sao cho đọc lên tự nhiên. Không viết tắt. Không emoji.
Quy tắc hình:
- Người nghe nhìn hình đúng lúc nghe câu đó: ai làm gì trong câu thì hình phải có đúng người đó, đúng việc đó, đúng nơi đó. Câu nói về một đồ vật thì hiện đồ vật ấy. Người chưa tới hoặc đã đi thì không có trong cast.
- highlight là đúng chữ chỉ hành động hoặc đồ vật trong câu, vì hình phản ứng ngay lúc đọc tới chữ đó.
- Tư thế đổi luôn, không để hai đoạn liền nhau giống hệt cả tư thế lẫn khung nhìn.
- "wide" khoảng 2/3 số đoạn; "close" khi nói câu quan trọng hoặc phản ứng mạnh; "item" chỉ có đồ vật cận cảnh, khi câu chỉ tả đồ vật đó, tối đa 1/6 số đoạn, cast để rỗng.
- item chỉ thêm khi đoạn có nhắc tới đồ vật đó. sound chỉ dùng khi trong truyện thật sự có tiếng động đó, cả phần không quá 6 lần.
- emotion đúng nét mặt nhân vật. "creepy" chỉ dùng cho ma hoặc lúc lộ mặt thật."""


DRAW = """Bạn là đạo diễn hình ảnh, chọn hình minh hoạ người que cho từng câu của một truyện audio. Lời kể đã chốt, không sửa.
Chỉ trả về MỘT object JSON: {{"shots": [{{"line": số câu, "cast": ["tên nhân vật có mặt trong hình, tối đa 3, nhân vật chính của câu đứng đầu"], "poses": {{"tên": "mã tư thế"}}, "view": "wide | close | item", "place": "mã nơi chốn", "item": "mã đồ vật hoặc rỗng", "item_text": "chữ ngắn hiện trên đồ vật, tối đa 6 từ, hoặc rỗng", "emotion": "mã nét mặt", "highlight": "MỘT từ có trong câu, lúc đọc tới thì hình phản ứng", "sound": "mã tiếng động hoặc rỗng"}}]}}
Đủ mọi câu, đúng thứ tự, không bỏ câu nào.
NHÂN VẬT: {people}
NƠI CHỐN: {places}
TƯ THẾ: {poses}
ĐỒ VẬT: {items}
NÉT MẶT: {moods}
TIẾNG ĐỘNG: {sounds}
- Ai làm gì trong câu thì hình có đúng người đó, đúng việc đó, đúng nơi đó. Người chưa tới hoặc đã đi thì không có trong cast. Câu chỉ tả cảnh, suy nghĩ hay ký ức thì để nhân vật đang nghĩ tới điều đó.
- Tư thế đổi luôn, không để hai câu liền nhau giống hệt cả tư thế lẫn khung nhìn.
- "wide" khoảng 2/3 số câu; "close" khi nói câu quan trọng hoặc phản ứng mạnh; "item" chỉ có đồ vật cận cảnh, khi câu chỉ tả đồ vật đó, tối đa 1/6 số câu, cast để rỗng.
- item chỉ thêm khi câu có nhắc tới đồ vật đó. sound chỉ dùng khi trong truyện thật sự có tiếng động đó, không quá 6 lần. "creepy" chỉ dùng cho ma hoặc lúc lộ mặt thật."""
VISUAL = ("cast", "poses", "view", "place", "item", "item_text", "emotion", "highlight", "sound")


def pictures(lines: list, characters: list, ask) -> list:
    """Lời đã chốt [{"who", "text"}] -> các shot có hình. Câu nào AI bỏ sót thì giữ nơi chốn và người của câu trước."""
    from stick_scenes import ITEMS, MOODS, PLACES, POSES
    from stick_story import SFX, _menu

    system = DRAW.format(people=", ".join(str(c.get("name")) for c in characters if isinstance(c, dict)), places=_menu(PLACES, 1), poses=_menu(POSES, 1),
                         items=_menu(ITEMS, 1), moods=", ".join(MOODS), sounds="; ".join(f"{k} ({v})" for k, v in SFX.items()))
    found = {}
    for a in range(0, len(lines), 40):  # mỗi lần 40 câu để câu trả lời không bị cắt
        text = "\n".join(f"{i}. [{x['who']}] {x['text']}" for i, x in enumerate(lines, 1) if a < i <= a + 40)
        before = "Các câu ngay trước, để biết mạch truyện:\n" + "\n".join(x["text"] for x in lines[max(0, a - 8):a]) + "\n\n" if a else ""
        try:
            got = ask(system, f"{before}Chọn hình cho các câu:\n{text}").get("shots")
        except Exception as e:
            print("Không chọn được hình:", type(e).__name__, str(e)[:200], flush=True)
            got = []
        for x in got if isinstance(got, list) else []:
            if isinstance(x, dict) and str(x.get("line")).isdecimal():
                found[int(x["line"])] = {k: x[k] for k in VISUAL if k in x}
    out, last = [], {}
    for i, x in enumerate(lines, 1):
        look = found.get(i) or {k: last[k] for k in ("cast", "place") if k in last}
        out.append({"text": x["text"], "speaker": x["who"], **look})
        last = look
    print(f"Chọn hình: {len(found)}/{len(lines)} câu", flush=True)
    return out


def generate(topic: str, setting: str, style: str, length: str, hint: str, key: str, base_url: str, model: str, log=print) -> dict:
    """Dàn ý rồi viết lần lượt từng phần (mach_truyen). Hình của phần đã xong được chọn song song trong lúc viết phần sau."""
    from concurrent.futures import ThreadPoolExecutor

    import mach_truyen as mt
    import stick_story as st

    n = PARTS[length]
    beats = mt.shape(n)
    system = mt.OUTLINE.format(n=n, beats="\n".join(f"Phần {i}: {b}" for i, b in enumerate(beats, 1)), hairs=", ".join(st.HAIRS),
                               extras=", ".join(st.EXTRAS), colors=", ".join(st.ACCENTS))

    def ask(sys_prompt: str, user: str) -> dict:
        return app.llm_json(sys_prompt, user, key, base_url, model, .8)

    def think(sys_prompt: str, user: str, sec: int = 360) -> dict:
        return app.llm_json(sys_prompt, user, key, base_url, model, .9, think=sec)

    for last in (False, True):
        plan = think(system, f"Bối cảnh: {setting}.\nChủ đề / nội dung: {topic}\n{hint}\nViết dàn ý JSON.", 600)
        chapters = [c for c in plan.get("chapters") or [] if isinstance(c, dict)][:n]
        if len(chapters) == n and any(isinstance(c, dict) for c in plan.get("characters") or []):
            break
        if last:
            raise app.LLMError("AI viết không lập được dàn ý đủ phần")
    keep = re.search(r"THỂ LOẠI PHẢI GIỮ:[^\n]*", topic)  # viết lại từ video khác: các bước sau không thấy topic, chỉ thấy tone
    plan.update(chapters=chapters, beats=beats, tone=" ".join(x for x in (str(plan.get("tone") or ""), keep and keep[0]) if x))
    print("DÀN Ý:", json.dumps(plan, ensure_ascii=False), flush=True)
    base = {**{k: plan.get(k) for k in ("title", "genre", "style", "characters")}, "audio": True}
    told = mt.Told(c.get("name") or "" for c in plan["characters"] if isinstance(c, dict))
    lines, parts, looks = [], [], []
    with ThreadPoolExecutor(2) as pool:
        for k, ch in enumerate(chapters, 1):
            part = mt.write_part(k, plan, lines, told, hint, ask, think)
            if not part:
                raise app.LLMError(f"AI viết để trống phần {k}")
            lines += part
            parts.append(part)
            looks.append(pool.submit(pictures, part, plan["characters"], ask))
            total = sum(len(re.findall(r"\w+", x["text"])) for x in lines)
            log(f"Đã viết phần {k}/{n}: {len(part)} đoạn, cả truyện khoảng {total / RATE:.0f} phút", flush=True)
    shots = []
    for ch, part, look in zip(chapters, mt.last_check(parts), looks):
        left = {x["text"] for x in part}
        got = [x for x in look.result() if x["text"] in left]
        got[0]["chapter"] = str(ch.get("title") or "").strip() or f"Phần {len(shots) + 1}"
        shots += got
    return st.normalize({**base, "shots": shots}, style)


# ---------------------------------------------------------------------------
# Dựng hình khung ngang
# ---------------------------------------------------------------------------

SLOTS = {1: (((470, 1),), 92), 2: (((230, 1), (850, -1)), 88), 3: (((60, 1), (540, 1), (1020, -1)), 82)}


def _run(t, S):
    """Chạy ngang qua cả khung rộng rồi vòng lại."""
    from stick_scenes import p_run

    p = p_run(t, S)
    p["x"] = -10.5 + (7.0 * t + 5) % 21
    return p


def _leave(t, S):
    """Đứng nói hết chuyện rồi mới bỏ đi, để khung không trống."""
    from stick_scenes import p_leave

    return p_leave(max(0.0, t - max(0.0, S.dur - 3.0)), S)


class WidePainter:
    """Vẽ một đoạn trong khung ngang: cảnh dọc có sẵn đặt ở giữa, hai bên nối bằng chính cảnh đó lật gương."""

    def __init__(self, S):
        import skia

        import stick_scenes as ss
        import stick_story as st
        import stickman as sm

        self.S, self.ss, self.sm, self.st, self.skia = S, ss, sm, st, skia
        self.look = S.style
        sc = S.sc
        self.lines = sm.split_caption(sc["text"], S.words or [("", 0, .3)], 46)
        self.actors = []
        cast = sc.get("cast", [])
        slots, size = SLOTS[max(1, len(cast))]
        for (x, d), name in zip(slots, cast):
            c = S.chars[name]
            col = st.ACCENTS[c["color"]]
            look = dict(hair=c["hair"], accent=col, **({c["extra"]: col if c["extra"] in ("tie", "scarf") else True} if c["extra"] else {}))
            what = sc["poses"].get(name, "stand")
            lead = name == (sc["speaker"] if sc["speaker"] != "narrator" else cast[0])
            mood = sc["emotion"] if lead or sc["emotion"] in ("shock", "scared", "happy") else "normal"
            if len(cast) == 1:
                x = 300 if sc.get("item") and sc["view"] == "wide" else 540
            if what == "leave" and len(cast) > 1:
                d = -1 if x < 540 else 1
            if what == "run":
                d = 1
            a = ss.Actor(name, what, x, size, d, mood, look, sc["speaker"] == name, lead)
            a.fn = {"run": _run, "leave": _leave}.get(what, a.fn)
            self.actors.append(a)
        self.img = skia.Image.open(S.image) if S.image else None
        # đoạn dài thì đổi góc máy một lần ở chỗ ngắt câu gần giữa nhất, cho hình không đứng yên
        ends = [ln[0][1] for ln in self.lines[1:]]
        self.cut = min(ends, key=lambda x: abs(x - S.dur * .55), default=0) if S.dur > 7 else 0
        if not S.dur * .3 < self.cut < S.dur * .8:
            self.cut = 0

    def close_now(self, t) -> bool:
        close = self.S.sc["view"] == "close"
        return not close if self.cut and t >= self.cut else close

    def camera(self, c, t, close):
        S, sm = self.S, self.sm
        a = next((a for a in self.actors if a.lead), self.actors[0])
        p = sm.smooth(t / max(.6, S.dur))
        z, fx, fy, ty = 1 + .05 * (p if S.i % 2 else 1 - p), 540, TOP + 500, 540
        if close and a.what not in ("walk", "leave", "run", "sneak"):
            hx, hy = a.head_at()
            z, fx, fy, ty = (1.55 + .1 * p) * 88 / a.s, hx + (-90 if a.d < 0 else 90), hy + 1.6 * a.s, 520
        elif S.part:  # lùi máy cho tên phần ở đầu khung không che mặt ai
            q = 1 - sm.smooth((t - 4.4) / .8)
            z, ty = z * (1 - .14 * q), ty + 70 * q
        shake = 0.0
        if S.sc.get("sound") in ("bang", "slam", "thunder", "shatter", "slap", "boom", "scream"):
            shake = 10 * max(0.0, 1 - (t - S.cue) / .4) if t > S.cue else 0.0
        c.translate(960 + shake * sm.math.sin(t * 91), ty + shake * sm.math.cos(t * 77))
        c.scale(z * ZOOM, z * ZOOM)
        c.translate(-fx, -fy)

    def place(self, c, place):
        W, cache = self.sm.W, self.st.CACHE
        for side in (0, -1, 1):
            c.save()
            if side:
                c.translate(0 if side < 0 else 2 * W, 0)
                if place != "restaurant":  # bảng có chữ thì không lật
                    c.scale(-1, 1)
                else:
                    c.translate(-W, 0)
            self.ss.draw_place(c, self.S.style, place, cache)
            c.restore()

    def frame(self, c, t):
        ss, sm, skia, S = self.ss, self.sm, self.skia, self.S
        sc, style = S.sc, S.style
        c.clear(0xFFFDFDFC if style == "b1" else 0xFF14182F)
        k = ss.Kit(c, style, t)
        c.save()
        if sc["view"] == "item":
            self.item_frame(c, k, t)
        else:
            close = self.close_now(t)
            self.camera(c, t, close)
            self.place(c, sc["place"])
            if sc.get("sound") == "rain" and sc["place"] in ss.OUTDOOR:
                for dx in (-1100, 0, 1100):
                    c.save()
                    c.translate(dx, 0)
                    c.clipRect(skia.Rect.MakeLTRB(-20, 0, 1100, ss.GROUND))
                    ss.rain(k, t)
                    c.restore()
            if style == "b1":  # nền nhà liền một nét qua ba mảnh ghép
                k.line((-700, ss.GROUND + 5), (1780, ss.GROUND + 5))
            for a in sorted(self.actors, key=lambda a: a.lead):
                a.draw(k, t, S)
            if sc["place"] == "car":
                k.box(-800, 1120, 2700, ss.GROUND - 1110, "dark", r=30)
                ss.car_front(k)
            q = sm.pop(t, max(.05, S.cue - .12)) if sc.get("item") and not close else 0
            if q:
                n = len(self.actors)
                x, y, z = (1010, 960, .62) if n == 1 else (540, 760, .4) if n == 2 else (790, 740, .34)
                if style == "b4":
                    c.drawCircle(x, y, 1.18 * 350 * z * 1.25 * q, sm.paint(0xFFBFD4F5, a=.28, blur=30))
                ss.draw_item(k, sc["item"], sc.get("item_text", ""), x, y, max(.001, z * q), t, S)
        c.restore()
        self.overlay(c, t)

    def overlay(self, c, t):
        sm, skia, S = self.sm, self.skia, self.S
        W, H = SIZE
        if self.look == "b4":
            c.drawImage(sm.static_layer(self.st.CACHE, "wide-shade", self.shade, W, H), 0, 0)  # vẽ lại từng khung thì rất chậm
        else:
            c.drawRect(skia.Rect.MakeLTRB(0, 915, W, H), sm.paint(0xFFFDFDFC, a=.93))
        if S.part:
            self.card(c, t)
        self.subtitle(c, t)

    def shade(self, c):
        """Tối dần ra mép và ở dưới phụ đề."""
        import skia

        sm, (W, H) = self.sm, SIZE
        c.clear(0)
        c.drawRect(skia.Rect.MakeWH(W, H), sm.radial(W / 2, H / 2, 1250, [0, 0, sm.color(0xFF05050F, .6)], [0, .55, 1]))
        c.drawRect(skia.Rect.MakeLTRB(0, 800, W, H), sm.gradient(0, 800, 0, 960, [0x00101430, 0xE0101430]))

    def card(self, c, t, room=1300):
        """Tên phần ở đầu khung, vài giây đầu. room: bề ngang dành cho nó."""
        import skia

        sm, S, W = self.sm, self.S, SIZE[0]
        a = sm.ramp(t, .1, .4) * (1 - sm.ramp(t, 4.6, .5))
        if a > 0:
            name, dark = ("hand", False) if self.look == "b1" else ("round", True)
            s = S.sc["chapter"]
            size = min(92, 92 * room / max(1, sm.text_width(s, name, 92)))
            w = max(sm.text_width(s, name, size) + 120, 420)
            c.drawRoundRect(skia.Rect.MakeXYWH((W - w) / 2, 48, w, 190), 28, 28, sm.paint(0xFF101430 if dark else 0xFFFFFFFF, a=.86 * a))
            sm.text(c, f"PHẦN {S.part}", W / 2, 108, 44, name, 0xFFFFD628 if dark else sm.RED, a=a)
            sm.text(c, s, W / 2, 200, size, name, 0xFFFFF8EC if dark else sm.INK, bold=0 if dark else 2, a=a)

    def subtitle(self, c, t, width=SIZE[0]):
        self.sm.caption(c, self.lines if t < self.S.voice_end + .3 else [], t, 1015, self.look, width, SIZE[0])

    def item_frame(self, c, k, t):
        ss, sm, skia, S = self.ss, self.sm, self.skia, self.S
        W, H = SIZE
        z = 1 + .08 * sm.smooth(t / max(.6, S.dur))
        c.save()
        c.translate(960, 540)
        c.scale(ZOOM * 1.15, ZOOM * 1.15)
        c.translate(-540, -(TOP + 500))
        self.place(c, S.sc["place"])
        c.restore()
        c.drawRect(skia.Rect.MakeWH(W, H), sm.paint(0xFFFDFDFC if S.style == "b1" else 0xFF14182F, a=.72))
        if S.style == "b4":
            c.drawCircle(960, 435, 430, sm.paint(0xFF7FC9F0, a=.16, blur=90))
        if self.img is not None:
            w, h = self.img.width(), self.img.height()
            f = 820 / max(w, h) * z
            r = skia.Rect.MakeXYWH(960 - w * f / 2, 470 - h * f / 2, w * f, h * f)
            c.drawImageRect(self.img, r, skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))
            return
        ss.draw_item(k, S.sc.get("item") or "question", S.sc.get("item_text", ""), 960, 435,
                     max(.001, .82 * z * sm.back_out(min(1, t / .25 + .35))), t, S)


class FootagePainter(WidePainter):
    """Dựng một câu trên đoạn quay thật, ghép thẳng trên màu YUV (yuv.py): khung giữa và hai bên viền nếu có, tên phần, phụ đề
    (S.bare: không ghi chữ gì), logo. Chữ và logo chỉ vẽ lại khi đổi."""

    def __init__(self, S, marks: list, first: int):
        import numpy as np

        import stick_story as st
        import stickman as sm

        self.S, self.sm, self.st, self.np = S, sm, st, np
        self.look = "b4"  # chữ sáng viền đậm mới đọc được trên cảnh quay
        self.lines = sm.split_caption(S.sc["text"], S.words or [("", 0, .3)], 30 if S.vien else 46)
        self.marks, self.first, self.start = marks, first, round(S.at * S.fps)
        W, H = SIZE
        self.frame = tuple(np.zeros((H // d, W // d), np.uint8) for d in (1, 2, 2))
        self.box = khung_vien.BOX if S.vien else (0, 0, W, H)
        self.words = (None, None)
        self.loop = self.memo("vien", self.border) if S.vien else None

    def memo(self, key, make):
        if key not in self.st.CACHE:
            self.st.CACHE[key] = make()
        return self.st.CACHE[key]

    def patch(self, x0: int, y0: int, x1: int, y1: int, draw):
        """Vẽ bằng skia vào một mảnh trong suốt của khung rồi đổi sang YUV."""
        import skia

        import yuv

        px = self.np.zeros((y1 - y0, x1 - x0, 4), self.np.uint8)
        c = skia.Surface(px, colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kPremul_AlphaType).getCanvas()
        c.translate(-x0, -y0)
        draw(c)
        return yuv.Patch(px), x0, y0

    # --- viền hai bên ---

    def border(self) -> dict:
        """Một vòng hình động đã vẽ sẵn, đọc thẳng từ ổ đĩa nên các tiến trình dùng chung RAM."""
        import skia

        np, folder = self.np, self.S.vien
        out = {k: np.load(os.path.join(folder, f"{k}.npy"), mmap_mode="r") for k in ("at", "y", "u", "v", "first")}
        with np.load(os.path.join(folder, "base.npz")) as z:
            out["base"] = tuple(z[k] for k in "yuv")
        r, (x0, y0, x1, y1) = khung_vien.ROUND, self.box
        corners = []
        for x, y in ((x0, y0), (x1 - r, y0), (x0, y1 - r), (x1 - r, y1 - r)):  # bốn góc bo của khung giữa, dán đè lên cảnh quay
            px = np.zeros((r, r, 4), np.uint8)
            c = skia.Surface(px, colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kPremul_AlphaType).getCanvas()
            c.translate(-x, -y)
            c.clipRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(x0, y0, x1, y1), r, r), skia.ClipOp.kIntersect, True)
            c.drawColor(0xFFFFFFFF)
            a = px[..., 3].astype(np.uint16)
            small = (a.reshape(r // 2, 2, r // 2, 2).sum((1, 3)) + 2) >> 2
            spots = [np.s_[y // d:(y + r) // d, x // d:(x + r) // d] for d in (1, 2, 2)]
            corners.append([(s, m, b[s] * (255 - m)) for s, m, b in zip(spots, (a, small, small), out["base"])])
        out["corners"] = corners
        return out

    def draw_border(self, f: int):
        loop, W = self.loop, SIZE[0]
        n = f % (len(loop["first"]) - 1)
        a, b = int(loop["first"][n]), int(loop["first"][n + 1])
        row, col = divmod(self.np.asarray(loop["at"][a:b]), W // khung_vien.CELL)
        for plane, base, key, d in zip(self.frame, loop["base"], "yuv", (1, 2, 2)):
            for x0, x1 in khung_vien.SIDES:
                plane[:, x0 // d:x1 // d] = base[:, x0 // d:x1 // d]
            khung_vien.cells(plane, khung_vien.CELL // d)[row, col] = loop[key][a:b]
        for corner in loop["corners"]:
            for plane, (spot, m, rest) in zip(self.frame, corner):
                plane[spot] = (plane[spot] * m + rest + 127) // 255

    # --- cảnh quay ---

    def footage(self):
        """Lần lượt từng khung của các đoạn quay ghép cho câu này. Đoạn ngắn hơn đã ghi thì giữ khung cuối."""
        np = self.np
        W, H = self.box[2] - self.box[0], self.box[3] - self.box[1]
        size, last, left = W * H * 3 // 2, None, self.S.frames
        for path, at, n in self.S.nen:
            p = subprocess.Popen(["ffmpeg", "-v", "error", "-threads", "1", "-ss", f"{max(0, at - .5) / nen_nau_an.FPS:.4f}", "-i", path, "-frames:v", str(n),
                                  "-vf", nen_nau_an.fill((W, H)), "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], stdout=subprocess.PIPE, bufsize=0)
            try:
                for _ in range(n):
                    raw = _read(p.stdout, size)
                    if raw is None:
                        break
                    last = np.frombuffer(raw, np.uint8)
                    left -= 1
                    yield last
            finally:
                p.kill()
                p.stdout.close()
                p.wait()
        if last is None:
            last = np.concatenate([np.full(W * H, 30, np.uint8), np.full(W * H // 2, 128, np.uint8)])
        for _ in range(left):
            yield last

    def frames(self):
        """Từng khung hoàn chỉnh, dạng (y, u, v). Cùng một vùng nhớ, phải ghi ra trước khi lấy khung sau."""
        S = self.S
        x0, y0, x1, y1 = self.box
        W, H = x1 - x0, y1 - y0
        shade = None if S.bare else self.memo("footage-shade", lambda: self.patch(*self.box, self.shade))
        for i, raw in zip(range(S.frames), self.footage()):
            y, u, v = raw[:W * H], raw[W * H:W * H * 5 // 4], raw[W * H * 5 // 4:]
            for plane, part, d in zip(self.frame, (y, u, v), (1, 2, 2)):
                plane[y0 // d:y1 // d, x0 // d:x1 // d] = part.reshape(H // d, W // d)
            if shade:
                self.put(shade)
                self.write(i / S.fps)
            if self.loop:
                self.draw_border(self.start + i)
            for k, m in enumerate(self.marks):
                x, y = app.logo.place(m, self.first + i * app.FPS // S.fps, True, khung_vien.AREA if S.vien else None)
                self.memo(("mark", k, x % 2, y % 2), lambda: self.mark(m[0], x % 2, y % 2)).put(self.frame, x - x % 2, y - y % 2)
            yield self.frame

    def put(self, patch):
        patch[0].put(self.frame, *patch[1:])

    def mark(self, im, dx: int, dy: int):
        """Logo lệch sẵn 0 hoặc 1 điểm ảnh, vì hình chỉ dán được vào toạ độ chẵn."""
        import yuv

        np = self.np
        px = np.zeros(((im.height + dy + 1) // 2 * 2, (im.width + dx + 1) // 2 * 2, 4), np.uint8)
        a = np.array(im.convert("RGBA"))
        a[..., :3] = (a[..., :3].astype(np.uint16) * a[..., 3:] + 127) // 255
        px[dy:dy + im.height, dx:dx + im.width] = a
        return yuv.Patch(px)

    def write(self, t: float):
        """Tên phần và phụ đề."""
        S, W = self.S, SIZE[0]
        if S.part and t < 5.2:
            self.put(self.patch(max(self.box[0], 250), 40, min(self.box[2], W - 250), 250, lambda c: self.card(c, t, 780 if S.vien else 1300)))
        line = next((ln for ln in reversed(self.lines) if t >= ln[0][1] - .06), None) if t < S.voice_end + .3 else None
        key = line and (line[0][1], sum(t >= s - .03 for _, s in line))
        if key != self.words[0]:
            self.words = key, key and self.patch(self.box[0], 930, self.box[2], 1060, lambda c: self.subtitle(c, t, 1080 if S.vien else W))
        if self.words[1]:
            self.put(self.words[1])


def _read(pipe, size: int):
    """Đúng size byte, None nếu hết."""
    buf = bytearray(size)
    view, at = memoryview(buf), 0
    while at < size:
        n = pipe.readinto(view[at:])
        if not n:
            return None
        at += n
    return buf


# ---------------------------------------------------------------------------
# Giao video
# ---------------------------------------------------------------------------

def deliver(final: str, wd: str, token: str, chat: str, story: dict, notes: list, started: float, credit: str = ""):
    """Bản đầy đủ để trong app (Telegram chỉ nhận file tới 50 MB), chat nhận một đoạn xem thử."""
    mb, dur = os.path.getsize(final) / 1024 / 1024, app.media_duration(final)
    if notes:
        app.tg_send_message(token, chat, "Lưu ý:\n" + "\n".join(notes)[:3500])
    about = f"{story['title']}\n{f'{dur / 60:.0f} phút' if dur >= 60 else f'{dur:.0f} giây'} • {mb:.0f} MB • xong sau {(time.time() - started) / 60:.0f} phút" + (f"\n{credit}" if credit else "")
    if mb <= app.TG_MAX_MB:
        app.tg_send_video(token, chat, final, about, size=SIZE)
        return
    if not app.save_copy(final):
        raise RuntimeError(f"Truyện audio dài {dur / 60:.0f} phút, nặng {mb:.0f} MB nhưng không lưu được vào máy (có thể ổ đĩa đã đầy).")
    cut = os.path.join(wd, "xem-thu.mp4")
    app.run_ffmpeg(["-i", final, "-t", str(PREVIEW), "-c", "copy", "-movflags", "+faststart", cut])
    app.tg_send_video(token, chat, cut, about + "\n\nĐây là 1 phút xem thử vì cả video quá nặng để gửi vào chat. Mở app, mục Video để xem đủ, "
                      "tải về hoặc đăng lên YouTube.", size=SIZE)
