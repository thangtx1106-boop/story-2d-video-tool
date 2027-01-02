"""Máy phụ: chạy trên máy Windows ở nhà, nhận video từ VPS về làm rồi nộp lại. Phần trên VPS là may_phu.py.

install-windows.ps1 cài và tạo lối tắt chạy file này qua chay.cmd:
    python may_windows.py ghep <mã>    ghép với VPS, mã lấy bằng lệnh /maytinh trong bot
    python may_windows.py              chờ việc và làm
Mã thoát: 42 là vừa tải bản mới, chay.cmd thay file rồi chạy lại; 3 là phải ghép lại.
Máy này không giữ key nào: key vẽ ảnh đi kèm từng việc và chỉ nằm trong bộ nhớ. VPS lo việc nhắn Telegram.
"""
import atexit
import io
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import zipfile
from pathlib import Path

import requests

import doi_thu
import may_phu
import tien_do
from kho import FileDict, khong_anh

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MAY_DIR") or HERE.parent)
ASSETS, WORK, CONF = ROOT / "kho", ROOT / "viec", ROOT / "may.json"
MEASURED = ROOT / "do-may.json"
BASE = ROOT / "kho-goc.json"   # kho lúc đồng bộ gần nhất, để biết trên máy này có gì mới
WIN = os.name == "nt"
NICE = {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS} if WIN else {"start_new_session": True}
STORES = ("chars", "shots")
UPDATE, REPAIR = 42, 3


def say(text: str):
    try:  # nhật ký để xem lại máy làm mỗi bước mất bao lâu
        log = ROOT / "nhat-ky.txt"
        old = log.read_bytes()[-100_000:] if log.exists() and log.stat().st_size > 300_000 else None
        with open(log, "ab" if old is None else "wb") as f:
            f.write((old or b"") + (time.strftime("%d/%m %H:%M:%S ") + text + "\n").encode())
    except OSError:
        pass
    if WIN:  # phông chữ mặc định của cửa sổ cmd không vẽ được nhiều chữ có dấu
        text = "".join(c for c in unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D")) if not unicodedata.combining(c))
    print(time.strftime("%H:%M:%S ") + text, flush=True)


def read(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write(path: Path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def no_pause():
    """Bấm chuột vào cửa sổ cmd thì Windows vào chế độ chọn chữ và chương trình đứng im: tắt chế độ đó."""
    if WIN:
        import ctypes

        k = ctypes.WinDLL("kernel32")
        k.GetStdHandle.restype = ctypes.c_void_p
        h, mode = ctypes.c_void_p(k.GetStdHandle(-10)), ctypes.c_uint32()
        if k.GetConsoleMode(h, ctypes.byref(mode)):
            k.SetConsoleMode(h, (mode.value & ~0x40) | 0x80)
            atexit.register(k.SetConsoleMode, h, mode.value)


class Gone(Exception):
    """VPS đã huỷ hoặc giao việc này cho máy khác."""


class Unpaired(Exception):
    pass


class Vps:
    """Gọi về VPS qua đường hầm. Đường hầm đổi địa chỉ thì tự tìm địa chỉ mới."""

    def __init__(self):
        self.conf = read(CONF, {})
        self.lock = threading.Lock()
        self.looked = 0.0

    def find(self):
        """Đọc địa chỉ mới VPS để lại trên ntfy.sh."""
        with self.lock:
            if time.time() - self.looked < 45:
                return
            self.looked = time.time()
            try:
                r = requests.get(f"{may_phu.NTFY}/{may_phu.topic(self.conf['secret'])}/json", params={"poll": "1", "since": "12h"},
                                 timeout=20)
                r.raise_for_status()
                got = [x for x in map(json.loads, r.text.splitlines()) if x.get("event") == "message"]
                url = may_phu.unseal(self.conf["secret"], got[-1]["message"]) if got else ""
            except Exception as e:
                say(f"Chưa tìm được địa chỉ mới của VPS ({type(e).__name__})")
                return
            if url and url != self.conf["url"]:
                say("VPS vừa đổi địa chỉ, đã nối sang địa chỉ mới.")
                self.conf["url"] = url
                write(CONF, self.conf)

    def call(self, path: str, data=None, method: str = "POST", keep: float = 0, timeout: int = 60, **params):
        """keep: còn thử lại trong bao nhiêu giây khi mạng hoặc VPS trục trặc."""
        end, wait = time.time() + keep, 3
        while True:
            try:
                body = {"data": data} if isinstance(data, bytes) else {"json": data or {}} if method == "POST" else {}
                r = requests.request(method, self.conf["url"] + "/may/" + path, params=params, timeout=(15, timeout),
                                     headers={"X-May": self.conf["secret"]}, **body)
                if r.status_code == 401 and "error" in r.text:
                    raise Unpaired
                if r.status_code == 409:
                    raise Gone
                if r.status_code < 500 and r.status_code not in (404, 408, 429):
                    r.raise_for_status()
                    return r if method == "GET" else r.json()
                if r.status_code == 404 and r.headers.get("Content-Type", "").startswith("application/json"):
                    r.raise_for_status()  # VPS trả lời là không có, không phải đường hầm hỏng
                why = f"mã {r.status_code}"
            except (requests.ConnectionError, requests.Timeout, ValueError) as e:
                why = type(e).__name__
            self.find()
            if time.time() > end:
                raise ConnectionError(why)
            time.sleep(wait)
            wait = min(wait * 2, 30)

    def send(self, kind: str, name: str, path: Path):
        """Nộp một file theo từng đoạn, đứt thì nối tiếp."""
        size, at = path.stat().st_size, 0
        with open(path, "rb") as f:
            while True:
                f.seek(at)
                part = f.read(may_phu.PART // 2)
                end = at + len(part) >= size
                got = self.call("nop", part, keep=1800, timeout=600, kind=kind, name=name, at=at, end="1" if end else "0")["at"]
                if end and got == size:
                    return
                at = got


class Store:
    """Bản sao kho nhân vật, tranh, nhạc, logo của VPS."""

    def __init__(self, vps: Vps):
        self.vps, self.lock, self.cache = vps, threading.Lock(), {}
        ASSETS.mkdir(parents=True, exist_ok=True)

    def push(self, young: float = 5):
        """Đưa những gì vừa vẽ trên máy này về VPS."""
        with self.lock:
            base = read(BASE, {"files": {}, "chars": {}, "shots": {}})
            files = may_phu.listing(ASSETS, self.cache, young)
            for name, h in files.items():
                if base["files"].get(name) != h:
                    self.vps.send("kho", name, ASSETS / name)
                    base["files"][name] = h
                    write(BASE, base)
            new = {}
            for k in STORES:
                have = json.loads(json.dumps(khong_anh(FileDict(ASSETS / f"_{k}.pkl"))))
                new[k] = {a: v for a, v in have.items() if base[k].get(a) != v}
            if any(new.values()):
                self.vps.call("gop", new, keep=600)
                for k in STORES:
                    base[k].update(new[k])
                write(BASE, base)

    def pull(self, alone: bool):
        """Lấy những gì mới trên VPS. alone: không có video nào đang làm thì mới xoá thứ VPS đã xoá."""
        self.push(0 if alone else 5)
        with self.lock:
            got = self.vps.call("kho", keep=600)
            have = may_phu.listing(ASSETS, self.cache)
            want = [n for n, h in got["files"].items() if have.get(n) != h]
            if want:
                say(f"Đang chép {len(want)} file từ kho của VPS...")
            for n in want:
                try:
                    data = self.vps.call("file", method="GET", keep=600, name=n).content
                except requests.HTTPError:  # vừa bị xoá trên VPS
                    continue
                out = may_phu.shared_file(ASSETS, n)
                out.parent.mkdir(parents=True, exist_ok=True)
                tmp = out.with_name(out.name + ".part")
                tmp.write_bytes(data)
                os.replace(tmp, out)
            if alone:
                for n in set(have) - set(got["files"]):
                    may_phu.shared_file(ASSETS, n).unlink(missing_ok=True)
            for k in STORES:
                with FileDict(ASSETS / f"_{k}.pkl").edit() as data:
                    if alone:
                        data.clear()
                    data.update(got[k])
            write(BASE, got)


def kill(proc):
    if proc and proc.poll() is None:
        if WIN:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)  # cả ffmpeg con
        else:
            os.killpg(proc.pid, signal.SIGKILL)


def awake(on: bool):
    """Đang làm video thì không cho Windows tự ngủ (màn hình vẫn tắt bình thường)."""
    if WIN:
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (1 if on else 0))


class Job:
    def __init__(self, vps: Vps, store: Store, job: dict, alone: bool):
        self.vps, self.store, self.vid, self.env, self.script = vps, store, job["vid"], job["env"], job["script"]
        self.goi = bool(job.get("goi"))   # video bán hàng: VPS đọc giọng, chọn cảnh rồi đưa một gói, máy này chỉ dựng hình
        self.title, self.alone = job["script"]["title"], alone
        self.dir = WORK / self.vid
        self.proc, self.step, self.msgs, self.sending = None, "đang chờ VPS đọc giọng" if self.goi else "đang chép nhân vật và tranh về máy", [], False
        self.gone, self.over = threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def beats(self):
        """Báo tiến độ đều đặn. Mất liên lạc thì cứ làm tiếp: VPS sẽ từ chối nếu đã giao cho máy khác."""
        n = 0
        while not self.over.wait(8):
            self.read_log()
            try:
                if not self.vps.call("bao", {"vid": self.vid, "step": self.step, "msgs": self.msgs}, timeout=30)["go"]:
                    self.gone.set()
                    kill(self.proc)
                    return
                n += 1
                if n % 8 == 0 and self.proc:  # ảnh vừa vẽ đưa về ngay, lỡ tắt máy cũng không phải vẽ lại
                    self.store.push()
            except Exception as e:
                say(f"Chưa báo được về VPS ({type(e).__name__}), vẫn làm tiếp.")

    def read_log(self):
        try:
            lines = (self.dir / "log.txt").read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
        except OSError:
            return
        lines = [x.rstrip("\r\n") for x in lines if x.endswith("\n")]  # dòng cuối có thể mới ghi được một nửa
        self.msgs = [json.loads(x[8:]) for x in lines if x.startswith("TINNHAN ")]
        if not self.sending:
            step = tien_do.last("\n".join([*lines, ""])) or self.step
            old, new = tien_do.parse(self.step), tien_do.parse(step)
            self.step = step
            if (old["pct"], old["step"]) != (new["pct"], new["step"]):
                say(f"{self.title}: {new['pct']}%, {new['step']}" + (f", còn {tien_do.spoken(new['left'])}" if new["left"] else ""))

    def make(self) -> int:
        out = self.dir / "ra"
        out.mkdir(parents=True)
        (self.dir / "tmp").mkdir()
        cmd = ["local_run.py"]
        if self.goi:
            cmd = ["ban_hang_viet.py", "--dung", str(self.lay_goi())]
        else:
            self.store.pull(self.alone)
        (self.dir / "script.json").write_text(json.dumps(self.script, ensure_ascii=False), encoding="utf-8")
        env = {**os.environ, **self.env, "ASSETS": str(ASSETS), "SCRIPT_FILE": str(self.dir / "script.json"),
               "TMPDIR": str(self.dir / "tmp"), "TEMP": str(self.dir / "tmp"), "TMP": str(self.dir / "tmp"),
               "VIDEO_OUT": str(out / "full.mp4"), "NHAT_KY": str(self.dir / "log.txt"), "MAY_OUT": str(out), **share(self.alone),
               "TELEGRAM_BOT_TOKEN": "vps", "TELEGRAM_CHAT_ID": "vps", "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1",
               "HF_HOME": str(ROOT / "giong")}
        with open(self.dir / "log.txt", "w", encoding="utf-8") as log:
            self.step = "đang chuẩn bị"
            self.proc = subprocess.Popen([sys.executable, str(HERE / cmd[0]), *cmd[1:]], cwd=HERE, env=env, stdout=log,
                                         stderr=subprocess.STDOUT, **NICE)  # ưu tiên thấp để máy vẫn dùng được việc khác
            if self.gone.is_set():
                kill(self.proc)
            return self.proc.wait()

    def lay_goi(self) -> Path:
        """Chờ VPS soạn xong gói dựng hình rồi mở ra."""
        while not self.vps.call("goi", {"vid": self.vid}, keep=600)["co"]:
            if self.gone.wait(3):
                raise Gone
        nha = self.dir / "goi"
        r = self.vps.call("goi", method="GET", keep=600, timeout=600, vid=self.vid)
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            z.extractall(nha)
        if json.loads((nha / "goi.json").read_text(encoding="utf-8"))["plan"].get("logo"):
            self.store.pull(self.alone)
        self.step = "đang dựng hình"
        return nha

    def run(self):
        say(f"Bắt đầu làm: {self.title}")
        t0 = time.time()
        awake(True)
        threading.Thread(target=self.beats, daemon=True).start()
        try:
            rc = self.make()
            try:
                shutil.copyfile(self.dir / "log.txt", ROOT / "log-video-gan-nhat.txt")
            except OSError:
                pass
            if self.gone.is_set():
                raise Gone
            chat = read(self.dir / "ra" / "tg.json", None)
            if rc == 0 and chat:
                chat["times"] = tien_do.times(tien_do.tail(self.dir / "log.txt"))
                self.step, self.sending = "99|||đang gửi video về VPS", True
                self.vps.send("full", self.vid, self.dir / "ra" / "full.mp4")
                if not chat["same"]:
                    self.vps.send("tg", self.vid, self.dir / "ra" / "tg.mp4")
            self.store.push(0)
            self.last_words()
            self.vps.call("xong", {"vid": self.vid, "rc": rc, "chat": chat}, keep=1800)
            say(f"{'Xong' if rc == 0 else 'Không làm được'}: {self.title} ({(time.time() - t0) / 60:.1f} phút)")
        except Gone:
            say(f"Đã dừng: {self.title}")
        except Exception as e:  # không báo được thì VPS tự lấy lại việc sau vài phút
            say(f"Lỗi khi làm {self.title}: {type(e).__name__}: {str(e)[:300]}")
        finally:
            self.over.set()
            awake(False)
            shutil.rmtree(self.dir, ignore_errors=True)

    def msgs_now(self) -> list:
        self.read_log()
        return self.msgs

    def last_words(self):
        """Tin nhắn cuối (ví dụ lý do lỗi) phải tới nơi trước khi báo xong."""
        self.vps.call("bao", {"vid": self.vid, "step": self.step, "msgs": self.msgs_now()}, keep=600)


def update(vps: Vps, version: str):
    """Tải bản đang chạy trên VPS, để hai máy luôn cùng một bản. chay.cmd đổi thư mục sau khi file này thoát."""
    say("VPS có bản mới, đang cập nhật...")
    new = ROOT / "app.new"
    shutil.rmtree(new, ignore_errors=True)
    r = vps.call("ma-nguon", method="GET", keep=600, timeout=300)
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        z.extractall(new)
    if may_phu.code_version(new) != version:
        shutil.rmtree(new, ignore_errors=True)
        raise RuntimeError("bản tải về chưa đủ")
    old, req = HERE / "requirements-vps.txt", new / "requirements-vps.txt"
    if not old.exists() or old.read_bytes() != req.read_bytes():
        subprocess.run([str(ROOT / "uv.exe"), "pip", "install", "-q", "--python", sys.executable, "-r", str(req)], check=True)
        shutil.rmtree(ROOT / "uv-cache", ignore_errors=True)
    (ROOT / "ban-moi.txt").write_text(version)  # chay.cmd thấy file này mới đổi thư mục


def read_video(vps: Vps, vid: str):
    """VPS bị YouTube chặn nên nhờ máy này đọc lời kể của một video."""
    say(f"Đọc lời video YouTube {vid} giúp VPS")
    try:
        res = {"ok": True, **doi_thu.fetch(vid)}
    except doi_thu.SourceError as e:
        res = {"ok": False, "error": str(e)}
    except Exception as e:
        res = {"ok": False, "error": f"máy Windows không đọc được ({type(e).__name__})"}
    try:
        vps.call("doc", {"vid": vid, **res}, keep=60)
    except Exception as e:
        say(f"Chưa gửi được lời video về VPS ({type(e).__name__})")


def capacity() -> int:
    """Làm mấy video cùng lúc. Video đầu tiên đã dùng gần hết các nhân, nên nhiều hơn 2 thì cái nào cũng chậm."""
    return int(read(ROOT / "tuy-chon.json", {}).get("cung_luc") or (2 if (os.cpu_count() or 1) >= 16 else 1))


def best(kind: str, default: int) -> int:
    """Số luồng nhanh nhất theo lần đo trên chính máy này (Measure)."""
    got = {int(k.split()[1]): v for k, v in read(MEASURED, {}).items() if k.startswith(kind + " ") and v}
    return min(got, key=got.get) if got else default


def share(alone: bool) -> dict:
    """Số luồng dựng hình và đọc giọng cho một video, ít hơn nếu đang có video khác. Thêm luồng chưa chắc nhanh hơn, nên theo số đo."""
    cpu = os.cpu_count() or 4
    draw, voice = best("hinh", max(2, min(12, cpu * 2 // 3))), best("giong", max(2, min(12, cpu)))
    return {"SONG_SONG": str(draw if alone else max(2, draw // 2)), "GIONG_LUONG": str(voice if alone else max(2, voice // 2))}


class Measure:
    """Lúc rảnh thì đo dần xem máy này đọc giọng và dựng hình nhanh nhất với mấy luồng. Có video là dừng ngay, lần rảnh sau đo tiếp."""

    def __init__(self):
        many = (os.cpu_count() or 1) >= 12
        self.todo = [f"giong {n}" for n in (20, 12, 28, 36)] + [f"hinh {n}" for n in (12, 20, 6)] if many else []
        self.proc, self.name, self.since = None, "", 0.0
        self.log, self.dir = ROOT / "do-may.txt", ROOT / "do-may"

    def stop(self):
        if self.proc:
            kill(self.proc)
            self.proc.wait()
            self.proc = None
        shutil.rmtree(self.dir, ignore_errors=True)

    def step(self):
        """Gọi mỗi lần hỏi việc mà không có video nào."""
        done = read(MEASURED, {})
        if self.proc:
            if self.proc.poll() is None and time.time() - self.since < 1500:
                return
            self.stop()
            text = self.log.read_text(encoding="utf-8", errors="replace")
            got = re.search(r"KETQUA .*?(\d+)s cho" if self.name.startswith("giong") else r"KETQUA .*dựng hình (\d+)s", text)
            ok = got and not self.proc_failed(text)
            done[self.name] = int(got[1]) if ok else 0  # 0: đo hỏng, không đo lại
            write(MEASURED, done)
            say(f"Đo máy: {self.name} luồng, {f'{got[1]} giây' if ok else 'không được, xem do-may-loi.txt'}")
            if not ok:
                shutil.copyfile(self.log, ROOT / "do-may-loi.txt")
        name = next((x for x in self.todo if x not in done), None)
        if not name:
            return
        self.name, (kind, n) = name, name.split()
        env = {**os.environ, "PYTHONUTF8": "1", "HF_HOME": str(ROOT / "giong"), "GIONG_LUONG": n if kind == "giong" else str(best("giong", 12))}
        cmd = ["thu_giong.py", str(self.dir), "24", f"1x{n}"] if kind == "giong" else ["thu_toc_do.py", str(HERE), str(self.dir), "2d", n, "36"]
        with open(self.log, "w", encoding="utf-8") as f:
            self.proc = subprocess.Popen([sys.executable, *cmd], cwd=HERE, env=env, stdout=f, stderr=subprocess.STDOUT, **NICE)
        self.since = time.time()

    @staticmethod
    def proc_failed(text: str) -> bool:
        rc = re.search(r"KETQUA .* rc (\d+)", text)
        return bool(rc and rc[1] != "0")


def work() -> int:
    vps = Vps()
    if not vps.conf.get("secret"):
        say("Máy này chưa ghép với VPS. Chạy lại lệnh cài và dán mã lấy từ bot.")
        return REPAIR
    only = socket.socket()
    try:
        only.bind(("127.0.0.1", int(os.environ.get("MAY_PORT") or 47813)))
    except OSError:
        say("Đã có một cửa sổ khác đang chạy.")
        return 0
    shutil.rmtree(WORK, ignore_errors=True)
    no_pause()
    store, jobs, version = Store(vps), [], may_phu.code_version()
    most, measure = capacity(), Measure()
    measure.stop()
    say(f"Sẵn sàng, làm tối đa {most} video cùng lúc. Cứ để cửa sổ này thu nhỏ, đóng lại là máy ngừng nhận video.")
    down = False
    while True:
        jobs = [j for j in jobs if j.thread.is_alive()]
        try:
            got = vps.call("viec", {"version": version, "free": most - len(jobs), "have": [j.vid for j in jobs]}, timeout=90)
            if down:
                say("Đã nối lại được với VPS.")
            down = False
            if got.get("update") or got.get("job"):
                measure.stop()
            if got.get("update"):
                if jobs:
                    time.sleep(20)
                    continue
                update(vps, got["update"])
                return UPDATE
            if got.get("read"):
                threading.Thread(target=read_video, args=(vps, got["read"]), daemon=True).start()
            elif got.get("job"):
                jobs.append(Job(vps, store, got["job"], alone=not jobs))
            elif len(jobs) >= most:
                time.sleep(10)
            elif not jobs:
                measure.step()
        except Unpaired:
            measure.stop()
            for j in jobs:
                j.gone.set()
                kill(j.proc)
            say("Máy này đã bị ngắt khỏi VPS. Muốn dùng lại thì chạy lại lệnh cài và dán mã mới.")
            return REPAIR
        except Exception as e:
            if not down:
                say(f"Chưa nối được với VPS ({type(e).__name__}: {str(e)[:150]}), đang tự thử lại...")
            down = True
            time.sleep(15)


def pair(code: str) -> int:
    host, _, key = "".join(code.split()).rpartition(".")
    if not host or not key:
        say("Mã chưa đúng. Chép cả dòng mã bot gửi.")
        return 1
    url = host if host.startswith("http") else f"https://{host.lower()}.trycloudflare.com"
    try:
        r = requests.post(url + "/may/ghep", json={"code": key, "name": socket.gethostname()}, timeout=30)
        got = r.json()
    except (requests.RequestException, ValueError) as e:
        say(f"Không nối được tới VPS ({type(e).__name__}). Kiểm tra mạng rồi lấy mã mới bằng lệnh /maytinh.")
        return 1
    if not got.get("secret"):
        say(got.get("error") or "Không ghép được.")
        return 1
    write(CONF, {"url": url, "secret": got["secret"]})
    say("Đã ghép với VPS.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["ghep"]:
        sys.exit(pair(sys.argv[2] if len(sys.argv) > 2 else input("Dán mã rồi bấm Enter: ")))
    sys.exit(work())
