"""Tìm video nền theo tiêu đề: AI đổi tiêu đề tiếng Việt thành vài cụm từ tiếng Anh, máy hỏi Pixabay và Coverr rồi AI lọc lấy 20 video hợp nhất.

Chỉ dùng kho miễn phí cho dùng vào video kiếm tiền và có API chính thức. Người dùng tự chọn từng video để thêm, không tải hàng loạt.
Pixabay: phải nhớ kết quả 24 giờ, phải cho người xem biết video lấy từ đâu. Coverr: dùng chung khoá với nền nấu ăn, bài đăng phải ghi nguồn.
"""
import hashlib
import random
import re
import threading
import time
from pathlib import Path

import requests

import nen_nau_an as kho
import tai_link
from nen_nau_an import KitchenError

API = "https://pixabay.com/api/videos/"
KEY_URL = "https://pixabay.com/api/docs/#api_search_videos"
SHOW, WORDS = 20, 4            # số kết quả, số cụm từ tìm
KEEP = 24 * 3600
# hai loại cảnh chủ máy thích nhất, bấm một chạm là tìm; mỗi lần lấy vài cụm bất kỳ
KINDS = {"nau_an": ("Nấu ăn", ("cooking hands", "home cooking", "asian cooking", "chopping vegetables", "frying pan", "soup pot", "noodles cooking",
                               "cooking rice", "kneading dough", "washing vegetables", "kitchen cooking", "stir fry")),
         "don_nha": ("Dọn nhà", ("house cleaning", "cleaning kitchen", "washing dishes", "wiping table", "mopping floor", "vacuum cleaner", "folding clothes",
                                 "cleaning window", "sweeping floor", "laundry", "cleaning hands", "making bed"))}
# từ trong tên tiếng Anh của video cho biết là cảnh gì, để xếp ngăn trong kho video nền
SCENES = {"don_nha": re.compile(r"\b(clean|wash|wip|mop|vacuum|laundry|sweep|broom|tidy|dust|iron(ing)?\b|housework|housekeep|chores?\b|detergent|soap|sponge|dish(es|wash)|fold|making bed)", re.I),
          "nau_an": re.compile(r"\b(cook|food|chop|slic|cut|knife|vegetable|kitchen|fry|fried|stir|pan\b|pot\b|wok|soup|noodle|rice|dough|knead|bak(e|ing)|meal|recipe|meat|chef|boil|"
                               r"grill|ingredient|garlic|onion|cabbage|broccoli|cucumber|carrot|tomato|egg|dish\b|cuisine|salad|spice)", re.I)}
SITES = {"pixabay": "Pixabay", "coverr": "Coverr"}


def scene(name: str) -> str:
    """Ngăn của một video chọn từ kết quả tìm: loại có nhiều từ khớp nhất trong KINDS, không khớp gì thì là "khac"."""
    n = {k: len(r.findall(name)) for k, r in SCENES.items()}
    if re.search(r"\bwash\w*\b.*\b(vegetable|fruit|rice|salad)", name, re.I):   # rửa rau là nấu ăn
        n["don_nha"] = 0
    best = max(n, key=n.get)
    return best if n[best] else "khac"


class Finder:
    def __init__(self, data: Path, kitchen, own, run_task, read_json, write_json):
        """run_task: chạy story_task.py, dùng cho hai việc của AI."""
        self.file, self.cache_file, self.write = data / "tim_video.json", data / "pixabay_nho.json", write_json
        self.kitchen, self.own, self.run_task = kitchen, own, run_task
        self.conf = read_json(self.file, {})          # key; title, words, page, found, note: lần tìm gần nhất
        self.cache = read_json(self.cache_file, {})   # {cụm từ|trang: [giờ, kết quả]}
        own.link_of = lambda code: next((v["file"] for v in self.conf.get("found", []) if v["code"] == code), "")
        self.lock, self.busy, self.error = threading.Lock(), False, ""

    def status(self) -> dict:
        """Cho giao diện web. Không gửi khoá ra trang."""
        c = self.conf
        rows = [{k: v[k] for k in ("id", "code", "site", "name", "sec", "img", "small", "page", "file")} for v in c.get("found", [])]
        return {"on": bool(c.get("key")), "coverr": self.kitchen.connected, "keys": KEY_URL, "busy": self.busy, "error": self.error,
                "kinds": [[k, name] for k, (name, _) in KINDS.items()], "title": c.get("title", ""), "words": c.get("words", []), "note": c.get("note", ""), "list": rows}

    def save(self):
        self.write(self.file, self.conf)

    # --- khoá Pixabay ---

    def connect(self, key: str):
        key = "".join(key.split())
        if not re.fullmatch(r"\d{4,12}-[0-9a-fA-F]{10,60}", key):
            raise KitchenError("khoá Pixabay chưa đúng, khoá có dạng số, gạch ngang rồi một dãy chữ số dài. Bạn chép lại nhé")
        self.ask("nature", 1, key)
        self.conf["key"] = key
        self.save()

    def disconnect(self):
        self.conf.pop("key", None)
        self.save()

    # --- tìm ---

    def search(self, title: str, more: bool = False, kind: str = ""):
        """kind: một loại cảnh trong KINDS, khỏi cần tiêu đề và khỏi hỏi AI từ khoá."""
        title = KINDS[kind][0] if kind in KINDS else " ".join(title.split())[:200]
        if not title:
            raise KitchenError("bạn ghi tiêu đề trước nhé")
        if not self.conf.get("key") and not self.kitchen.connected:
            raise KitchenError("bạn dán khoá Pixabay trước, chỉ làm một lần")
        with self.lock:
            if self.busy:
                raise KitchenError("máy đang tìm rồi, bạn chờ chút nhé")
            self.busy, self.error = True, ""
        more = more and title == self.conf.get("title") and bool(self.conf.get("words"))
        threading.Thread(target=self._search, args=(title, more, kind), daemon=True).start()

    def _search(self, title: str, more: bool, kind: str = ""):
        try:
            if more:
                words, page = self.conf["words"], self.conf.get("page", 1) + 1
            elif kind in KINDS:
                words, page = random.sample(KINDS[kind][1], WORDS), 1
            else:
                res, page = self.run_task({"task": "video_words", "title": title, "n": WORDS}), 1
                words = [w for w in res.get("words") or [] if isinstance(w, str)][:WORDS]
                if not words:
                    raise KitchenError(f"AI chưa nghĩ được từ khoá ({str(res.get('error') or 'không trả lời')[:120]})")
            found, note = self.gather(words, page)
            if more and not found:
                raise KitchenError("đã hết video cho tiêu đề này, bạn thử tiêu đề khác nhé")
            if len(found) > SHOW:
                res = self.run_task({"task": "video_pick", "title": title, "n": SHOW, "videos": [f"{v['name']} ({v['word']})" for v in found]})
                order = [i for i in dict.fromkeys(res.get("pick") or []) if isinstance(i, int) and 0 <= i < len(found)]
                order += [i for i in range(len(found)) if i not in order]   # AI lọc còn ít hơn 20 hoặc bị lỗi thì lấy theo thứ tự của kho
                found = [found[i] for i in order[:SHOW]]
            self.conf.update(title=title, words=words, page=page, found=found, note=note)
            self.save()
        except KitchenError as e:
            self.error = str(e)[:1].upper() + str(e)[1:]
        except Exception as e:  # không in nội dung lỗi: địa chỉ có chứa khoá
            print("Lỗi tìm video nền:", type(e).__name__, flush=True)
            self.error = "Chưa tìm được, bạn thử lại nhé"
        finally:
            self.busy = False

    def gather(self, words: list, page: int) -> tuple:
        """(kết quả xen kẽ giữa các cụm từ và các kho, ghi chú nếu có kho bị lỗi)"""
        piles, errors = [], []
        for name, ask in (("Pixabay", self.pixabay if self.conf.get("key") else None), ("Coverr", self.coverr if self.kitchen.connected else None)):
            for w in words if ask else []:
                try:
                    piles.append([{**v, "word": w} for v in ask(w, page)])
                except KitchenError as e:
                    errors.append(str(e))
                    break
        if errors and not any(piles):
            raise KitchenError(errors[0])
        out, seen = [], {v["id"] for v in self.conf.get("found", [])} if page > 1 else set()
        for i in range(max(map(len, piles), default=0)):
            for pile in piles:
                if i < len(pile) and pile[i]["id"] not in seen:
                    seen.add(pile[i]["id"])
                    out.append(pile[i])
        return out[:80], errors[0][:1].upper() + errors[0][1:] if errors else ""

    def ask(self, word: str, page: int, key: str = "") -> list:
        try:
            r = requests.get(API, timeout=30, params={"key": key or self.conf["key"], "q": word, "page": page, "per_page": 30, "safesearch": "true",
                                                      "video_type": "film", "min_height": 720})
        except requests.RequestException as e:
            raise KitchenError(f"không kết nối được Pixabay ({type(e).__name__})") from None
        if r.status_code == 429:
            raise KitchenError("Pixabay báo tìm nhanh quá, một phút nữa bạn thử lại nhé")
        if r.status_code in (400, 401, 403):
            if "page" in r.text[:200]:   # quá trang cuối
                return []
            raise KitchenError("Pixabay không nhận khoá này, bạn chép lại cả khoá rồi thử lại nhé")
        try:
            return [v for v in r.json()["hits"] if isinstance(v, dict)]
        except (ValueError, KeyError, TypeError):
            raise KitchenError(f"Pixabay đang trục trặc (mã {r.status_code})") from None

    def pixabay(self, word: str, page: int) -> list:
        key, now = f"{word.lower()}|{page}", time.time()
        if now - self.cache.get(key, [0])[0] > KEEP:
            hits = [self.pixabay_row(v) for v in self.ask(word, page)]
            self.cache = {k: v for k, v in self.cache.items() if now - v[0] < KEEP}
            self.cache[key] = [now, [v for v in hits if v]]
            self.write(self.cache_file, self.cache)
        return self.cache[key][1]

    @staticmethod
    def pixabay_row(v: dict):
        try:
            sizes = [s for s in v["videos"].values() if s.get("url") and s.get("width") and s.get("height")]
            sec = int(v["duration"])
            if not sizes or sec < kho.CLIP_MIN or v.get("isAiGenerated"):
                return None
            enough = [s for s in sizes if min(s["width"], s["height"]) >= 1080]
            best = min(enough, key=lambda s: s["width"]) if enough else max(sizes, key=lambda s: s["width"])
            small = min(sizes, key=lambda s: s["width"])
            return row(f"p{int(v['id'])}", "pixabay", str(v.get("tags") or "Video"), sec, small.get("thumbnail") or "", small["url"], best["url"], str(v["pageURL"]))
        except (KeyError, TypeError, ValueError, AttributeError):
            return None

    def coverr(self, word: str, page: int) -> list:
        out = []
        for v in self.kitchen.search(word, page - 1):
            if kho.usable(v):
                u = v["urls"]
                out += filter(None, [row("c" + str(v["id"]), "coverr", str(v.get("title") or "Video"), round(float(v["duration"])), str(v.get("thumbnail") or v.get("poster") or ""),
                               str(u.get("mp4_preview") or u["mp4"]), u["mp4"], str(u.get("mp4_download") or u["mp4"]))])
        return out

    # --- thêm vào kho ---

    def add(self, vid: str):
        v = next((v for v in self.conf.get("found", []) if v["id"] == vid), None)
        if not v:
            raise KitchenError("video này không còn trong kết quả, bạn tìm lại nhé")
        self.own.add_link(v["file"], f"{v['name']} ({SITES[v['site']]})", v["site"])


def row(vid, site, name, sec, img, small, file, page) -> dict:
    """page: nơi người dùng mở xem và tự tải. code: mã của video này nếu đã thêm vào kho video nền."""
    safe = lambda u: u if u.startswith("https://") else ""  # noqa: E731
    if not safe(file):
        return None
    return {"id": vid, "site": site, "name": " ".join(name.split())[:80], "sec": sec, "img": safe(img), "small": safe(small), "file": file,
            "page": safe(page) or file, "code": "t" + hashlib.md5(tai_link.direct(file).encode()).hexdigest()[:12]}
