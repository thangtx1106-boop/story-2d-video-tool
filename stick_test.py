"""TẠM: thử AI viết thật + giọng Edge thật cho người que. Không vẽ ảnh, không gửi Telegram."""
import base64, json, os, subprocess, sys, tempfile, time
from pathlib import Path
import app, local_run
app.tg_send_message = lambda *a: print("TG:", a[2][:600])
job = local_run.build_job()
os.environ.update(LLM_API_KEY=job["api_key"], LLM_BASE_URL=job["base_url"], LLM_MODEL=job["model"])
local_run.use_store()
import stick_story, story_task
def no(*a, **k): raise RuntimeError("thử, không vẽ")
app.topapi_image = no
kind, topic, length, series = {
 "cong_so": ("que", "Nhân viên mới bị sếp giao deadline lúc 17:59 chiều thứ sáu, ai ngờ lật ngược thế cờ", "vua", None),
 "kinh_di": ("que", "Đêm nào 3 giờ sáng cũng có người gõ cửa phòng trọ số 404", "vua", {"past": []}),
 "dai": ("b1", "Nhân viên mới phát hiện công ty xoá sạch dấu vết một người", "10", None)}[sys.argv[1]]
t = time.time()
r = story_task.write({"topic": topic, "style": kind, "length": length, "series": series})
print(f"VIET {time.time()-t:.0f}s kieu {r['script']['style']} {len(r['script']['shots'])} cau, anh moi {r['new_images']}")
print("SCRIPT " + json.dumps(r["script"], ensure_ascii=False))
if sys.argv[1] == "cong_so":
    e = story_task.edit({"script": r["script"], "request": "câu 2: Lời thử của câu hai."})
    a, b = r["script"]["shots"], e["script"]["shots"]
    print("SUA giữ nguyên", sum(x == y for x, y in zip(a, b)), "/", len(a), "còn", len(b), "|", b[1]["text"], e["script"]["style"])
real = stick_story.voices
def voices(story, voice, wd, tts):
    t = time.time(); m = real(story, voice, wd, tts); print(f"GIONG {time.time()-t:.0f}s")
    if len(m) < 80:
        for i in range(len(m)):
            print("VOICE", i, base64.b64encode(Path(wd, f"shot_{i:02d}", "voice.mp3").read_bytes()).decode())
        print("MARKS " + json.dumps(m, ensure_ascii=False))
    return m
stick_story.voices = voices
def send(tok, chat, path, cap):
    print("VIDEO", cap)
    print(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,duration,width,height", "-of", "csv", path], capture_output=True, text=True).stdout)
app.tg_send_video = send
t = time.time()
app.run_story_job({**job, "topic": json.dumps(r["script"], ensure_ascii=False), "voice": "vi-VN-NamMinhNeural"}, [], "", "auto", t)
print(f"DUNG {time.time()-t:.0f}s")
import resource
print("RAM", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024)
# lần 2
# lần 3
