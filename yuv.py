"""Ghép hình thẳng trên màu YUV 4:2:0, là dạng màu của video, để khỏi đổi cả khung sang RGB rồi đổi lại. Dùng khi nền là cảnh quay thật.

Một khung là ba mặt màu (y, u, v), u và v nhỏ bằng nửa mỗi chiều. Hình dán lên là ảnh RGBA đã nhân alpha như skia vẽ ra.
"""
import numpy as np


def _mix(rgb, kr: float, kg: float, kb: float):
    return rgb[..., 0] * np.float32(kr) + rgb[..., 1] * np.float32(kg) + rgb[..., 2] * np.float32(kb)


def _planes(px) -> tuple:
    """Màu bt709 chưa cộng phần gốc (16 và 128). u, v lấy trung bình từng ô 2×2."""
    rgb = px[..., :3].astype(np.float32)
    h, w = rgb.shape[:2]
    small = rgb.reshape(h // 2, 2, w // 2, 2, 3).mean((1, 3))
    return (_mix(rgb, .18259, .61423, .06201), _mix(small, -.10064, -.33857, .43922), _mix(small, .43922, -.39894, -.04027))


def convert(px) -> tuple:
    """Ảnh đặc, cạnh chẵn -> (y, u, v)."""
    y, u, v = _planes(px)
    return tuple((p + g + .5).astype(np.uint8) for p, g in ((y, 16), (u, 128), (v, 128)))


class Patch:
    """Một hình có phần trong suốt, cạnh chẵn, tính sẵn để dán nhanh nhiều lần vào chỗ có toạ độ chẵn."""

    def __init__(self, px):
        h, w = px.shape[:2]
        a = px[..., 3].astype(np.float32) / 255
        small = a.reshape(h // 2, 2, w // 2, 2).mean((1, 3))
        self.size = w, h
        self.parts = []
        for p, k, g in zip(_planes(px), (a, small, small), (16, 128, 128)):
            keep = np.rint(256 * (1 - k)).astype(np.uint16)
            add = np.clip(256 * (p + g * k) + 128, 0, 65535 - 255 * keep.astype(np.float32)).astype(np.uint16)
            self.parts.append((keep, add))

    def put(self, frame: tuple, x: int, y: int):
        """Phần thò ra ngoài khung thì bỏ."""
        w, h = self.size
        H, W = frame[0].shape
        x0, y0, x1, y1 = max(0, -x), max(0, -y), min(w, W - x), min(h, H - y)
        if x0 >= x1 or y0 >= y1:
            return
        for plane, (keep, add), d in zip(frame, self.parts, (1, 2, 2)):
            cut = np.s_[y0 // d:y1 // d, x0 // d:x1 // d]
            spot = plane[(y + y0) // d:(y + y1) // d, (x + x0) // d:(x + x1) // d]
            t = spot * keep[cut]
            t += add[cut]
            t >>= 8
            spot[...] = t
