"""Nền quay thật cho truyện audio: các đoạn nấu ăn miễn phí từ Coverr (coverr.co) hoặc video của chủ máy (video_nen.py), xáo trộn rồi ghép cho đủ độ dài truyện.

- Kitchen chạy trong bot trên VPS: giữ khoá Coverr của chủ máy (data/coverr.json), tìm và tải các đoạn qua API chính thức, chuyển hết
  về cùng một cỡ rồi để trong kho (kho/nau_an). Kho được chép sang máy phụ như nhạc và logo, nên máy phụ không cần khoá.
- timeline() chạy lúc dựng video, audio_story.FootagePainter vẽ từng câu: mỗi video một thứ tự ngẫu nhiên, hết lượt thì xáo lại, tiếng của đoạn quay bỏ hẳn.
File này không import app: bot chạy suốt trên VPS nên phải nhẹ RAM.
Coverr cho dùng vào video kiếm tiền; gói API miễn phí yêu cầu mỗi bài đăng ghi một dòng CREDIT trong mô tả, và không cho tải cả thư viện.
(Pexels ngừng cấp khoá API mới, thấy ngày 25/12/2026.)
"""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import threading
from pathlib import Path

import requests

KINDS = {"nau_an": "coverr", "cua_toi": "own"}  # lựa chọn "Hình trong video" dùng nguồn nào trong kho
API = os.environ.get("COVERR_API") or "https://api.coverr.co"
HOME, KEY_URL = "https://coverr.co", "https://coverr.co/developers"
CREDIT = "Videos by Coverr (coverr.co)"
FOLDER, INDEX = "nau_an", "nguon.json"
SIZE = (1920, 1080)
FPS = 24                       # cảnh quay thật mà 15 khung mỗi giây như người que thì bị giật
CLIP_MIN, CLIP_MAX = 6, 15     # giây lấy từ mỗi đoạn
READY = 12                     # có ngần này đoạn là bắt đầu làm video được
FIRST, GROW, MOST = 60, 6, 150  # lần đầu tải về, thêm sau mỗi video nền nấu ăn, nhiều nhất giữ trong kho (dưới 1 GB)
MAX_DOWNLOAD = 250 * 1024 * 1024
FREE_DISK = 4 * 1024 ** 3
SPAN = 5 * FPS                 # lượt chiếu lại chỉ lấy một khúc bất kỳ của đoạn, ngắn nhất ngần này khung
QUERIES = ("cooking food close up", "stir fry wok", "chopping vegetables", "soup boiling pot", "frying pan cooking", "kneading dough",
           "asian food cooking", "grilling meat", "noodles cooking", "slicing meat knife", "baking bread", "cooking rice", "street food cooking",
           "steam food pot", "seasoning food", "cooking seafood")


class KitchenError(Exception):
    """Lỗi báo thẳng cho người dùng."""


# ---------------------------------------------------------------------------
# Kho các đoạn nấu ăn
# ---------------------------------------------------------------------------

def library(assets, nen: str) -> dict:
    """{đường dẫn: {src, frames}} của các đoạn dùng được cho một lựa chọn trong KINDS."""
    folder = Path(assets, FOLDER)
    try:
        index = json.loads((folder / INDEX).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(folder / f"{k}.mp4"): m for k, m in index.items()
            if m.get("frames") and m.get("src") == KINDS[nen] and (folder / f"{k}.mp4").exists()}


def fill(size: tuple) -> str:
    """Bộ lọc FFmpeg phóng cho kín khung rồi cắt giữa; video dọc thì lấy hơi cao hơn giữa vì mặt người thường ở phía trên."""
    W, H = size
    return f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}:(iw-ow)/2:(ih-oh)*0.4"


def convert(src: str, out: str, sec: float, start: float = 0, size: tuple = SIZE):
    """Mọi đoạn về cùng cỡ, cùng số khung mỗi giây, không tiếng, nhiều khung gốc để tua nhanh."""
    p = subprocess.run(["nice", "-n", "10", "ffmpeg", "-y", "-v", "error", "-threads", "2", "-ss", f"{start:.3f}", "-i", src, "-t", f"{sec:.3f}", "-an", "-sn", "-map_metadata", "-1",
                        "-vf", f"{fill(size)},setsar=1,fps={FPS},format=yuv420p",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-maxrate", "3500k", "-bufsize", "7M", "-g", str(FPS),
                        "-threads", "2", "-f", "mp4", out], capture_output=True, text=True, timeout=600)
    if p.returncode:
        raise RuntimeError(f"FFmpeg lỗi: {p.stderr[-300:]}")


def count_frames(path: str) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True, timeout=60).stdout.strip().strip(",")
    return int(out) if out.isdecimal() else 0


def reason(said: str) -> str:
    """Dòng cuối FFmpeg báo, bỏ đường dẫn, để ghi vào câu báo lỗi."""
    lines = [re.sub(r"(\[[^\]]*\]|/\S+)\s*:?\s*", "", x).strip() for x in said.splitlines()]
    return next((x[:120] for x in reversed(lines) if x), "không rõ lý do")


def seconds(path: str) -> float:
    """Video dài bao nhiêu giây. VPS dùng FFmpeg 4.4: bản này không biết vài tên mục của bản mới, nên chỉ hỏi những thứ cơ bản."""
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type:format=duration", "-of", "json", path],
                       capture_output=True, text=True, timeout=60)
    if p.returncode:
        raise KitchenError(f"máy không đọc được video này ({reason(p.stderr)})")
    d = json.loads(p.stdout)
    if not d.get("streams"):
        raise KitchenError("file này không có hình")
    try:
        return float(d["format"]["duration"])
    except (KeyError, ValueError):
        raise KitchenError("file này không ghi video dài bao nhiêu nên máy không cắt được") from None


def usable(v: dict) -> str:
    """Link tải của một kết quả tìm kiếm, rỗng nếu không hợp: đứng dọc, mờ, ngắn quá, trả phí hoặc do AI tạo."""
    try:
        w, h, sec = int(v.get("max_width") or 0), int(v.get("max_height") or 0), float(v.get("duration") or 0)
    except (TypeError, ValueError):
        return ""
    link = str((v.get("urls") or {}).get("mp4") or "")
    bad = v.get("is_premium") or v.get("is_ai_generated") or v.get("is_vertical") or w < 1280 or w <= h or not CLIP_MIN <= sec <= 120
    return "" if bad or not v.get("id") or not link.startswith("https://") else link


class Kitchen:
    """Phần của bot trên VPS: khoá Coverr và việc tải thêm các đoạn nấu ăn."""

    def __init__(self, data: Path, assets: Path, read_json, write_json, on_ready=None):
        """on_ready: gọi một lần khi vừa đủ đoạn để làm video (bot gửi đoạn xem thử)."""
        self.on_ready = on_ready
        self.file, self.tmp, self.assets, self.write = data / "coverr.json", data / "nau_an_tam", assets, write_json
        self.conf = read_json(self.file, {})  # key; pages: {từ khoá: trang đã xem}; bad: các đoạn không dùng được
        self.lock, self.busy, self.error = threading.Lock(), False, ""
        self.index_lock = threading.Lock()

    @property
    def connected(self) -> bool:
        return bool(self.conf.get("key"))

    @property
    def have(self) -> int:
        return len(library(self.assets, "nau_an"))

    def status(self) -> dict:
        """Cho giao diện web. Không bao giờ gửi khoá ra trang."""
        n = self.have
        return {"on": self.connected, "have": n, "ready": n >= READY, "first": FIRST, "busy": self.busy, "error": self.error, "home": HOME, "keys": KEY_URL}

    def search(self, query: str, page: int, key: str = "") -> list:
        """page đếm từ 0. Chỉ lấy đoạn quay thật, miễn phí (đoạn trả phí bị đóng dấu), khung ngang."""
        try:
            r = requests.get(f"{API}/videos", headers={"x-api-key": key or self.conf.get("key", "")}, timeout=30,
                             params={"query": query, "page": page, "page_size": 40, "urls": "true",
                                     "filter": "is_premium:false,is_vertical:false,-is_ai_generated:true"})
        except requests.RequestException as e:
            raise KitchenError(f"không kết nối được Coverr ({type(e).__name__})") from None
        if r.status_code in (401, 403):
            raise KitchenError("Coverr không nhận khoá này, bạn chép lại cả khoá rồi thử lại nhé")
        if r.status_code == 429:
            raise KitchenError("Coverr đang giới hạn số lần tìm, một tiếng nữa bạn bấm Tải thêm nhé")
        try:
            r.raise_for_status()
            return [v for v in r.json().get("hits") or [] if isinstance(v, dict)]
        except (requests.RequestException, ValueError, AttributeError):
            raise KitchenError(f"Coverr đang trục trặc (mã {r.status_code})") from None

    def connect(self, key: str):
        key = "".join(key.split())
        if not key:
            raise KitchenError("bạn dán khoá Coverr trước nhé")
        if not key.isascii():
            raise KitchenError("khoá Coverr chỉ có chữ không dấu và số, bạn chép lại nhé")
        self.search(QUERIES[0], 0, key)  # khoá sai thì báo ngay
        self.conf["key"] = key
        self.write(self.file, self.conf)
        self.fill(FIRST)

    def disconnect(self):
        """Bỏ khoá. Các đoạn đã tải vẫn dùng được."""
        self.conf.pop("key", None)
        self.write(self.file, self.conf)

    def start(self):
        """Bot vừa bật: lần tải đầu còn dở thì tải tiếp."""
        shutil.rmtree(self.tmp, ignore_errors=True)
        if self.connected and self.have < FIRST:
            self.fill(FIRST)

    def grow(self):
        """Vừa làm xong một video nền nấu ăn: thêm vài đoạn mới để các video sau khác đi."""
        if self.connected:
            self.fill(self.have + GROW)

    def fill(self, want: int):
        with self.lock:
            if self.busy:
                return
            self.busy, self.error = True, ""
        threading.Thread(target=self._run, args=(min(want, MOST),), daemon=True).start()

    def _run(self, want: int):
        self._fill(want)
        self.sample_once()

    def sample_once(self):
        if self.on_ready and not self.conf.get("shown") and self.have >= READY:
            self.conf["shown"] = True
            self.write(self.file, self.conf)
            self.on_ready()

    def _fill(self, want: int):
        try:
            self.tmp.mkdir(parents=True, exist_ok=True)
            self.assets.mkdir(parents=True, exist_ok=True)
            failed = 0
            for query in random.sample(QUERIES, len(QUERIES)) * 4:
                if self.have >= want or not self.connected:
                    return
                pages = self.conf.setdefault("pages", {})
                page = pages.get(query, 0)
                found = self.search(query, page)
                got = 0
                for v in found:
                    if self.have >= want or got >= 5 or not self.connected:  # mỗi từ khoá vài đoạn, cho kho đủ món
                        break
                    if shutil.disk_usage(self.assets).free < FREE_DISK:
                        raise KitchenError("ổ đĩa sắp đầy nên tool ngừng tải thêm đoạn nấu ăn")
                    try:
                        got += self.add(v)
                        failed = 0
                    except (requests.RequestException, RuntimeError, OSError, subprocess.SubprocessError) as e:
                        print("Không tải được đoạn nấu ăn:", type(e).__name__, str(e)[:200], flush=True)
                        failed += 1
                        if failed >= 5:
                            raise KitchenError("tải các đoạn nấu ăn bị lỗi nhiều lần, bạn bấm Tải thêm để thử lại") from None
                else:  # đã xem hết trang này, lần sau sang trang kế
                    pages[query] = page + 1 if found else 0
                self.write(self.file, self.conf)
        except KitchenError as e:
            self.error = str(e)[:1].upper() + str(e)[1:]
        except Exception as e:
            print("Lỗi tải đoạn nấu ăn:", type(e).__name__, str(e)[:200], flush=True)
            self.error = "Chưa tải được các đoạn nấu ăn, bạn bấm Tải thêm để thử lại"
        finally:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.busy = False

    def add(self, v: dict) -> int:
        """Tải một đoạn vào kho. 1: đã thêm, 0: đoạn này không dùng được hoặc đã có."""
        link, name = usable(v), "c" + hashlib.md5(str(v.get("id")).encode()).hexdigest()[:14]  # Windows không phân biệt hoa thường
        if not link or (self.assets / FOLDER / f"{name}.mp4").exists():
            return 0
        raw, size = self.tmp / f"{name}.goc", 0
        try:
            with requests.get(link, stream=True, timeout=(15, 60)) as r:
                r.raise_for_status()
                with open(raw, "wb") as w:
                    for part in r.iter_content(256 * 1024):
                        size += len(part)
                        if size > MAX_DOWNLOAD:
                            return 0
                        w.write(part)
            return self.store(raw, name, 0, float(v["duration"]), "coverr")
        finally:
            raw.unlink(missing_ok=True)

    def store(self, raw: Path, name: str, start: float, sec: float, src: str, size: tuple = SIZE, by: str = "") -> int:
        """Chuyển một khúc của file gốc rồi đưa vào kho. by: kho miễn phí mà chủ máy đã chọn video này."""
        folder, out = self.assets / FOLDER, raw.with_name(f"{name}.mp4")
        try:
            convert(str(raw), str(out), min(CLIP_MAX, sec), start, size)
            frames = count_frames(str(out))
            if frames < CLIP_MIN * FPS * .9:
                return 0
            folder.mkdir(parents=True, exist_ok=True)
            shutil.move(out, folder / f"{name}.part")   # kho có thể đang được chép sang máy phụ: chỉ hiện ra khi đã đủ
            os.replace(folder / f"{name}.part", folder / f"{name}.mp4")
            self.edit_index(lambda index: index.update({name: {"src": src, "frames": frames, **({"by": by} if by else {})}}))
            return 1
        finally:
            out.unlink(missing_ok=True)

    def edit_index(self, change):
        folder = self.assets / FOLDER
        with self.index_lock:
            try:
                index = json.loads((folder / INDEX).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                index = {}
            change(index)
            folder.mkdir(parents=True, exist_ok=True)
            tmp = folder / (INDEX + ".tmp")
            tmp.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, folder / INDEX)

    def credit(self) -> str:
        """Dòng ghi nguồn phải có trong mô tả bài đăng, rỗng nếu kho không có đoạn Coverr nào."""
        return CREDIT if self.have else ""


# đoạn xem thử gửi vào chat khi vừa tải xong, để người dùng thấy kiểu hình trước khi làm truyện dài
SAMPLE = {"title": "Xem thử nền", "style": "b4", "audio": True,
          "characters": [{"name": "Bà Tư", "gender": "female", "age": 60, "hair": "bun", "color": "red"}],
          "shots": [{"text": t, "speaker": "narrator", "emotion": "normal", "cast": ["Bà Tư"], "view": "wide", "place": "none",
                     **({"chapter": "Căn bếp cuối hẻm"} if not i else {})} for i, t in enumerate((
                         "Đêm hôm ấy, căn bếp nhỏ cuối hẻm vẫn còn sáng đèn.", "Bà Tư đứng bên nồi nước dùng, tay khuấy thật chậm.",
                         "Bà nấu món này mỗi năm đúng một lần, vào ngày con trai bà bỏ đi.",
                         "Mười hai năm rồi, chiếc ghế gỗ cạnh cửa chưa có ai ngồi.", "Bỗng ngoài hiên vang lên ba tiếng gõ cửa.",
                         "Bà buông đôi đũa, và nhận ra mình vừa bày sẵn hai cái bát."))]}


# ---------------------------------------------------------------------------
# Ghép vào video
# ---------------------------------------------------------------------------

def timeline(lib: dict, frames: list, rng=random) -> tuple:
    """(đoạn nền của từng câu, các đoạn đã dùng). Nền chạy liền mạch từ đầu tới cuối video, không phụ thuộc chỗ ngắt câu.
    frames: số khung của từng câu. Mỗi câu nhận [(file, khung bắt đầu, số khung)]. Dùng hết kho mới lặp lại, mỗi lượt một thứ tự khác
    và từ lượt hai chỉ lấy một khúc bất kỳ của mỗi đoạn cho đỡ giống lượt trước."""
    deck, used, out = [], [], []
    path, at, left = "", 0, 0
    for n in frames:
        parts = []
        while n:
            if not left:
                if not deck:
                    deck = rng.sample(sorted(lib), len(lib))
                    if len(deck) > 1 and deck[-1] == path:  # đừng chiếu một đoạn hai lần liền
                        deck[0], deck[-1] = deck[-1], deck[0]
                path = deck.pop()
                at, left = 0, lib[path]["frames"]
                if path not in used:
                    used.append(path)
                elif left > SPAN:
                    k = rng.randint(SPAN, left)
                    at, left = rng.randint(0, left - k), k
            k = min(n, left)
            parts.append((path, at, k))
            at, left, n = at + k, left - k, n - k
        out.append(parts)
    return out, used


def credit(lib: dict, used: list) -> str:
    return CREDIT if any("coverr" in (lib[p].get("src"), lib[p].get("by")) for p in used) else ""
