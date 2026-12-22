import base64, io, asyncio, json, os
from pathlib import Path
import local_run as L, app
from PIL import Image
L.setup()
def out(name, b):
    s = base64.b64encode(b).decode()
    print(f"@@F {name} {len(s)}")
    for i in range(0, len(s), 4000): print("@@D " + s[i:i+4000])
    print("@@E")
def webp(p, q=88, mx=1100):
    im = Image.open(p); im.thumbnail((mx, mx*2)); b = io.BytesIO(); im.save(b, "WEBP", quality=q); return b.getvalue()
A = Path(L.ASSETS)
for cid, m in app.chars_store.items():
    print("CHAR", cid, {k: m.get(k) for k in ("name", "gender", "age", "poses", "status")})
    for f in sorted((A/"ai_chars"/cid).glob("*.png")):
        if ".raw" in f.name or f.stem == "talk": continue
        out(f"{m.get('name')}_{cid}/{f.stem}.webp", webp(f))
for i, f in enumerate(sorted((A/"bg_tp").glob("*.png"))[:8]):
    out(f"bg/{f.stem}.webp", webp(f, 80, 1080))
for f in sorted((A/"shots").glob("*.jpg"))[:4]:
    out(f"shots/{f.stem}.webp", webp(f, 75, 720))
N, H = "vi-VN-NamMinhNeural", "vi-VN-HoaiMyNeural"
LINES = [("Sáng thứ hai, Minh thong thả bước vào văn phòng.", H, "normal"), ("Vừa ngồi xuống, cậu gõ máy liền một mạch.", H, "normal"),
 ("Bỗng điện thoại reo lên.", H, "shock"), ("Alo, em nghe đây ạ!", N, "normal"), ("Lên phòng anh ngay lập tức!", N, "angry"),
 ("Minh giật mình, tay chân run rẩy.", H, "shock"), ("Cậu chạy thật nhanh qua hành lang.", H, "normal"),
 ("Em làm tốt lắm, tháng này anh tăng lương!", N, "normal"), ("Minh nhảy cẫng lên vì vui sướng.", H, "normal")]
for i, (t, v, e) in enumerate(LINES):
    w = app.synth_voice(t, v, f"v{i}.mp3", e, pitch_shift=-12 if i in (4, 7) else 0)
    out(f"voice/v{i}.mp3", Path(f"v{i}.mp3").read_bytes()); out(f"voice/v{i}.json", json.dumps({"text": t, "words": w}).encode())
