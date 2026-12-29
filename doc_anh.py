"""Đọc chữ tiếng Việt trong ảnh cho mục Bán hàng: ảnh chụp màn hình và ảnh shop thiết kế (chữ kiểu, chữ đè lên ảnh, nhiều cột).

Dò vị trí từng dòng chữ bằng PP-OCRv6 tiny (Apache-2.0), đọc từng dòng bằng VietOCR vgg-seq2seq (Apache-2.0, bản ONNX của vemines/vietocr-onnx).
Chạy ngay trên máy, không gửi ảnh đi đâu. Lần đầu tải khoảng 155 MB.
"""
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path

NGUON = "https://huggingface.co/"
FILE = {
    "do.onnx": ("PaddlePaddle/PP-OCRv6_tiny_det_onnx/resolve/2ba1506c0380b8f0b03dd142459aac66d4421f6c/inference.onnx", "193bab7a04fca699a6c82e6abb5b81bdb28177f0abd4062552b04908dafb19f8"),
    "vgg_encoder.onnx": ("vemines/vietocr-onnx/resolve/049d43e7ba75961d51ab8acad13901f93b08c859/vgg_encoder.onnx", "37528399f7f4f166300a7701bfcf648765829211ba00c02b2952831278d5a185"),
    "vgg_encoder.onnx.data": ("vemines/vietocr-onnx/resolve/049d43e7ba75961d51ab8acad13901f93b08c859/vgg_encoder.onnx.data", "395df00d340fbb987e07315568cf567575cf31f7f962544734fec6ebe7c84b9e"),
    "vgg_decoder.onnx": ("vemines/vietocr-onnx/resolve/049d43e7ba75961d51ab8acad13901f93b08c859/vgg_decoder.onnx", "a77eb69679c27fa9a1ecc7903bb45b53b52cb37a03cf3d6cd93718c0b3c7aaa9"),
    "vocab.json": ("vemines/vietocr-onnx/resolve/049d43e7ba75961d51ab8acad13901f93b08c859/vocab.json", "b4ec9437ef82d952a65c101ea7ec6748a7168777c2d84cdb6a1bba7540bd163d"),
}
RONG, KHUC, GOI = 960, 1280, 128   # bề ngang khi dò chữ; ảnh dài thì dò từng khúc, hai khúc gối lên nhau
TIN = .75                          # dòng đọc kém chắc chắn hơn mức này thường là hình bị nhìn nhầm thành chữ
_MAY = {}


def tai() -> Path:
    import requests

    goc = Path(os.environ.get("HF_HOME") or Path.home() / ".cache", "doc-chu")
    goc.mkdir(parents=True, exist_ok=True)
    for ten, (duong, ma) in FILE.items():
        f = goc / ten
        if f.exists():
            continue
        tmp = goc / f"{ten}.{os.getpid()}"
        try:
            h = hashlib.sha256()
            with requests.get(NGUON + duong, stream=True, timeout=(15, 60)) as r, open(tmp, "wb") as o:
                r.raise_for_status()
                for b in r.iter_content(1 << 20):
                    h.update(b)
                    o.write(b)
            if h.hexdigest() != ma:
                raise ValueError("bộ đọc chữ tải về không đúng bản")
            os.replace(tmp, f)
        finally:
            tmp.unlink(missing_ok=True)
    return goc


def may() -> dict:
    if not _MAY:
        import onnxruntime as ort

        goc = tai()
        so = ort.SessionOptions()
        so.intra_op_num_threads = 1   # nhiều ảnh thì đọc song song mỗi ảnh một luồng, nhanh hơn dồn luồng vào một ảnh
        so.enable_cpu_mem_arena = False   # máy chủ ít RAM: dùng xong trả ngay
        for k, f in (("do", "do.onnx"), ("ma", "vgg_encoder.onnx"), ("giai", "vgg_decoder.onnx")):
            _MAY[k] = ort.InferenceSession(str(goc / f), so, providers=["CPUExecutionProvider"])
        _MAY["chu"] = json.loads((goc / "vocab.json").read_text(encoding="utf-8"))
    return _MAY


def do_dong(im) -> list:
    """Vị trí các dòng chữ: (giữa x, giữa y, dài, cao, góc nghiêng) theo điểm ảnh của im."""
    import cv2
    import numpy as np

    h, w = im.shape[:2]
    k = min(1.6, RONG / w)
    to = cv2.resize(im, (max(32, round(w * k / 32) * 32), max(32, round(h * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    H, W = to.shape[:2]
    out, buoc = [], KHUC - GOI
    for tren in range(0, max(1, H - GOI), buoc):
        o = to[tren:tren + KHUC]
        cao = o.shape[0]
        o = cv2.copyMakeBorder(o, 0, -cao % 32, 0, 0, cv2.BORDER_REPLICATE).astype(np.float32) / 255
        x = ((o - (.485, .456, .406)) / (.229, .224, .225)).transpose(2, 0, 1)[None].astype(np.float32)
        m = may()["do"].run(None, {"x": x})[0][0, 0]
        tu, den = (tren + GOI / 2 if tren else 0), (tren + KHUC - GOI / 2 if tren + KHUC < H else H)
        for c in cv2.findContours((m > .25).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            (cx, cy), (a, b), g = cv2.minAreaRect(c)
            if min(a, b) < 4 or not tu <= cy + tren < den:
                continue
            x0, y0, cw, ch = cv2.boundingRect(c)
            z = np.zeros((ch, cw), np.uint8)
            cv2.drawContours(z, [c - (x0, y0)], -1, 1, -1)
            if m[y0:y0 + ch, x0:x0 + cw][z > 0].mean() < .45:
                continue
            d = 2 * cv2.contourArea(c) * 1.5 / max(1, cv2.arcLength(c, True))
            a, b = a + d, b + d
            while g > 45:
                a, b, g = b, a, g - 90
            while g < -45:
                a, b, g = b, a, g + 90
            if a > .6 * b:   # chữ xếp dọc thì bỏ
                out.append((cx * w / W, (cy + tren) * h / H, a * w / W, b * h / H, g))
    return out


def cat(im, o) -> list:
    """Cắt một dòng thành ảnh nằm ngang. Dòng dài quá thì chia ở khoảng trống giữa hai từ."""
    import cv2
    import numpy as np

    cx, cy, a, b, g = o
    b *= 1.12
    M = cv2.getRotationMatrix2D((cx, cy), g, 1)
    M[0, 2] += a / 2 - cx
    M[1, 2] += b / 2 - cy
    c = cv2.warpAffine(im, M, (max(1, int(a)), max(1, int(b))), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    out = []
    while c.shape[1] > 13 * c.shape[0]:
        cao = c.shape[0]
        muc = cv2.blur(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY).std(0).astype(np.float32)[None], (max(3, cao // 5), 1))[0]
        tu, den = 7 * cao, min(12 * cao, c.shape[1] - cao)
        k = tu + int(muc[tu:den].argmin())
        out.append(c[:, :k])
        c = c[:, k:]
    return out + [c]


def doc_dong(cs: list) -> list:
    """[(chữ, độ chắc chắn)] của các dòng đã cắt."""
    import cv2
    import numpy as np

    m, out = may(), []
    for c in cs:
        w = min(512, max(32, -(-c.shape[1] * 32 // c.shape[0] // 10) * 10))
        x = cv2.cvtColor(cv2.resize(c, (w, 32), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32).transpose(2, 0, 1)[None] / 255
        nho, ma, chac = m["ma"].run(None, {"img": x})[0], [1], []
        for _ in range(64):
            p = m["giai"].run(None, {"tgt": np.array(ma, np.int64)[:, None], "memory": nho})[0][0, -1]
            j = int(p.argmax())
            if j == 2:
                break
            q = np.exp(p - p.max())
            ma.append(j)
            chac.append(float(q[j] / q.sum()))
        out.append(("".join(m["chu"][j - 4] for j in ma[1:] if 4 <= j < len(m["chu"]) + 4).strip(), sum(chac) / len(chac) if chac else 0))
    return out


def xep_khoi(ds: list) -> str:
    """Ghép các dòng sát nhau thành đoạn, để hai cột cạnh nhau không lẫn chữ. ds: [(chữ, ô)]."""
    khoi = []
    for chu, o in sorted(ds, key=lambda d: d[1][1]):
        x, y, a, b, _ = o
        for k in khoi:
            u, v, c, d, _ = k[-1][1]
            if .7 < b / d < 1.4 and y - v < 1.7 * max(b, d) and y - v > .5 * min(b, d) and min(x + a / 2, u + c / 2) - max(x - a / 2, u - c / 2) > .5 * min(a, c):
                k.append((chu, o))
                break
        else:
            khoi.append([(chu, o)])
    hang = []
    for k in sorted(khoi, key=lambda k: k[0][1][1]):   # đoạn cùng hàng thì trái trước
        if hang and abs(k[0][1][1] - hang[-1][0][0][1][1]) < .5 * k[0][1][3]:
            hang[-1].append(k)
        else:
            hang.append([k])
    noi = lambda k: re.sub(r"\n(?=[a-zà-ỹ])", " ", "\n".join(c for c, _ in k))   # dòng sau mở đầu bằng chữ thường là câu còn dở
    return "\n".join(noi(k) for h in hang for k in sorted(h, key=lambda k: k[0][1][0]))


def doc(im) -> str:
    """Chữ trong một ảnh PIL, mỗi đoạn một dòng."""
    import cv2
    import numpy as np

    a = cv2.cvtColor(np.asarray(im.convert("RGB")), cv2.COLOR_RGB2BGR)
    ds = []
    for o in do_dong(a):
        r = [q for q in doc_dong(cat(a, o)) if q[0]]
        if r and sum(p * len(c) for c, p in r) / sum(len(c) for c, _ in r) >= TIN:
            ds.append((" ".join(c for c, _ in r), o))
    return xep_khoi(ds)


if __name__ == "__main__":
    if sys.argv[1:] == ["--tai"]:
        tai()
    else:
        from PIL import Image

        for f in sys.argv[1:]:
            print(doc(Image.open(io.BytesIO(Path(f).read_bytes()))), "\n")
