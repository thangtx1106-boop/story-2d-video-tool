"""Khung viền cho truyện audio dùng video của chủ máy: video nằm khung bo góc ở giữa, hai bên là viền hồng có tên kênh, logo,
hình mèo và các nút Like, Subscribe, Share. Tất cả vẽ bằng code (skia).

Tên kênh và logo riêng lưu trong ASSETS/vien nên theo sang máy phụ. Chưa có logo riêng thì dùng logo của lệnh /logo.
Phần đầu file không cần skia vì bot trên VPS có dùng; ảnh xem trước vẽ trong tiến trình riêng: python khung_vien.py ra.jpg [ảnh giữa khung]
"""
import hashlib
import io
import json
import math
import os
import random
import re
import sys
import unicodedata
from pathlib import Path

import logo

SIZE = (1920, 1080)
BOX = (464, 0, 1456, 1080)         # khung video ở giữa, gần vuông nên video quay dọc cũng hợp
BOX_SIZE = (BOX[2] - BOX[0], BOX[3] - BOX[1])
ROUND = 130
AREA = (BOX[0] + 44, BOX[2] - 44, 44, 880)  # logo chạy và chữ ở góc chỉ nằm trong khung giữa: trái, phải, trên, dưới
NAME_MAX = 40


# --- tên kênh và logo đã lưu ---

def clean(text) -> str:
    s = re.sub(r"[^\w\s.,:!?&+'’|–-]", "", unicodedata.normalize("NFC", str(text or "")).replace("_", " "))
    return " ".join(s.split())[:NAME_MAX].strip()


def _file(assets, name: str) -> Path:
    return Path(assets, "vien", name)


def name(assets) -> str:
    try:
        return clean(json.loads(_file(assets, "chon.json").read_text(encoding="utf-8")).get("name"))
    except (OSError, ValueError, AttributeError):
        return ""


def save_name(assets, text):
    logo._write(_file(assets, "chon.json"), json.dumps({"name": clean(text)}, ensure_ascii=False).encode())


def own_logo(assets):
    f = _file(assets, "logo.png")
    return f if f.exists() else None


def save_logo(assets, data: bytes):
    """ValueError nếu ảnh không dùng được."""
    logo._write(_file(assets, "logo.png"), logo.read_image(data))


def drop_logo(assets):
    _file(assets, "logo.png").unlink(missing_ok=True)


def version(assets) -> str:
    """Đổi khi hình viền đổi, để biết lúc nào phải vẽ lại ảnh xem trước."""
    marks = [f.stat().st_mtime_ns if f.exists() else 0 for f in (own_logo(assets) or logo.source(assets), Path(__file__))]
    return hashlib.md5(json.dumps([name(assets), marks, logo.settings(assets)]).encode()).hexdigest()[:12]


def logo_image(assets):
    """Logo đặt trên viền trái, đã bỏ nền; None nếu chủ máy tắt logo và không đưa logo riêng."""
    from PIL import Image

    own, o = own_logo(assets), logo.settings(assets)
    if not own and not o["on"]:
        return None
    with Image.open(own or logo.source(assets)) as im:
        im = logo.cut_out(im.convert("RGBA"), o["back"])
    im = im.crop(im.getchannel("A").getbbox())
    im.thumbnail((300, 270), Image.LANCZOS)
    return im


# --- vẽ ---

LOOP = 12  # giây. Mọi hình động trên viền lặp lại đúng sau ngần này giây, nên chỉ phải vẽ một vòng cho cả truyện (loop)


def wave(at: float, times: int, shift: float = 0) -> float:
    """Dao động êm, đúng `times` nhịp mỗi vòng."""
    return math.sin(at * math.tau * times / LOOP + shift)


class Border:
    """draw() vẽ một khung hình. at: giây tính từ đầu video, để hình động chạy liền qua các câu."""

    def __init__(self, title: str, mark=None):
        import skia

        import stickman as sm

        self.skia, self.sm, self.title = skia, sm, title
        self.box = skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(*BOX), ROUND, ROUND)
        surf = skia.Surface(*SIZE)
        self.still(surf.getCanvas(), mark)
        self.base = surf.makeImageSnapshot()

    def draw(self, c, image, at: float):
        skia = self.skia
        c.drawImage(self.base, 0, 0)
        c.save()
        c.clipRRect(self.box, skia.ClipOp.kIntersect, True)
        if image is None:
            c.drawColor(0xFF3A2530)
        else:
            c.drawImageRect(image, skia.Rect.MakeLTRB(*BOX), skia.SamplingOptions(skia.FilterMode.kLinear))
        c.restore()
        self.sparkles(c, at)
        y = self.paws_y
        self.paw(c, 160, y, -16 + 7 * wave(at, 4))
        self.paw(c, 305, y + 28, 14 + 7 * wave(at, 4, 1.6))
        self.cat(c, 1688, 330 + 7 * wave(at, 3), at)
        self.buttons(c, at)

    # phần đứng yên: nền hồng, tên kênh, logo

    def still(self, c, mark):
        import numpy as np
        from PIL import Image

        skia, sm = self.skia, self.sm
        W, H = SIZE
        rng = np.random.default_rng(5)
        soft = lambda shape: np.asarray(Image.fromarray(rng.random(shape).astype(np.float32)).resize(SIZE, Image.BICUBIC))  # noqa: E731
        k = np.clip(.62 * soft((3, 13)) + .38 * soft((5, 5)), 0, 1)[..., None]  # vệt sáng tối mềm chạy dọc
        rgb = np.array([214, 176, 184]) * (1 - k) + np.array([252, 218, 219]) * k
        px = np.dstack([rgb, np.full((H, W, 1), 255)]).round().astype(np.uint8)
        c.drawImage(skia.Image.fromarray(px, colorType=skia.kRGBA_8888_ColorType), 0, 0)
        c.drawRRect(self.box, sm.paint(0x66804858, blur=22))

        x, y = BOX[0] / 2, 110
        lines, size = self.wrap(self.title)
        step = size * 1.12
        for i, line in enumerate(lines):
            self.splash(c, x, y + step * i + size * .5, sm.text_width(line, "round", size), size, i)
        for i, line in enumerate(lines):
            sm.text(c, line, x, y + step * i + size * .84, size, "round", 0xFFFFFFFF, outline=size * .1, outline_col=0xFF17121A)
        end = y + step * len(lines) if lines else 60
        self.paws_y = end + 130
        if mark:
            im = skia.Image.fromarray(np.array(mark), colorType=skia.kRGBA_8888_ColorType)
            c.drawImage(im, x - mark.width / 2, (self.paws_y + 130 + H - 40) / 2 - mark.height / 2)

    def wrap(self, title: str) -> tuple:
        """Chữ to nhất mà vẫn vừa bề ngang viền, nhiều nhất 3 dòng."""
        width = lambda s, size: self.sm.text_width(s, "round", size)  # noqa: E731
        for size in range(94, 23, -2):
            lines = []
            for word in title.split():
                if lines and width(f"{lines[-1]} {word}", size) <= 396:
                    lines[-1] += " " + word
                else:
                    lines.append(word)
            if len(lines) <= 3 and all(width(s, size) <= 396 for s in lines):
                break
        return lines, size

    def splash(self, c, x, y, w, size, seed):
        """Vệt màu nước sau tên kênh."""
        rng = random.Random(seed + 3)
        for _ in range(int(w / 7)):
            col = rng.choice((0xFFF48FB1, 0xFFF8A9C2, 0xFFFFC1D3, 0xFFEE7FA5))
            c.drawCircle(x + rng.uniform(-.5, .5) * (w + 24), y + rng.uniform(-.55, .55) * size, rng.uniform(.14, .3) * size, self.sm.paint(col, a=.5))

    # phần động

    def sparkles(self, c, at):
        rng = random.Random(11)
        for i in range(16):
            x = rng.uniform(20, 440) + (1460 if i % 2 else 0)
            y, speed, phase, r = rng.uniform(0, 1080), rng.uniform(10, 24), rng.uniform(0, 6), rng.uniform(2.5, 5.5)
            life = (at / LOOP + i / 16) % 1  # mỗi đốm hiện dần, bay lên rồi mờ hẳn trước khi về chỗ cũ
            a = min(1, 4 * life, 4 * (1 - life)) * (.25 + .75 * max(0, wave(at, 3, phase)))
            c.drawCircle(x + 14 * wave(at, 1, phase), (y - life * LOOP * speed) % 1080, r, self.sm.paint(0xFFFFE9A8, a=a))

    def paw(self, c, x, y, turn):
        """Một chân mèo trắng, đệm hồng, vẫy quanh cổ tay."""
        skia, p = self.skia, self.sm.paint
        c.save()
        c.translate(x, y + 60)
        c.rotate(turn)
        c.translate(0, -60)
        shapes = [(0, 0, 50, 46), (-36, -30, 19, 22), (-13, -47, 19, 23), (13, -47, 19, 23), (36, -30, 19, 22)]
        for col, grow in ((0x40804858, 7), (0xFFFFFFFF, 0)):
            c.drawRoundRect(skia.Rect.MakeLTRB(-37 - grow, 0, 37 + grow, 92 + grow), 16, 16, p(col))
            for cx, cy, rx, ry in shapes:
                c.drawOval(skia.Rect.MakeLTRB(cx - rx - grow, cy - ry - grow, cx + rx + grow, cy + ry + grow), p(col))
        pink = p(0xFFF7A8BC)
        c.drawOval(skia.Rect.MakeLTRB(-23, -8, 23, 27), pink)
        for cx, cy, rx, ry in shapes[1:]:
            c.drawOval(skia.Rect.MakeLTRB(cx - 8, cy - 7, cx + 8, cy + 12), pink)
        c.restore()

    def cat(self, c, x, y, at):
        """Mèo cam trắng ôm trái tim."""
        skia, p = self.skia, self.sm.paint
        oval = lambda cx, cy, rx, ry, col, **k: c.drawOval(skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry), p(col, **k))  # noqa: E731

        def shape(points, col, width=0.0):
            path = skia.Path()
            path.addPoly([skia.Point(*q) for q in points], True)
            pen = p(col, width)
            pen.setStrokeJoin(skia.Paint.kRound_Join)
            c.drawPath(path, pen)

        c.save()
        c.translate(x, y)
        ears = [[(s * 104, -36), (s * 100, -128), (s * 24, -88)] for s in (-1, 1)]
        for e in ears:  # viền trắng như nhãn dán
            shape(e, 0xFFFFFFFF, 34)
        oval(0, 0, 131, 113, 0xFFFFFFFF)
        for e in ears:
            shape(e, 0xFFF3B26B)
            shape(e, 0xFFF3B26B, 12)
            mid = [sum(q[k] for q in e) / 3 for k in (0, 1)]
            shape([(mid[0] + (a - mid[0]) * .5, mid[1] + (b - mid[1]) * .5) for a, b in e], 0xFFFBC9CF)
        c.save()
        head = skia.Path()
        head.addOval(skia.Rect.MakeLTRB(-118, -100, 118, 100))
        c.clipPath(head, True)
        c.drawColor(0xFFFFF8EF)
        oval(-88, -70, 82, 72, 0xFFF3B26B)
        oval(88, -70, 82, 72, 0xFFF3B26B)
        for s in (-1, 0, 1):
            c.drawLine(s * 18, -98, s * 14, -66, p(0xFFD98E45, 8))
        c.restore()
        shut = at % 4 < .16
        for s in (-1, 1):
            if shut:
                c.drawArc(skia.Rect.MakeLTRB(s * 48 - 20, -16, s * 48 + 20, 12), 20, 140, False, p(0xFF2A1D22, 7))
            else:
                oval(s * 48, -4, 21, 25, 0xFF2A1D22)
                oval(s * 48 - 7, -13, 8, 9, 0xFFFFFFFF)
                oval(s * 48 + 7, 6, 4, 5, 0xFFFFFFFF, a=.8)
            oval(s * 78, 34, 22, 13, 0xFFFF8FA8, a=.75)
            for dy in (-6, 8):
                c.drawLine(s * 92, 24 + dy, s * 142, 18 + dy * 2.2, p(0xFF8A6A62, 3))
            c.drawArc(skia.Rect.MakeLTRB(s * 11 - 11, 26, s * 11 + 11, 46), 0, 180, False, p(0xFF2A1D22, 5))
        shape([(-9, 22), (9, 22), (0, 32)], 0xFFF07F96, 5)
        beat = 1 + .07 * max(0, wave(at, 10))
        c.save()
        c.translate(0, 98)
        c.scale(beat, beat)
        heart = skia.Path()
        heart.moveTo(0, 42)
        heart.cubicTo(-78, -8, -44, -58, 0, -24)
        heart.cubicTo(44, -58, 78, -8, 0, 42)
        c.drawPath(heart, p(0xFFFFFFFF, 14))
        c.drawPath(heart, p(0xFFFF5C80))
        c.restore()
        for s in (-1, 1):
            oval(s * 60, 106, 34, 25, 0xFFFFFFFF)
            oval(s * 60, 106, 29, 20, 0xFFFFF0DF)
            for dx in (-9, 5):
                c.drawLine(s * 60 + dx + 2, 96, s * 60 + dx + 2, 108, p(0xFFE2C3A8, 4))
        c.restore()

    def buttons(self, c, at):
        """Con trỏ lần lượt bấm từng nút, bấm xong nút sáng màu lên, hết vòng thì lại từ đầu."""
        skia, sm = self.skia, self.sm
        x, now = 1688, at % LOOP
        rows = [("LIKE", 580, 340, 0xFF2F7DF6, 2.0), ("SUBSCRIBE", 700, 408, 0xFFE8283C, 4.2), ("SHARE", 820, 340, 0xFF21A366, 6.4)]
        for name_, y, w, col, hit in rows:
            press = 1 - .06 * max(0, 1 - abs(now - hit) / .18)
            on = sm.ramp(now, hit, .2) * (1 - sm.ramp(now, 11.3, .6))
            c.save()
            c.translate(x, y)
            c.scale(press, press)
            r = skia.Rect.MakeXYWH(-w / 2, -44, w, 88)
            c.drawRoundRect(r.makeOffset(0, 5), 16, 16, sm.paint(0x50502838, blur=5))
            c.drawRoundRect(r, 16, 16, sm.paint(0xFF77747A))
            c.drawRoundRect(r, 16, 16, sm.paint(col, a=on))
            icon = name_ != "SUBSCRIBE"
            c.save()
            c.skew(-.16, 0)
            sm.text(c, name_, -34 if icon else 0, 19, 56 if icon else 58, "round", 0xFFFFFFFF, bold=2)
            c.restore()
            if name_ == "LIKE":
                self.thumb(c, 98, 0)
            elif name_ == "SHARE":
                pen = sm.paint(0xFFFFFFFF, 7)
                for q in ((134, -22), (134, 22)):
                    c.drawLine(100, 0, *q, pen)
                for q in ((100, 0), (134, -22), (134, 22)):
                    c.drawCircle(*q, 11, sm.paint(0xFFFFFFFF))
            c.restore()
        stops = [(0, 1790, 930)] + [(hit - .3, x + w * .34, y + 14) for _, y, w, _, hit in rows] + [(9, 1790, 930)]
        px, py = stops[-1][1:]
        for (t0, x0, y0), (t1, x1, y1) in zip(stops, stops[1:]):
            if now < t1:
                k = sm.smooth((now - max(t0, t1 - 1.1)) / (t1 - max(t0, t1 - 1.1)))
                px, py = sm.lerp(x0, x1, k), sm.lerp(y0, y1, k)
                break
        arrow = skia.Path()
        arrow.addPoly([skia.Point(px + a * 1.15, py + b * 1.15) for a, b in
                       ((0, 0), (0, 62), (15, 49), (26, 74), (40, 68), (29, 43), (49, 43))], True)
        c.drawPath(arrow, sm.paint(0xFFE0202F, 11))
        c.drawPath(arrow, sm.paint(0xFFFFFFFF))

    def thumb(self, c, x, y):
        skia, sm = self.skia, self.sm
        c.save()
        c.translate(x, y)
        c.drawRoundRect(skia.Rect.MakeLTRB(-30, -6, -14, 28), 4, 4, sm.paint(0xFFBFE0FF))
        path = skia.Path()
        path.moveTo(-9, -4)
        path.lineTo(5, -30)
        path.quadTo(20, -30, 15, -7)
        path.lineTo(32, -7)
        path.quadTo(39, -4, 35, 5)
        path.lineTo(29, 24)
        path.quadTo(27, 28, 20, 28)
        path.lineTo(-9, 28)
        path.close()
        c.drawPath(path, sm.paint(0xFFFFFFFF))
        c.restore()


# --- một vòng hình động của hai bên viền, vẽ sẵn dạng YUV để lúc dựng chỉ việc chép vào (audio_story.render_footage) ---

SIDES = ((0, BOX[0]), (BOX[2], SIZE[0]))  # hình động chỉ nằm ở hai bên khung giữa
CELL = 8                                  # chỉ nhớ những ô 8×8 khác với viền đứng yên, nên cả vòng nặng khoảng 100 MB


def cells(plane, n: int):
    """Nhìn một mặt màu theo từng ô n×n: [hàng, cột] -> ô."""
    h, w = plane.shape
    return plane.reshape(h // n, n, w // n, n).swapaxes(1, 2)


def _loop_part(job) -> list:
    """Chạy trong tiến trình riêng. Mỗi khung: (vị trí các ô khác nền, màu Y, U, V của chúng)."""
    import numpy as np
    import skia

    import yuv

    title, mark, base, frames, fps = job
    border = Border(title, mark)
    px = np.zeros((SIZE[1], SIZE[0], 4), np.uint8)
    c = skia.Surface(px, colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kPremul_AlphaType).getCanvas()
    still = np.load(base)
    out = []
    for f in frames:
        border.draw(c, None, f / fps)
        diff = np.zeros((SIZE[1] // CELL, SIZE[0] // CELL), bool)
        for a, b in SIDES:
            d = (px[:, a:b].view(np.uint32) != still[:, a:b].view(np.uint32))[..., 0]
            diff[:, a // CELL:b // CELL] = cells(d, CELL).any((2, 3))
        at = np.flatnonzero(diff)
        ys, xs = np.divmod(at, SIZE[0] // CELL)
        blocks = px.reshape(SIZE[1] // CELL, CELL, SIZE[0] // CELL, CELL, 4).swapaxes(1, 2)[ys, xs]
        y, u, v = yuv.convert(blocks.reshape(-1, CELL, 4))
        n = CELL // 2
        out.append((at.astype(np.int32), y.reshape(-1, CELL, CELL), u.reshape(-1, n, n), v.reshape(-1, n, n)))
    return out


def loop(title: str, mark, folder: str, fps: int, pool, workers: int) -> str:
    """Vẽ một vòng vào thư mục folder, trả về thư mục đó. pool: các tiến trình dùng để vẽ song song."""
    import numpy as np
    import skia

    os.makedirs(folder, exist_ok=True)
    still = Border(title, mark).base.toarray(colorType=skia.kRGBA_8888_ColorType)
    base = os.path.join(folder, "still.npy")
    np.save(base, still)
    import yuv

    np.savez(os.path.join(folder, "base.npz"), **dict(zip("yuv", yuv.convert(still))))
    todo, k = range(LOOP * fps), LOOP * fps // workers + 1
    parts = pool.map(_loop_part, [(title, mark, base, todo[i:i + k], fps) for i in range(0, len(todo), k)])
    frames = [x for part in parts for x in part]
    for j, key in enumerate(("at", "y", "u", "v")):
        np.save(os.path.join(folder, f"{key}.npy"), np.concatenate([x[j] for x in frames]))
    np.save(os.path.join(folder, "first.npy"), np.cumsum([0] + [len(x[0]) for x in frames]))
    os.remove(base)
    return folder


def preview(assets, out: str, middle: str = ""):
    import numpy as np
    import skia
    from PIL import Image, ImageOps

    surf, image = skia.Surface(*SIZE), None
    if middle:
        im = ImageOps.fit(Image.open(middle).convert("RGBA"), BOX_SIZE)
        image = skia.Image.fromarray(np.array(im), colorType=skia.kRGBA_8888_ColorType)
    Border(name(assets), logo_image(assets)).draw(surf.getCanvas(), image, 4.6)
    buf = io.BytesIO()
    Image.fromarray(surf.toarray(colorType=skia.kRGBA_8888_ColorType)).convert("RGB").resize((960, 540), Image.LANCZOS).save(buf, "JPEG", quality=88)
    logo._write(Path(out), buf.getvalue())


if __name__ == "__main__":
    preview(os.environ["ASSETS"], *sys.argv[1:3])
