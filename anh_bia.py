"""Ảnh bìa ngang cho truyện audio trên YouTube: tranh AI tối, chủ thể bên phải, tên truyện chữ cọ lớn bên trái, logo và tên kênh.

plan() nhờ AI viết chọn chữ và tả cảnh, picture() vẽ cảnh bằng TopAPI, compose() ghép chữ. Vẽ không được thì lấy một khung
của chính video làm nền, để video vẫn có ảnh bìa.
"""
import io
import random
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

import logo
from youtube_title import EPISODE, clean

SIZE = (1920, 1080)
FONTS = Path(__file__).with_name("fonts")
LEFT, ROOM, TALL = 100, 940, 760         # chỗ cho tên truyện: lề trái, bề ngang, bề cao
LINE_MAX = 14                            # số ký tự mỗi dòng
WHITE, RED, GOLD = (240, 238, 232), (226, 30, 24), (255, 204, 40)

PROMPT = """Bạn làm ảnh bìa YouTube cho truyện audio tiếng Việt, phải khiến người lướt qua dừng lại. Chỉ trả về MỘT object JSON:
{"top": "dòng chữ lớn thứ nhất, 1-3 từ, tối đa 10 ký tự", "bottom": "dòng chữ lớn thứ hai, 1-3 từ, tối đa 12 ký tự",
 "horror": true nếu truyện rùng rợn, bí ẩn hoặc hồi hộp, false nếu là chuyện đời thường, tình cảm, hài,
 "scene": "IN ENGLISH, 40-70 words: the single most striking moment of the story as one picture: the place, one main figure on the right side, one glowing or strange object, weather, light"}
Hai dòng chữ đọc liền thành một cụm ngắn dễ nhớ, đúng chính tả, lấy ý từ tên truyện, ví dụ "CẤM KỴ" và "ĐÊM MƯA". Không ghi số tập, không ghi "truyện audio".
scene phải đúng nơi chốn, thời đại và nhân vật của truyện, bối cảnh Việt Nam nếu truyện ở Việt Nam. Không để lộ bí mật cuối truyện. Không tả máu me, xác chết hay chữ viết trong tranh."""

LOOK = {
    True: "Cinematic Vietnamese horror movie poster, painterly realistic, moonlit dark blue and black palette with one deep red light, "
          "wet reflections, thin fog, eerie, high detail.",
    False: "Cinematic movie poster, painterly realistic, dramatic warm light against deep shadows, emotional, high detail."}
FRAME = ("Wide 16:9 composition. The main subject and all details stay in the RIGHT half. The LEFT half is very dark, plain and empty, "
         "reserved for a title. No text, no letters, no logo, no watermark, no border, no blood, no gore.")


def plan(title: str, text: str, ask) -> dict:
    """Chữ trên ảnh và cảnh cần vẽ. AI lỗi thì dùng chính tên truyện, scene để rỗng."""
    try:
        got = ask(PROMPT, f"Tên truyện: {title}\nLời kể: {text}")
    except Exception as e:
        print("Không nghĩ được ảnh bìa:", type(e).__name__, str(e)[:200], flush=True)
        got = {}
    top, bottom = (clean(got.get(k) or "").strip(" .,:;-–\"'")[:LINE_MAX * 2] for k in ("top", "bottom"))
    if not top:
        words = re.sub(r"^\s*(nghe\s+)?truyện(\s+audio)?\s*[:|-]\s*", "", EPISODE.sub("", clean(title)), flags=re.I).split()[:6]
        top, bottom = " ".join(words[:len(words) // 2]), " ".join(words[len(words) // 2:])
    return {"top": top, "bottom": bottom, "horror": got.get("horror") is not False, "scene": str(got.get("scene") or "").strip()[:900]}


def picture(p: dict, draw) -> Image.Image:
    """draw: hàm nhận lời tả, trả về ảnh (bytes)."""
    return Image.open(io.BytesIO(draw(f"{p['scene']} {LOOK[p['horror']]} {FRAME}"))).convert("RGB")


def video_frame(video: str) -> Image.Image:
    """Một khung ở phút đầu của video, làm tối đi để chữ nổi."""
    for at in ("40", "3", "0"):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", at, "-i", video, "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"],
                             stdout=subprocess.PIPE, timeout=120).stdout
        if raw:
            return Image.open(io.BytesIO(raw)).convert("RGB").point(lambda v: int(v * .6))
    raise ValueError("không lấy được hình từ video")


def _font(size: int, name: str = "ProtestRevolution-Regular.ttf"):
    return ImageFont.truetype(str(FONTS / name), size)


def _wrap(text: str) -> list:
    out = []
    for w in text.upper().split():
        if out and len(out[-1]) + 1 + len(w) <= LINE_MAX:
            out[-1] += " " + w
        else:
            out.append(w)
    return out


def _brush(text: str, size: int, color: tuple, drip: bool) -> Image.Image:
    """Một dòng chữ cọ: mặt chữ loang lổ, vài vệt sơn chảy xuống nếu là truyện rùng rợn."""
    f, rnd = _font(size), random.Random(text)
    x0, y0, x1, y1 = f.getbbox(text)
    m = Image.new("L", (x1 - x0, y1 - y0 + (size // 3 if drip else 0)), 0)
    d = ImageDraw.Draw(m)
    d.text((-x0, -y0), text, font=f, fill=255, stroke_width=size // 60)  # đậm thêm để đọc được khi ảnh thu nhỏ trên điện thoại
    if drip:
        for _ in range(3 * len(text)):
            x = rnd.randrange(m.width)
            box = m.crop((x, 0, x + 1, y1 - y0)).getbbox()
            if not box or box[3] < (y1 - y0) * .72:  # chỉ chảy từ chân chữ
                continue
            y, w, n = box[3] - 4, rnd.uniform(.012, .026) * size, rnd.uniform(.06, .3) * size
            d.polygon([(x - w, y), (x + w, y), (x + w * .35, y + n), (x - w * .35, y + n)], fill=255)
            d.ellipse((x - w * .5, y + n - w * .5, x + w * .5, y + n + w * .7), fill=255)
    noise = Image.effect_noise((m.width // 5 + 1, m.height // 5 + 1), 70).resize(m.size, Image.BICUBIC)
    shade = noise.point(lambda v: 255 if v > 95 else 160 + v)  # vết sơn đậm nhạt
    face = ImageChops.multiply(Image.new("RGB", m.size, color), Image.merge("RGB", [shade] * 3))
    face.putalpha(m)
    return face


def _title(p: dict) -> list:
    """Các dòng chữ đã vẽ, vừa khít ô dành cho tên truyện."""
    rows = [(t, RED if p["horror"] else GOLD) for t in _wrap(p["top"])] + [(t, WHITE) for t in _wrap(p["bottom"])]
    sizes = [min(330, int(ROOM / max(1, _font(100).getlength(t)) * 100)) for t, _ in rows]
    high = sum(_font(s).getbbox(t)[3] - _font(s).getbbox(t)[1] for s, (t, _) in zip(sizes, rows)) + 14 * len(rows)
    high += sum(sizes) // 3 if p["horror"] else 0  # vệt sơn chảy
    k = min(1, TALL / max(1, high))
    return [_brush(t, max(40, int(s * k)), color, p["horror"]) for s, (t, color) in zip(sizes, rows)]


def _paste(im: Image.Image, face: Image.Image, x: int, y: int):
    """Dán chữ kèm quầng tối phía sau để nổi trên mọi nền."""
    pad = 60
    glow = Image.new("L", (face.width + 2 * pad, face.height + 2 * pad), 0)
    glow.paste(face.getchannel("A"), (pad, pad))
    glow = glow.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(14)).point(lambda v: min(255, int(v * 1.5)))
    im.paste((0, 0, 0), (x - pad, y - pad), glow)
    im.paste(face, (x, y), face)


def compose(back: Image.Image, p: dict, assets, channel: str = "", episode: str = "") -> bytes:
    """Ảnh JPEG 1920×1080. Góc dưới phải để trống vì YouTube ghi thời lượng ở đó."""
    im = ImageOps.fit(back.convert("RGB"), SIZE, Image.LANCZOS)
    shade = Image.linear_gradient("L").rotate(90).resize(SIZE)  # tối dần về bên trái
    im = Image.composite(im, Image.new("RGB", SIZE, (4, 5, 10)), shade.point(lambda v: min(255, 60 + int(v * 1.6))))
    x, y = LEFT, 60
    if logo.settings(assets)["on"]:
        with Image.open(logo.source(assets)) as src:
            mark = logo.cut_out(src.convert("RGBA"), logo.settings(assets)["back"])
        mark = mark.crop(mark.getchannel("A").getbbox())
        mark.thumbnail((130, 130), Image.LANCZOS)
        im.paste(mark, (x, y), mark)
        x += mark.width + 24
    d = ImageDraw.Draw(im)
    small = _font(52, "BeVietnamPro-ExtraBold.ttf")
    name = clean(channel)[:28]
    d.text((x, y + 65), name, font=small, fill=WHITE, anchor="lm", stroke_width=3, stroke_fill=(0, 0, 0))
    faces = _title(p)
    y = 215 + max(0, (TALL - sum(f.height for f in faces)) // 2)
    for f in faces:
        _paste(im, f, LEFT, y)
        y += f.height + 14
    if episode:
        x += int(small.getlength(name)) + 36 if name else 0
        w = int(small.getlength(episode)) + 56
        d.rounded_rectangle((x, 85, x + w, 165), 16, fill=RED if p["horror"] else GOLD)
        d.text((x + w / 2, 125), episode, font=small, fill=WHITE if p["horror"] else (20, 20, 20), anchor="mm")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def make(title: str, text: str, video: str, out: str, assets, ask, draw, channel: str = "") -> dict:
    """Làm ảnh bìa và ghi ra out. Trả về {"ai": có vẽ được tranh AI không, "why": lý do nếu không}."""
    p, why = plan(title, text, ask), ""
    try:
        if not p["scene"]:
            raise ValueError("AI viết chưa tả được cảnh")
        back = picture(p, draw)
    except Exception as e:
        why = str(e)[:200] or type(e).__name__
        print("Không vẽ được tranh ảnh bìa:", why, flush=True)
        back = video_frame(video)
    ep = EPISODE.search(clean(title))
    Path(out).write_bytes(compose(back, p, assets, channel, ep[1].upper() if ep else ""))
    return {"ai": not why, "why": why}
