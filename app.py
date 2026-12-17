"""
Story 2D Video Tool - chạy trên Modal (serverless).

Tạo video hoạt hình kể chuyện 2D dạng dọc 1080x1920 cho TikTok / YouTube Shorts:
  LLM (chuẩn OpenAI SDK) -> kịch bản 5-7 cảnh JSON
  edge-tts               -> giọng đọc .mp3 cho từng cảnh
  Pillow                 -> dựng frame (ảnh PNG trong Volume /assets hoặc tự vẽ)
  FFmpeg                 -> ghép cảnh thành .mp4 30fps rồi nối lại
  Telegram Bot           -> gửi video thành phẩm (hoặc báo lỗi)

Triển khai:  modal deploy app.py
"""

import json
import os
import re
import subprocess
import tempfile
import time
import traceback
from pathlib import Path

import modal

APP_NAME = "story-2d-video-tool"
ASSETS_DIR = "/assets"

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg", "fonts-dejavu-core", "fonts-liberation")
    .pip_install("fastapi[standard]", "openai", "edge-tts", "pillow", "requests")
)

assets_volume = modal.Volume.from_name("story-2d-assets", create_if_missing=True)

app = modal.App(APP_NAME, image=image)

with image.imports():
    import requests
    from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Cấu hình chung
# ---------------------------------------------------------------------------

W, H = 1080, 1920
FPS = 30
TAIL_PAD = 0.35  # giây nghỉ sau mỗi câu thoại

SETTINGS = {
    "xuong_may": "Xưởng may",
    "mam_com": "Mâm cơm gia đình",
    "van_phong": "Văn phòng",
}
VOICES = {"vi-VN-NamMinhNeural", "vi-VN-HoaiMyNeural"}
EMOTIONS = ("normal", "angry", "shock", "sad")
EMOTION_LABEL = {"normal": "", "angry": "TỨC GIẬN", "shock": "SỐC", "sad": "BUỒN"}

FONT_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
FONT_REGULAR = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


def load_font(size: int, bold: bool = True):
    for path in FONT_BOLD if bold else FONT_REGULAR:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


# ---------------------------------------------------------------------------
# 1) Sinh kịch bản bằng LLM (chuẩn OpenAI SDK)
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """Bạn là biên kịch video ngắn TikTok/YouTube Shorts tiếng Việt, chuyên truyện đời thường kịch tính, có twist.
Chỉ trả về MỘT object JSON hợp lệ, không thêm chữ nào khác, theo đúng cấu trúc:
{
  "title": "tiêu đề ngắn gọn, gây tò mò",
  "scenes": [
    {
      "overlay_text": "câu phụ đề ngắn hiển thị trên màn hình (tối đa 12 từ)",
      "emotion": "normal | angry | shock | sad",
      "voice_text": "lời kể/thoại đọc thành tiếng cho cảnh này (1-3 câu, tự nhiên, dễ nghe)"
    }
  ]
}
Quy tắc:
- Từ 5 đến 7 cảnh. Cảnh 1 phải là câu hook giật gân giữ chân người xem.
- emotion chỉ được là một trong: normal, angry, shock, sad.
- Cảnh cuối có kết thúc bất ngờ hoặc bài học, kèm lời kêu gọi theo dõi ngắn.
- Không dùng emoji, không dùng ký tự đặc biệt lạ."""


def generate_script(topic: str, setting_name: str, api_key: str, base_url: str, model: str) -> dict:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=base_url or None, timeout=120)
    user_prompt = (
        f"Bối cảnh câu chuyện: {setting_name}.\n"
        f"Chủ đề / nội dung: {topic}\n"
        "Hãy viết kịch bản JSON theo đúng cấu trúc đã yêu cầu."
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        response_format={"type": "json_object"},
        temperature=0.9,
    )
    content = resp.choices[0].message.content or ""
    return normalize_script(parse_json_loose(content))


def parse_json_loose(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError(f"LLM không trả về JSON hợp lệ: {text[:300]}")
        return json.loads(m.group(0))


def normalize_script(data) -> dict:
    if isinstance(data, list):
        data = {"scenes": data}
    scenes_raw = data.get("scenes") or data.get("canh") or []
    scenes = []
    for s in scenes_raw:
        if not isinstance(s, dict):
            continue
        voice = str(s.get("voice_text") or s.get("overlay_text") or "").strip()
        overlay = str(s.get("overlay_text") or voice).strip()
        emotion = str(s.get("emotion") or "normal").strip().lower()
        if emotion not in EMOTIONS:
            emotion = "normal"
        if voice:
            scenes.append({"overlay_text": overlay, "emotion": emotion, "voice_text": voice})
    if len(scenes) < 1:
        raise ValueError("Kịch bản rỗng: LLM không trả về cảnh nào.")
    return {"title": str(data.get("title") or "").strip(), "scenes": scenes[:7]}


# ---------------------------------------------------------------------------
# 2) Giọng đọc edge-tts
# ---------------------------------------------------------------------------

def synth_voice(text: str, voice: str, out_path: str, retries: int = 3):
    import asyncio

    import edge_tts

    last_err = None
    for attempt in range(retries):
        try:
            asyncio.run(edge_tts.Communicate(text, voice, rate="+8%").save(out_path))
            if os.path.getsize(out_path) > 0:
                return
        except Exception as e:  # mạng chập chờn -> thử lại
            last_err = e
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"edge-tts lỗi sau {retries} lần thử: {last_err}")


def media_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


# ---------------------------------------------------------------------------
# 3) Dựng frame bằng Pillow
# ---------------------------------------------------------------------------

def _vgrad(img, top, bottom, y0=0, y1=None):
    """Tô gradient dọc từ màu top -> bottom trong khoảng [y0, y1)."""
    d = ImageDraw.Draw(img)
    y1 = img.height if y1 is None else y1
    span = max(1, y1 - y0)
    for y in range(y0, y1):
        t = (y - y0) / span
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (img.width, y)], fill=c)


def draw_bg_xuong_may():
    img = Image.new("RGB", (W, H))
    _vgrad(img, (196, 212, 222), (160, 178, 190), 0, 1150)
    _vgrad(img, (120, 116, 110), (88, 84, 80), 1150, H)
    d = ImageDraw.Draw(img)
    # Cửa sổ nhà xưởng
    for x in range(60, W, 260):
        d.rectangle([x, 300, x + 200, 560], fill=(232, 240, 245), outline=(110, 120, 130), width=8)
        d.line([x + 100, 300, x + 100, 560], fill=(110, 120, 130), width=6)
    # Đèn tuýp
    for x in range(90, W, 330):
        d.rounded_rectangle([x, 120, x + 230, 150], 12, fill=(255, 255, 235), outline=(170, 170, 160), width=3)
    # Kệ cuộn vải
    colors = [(214, 69, 65), (66, 133, 244), (244, 180, 0), (15, 157, 88), (171, 71, 188), (255, 112, 67)]
    d.rectangle([40, 640, 420, 1150], fill=(140, 110, 80))
    for row in range(4):
        for col in range(3):
            c = colors[(row * 3 + col) % len(colors)]
            cx, cy = 100 + col * 120, 700 + row * 115
            d.ellipse([cx - 50, cy - 50, cx + 50, cy + 50], fill=c, outline=(60, 40, 30), width=4)
            d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=(240, 230, 210))
    # Dãy bàn máy may
    for i, x in enumerate((520, 800)):
        d.rectangle([x - 20, 1040, x + 240, 1075], fill=(170, 130, 90))
        d.rectangle([x, 1075, x + 20, 1260], fill=(90, 90, 95))
        d.rectangle([x + 200, 1075, x + 220, 1260], fill=(90, 90, 95))
        d.rounded_rectangle([x + 30, 930, x + 190, 1040], 18, fill=(245, 245, 240), outline=(60, 60, 60), width=5)
        d.rectangle([x + 140, 1000, x + 160, 1060], fill=(60, 60, 60))
        d.ellipse([x + 40, 960, x + 80, 1000], fill=(200, 60, 60))
    return img


def draw_bg_mam_com():
    img = Image.new("RGB", (W, H))
    _vgrad(img, (250, 228, 190), (236, 200, 150), 0, 1150)
    _vgrad(img, (150, 100, 60), (110, 70, 40), 1150, H)
    d = ImageDraw.Draw(img)
    # Ván sàn gỗ
    for y in range(1180, H, 90):
        d.line([0, y, W, y], fill=(95, 60, 35), width=4)
    # Đồng hồ treo tường
    d.ellipse([780, 220, 960, 400], fill=(255, 255, 250), outline=(120, 70, 40), width=12)
    d.line([870, 310, 870, 250], fill=(40, 40, 40), width=8)
    d.line([870, 310, 920, 330], fill=(40, 40, 40), width=8)
    # Tranh treo tường
    d.rectangle([110, 230, 450, 470], fill=(120, 70, 40))
    d.rectangle([130, 250, 430, 450], fill=(180, 220, 190))
    d.polygon([(140, 440), (260, 300), (360, 440)], fill=(90, 150, 110))
    d.polygon([(260, 440), (350, 340), (425, 440)], fill=(70, 130, 95))
    d.ellipse([340, 270, 395, 325], fill=(255, 220, 120))
    # Mâm cơm (nhìn nghiêng) đặt trên chiếu
    # Phản gỗ + mâm cơm phía sau nhân vật
    d.rectangle([40, 1010, 1040, 1060], fill=(130, 80, 45), outline=(90, 55, 30), width=6)
    d.rectangle([80, 1060, 120, 1200], fill=(100, 60, 35))
    d.rectangle([960, 1060, 1000, 1200], fill=(100, 60, 35))
    d.ellipse([110, 950, 970, 1050], fill=(180, 120, 60), outline=(120, 75, 35), width=8)
    d.ellipse([140, 960, 940, 1035], fill=(205, 145, 80))
    # Bát đĩa
    for x0, food in ((170, (110, 170, 80)), (330, (220, 120, 60)), (690, (240, 220, 120)), (840, (200, 90, 70))):
        d.ellipse([x0, 960, x0 + 120, 1010], fill=(250, 250, 250), outline=(80, 120, 200), width=5)
        d.ellipse([x0 + 15, 964, x0 + 105, 990], fill=food)
    d.line([700, 1010, 800, 975], fill=(120, 80, 40), width=6)  # đũa
    d.line([710, 1020, 810, 985], fill=(120, 80, 40), width=6)
    return img


def draw_bg_van_phong():
    img = Image.new("RGB", (W, H))
    _vgrad(img, (225, 232, 240), (200, 210, 222), 0, 1150)
    _vgrad(img, (110, 120, 135), (80, 88, 100), 1150, H)
    d = ImageDraw.Draw(img)
    # Cửa kính nhìn ra thành phố
    d.rectangle([60, 180, 1020, 700], fill=(150, 200, 240), outline=(90, 100, 115), width=12)
    import random
    rnd = random.Random(7)
    x = 70
    while x < 1010:
        bw, bh = rnd.randint(70, 140), rnd.randint(160, 420)
        shade = rnd.randint(90, 140)
        d.rectangle([x, 700 - bh, x + bw, 694], fill=(shade, shade + 15, shade + 35))
        for wy in range(700 - bh + 20, 680, 40):
            for wx in range(x + 12, x + bw - 18, 30):
                d.rectangle([wx, wy, wx + 14, wy + 20], fill=(240, 235, 170))
        x += bw + rnd.randint(6, 20)
    for gx in (380, 700):
        d.line([gx, 180, gx, 700], fill=(90, 100, 115), width=10)
    # Bàn làm việc + màn hình
    d.rectangle([0, 1080, W, 1120], fill=(160, 120, 85))
    d.rectangle([40, 1120, 70, 1300], fill=(90, 70, 50))
    d.rectangle([1010, 1120, 1040, 1300], fill=(90, 70, 50))
    for mx in (110, 770):
        d.rounded_rectangle([mx, 860, mx + 220, 1010], 10, fill=(40, 44, 52), outline=(25, 25, 30), width=6)
        d.rectangle([mx + 14, 874, mx + 206, 996], fill=(70, 140, 220))
        d.rectangle([mx + 95, 1010, mx + 125, 1080], fill=(60, 60, 65))
    # Chậu cây
    d.polygon([(900, 1080), (980, 1080), (965, 990), (915, 990)], fill=(200, 110, 70))
    for ang in (-60, -20, 20, 60):
        d.ellipse([925 + ang, 880, 965 + ang, 1000], fill=(40, 150, 80))
    return img


BG_DRAWERS = {"xuong_may": draw_bg_xuong_may, "mam_com": draw_bg_mam_com, "van_phong": draw_bg_van_phong}

OUTFIT = {
    "xuong_may": {"shirt": (40, 110, 190), "pants": (50, 55, 70), "accent": (250, 250, 250)},
    "mam_com": {"shirt": (235, 120, 90), "pants": (70, 80, 120), "accent": (255, 220, 150)},
    "van_phong": {"shirt": (245, 245, 250), "pants": (40, 45, 60), "accent": (200, 40, 50)},
}
SKIN = (255, 214, 176)
HAIR = (35, 28, 25)


def load_background(setting: str):
    """Ảnh nền: /assets/bg/<setting>.png nếu có, ngược lại tự vẽ."""
    for ext in ("png", "jpg", "jpeg"):
        p = Path(ASSETS_DIR) / "bg" / f"{setting}.{ext}"
        if p.exists():
            return fit_cover(Image.open(p).convert("RGB"), W, H)
    return BG_DRAWERS.get(setting, draw_bg_van_phong)()


def fit_cover(im, w, h):
    scale = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * scale + 0.5), int(im.height * scale + 0.5)), Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((left, top, left + w, top + h))


def load_char_png(emotion: str):
    """Nhân vật: /assets/chars/<emotion>.png, fallback /assets/chars/normal.png."""
    for name in (emotion, "normal"):
        p = Path(ASSETS_DIR) / "chars" / f"{name}.png"
        if p.exists():
            return Image.open(p).convert("RGBA")
    return None


def draw_character(d, cx: int, base_y: int, emotion: str, mouth_open: bool, setting: str):
    """Nhân vật 2D tối giản (chibi). base_y = vị trí bàn chân."""
    o = OUTFIT.get(setting, OUTFIT["van_phong"])
    ol = (30, 25, 25)
    # Chân
    d.rounded_rectangle([cx - 95, base_y - 260, cx - 20, base_y], 30, fill=o["pants"], outline=ol, width=6)
    d.rounded_rectangle([cx + 20, base_y - 260, cx + 95, base_y], 30, fill=o["pants"], outline=ol, width=6)
    d.ellipse([cx - 115, base_y - 40, cx - 10, base_y + 15], fill=ol)
    d.ellipse([cx + 10, base_y - 40, cx + 115, base_y + 15], fill=ol)
    # Thân
    top = base_y - 620
    d.rounded_rectangle([cx - 165, top, cx + 165, base_y - 230], 70, fill=o["shirt"], outline=ol, width=7)
    if setting == "van_phong":  # cà vạt
        d.polygon([(cx - 22, top + 10), (cx + 22, top + 10), (cx + 30, top + 230), (cx, top + 270), (cx - 30, top + 230)],
                  fill=o["accent"], outline=ol)
    elif setting == "xuong_may":  # thẻ tên công nhân
        d.rounded_rectangle([cx + 50, top + 80, cx + 130, top + 150], 10, fill=o["accent"], outline=ol, width=4)
    else:  # áo phông có họa tiết
        d.ellipse([cx - 50, top + 110, cx + 50, top + 210], fill=o["accent"], outline=ol, width=4)
    # Tay (theo cảm xúc)
    arm = dict(fill=SKIN, outline=ol, width=6)
    if emotion == "shock":  # giơ hai tay lên má
        d.line([cx - 150, top + 60, cx - 225, top - 120], fill=o["shirt"], width=60)
        d.line([cx + 150, top + 60, cx + 225, top - 120], fill=o["shirt"], width=60)
        d.ellipse([cx - 268, top - 200, cx - 188, top - 120], **arm)
        d.ellipse([cx + 188, top - 200, cx + 268, top - 120], **arm)
    elif emotion == "angry":  # chống nạnh
        d.line([cx - 160, top + 60, cx - 250, top + 220, cx - 160, top + 330], fill=o["shirt"], width=58, joint="curve")
        d.line([cx + 160, top + 60, cx + 250, top + 220, cx + 160, top + 330], fill=o["shirt"], width=58, joint="curve")
        d.ellipse([cx - 200, top + 295, cx - 130, top + 365], **arm)
        d.ellipse([cx + 130, top + 295, cx + 200, top + 365], **arm)
    else:  # buông xuôi
        droop = 20 if emotion == "sad" else 0
        d.line([cx - 160, top + 60, cx - 200, top + 330 + droop], fill=o["shirt"], width=58)
        d.line([cx + 160, top + 60, cx + 200, top + 330 + droop], fill=o["shirt"], width=58)
        d.ellipse([cx - 240, top + 300 + droop, cx - 165, top + 375 + droop], **arm)
        d.ellipse([cx + 165, top + 300 + droop, cx + 240, top + 375 + droop], **arm)
    # Đầu
    hr = 190
    hcy = top - hr + 40
    d.rectangle([cx - 40, top - 20, cx + 40, top + 30], fill=SKIN, outline=ol, width=5)
    d.ellipse([cx - hr - 22, hcy - 30, cx - hr + 40, hcy + 50], fill=SKIN, outline=ol, width=6)  # tai
    d.ellipse([cx + hr - 40, hcy - 30, cx + hr + 22, hcy + 50], fill=SKIN, outline=ol, width=6)
    face_fill = {"angry": (255, 190, 160), "sad": (235, 215, 200)}.get(emotion, SKIN)
    d.ellipse([cx - hr, hcy - hr, cx + hr, hcy + hr], fill=face_fill, outline=ol, width=7)
    # Tóc
    d.chord([cx - hr - 6, hcy - hr - 14, cx + hr + 6, hcy + hr - 60], 180, 360, fill=HAIR)
    d.polygon([(cx - hr + 10, hcy - 70), (cx - 60, hcy - 150), (cx + 30, hcy - 80), (cx + 80, hcy - 150),
               (cx + hr - 10, hcy - 70), (cx + hr, hcy - 100), (cx - hr, hcy - 100)], fill=HAIR)
    # Mắt + lông mày + miệng
    ex, ey = 72, hcy + 10
    if emotion == "shock":
        for s in (-1, 1):
            d.ellipse([cx + s * ex - 42, ey - 42, cx + s * ex + 42, ey + 42], fill=(255, 255, 255), outline=ol, width=6)
            d.ellipse([cx + s * ex - 12, ey - 12, cx + s * ex + 12, ey + 12], fill=ol)
            d.line([cx + s * ex - 35, ey - 85, cx + s * ex + 35, ey - 95], fill=ol, width=10)
        mh = 70 if mouth_open else 50
        d.ellipse([cx - 32, hcy + 85, cx + 32, hcy + 85 + mh], fill=(120, 30, 40), outline=ol, width=6)
    elif emotion == "angry":
        for s in (-1, 1):
            d.ellipse([cx + s * ex - 22, ey - 14, cx + s * ex + 22, ey + 22], fill=ol)
            d.line([cx + s * (ex + 45), ey - 65, cx + s * (ex - 30), ey - 30], fill=ol, width=14)
        if mouth_open:
            d.rounded_rectangle([cx - 60, hcy + 90, cx + 60, hcy + 140], 14, fill=(120, 30, 40), outline=ol, width=6)
            d.line([cx - 55, hcy + 105, cx + 55, hcy + 105], fill=(255, 255, 255), width=10)
        else:
            d.arc([cx - 60, hcy + 100, cx + 60, hcy + 170], 200, 340, fill=ol, width=10)
        d.ellipse([cx - 150, hcy + 40, cx - 90, hcy + 80], fill=(240, 110, 100))
        d.ellipse([cx + 90, hcy + 40, cx + 150, hcy + 80], fill=(240, 110, 100))
        vx, vy = cx + 110, hcy - 110  # dấu "nổi gân"
        for a, b in (((-20, -5), (-5, -20)), ((5, -20), (20, -5)), ((20, 5), (5, 20)), ((-5, 20), (-20, 5))):
            d.line([vx + a[0], vy + a[1], vx + b[0], vy + b[1]], fill=(220, 30, 40), width=9)
    elif emotion == "sad":
        for s in (-1, 1):
            d.arc([cx + s * ex - 28, ey - 10, cx + s * ex + 28, ey + 30], 200, 340, fill=ol, width=9)
            d.line([cx + s * (ex - 35), ey - 60, cx + s * (ex + 40), ey - 40], fill=ol, width=10)
        if mouth_open:
            d.ellipse([cx - 35, hcy + 100, cx + 35, hcy + 145], fill=(120, 30, 40), outline=ol, width=6)
        else:
            d.arc([cx - 50, hcy + 110, cx + 50, hcy + 170], 200, 340, fill=ol, width=9)
        d.ellipse([cx + ex - 12, ey + 40, cx + ex + 18, ey + 95], fill=(110, 180, 245), outline=(60, 120, 200), width=3)
        d.ellipse([cx - ex - 18, ey + 55, cx - ex + 10, ey + 105], fill=(110, 180, 245), outline=(60, 120, 200), width=3)
    else:
        for s in (-1, 1):
            d.ellipse([cx + s * ex - 20, ey - 22, cx + s * ex + 20, ey + 22], fill=ol)
            d.ellipse([cx + s * ex - 8, ey - 14, cx + s * ex + 4, ey - 2], fill=(255, 255, 255))
            d.arc([cx + s * ex - 35, ey - 75, cx + s * ex + 35, ey - 35], 200, 340, fill=ol, width=9)
        if mouth_open:
            d.chord([cx - 50, hcy + 70, cx + 50, hcy + 150], 0, 180, fill=(120, 30, 40), outline=ol, width=6)
        else:
            d.arc([cx - 50, hcy + 60, cx + 50, hcy + 130], 20, 160, fill=ol, width=9)
        d.ellipse([cx - 145, hcy + 40, cx - 95, hcy + 70], fill=(255, 170, 160))
        d.ellipse([cx + 95, hcy + 40, cx + 145, hcy + 70], fill=(255, 170, 160))
    return hcy - hr  # đỉnh đầu


def draw_effects(d, cx, head_top, emotion):
    if emotion == "shock":
        for dx, dy, l in ((-260, 40, 90), (-300, 160, 100), (260, 40, 90), (300, 160, 100), (-180, -60, 80), (180, -60, 80)):
            sx = 1 if dx > 0 else -1
            d.line([cx + dx, head_top + dy, cx + dx + sx * l, head_top + dy - l // 2], fill=(255, 210, 0), width=14)
        f = load_font(170)
        stroke_text(d, (cx + 300, head_top - 40), "!", f, (255, 60, 60), 10, anchor="mm")
    elif emotion == "angry":
        f = load_font(90)
        stroke_text(d, (cx - 290, head_top + 20), "#", f, (230, 40, 40), 8, anchor="mm")
    elif emotion == "sad":
        for x0 in range(cx - 330, cx + 340, 110):  # mưa buồn
            if abs(x0 - cx) < 230:
                continue
            for y0 in (head_top - 60, head_top + 140, head_top + 340):
                d.line([x0, y0, x0 - 18, y0 + 60], fill=(120, 150, 200), width=6)


def stroke_text(d, xy, text, font, fill, stroke, anchor="la"):
    d.text(xy, text, font=font, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)


def wrap_text(d, text: str, font, max_w: int):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if d.textlength(test, font=font) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_subtitle(d, text: str, max_w: int, max_h: int):
    for size in (92, 84, 76, 68, 60, 54, 48):
        font = load_font(size)
        lines = wrap_text(d, text, font, max_w)
        line_h = int(size * 1.28)
        if len(lines) * line_h <= max_h:
            return font, lines, line_h
    return font, lines[:5], line_h


def render_frame(bg, setting: str, scene: dict, idx: int, total: int, title: str,
                 mouth_open: bool, bob: int, char_png=None):
    img = bg.copy()
    emotion = scene["emotion"]
    # Tông màu theo cảm xúc
    tint = {"angry": (255, 60, 40, 38), "sad": (40, 70, 140, 55), "shock": (255, 230, 120, 30)}.get(emotion)
    if tint:
        img = Image.alpha_composite(img.convert("RGBA"), Image.new("RGBA", img.size, tint)).convert("RGB")
    d = ImageDraw.Draw(img)

    # --- Nhân vật (khu vực giữa màn hình) ---
    cx, base_y = W // 2, 1375 + bob
    if char_png is not None:
        ch = char_png.copy()
        scale = min(820 / ch.height, 760 / ch.width)
        ch = ch.resize((int(ch.width * scale), int(ch.height * scale)), Image.LANCZOS)
        img.paste(ch, (cx - ch.width // 2, base_y - ch.height), ch)
        d = ImageDraw.Draw(img)
        head_top = base_y - ch.height
    else:
        head_top = draw_character(d, cx, base_y, emotion, mouth_open, setting)
    draw_effects(d, cx, head_top, emotion)

    # --- Nhãn thông tin phía trên ---
    pad = 40
    label_font = load_font(44)
    label = f"{SETTINGS.get(setting, setting).upper()}  •  CẢNH {idx + 1}/{total}"
    tw = d.textlength(label, font=label_font)
    box = [pad, 70, pad + tw + 60, 160]
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle(box, 26, fill=(0, 0, 0, 170))
    if EMOTION_LABEL[emotion]:
        ef = load_font(40)
        ew = d.textlength(EMOTION_LABEL[emotion], font=ef)
        ec = {"angry": (220, 40, 40, 230), "shock": (240, 160, 0, 230), "sad": (50, 110, 210, 230)}[emotion]
        od.rounded_rectangle([W - pad - ew - 50, 76, W - pad, 154], 26, fill=ec)
    if title:
        tf = load_font(42)
        tlines = wrap_text(d, title.upper(), tf, W - 2 * pad - 40)[:2]
        th = len(tlines) * 54 + 24
        od.rounded_rectangle([pad, 185, W - pad, 185 + th], 24, fill=(255, 255, 255, 215))
    # Nền mờ cho phụ đề ở nửa dưới
    sub_top, sub_bot = 1440, 1820
    od.rounded_rectangle([pad - 10, sub_top - 20, W - pad + 10, sub_bot + 20], 36, fill=(0, 0, 0, 120))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    d = ImageDraw.Draw(img)
    d.text((pad + 30, 115), label, font=label_font, fill=(255, 255, 255), anchor="lm")
    if EMOTION_LABEL[emotion]:
        d.text((W - pad - 25, 115), EMOTION_LABEL[emotion], font=ef, fill=(255, 255, 255), anchor="rm")
    if title:
        for i, line in enumerate(tlines):
            d.text((W // 2, 185 + 12 + i * 54 + 27), line, font=tf, fill=(20, 20, 30), anchor="mm")

    # --- Phụ đề chữ to viền đen ---
    font, lines, line_h = fit_subtitle(d, scene["overlay_text"], W - 2 * pad - 40, sub_bot - sub_top)
    block_h = len(lines) * line_h
    y = sub_top + (sub_bot - sub_top - block_h) // 2 + line_h // 2
    color = {"angry": (255, 90, 80), "shock": (255, 225, 0), "sad": (170, 210, 255)}.get(emotion, (255, 255, 255))
    for line in lines:
        stroke_text(d, (W // 2, y), line, font, color, 9, anchor="mm")
        y += line_h

    # Thanh tiến độ
    d.rectangle([0, H - 14, W, H], fill=(0, 0, 0))
    d.rectangle([0, H - 14, int(W * (idx + 1) / total), H], fill=(255, 60, 90))
    return img


# ---------------------------------------------------------------------------
# 4) FFmpeg: dựng từng cảnh rồi nối
# ---------------------------------------------------------------------------

def run_ffmpeg(args):
    p = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"FFmpeg lỗi: {p.stderr[-1500:]}")


def build_scene_video(frame_paths_pattern: str, audio_path: str, out_path: str):
    dur = media_duration(audio_path) + TAIL_PAD
    run_ffmpeg([
        "-framerate", "5", "-loop", "1", "-i", frame_paths_pattern,  # 2 frame miệng đóng/mở lặp lại
        "-i", audio_path,
        "-filter_complex", f"[1:a]apad=pad_dur={TAIL_PAD}[a]",
        "-map", "0:v", "-map", "[a]",
        "-t", f"{dur:.3f}", "-r", str(FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
        out_path,
    ])


def concat_videos(paths, out_path: str, workdir: str):
    lst = os.path.join(workdir, "list.txt")
    with open(lst, "w") as f:
        for p in paths:
            f.write(f"file '{p}'\n")
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", out_path])


def render_video(script: dict, setting: str, voice: str, workdir: str, tts=synth_voice, log=print) -> str:
    bg = load_background(setting)
    scenes = script["scenes"]
    title = script.get("title", "")
    clips = []
    for i, sc in enumerate(scenes):
        log(f"Cảnh {i + 1}/{len(scenes)}: {sc['emotion']} - {sc['overlay_text']}")
        sdir = os.path.join(workdir, f"scene_{i:02d}")
        os.makedirs(sdir, exist_ok=True)
        audio = os.path.join(sdir, "voice.mp3")
        tts(sc["voice_text"], voice, audio)
        char_png = load_char_png(sc["emotion"])
        shake = 10 if sc["emotion"] in ("shock", "angry") else 6
        render_frame(bg, setting, sc, i, len(scenes), title, False, 0, char_png).save(os.path.join(sdir, "f_00.png"))
        render_frame(bg, setting, sc, i, len(scenes), title, True, -shake, char_png).save(os.path.join(sdir, "f_01.png"))
        clip = os.path.join(sdir, "clip.mp4")
        build_scene_video(os.path.join(sdir, "f_%02d.png"), audio, clip)
        clips.append(clip)
    final = os.path.join(workdir, "final.mp4")
    concat_videos(clips, final, workdir)
    return final


# ---------------------------------------------------------------------------
# 5) Telegram
# ---------------------------------------------------------------------------

def tg_send_message(token: str, chat_id: str, text: str):
    if not token or not chat_id:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat_id, "text": text[:4000]}, timeout=30)
    except Exception as e:
        print("Telegram sendMessage lỗi:", e)


def tg_send_video(token: str, chat_id: str, path: str, caption: str):
    with open(path, "rb") as f:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendVideo",
            data={"chat_id": chat_id, "caption": caption[:1000], "supports_streaming": "true",
                  "width": str(W), "height": str(H)},
            files={"video": ("story.mp4", f, "video/mp4")},
            timeout=600,
        )
    if not r.ok:
        raise RuntimeError(f"Telegram sendVideo lỗi {r.status_code}: {r.text[:500]}")


# ---------------------------------------------------------------------------
# Modal: worker chạy ngầm
# ---------------------------------------------------------------------------

@app.function(volumes={ASSETS_DIR: assets_volume}, timeout=1800, cpu=2.0, memory=2048)
def make_video(job: dict):
    token = job.get("telegram_bot_token", "")
    chat_id = job.get("telegram_chat_id", "")
    setting = job.get("setting", "van_phong")
    started = time.time()
    try:
        assets_volume.reload()
        tg_send_message(token, chat_id, f"Đã nhận yêu cầu, đang tạo video...\nBối cảnh: {SETTINGS.get(setting, setting)}\n"
                                        f"Chủ đề: {job['topic'][:300]}")
        script = generate_script(job["topic"], SETTINGS.get(setting, setting), job["api_key"],
                                 job.get("base_url") or "https://api.deepseek.com", job.get("model") or "deepseek-flash")
        print("Kịch bản:", json.dumps(script, ensure_ascii=False))
        with tempfile.TemporaryDirectory() as wd:
            final = render_video(script, setting, job.get("voice", "vi-VN-HoaiMyNeural"), wd)
            size_mb = os.path.getsize(final) / 1024 / 1024
            dur = media_duration(final)
            caption = f"{script.get('title') or 'Video kể chuyện'}\n{len(script['scenes'])} cảnh • {dur:.0f}s • {size_mb:.1f}MB • " \
                      f"xong sau {time.time() - started:.0f}s"
            if size_mb > 49:
                raise RuntimeError(f"Video {size_mb:.1f}MB vượt giới hạn 50MB của Telegram Bot API.")
            tg_send_video(token, chat_id, final, caption)
        return {"ok": True, "title": script.get("title"), "scenes": len(script["scenes"])}
    except Exception as e:
        tb = traceback.format_exc()
        print(tb)
        tg_send_message(token, chat_id, f"LỖI khi tạo video: {type(e).__name__}: {e}\n\n{tb[-1500:]}")
        raise


# ---------------------------------------------------------------------------
# Giao diện Web (FastAPI)
# ---------------------------------------------------------------------------

INDEX_HTML = r"""<!doctype html>
<html lang="vi"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0f1115"><title>Story 2D Video</title>
<style>
:root{--bg:#0f1115;--card:#1a1d24;--line:#2b303b;--txt:#e8eaf0;--mut:#9aa3b2;--acc:#ff3b6b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);font:16px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:520px;margin:0 auto;padding:18px 16px calc(24px + env(safe-area-inset-bottom))}
h1{font-size:22px;margin:4px 0 2px}p.sub{color:var(--mut);margin:0 0 16px;font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;margin-bottom:14px}
label{display:block;font-size:13px;color:var(--mut);margin:10px 0 6px}label:first-child{margin-top:0}
textarea,input,select{width:100%;background:#11141a;color:var(--txt);border:1px solid var(--line);border-radius:12px;padding:12px;font-size:16px;font-family:inherit}
textarea{min-height:130px;resize:vertical}
.seg{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.seg.two{grid-template-columns:1fr 1fr}
.seg input{display:none}.seg span{display:block;text-align:center;padding:11px 6px;border:1px solid var(--line);border-radius:12px;font-size:14px;background:#11141a}
.seg input:checked+span{border-color:var(--acc);background:#2a1620;color:#fff;font-weight:600}
details summary{cursor:pointer;font-weight:600;list-style:none}details summary::after{content:" ▾";color:var(--mut)}
.hint{font-size:12px;color:var(--mut);margin-top:8px}
button{width:100%;padding:16px;border:0;border-radius:14px;background:var(--acc);color:#fff;font-size:17px;font-weight:700}
button:disabled{opacity:.55}button.sec{margin-top:12px;padding:12px;background:#2b303b;font-size:15px}#tmsg{margin-top:8px;font-size:13px;white-space:pre-wrap;word-break:break-word}#msg{margin-top:12px;font-size:14px;white-space:pre-wrap}.ok{color:#5be39a}.err{color:#ff7b7b}
</style></head><body><main>
<h1>Video kể chuyện 2D</h1><p class="sub">Dọc 1080×1920 cho TikTok / Shorts. Gửi xong có thể đóng trang, video sẽ về Telegram.</p>
<div class="card">
  <label for="topic">Chủ đề / nội dung câu chuyện</label>
  <textarea id="topic" placeholder="VD: Cô công nhân bị tổ trưởng chèn ép, cuối tháng phát hiện ra sự thật bất ngờ..."></textarea>
  <label>Bối cảnh</label>
  <div class="seg">
    <label><input type="radio" name="setting" value="xuong_may" checked><span>Xưởng may</span></label>
    <label><input type="radio" name="setting" value="mam_com"><span>Mâm cơm gia đình</span></label>
    <label><input type="radio" name="setting" value="van_phong"><span>Văn phòng</span></label>
  </div>
  <label>Giọng đọc</label>
  <div class="seg two">
    <label><input type="radio" name="voice" value="vi-VN-NamMinhNeural"><span>Nam Minh (nam)</span></label>
    <label><input type="radio" name="voice" value="vi-VN-HoaiMyNeural" checked><span>Hoài My (nữ)</span></label>
  </div>
</div>
<div class="card"><details id="cfg"><summary>Cài đặt API &amp; Telegram</summary>
  <label for="api_key">DEEPSEEK_API_KEY</label><input id="api_key" type="password" autocomplete="off" placeholder="sk-...">
  <label for="base_url">Base URL</label><input id="base_url" type="url" placeholder="https://api.deepseek.com">
  <label for="model">Model name</label><input id="model" placeholder="deepseek-flash">
  <label for="tg_token">TELEGRAM_BOT_TOKEN</label><input id="tg_token" type="password" autocomplete="off" placeholder="123456:ABC...">
  <label for="tg_chat">TELEGRAM_CHAT_ID</label><input id="tg_chat" inputmode="numeric" placeholder="123456789">
  <button id="test" type="button" class="sec">Kiểm tra key</button><div id="tmsg"></div>
  <div class="hint">Các key chỉ được lưu trong localStorage của trình duyệt này và gửi kèm mỗi lần tạo video.</div>
</details></div>
<button id="go">Tạo video</button><div id="msg"></div>
</main><script>
const KEYS={api_key:"DEEPSEEK_API_KEY",base_url:"BASE_URL",model:"MODEL_NAME",tg_token:"TELEGRAM_BOT_TOKEN",tg_chat:"TELEGRAM_CHAT_ID"};
const DEF={base_url:"https://api.deepseek.com",model:"deepseek-flash"};
const $=id=>document.getElementById(id);
for(const [id,k] of Object.entries(KEYS)){ $(id).value=localStorage.getItem(k)??DEF[id]??""; $(id).addEventListener("input",()=>localStorage.setItem(k,$(id).value.trim())); }
for(const n of ["setting","voice"]){ const v=localStorage.getItem("UI_"+n); if(v){const el=document.querySelector(`input[name=${n}][value="${v}"]`); if(el) el.checked=true;}
  document.querySelectorAll(`input[name=${n}]`).forEach(el=>el.addEventListener("change",()=>localStorage.setItem("UI_"+n,el.value))); }
if(!$("api_key").value||!$("tg_token").value||!$("tg_chat").value) $("cfg").open=true;
const show=(t,c)=>{$("msg").className=c;$("msg").textContent=t};
$("test").onclick=async()=>{
  const body={api_key:$("api_key").value.trim(),base_url:$("base_url").value.trim()||DEF.base_url,model:$("model").value.trim()||DEF.model};
  if(!body.api_key) return ($("tmsg").className="err",$("tmsg").textContent="Chưa nhập API key.");
  $("test").disabled=true; $("tmsg").className=""; $("tmsg").textContent="Đang thử gọi API...";
  try{ const r=await fetch("test-key",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}); const j=await r.json();
    let t=(j.ok?"OK: key dùng được với model "+body.model+".\nTrả lời thử: "+j.reply:"LỖI: "+j.error);
    if(j.models&&j.models.length) t+="\n\nCác model nhà cung cấp này có ("+j.models.length+"): "+j.models.slice(0,40).join(", ");
    $("tmsg").className=j.ok?"ok":"err"; $("tmsg").textContent=t;
  }catch(e){ $("tmsg").className="err"; $("tmsg").textContent="Lỗi: "+e.message; } finally{ $("test").disabled=false; }
};
$("go").onclick=async()=>{
  const body={topic:$("topic").value.trim(),setting:document.querySelector("input[name=setting]:checked").value,
    voice:document.querySelector("input[name=voice]:checked").value,api_key:$("api_key").value.trim(),
    base_url:$("base_url").value.trim()||DEF.base_url,model:$("model").value.trim()||DEF.model,
    telegram_bot_token:$("tg_token").value.trim(),telegram_chat_id:$("tg_chat").value.trim()};
  if(!body.topic) return show("Hãy nhập chủ đề câu chuyện.","err");
  if(!body.api_key||!body.telegram_bot_token||!body.telegram_chat_id){$("cfg").open=true;return show("Thiếu API key hoặc thông tin Telegram.","err");}
  $("go").disabled=true; show("Đang gửi yêu cầu...","");
  try{ const r=await fetch("create",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const j=await r.json(); if(!r.ok) throw new Error(j.detail||JSON.stringify(j));
    show("Đã nhận! Video đang được tạo ngầm (khoảng 1-3 phút).\nBạn có thể đóng trang, video sẽ gửi về Telegram.\nMã job: "+j.job_id,"ok");
  }catch(e){ show("Lỗi: "+e.message,"err"); } finally{ $("go").disabled=false; }
};
</script></body></html>"""


@app.function(scaledown_window=300)
@modal.concurrent(max_inputs=50)
@modal.asgi_app()
def web():
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import HTMLResponse
    from pydantic import BaseModel, Field

    api = FastAPI(title="Story 2D Video Tool")

    class CreateReq(BaseModel):
        topic: str = Field(min_length=1, max_length=4000)
        setting: str = "xuong_may"
        voice: str = "vi-VN-HoaiMyNeural"
        api_key: str = Field(min_length=1)
        base_url: str = "https://api.deepseek.com"
        model: str = "deepseek-flash"
        telegram_bot_token: str = Field(min_length=1)
        telegram_chat_id: str = Field(min_length=1)

    @api.get("/", response_class=HTMLResponse)
    def index():
        return INDEX_HTML

    @api.post("/create")
    def create(req: CreateReq):
        if req.setting not in SETTINGS:
            raise HTTPException(400, f"Bối cảnh không hợp lệ: {req.setting}")
        if req.voice not in VOICES:
            raise HTTPException(400, f"Giọng đọc không hợp lệ: {req.voice}")
        call = make_video.spawn(req.model_dump())  # chạy ngầm, trả về ngay
        return {"ok": True, "job_id": call.object_id}

    class TestKeyReq(BaseModel):
        api_key: str = Field(min_length=1)
        base_url: str = "https://api.deepseek.com"
        model: str = "deepseek-flash"

    @api.post("/test-key")
    def test_key(req: TestKeyReq):
        from openai import OpenAI

        client = OpenAI(api_key=req.api_key, base_url=req.base_url or None, timeout=40, max_retries=0)
        models = []
        try:
            models = sorted(m.id for m in client.models.list())
        except Exception:
            pass
        try:
            r = client.chat.completions.create(
                model=req.model, max_tokens=20,
                messages=[{"role": "user", "content": "Trả lời đúng một từ: OK"}],
            )
            return {"ok": True, "reply": (r.choices[0].message.content or "").strip()[:200], "models": models}
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"
            code = getattr(e, "status_code", None)
            if code == 401:
                msg += "\n=> Key sai hoặc key không thuộc Base URL này. Key mua bên thứ 3 phải dùng Base URL của bên đó."
            elif code == 404 or "model" in str(e).lower():
                msg += "\n=> Có thể sai Model name. Xem danh sách model bên dưới (nếu có)."
            elif "Connection" in type(e).__name__:
                msg += "\n=> Không kết nối được Base URL. Kiểm tra lại địa chỉ (thường kết thúc bằng /v1)."
            return {"ok": False, "error": msg[:1500], "models": models}

    @api.get("/health")
    def health():
        return {"ok": True}

    return api
