"""Thanh % và thời gian còn lại của video đang làm.

local_run.py bật follow(): một luồng đọc chính log của lần chạy đó, đếm số câu đã đọc, số ảnh đã vẽ, số câu đã dựng rồi in ra dòng
    TIENDO% 37|1240|1766900000|đang đọc giọng 45/300 câu        (phần trăm | còn mấy giây, trống là chưa tính được | lúc in | đang làm gì)
Bot trên VPS và may_windows.py lấy dòng mới nhất bằng last(), giao diện và /trangthai hiện ra nhờ parse().
Tốc độ từng bước được nhớ trong kho của từng máy (_toc_do.json, không chép qua lại) để lần sau đoán đúng ngay từ đầu.
"""
import json
import os
import re
import threading
import time
from pathlib import Path

import giong_that

MARK, TIMES = "TIENDO% ", "THOIGIAN "
RATES = "_toc_do.json"
NAMES = {"giong": "đọc giọng", "anh": "vẽ ảnh", "hinh": "dựng hình", "tieng": "trộn tiếng", "xuat": "xuất video", "gui": "nén và gửi"}
UNITS = {"giong": "câu", "hinh": "câu", "tieng": "câu", "xuat": "giây", "gui": "giây"}
ORDER = ["hinh", "tieng", "xuat", "gui"]  # sau khi có giọng và ảnh thì làm lần lượt
# Giây cho mỗi tiếng của lời kể (ảnh: cho mỗi 8 ảnh vẽ cùng lúc) khi máy chưa từng làm. Đoán dư, để % chạy nhanh dần chứ không đứng.
GUESS = {"giong": .25, "giong:vieneu": .3, "giong:edge": .06, "anh": 75, "hinh": .2, "hinh:que": .15, "hinh:audio-que": .13, "hinh:2d": .4, "tieng": .03, "xuat": .02, "gui": .01, "gui:nen": .12}
# Kiểu người que và truyện audio trộn tiếng ngay trong lúc dựng hình (stick_story.render), nên hai bước sau chỉ vài giây
GUESS |= {f"{k}:{x}": v for x in ("b1", "b4", "que", "audio-que", "audio-nau_an", "audio-cua_toi") for k, v in (("tieng", .001), ("xuat", .002))}
GUESS |= {"hinh:ban-hang": 1.8, "tieng:ban-hang": .001, "xuat:ban-hang": .001}
GUESS |= {"hinh:audio-nau_an": .12, "hinh:audio-cua_toi": .12}
COUNTED = [(re.compile(r"Đã đọc (\d+)/(\d+) câu"), "giong"),
           (re.compile(r"TIENDO đang dựng hình (\d+)/(\d+)"), "hinh"),
           (re.compile(r"TIENDO đang trộn tiếng (\d+)/(\d+)"), "tieng"),
           (re.compile(r"TIENDO đang ghép (phần) (\d+)/(\d+)"), "tieng"),
           (re.compile(r"TIENDO đang xuất video (\d+)/(\d+)"), "xuat"),
           (re.compile(r"TIENDO đang nén video (\d+)/(\d+)"), "gui")]
STARTED = [("TIENDO đang vẽ ảnh và đọc giọng", "giong"), ("TIENDO đang đọc giọng", "giong"), ("TIENDO đang dựng hình", "hinh"),
           ("TIENDO đang trộn tiếng", "tieng"), ("TIENDO đang ghép phần", "tieng"), ("TIENDO đang xuất video", "xuat"),
           ("TIENDO đang nén", "gui"), ("TIENDO đang gửi", "gui")]
TO_DRAW = re.compile(r"Đang vẽ (\d+) ảnh bằng TopAPI")


class Step:
    def __init__(self, guess: float, known: bool):
        self.guess, self.known = guess, known   # đoán bao nhiêu giây; đã đo trên máy này chưa
        self.start = self.end = self.first = None
        self.a = self.b = 0
        self.unit = ""

    def count(self, a: int, b: int, now: float):
        self.start = self.start or now
        if not self.first:
            self.first = (self.start, 0) if a and self.start < now - 1 else (now, a)
        if a > self.a or not self.b:
            self.a, self.b, self.at = a, b, now

    def measured(self):
        """Cả bước mất bao lâu, theo tốc độ đang chạy. None nếu chưa đủ để đo."""
        if not self.b or self.a <= self.first[1] or (self.a - self.first[1]) / self.b < .04 or self.at - self.first[0] < 5:
            return None
        return (self.at - self.first[0]) / (self.a - self.first[1]) * self.b

    def left(self, now: float) -> float:
        if self.end:
            return 0
        if not self.start:
            return self.guess
        if not self.b:  # bước ngắn, không có số đếm
            return max(self.guess - (now - self.start), self.guess * .05)
        done, m = self.a / self.b, self.measured()
        trust = min(1, done / .15) if m else 0
        return (1 - done) * (self.guess * (1 - trust) + (m or 0) * trust)

    @property
    def sure(self) -> bool:
        return bool(self.known or self.end or self.measured())


class Meter:
    """Cộng dồn từng dòng log thành phần trăm và thời gian còn lại. Không đi lùi."""

    def __init__(self, script: dict, kind: str, voice: str, rates: Path | None = None, now: float = 0):
        self.t0, self.rates, self.pct, self.doing = now or time.time(), rates, 0, "đang chuẩn bị"
        shots = script.get("shots") or []
        self.words = max(1, sum(len(str(s.get("text") or "").split()) for s in shots))
        self.long = not script.get("audio") and any(s.get("chapter") for s in shots)  # video dài gửi qua chat phải nén lại
        self.keys = {"giong": f"giong:{voice}", "anh": "anh", **{k: f"{k}:{kind}" for k in ORDER}}
        self.keys["gui"] = "gui:nen" if self.long else "gui"
        self.tail = f"@{os.environ['SONG_SONG']}" if os.environ.get("SONG_SONG") else ""  # máy phụ chạy ít luồng hơn khi làm hai video
        self.units = {**UNITS, "hinh": "cảnh"} if kind == "ban-hang" else UNITS
        self.old = self.read()
        self.steps = {k: self.step(k) for k in ("giong", *ORDER)}
        self.base = {k: self.size(k) * (GUESS.get(self.keys[k]) or GUESS[k]) for k in self.steps}
        self.bad = self.told = False

    def read(self) -> dict:
        try:
            got = json.loads(self.rates.read_text(encoding="utf-8"))
            return {k: v for k, v in got.items() if isinstance(v, (int, float)) and v > 0}
        except (AttributeError, OSError, ValueError):
            return {}

    def size(self, k: str, n: int = 0) -> float:
        return 1 + n / 8 if k == "anh" else self.words

    def step(self, k: str, n: int = 0) -> Step:
        key = self.keys[k]
        rate = self.old.get(key + self.tail) or next((v for x, v in self.old.items() if x.split("@")[0] == key), None)
        return Step((rate or GUESS.get(key) or GUESS[k]) * self.size(k, n) + (0 if rate else 5), bool(rate))

    def feed(self, line: str, now: float):
        if m := TO_DRAW.search(line):
            if int(m[1]) and "anh" not in self.steps:
                self.steps["anh"] = s = self.step("anh", int(m[1]))
                s.count(0, int(m[1]), now)
            return
        if line.startswith("TopAPI: xong 1 ảnh") and "anh" in self.steps:
            s = self.steps["anh"]
            if not s.end:
                s.count(min(s.a + 1, s.b), s.b, now)
                if s.a == s.b:
                    s.end = now
            return
        if line.startswith("Giọng ") and " lỗi nên video dùng giọng cũ" in line:
            self.bad = True  # đọc lại bằng giọng khác: đừng lấy làm tốc độ của giọng này
        for start, k in STARTED:
            if line.startswith(start):
                self.begin(k, now)
                break
        for rx, k in COUNTED:
            if m := rx.match(line):
                self.begin(k, now)
                s = self.steps[k]
                part = m[1] == "phần"  # "đang ghép phần 2/5": phần 2 mới bắt đầu, xong 1
                s.unit = "phần" if part else self.units[k]
                s.count(int(m[2]) - 1 if part else int(m[1]), int(m[m.lastindex]), now)
                if s.a >= s.b > 0:
                    s.end = s.end or now
        if line.startswith("TIENDO "):
            self.doing = line[7:].strip()

    def begin(self, k: str, now: float):
        s = self.steps[k]
        if not s.start:
            before = [self.steps[x].end for x in ("giong", "anh") if x in self.steps] if k == "hinh" else [0]
            s.start = max(before) if all(before) else now  # dòng đầu tiên có khi chỉ tới sau vài câu
        if k in ORDER:  # sang bước sau thì các bước trước đã xong. Dựng hình có thể chạy cùng lúc với đọc giọng và vẽ ảnh
            for x in ORDER[:ORDER.index(k)]:
                p = self.steps[x]
                p.end = p.end or now
            for x in ("giong", "anh"):
                p = self.steps.get(x)
                if p and not p.end and (k != "hinh" or not p.b):
                    p.end = now

    def text(self) -> str:
        out = []
        for k in ("anh", "giong", *ORDER):
            s = self.steps.get(k)
            if s and s.start and not s.end:
                out.append(("đang nén video" if k == "gui" and s.b else ("đang nén và gửi video" if self.long else "đang gửi video") if k == "gui" else f"đang {NAMES[k]}")
                           + (f" {s.a}/{s.b}" + ("" if k == "anh" else f" {s.unit}") if s.b else ""))
        if not out and self.steps["giong"].end and not self.steps["hinh"].start:
            return "đang dựng hình"  # máy đã bắt đầu, chưa xong mấy câu đầu nên chưa có số đếm
        return ", ".join(out) or self.doing

    def left(self, now: float) -> tuple:
        """(còn mấy giây, đã đủ cơ sở để nói ra chưa)"""
        s = self.steps
        voice = s["giong"].measured() if self.keys["giong"] in ("giong:zero", "giong:vieneu") and not self.bad else None
        if voice and not s["hinh"].start:  # máy này đọc giọng nhanh chậm hơn mức đoán bao nhiêu thì dựng hình cũng vậy
            for k in ("hinh", "tieng", "xuat"):
                if not s[k].known and not s[k].start:
                    s[k].guess = self.base[k] * min(4, max(.3, voice / self.base["giong"]))
        first = [x for x in (s["giong"], s.get("anh"), s["hinh"] if s["hinh"].start else None) if x]
        rest = [s[k] for k in ORDER if not (k == "hinh" and s["hinh"].start)]
        need = max(x.left(now) for x in first) + sum(x.left(now) for x in rest)
        shaky = sum(x.left(now) for x in (s["giong"], s.get("anh"), s["hinh"]) if x and not x.sure and not (x is s["hinh"] and voice))
        self.told = self.told or shaky < .15 * need + 20  # đã nói ra thì không quay lại "đang tính"
        return need, self.told

    def line(self, now: float) -> str:
        need, sure = self.left(now)
        spent = now - self.t0
        self.pct = max(self.pct, min(99, int(100 * spent / max(1, spent + need))))
        return f"{self.pct}|{round(need) if sure else ''}|{int(now)}|{self.text()}"

    def close(self, now: float) -> dict:
        """Xong video: thời gian từng bước, và nhớ tốc độ cho lần sau."""
        new, out = {}, {"tong": round(now - self.t0)}
        for k, s in self.steps.items():
            if not s.start:
                continue
            s.end = s.end or now
            took = s.end - s.start
            out[k] = round(took)
            if self.words >= 60 and took >= 2 and not (k == "giong" and self.bad):
                new[self.keys[k] + self.tail] = max(took, 1) / self.size(k, s.b)
        if self.rates:
            now_ = self.read()  # video khác có thể vừa ghi
            try:
                tmp = self.rates.with_name(f"{self.rates.name}.{os.getpid()}")
                tmp.write_text(json.dumps({**now_, **{k: round((v + now_[k]) / 2 if k in now_ else v, 5) for k, v in new.items()}}), encoding="utf-8")
                os.replace(tmp, self.rates)
            except OSError as e:
                print("Không ghi được tốc độ máy:", type(e).__name__, flush=True)
        return out


class Follow:
    """Đọc log của chính lần chạy này, có gì mới thì in dòng MARK."""

    def __init__(self, log: str, meter: Meter):
        self.f, self.meter, self.rest, self.said, self.when = open(log, "rb"), meter, b"", "", 0.0
        self.over = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def read(self) -> bool:
        lines = (self.rest + self.f.read()).split(b"\n")
        self.rest, news = lines.pop(), False
        for x in lines:
            x = x.decode("utf-8", "replace").strip()
            if x and not x.startswith((MARK, TIMES)):
                self.meter.feed(x, time.time())
                news = True
        return news

    def run(self):
        while not self.over.wait(1):
            try:
                now = time.time()
                if self.read() or now - self.when > 10:
                    line = self.meter.line(now)
                    head = line.split("|")
                    key = (head[0], head[3])
                    if key != self.said or now - self.when > 10:
                        self.said, self.when = key, now
                        print(MARK + line, flush=True)
            except Exception as e:  # thanh % hỏng thì video vẫn phải làm xong
                print("Lỗi thanh %:", type(e).__name__, str(e)[:200], flush=True)
                return

    def close(self, ok: bool):
        self.over.set()
        self.thread.join(5)
        try:
            self.read()
            if ok:
                print(TIMES + json.dumps(self.meter.close(time.time())), flush=True)
        except Exception as e:
            print("Lỗi thanh %:", type(e).__name__, str(e)[:200], flush=True)
        self.f.close()


def follow(job: dict, assets: str):
    """job: lựa chọn của local_run.py. Trả về None nếu không có log để đọc (chạy tay, GitHub Actions)."""
    log = os.environ.get("NHAT_KY")
    if not log:
        return None
    try:
        script = json.loads(job["topic"])
        style = script.get("style") or "2d"
        kind = "2d" if style == "2d" else ("audio-" + (job["nen"] if job.get("nen") not in ("", "que", None) else "que")) if script.get("audio") else style
        return Follow(log, Meter(script, kind, "vieneu" if job.get("tts_voice") in giong_that.VIENEU else job.get("tts_provider") or "edge", Path(assets, RATES)))
    except Exception as e:
        print("Không bật được thanh %:", type(e).__name__, str(e)[:200], flush=True)
        return None


def tail(path) -> str:
    """Phần cuối log, đủ để thấy các dòng mới nhất mà không đọc cả file."""
    try:
        with open(path, "rb") as f:
            f.seek(max(0, f.seek(0, 2) - 60000))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def last(text: str) -> str:
    """Dòng tiến độ mới nhất trong log; chưa có thanh % thì lấy dòng TIENDO thường."""
    lines = text.split("\n")[:-1]  # dòng cuối có thể mới ghi được một nửa
    return (next((x[len(MARK):].strip() for x in reversed(lines) if x.startswith(MARK)), "")
            or next((x[7:].strip() for x in reversed(lines) if x.startswith("TIENDO ")), ""))


def times(text: str) -> dict:
    """Mỗi bước mất bao lâu, từ log của một video đã xong."""
    x = next((x for x in reversed(text.split("\n")) if x.startswith(TIMES)), "")
    try:
        return clean_times(json.loads(x[len(TIMES):]))
    except ValueError:
        return {}


def clean_times(x) -> dict:
    return {k: int(v) for k, v in x.items() if k in ("tong", *NAMES) and isinstance(v, (int, float)) and v >= 0} if isinstance(x, dict) else {}


def parse(step: str) -> dict:
    """{"step": đang làm gì, "pct": 0-99, "left": còn mấy giây hoặc None, "at": tính lúc nào}"""
    m = re.fullmatch(r"(\d{1,2})\|(\d*)\|(\d*)\|(.*)", step or "", re.S)
    if not m:
        return {"step": step or "", "pct": 0, "left": None, "at": 0}
    return {"step": m[4], "pct": int(m[1]), "left": int(m[2]) if m[2] else None, "at": int(m[3] or 0)}


def spoken(sec: float) -> str:
    """Thời gian còn lại, nói tròn cho dễ nghe."""
    m = sec / 60
    if m < 1:
        return "chưa tới 1 phút"
    if m < 10:
        return f"khoảng {round(m)} phút"
    m = round(m / 5) * 5
    return f"khoảng {m} phút" if m < 60 else f"khoảng {m // 60} giờ" + (f" {m % 60} phút" if m % 60 else "")


def writing(log: Path, start: float) -> dict:
    """Truyện audio đang được viết: audio_story.generate in "Đã viết phần k/n" sau mỗi phần."""
    got = re.findall(r"^Đã viết phần (\d+)/(\d+)", tail(log), re.M)
    if not got:
        return {"step": "đang lập dàn ý và viết phần 1", "pct": 0, "left": None, "at": 0}
    k, n = map(int, got[-1])
    try:
        at = log.stat().st_mtime  # dòng cuối được ghi lúc nào
    except OSError:
        at = time.time()
    return {"step": f"đã viết {k}/{n} phần" + (", đang soát lại" if k == n else ""), "pct": min(97, int(100 * k / n)),
            "left": round((at - start) / k * (n - k)) or None, "at": int(at)}
