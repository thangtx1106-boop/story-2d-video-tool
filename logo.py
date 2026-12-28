"""Logo của chủ kênh, gắn vào mọi video từ đầu đến cuối, và chữ ở góc (số tập) nếu người dùng có ghi.

Mặc định logo chạy chéo chậm qua vùng giữa khung và nảy lại ở mép, để người lấy lại video không cắt hay che được.
logo-kenh.png là logo của kênh; ảnh gửi qua bot thì lưu trong ASSETS/logo cùng các lựa chọn và được dùng thay.
Lúc dựng hình, mark() cho ra dấu logo đã thu nhỏ, label() cho ra chữ ở góc, stamp() dán chúng lên từng khung. Mọi vị trí đều tránh phụ đề và nút của TikTok.
"""
import io
import json
import os
import re
import unicodedata
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

W, H = 1080, 1920
MARGIN, TOP, BOTTOM = 36, 130, 1450  # trên cùng là thanh tab TikTok, dưới 1450 là phụ đề
RIGHT, LOW = 930, 1250               # logo chạy: chừa cột nút TikTok bên phải, dừng trên phụ đề
STEP = (3, 2)                        # số điểm ảnh mỗi khung, số nguyên cho khỏi rung (90 và 60 điểm mỗi giây)
UPRIGHT = (W, TOP, BOTTOM, RIGHT, LOW)
WIDE = (1920, 36, 880, 1884, 880)    # video ngang cho YouTube: không có nút che, chỉ tránh phụ đề ở đáy
CHANNEL_LOGO = Path(__file__).with_name("logo-kenh.png")
POS = {"run": "Chạy", "tl": "Trên trái", "tr": "Trên phải", "bl": "Dưới trái"}  # dưới phải bị cột nút TikTok che
SIZES = {"nho": ("Nhỏ", 130), "vua": ("Vừa", 160), "to": ("To", 215)}
ALPHAS = {"ro": ("Rõ", 1.0), "hoi": ("Hơi mờ", 0.85), "mo": ("Mờ", 0.55)}
BACKS = {"auto": "Tự bỏ nền trắng", "tron": "Lấy hình tròn", "giu": "Giữ nền"}
LABEL_POS = {"tl": "Trên trái", "tr": "Trên phải", "bl": "Dưới trái"}
LABEL_MAX, LABEL_WIDTH = 24, 560     # số ký tự, bề ngang tối đa trong khung
DEFAULT = {"on": True, "pos": "run", "size": "vua", "alpha": "hoi", "back": "auto"}
CHOICES = {"pos": POS, "size": SIZES, "alpha": ALPHAS, "back": BACKS}


def _file(assets, name: str = "goc.png") -> Path:
    return Path(assets, "logo", name)


def _write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def source(assets) -> Path:
    own = _file(assets)
    return own if own.exists() else CHANNEL_LOGO


def settings(assets) -> dict:
    try:
        got = json.loads(_file(assets, "chon.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = {}
    out = {**DEFAULT, "on": bool(got.get("on", True))}
    out.update({k: got[k] for k, allowed in CHOICES.items() if got.get(k) in allowed})
    return out


def choose(assets, **change):
    _write(_file(assets, "chon.json"), json.dumps({**settings(assets), **change}).encode())


def read_image(data: bytes) -> bytes:
    """Ảnh người dùng gửi, thu nhỏ và chuyển sang PNG. Ảnh không dùng được thì báo ValueError."""
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGBA")
    except Exception as e:
        raise ValueError("không đọc được ảnh") from e
    im.thumbnail((1000, 1000), Image.LANCZOS)
    if cut_out(im, "auto").getbbox() is None:
        raise ValueError("ảnh trống, không có hình nào")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def save(assets, data: bytes):
    """Để riêng ảnh logo mới, chờ người dùng xác nhận (use_pending) mới dùng."""
    _write(_file(assets, "moi.png"), read_image(data))


def use_pending(assets) -> bool:
    try:
        os.replace(_file(assets, "moi.png"), _file(assets))
        return True
    except OSError:
        return False


def cut_out(im: Image.Image, back: str) -> Image.Image:
    """Bỏ nền: "auto" bỏ nền trắng nối liền với mép ảnh, "tron" lấy hình tròn lớn nhất ở giữa. Ảnh trong suốt sẵn thì giữ nguyên."""
    import cv2
    import numpy as np

    a = np.asarray(im).astype(np.float32)
    if back == "giu" or (a[..., 3] < 250).mean() > .01:
        return im
    if back == "tron":
        d = min(im.size)
        x, y = (im.width - d) // 2, (im.height - d) // 2
        im = im.crop((x, y, x + d, y + d))
        disc = Image.new("L", (4 * d, 4 * d), 0)
        ImageDraw.Draw(disc).ellipse((12, 12, 4 * d - 13, 4 * d - 13), fill=255)
        im.putalpha(disc.resize((d, d), Image.LANCZOS))
        return im
    rgb = a[..., :3]
    edge = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.median(edge, axis=0)
    if bg.min() < 235:
        return im
    if (np.abs(edge - bg).max(axis=1) < 30).mean() < .8:  # mép ảnh nhiều màu: không phải nền trơn
        return im
    dist = np.abs(rgb - bg).max(axis=2)
    _, lab = cv2.connectedComponents((dist < 26).astype(np.uint8), connectivity=4)
    rim = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    out = np.isin(lab, rim[rim > 0])
    near = cv2.dilate(out.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ~out
    alpha = np.where(out, 0.0, np.where(near, np.clip(dist / 140, 0, 1), 1.0))
    k = np.maximum(alpha, .05)[..., None]
    rgb = np.where(near[..., None], np.clip((rgb - bg * (1 - k)) / k, 0, 255), rgb)  # viền không còn lẫn màu nền
    return Image.fromarray(np.dstack([rgb, alpha * 255]).round().astype(np.uint8), "RGBA")


def mark(assets, own=None):
    """own: dùng ảnh này thay cho logo đã lưu. (ảnh logo đã thu nhỏ, kiểu chạy hoặc góc, lề mờ quanh ảnh) cho place() và stamp(); None nếu đang tắt logo."""
    import numpy as np

    o = settings(assets)
    if not o["on"]:
        return None
    with Image.open(own or source(assets)) as src:
        im = cut_out(src.convert("RGBA"), o["back"])
    im = im.crop(im.getchannel("A").getbbox())
    k = SIZES[o["size"]][1] / max(im.size)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    px = np.asarray(im).astype(np.float32)
    lum = (px[..., :3] @ [.299, .587, .114])[px[..., 3] > 128]
    dark = lum.size and lum.mean() < 110
    pad = 14  # quầng mờ quanh logo để nổi trên cả nền sáng lẫn nền tối
    out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    shape = out.getchannel("A")
    shape.paste(im.getchannel("A"), (pad, pad))
    glow = shape.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(4))
    halo = Image.new("RGBA", out.size, (255, 255, 255, 0) if dark else (0, 0, 0, 0))
    halo.putalpha(glow.point(lambda v: int(v * (.75 if dark else .4))))
    out.paste(im, (pad, pad))
    out = Image.alpha_composite(halo, out)
    strength = ALPHAS[o["alpha"]][1]
    out.putalpha(out.getchannel("A").point(lambda v: int(v * strength)))
    return out, o["pos"], pad


def clean_label(text) -> str:
    """Chữ ở góc: một dòng, bỏ emoji và ký tự lạ mà phông chữ không có."""
    s = re.sub(r"[^\w\s.,:;!?/()&+#%'\"|–-]", "", unicodedata.normalize("NFC", str(text or "")))
    return " ".join(s.split())[:LABEL_MAX].strip()


def next_label(text: str) -> str:
    """Chữ ở góc cho tập sau: "Tập 1" thành "Tập 2", giữ nguyên phần còn lại."""
    return re.sub(r"\b((?:tập|phần)\s*)(\d+)", lambda m: m[1] + str(int(m[2]) + 1).zfill(len(m[2])), text, count=1, flags=re.I)


def label(text: str, pos: str, font, under=None):
    """Chữ ở góc, cùng dạng với mark(); None nếu không có chữ. font: hàm cỡ chữ -> phông.
    under: dấu logo; logo đứng yên cùng góc thì chữ xếp sát cạnh nó, không đè lên."""
    text = clean_label(text)
    if not text:
        return None
    size = 60
    while size > 30 and font(size).getlength(text) > LABEL_WIDTH - 56:
        size -= 2
    f, h = font(size), round(size * 1.5)
    pill = Image.new("RGBA", (round(f.getlength(text)) + 56, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(pill)
    d.rounded_rectangle((0, 0, pill.width - 1, h - 1), h // 3, fill=(16, 18, 28, 190))
    d.text((pill.width / 2, h / 2), text, font=f, fill=(255, 255, 255, 255), anchor="mm")
    gap = under[0].height - 2 * under[2] + 14 if under and under[1] == pos else 0
    if not gap:
        return pill, pos, 0
    out = Image.new("RGBA", (pill.width, h + gap), (0, 0, 0, 0))
    out.paste(pill, (0, 0 if pos == "bl" else gap))
    return out, pos, 0


def place(m, f: int, wide: bool = False, area=None) -> tuple:
    """Góc trên trái của dấu logo (hoặc chữ ở góc) ở khung thứ f, đếm từ đầu video. wide: khung ngang 1920×1080.
    area: chỉ đặt trong vùng (trái, phải, trên, dưới) này."""
    im, pos, pad = m
    W, TOP, BOTTOM, RIGHT, LOW = WIDE if wide else UPRIGHT
    left, right = MARGIN, W - MARGIN
    if area:
        left, right, TOP, BOTTOM = area
        RIGHT, LOW = right, BOTTOM
    w, h = im.width - 2 * pad, im.height - 2 * pad
    if pos == "run":
        spans = (RIGHT - left - w, LOW - TOP - h)
        x, y = (at + n - abs((f * v) % (2 * n) - n) for at, n, v in zip((left, TOP), spans, STEP))
    else:
        x = right - w if pos == "tr" else left
        y = BOTTOM - h if pos == "bl" else TOP
    return x - pad, y - pad


def stamp(frame: Image.Image, marks: list, f: int = 0) -> Image.Image:
    """Khung thứ f của video, có logo và chữ ở góc (cái sau nằm trên cái trước). Trả về bản mới, vì khung gốc có thể được dùng lại cho khung sau."""
    if not marks:
        return frame
    frame = frame.copy()
    for m in marks:
        frame.paste(m[0], place(m, f), m[0])
    return frame


def preview(assets) -> bytes:
    """Ảnh JPEG xem trước: logo trên một bối cảnh đã lưu, đúng cỡ như trong video; logo chạy thì ở một chỗ giữa đường."""
    bgs = sorted(Path(assets, "bg_tp").glob("*.png"), key=lambda f: -f.stat().st_mtime)
    try:
        frame = ImageOps.fit(Image.open(bgs[0]).convert("RGB"), (W, H))
    except (IndexError, OSError):
        frame = ImageChops.offset(Image.linear_gradient("L").resize((W, H)), 0, H // 2)
        frame = ImageOps.colorize(frame, (52, 64, 110), (226, 232, 244))
    m = mark(assets)
    buf = io.BytesIO()
    stamp(frame, [m] if m else [], 150).resize((W // 2, H // 2), Image.LANCZOS).save(buf, "JPEG", quality=88)
    return buf.getvalue()
