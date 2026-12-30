"""Đưa giao diện web của bot ra internet bằng hai đường, đều miễn phí, không cần tài khoản hay tên miền:

- Trực tiếp (Direct): https://<IP của VPS>.sslip.io, Caddy tự xin chứng chỉ Let's Encrypt. Địa chỉ không đổi khi khởi động
  lại. Cần cổng 443 mở từ ngoài vào; không mở được thì chỉ dùng đường hầm.
- Đường hầm (Tunnel): Cloudflare Quick Tunnel, không cần mở cổng, nhưng địa chỉ đổi mỗi lần VPS khởi động lại.

install.sh chạy file này thành dịch vụ riêng (story-video-tunnel), nên cập nhật bot không làm đứt hai đường này. Địa chỉ
đang dùng ghi ở data/tunnel.json cho bot đọc: "direct" là đường trực tiếp, "url" là đường hầm.
"""
import hashlib
import hmac
import io
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

import requests

CF_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-"
DOH = "https://cloudflare-dns.com/dns-query"
DNS_WAIT = 1800
PORT = int(os.environ.get("WEB_PORT") or 8787)  # chỉ nghe trên 127.0.0.1
STATE = "tunnel.json"
CADDY = "2.11.9"  # đổi số bản thì đổi cả mã kiểm tra, lấy ở caddy_<bản>_checksums.txt của trang phát hành
CADDY_URL = "https://github.com/caddyserver/caddy/releases/download/v{0}/caddy_{0}_linux_{1}.tar.gz"
CADDY_SHA = {
    "amd64": "0e85544340290a16ce4bfb76fe7d65e9de1bf3a6e67f5ccfff30b30d27ea4c73e078077b7bf3e58ae60b6b12e44327705287059c775bca5782e8ee85ea7edd75",
    "arm64": "9e5e76d7888542924de2c25353ae87c5f77e2a22c5b1198633cae13688922282e05383d142599205c88d8d80eee5e967d291214d7abce4835329a191b20dd6e0"}
DOMAINS = ("sslip.io", "nip.io")  # tên miền công cộng trỏ thẳng về IP ghi trong tên; cái sau để phòng cái trước
# Caddy chỉ xin chứng chỉ qua cổng 443, nên có chứng chỉ nghĩa là từ internet vào được cổng đó
CADDYFILE = """{
	admin off
	auto_https disable_redirects
	servers {
		protocols h1 h2
	}
}
%s {
	tls {
		issuer acme {
			disable_http_challenge%s
		}
	}
	reverse_proxy 127.0.0.1:%d
}
"""


def health_id(token: str) -> str:
    """Câu trả lời của /health, để biết đang nói chuyện với đúng bot này."""
    return hmac.new(token.encode(), b"story-video health", hashlib.sha256).hexdigest()[:16]


def arch() -> str:
    return {"x86_64": "amd64", "aarch64": "arm64"}.get(os.uname().machine, os.uname().machine)


class State:
    """data/tunnel.json, hai đường cùng ghi vào."""

    def __init__(self, data: Path):
        self.file, self.lock, self.now = data / STATE, threading.Lock(), {"url": "", "error": "", "direct": ""}

    def write(self, **new):
        with self.lock:
            self.now.update(new)
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.now, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.file)


class Tunnel:
    def __init__(self, data: Path, token: str, state: State = None):
        self.data, self.health, self.state = data, health_id(token), state or State(data)

    def write(self, url: str = "", error: str = ""):
        self.state.write(url=url, error=error)

    def cloudflared(self) -> Path:
        """Chương trình đường hầm, lấy bản mới nhất từ trang phát hành chính thức; quá 60 ngày thì tải lại."""
        exe = self.data / "bin" / "cloudflared"
        if exe.exists() and time.time() - exe.stat().st_mtime < 60 * 86400:
            return exe
        tmp = exe.with_suffix(".tmp")
        try:
            exe.parent.mkdir(parents=True, exist_ok=True)
            with requests.get(CF_URL + arch(), stream=True, timeout=60) as r:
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
            self.write(error="Cloudflare chưa mở địa chỉ mới, có khi mất nhiều phút. Đừng khởi động lại, máy đang tự chờ")
            self.wait_dns(found[0].removeprefix("https://"), proc)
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

    def wait_dns(self, host: str, proc=None):
        """Chờ tên mới có thật trên internet rồi mới đưa cho điện thoại. Cloudflare có lúc báo đã nối mà nhiều phút sau tên
        mới có, mở trước lúc đó thì app treo ở màn hình xám. Mở lại đường hầm chỉ làm phải chờ lại từ đầu, nên cứ chờ.
        Hỏi qua HTTPS để chính VPS không nhớ nhầm là chưa có."""
        end = time.time() + DNS_WAIT
        while time.time() < end and (proc is None or proc.poll() is None):
            time.sleep(15)
            try:
                if requests.get(DOH, params={"name": host, "type": "A"}, headers={"Accept": "application/dns-json"},
                                timeout=10).json().get("Answer"):
                    return
            except (requests.RequestException, ValueError, AttributeError):
                pass

    def probe(self, url: str):
        """True là đúng bot trả lời, False là có trả lời nhưng hỏng, None là không gọi được."""
        try:
            return requests.get(url + "/health", timeout=20).text == self.health
        except requests.RequestException:
            return None


class Direct:
    """Đường trực tiếp: Caddy nghe cổng 443, giữ chứng chỉ, chuyển vào máy chủ web của bot."""

    def __init__(self, data: Path, token: str, state: State):
        self.data, self.health, self.state = data, health_id(token), state

    def caddy(self) -> Path:
        exe = self.data / "bin" / f"caddy-{CADDY}"
        if exe.exists():
            return exe
        exe.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(CADDY_URL.format(CADDY, arch()), timeout=300)
        r.raise_for_status()
        if hashlib.sha512(r.content).hexdigest() != CADDY_SHA.get(arch()):
            raise ValueError("file Caddy tải về không đúng")
        tmp = exe.with_suffix(".tmp")
        with tarfile.open(fileobj=io.BytesIO(r.content)) as t:
            tmp.write_bytes(t.extractfile("caddy").read())
        tmp.chmod(0o755)
        tmp.replace(exe)
        for old in exe.parent.glob("caddy-*"):
            if old != exe:
                old.unlink(missing_ok=True)
        return exe

    def ip(self) -> str:
        """IPv4 mà internet nhìn thấy."""
        r = requests.get("https://1.1.1.1/cdn-cgi/trace", timeout=20)
        return str(ipaddress.IPv4Address(re.search(r"^ip=(.+)$", r.text, re.M)[1].strip()))

    def config(self, hosts: list) -> str:
        return CADDYFILE % (", ".join(hosts), "", PORT)

    def loop(self):
        wait = 30
        while True:
            t0 = time.time()
            try:
                self.run(self.caddy(), [f"{self.ip().replace('.', '-')}.{d}" for d in DOMAINS])
            except Exception as e:
                print("Địa chỉ cố định:", type(e).__name__, str(e)[:200], flush=True)
            self.state.write(direct="")
            wait = 30 if time.time() - t0 > 600 else min(wait * 2, 3600)
            time.sleep(wait)

    def run(self, exe: Path, hosts: list):
        home = self.data / "caddy"
        home.mkdir(mode=0o700, exist_ok=True)
        conf = home / "Caddyfile"
        conf.write_text(self.config(hosts), encoding="utf-8")
        proc = subprocess.Popen([str(exe), "run", "--config", str(conf), "--adapter", "caddyfile"], stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True, errors="replace",
                                env={**os.environ, "XDG_DATA_HOME": str(home), "XDG_CONFIG_HOME": str(home)})
        last = []

        def read():
            for line in proc.stderr:
                if '"level":"error"' in line or "Error:" in line:
                    last[:] = [*last, line.strip()][-2:]
        threading.Thread(target=read, daemon=True).start()
        try:
            now, fails, t0, told = "", 0, time.time(), False
            while proc.poll() is None:
                good = [h for h in hosts if h == now or not now] if self.local() else None
                good = good and [h for h in good if self.works(h)]
                if good:
                    fails = 0
                    if not now:
                        now = good[0]
                        self.state.write(direct="https://" + now)
                        print("Địa chỉ cố định đã thông", flush=True)
                elif good is not None and now:
                    fails += 1
                    if fails >= 4:
                        print("Địa chỉ cố định không còn thông, mở lại.", flush=True)
                        return
                if not now and not told and time.time() - t0 > 180:
                    told = True  # Caddy vẫn tự thử lại, thưa dần
                    print("Chưa có địa chỉ cố định, thường do cổng 443 chưa mở từ ngoài vào:", " | ".join(last)[-600:], flush=True)
                time.sleep(20 if fails else 60 if now or told else 3)
            print("Caddy dừng:", " | ".join(last)[-600:], flush=True)
        finally:
            proc.kill()
            proc.wait()

    def local(self) -> bool:
        """Bot đang chạy; đang tắt để cập nhật thì không phải lỗi của đường này."""
        try:
            return requests.get(f"http://127.0.0.1:{PORT}/health", timeout=10).text == self.health
        except requests.RequestException:
            return False

    def works(self, host: str) -> bool:
        """Gọi thẳng vào cổng 443 của máy này, có kiểm tra chứng chỉ thật."""
        try:
            with socket.create_connection(("127.0.0.1", 443), timeout=10) as raw, \
                    ssl.create_default_context().wrap_socket(raw, server_hostname=host) as s:
                s.sendall(f"GET /health HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                return s.makefile("rb").read().endswith(self.health.encode())
        except OSError:  # gồm cả lỗi chứng chỉ
            return False


if __name__ == "__main__":
    data_dir = Path(os.environ["DATA_DIR"])
    try:
        bot_token = json.loads((data_dir / "keys.json").read_text(encoding="utf-8"))["TELEGRAM_BOT_TOKEN"]
    except (OSError, ValueError, KeyError):
        sys.exit("Chưa có key Telegram")
    st = State(data_dir)
    st.write(error="đang kết nối, chờ khoảng một phút")
    threading.Thread(target=Direct(data_dir, bot_token, st).loop, daemon=True).start()
    Tunnel(data_dir, bot_token, st).loop()
