"""Video nền của chủ máy cho truyện audio: tải lên trong giao diện web, dán link (tai_link.py) hoặc gửi vào chat, cắt sẵn thành từng đoạn ngắn rồi giữ trong kho.

Mỗi video một mã "t" + 12 chữ số hex, các đoạn cắt ra tên <mã>-<giây bắt đầu>.mp4, nằm chung thư mục kho/nau_an với các đoạn Coverr nên cũng
được chép sang máy phụ. Việc xáo trộn và ghép là của nen_nau_an.timeline. Trang web gửi video thành nhiều mẩu: đứt mạng thì gửi tiếp từ chỗ dở.
Cắt xong thì xoá file gốc, chỉ giữ các đoạn không tiếng, vừa khung giữa của khung_vien.py.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import khung_vien
import nen_nau_an as kho
import tai_link
from nen_nau_an import KitchenError

CHUNK = 5 * 1024 * 1024           # mỗi mẩu trang web gửi lên
MAX_FILE = 2 * 1024 ** 3
MOST = 240                        # nhiều nhất ngần này đoạn, khoảng 60 phút, dưới 2 GB
NEED = 45                         # có ngần này giây là làm video được
STALE = 2 * 86400                 # tải lên dở quá lâu thì bỏ


class OwnVideos:
    def __init__(self, data: Path, kitchen, read_json, write_json, on_done=None, on_fail=None):
        """on_done(tên các video vừa cắt xong, lần đầu đủ để làm video). on_fail(tên, lý do): một video không dùng được."""
        self.file, self.raw, self.write, self.kitchen, self.on_done, self.on_fail = data / "video_nen.json", data / "video_nen", write_json, kitchen, on_done, on_fail
        self.conf = read_json(self.file, {})   # videos: {mã: {name, added, sec, total, state: load|wait|ok|error, error, url, final}}; final: thử lại cũng vô ích; shown: đã gửi xem thử
        self.videos = self.conf.setdefault("videos", {})
        self.lock, self.up_lock, self.busy = threading.RLock(), threading.Lock(), False
        self.loading, self.progress = False, {}   # progress: {mã: (byte đã tải từ link, tổng)}
        self.link_of = lambda code: ""            # tim_video.py cho biết link của video chọn từ kết quả tìm
        self.border_lock = threading.Lock()

    # --- kho ---

    def clips(self) -> dict:
        """{mã video: [số khung của từng đoạn]}"""
        out = {}
        for path, m in kho.library(self.kitchen.assets, "cua_toi").items():
            out.setdefault(Path(path).stem.rsplit("-", 1)[0], []).append(m["frames"])
        return out

    @property
    def ready(self) -> bool:
        return sum(map(sum, self.clips().values())) >= NEED * kho.FPS

    def credit(self) -> str:
        """Dòng ghi nguồn cho bài đăng, chỉ cần khi trong kho có video chọn từ Coverr."""
        lib = kho.library(self.kitchen.assets, "cua_toi")
        return kho.credit(lib, list(lib))

    def status(self) -> dict:
        clips = self.clips()
        with self.lock:
            rows = [{"id": k, "name": v["name"], "by": v.get("by", ""), "sec": round(v.get("sec") or 0), "clips": len(clips.get(k, ())), "total": v.get("total", 0),
                     "state": v["state"], "load": self.progress.get(k, (0, 0)), "error": v.get("error", ""), "retry": self.can_retry(k, v), "thumb": (self.raw / f"{k}.jpg").exists()}
                    for k, v in sorted(self.videos.items(), key=lambda x: -x[1]["added"])]
            busy = self.busy or self.loading
        sec = sum(map(sum, clips.values())) / kho.FPS
        return {"list": rows, "have": sum(map(len, clips.values())), "sec": round(sec), "ready": sec >= NEED, "need": NEED, "busy": busy,
                "chunk": CHUNK, "max": MAX_FILE}

    def border(self) -> Path:
        """Ảnh xem trước khung viền với tên kênh, logo và video đang có. Đổi gì thì mới vẽ lại."""
        thumb = max(self.raw.glob("t*.jpg"), key=lambda f: f.stat().st_mtime, default="")
        out = self.raw / f"khung-{khung_vien.version(self.kitchen.assets)}-{Path(thumb).stem}.jpg"
        with self.border_lock:
            if not out.exists():
                self.raw.mkdir(parents=True, exist_ok=True)
                for f in self.raw.glob("khung-*.jpg"):
                    f.unlink(missing_ok=True)
                subprocess.run([sys.executable, str(khung_vien.__file__), str(out), str(thumb)][:4 if thumb else 3], check=True, timeout=60,
                               env={**os.environ, "ASSETS": str(self.kitchen.assets)}, capture_output=True)
        return out

    def save(self):
        self.write(self.file, self.conf)

    def start(self):
        """Bot vừa bật: dọn mẩu tải lên bỏ dở, cắt tiếp video còn dở, ghi nhận các đoạn thêm từ bản cũ."""
        self.raw.mkdir(parents=True, exist_ok=True)
        self.clean()
        with self.lock:
            for k in self.clips():
                self.videos.setdefault(k, {"name": "Video gửi trong chat", "added": time.time(), "state": "ok"})
            for k, v in self.videos.items():
                if v["state"] == "wait" and not (self.raw / f"{k}.goc").exists():
                    v.update(state="error", error="file tải lên bị mất, bạn thêm lại nhé")
            self.save()
            old = [k for k, v in self.videos.items() if v.get("error") == "mình không đọc được video này" and self.can_retry(k, v)]
        for k in old:  # bản 28/12/2026 báo nhầm lỗi này cho mọi video trên VPS: tự làm lại
            self.retry(k)
        self.cut_all()
        self.load_all()

    def can_retry(self, code: str, v: dict) -> bool:
        return v["state"] == "error" and not v.get("final") and bool(v.get("url") or self.link_of(code) or (self.raw / f"{code}.goc").exists())

    def retry(self, code: str):
        with self.lock:
            v = self.videos.get(code)
            if not v or not self.can_retry(code, v):
                raise KitchenError("video này không thử lại được, bạn thêm lại từ đầu nhé")
            if (self.raw / f"{code}.goc").exists():
                v.update(state="wait", error="")
            else:
                v.update(state="load", error="", url=v.get("url") or self.link_of(code))
            self.save()
        self.cut_all()
        self.load_all()

    def clean(self):
        for f in self.raw.glob("*.goc"):  # giữ lại để thử lại, nhưng không giữ mãi
            if self.videos.get(f.stem, {}).get("state") != "wait" and time.time() - f.stat().st_mtime > STALE:
                f.unlink(missing_ok=True)
        for f in self.raw.glob("*.part"):
            if self.videos.get(f.stem, {}).get("state") != "load" and time.time() - f.stat().st_mtime > STALE:
                f.unlink(missing_ok=True)

    # --- nhận video ---

    def receive(self, code: str, name: str, size: int, at: int, data: bytes) -> dict:
        """Một mẩu của video. Trả về {"at": số byte đã có} để trang gửi tiếp từ đó, hoặc {"done": True}."""
        if not re.fullmatch(r"[0-9a-f]{12}", code) or size <= 0 or at < 0:
            raise KitchenError("yêu cầu không đúng")
        if size > MAX_FILE:
            raise KitchenError(f"video này nặng quá {MAX_FILE // 1024 ** 3} GB, bạn cắt ngắn bớt nhé")
        code = "t" + code
        with self.up_lock:
            if self.videos.get(code, {}).get("state") in ("load", "wait", "ok"):
                return {"done": True}
            self.raw.mkdir(parents=True, exist_ok=True)
            part = self.raw / f"{code}.part"
            have = part.stat().st_size if part.exists() else 0
            if have > size:   # cùng mã mà khác file
                part.unlink()
                have = 0
            if have != at:
                return {"at": have}
            if not have:
                self.clean()
                if self.full():
                    raise KitchenError("kho video nền đã đầy, bạn xoá bớt video cũ rồi thêm nhé")
            if shutil.disk_usage(self.raw).free - (size - have) < kho.FREE_DISK:
                raise KitchenError("ổ đĩa của VPS không đủ chỗ cho video này")
            if have + len(data) > size:
                raise KitchenError("yêu cầu không đúng")
            with open(part, "ab") as f:
                f.write(data)
            have += len(data)
            if have < size:
                return {"at": have}
            part.replace(self.raw / f"{code}.goc")
            self.register(code, name)
        return {"done": True}

    def add_bytes(self, data: bytes, name: str) -> bool:
        """Video gửi vào chat. False nếu đã có sẵn."""
        code = "t" + hashlib.md5(data).hexdigest()[:12]
        with self.up_lock:
            if self.videos.get(code, {}).get("state") in ("load", "wait", "ok"):
                return False
            if self.full():
                raise KitchenError("kho video nền đã đầy, bạn xoá bớt video cũ trong app nhé")
            self.raw.mkdir(parents=True, exist_ok=True)
            (self.raw / f"{code}.goc").write_bytes(data)
            self.register(code, name)
        return True

    def add_link(self, url: str, name: str = "", by: str = ""):
        """Tải ngầm từ link rồi cắt như video đưa lên. name, by: tên và kho của video chọn từ tim_video.py."""
        try:
            code = "t" + hashlib.md5(tai_link.direct(url).encode()).hexdigest()[:12]
        except tai_link.LinkError as e:
            raise KitchenError(str(e)) from None
        with self.up_lock, self.lock:
            if self.videos.get(code, {}).get("state") in ("load", "wait", "ok"):
                raise KitchenError("video của link này đã có trong danh sách rồi")
            if self.full():
                raise KitchenError("kho video nền đã đầy, bạn xoá bớt video cũ rồi thêm nhé")
            if sum(v["state"] == "load" for v in self.videos.values()) >= 10:
                raise KitchenError("đang có 10 link chờ tải, bạn đợi bớt rồi thêm nhé")
            self.raw.mkdir(parents=True, exist_ok=True)
            self.videos[code] = {"name": name[:100] or "Video từ link", "added": time.time(), "state": "load", "url": url.strip(),
                                 **({"by": by} if by else {})}
            self.save()
        self.load_all()

    def load_all(self):
        with self.lock:
            if self.loading or not any(v["state"] == "load" for v in self.videos.values()):
                return
            self.loading = True
        threading.Thread(target=self._load_all, daemon=True).start()

    def _load_all(self):
        while True:
            with self.lock:
                code = min((k for k, v in self.videos.items() if v["state"] == "load"), key=lambda k: self.videos[k]["added"], default="")
                if not code:
                    self.loading = False
                    return
                v = self.videos[code]
            part, error = self.raw / f"{code}.part", ""

            def told(name, have, total, code=code, v=v):
                v["name"] = v["name"] if v.get("by") else " ".join(name.split()) or v["name"]
                self.progress[code] = (have, total)

            try:
                tai_link.download(v["url"], part, MAX_FILE, lambda more: shutil.disk_usage(self.raw).free - more > kho.FREE_DISK, told,
                                  lambda v=v, code=code: self.videos.get(code) is v)
            except tai_link.LinkError as e:
                error = str(e)
            except Exception as e:  # không in nội dung lỗi: link chia sẻ có thể kèm khoá
                print("Không tải được video nền từ link:", type(e).__name__, flush=True)
                error = "không tải được từ link này"
            with self.lock:
                self.progress.pop(code, None)
                gone = self.videos.get(code) is not v
                if not gone:
                    if not error:
                        part.replace(self.raw / f"{code}.goc")
                    v.update(state="error" if error else "wait", error=error)
                    self.save()
            if gone:  # vừa bị xoá trong lúc tải
                if code not in self.videos:
                    part.unlink(missing_ok=True)
            elif error:
                part.unlink(missing_ok=True)
                self.failed(v["name"], error)
            else:
                self.cut_all()

    def failed(self, name: str, error: str):
        if self.on_fail:
            self.on_fail(name, error)

    def full(self) -> bool:
        return sum(map(len, self.clips().values())) >= MOST

    def register(self, code: str, name: str):
        with self.lock:
            self.videos[code] = {"name": " ".join(name.split())[:80] or "Video", "added": time.time(), "state": "wait"}
            self.save()
        self.cut_all()

    def delete(self, code: str):
        with self.lock:
            if not self.videos.pop(code, None):
                raise KitchenError("video này đã xoá rồi")
            self.save()
        self.drop(code)
        for ext in ("goc", "jpg", "part"):
            (self.raw / f"{code}.{ext}").unlink(missing_ok=True)

    def drop(self, code: str):
        self.kitchen.edit_index(lambda index: [index.pop(k) for k in list(index) if k.rsplit("-", 1)[0] == code])
        for f in (self.kitchen.assets / kho.FOLDER).glob(f"{code}-*"):
            f.unlink(missing_ok=True)

    # --- cắt ---

    def cut_all(self):
        with self.lock:
            if self.busy or not any(v["state"] == "wait" for v in self.videos.values()):
                return
            self.busy = True
        threading.Thread(target=self._cut_all, daemon=True).start()

    def _cut_all(self):
        done = []
        while True:
            with self.lock:
                code = min((k for k, v in self.videos.items() if v["state"] == "wait"), key=lambda k: self.videos[k]["added"], default="")
                if not code:
                    self.busy = False
                    break
                v = self.videos[code]
            error = ""
            try:
                self.cut(code, v)
            except KitchenError as e:
                error = str(e)
            except (OSError, RuntimeError, subprocess.SubprocessError) as e:
                print("Không cắt được video nền:", type(e).__name__, str(e)[:200], flush=True)
                error = f"máy không cắt được video này ({kho.reason(str(e))})"
            with self.lock:
                gone = self.videos.get(code) is not v
                if not gone:
                    v.update(state="error" if error else "ok", error=error)
                    if not error:
                        v.pop("url", None)
                    self.save()
            if gone:  # vừa bị xoá trong lúc cắt
                if code not in self.videos:
                    self.drop(code)
                    (self.raw / f"{code}.jpg").unlink(missing_ok=True)
                continue
            if not error or v.get("url") or v.get("final"):
                (self.raw / f"{code}.goc").unlink(missing_ok=True)
            if error:
                self.drop(code)
                self.failed(v["name"], error)
            else:
                done.append(v["name"])
        first = not self.conf.get("shown") and self.ready
        if first:
            with self.lock:
                self.conf["shown"] = True
                self.save()
        if done and self.on_done:
            self.on_done(done, first)

    def cut(self, code: str, v: dict):
        raw = self.raw / f"{code}.goc"
        sec = kho.seconds(str(raw))
        if sec < kho.CLIP_MIN:
            v["final"] = True
            raise KitchenError(f"video ngắn quá, cần ít nhất {kho.CLIP_MIN} giây")
        starts = [t for t in range(0, int(sec), kho.CLIP_MAX) if sec - t >= kho.CLIP_MIN]
        own = self.clips()
        room = MOST - sum(len(x) for k, x in own.items() if k != code)
        if room <= 0:
            raise KitchenError("kho video nền đã đầy, bạn xoá bớt video cũ rồi thêm lại nhé")
        if len(starts) > room:  # video dài hơn chỗ còn lại: lấy rải đều từ đầu tới cuối
            starts = [starts[i * len(starts) // room] for i in range(room)]
        with self.lock:
            v.update(sec=sec, total=len(starts))
            self.save()
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{min(sec / 3, 20):.2f}", "-i", str(raw), "-frames:v", "1", "-vf",
                        kho.fill((496, 540)), str(self.raw / f"{code}.jpg")], capture_output=True, timeout=120)
        got = 0
        for t in starts:
            if self.videos.get(code) is not v:
                return
            if (self.kitchen.assets / kho.FOLDER / f"{code}-{t}.mp4").exists():  # đã cắt trước khi bot khởi động lại
                got += 1
                continue
            if shutil.disk_usage(self.raw).free < kho.FREE_DISK / 2:
                raise KitchenError("ổ đĩa của VPS sắp đầy")
            got += self.kitchen.store(raw, f"{code}-{t}", t, sec - t, "own", khung_vien.BOX_SIZE, v.get("by", ""))
        if not got:
            raise KitchenError("máy không lấy được đoạn hình nào từ video này")
