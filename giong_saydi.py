"""Giọng đọc của SaydiVoice (voice.saydi.ai) cho mục Bán hàng, có biểu cảm (à, thở dài, cười).

Khoá do người dùng dán trong app, chỉ nằm trong DATA/saydi.json trên máy của họ: không đưa ra trang, nhật ký, bản sao lưu.
Chỉ dùng giọng có trong thư viện của trang. Không đưa vào giọng mang tên hoặc lấy từ người thật, kênh thật khi chưa rõ họ đồng ý.
"""
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

API = "https://voice.saydi.ai/api/v1"
KEY_URL = "https://voice.saydi.ai/api"
BIEN = "SAYDI_API_KEY"
CHINH = "sd_adam"
VOICES = {"sd_adam": ("vi-adam", "Nam Adam Hot Tiktok"), "sd_ngochuyen": ("vi-ngoc-huyen-2-0", "Nữ Ngọc Huyền 2.0"), "sd_minhquan": ("vi-hn-minh-quan", "Nam Minh Quân")}
LAN = 5            # số lần thử một câu khi dịch vụ bận
NHANH_NHAT, CHAM_NHAT = .12, .75   # giây mỗi tiếng: ngoài khoảng này là máy đọc nuốt chữ hoặc lặp, phải đọc lại


class SaydiError(RuntimeError):
    """Lỗi báo thẳng cho người dùng."""


def bieu_cam(dong: list) -> dict:
    """Câu nào mở đầu bằng tiếng biểu cảm gì: {số câu: thẻ của Saydi}. Ít thôi, nhiều quá thì giả."""
    out = {}
    if not dong:
        return out
    out[0] = "[surprise-oh]" if dong[0].get("cam_xuc") == "shock" else "[question-oh]"
    if len(dong) > 1:
        out[len(dong) - 1] = "[laughter]"
    for the, dung in (("[sigh]", lambda x: x.get("cam_xuc") == "sad" if any(q["phan"] == "ket" for q in dong) else x["phan"] == "lat"), ("[dissatisfaction-hnn]", lambda x: x.get("cam_xuc") == "angry")):
        k = next((i for i, x in enumerate(dong) if dung(x) and not {i - 1, i, i + 1} & set(out)), None)
        if k is not None:
            out[k] = the
    return out


def _loi(ma: int, code: str) -> SaydiError:
    if ma == 401:
        return SaydiError("khoá Saydi không đúng hoặc đã bị xoá, bạn dán khoá mới trong mục Bán hàng")
    if ma == 402 or code == "insufficient_quota":
        return SaydiError("tài khoản Saydi đã hết lượt đọc của gói, bạn nạp thêm hoặc chọn giọng khác của tool")
    if ma == 403:
        return SaydiError("gói Saydi của bạn chưa cho dùng giọng này qua khoá API")
    if ma == 429:
        return SaydiError("Saydi đang báo gọi quá nhanh, bạn chờ một phút")
    return SaydiError(f"dịch vụ giọng Saydi đang lỗi (mã {ma}), bạn chờ vài phút hoặc chọn giọng khác của tool")


def _goi(cach: str, duong: str, key: str, **kw):
    """Gọi Saydi. Không bao giờ để lộ khoá trong thông báo lỗi."""
    import requests

    try:
        r = requests.request(cach, API + duong, headers={"Authorization": f"Bearer {key}"}, allow_redirects=False, **kw)
    except requests.RequestException as e:
        raise SaydiError(f"chưa nối được tới dịch vụ giọng Saydi ({type(e).__name__})") from None
    code = ""
    if "json" in r.headers.get("content-type", ""):
        try:
            e = r.json().get("error")
            code = str(e.get("code") or "") if isinstance(e, dict) else ""
        except (ValueError, AttributeError):
            pass
    return r, code


class Khoa:
    """Khoá Saydi của người dùng, phía bot."""

    def __init__(self, data, read_json, write_json):
        self.file, self.write = data / "saydi.json", write_json
        self.conf = read_json(self.file, {})

    @property
    def key(self) -> str:
        return str(self.conf.get("key") or "")

    def connect(self, key: str):
        """Thử khoá (không tốn lượt đọc) rồi mới lưu."""
        key = key.strip()
        if not re.fullmatch(r"[\x21-\x7e]{10,300}", key):
            raise SaydiError("Khoá chưa đúng, bạn chép lại cả khoá trong trang Saydi nhé")
        r, code = _goi("GET", "/models", key, timeout=30)
        if r.status_code != 200:
            raise _loi(r.status_code, code)
        self.conf = {"key": key}
        self.write(self.file, self.conf)

    def disconnect(self):
        self.conf = {}
        self.write(self.file, self.conf)


def _doc_mot(chu: str, voice: str, key: str) -> bytes:
    """Tiếng của một câu. Dịch vụ bận thì chờ rồi thử lại."""
    cuoi = None
    for lan in range(LAN):
        try:
            r, code = _goi("POST", "/audio/speech", key, json={"model": "tts-1-hd", "voice": voice, "input": chu, "response_format": "wav"}, timeout=120)
        except SaydiError as e:
            cuoi, cho = e, 3 * (lan + 1)
        else:
            if r.status_code == 200 and "json" not in r.headers.get("content-type", "") and len(r.content) > 100:
                if (noi := r.headers.get("X-OV-Voice")) and noi != voice:   # trang tự đổi sang giọng mặc định khi giọng không còn
                    raise SaydiError("Saydi không còn giọng này, bạn chọn giọng khác")
                return r.content
            cuoi = _loi(r.status_code, code)
            print(f"Saydi: mã {r.status_code} {code[:60]}", flush=True)
            if r.status_code in (400, 401, 402, 403, 404, 422) or code == "insufficient_quota":
                raise cuoi
            try:
                cho = float(r.headers.get("Retry-After") or 3 * (lan + 1))
            except ValueError:
                cho = 10
        if lan < LAN - 1:
            time.sleep(min(max(cho, 1), 60))
    raise cuoi


def _gon(tieng: bytes, out: str) -> float:
    """Chỉnh các câu to bằng nhau rồi ghi mp3. Trả về số giây có tiếng."""
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-ac", "1", "-ar", "44100", "-f", "f32le", "-"], input=tieng, capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    n = 441
    if len(x) < n * 10:
        return 0
    e = np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1))
    co = e > max(e.max() * .06, 1e-4)
    if not co.any() or e.max() < 1e-3:
        return 0
    x = x * min(.12 / float(np.sqrt((e[co] ** 2).mean())), .95 / float(np.abs(x).max()))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", "-", "-b:a", "192k", "-f", "mp3", out], input=x.astype(np.float32).tobytes(), check=True)
    return float(co.sum()) * .01


def doc(cau: list, giong: str, out: list):
    """Đọc từng câu (đã kèm thẻ biểu cảm) vào từng file. Ba câu một lúc."""
    key, voice = os.environ.get(BIEN, ""), VOICES[giong][0]
    if not key:
        raise SaydiError("chưa có khoá Saydi, bạn dán khoá trong mục Bán hàng hoặc chọn giọng khác")

    def mot(q):
        chu, f = q
        so, tam = len(re.sub(r"\[[^\]]*\]", " ", chu).split()), f"{f}.tam"
        for lan in range(3):
            dai = _gon(_doc_mot(chu, voice, key), tam)
            if so * NHANH_NHAT <= dai <= so * CHAM_NHAT + 1.8:
                break
            print(f"Saydi đọc {so} chữ hết {dai:.1f} giây, đọc lại", flush=True)
        else:
            if not dai:
                raise SaydiError("Saydi trả về tiếng trống, bạn chờ vài phút")
        os.replace(tam, f)
    with ThreadPoolExecutor(3) as ex:
        viec = [ex.submit(mot, q) for q in zip(cau, out)]
        try:
            for v in viec:
                v.result()
        except BaseException:
            ex.shutdown(wait=False, cancel_futures=True)
            raise


def nhip(env: list, so_chu: int) -> float:
    """Số 1/100 giây có tiếng cho mỗi chữ của một câu."""
    return sum(e > .06 for e in env) / max(1, so_chu)


def sau_the(env: list, so_chu: int, chuan: float, the: str) -> int:
    """Lời bắt đầu ở đâu (1/100 giây) trong câu mở đầu bằng tiếng biểu cảm, 0 nếu lời vào ngay từ đầu.
    Thử từng chỗ ngắt: chỗ đúng là chỗ mà phần còn lại có nhịp gần với các câu thường (chuan) nhất.
    Tiếng thở dài thường rất nhỏ hoặc dính vào lời, nên khi đó để cả khả năng không có chỗ ngắt."""
    on = [i for i, e in enumerate(env) if e > .06]
    if not on or not chuan:
        return 0
    chon = [(abs((len(on) - k - 1) / max(1, so_chu) / chuan - 1), b) for k, (a, b) in enumerate(zip(on, on[1:])) if b - a >= 6 and a - on[0] >= 5]
    if the in ("[sigh]", "[dissatisfaction-hnn]"):
        chon.append((abs(len(on) / max(1, so_chu) / chuan - 1), 0))
    lech, vi_tri = min(chon, default=(1, 0))
    return vi_tri if lech < .3 else 0
