"""Giọng đọc giống người thật cho cả truyện: ZeroTTS (mã nguồn mở, giấy phép MIT, chạy ngay trên máy, không cần key).
Giọng kể Trúc Ly là giọng có sẵn của VieNeu-TTS v3 Turbo (Apache-2.0), cũng chạy trên máy, tải thêm khoảng 600 MB lần đầu.

app.story_voices gọi read_story() một lần cho cả truyện. Việc đọc chạy ở tiến trình riêng (python giong_that.py việc.json)
để trả lại khoảng 1,5 GB RAM trước khi dựng hình. Lần chạy đầu tải khoảng 900 MB từ Hugging Face vào HF_HOME.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time

# Giọng kể: (tên, giới tính). Hai giọng đầu là giọng tự động; giọng nào chọn được ở đâu thì xem VOICES, AUDIO_VOICES trong vps_bot.py
VOICES = {"kimoanh": ("Kim Oanh", "female"), "maichi": ("Mai Chi", "female"), "hamy": ("Hà My", "female"), "baotrang": ("Bảo Trang", "female"),
          "trucly": ("Trúc Ly", "female"), "doantrang": ("Đoan Trang", "female"),
          "quangminh": ("Quang Minh", "male"), "huuduc": ("Hữu Đức", "male"), "adam": ("Adam", "male"), "quoctuan": ("Quốc Tuấn", "male"), "giahuy": ("Gia Huy", "male"), "tiendat": ("Tiến Đạt", "male")}
OTHERS = {"female": ("maichi", "baotrang", "hamy"), "male": ("giahuy", "tiendat", "huuduc")}  # cho nhân vật trong truyện
VIENEU = {"trucly": ("Trúc Ly", "Mai Anh"), "doantrang": ("Đoan Trang", "Đoan Trang"), "quoctuan": ("Quốc Tuấn", "Quốc Tuấn"),
          "adam": ("Adam bựa", "Thiền Tâm Đức")}  # (chất giọng, cách đọc mượn của giọng lên xuống nhiều hơn); giọng của VieNeu, chỉ để kể chuyện
QUICK = {"trucly", "doantrang", "quoctuan", "adam"}
PACE = {"doantrang": 1.2}      # tăng tốc sau khi đọc, đúng như mẫu người dùng đã chọn
BREATH = 0.3                   # chỗ nghỉ dài nhất trong câu (giây) của các giọng đọc nhanh
# Nhấn nhá trong câu cho giọng đọc nhanh: chữ cần nhấn, và chỗ nên dừng một nhịp trước khi nói điều bất ngờ
STRESS = r"không ai|không thể|không hề|không tin|chưa bao giờ|chưa từng|duy nhất|chỉ|chính|tất cả|rất|quá|cực kỳ|vô cùng|hoàn toàn|ngay|mãi mãi|hoá ra|hóa ra|thì ra|bất ngờ|đột nhiên|bỗng|sự thật"
HOLD = r"(?<!\w)(hoá ra|hóa ra|thì ra|nào ngờ|không ngờ|đột nhiên|bỗng nhiên|sự thật là|vậy mà|thế nhưng)(?= \w)"
PER_MINUTE = {"trucly": 230, "doantrang": 235, "quoctuan": 240, "adam": 225, "toi": 165}  # số tiếng mỗi phút của truyện audio đọc bằng giọng này, giọng khác khoảng 200
OWN_ENV = "GIONG_TOI"           # đường dẫn file giọng của chủ máy (giong_toi.py), có file thì có thêm giọng "toi"
SR = 48000

# Nhấn nhá thêm vào giọng đọc: (độ trầm bổng, nâng/hạ giọng theo nửa cung, tốc độ, to nhỏ dB, kéo dài chỗ ngắt)
EMOTION = {
    "normal": (1.0, 0.0, 1.0, 0.0, 1.15),
    "angry": (1.15, 1.0, 1.08, 2.0, 1.0),
    "shock": (1.2, 1.8, 1.04, 1.5, 1.2),
    "sad": (0.95, -1.0, 0.91, -1.5, 1.5),
}
LIFT = {"kimoanh": 1.2, "trucly": 1.3, "maichi": 1.15, "hamy": 1.15, "toi": 1.2}  # giọng nữ đọc đều hơn giọng nam nên tăng trầm bổng thêm
# Bản thu của chủ máy hơi khàn và tối tiếng: bớt ù, thêm độ rõ (cùng với smooth())
CLEAR = "highpass=f=75,equalizer=f=280:t=q:w=1:g=-2.5,equalizer=f=3200:t=q:w=0.8:g=5,treble=g=3:f=7000,deesser=i=0.3,"


HERE = os.path.dirname(os.path.abspath(__file__))
# Tiếng thu từ người thật (tieng/NGUON.md): giọng máy chỉ đọc được chữ "ha ha", "hu hu" chứ không cười, khóc thật
SOUNDS = {
    "cuoi": r"bật cười|phá lên cười|cười (?:phá|ha hả|ha ha|lớn|to|vang|sằng sặc|nghiêng ngả|như nắc nẻ|khúc khích|giòn)",
    "khoc": r"(?:bật|oà|òa|gào|vỡ oà|vỡ òa) khóc|khóc (?:nức|oà|òa|nấc|lớn|to|ầm|thành tiếng|như mưa|không thành tiếng)|nức nở|khóc rồi|sụt sùi",
    "tho": r"thở dài|thở hắt",
}
SAID = {"cuoi": r"(?:ha|há|hi|hí|hê|he)(?:[\s,.\-]*(?:ha|há|hả|hi|hí|hê|he))+", "khoc": r"(?:hu|hức)(?:[\s,.\-]*(?:hu|hức))+",
        "tho": r"(?:haiz+|hầy+|hazz+)"}
NOT = r"(?:không|chẳng|chả|đừng|chưa|nín|ngừng|thôi|muốn|suýt|nhịn|dám|được)(?:\s+\w+)?\s*$"
MEN, WOMEN = ("anh", "ông", "bố", "cha", "chú", "cậu", "hắn", "chồng", "thằng", "gã"), ("cô", "chị", "mẹ", "má", "bà", "dì", "vợ", "nàng", "con bé")


def use_own():
    VOICES.pop("toi", None)
    VIENEU.pop("toi", None)
    path = os.environ.get(OWN_ENV)
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            own = json.load(f)
        VOICES["toi"] = ("của tôi", own["gioi"])
        VIENEU["toi"] = own  # lúc đọc mới đổi thành mảng số, xem main()


use_own()


def human_sound(text: str, speaker: str, characters: list, narrator: str):
    """(loại tiếng, nu | nam, số chữ cười/khóc ở đầu câu không cần đọc, tiếng vang lên sau chữ thứ mấy) hoặc None."""
    low = text.lower()
    sex = {c.get("name"): "nu" if c.get("gender") == "female" else "nam" for c in characters}
    own = sex.get(speaker) or ("nu" if VOICES[narrator][1] == "female" else "nam")
    for kind, pat in SAID.items():
        m = re.match(rf"\W*{pat}(?!\w)[\s,.!?…\-\"”]*", low)
        if m:
            n = len(text[:m.end()].split())
            return kind, own, n, n
    for kind, pat in SOUNDS.items():
        m = re.search(rf"(?<!\w)(?:{pat})(?!\w)", low)
        if not m or re.search(NOT, low[:m.start()]):
            continue
        before, near = re.split(r"[.!?…]", low[:m.start()])[-1], []
        before = re.sub(rf"(?<!\w)({'|'.join(MEN + WOMEN)}) (?:tôi|mình|em)(?!\w)", r"\1", before)  # "bố tôi" là bố
        for words, g in ((MEN, "nam"), (WOMEN, "nu"), *(((n.lower(),), g) for n, g in sex.items() if n), (("tôi", "mình"), own)):
            near += [(x.start(), g) for w in words for x in re.finditer(rf"(?<!\w){re.escape(w)}(?!\w)", before)]
        upto = len(low[:m.end()].split())
        if not near:
            return kind, own, 0, upto
        # "Lan nhìn Minh rồi bật khóc": Lan khóc; "Lan thấy Minh bật khóc": Minh khóc
        then = re.search(r"(?:,|(?<!\w)(?:rồi|và|liền|thì|mà))[^,]*$", before[max(near)[0]:])
        return kind, (min(near) if then else max(near))[1], 0, upto
    return None


def add_sound(path: str, clip: str, text: str, skip: int, upto: int, has_voice: bool) -> list:
    """Ghép tiếng thật vào câu đã đọc: "ha ha" ở đầu câu thì trước lời đọc, còn lại thì ngay sau. Trả về mốc từng chữ."""
    import app

    words, wait = text.split(), app.media_duration(clip) - 0.15
    if not has_voice:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", clip, "-ar", "44100", "-b:a", "160k", path], check=True)
        return [{"text": w, "start": i * wait / len(words), "end": (i + 1) * wait / len(words)} for i, w in enumerate(words)]
    marks = app.words_from_audio(" ".join(words[skip:]), app.audio_envelope(path))
    talk = app.media_duration(path)
    tmp = path + ".mix.mp3"
    cut = None if skip else next((i + 1 for i, w in enumerate(words[:-1]) if i + 1 >= upto and re.search(r"[.!?…]\W*$", w)), None)
    if cut:  # còn câu nữa phía sau: chèn tiếng vào chỗ ngắt giữa hai câu
        env, near = app.audio_envelope(path), int(50 * (marks[cut - 1]["end"] + marks[cut]["start"]))
        lo, hi = max(0, near - 60), min(len(env), near + 60)
        runs = [(sum(env[k:k + 12]), abs(k + 6 - near), k + 6) for k in range(lo, max(lo + 1, hi - 12))]
        at = min(runs)[2] / 100
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-i", clip, "-filter_complex",
                        "[0:a]aresample=44100,aformat=channel_layouts=mono,asplit[x][y];"
                        f"[x]atrim=0:{at}[a];[y]atrim={at},asetpts=PTS-STARTPTS[c];"
                        "[1:a]aresample=44100,aformat=channel_layouts=mono[b];[a][b][c]concat=n=3:v=0:a=1",
                        "-ar", "44100", "-b:a", "160k", tmp], check=True)
        os.replace(tmp, path)
        more = wait + 0.15
        return [m if i < cut else {**m, "start": m["start"] + more, "end": m["end"] + more} for i, m in enumerate(marks)]
    late = [int(wait * 1000), 0] if skip else [0, int(max(0.0, talk - 0.1) * 1000)]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-i", clip, "-filter_complex",
                    f"[0:a]aresample=44100,aformat=channel_layouts=mono,adelay={late[0]}[a];"
                    f"[1:a]aresample=44100,aformat=channel_layouts=mono,adelay={late[1]}[b];"
                    "[a][b]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95:level=0",
                    "-ar", "44100", "-b:a", "160k", tmp], check=True)
    os.replace(tmp, path)
    if skip:
        marks = [{**m, "start": m["start"] + wait, "end": m["end"] + wait} for m in marks]
        marks = [{"text": w, "start": i * wait / skip, "end": (i + 1) * wait / skip} for i, w in enumerate(words[:skip])] + marks
    return marks


def syllables(text: str) -> int:
    return len(re.findall(r"\w+", text)) + sum(max(0, len(n) - 1) for n in re.findall(r"\d+", text))


def spoken(text: str) -> str:
    """Chữ đưa cho máy đọc: số, ngày giờ thành chữ; dấu câu chỉ còn những dấu máy hiểu."""
    from zerotts import normalize_vi_text
    from zerotts.chunking import normalize_punctuation

    text = re.sub(r"[\"“”«»*_#()\[\]]", " ", text).replace("…", "...").replace("—", ", ").replace("–", ", ")
    text = re.sub(r"\s+", " ", normalize_punctuation(normalize_vi_text(text))).strip()
    return text if text[-1:] in ".!?" else text.rstrip(" ,:;-") + "."


def quiet_gaps(x, least: float = 0.15) -> list:
    """[(đầu, cuối)] các chỗ ngắt hơi giữa câu, tính bằng mẫu âm thanh."""
    import numpy as np

    hop = SR // 100
    n = len(x) // hop
    if n < 3:
        return []
    env = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(1))
    loud = np.flatnonzero(env > max(env.max() * 0.03, 1e-4))
    return [(int(a + 1) * hop, int(b) * hop) for a, b in zip(loud[:-1], loud[1:]) if (b - a - 1) * 0.01 >= least]


def trim(x):
    import numpy as np

    loud = np.flatnonzero(np.abs(x) > max(np.abs(x).max() * 0.02, 1e-4))
    return x[max(0, loud[0] - SR // 16): loud[-1] + SR // 12] if len(loud) else x


def stressed(x, text: str) -> list:
    """Chỗ (giây) của các chữ cần nhấn, tối đa 2 chữ một câu: ước theo số tiếng đứng trước, bỏ qua các chỗ nghỉ."""
    words = [w for w in text.split() if re.search(r"\w", w)]
    low, gaps = " ".join(words).lower(), quiet_gaps(x)
    talk = len(x) - sum(b - a for a, b in gaps)
    out = []
    for m in list(re.finditer(rf"(?<!\w)(?:{STRESS})(?!\w)", low))[:2]:
        first, size = len(low[:m.start()].split()), len(m.group().split())
        at = (first + size / 2) / max(len(words), 1) * talk
        for a, b in gaps:
            if a > at:
                break
            at += b - a
        out.append(at / SR)
    return out


def express(x, voice: str, emotion: str, text: str = ""):
    """Nhấn nhá theo cảm xúc: trầm bổng rõ hơn, buồn thì chậm và trầm, giật mình thì cao giọng, ngắt hơi lâu hơn."""
    import numpy as np
    import parselmouth
    from parselmouth.praat import call

    if emotion == "ban":  # lời bán hàng: giữ nguyên giọng gốc, chỉ cho các câu to bằng nhau. Nâng giọng theo từng câu làm giọng khè và mỗi câu một kiểu
        x = np.asarray(x, "float64")
        on = np.abs(x) > np.abs(x).max() * 0.05
        return (x * 0.12 / max(float(np.sqrt((x[on] ** 2).mean())), 1e-6)).astype("float32")
    wide, up, speed, db, rest = EMOTION.get(emotion, EMOTION["normal"])
    wide *= LIFT.get(voice, 1.0)
    quick = voice in QUICK
    x = np.asarray(x, "float64")
    marks = stressed(x, text) if quick else []
    end, ask = len(x) / SR, quick and text.rstrip(" \"”»").endswith("?")

    def near(t: float) -> float:
        """1 ở giữa chữ cần nhấn, về 0 cách đó khoảng 0,3 giây."""
        return max((float(np.exp(-((t - m) / 0.14) ** 2)) for m in marks), default=0.0)

    if wide != 1 or up or speed != 1:
        man = call(parselmouth.Sound(x, SR), "To Manipulation", 0.01, 70, 500)
        tier = call(man, "Extract pitch tier")
        n = call(tier, "Get number of points")
        pts = [(call(tier, "Get time from index", i), call(tier, "Get value at index", i)) for i in range(1, n + 1)]
        if len(pts) > 5:
            mid = float(np.median([f for _, f in pts]))
            new = call("Create PitchTier", "p", 0, len(x) / SR)
            for t, f in pts:
                st = float(np.clip(12 * np.log2(f / mid), -9, 9)) * wide + up + 1.5 * near(t)
                if ask:
                    st += 2.0 * float(np.clip((t - end + 0.5) / 0.5, 0, 1))  # câu hỏi lên giọng ở cuối
                call(new, "Add point", t, mid * 2 ** (st / 12))
            call([new, man], "Replace pitch tier")
        if speed != 1 or quick:
            dur = call("Create DurationTier", "d", 0, len(x) / SR)
            call(dur, "Add point", 0, 1 / speed)
            if quick:  # chữ cần nhấn đọc chậm lại một chút, cuối câu ngân nhẹ
                for t in np.arange(0.05, end, 0.05):
                    call(dur, "Add point", float(t), (1 + 0.15 * near(t) + 0.1 * float(np.clip((t - end + 0.35) / 0.35, 0, 1))) / speed)
            call([dur, man], "Replace duration tier")
        x = call(man, "Get resynthesis (overlap-add)").values[0]
    if quick:  # chữ mạnh mạnh hơn, chữ nhẹ nhẹ hơn: nới độ to nhỏ thêm một phần tư
        w = int(0.12 * SR)
        loud = np.sqrt(np.convolve(x ** 2, np.hanning(w) / np.hanning(w).sum(), "same")) + 1e-6
        x = x * np.clip(loud / np.percentile(loud, 75), 0.25, 2) ** 0.25
    out, last = [], 0
    for a, b in quiet_gaps(x):
        m = (a + b) // 2
        if quick:
            half = min(b - a, int(BREATH * rest * SR)) // 2
            out.append(x[last:a + half])
            last = b - half
            continue
        out += [x[last:m], np.zeros(int(min((b - a) * (rest - 1), 0.35 * SR)))]
        last = m
    x = np.concatenate([*out, x[last:]])
    on = np.abs(x) > np.abs(x).max() * 0.05
    x *= 0.12 / max(float(np.sqrt((x[on] ** 2).mean())), 1e-6) * 10 ** (db / 20)  # các giọng to bằng nhau
    return x.astype("float32")


LIVELY = {"adam": (156, 1.35, 1.6)}  # lời bán hàng: (cao độ giữa của giọng, nới lên xuống, nâng nửa cung), theo nhịp mẫu người dùng gửi. Mọi câu dùng chung một mốc để cả bài là một giọng


def smooth(x, up: float = 1.0, near: float = 0.025, mid: float = 0, wide: float = 1.0):
    """Dựng lại giọng với cao độ trơn và cao hơn `up` nửa cung (một phím đàn): bớt rung, bớt khàn. Có mid thì nới lên xuống quanh mốc đó."""
    import numpy as np
    import parselmouth
    from parselmouth.praat import call

    man = call(parselmouth.Sound(x.astype("float64"), SR), "To Manipulation", 0.01, 65, 400 if near < 0.025 else 350)
    tier = call(man, "Extract pitch tier")
    n = call(tier, "Get number of points")
    if n < 5:
        return x
    at = np.array([call(tier, "Get time from index", i) for i in range(1, n + 1)])
    hz = np.array([call(tier, "Get value at index", i) for i in range(1, n + 1)])
    new = call("Create PitchTier", "p", 0, len(x) / SR)
    for t in at:
        f = float(np.median(hz[np.abs(at - t) <= near]))
        if mid:
            f = mid * 2 ** (float(np.clip(12 * np.log2(f / mid), -9, 9)) * wide / 12)
        call(new, "Add point", t, f * 2 ** (up / 12))
    call([new, man], "Replace pitch tier")
    return call(man, "Get resynthesis (overlap-add)").values[0].astype("float32")


def speak(tts, text: str, voice: str, emotion: str):
    """Đọc một câu. Máy thỉnh thoảng đọc cụt hoặc lan man: thấy dài ngắn bất thường thì đọc lại."""
    import numpy as np

    if voice in VIENEU:  # có bộ đổi số, ngày giờ thành chữ riêng
        say = re.sub(r"\s+", " ", re.sub(r"[\"“”«»*_#()\[\]]", " ", text)).strip()
        if voice in QUICK:
            say = re.sub(HOLD, r"\1,", say, flags=re.I)
        more = {"temperature": 0.5} if emotion == "ban" else {}  # bớt ngẫu nhiên cho các câu giống giọng nhau
        read, want = lambda: tts.infer(say, voice=VIENEU[voice], **more), (0.25 if voice == "toi" else 0.19) * syllables(spoken(text)) + 0.2
    else:
        say = spoken(text)
        read, want = lambda: tts.synthesize(say, voice=voice), 0.23 * syllables(say) + 0.25
    best, off = None, 0
    for _ in range(4):
        x = trim(np.asarray(read()).reshape(-1))
        rest = sum(b - a for a, b in quiet_gaps(x))
        d = abs(np.log(max(len(x) - rest, 1) / SR / want))
        if best is None or d < off:
            best, off = x, d
        if off < 0.55:
            break
    if off >= 0.55:
        print(f"Câu đọc dài ngắn lạ (lệch {off:.1f}): {text[:60]}", flush=True)
    out = express(best, voice, emotion, text)
    if voice == "adam":  # giọng gốc hơi khè: làm trơn
        mid, wide, up = LIVELY["adam"] if emotion == "ban" else (0, 1.0, 0.0)
        return smooth(out, up, 0.02, mid, wide)
    return smooth(out) if voice == "toi" else out


def cast_voices(story: dict, narrator: str) -> dict:
    """{người nói: giọng}. Nhân vật khác giới với người kể dùng giọng còn lại, những người khác mỗi người một giọng."""
    out, used = {"narrator": narrator}, {narrator}
    talks = {s.get("speaker") for s in story["shots"]}
    for c in story.get("characters") or []:
        if c.get("name") not in talks:
            continue
        g = "female" if c.get("gender") == "female" else "male"
        pool = [v for v, (_, vg) in VOICES.items() if vg == g and v not in OTHERS[g] and v not in VIENEU] + list(OTHERS[g])
        try:
            if int(c.get("age")) >= 55 and g == "male":
                pool.insert(0, "huuduc")
        except (TypeError, ValueError):
            pass
        out[c["name"]] = next((v for v in pool if v not in used), next(v for v in reversed(pool) if v != narrator))
        used.add(out[c["name"]])
    return out


def read_lines(lines: list, workdir: str, before: int = 0, total: int = 0):
    """Đọc các câu của một bộ giọng ở tiến trình riêng. before, total: đã đọc mấy câu, cả truyện mấy câu (để in ra log)."""
    k = max(1, min(int(os.environ.get("GIONG_TIEN_TRINH") or 1), len(lines)))  # máy nhiều nhân: chia câu cho vài tiến trình
    procs, errors, end = [], [], time.time() + 1200 + 20 * len(lines)
    try:
        for j in range(k):
            task, err = os.path.join(workdir, f"giong{j}.json"), tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")
            with open(task, "w", encoding="utf-8") as f:
                json.dump(lines[j::k], f, ensure_ascii=False)
            errors.append(err)
            procs.append(subprocess.Popen([sys.executable, os.path.abspath(__file__), task, str(before), str(total)], stderr=err))
        codes = [p.wait(timeout=max(1, end - time.time())) for p in procs]
        texts = [(e.seek(0), e.read())[1] for e in errors]
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.wait()
        for e in errors:
            e.close()
    if any(codes) or any(x["text"] and not os.path.exists(x["out"]) for x in lines):
        raise RuntimeError(next((t.strip()[-300:] for c, t in zip(codes, texts) if c and t.strip()), "") or f"mã {codes}")


def read_story(story: dict, narrator: str, workdir: str) -> list:
    """Đọc mọi câu vào workdir/shot_XX/voice.mp3. Trả về mốc chữ của câu có tiếng cười, khóc, thở dài;
    câu khác để rỗng, phụ đề căn theo tiếng thật."""
    who = cast_voices(story, narrator)
    lines, sounds, last, used = [], {}, {}, {}
    for i, s in enumerate(story["shots"]):
        d = os.path.join(workdir, f"shot_{i:02d}")
        os.makedirs(d, exist_ok=True)
        text = s["voice_text"]
        hit = human_sound(text, s.get("speaker") or "narrator", story.get("characters") or [], narrator)
        if hit and i - last.get(hit[0], -9) > 3:  # cùng một tiếng không lặp lại sát nhau
            kind, sex, skip, upto = hit
            clips = sorted(f for f in os.listdir(os.path.join(HERE, "tieng")) if f.startswith(f"{kind}_{sex}_"))
            if clips:
                last[kind], used[kind, sex] = i, used.get((kind, sex), -1) + 1
                sounds[i] = (os.path.join(HERE, "tieng", clips[used[kind, sex] % len(clips)]), skip, upto)
                text = " ".join(text.split()[skip:])
        lines.append({"text": text, "emotion": s.get("emotion") or "normal", "out": os.path.join(d, "voice.mp3"),
                      "voice": who.get(s.get("speaker") or "narrator", narrator)})
    before = 0
    for vieneu in (False, True):  # mỗi bộ giọng chạy riêng, xong bộ này mới tới bộ kia, cho đỡ tốn RAM
        if part := [x for x in lines if x["text"] and (x["voice"] in VIENEU) == vieneu]:
            read_lines(part, workdir, before, sum(bool(x["text"]) for x in lines) if len(part) < len(lines) else 0)
            before += len(part)
    marks = [[] for _ in lines]
    for i, (clip, skip, upto) in sounds.items():
        try:
            marks[i] = add_sound(lines[i]["out"], clip, story["shots"][i]["voice_text"], skip, upto, bool(lines[i]["text"]))
        except Exception as e:
            if not lines[i]["text"]:
                raise
            print(f"Không ghép được tiếng {os.path.basename(clip)}: {type(e).__name__}: {str(e)[:200]}", flush=True)
    return marks


def main(task: str, before: int = 0, total: int = 0):
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np
    import soundfile as sf
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

    with open(task, encoding="utf-8") as f:
        lines = [x for x in json.load(f) if x["text"]]
    if not lines:
        return
    cores = int(os.environ.get("GIONG_LUONG") or os.environ.get("SONG_SONG") or 0) or os.cpu_count() or 1
    # Đo trên 4 nhân: 4 câu cùng lúc, mỗi câu một nhân, nhanh gấp khoảng 1,4 lần 2 câu mỗi câu 2 nhân. Máy nhiều nhân chưa đo nên giữ như cũ.
    each = 1 if cores <= 4 else 2
    t0 = time.time()
    if lines[0]["voice"] in VIENEU:  # đo trên 4 nhân: đọc lần lượt, mỗi câu dùng hết nhân, nhanh gần gấp đôi chia ra nhiều tiến trình
        from vieneu import Vieneu
        each, workers = min(cores, 8), 1
        tts = Vieneu(backend="onnx", threads=each)
        for v, name in VIENEU.items():
            if isinstance(name, tuple):
                VIENEU[v] = {"speaker_emb": tts._preset_voices[name[0]]["speaker_emb"], "codes": tts._preset_voices[name[1]]["codes"]}
        if "toi" in VIENEU:
            own = VIENEU["toi"]
            VIENEU["toi"] = {"speaker_emb": np.array(own["emb"], "float32"), "codes": np.array(own["codes"], "int64")}
    else:
        from zerotts import ZeroTTS
        workers = max(1, cores // each)
        tts = ZeroTTS.from_pretrained("zeroweight-ai/ZeroTTS", intra_op_num_threads=each)
    print(f"Giọng {'VieNeu' if lines[0]['voice'] in VIENEU else 'ZeroTTS'}: nạp xong sau {time.time() - t0:.0f}s", flush=True)
    done, total = [], total or len(lines)

    def one(x):
        wav = x["out"] + ".wav"
        sf.write(wav, speak(tts, x["text"], x["voice"], x["emotion"]), SR)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-af", (CLEAR if x["voice"] == "toi" else f"atempo={PACE[x['voice']]}," if x["voice"] in PACE else "") + "alimiter=limit=0.95:level=0",
                        "-ar", "44100", "-b:a", "160k", x["out"]], check=True)
        os.remove(wav)
        done.append(1)
        if len(done) % 10 == 0 or len(done) == len(lines):
            print(f"Đã đọc {before + len(done)}/{total} câu, {time.time() - t0:.0f}s", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(one, lines))


if __name__ == "__main__":
    main(sys.argv[1], *map(int, sys.argv[2:]))
