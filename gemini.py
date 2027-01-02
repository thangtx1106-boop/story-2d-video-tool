"""Gemini của Google làm AI viết chính (chat, lời bán hàng, truyện). Hết lượt hoặc lỗi thì nơi gọi tự dùng DeepSeek.

Khoá do người dùng dán trong app, chỉ nằm trong DATA/gemini.json trên máy của họ: không đưa ra trang, nhật ký, bản sao lưu.
Gọi thẳng generateContent với khoá ở đầu thư x-goog-api-key: khoá kiểu mới (AQ.) bị cổng tương thích OpenAI từ chối.
"""
import datetime as dt
import json
import os
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

API = os.environ.get("GEMINI_API") or "https://generativelanguage.googleapis.com/v1beta"
MODEL = "gemini-3.5-flash-lite"
KEY_URL = "https://aistudio.google.com/apikey"
BIEN, BIEN_SO = "VIET_GEMINI_KEY", "VIET_GEMINI_SO"   # khoá và tệp sổ đưa cho tiến trình viết
AI = {"gemini": "Gemini", "deepseek": "DeepSeek"}
NGAY = "%Y-%m-%d"


class GeminiError(RuntimeError):
    """Lỗi viết cho người dùng đọc. nghi: số giây nên thôi gọi Gemini, lai: gọi lại ngay có thể được."""

    def __init__(self, chu: str, nghi: float = 0, lai: bool = False, ma: str = ""):
        super().__init__(chu)
        self.nghi, self.lai, self.ma = nghi, lai, ma


def _toi_mai() -> float:
    """Số giây tới lúc Google tính lượt ngày mới (nửa đêm giờ California)."""
    nay = dt.datetime.now(ZoneInfo("America/Los_Angeles"))
    mai = dt.datetime.combine(nay.date() + dt.timedelta(days=1), dt.time(0, 1), nay.tzinfo)
    return mai.timestamp() - time.time()


def _doc_loi(ma: int, body: str) -> GeminiError:
    """Lỗi của Google. Không chép nguyên văn vì có thể lẫn khoá."""
    if ma == 429:
        if re.search(r"PerDay", body):
            return GeminiError("Gemini hết lượt miễn phí hôm nay", _toi_mai(), ma="ngay")
        cho = re.search(r'"retryDelay"\s*:\s*"(\d+)', body)
        return GeminiError("Gemini báo gọi quá nhanh", min(120, max(10, int(cho[1]) + 1 if cho else 60)), ma="nhanh")
    if ma in (401, 403) or "API_KEY_INVALID" in body or "API key" in body:
        return GeminiError("Khoá Gemini không đúng, hết hạn hoặc chưa được phép dùng", 600, ma="khoa")
    if ma == 404:
        return GeminiError(f"Google không còn mô hình {MODEL}", 3600, ma="khoa")
    return GeminiError(f"Gemini đang lỗi (mã {ma})", lai=ma >= 500)


def _mot(he: str, nguoi: str, key: str, han: float, muc: str) -> str:
    """Một lần hỏi, nhận chữ dần để ngắt được khi quá giờ. Chỉ trả về câu trả lời Google báo đã viết trọn."""
    cau_hinh = {"responseMimeType": "application/json", "maxOutputTokens": 65536, **({"thinkingConfig": {"thinkingLevel": muc}} if muc else {})}
    t0, chu, xong = time.time(), [], ""
    try:
        with requests.post(f"{API}/models/{MODEL}:streamGenerateContent?alt=sse", headers={"x-goog-api-key": key}, stream=True, allow_redirects=False, timeout=(8, min(90, han)), json={
                "systemInstruction": {"parts": [{"text": he}]}, "contents": [{"role": "user", "parts": [{"text": nguoi}]}], "generationConfig": cau_hinh}) as r:
            if r.status_code != 200:
                loi = _doc_loi(r.status_code, r.text[:20000])
                if r.status_code == 400 and not loi.ma and muc:   # Google đổi tên mức nghĩ: bỏ tuỳ chọn này đi
                    return _mot(he, nguoi, key, han, "")
                raise loi
            for dong in r.iter_lines():
                if time.time() - t0 > han:
                    raise GeminiError("Gemini trả lời quá lâu")
                if not dong.startswith(b"data:"):
                    continue
                d = json.loads(dong[5:])
                if d.get("error"):
                    raise _doc_loi(int(d["error"].get("code") or 500), json.dumps(d))
                if (d.get("promptFeedback") or {}).get("blockReason"):
                    raise GeminiError("Gemini từ chối nội dung này")
                for c in (d.get("candidates") or [])[:1]:
                    chu += [p.get("text") or "" for p in (c.get("content") or {}).get("parts") or [] if not p.get("thought")]
                    xong = c.get("finishReason") or xong
    except requests.Timeout:
        raise GeminiError("Gemini trả lời quá lâu") from None
    except requests.RequestException as e:
        raise GeminiError(f"chưa nối được tới Gemini ({type(e).__name__})", lai=True) from None
    except (ValueError, TypeError, AttributeError, KeyError):
        raise GeminiError("Gemini trả lời sai định dạng", lai=True) from None
    if xong != "STOP":
        raise GeminiError("Gemini viết dở dang" if xong in ("", "MAX_TOKENS") else "Gemini từ chối nội dung này", lai=xong in ("", "MAX_TOKENS"))
    return "".join(chu)


# ---------------------------------------------------------------- sổ: nghỉ tới lúc nào, hôm nay viết mấy lần. Nhiều tiến trình cùng ghi.

def doc_so(file) -> dict:
    try:
        d = json.loads(Path(file).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _ghi_so(file, loi: GeminiError = None):
    """Ghi thêm một lượt viết được (loi=None) hoặc một lần phải nhờ DeepSeek."""
    if not file:
        return
    try:
        import fcntl

        with open(f"{file}.lock", "w") as khoa:
            fcntl.flock(khoa, fcntl.LOCK_EX)
            d, nay = doc_so(file), dt.datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime(NGAY)
            if d.get("ngay") != nay:
                d = {"nghi": d.get("nghi") or 0, "loi": d.get("loi") or "", "ngay": nay, "duoc": 0, "thay": 0}
            d["duoc" if loi is None else "thay"] += 1
            if loi is None:
                d["loi"] = ""
            else:
                d["loi"] = str(loi)
                if loi.nghi:
                    d["nghi"] = time.time() + loi.nghi
            tam = Path(f"{file}.tmp")
            tam.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            tam.replace(file)
    except (OSError, ImportError) as e:   # sổ hỏng thì vẫn viết được
        print("Không ghi được sổ Gemini:", type(e).__name__, flush=True)


def hoi(he: str, nguoi: str, env=os.environ, nghi_ky: int = 0, han: float = 150, lan: int = 2, muc: str = "low"):
    """Hỏi Gemini nếu người dùng chọn Gemini làm AI chính. Trả về object JSON, hoặc None để nơi gọi hỏi DeepSeek. nghi_ky: số giây được nghĩ kỹ."""
    key, so = env.get(BIEN), env.get(BIEN_SO)
    if not key:
        return None
    d = doc_so(so)
    if float(d.get("nghi") or 0) > time.time():
        _ghi_so(so, GeminiError(str(d.get("loi") or "Gemini đang nghỉ")))
        return None
    for i in range(lan):
        t0 = time.time()
        try:
            chu = re.sub(r"^```(?:json)?\s*|\s*```$", "", _mot(he, nguoi, key, max(han, nghi_ky), "medium" if nghi_ky else muc).strip())
            try:
                got = json.loads(chu)
            except ValueError:
                got = None
            if not isinstance(got, dict) or not got:
                raise GeminiError("Gemini trả lời sai định dạng", lai=True)
            print(f"AI viết ({MODEL}) xong sau {time.time() - t0:.1f}s, {len(chu)} chữ cái", flush=True)
            _ghi_so(so)
            return got
        except GeminiError as e:
            loi = e
        print(f"{loi}, lần {i + 1}, sau {time.time() - t0:.1f}s", flush=True)
        if not loi.lai:
            break
    print("Chuyển sang AI dự phòng", flush=True)
    _ghi_so(so, loi)
    return None


class Khoa:
    """Khoá Gemini của người dùng và lựa chọn AI viết chính, phía bot."""

    def __init__(self, data, read_json, write_json):
        self.file, self.so, self.write = data / "gemini.json", data / "gemini_so.json", write_json
        self.conf = read_json(self.file, {})

    @property
    def key(self) -> str:
        return str(self.conf.get("key") or "")

    @property
    def chinh(self) -> str:
        return "gemini" if self.key and self.conf.get("chinh") != "deepseek" else "deepseek"

    def env(self) -> dict:
        """Chỉ đưa khoá cho tiến trình viết khi Gemini là AI chính."""
        return {BIEN: self.key, BIEN_SO: str(self.so)} if self.chinh == "gemini" else {}

    def connect(self, key: str):
        """Hỏi thử một câu rồi mới lưu. Khoá đúng mà đang hết lượt thì vẫn lưu."""
        key = key.strip()
        if not re.fullmatch(r"[\x21-\x7e]{10,300}", key):
            raise GeminiError("Khoá chưa đúng, bạn chép lại cả khoá trong trang Google nhé")
        het = None
        try:
            _mot("Trả lời bằng JSON.", 'Trả về đúng {"ok": true}', key, 40, "minimal")
        except GeminiError as e:
            if e.ma not in ("ngay", "nhanh"):
                raise
            het = e
        self.conf = {"key": key, "chinh": "gemini"}
        self.write(self.file, self.conf)
        self.so.unlink(missing_ok=True)
        if het:
            _ghi_so(self.so, het)

    def disconnect(self):
        self.conf = {}
        self.write(self.file, self.conf)
        self.so.unlink(missing_ok=True)

    def chon(self, ai: str):
        if ai not in AI or not self.key:
            raise GeminiError("Bạn dán khoá Gemini trước nhé")
        self.conf = {**self.conf, "chinh": ai}
        self.write(self.file, self.conf)

    def xem(self) -> dict:
        """Cho app. Không bao giờ gửi khoá ra trang."""
        d, nay = doc_so(self.so), dt.datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
        cung = d.get("ngay") == nay.strftime(NGAY)
        nghi = float(d.get("nghi") or 0)
        return {"on": bool(self.key), "chinh": self.chinh, "keys": KEY_URL, "duoc": d.get("duoc", 0) if cung else 0, "thay": d.get("thay", 0) if cung else 0,
                "loi": str(d.get("loi") or "") if cung or nghi > time.time() else "", "nghi": int(nghi) if nghi > time.time() else 0}
