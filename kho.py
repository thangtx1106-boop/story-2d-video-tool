"""Kho dùng chung giữa các tiến trình: thông tin nhân vật và tranh đã vẽ, lưu bằng pickle trong thư mục ASSETS.

Chạy được cả trên Linux (VPS, GitHub Actions) lẫn Windows (máy phụ, xem may_windows.py).
"""
import contextlib
import os
import pickle
import threading
import time
from pathlib import Path


@contextlib.contextmanager
def file_lock(path):
    """Khoá giữa các tiến trình."""
    with open(path, "a+b") as f:
        if os.name == "nt":
            import msvcrt

            while True:
                f.seek(0)
                try:
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.05)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX)
            yield


class FileDict(dict):
    """Thay cho modal.Dict: lưu vào file pickle trong thư mục ASSETS."""

    def __init__(self, path):
        super().__init__()
        self.path = Path(path)
        self.lock = threading.RLock()  # nhiều ảnh vẽ xong cùng lúc: ghi lần lượt, không thì mất mục trong kho
        if self.path.exists():
            with file_lock(self.path.with_suffix(".lock")):  # Windows không cho thay file đang có người đọc
                self.update(self.on_disk())

    def on_disk(self) -> dict:
        try:
            return pickle.loads(self.path.read_bytes())
        except Exception:
            return {}

    @contextlib.contextmanager
    def edit(self):
        """Sửa bản trên đĩa. Tiến trình khác (video đang làm, thêm nhân vật từ giao diện web) có thể vừa ghi mục mới,
        nên đọc lại trước khi ghi chứ không chép đè cả kho."""
        with self.lock, file_lock(self.path.with_suffix(".lock")):
            data = self.on_disk()
            yield data
            tmp = self.path.with_suffix(".tmp")
            tmp.write_bytes(pickle.dumps(data))
            tmp.replace(self.path)

    def save(self):
        with self.edit() as data:
            data.update(self.items())

    def __setitem__(self, k, v):
        with self.edit() as data:
            super().__setitem__(k, v)
            data[k] = v

    def pop(self, k, *default):
        with self.edit() as data:
            data.pop(k, None)
            return super().pop(k, *default)

    def keys(self):
        with self.lock:
            return list(super().keys())


def khong_anh(d: dict) -> dict:
    """Kho để gửi bằng JSON giữa hai máy: bỏ ảnh xem trước (bytes) nằm trong thông tin nhân vật, hình thật thì đã chép riêng từng file."""
    return {k: {a: b for a, b in m.items() if not isinstance(b, bytes)} if isinstance(m, dict) else m for k, m in d.items()}
