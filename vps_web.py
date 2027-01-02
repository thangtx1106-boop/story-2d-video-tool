"""Giao diện web của bot, mở ngay trong Telegram bằng nút "Mở app" cạnh ô nhập chữ (Telegram Mini App).

- Máy chủ web chỉ nghe trên 127.0.0.1; vps_tunnel.py đưa nó ra internet bằng một địa chỉ cố định (cổng 443) và một đường
  hầm dự phòng của Cloudflare. Địa chỉ đổi thì bot tự gắn lại vào nút.
- Ai biết địa chỉ cũng tải được trang trống, nhưng mọi dữ liệu và thao tác đều cần chữ ký do Telegram cấp cho đúng
  TELEGRAM_CHAT_ID (login bên dưới). Ảnh và video dùng link có chữ ký riêng, có hạn.
"""
import base64
import gzip
import hashlib
import hmac
import io
import json
import os
import pickle
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, quote, urlsplit

import requests

import ban_hang
import creatok
import doi_thu
import hen_gio
import loi_chao
import logo
import khung_vien
import nen_nau_an
import video_nen
import stories
import tien_do
import tim_video
import vps_tunnel
import facebook_post
import gemini
import giong_saydi
import giong_that
import tiktok_post
import youtube_post
from youtube_title import youtube_line

HERE = Path(__file__).resolve().parent
SAMPLES = HERE / "giong-mau"  # đoạn nghe thử từng giọng kể
SDK_URL = "https://telegram.org/js/telegram-web-app.js"
LOGIN_MAX_AGE = 24 * 3600   # chữ ký của Telegram cũ hơn thì phải mở lại app
SESSION = 12 * 3600
MAX_BODY = 128 * 1024
MAX_PHOTO = 4 * 1024 * 1024  # trang đã thu nhỏ ảnh trước khi gửi
MAX_TEXT = 6000
CHUNK = 256 * 1024


class Bad(Exception):
    """Lỗi báo thẳng cho người dùng."""

    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


def check_init_data(raw: str, token: str, chat: str, now=None) -> bool:
    """Chữ ký Telegram gửi kèm khi mở app: đúng bot này, còn mới, và đúng người chủ."""
    try:
        data = dict(parse_qsl(raw, keep_blank_values=True, strict_parsing=True))
        got = data.pop("hash")
        text = "\n".join(f"{k}={data[k]}" for k in sorted(data))
        key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(hmac.new(key, text.encode(), hashlib.sha256).hexdigest().encode(), got.encode()):
            return False
        age = (now or time.time()) - int(data["auth_date"])
        return -300 < age < LOGIN_MAX_AGE and str(json.loads(data["user"])["id"]) == chat
    except (KeyError, ValueError, TypeError):
        return False


class Web:
    def __init__(self, bot):
        self.b, self.vb = bot, sys.modules[type(bot).__module__]  # vps_bot (tên là __main__ khi chạy thẳng)
        self.secret = secrets.token_bytes(32)  # khởi động lại thì phiên cũ hết hiệu lực
        self.act_lock = threading.Lock()
        self.seen = 0.0
        self.url, self.tunnel, self.error = "", "", "đang bật, chờ khoảng một phút"
        self.shown = None  # hai địa chỉ đang nằm trên tin có nút mở app
        self.sdk = b""
        self.port = 0
        self.infos = {}                  # thông tin video đã đọc: {tên: (dấu của file, thông tin)}, khỏi đọc lại mỗi lần hỏi
        self.lib = []                    # việc thêm vào kho đang chạy hoặc bị lỗi: [{id, kind, name, error}]
        self.lib_lock = threading.Lock()  # làm từng việc một cho nhẹ máy

    # --- chữ ký ----------------------------------------------------------

    def sign(self, what: str, ttl: int = SESSION, now=None) -> str:
        exp = str(int((now or time.time()) + ttl))
        return exp + "." + hmac.new(self.secret, f"{what}|{exp}".encode(), hashlib.sha256).hexdigest()

    def valid(self, what: str, sig: str) -> bool:
        exp, _, mac = (sig or "").partition(".")
        if not exp.isdecimal() or int(exp) < time.time():
            return False
        want = hmac.new(self.secret, f"{what}|{exp}".encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(want.encode(), mac.encode())

    def link(self, path: str) -> str:
        """Link ảnh/video có chữ ký. Hạn làm tròn theo giờ để link không đổi mỗi lần hỏi (khỏi tải lại)."""
        return f"{path}?k={self.sign(path, now=time.time() // 3600 * 3600)}"

    # --- dữ liệu cho trang -----------------------------------------------

    def watching(self) -> bool:
        return time.time() - self.seen < 25

    def options(self) -> dict:
        vb, b = self.vb, self.b
        return {"styles": vb.STYLES, "corners": logo.LABEL_POS, "label_max": logo.LABEL_MAX, "voices": vb.VOICES, "audio_voices": vb.AUDIO_VOICES,
                "pace": {v: 200 / n for v, n in giong_that.PER_MINUTE.items()},
                "samples": {v: self.link(f"/media/giong/{v}") for v in (*vb.AUDIO_VOICES, *giong_saydi.VOICES) if (SAMPLES / f"{v}.mp3").exists()}, "lengths": vb.LENGTHS, "audio": vb.AUDIO_LENGTHS, "backs": vb.BACKS, "settings": vb.SETTINGS, "lib": [dict(x) for x in self.lib],
                "price": vb.IMAGE_PRICE, "ban_phan": ban_hang.PHAN, "ban_kieu": ban_hang.KIEU, "ban_nguoi": ban_hang.NGUOI, "ban_dai": ban_hang.DAI, "ban_net": ban_hang.NET, "ban_kt": ban_hang.KY_TU, "ban_so": list(ban_hang.SO_CHUYEN), "ban_chu": {k: v[:2] for k, v in ban_hang.chu_dai().items()}, "ban_ve": ban_hang.ANH_AI, "modes": doi_thu.MODES,
                "bgs": [{"id": k, "name": m["place"], "img": self.link(f"/media/bg/{k}")} for k, m in self.own_bgs()],
                "musics": [[v, name] for v, name in b.musics().values()],
                "chars": [{"id": c, "name": m["name"], "gender": {"male": "nam", "female": "nữ"}.get(m.get("gender"), ""),
                           "age": str(m.get("age") or ""), "img": self.link(f"/media/char/{c}")}
                          for c, m in b.chars().items()]}

    def own_bgs(self) -> list:
        try:
            shots = pickle.loads((self.vb.ASSETS / "_shots.pkl").read_bytes())
        except Exception:
            return []
        return sorted(((k, m) for k, m in shots.items() if isinstance(m, dict) and m.get("own")),
                      key=lambda x: -x[1].get("created", 0))

    @staticmethod
    def spent(times) -> str:
        """Làm video mất bao lâu, bước lâu nhất đứng trước."""
        t = tien_do.clean_times(times)
        if not t.get("tong"):
            return ""
        say = lambda s: f"{s} giây" if s < 60 else f"{round(s / 60)} phút" if s < 3600 else f"{s // 3600} giờ {s % 3600 // 60} phút"  # noqa: E731
        steps = sorted(((v, k) for k, v in t.items() if k != "tong" and v >= max(1, .02 * t["tong"])), reverse=True)
        where = "máy Windows" if times.get("where") == "máy Windows" else "VPS"
        return f"Làm mất {say(t['tong'])} trên {where}" + (": " + ", ".join(f"{tien_do.NAMES[k]} {say(v)}" for v, k in steps) if steps else "") + "."

    def video_info(self, f: Path) -> dict | None:
        """Phần trang cần trong file thông tin của một video. Chỉ đọc lại khi file đổi."""
        try:
            st = f.stat()
        except OSError:
            return None
        mark, old = (st.st_mtime_ns, st.st_size), self.infos.get(f.stem)
        if old and old[0] == mark:
            return old[1]
        info = self.vb.read_json(f, None)
        if not info:
            return None
        script, post = info.get("script") or {}, info.get("post") or {}
        if post.get("title") and not post.get("youtube"):  # video làm trước khi có dòng dán YouTube
            post["youtube"] = youtube_line(post["title"], re.findall(r"#\w+", post.get("caption") or ""))
        out = {"title": info.get("title") or "Video", "created": info.get("created", 0), "post": post, "sid": info.get("sid"),
               "script": bool(script), "ban": bool(script.get("ban_hang")), "ban_hang": {k: v for k, v in (script.get("ban_hang") or {}).items() if k == "sp_tiktok"}, "audio": bool(script.get("audio")), "plan": bool(info.get("plan")),
               "times": self.spent(info.get("times"))}
        self.infos[f.stem] = mark, out
        return out

    def videos(self) -> list:
        out, bi_bo = [], self.b.lich.bi_bo()
        for f in sorted(self.vb.VIDEOS.glob("*.mp4"), reverse=True):
            info = self.video_info(f.with_suffix(".json"))
            if info:  # chưa có file thông tin là chưa làm xong
                out.append({**info, "id": f.stem, "bo": f.stem in bi_bo, "mb": round(f.stat().st_size / 1048576, 1),
                            "sid": info["sid"] if info["sid"] in self.b.stories else "",
                            "yt": self.b.youtube.status(f.stem), "cover": self.cover(f.stem),
                            "fb": self.b.facebook.status(f.stem),
                            "tk": (self.b.tiktok_ban if info["ban"] else self.b.tiktok).status(f.stem),
                            **({"gio": self.b.creatok.status(f.stem), "sp": self.b.ban_hang.sp_cua(f.stem, {"script": {"ban_hang": info["ban_hang"]}})} if info["ban"] else {}),
                            "src": self.link(f"/media/video/{f.stem}")})
        return out

    def cover(self, vid: str) -> dict:
        """Ảnh bìa YouTube của một video: link ảnh, đang vẽ hay không, lỗi lần vẽ gần nhất."""
        mark, now = self.b.youtube.cover_id(vid), self.b.covers.get(vid)
        return {"id": mark, "img": f"{self.link(f'/media/cover/{vid}')}&v={mark}" if mark else "", "busy": now == "", "error": now or ""}

    @staticmethod
    def minutes(script: dict, voice: str = "") -> int:
        """Truyện audio dài khoảng bao nhiêu phút khi đọc lên; 0 nếu không phải truyện audio."""
        if not script.get("audio"):
            return 0
        return max(1, round(sum(len(s["text"].split()) for s in script["shots"]) / giong_that.PER_MINUTE.get(voice, 200)))

    def draft(self, n: str, d: dict) -> dict:
        out = {"n": n, "stage": d["stage"], "text": d["text"], "opts": d["opts"], "sid": d.get("sid", ""), "note": d.get("note", ""),
               "busy": (d.get("busy") or {}).get("task", ""), "plan": self.plan(d)}
        now = self.b.writing
        if now and now[0] == n and out["busy"] == "write":
            out["bar"] = {**tien_do.writing(now[1], now[2]), "started": int(now[2])}
        if d.get("source"):
            s = d["source"]
            out["source"] = {"title": s["title"], "channel": s["channel"], "vid": s["vid"], "ready": bool(s["text"])}
        if d["stage"] == "ideas":
            out["ideas"] = d["ideas"]
        elif d["stage"] == "script":
            sc = d["script"]
            voice, main = self.vb.narrator(sc, self.b.series_of(d))
            out.update(title=sc["title"], style=self.vb.STYLES.get(sc.get("style"), "").split(" (")[0], new_images=d["new_images"], new_chars=d["new_chars"],
                       mins=self.minutes(sc, d["opts"]["voice"]),
                       cost=d["new_images"] * self.vb.IMAGE_PRICE, auto_voice=voice, main=main,
                       shots=[{"t": s["text"], "c": s.get("chapter") or "",
                               "s": "" if (s.get("speaker") or "narrator") == "narrator" else s["speaker"]}
                              for s in sc["shots"]])
        return out

    def plan(self, x: dict) -> dict | None:
        """Giờ đăng chọn sẵn của một nháp hoặc một video chưa xong, để hiện lên thẻ."""
        p = self.b.plan_of(x)
        return {**p, "at": hen_gio.at(p), "late": hen_gio.late(p)} if p else None

    def clean_plan(self, x, opts: dict) -> dict | None:
        b = self.b
        on = {"yt": b.youtube.connected, "tk": b.tiktok.connected and opts["length"] not in self.vb.LONG, "fb": b.facebook.connected}
        try:
            return hen_gio.clean(x, [k for k in on if on[k]])
        except ValueError as e:
            raise Bad(str(e))

    def story(self, sid: str, st: dict) -> dict:
        return {"id": sid, "name": st["name"], "done": st["done"], "opts": st["opts"], "busy": self.b.story_busy(sid),
                "learning": sid in self.b.learning, "ep": stories.episode(stories.series(st)),
                **{k: st[k] for k in stories.FIELDS}, "chars": [c["name"] for c in st["characters"]],
                "eps": [{"ep": e["ep"], "recap": e.get("recap", ""), "redo": "before" in e} for e in st["episodes"]]}

    def youtube(self) -> dict:
        """Tình trạng kết nối YouTube. Không bao giờ gửi mã bí mật ra trang."""
        y = self.b.youtube
        with y.cv:
            return {"on": y.connected, "channel": y.conf.get("channel", ""), "auto": y.conf["auto"],
                    "privacy": y.conf["privacy"], "schedule": y.conf["schedule"], "times": y.conf["times"],
                    "next": y.next_at(), "choices": youtube_post.PRIVACY, "setup": youtube_post.SETUP_URL,
                    "client": bool(y.conf.get("client_id")), "api": y.api_url(), "login": y.login_url()}

    def tiktok(self, t=None) -> dict:
        """Tình trạng kết nối TikTok qua Buffer. Không bao giờ gửi khoá ra trang."""
        t = t or self.b.tiktok
        with t.cv:
            return {"on": t.connected, "channel": t.conf.get("name", ""), "auto": t.conf["auto"], "times": t.conf["times"],
                    "ai": t.conf["ai"], "next": t.next_at(), "keys": tiktok_post.KEY_URL, "channels": tiktok_post.CHANNELS_URL,
                    "tim": t.tim.get("kenh") or [], "co_khoa": bool(t.kia.conf.get("key")), "kia": t.kia.conf.get("name", "")}

    def facebook(self) -> dict:
        """Tình trạng kết nối Facebook. Không bao giờ gửi mã bí mật ra trang."""
        f = self.b.facebook
        with f.cv:
            return {"on": f.connected, "client": bool(f.conf.get("app_id")), "page": f.conf.get("page", ""),
                    "name": f.page().get("name", ""), "pages": [[p["id"], p["name"]] for p in f.conf.get("pages", [])],
                    "until": f.conf.get("until", 0), "apps": facebook_post.APPS_URL, "explorer": facebook_post.EXPLORER_URL,
                    "policy": facebook_post.PRIVACY_URL}

    def own(self) -> dict:
        """Video nền của chủ máy, kèm link ảnh nhỏ."""
        st = self.b.own.status()
        for v in st["list"]:
            v["img"] = self.link(f"/media/nen/{v['id']}") if v.pop("thumb") else ""
            v["kind"] = tim_video.scene(v["name"]) if v.pop("by") else "own"
        a = self.vb.ASSETS
        key = hashlib.md5(f"{khung_vien.version(a)}{next((v['id'] for v in st['list'] if v['img']), '')}".encode()).hexdigest()[:8]
        return {**st, "frame": {"name": khung_vien.name(a), "max": khung_vien.NAME_MAX, "logo": bool(khung_vien.own_logo(a)),
                                "img": f"{self.link('/media/khung/xem')}&v={key}"}}

    def state(self) -> dict:
        b = self.b
        with b.cv:
            st = {"opts": b.opts, "drafts": [self.draft(n, d) for n, d in reversed(list(b.drafts.items()))
                                               if d["stage"] != "next" or d.get("busy")],  # lời mời viết tập sau nằm ở mục Truyện
                  "stories": [self.story(k, x) for k, x in sorted(b.stories.items(), key=lambda x: -x[1]["updated"])],
                  "jobs": [{"id": str(x["job"].get("id", "")), "plan": self.plan(x["job"]), "length": x["job"]["opts"]["length"], "title": x["job"]["script"]["title"], "started": int(x["started"]), **{k: x[k] for k in ("step", "pct", "left", "at")},
                            "where": x["where"] if b.helper.paired else ""} for x in b.running()],
                  "queue": [{"id": str(j.get("id", "")), "title": j["script"]["title"], "note": b.yielding(j), "plan": self.plan(j), "length": j["opts"]["length"]} for j in b.queue]}
            text = json.dumps(st, ensure_ascii=False)  # chép ra trong lúc còn giữ khoá
        return {**json.loads(text), **self.options(), "videos": self.videos(), "youtube": self.youtube(),
                "facebook": self.facebook(), "tiktok": self.tiktok(), "tiktok_ban": self.tiktok(self.b.tiktok_ban), "kitchen": self.b.kitchen.status(), "own": self.own(), "chao": loi_chao.settings(self.vb.ASSETS), "find": self.b.finder.status(), "ban": self.b.ban_hang.xem(self.link), "creatok": self.creatok(), "lich": self.b.lich.xem(),
                "gemini": b.gemini.xem(), "ban_giong": b.ban_hang.cac_giong(), "saydi": {"on": bool(b.saydi.key), "ds": ["auto", *giong_saydi.VOICES], "keys": giong_saydi.KEY_URL},
                "reader": {"on": self.b.reader.connected, "keys": doi_thu.READER_KEY_URL}}  # không gửi khoá ra trang

    # --- thao tác --------------------------------------------------------

    def clean_opts(self, o, old: dict) -> dict:
        if not isinstance(o, dict):
            return dict(old)
        have, musics = self.b.chars(), {v for v, _ in self.b.musics().values()}
        chars = o.get("chars") if isinstance(o.get("chars"), list) else old["chars"]
        pick = lambda k, allowed: o[k] if isinstance(o.get(k), str) and o[k] in allowed else old[k]  # noqa: E731
        length = pick("length", self.vb.ALL_LENGTHS)
        voices = self.vb.AUDIO_VOICES if length in self.vb.AUDIO_LENGTHS else self.vb.VOICES
        voice = pick("voice", voices)
        return {**old, "style": o["style"] if o.get("style") in list(self.vb.STYLES) else old.get("style", "2d"),
                "voice": voice if voice in voices else "auto", "length": length,
                "nen": o["nen"] if o.get("nen") in list(self.vb.BACKS) else old.get("nen", "que"),
                "chu": bool(o.get("chu", old.get("chu"))),
                "music": pick("music", musics), "setting": o["setting"] if o.get("setting") in list(self.vb.SETTINGS) else old.get("setting", "auto"),
                "series": bool(o.get("series", old.get("series"))),
                "label": logo.clean_label(o.get("label", old.get("label"))),
                "label_pos": o["label_pos"] if o.get("label_pos") in list(logo.LABEL_POS) else old.get("label_pos", "tl"),
                "chars": [c for c in dict.fromkeys(str(c) for c in chars) if c in have][:3]}

    def remember(self, opts: dict):
        if opts["length"] in self.vb.AUDIO_LENGTHS:  # mục Audio có lựa chọn riêng, không đổi lựa chọn của video thường
            return
        self.b.opts = {**opts, "chars": list(opts["chars"]), "setting": "auto",  # chat không có nút Bối cảnh
                       "label": ""}  # số tập chỉ cho video này

    def act(self, path: str, q: dict):
        with self.act_lock:  # bấm hai lần liền: lần sau thấy trạng thái mới
            {"/api/new": self.new, "/api/draft": self.on_draft, "/api/job": self.on_job,
             "/api/video": self.on_video, "/api/story": self.on_story, "/api/library": self.on_library,
             "/api/youtube": self.on_youtube, "/api/facebook": self.on_facebook,
             "/api/tiktok": self.on_tiktok, "/api/kitchen": self.on_kitchen, "/api/own": self.on_own, "/api/find": self.on_find, "/api/reader": self.on_reader, "/api/banhang": self.on_ban, "/api/creatok": self.on_creatok, "/api/lich": self.on_lich, "/api/gemini": self.on_gemini}[path](q)

    def on_ban(self, q: dict):
        """Mục Bán hàng, xem ban_hang.py."""
        try:
            self.b.ban_hang.lam(q)
        except ban_hang.LoiBanHang as e:
            raise Bad(str(e), 409)

    def creatok(self) -> dict:
        d = self.b.creatok.xem()
        for x in d["sp"]:
            x["img"] = self.link(f"/media/spanh/{x['id']}")
        return d

    def on_creatok(self, q: dict):
        """Kết nối CreatOK, lấy danh sách sản phẩm, đăng hoặc bỏ hẹn một video kèm giỏ."""
        c, what = self.b.creatok, q.get("action")
        try:
            if what == "noi":
                c.noi()
            elif what == "dan":
                c.dan(str(q.get("url") or ""))
            elif what == "thoi":
                c.thoi()
            elif what == "chon":
                c.chon(str(q.get("uid") or ""))
            elif what == "sp":
                c.lay_sp()
            elif what == "ngat":
                c.ngat()
            elif what == "dang":
                self.b.post_gio(str(q.get("id")), str(q.get("sp") or ""), str(q.get("when") or "now"))
            elif what == "bo":
                c.cancel(str(q.get("id")))
            else:
                raise Bad("Thao tác không đúng.")
        except tiktok_post.TikTokError as e:
            raise Bad(str(e)[:1].upper() + str(e)[1:], 409)

    def on_lich(self, q: dict):
        """Lịch tự động của mục Bán hàng."""
        try:
            self.b.lich.lam(q)
        except tiktok_post.TikTokError as e:
            raise Bad(str(e)[:1].upper() + str(e)[1:], 409)

    def new(self, q: dict):
        b, what = self.b, q.get("action")
        text = str(q.get("text") or "").strip()[:MAX_TEXT]
        if what not in ("ideas", "write", "auto"):
            raise Bad("Thao tác không đúng.")
        src = q.get("source") if isinstance(q.get("source"), dict) else {}
        link = str(src.get("link") or "")[:500]
        if not link and doi_thu.video_id(text):  # dán thẳng link vào ô ý tưởng
            link, text = text, doi_thu.without_link(text)
        try:
            source = doi_thu.new_source(link, str(src.get("text") or "")[:doi_thu.TEXT_MAX * 2], str(src.get("mode")), text[:2000])
        except doi_thu.SourceError as e:
            raise Bad(f"{e}.")
        if not text and not source and what != "ideas":
            raise Bad("Bạn nhập ý tưởng trước nhé.")
        with b.cv:
            opts = self.clean_opts(q.get("opts"), b.opts)
            if what == "auto":
                self.need_kitchen(opts, opts["length"] in self.vb.AUDIO_LENGTHS)
            plan = self.clean_plan(q.get("plan"), opts)
            self.remember(opts)
            seen = [t for d in b.drafts.values() for t in d.get("seen", [])][-30:]
        n = b.new_draft(text=doi_thu.label(source) if source else text or self.vb.ANY_TOPIC, opts=opts, web=True, seen=seen,
                        **({"source": source} if source else {}), **({"plan": plan} if plan else {}))
        b.start_task(n, "ideas" if what == "ideas" else "write", auto=what == "auto")

    def on_draft(self, q: dict):
        b, n, what, arg = self.b, str(q.get("n")), q.get("action"), q.get("arg")
        with b.cv:
            d = b.drafts.get(n)
            if d is None:
                raise Bad("Mục này không còn nữa.", 409)
            if what == "plan":  # đổi được cả lúc kịch bản đang được viết
                b.set_plan(d, self.clean_plan(arg, d["opts"]))
                return
            if d.get("busy"):
                if what == "stop":
                    del d["busy"]
                    b.save()
                    return
                raise Bad("Mục này đang được viết, chờ chút nhé.", 409)
            if isinstance(q.get("opts"), dict):
                d["opts"] = self.clean_opts(q["opts"], d["opts"])
                if not d.get("sid"):  # lựa chọn của một truyện chỉ dùng cho truyện đó
                    self.remember(d["opts"])
                b.save()
            if "plan" in q:  # giờ vừa chọn trên thẻ mà chưa bấm lưu
                b.set_plan(d, self.clean_plan(q["plan"], d["opts"]))
        stage = d["stage"]
        if what == "opts":
            b.show(n)
        elif what == "ideas" and not d.get("sid") and stage in ("idea", "ideas"):
            b.start_task(n, "ideas")
        elif what == "pick" and stage == "ideas" and isinstance(arg, int) and 0 <= arg < len(d["ideas"]):
            b.pick_idea(n, d["ideas"][arg])
        elif what == "write":
            b.start_task(n, "write")
        elif what == "edit" and stage == "script" and str(arg or "").strip():
            b.start_task(n, "edit", request=str(arg).strip()[:2000])
        elif what == "go" and stage == "script":
            self.need_kitchen(d["opts"], bool(d["script"].get("audio")))
            if (plan := b.plan_of(d)) and hen_gio.late(plan):
                raise Bad(f"Giờ hẹn đăng {youtube_post.when(hen_gio.at(plan))} đã qua hoặc sát quá. Bạn đổi giờ ở ô Giờ đăng rồi bấm lại nhé.")
            b.enqueue(n)
        elif what == "drop":
            with b.cv:
                b.drafts.pop(n, None)
                if b.editing == n:
                    b.editing = None
                b.save()
            if d.get("msg"):
                b.strip(d["msg"])
        else:
            raise Bad("Thao tác không đúng.")

    def on_job(self, q: dict):
        b = self.b
        with b.cv:
            if q.get("action") == "stop":
                if b.current and int(b.started) == q.get("started"):  # đúng video đang thấy trên màn hình
                    b.cancelled = True
                    b.kill(b.proc)
                for x in b.running():
                    if x["vid"] and int(x["started"]) == q.get("started"):
                        b.helper.cancel(x["vid"])
            elif q.get("action") == "plan":  # video đang chờ hoặc đang làm, trên cả hai máy
                job = next((j for j in [*b.queue, *(x["job"] for x in b.running())] if q.get("id") and str(j.get("id", "")) == str(q["id"])), None)
                if job is None:
                    raise Bad("Video này vừa làm xong. Bạn xem ở mục Video nhé.", 409)
                b.set_plan(job, self.clean_plan(q.get("plan"), job["opts"]))
            elif q.get("action") == "unqueue":
                job = next((j for j in b.queue if str(j.get("id", "")) == str(q.get("id"))), None)
                if job:
                    b.queue.remove(job)
                    if job.get("ban_hang"):
                        b.ban_hang.sau(job, "", "Đã lấy ra khỏi hàng chờ.")
                        b.save()
                        return
                    job = {k: v for k, v in job.items() if k not in ("at", "lost")}
                    b.new_draft(**{**job, "stage": "script", "web": True, "note": "Đã lấy ra khỏi hàng chờ."})
            else:
                raise Bad("Thao tác không đúng.")

    def on_video(self, q: dict):
        vid = str(q.get("id"))
        if q.get("action") not in ("delete", "cover", "bo", "lay_lai") or not re.fullmatch(r"\d{1,20}", vid):
            raise Bad("Thao tác không đúng.")
        if q["action"] == "cover":
            threading.Thread(target=self.b.make_cover, args=(vid,), daemon=True).start()
            time.sleep(.3)  # để trang nhận về đã thấy "đang vẽ"
            return
        if q["action"] in ("bo", "lay_lai"):
            if not (self.vb.VIDEOS / (vid + ".mp4")).exists():
                raise Bad("Video này không còn trong máy.", 409)
            if q["action"] == "bo" and any(p.status(vid).get("state") in ("wait", "up", "sched", "check") for p in (self.b.youtube, self.b.facebook, self.b.tiktok, self.b.tiktok_ban)):
                raise Bad("Video này đang hẹn đăng. Bạn bỏ hẹn trước rồi chuyển nhé.", 409)
            try:
                self.b.lich.xep(vid, q["action"] == "bo")
            except tiktok_post.TikTokError as e:
                raise Bad(str(e)[:1].upper() + str(e)[1:], 409)
            return
        for ext in (".mp4", ".json", ".jpg"):
            (self.vb.VIDEOS / (vid + ext)).unlink(missing_ok=True)
        self.b.lich.quen(vid)

    def on_youtube(self, q: dict):
        """Kết nối kênh YouTube, chọn cách đăng, đăng một video."""
        y, what = self.b.youtube, q.get("action")
        try:
            if what == "client":
                y.set_client(str(q.get("id") or "")[:500], str(q.get("secret") or "")[:500])
            elif what == "finish":
                y.finish(str(q.get("url") or "")[:4000])
            elif what == "opts":
                y.set_opts(q.get("auto"), q.get("privacy"), q.get("schedule"), q.get("times"))
            elif what == "disconnect":
                y.disconnect()
            elif what == "post":
                self.b.post_youtube(str(q.get("id")), str(q.get("when") or ""))
            elif what == "cover":
                y.set_cover(str(q.get("id")))
            else:
                raise Bad("Thao tác không đúng.")
        except youtube_post.YouTubeError as e:
            raise Bad(str(e), 409)

    def need_kitchen(self, opts: dict, audio: bool):
        """Chọn nền quay thật mà máy chưa có đoạn nào thì báo trước, đừng để làm mấy tiếng rồi mới biết."""
        if audio and opts.get("nen") == "cua_toi" and not (o := self.b.own.status())["ready"]:
            raise Bad("Máy đang tải hoặc cắt video nền của bạn, chờ vài phút rồi bấm lại nhé." if o["busy"] else
                      f"Cần ít nhất {o['need']} giây video nền. Bạn thêm video ở mục Audio, hoặc chọn kiểu hình khác.", 409)
        k = self.b.kitchen.status()
        if audio and opts.get("nen") == "nau_an" and not k["ready"]:
            raise Bad(f"Máy đang tải các đoạn nấu ăn ({k['have']}/{nen_nau_an.READY}), chờ vài phút rồi bấm lại nhé." if k["busy"] else
                      "Chưa có đoạn nấu ăn nào. Bạn kết nối Coverr ở mục Audio, hoặc chọn kiểu hình khác.", 409)

    def on_kitchen(self, q: dict):
        """Kết nối Coverr để lấy các đoạn nấu ăn làm nền truyện audio."""
        k, what = self.b.kitchen, q.get("action")
        try:
            if what == "connect":
                k.connect(str(q.get("key") or "")[:300])
            elif what == "fill" and k.connected:
                k.fill(max(nen_nau_an.FIRST, k.have + nen_nau_an.GROW))
            elif what == "disconnect":
                k.disconnect()
            else:
                raise Bad("Thao tác không đúng.")
        except nen_nau_an.KitchenError as e:
            raise Bad(str(e)[:1].upper() + str(e)[1:], 409)

    def on_find(self, q: dict):
        """Tìm video nền theo tiêu đề trong các kho miễn phí, thêm video đã chọn vào kho của chủ máy."""
        f, what = self.b.finder, q.get("action")
        try:
            if what == "search":
                f.search(str(q.get("title") or ""), bool(q.get("more")), str(q.get("kind") or ""))
            elif what == "add":
                f.add(str(q.get("id") or ""))
            elif what == "connect":
                f.connect(str(q.get("key") or "")[:200])
            elif what == "disconnect":
                f.disconnect()
            else:
                raise Bad("Thao tác không đúng.")
        except nen_nau_an.KitchenError as e:
            raise Bad(str(e)[:1].upper() + str(e)[1:] + ".", 409)

    def on_own(self, q: dict):
        """Tải video nền từ link, xoá một video nền, đổi tên kênh, logo của khung viền hoặc câu chào mở đầu."""
        what, assets = q.get("action"), self.vb.ASSETS
        if what == "link":
            try:
                self.b.own.add_link(str(q.get("url") or "")[:2000])
            except nen_nau_an.KitchenError as e:
                raise Bad(str(e)[:1].upper() + str(e)[1:] + ".", 409)
            return
        if what == "retry":
            try:
                self.b.own.retry(str(q.get("id") or ""))
            except nen_nau_an.KitchenError as e:
                raise Bad(str(e)[:1].upper() + str(e)[1:] + ".", 409)
            return
        if what == "greeting":
            loi_chao.save(assets, bool(q.get("on")), q.get("text") if isinstance(q.get("text"), str) else None)
            return
        if what == "name":
            khung_vien.save_name(assets, q.get("name"))
            return
        if what == "logo":
            try:
                khung_vien.save_logo(assets, base64.b64decode(str(q.get("data") or "")))
            except ValueError as e:
                raise Bad(f"Logo này chưa dùng được: {e}.")
            return
        if what == "drop_logo":
            khung_vien.drop_logo(assets)
            return
        if what != "delete":
            raise Bad("Thao tác không đúng.")
        job = self.b.current
        if job and job["script"].get("audio") and job["opts"].get("nen") == "cua_toi":
            raise Bad("Máy đang làm một truyện dùng video nền của bạn, xong truyện đó rồi hãy xoá nhé.", 409)
        try:
            ids = q.get("ids") if isinstance(q.get("ids"), list) else [q.get("id")]
            for i in ids[:500]:
                try:
                    self.b.own.delete(str(i or ""))
                except nen_nau_an.KitchenError:   # đã xoá từ trước: xoá nhiều video thì cứ xoá tiếp
                    if len(ids) == 1:
                        raise
        except nen_nau_an.KitchenError as e:
            raise Bad(str(e)[:1].upper() + str(e)[1:], 409)

    def on_reader(self, q: dict):
        """Khoá dịch vụ đọc lời video YouTube (Supadata)."""
        if q.get("action") == "disconnect":
            self.b.reader.disconnect()
        elif q.get("action") == "connect":
            try:
                self.b.reader.connect(str(q.get("key") or "")[:400])
            except doi_thu.SourceError as e:
                raise Bad(str(e)[:1].upper() + str(e)[1:], 409)
            self.b.resume_waiting()
        else:
            raise Bad("Thao tác không đúng.")

    def on_gemini(self, q: dict):
        """Khoá Gemini và chọn AI viết chính."""
        g, what = self.b.gemini, q.get("action")
        try:
            if what == "connect":
                g.connect(str(q.get("key") or "")[:400])
            elif what == "disconnect":
                g.disconnect()
            elif what == "chon":
                g.chon(str(q.get("ai")))
            else:
                raise Bad("Thao tác không đúng.")
        except gemini.GeminiError as e:
            raise Bad(str(e)[:1].upper() + str(e)[1:] + ".", 409)

    def on_tiktok(self, q: dict):
        """Kết nối TikTok qua Buffer, chọn cách đăng, đăng hoặc bỏ hẹn một video."""
        t, what = self.b.tiktok_ban if q.get("kenh") == "ban" else self.b.tiktok, q.get("action")
        try:
            if what == "connect":
                t.connect(str(q.get("key") or "")[:600], str(q.get("channel") or "")[:100])
            elif what == "opts":
                t.set_opts(q.get("auto"), q.get("times"), q.get("ai"))
            elif what == "disconnect":
                t.disconnect()
            elif what == "post":
                self.b.post_tiktok(str(q.get("id")), str(q.get("when") or ""))
            elif what == "cancel":
                vid = str(q.get("id"))
                (self.b.tiktok_ban if vid in self.b.tiktok_ban.posts else self.b.tiktok).cancel(vid)
            else:
                raise Bad("Thao tác không đúng.")
        except tiktok_post.TikTokError as e:
            raise Bad(str(e)[:1].upper() + str(e)[1:], 409)

    def on_facebook(self, q: dict):
        """Kết nối Trang Facebook, chọn Trang, đăng một video."""
        f, what = self.b.facebook, q.get("action")
        try:
            if what == "client":
                f.set_client(str(q.get("id") or "")[:200], str(q.get("secret") or "")[:200])
            elif what == "finish":
                f.finish(str(q.get("token") or "")[:4000])
            elif what == "page":
                f.choose(str(q.get("id")))
            elif what == "disconnect":
                f.disconnect()
            elif what == "post":
                self.b.post_facebook(str(q.get("id")), str(q.get("when") or "now"))
            else:
                raise Bad("Thao tác không đúng.")
        except facebook_post.FacebookError as e:
            raise Bad(str(e), 409)

    def on_story(self, q: dict):
        """Mục Truyện: lập truyện, sửa phần ghi nhớ, viết tập kế tiếp, quên tập mới nhất, xoá truyện."""
        b, what, sid = self.b, q.get("action"), str(q.get("id"))
        text = lambda k, n=stories.FIELD_MAX: str(q.get(k) or "").strip()[:n]  # noqa: E731
        if what == "create":
            plot, past, ep = text("plot"), text("past", stories.PAST_MAX), text("ep", 3)
            if not plot and not past:
                raise Bad("Bạn ghi cốt truyện hoặc kể lại tập đã làm nhé.")
            if past and not (ep.isdecimal() and int(ep)):
                raise Bad("Bạn ghi đã làm tới tập mấy nhé.")
            with b.cv:
                st = stories.new(text("name", stories.NAME_MAX) or " ".join((plot or past).split()[:6]), {**b.opts, "label": ""}, plot)
                if past:
                    stories.add_episode(st, int(ep), text=past)
                b.stories[st["id"]] = st
                b.save_stories()
            self.learn(st["id"])
            return
        if what == "video":
            sid = b.story_from_video(str(q.get("vid")))
            if not sid:
                raise Bad("Video này làm trước khi có mục Truyện nên không còn lưu lời kể. Bạn bấm \"Truyện mới\" rồi kể lại giúp nhé.")
            with b.cv:
                b.stories[sid]["updated"] = time.time()  # đưa lên đầu danh sách
                b.save_stories()
            self.learn(sid)
            return
        with b.cv:
            st = b.stories.get(sid)
            if st is None:
                raise Bad("Truyện này không còn nữa.", 409)
            if what in ("save", "write") and isinstance(q.get("memory"), dict):
                for k in stories.FIELDS:
                    if isinstance(q["memory"].get(k), str):
                        st[k] = q["memory"][k].strip()[:stories.FIELD_MAX]
                b.save_stories()
            if what == "save":
                return
            if what == "opts":
                st["opts"] = {**self.clean_opts(q.get("opts"), st["opts"]), "series": True}
                b.save_stories()
                return
            if what in ("write", "redo") and b.story_busy(sid):
                raise Bad("Truyện này đang có một tập ở mục Kịch bản hoặc đang làm video.", 409)
            if what == "write":
                if isinstance(q.get("opts"), dict):
                    st["opts"] = {**self.clean_opts(q["opts"], st["opts"]), "series": True}
                    b.save_stories()
                b.write_episode(sid, bool(q.get("last")), text("want", 2000), self.clean_plan(q.get("plan"), st["opts"]))
            elif what == "redo" and st["episodes"] and "before" in st["episodes"][-1]:
                stories.drop_last(st)
                b.save_stories()
                b.drop_next(sid)
            elif what == "delete":  # video đã làm và nhân vật đã vẽ vẫn giữ nguyên
                b.drop_next(sid)
                del b.stories[sid]
                b.save_stories()
            else:
                raise Bad("Thao tác không đúng.")

    def learn(self, sid: str):
        threading.Thread(target=self.b.learn, args=(sid,), daemon=True).start()

    def on_library(self, q: dict):
        """Thêm hoặc xoá nhân vật, ảnh nền của người dùng. Chạy ngầm, trang tự thấy khi xong."""
        what, name = q.get("action"), " ".join(str(q.get("name") or "").split())
        if what == "dismiss":
            self.lib = [x for x in self.lib if x["id"] != q.get("id") or not x["error"]]
            return
        if sum(not x["error"] for x in self.lib) >= 5:
            raise Bad("Đang có nhiều việc chờ, bạn thử lại sau nhé.", 409)
        if what == "char":
            name = name[:24]
            age = str(q.get("age") or "").strip()
            if not name:
                raise Bad("Bạn nhập tên nhân vật nhé.")
            if name.lower() in [m["name"].strip().lower() for m in self.b.chars().values()]:
                raise Bad(f"Đã có nhân vật tên {name}, bạn đặt tên khác nhé.")
            task = {"task": "char", "name": name, "gender": "female" if q.get("gender") == "female" else "male",
                    "age": age if age.isdecimal() and len(age) < 4 else "", "desc": str(q.get("desc") or "").strip()[:600]}
        elif what == "bg":
            name = name[:60]
            if not name or not q.get("data"):
                raise Bad("Bạn chọn ảnh và đặt tên nơi chốn nhé.")
            task = {"task": "bg", "name": name, "data": str(q["data"])}
        elif what in ("del_char", "del_bg"):
            kind, cid = what[4:], str(q.get("id"))
            if cid not in (self.b.chars() if kind == "char" else dict(self.own_bgs())):
                raise Bad("Mục này không còn nữa.", 409)
            if self.b.running():
                raise Bad("Đang làm video, bạn chờ xong rồi xoá nhé.", 409)
            res = self.b.run_task({"task": "delete", "kind": kind, "id": cid})
            if not res.get("ok"):
                raise Bad("Chưa xoá được, bạn thử lại nhé.")
            return
        else:
            raise Bad("Thao tác không đúng.")
        item = {"id": secrets.token_hex(4), "kind": what, "name": name, "error": ""}
        self.lib = [*self.lib, item]
        threading.Thread(target=self.run_library, args=(task, item), daemon=True).start()

    def run_library(self, task: dict, item: dict):
        with self.lib_lock:
            try:
                res = self.b.run_task(task)
            except Exception as e:
                res = {"ok": False, "error": type(e).__name__}
        if res.get("ok"):
            self.lib = [x for x in self.lib if x is not item]
        else:
            print("Lỗi thêm vào kho:", res.get("error"), flush=True)
            item["error"] = str(res.get("error") or "không rõ lý do")[:200]
        if not self.watching():
            what = "nhân vật" if item["kind"] == "char" else "ảnh nền"
            self.b.say(f"Chưa thêm được {what} {item['name']}: {item['error']}" if item["error"] else
                       f"Đã thêm {what} {item['name']}.")

    def image(self, kind: str, cid: str) -> bytes:
        """Ảnh nhỏ của nhân vật hoặc nền, làm một lần rồi giữ lại."""
        folder = self.vb.ASSETS / ("ai_chars" if kind == "char" else "bg_tp")
        names = [f"{cid}/stand.png", f"{cid}/stand.raw.png"] if kind == "char" else [f"{cid}.png"]
        src = next((folder / x for x in names if (folder / x).exists()), None)
        if not src:
            raise Bad("Không có ảnh", 404)
        out = self.vb.DATA / "thumbs" / f"{cid}.png"
        if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
            from PIL import Image

            im = Image.open(src).convert("RGBA")
            im.thumbnail((300, 300))
            buf = io.BytesIO()
            im.save(buf, "PNG")
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix(f".{threading.get_ident()}")
            tmp.write_bytes(buf.getvalue())
            tmp.replace(out)
        return out.read_bytes()

    # --- máy chủ và nút mở app --------------------------------------------

    def help(self) -> str:
        return f"Giao diện web chưa sẵn sàng: {self.error}. Trong lúc chờ bạn vẫn nhắn ý tưởng ở đây được."

    def button(self) -> dict:
        return {"inline_keyboard": [[{"text": "Mở app", "web_app": {"url": self.url + "/"}}]]}

    def open_buttons(self) -> dict:
        """Nút của tin /app: thêm đường thứ hai để dùng khi mạng điện thoại không vào được đường thứ nhất."""
        rows = self.button()["inline_keyboard"]
        if self.tunnel and self.tunnel != self.url:
            rows.append([{"text": "Mở app (đường dự phòng)", "web_app": {"url": self.tunnel + "/"}}])
        return {"inline_keyboard": rows}

    def send_button(self):
        """Gửi nút mở app xuống cuối chat (lệnh /app, hoặc khi địa chỉ đổi), xoá tin có nút cũ."""
        b, url = self.b, self.url
        if not url:
            b.say(self.help())
            return
        spare = self.tunnel and self.tunnel != url
        shown = (url, self.tunnel)
        r = b.say("Bấm nút dưới đây để mở app." + (" Nếu nút đầu không mở được thì bấm nút dự phòng." if spare else ""),
                  reply_markup=self.open_buttons(), disable_notification=True)
        if not r.get("ok"):
            return
        if b.app_msg:
            self.vb.tg_call(b.token, "deleteMessage", chat_id=b.chat, message_id=b.app_msg)
        with b.cv:
            b.app_msg, b.app_url = (r.get("result") or {}).get("message_id"), url
            b.save()
        self.shown = shown

    def start(self):
        try:
            self.serve()
        except OSError as e:  # không có giao diện thì bot vẫn chạy
            self.error = f"không bật được máy chủ web ({type(e).__name__})"
            print("Giao diện web:", self.error, flush=True)
            return
        if not os.environ.get("TUNNEL_SERVICE"):  # bộ cài cũ chưa có dịch vụ đường hầm riêng: tự chạy lấy
            threading.Thread(target=vps_tunnel.Tunnel(self.vb.DATA, self.b.token).loop, daemon=True).start()
        threading.Thread(target=self.watch, daemon=True).start()

    def serve(self) -> int:
        web = self
        srv = ThreadingHTTPServer(("127.0.0.1", vps_tunnel.PORT), type("H", (Handler,), {"web": web}))
        srv.daemon_threads = True
        self.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        threading.Thread(target=self.load_sdk, daemon=True).start()
        return self.port

    def load_sdk(self):
        """Thư viện của Telegram, tải về rồi phát lại từ đây: mạng ở Việt Nam có nơi chặn telegram.org.
        Thiếu nó thì trang vẫn chạy, chỉ kém vài tiện ích."""
        for wait in (0, 10, 60, 600):
            time.sleep(wait)
            try:
                r = requests.get(SDK_URL, timeout=20)
                r.raise_for_status()
                self.sdk = r.content
                return
            except requests.RequestException as e:
                print("Chưa tải được thư viện Telegram:", type(e).__name__, flush=True)

    def health(self) -> str:
        return vps_tunnel.health_id(self.b.token)

    def watch(self):
        """Theo dõi địa chỉ do vps_tunnel.py ghi ra; có địa chỉ mới thì gắn vào nút."""
        while True:
            st = self.vb.read_json(self.vb.DATA / vps_tunnel.STATE, {})
            self.tunnel = st.get("url", "")
            url = st.get("direct") or self.tunnel
            self.error = st.get("error") or "đang kết nối, chờ khoảng một phút"
            if not url:
                self.url = ""
            elif url != self.url:
                try:
                    self.publish(url)
                except Exception as e:  # không để luồng này chết, nếu không nút sẽ kẹt ở địa chỉ cũ
                    print("Lỗi gắn nút:", type(e).__name__, flush=True)
            elif self.tunnel and self.shown != (url, self.tunnel) and self.b.app_msg:
                self.shown = (url, self.tunnel)  # đường hầm đổi địa chỉ: sửa nút dự phòng ngay trên tin cũ
                self.vb.tg_call(self.b.token, "editMessageReplyMarkup", chat_id=self.b.chat, message_id=self.b.app_msg,
                                reply_markup=self.open_buttons())
            time.sleep(3 if self.url == url else 20)

    def publish(self, url: str):
        """Gắn địa chỉ mới vào nút cạnh ô nhập chữ. Điện thoại có khi còn nhớ địa chỉ cũ của nút đó, nên gửi kèm một tin
        nhắn có nút (thay cho tin cũ), nút trong tin nhắn luôn đúng."""
        b = self.b
        r = self.vb.tg_call(b.token, "setChatMenuButton", chat_id=b.chat,
                            menu_button={"type": "web_app", "text": "Mở app", "web_app": {"url": url + "/"}})
        if not r.get("ok"):
            self.error = "Telegram chưa nhận nút Mở app, máy đang tự thử lại"
            print("Không gắn được nút Mở app:", r.get("description"), flush=True)
            return
        self.url = url
        print("Giao diện web đã sẵn sàng", flush=True)
        if url != b.app_url:
            self.send_button()


class Handler(BaseHTTPRequestHandler):
    web: Web
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *a):
        pass  # địa chỉ có chứa chữ ký, không ghi log

    def reply(self, code: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8", **headers):
        self.send_response(code)
        head = {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                **{k.replace("_", "-"): v for k, v in headers.items()}}
        for k, v in head.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, data, code: int = 200):
        body, head = json.dumps(data, ensure_ascii=False).encode(), {}
        if len(body) > 2000 and "gzip" in (self.headers.get("Accept-Encoding") or ""):  # kịch bản dài: gửi qua mạng điện thoại nhanh hơn
            body, head = gzip.compress(body, 1), {"Content_Encoding": "gzip"}
        self.reply(code, body, "application/json; charset=utf-8", **head)

    def do_GET(self):
        u = urlsplit(self.path)
        try:
            if u.path.startswith("/may/"):
                self.web.b.helper.handle(self, "GET")
            elif u.path == "/":
                self.reply(200, (HERE / "vps_web.html").read_bytes(), "text/html; charset=utf-8",
                           Content_Security_Policy="default-src 'none'; script-src 'self' 'unsafe-inline'; "
                           "style-src 'unsafe-inline'; img-src 'self' blob: https://cdn.pixabay.com https://*.coverr.co; "
                           "media-src 'self' https://cdn.pixabay.com https://*.coverr.co; connect-src 'self'; "
                           "base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org")
            elif u.path == "/tg.js":
                self.reply(200, self.web.sdk, "text/javascript; charset=utf-8")
            elif u.path == "/health":
                self.reply(200, self.web.health().encode())
            elif u.path.startswith("/media/"):
                self.media(u.path, parse_qs(u.query))
            else:
                self.reply(404)
        except Bad as e:
            self.reply(e.code, str(e).encode())
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    do_HEAD = do_GET

    def media(self, path: str, q: dict):
        if not self.web.valid(path, q.get("k", [""])[0]):
            raise Bad("Link đã hết hạn, bạn mở lại app nhé.", 403)
        m = re.fullmatch(r"/media/(char|bg|video|cover|nen|khung|giong|bhanh|bhnghe|spanh)/(\w{1,40})", path)
        if not m:
            raise Bad("Không có file này", 404)
        if m[1] == "cover":
            try:
                self.reply(200, (self.web.vb.VIDEOS / f"{m[2]}.jpg").read_bytes(), "image/jpeg", Cache_Control="private, max-age=3600")
            except FileNotFoundError:
                raise Bad("Không có ảnh bìa", 404)
            return
        if m[1] == "bhanh":
            try:
                self.reply(200, self.web.b.ban_hang.anh_file(m[2]).read_bytes(), "image/png", Cache_Control="private, max-age=3600")
            except (OSError, ValueError):
                raise Bad("Không có ảnh", 404)
            return
        if m[1] == "spanh":
            try:
                self.reply(200, self.web.b.creatok.anh_nho(m[2]), "image/jpeg", Cache_Control="private, max-age=86400")
            except (OSError, ValueError):
                raise Bad("Không có ảnh", 404)
            return
        if m[1] in ("giong", "bhnghe"):
            f = SAMPLES / f"{m[2]}.mp3" if m[1] == "giong" else self.web.b.ban_hang.nha / m[2] / "nghe.mp3"
            try:
                fh = open(f, "rb")
            except OSError:
                raise Bad("Không có giọng mẫu này", 404)
            with fh:
                self.send_file(fh, os.fstat(fh.fileno()).st_size, f, False, "audio/mpeg")
            return
        if m[1] == "khung":
            try:
                self.reply(200, self.web.b.own.border().read_bytes(), "image/jpeg", Cache_Control="private, max-age=3600")
            except (OSError, subprocess.SubprocessError) as e:
                print("Không vẽ được ảnh khung viền:", type(e).__name__, str(getattr(e, "stderr", ""))[-300:], flush=True)
                raise Bad("Chưa vẽ được ảnh xem trước", 404)
            return
        if m[1] == "nen":
            try:
                self.reply(200, (self.web.b.own.raw / f"{m[2]}.jpg").read_bytes(), "image/jpeg", Cache_Control="private, max-age=3600")
            except FileNotFoundError:
                raise Bad("Không có ảnh", 404)
            return
        if m[1] != "video":
            self.reply(200, self.web.image(m[1], m[2]), "image/png", Cache_Control="private, max-age=3600")
            return
        f = self.web.vb.VIDEOS / f"{m[2]}.mp4"
        try:
            fh = open(f, "rb")
        except OSError:
            raise Bad("Video này đã bị xoá", 404)
        with fh:
            self.send_file(fh, os.fstat(fh.fileno()).st_size, f, "dl" in q)

    def send_file(self, fh, size: int, f: Path, download: bool, kind: str = "video/mp4"):
        """Có hỗ trợ Range: iPhone chỉ phát video khi máy chủ trả được từng đoạn."""
        a, b, code = 0, size - 1, 200
        r = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if r and (r[1] or r[2]):
            a = int(r[1]) if r[1] else max(0, size - int(r[2]))
            b = min(int(r[2]), size - 1) if r[1] and r[2] else size - 1
            if a > b:
                self.reply(416, Content_Range=f"bytes */{size}")
                return
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(b - a + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, max-age=3600")
        if code == 206:
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        if download:
            title = self.web.vb.read_json(f.with_suffix(".json"), {}).get("title") or "video"
            name = quote(re.sub(r"[^\w \-]", "", title).strip()[:80] or "video")
            self.send_header("Content-Disposition", f"attachment; filename=\"video.mp4\"; filename*=UTF-8''{name}.mp4")
            self.send_header("Access-Control-Allow-Origin", "https://web.telegram.org")
        self.end_headers()
        if self.command == "HEAD":
            return
        fh.seek(a)
        left = b - a + 1
        while left > 0:
            part = fh.read(min(CHUNK, left))
            if not part:
                self.close_connection = True
                break
            self.wfile.write(part)
            left -= len(part)

    def upload(self, q: dict):
        """Một mẩu của video nền: nội dung là byte của file, thông tin nằm trong địa chỉ."""
        w, size = self.web, int(self.headers.get("Content-Length") or -1)
        self.close_connection = True  # chưa đọc nội dung mà báo lỗi thì không dùng tiếp kết nối này được
        if not w.valid("session", self.headers.get("X-Session") or ""):
            raise Bad("Hết phiên", 401)
        if not 0 <= size <= video_nen.CHUNK:
            raise Bad("Nội dung quá dài.", 413)
        data = self.rfile.read(size)
        if len(data) != size:
            return
        self.close_connection = False
        w.seen = time.time()
        get = lambda k: q.get(k, [""])[0]  # noqa: E731
        try:
            if get("ban"):   # video đối thủ của mục Bán hàng
                self.json(w.b.ban_hang.nhan_video(get("ban"), int(get("size")), int(get("at")), data))
            else:
                self.json(w.b.own.receive(get("id"), get("name"), int(get("size")), int(get("at")), data))
        except (nen_nau_an.KitchenError, ban_hang.LoiBanHang) as e:
            raise Bad(str(e)[:1].upper() + str(e)[1:], 409)
        except ValueError:
            raise Bad("Yêu cầu không đúng.")

    def do_POST(self):
        w = self.web
        try:
            if self.path.startswith("/may/"):  # máy phụ, có mã bí mật riêng (may_phu.py)
                w.b.helper.handle(self, "POST")
                return
            u = urlsplit(self.path)
            if u.path == "/api/upload":
                self.upload(parse_qs(u.query))
                return
            size = int(self.headers.get("Content-Length") or -1)
            if not 0 <= size <= (5 * MAX_PHOTO if self.path == "/api/banhang" else MAX_PHOTO if self.path in ("/api/library", "/api/own") else MAX_BODY):
                self.close_connection = True
                raise Bad("Nội dung quá dài.", 413)
            try:
                q = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                q = None
            if not isinstance(q, dict):
                raise Bad("Yêu cầu không đúng.")
            if self.path == "/api/login":
                if not check_init_data(str(q.get("init") or ""), w.b.token, w.b.chat):
                    raise Bad("Giao diện này chỉ mở được từ nút \"Mở app\" trong bot Telegram của chủ máy.", 403)
                self.json({"token": w.sign("session")})
                return
            if not w.valid("session", self.headers.get("X-Session") or ""):
                raise Bad("Hết phiên", 401)
            w.seen = time.time()
            if self.path in ("/api/new", "/api/draft", "/api/job", "/api/video", "/api/story", "/api/library", "/api/youtube",
                             "/api/facebook", "/api/tiktok", "/api/kitchen", "/api/own", "/api/find", "/api/reader", "/api/banhang", "/api/creatok", "/api/lich", "/api/gemini"):
                w.act(self.path, q)
            elif self.path != "/api/state":
                raise Bad("Không có", 404)
            st = w.state()
            v = hashlib.md5(json.dumps(st, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            self.json({"v": v} if q.get("v") == v else {"v": v, **st})
        except Bad as e:
            self.json({"error": str(e)}, e.code)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            print("Lỗi giao diện web:", type(e).__name__, str(e)[:200], flush=True)
            self.json({"error": "Máy gặp lỗi, bạn thử lại nhé."}, 500)
