"""Giọng của chủ máy, tạo từ bản thu chính họ gửi. File giọng chỉ nằm trên VPS (ASSETS/giong_toi.json), không có trong kho mã
và không chép sang máy phụ, nên video dùng giọng này luôn do VPS làm.

Chủ máy gửi file giọng vào chat của bot. Bot chỉ nhận file đã được đối chiếu với bản thu có lời đồng ý của chính người nói:
mã của file phải nằm trong DUOC_NHAN.
"""

import hashlib
import json
import os
from pathlib import Path

import giong_that

TEN_FILE, NHAN = "giong_toi.json", "Giọng của tôi"
DUOC_NHAN = set()  # sha256 của file giọng đã kiểm tra lời đồng ý
MAX = 200_000


def kiem(data: bytes) -> bool:
    return len(data) <= MAX and hashlib.sha256(data).hexdigest() in DUOC_NHAN


def nap(assets: Path):
    """Có file giọng thì thêm giọng "toi" cho tiến trình này và mọi tiến trình con."""
    f = Path(assets) / TEN_FILE
    os.environ[giong_that.OWN_ENV] = str(f)
    giong_that.use_own()


def luu(assets: Path, data: bytes):
    if not kiem(data):
        raise ValueError("file giọng chưa được kiểm tra")
    json.loads(data)
    f = Path(assets) / TEN_FILE
    tmp = f.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.chmod(0o600)
    os.replace(tmp, f)
    nap(assets)


def xoa(assets: Path) -> bool:
    f = Path(assets) / TEN_FILE
    co = f.exists()
    f.unlink(missing_ok=True)
    nap(assets)
    return co


def them_vao(chon: dict):
    """Thêm hoặc bỏ "Giọng của tôi" trong một bảng chọn giọng, đứng ngay sau "Tự động"."""
    cu = {k: v for k, v in chon.items() if k != "toi"}
    chon.clear()
    chon["auto"] = cu.pop("auto")
    if "toi" in giong_that.VOICES:
        chon["toi"] = NHAN
    chon.update(cu)
