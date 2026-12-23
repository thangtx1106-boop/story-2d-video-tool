"""Đường hầm đưa giao diện web của bot ra internet: Cloudflare Quick Tunnel, miễn phí, không cần tài khoản hay tên miền.

install.sh chạy file này thành dịch vụ riêng (story-video-tunnel), nên cập nhật hay khởi động lại bot không làm đổi địa
chỉ. Địa chỉ chỉ đổi khi VPS khởi động lại hoặc đường hầm hỏng; địa chỉ đang dùng ghi ở data/tunnel.json cho bot đọc.
"""
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

CF_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-"
PORT = int(os.environ.get("WEB_PORT") or 8787)  # chỉ nghe trên 127.0.0.1
STATE = "tunnel.json"


def health_id(token: str) -> str:
    """Câu trả lời của /health, để biết đang nói chuyện với đúng bot này."""
    return hmac.new(token.encode(), b"story-video health", hashlib.sha256).hexdigest()[:16]


class Tunnel:
    def __init__(self, data: Path, token: str):
        self.data, self.health = data, health_id(token)

    def write(self, url: str = "", error: str = ""):
        tmp = self.data / (STATE + ".tmp")
        tmp.write_text(json.dumps({"url": url, "error": error}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.data / STATE)

    def cloudflared(self) -> Path:
        """Chương trình đường hầm, lấy bản mới nhất từ trang phát hành chính thức; quá 60 ngày thì tải lại."""
        exe = self.data / "bin" / "cloudflared"
        if exe.exists() and time.time() - exe.stat().st_mtime < 60 * 86400:
            return exe
        arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(os.uname().machine, os.uname().machine)
        tmp = exe.with_suffix(".tmp")
        try:
            exe.parent.mkdir(parents=True, exist_ok=True)
            with requests.get(CF_URL + arch, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for part in r.iter_content(1 << 20):
                        f.write(part)
            tmp.chmod(0o755)
            subprocess.run([str(tmp), "--version"], check=True, capture_output=True, timeout=30)  # tải thiếu là lỗi
            tmp.replace(exe)
        except Exception:
            tmp.unlink(missing_ok=True)
            if not exe.exists():
                raise
        return exe

    def loop(self):
        """Giữ đường hầm luôn chạy: chết hoặc mất kết nối thì mở cái mới. Mở quá dày sẽ bị Cloudflare từ chối."""
        wait, error = 15, "đang kết nối, chờ khoảng một phút"
        while True:
            t0 = time.time()
            self.write(error=error)
            try:
                error = self.run(self.cloudflared())
            except Exception as e:
                error = f"chưa tải hoặc chạy được chương trình kết nối ({type(e).__name__}), máy đang tự thử lại"
                print("Đường hầm:", type(e).__name__, str(e)[:200], flush=True)
            self.write(error=error)
            wait = 15 if time.time() - t0 > 600 else min(wait * 2, 240)
            time.sleep(wait)

    def run(self, exe: Path) -> str:
        """Mở một đường hầm và canh tới khi nó hỏng. Trả về lý do để báo cho người dùng."""
        proc = subprocess.Popen([str(exe), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace",
                                env={k: v for k, v in os.environ.items() if not k.startswith("TUNNEL_")})
        found, ready, last = [], threading.Event(), []

        def read():
            for line in proc.stderr:
                last[:] = [*last, line.strip()][-5:]
                m = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
                if m and not found:
                    found.append(m.group())
                if "Registered tunnel connection" in line:
                    ready.set()
        threading.Thread(target=read, daemon=True).start()
        try:
            if not ready.wait(150) or not found:
                print("Không mở được đường hầm:", " | ".join(last)[-600:], flush=True)
                return "chưa kết nối được tới Cloudflare, máy đang tự thử lại"
            time.sleep(5)  # chờ địa chỉ mới có hiệu lực
            self.write(url=found[0])
            print("Đường hầm đã thông", flush=True)
            fails, worked = 0, False
            while proc.poll() is None:
                if self.probe(f"http://127.0.0.1:{PORT}"):  # bot đang tắt để cập nhật thì không phải lỗi đường hầm
                    got = self.probe(found[0])
                    worked = worked or got is True
                    # Không gọi được (None) từ lần đầu thường do VPS nhớ nhầm địa chỉ mới là chưa có, chứ vẫn thông
                    fails = 0 if got or (got is None and not worked) else fails + 1
                if fails >= 4:
                    print("Đường hầm không còn thông, mở lại.", flush=True)
                    break
                time.sleep(20 if fails else 60)
            else:
                print("Đường hầm dừng:", " | ".join(last)[-600:], flush=True)
            return "vừa mất kết nối, máy đang mở lại, chờ khoảng một phút"
        finally:
            proc.kill()
            proc.wait()

    def probe(self, url: str):
        """True là đúng bot trả lời, False là có trả lời nhưng hỏng, None là không gọi được."""
        try:
            return requests.get(url + "/health", timeout=20).text == self.health
        except requests.RequestException:
            return None


if __name__ == "__main__":
    data_dir = Path(os.environ["DATA_DIR"])
    try:
        bot_token = json.loads((data_dir / "keys.json").read_text(encoding="utf-8"))["TELEGRAM_BOT_TOKEN"]
    except (OSError, ValueError, KeyError):
        sys.exit("Chưa có key Telegram")
    Tunnel(data_dir, bot_token).loop()
