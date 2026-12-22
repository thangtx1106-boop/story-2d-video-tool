"""Giọng đọc giống người thật cho cả truyện: ZeroTTS (mã nguồn mở, giấy phép MIT, chạy ngay trên máy, không cần key).

app.story_voices gọi read_story() một lần cho cả truyện. Việc đọc chạy ở tiến trình riêng (python giong_that.py việc.json)
để trả lại khoảng 1,5 GB RAM trước khi dựng hình. Lần chạy đầu tải khoảng 900 MB từ Hugging Face vào HF_HOME.
"""

import json
import os
import re
import subprocess
import sys

VOICES = {"kimoanh": ("Kim Oanh", "female"), "quangminh": ("Quang Minh", "male")}  # giọng người dùng chọn 22/12/2026
OTHERS = {"female": ("maichi", "baotrang", "hamy"), "male": ("giahuy", "tiendat", "huuduc")}  # cho nhân vật trong truyện
SR = 48000

# Nhấn nhá thêm vào giọng đọc: (độ trầm bổng, nâng/hạ giọng theo nửa cung, tốc độ, to nhỏ dB, kéo dài chỗ ngắt)
EMOTION = {
    "normal": (1.0, 0.0, 1.0, 0.0, 1.15),
    "angry": (1.15, 1.0, 1.08, 2.0, 1.0),
    "shock": (1.2, 1.8, 1.04, 1.5, 1.2),
    "sad": (0.95, -1.0, 0.91, -1.5, 1.5),
}
LIFT = {"kimoanh": 1.2, "maichi": 1.15, "hamy": 1.15}  # giọng nữ đọc đều hơn giọng nam nên tăng trầm bổng thêm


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


def express(x, voice: str, emotion: str):
    """Nhấn nhá theo cảm xúc: trầm bổng rõ hơn, buồn thì chậm và trầm, giật mình thì cao giọng, ngắt hơi lâu hơn."""
    import numpy as np
    import parselmouth
    from parselmouth.praat import call

    wide, up, speed, db, rest = EMOTION.get(emotion, EMOTION["normal"])
    wide *= LIFT.get(voice, 1.0)
    x = np.asarray(x, "float64")
    if wide != 1 or up or speed != 1:
        man = call(parselmouth.Sound(x, SR), "To Manipulation", 0.01, 70, 500)
        tier = call(man, "Extract pitch tier")
        n = call(tier, "Get number of points")
        pts = [(call(tier, "Get time from index", i), call(tier, "Get value at index", i)) for i in range(1, n + 1)]
        if len(pts) > 5:
            mid = float(np.median([f for _, f in pts]))
            new = call("Create PitchTier", "p", 0, len(x) / SR)
            for t, f in pts:
                st = float(np.clip(12 * np.log2(f / mid), -9, 9)) * wide + up
                call(new, "Add point", t, mid * 2 ** (st / 12))
            call([new, man], "Replace pitch tier")
        if speed != 1:
            dur = call("Create DurationTier", "d", 0, len(x) / SR)
            call(dur, "Add point", 0, 1 / speed)
            call([dur, man], "Replace duration tier")
        x = call(man, "Get resynthesis (overlap-add)").values[0]
    out, last = [], 0
    for a, b in quiet_gaps(x):
        m = (a + b) // 2
        out += [x[last:m], np.zeros(int(min((b - a) * (rest - 1), 0.35 * SR)))]
        last = m
    x = np.concatenate([*out, x[last:]])
    on = np.abs(x) > np.abs(x).max() * 0.05
    x *= 0.12 / max(float(np.sqrt((x[on] ** 2).mean())), 1e-6) * 10 ** (db / 20)  # các giọng to bằng nhau
    return x.astype("float32")


def speak(tts, text: str, voice: str, emotion: str):
    """Đọc một câu. Máy thỉnh thoảng đọc cụt hoặc lan man: thấy dài ngắn bất thường thì đọc lại."""
    import numpy as np

    say, want = spoken(text), 0.23 * syllables(spoken(text)) + 0.25
    best, off = None, 0
    for _ in range(4):
        x = trim(tts.synthesize(say, voice=voice).reshape(-1))
        rest = sum(b - a for a, b in quiet_gaps(x))
        d = abs(np.log(max(len(x) - rest, 1) / SR / want))
        if best is None or d < off:
            best, off = x, d
        if off < 0.55:
            break
    if off >= 0.55:
        print(f"Câu đọc dài ngắn lạ (lệch {off:.1f}): {text[:60]}", flush=True)
    return express(best, voice, emotion)


def cast_voices(story: dict, narrator: str) -> dict:
    """{người nói: giọng}. Nhân vật khác giới với người kể dùng giọng còn lại, những người khác mỗi người một giọng."""
    out, used = {"narrator": narrator}, {narrator}
    talks = {s.get("speaker") for s in story["shots"]}
    for c in story.get("characters") or []:
        if c.get("name") not in talks:
            continue
        g = "female" if c.get("gender") == "female" else "male"
        pool = [v for v, (_, vg) in VOICES.items() if vg == g] + list(OTHERS[g])
        try:
            if int(c.get("age")) >= 55 and g == "male":
                pool.insert(0, "huuduc")
        except (TypeError, ValueError):
            pass
        out[c["name"]] = next((v for v in pool if v not in used), pool[-1])
        used.add(out[c["name"]])
    return out


def read_story(story: dict, narrator: str, workdir: str) -> list:
    """Đọc mọi câu vào workdir/shot_XX/voice.mp3. Trả về mốc chữ rỗng: phụ đề căn theo tiếng thật."""
    who = cast_voices(story, narrator)
    lines = []
    for i, s in enumerate(story["shots"]):
        d = os.path.join(workdir, f"shot_{i:02d}")
        os.makedirs(d, exist_ok=True)
        lines.append({"text": s["voice_text"], "emotion": s.get("emotion") or "normal", "out": os.path.join(d, "voice.mp3"),
                      "voice": who.get(s.get("speaker") or "narrator", narrator)})
    task = os.path.join(workdir, "giong.json")
    with open(task, "w", encoding="utf-8") as f:
        json.dump(lines, f, ensure_ascii=False)
    r = subprocess.run([sys.executable, os.path.abspath(__file__), task], stderr=subprocess.PIPE, text=True,
                       timeout=1200 + 20 * len(lines))
    if r.returncode or any(not os.path.exists(x["out"]) for x in lines):
        raise RuntimeError((r.stderr or "").strip()[-300:] or f"mã {r.returncode}")
    return [[] for _ in lines]


def main(task: str):
    import time
    from concurrent.futures import ThreadPoolExecutor

    import soundfile as sf
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from zerotts import ZeroTTS

    with open(task, encoding="utf-8") as f:
        lines = json.load(f)
    cores = os.cpu_count() or 1
    t0 = time.time()
    tts = ZeroTTS.from_pretrained("zeroweight-ai/ZeroTTS", intra_op_num_threads=min(2, cores))
    print(f"Giọng ZeroTTS: nạp xong sau {time.time() - t0:.0f}s", flush=True)
    done = []

    def one(x):
        wav = x["out"] + ".wav"
        sf.write(wav, speak(tts, x["text"], x["voice"], x["emotion"]), SR)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-af", "alimiter=limit=0.95:level=0",
                        "-ar", "44100", "-b:a", "160k", x["out"]], check=True)
        os.remove(wav)
        done.append(1)
        if len(done) % 10 == 0 or len(done) == len(lines):
            print(f"Đã đọc {len(done)}/{len(lines)} câu, {time.time() - t0:.0f}s", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, cores // 2)) as ex:  # hai câu cùng lúc nhanh hơn một câu dùng cả 4 nhân
        list(ex.map(one, lines))


if __name__ == "__main__":
    main(sys.argv[1])
