"""Chạy tạo video ngay trên máy GitHub Actions (hoặc bất kỳ máy Linux nào), không cần Modal.

Dùng khi Modal hết hạn mức. Workflow "Tạo video (chạy tạm)" gọi file này.
- Key lấy từ biến môi trường (repo secrets); ô nào trống thì thử đọc key đã lưu trên Modal.
- Nhân vật, nền, tranh đã vẽ được giữ trong thư mục ASSETS (workflow lưu lại bằng cache) để lần sau dùng lại.
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

import app
import giong_that
import tien_do
from kho import FileDict

ASSETS = os.environ.get("ASSETS", str(Path("assets").resolve()))
Path(ASSETS).mkdir(parents=True, exist_ok=True)


def modal_dict(name):
    """Đọc Dict trên Modal (nếu Modal còn cho đọc); lỗi thì trả {}."""
    if not os.environ.get("MODAL_TOKEN_ID"):
        return {}
    try:
        import concurrent.futures as cf
        import modal
        d = modal.Dict.from_name(name)
        ex = cf.ThreadPoolExecutor(1)
        r = ex.submit(lambda: {k: v for k, v in d.items()}).result(timeout=60)
        ex.shutdown(wait=False)
        return r
    except Exception as e:
        print(f"Không đọc được {name} trên Modal: {str(e)[:150]}")
        return {}


def pull_volume(dirs=("ai_chars", "bg_tp", "shots", "music", "voices")):
    """Lần đầu: chép ảnh nhân vật/nền/tranh đã lưu trên Modal Volume về máy này (nếu Modal còn cho đọc)."""
    if not os.environ.get("MODAL_TOKEN_ID") or Path(ASSETS, ".pulled").exists():
        return
    try:
        import modal
        from modal.volume import FileEntryType
        vol = modal.Volume.from_name("story-2d-assets")
        n = 0
        for d in dirs:
            try:
                entries = vol.listdir(d, recursive=True)
            except Exception:
                continue
            for e in entries:
                if e.type != FileEntryType.FILE:
                    continue
                out = Path(ASSETS, e.path)
                if out.exists():
                    continue
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(b"".join(vol.read_file(e.path)))
                n += 1
        Path(ASSETS, ".pulled").write_text(str(n))
        print(f"Đã chép {n} file từ kho Modal")
    except Exception as e:
        print(f"Không chép được kho Modal: {str(e)[:150]}")


def use_store():
    """Trỏ app.py vào kho trong ASSETS, không chép từ Modal."""
    app.ASSETS_DIR = ASSETS
    app.chars_store = FileDict(Path(ASSETS, "_chars.pkl"))
    app.shots_store = FileDict(Path(ASSETS, "_shots.pkl"))


def setup():
    pull_volume()
    chars = FileDict(Path(ASSETS, "_chars.pkl"))
    shots = FileDict(Path(ASSETS, "_shots.pkl"))
    if not chars:
        for k, v in modal_dict("story-2d-chars").items():
            dict.__setitem__(chars, k, v)
        chars.save()
    if not shots:
        for k, v in modal_dict("story-2d-shots").items():
            dict.__setitem__(shots, k, v)
        shots.save()
    app.ASSETS_DIR = ASSETS
    app.chars_store = chars
    app.shots_store = shots
    app.assets_volume = type("V", (), {"reload": lambda s: None, "commit": lambda s: None})()
    print(f"Kho: {len(chars)} nhân vật, {len(shots)} tranh/nền đã lưu")


def build_job() -> dict:
    env = os.environ.get
    saved = modal_dict("story-2d-keys").get("main", {}) if not (env("LLM_API_KEY") and env("TOPAPI_KEY")) else {}
    pick = lambda e, f, d="": (env(e) or "").strip() or saved.get(f) or d  # noqa: E731
    voice = (env("VOICE") or "").strip().lower()
    giong = (env("GIONG") or "").strip().lower()
    script = Path(env("SCRIPT_FILE")).read_text(encoding="utf-8") if env("SCRIPT_FILE") else ""  # đã duyệt sẵn
    return {
        "topic": (script or env("IDEA") or "").strip(), "quiet_start": env("QUIET_START") == "1",
        "setting": "van_phong",
        "voice": "vi-VN-NamMinhNeural" if voice in ("nam", "male", "vi-vn-namminhneural") else "vi-VN-HoaiMyNeural",
        "api_key": pick("LLM_API_KEY", "api_key"),
        "base_url": pick("LLM_BASE_URL", "base_url", app.KEY_DEFAULTS["base_url"]),
        "model": pick("LLM_MODEL", "model", app.KEY_DEFAULTS["model"]),
        "telegram_bot_token": pick("TELEGRAM_BOT_TOKEN", "telegram_bot_token"),
        "telegram_chat_id": pick("TELEGRAM_CHAT_ID", "telegram_chat_id"),
        "topapi_key": pick("TOPAPI_KEY", "topapi_key"),
        "tp_service": "auto", "char_ids": [c for c in (env("CHAR_IDS") or "").split(",") if c], "auto_chars": True, "video_style": "story",
        "tts_voice": giong if giong in giong_that.VOICES else "",
        "tts_provider": "zero" if giong in giong_that.VOICES else "edge" if giong in ("", "edge", "mien phi", "miễn phí") else "topapi",
        "tp_tts_service": "voice" if giong in ("that2", "v2") else "chatgpt-tts",
        "tp_voice": "" if giong in ("", "that", "that2", "v2", "mau") else giong,
        "bg_mode": "topapi", "nen": env("NEN") or "", "phu_de": env("PHU_DE") or "", "chao": env("CHAO") or "", "music": "off" if env("MUSIC") == "off" else "on", "music_pick": env("MUSIC_PICK") or "",
        "label": env("LABEL") or "", "label_pos": env("LABEL_POS") or "tl",
        "img_api_key": "", "img_style": "cartoon",
    }


def keep_copy():
    """VIDEO_OUT: giữ lại một bản video trên máy (giao diện web của VPS dùng), kể cả khi gửi Telegram lỗi."""
    out = os.environ.get("VIDEO_OUT")
    if not out:
        return
    send, saved = app.tg_send_video, []

    def save(path) -> bool:
        try:
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, out + ".part")
            os.replace(out + ".part", out)
            saved.append(path)
            return True
        except OSError as e:
            print("Không lưu được video trên máy:", e)
            Path(out + ".part").unlink(missing_ok=True)
            return False

    def wrapped(token, chat_id, path, caption, **kw):
        if not saved:  # truyện audio đã giữ bản đầy đủ, ở đây chỉ gửi đoạn xem thử
            save(path)
        return send(token, chat_id, path, caption, **kw)
    app.save_copy = save
    app.tg_send_video = wrapped


def remote_out():
    """MAY_OUT: đang chạy trên máy phụ (may_windows.py). Máy phụ không nói chuyện với Telegram: tin nhắn in ra log, video để
    vào thư mục MAY_OUT, may_windows.py chuyển về VPS và VPS gửi vào chat."""
    out = os.environ.get("MAY_OUT")
    if not out:
        return

    def video(token, chat_id, path, caption, size=(app.W, app.H)):
        kept = Path(os.environ["VIDEO_OUT"])
        same = kept.exists() and kept.stat().st_size == os.path.getsize(path)  # bản giữ lại chính là bản gửi vào chat
        if not same:
            shutil.copyfile(path, Path(out, "tg.mp4"))
        Path(out, "tg.json").write_text(json.dumps({"caption": caption, "size": list(size), "same": same}), encoding="utf-8")
    app.tg_send_message = lambda t, c, m: print("TINNHAN " + json.dumps(m, ensure_ascii=False), flush=True)
    app.tg_send_video = video


def add_preview():
    """PREVIEW=yes: in ảnh ghép vài khung của video vào log (để kiểm tra từ xa)."""
    if (os.environ.get("PREVIEW") or "").lower() not in ("yes", "1", "true"):
        return
    import base64
    import subprocess
    send = app.tg_send_video

    def wrapped(token, chat_id, path, caption, **kw):
        try:
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                        "csv=p=0", path], capture_output=True, text=True).stdout or 0)
            n = 12
            ims = []
            for i in range(n):
                out = f"/tmp/pv_{i}.jpg"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * (i + 0.5) / n:.2f}", "-i", path,
                                "-frames:v", "1", "-vf", "scale=240:-1", out], check=False)
                if os.path.exists(out):
                    ims.append(app.Image.open(out).convert("RGB"))
            if ims:
                w, h = ims[0].size
                sheet = app.Image.new("RGB", (w * 6, h * ((len(ims) + 5) // 6)), (0, 0, 0))
                for i, im in enumerate(ims):
                    sheet.paste(im, ((i % 6) * w, (i // 6) * h))
                sheet.save("/tmp/pv.jpg", quality=70)
                print("IMG_BEGIN")
                print(base64.b64encode(open("/tmp/pv.jpg", "rb").read()).decode())
                print("IMG_END")
            pairs = []  # khung hành động mới vẽ: ảnh gốc cạnh ảnh _b
            for f in sorted(Path(ASSETS, app.AI_CHAR_DIR).glob("*/*_b.png")):
                if time.time() - f.stat().st_mtime < 3600:
                    base = f.with_name(f.name.replace("_b.png", ".png"))
                    if base.exists():
                        pairs += [base, f]
            if pairs:
                tiles = []
                for f in pairs[:24]:
                    im = app.Image.open(f).convert("RGBA")
                    k = 300 / im.height
                    im = im.resize((max(1, int(im.width * k)), 300))
                    tile = app.Image.new("RGB", (220, 310), (236, 228, 214))
                    tile.paste(im, ((220 - im.width) // 2, 5), im)
                    tiles.append(tile)
                sheet = app.Image.new("RGB", (220 * 6, 310 * ((len(tiles) + 5) // 6)), (0, 0, 0))
                for i, im in enumerate(tiles):
                    sheet.paste(im, ((i % 6) * 220, (i // 6) * 310))
                sheet.save("/tmp/pv2.jpg", quality=70)
                print("IMG_BEGIN")
                print(base64.b64encode(open("/tmp/pv2.jpg", "rb").read()).decode())
                print("IMG_END")
        except Exception as e:
            print("preview lỗi:", e)
        return send(token, chat_id, path, caption, **kw)
    app.tg_send_video = wrapped


SAMPLE_TEXT = ("Tám giờ năm mươi tám phút sáng. Bạn quẹt thẻ bước vào văn phòng, tim vẫn đập thình thịch. "
               "Sếp nhắn: hệ thống lỗi rồi, sửa gấp trước mười giờ!")


def send_voice_samples(job):
    """GIONG=mau: đọc cùng một đoạn bằng từng giọng TopAPI rồi gửi Telegram để chọn."""
    key, tok, chat = job["topapi_key"], job["telegram_bot_token"], job["telegram_chat_id"]
    app.tg_send_message(tok, chat, "Gửi bạn các giọng đọc mẫu của TopAPI. Thích giọng nào thì gõ tên giọng đó "
                                   "vào ô \"Kiểu giọng\" khi tạo video.")
    n = 0
    for service in ("chatgpt-tts", "voice"):
        vs = app.topapi_voices(service)
        for g in ("male", "female"):
            for vid in vs[g]:
                name = vs["names"].get(vid, vid)
                out = f"/tmp/mau_{service}_{n}.mp3"
                try:
                    app.tts_topapi(SAMPLE_TEXT, out, key, vid, service=service)
                    label = name.lower() if service == "chatgpt-tts" else f"v2 {name}"
                    gt = "nam" if g == "male" else "nữ"
                    app.tg_send_audio(tok, chat, out, f"Giọng {label} ({gt})",
                                      f"Giọng {label} ({gt}). Gõ: {vid if service == 'voice' else name.lower()}")
                    n += 1
                except Exception as e:
                    print("Lỗi giọng", service, name, str(e)[:200])
        if n:
            break  # đủ một bộ giọng là được
    print("Đã gửi", n, "giọng mẫu")
    return 0 if n else 1


def check_writer(job):
    """Thử AI viết thật: gợi ý ý tưởng rồi viết và sửa một kịch bản, in thời gian. Không vẽ ảnh, không gửi Telegram."""
    import story_task

    os.environ.update(LLM_API_KEY=job["api_key"], LLM_BASE_URL=job["base_url"], LLM_MODEL=job["model"])
    try:
        from openai import OpenAI

        print("Model cùng loại:", app.llm_models(OpenAI(api_key=job["api_key"], base_url=job["base_url"]), job["model"]))
        t0 = time.time()
        got = story_task.ideas({"topic": "công sở"})["ideas"]
        print(f"Gợi ý ý tưởng: OK {time.time() - t0:.0f}s")
        for x in got:
            print(f"- {x['title']} | {x['hook']} | {x['idea']}")
        t0 = time.time()
        r = story_task.write({"topic": f"{got[0]['title']}. {got[0]['hook']} {got[0]['idea']}", "series": {"past": []}})
        print(f"Viết kịch bản: OK {time.time() - t0:.0f}s, {len(r['script']['shots'])} câu, cần vẽ {r['new_images']} ảnh")
        shots = r["script"]["shots"]
        ins = [s_ for s_ in shots if s_.get("kind") != "scene"]
        print(f"Tranh riêng: {len(ins)}, lấy từ kho {sum(bool(s_.get('reuse')) for s_ in ins)}. Nơi chốn: "
              f"{len({s_['place'] for s_ in shots if s_.get('place')})}")
        t0 = time.time()
        r2 = story_task.edit({"script": r["script"], "request": "câu 2: Lời thử của câu hai.", "series": {"past": []}})
        old, new = r["script"]["shots"], r2["script"]["shots"]
        same = sum(a["text"] == b["text"] for a, b in zip(old, new))
        print(f"Sửa kịch bản: OK {time.time() - t0:.0f}s, giữ nguyên {same}/{len(old)} câu, còn {len(new)} câu")
        print("\n".join([r2["script"]["title"]] + [s_["text"] for s_ in new]))
        print("Nội dung đăng:", story_task.post({"script": r2["script"], "series": {"past": []}}))
        check_series(story_task, r2["script"], got[0])
        for x in got:
            p = story_task.post({"script": {"title": x["title"], "shots": [{"text": x["hook"]}, {"text": x["idea"]}]}})
            print(f"Dòng dán YouTube ({len(p['youtube'])} ký tự):", p["youtube"])
    except Exception as e:
        print("AI viết LỖI:", str(e)[:300])


def check_series(story_task, script: dict, idea: dict):
    """Thử truyện nhiều tập với AI viết thật: ghi nhớ tập 1, viết tập 2 rồi in ra để đọc xem có khớp không."""
    import stories

    st = stories.new(stories.base_name(script["title"]), {"chars": []}, topic=idea["idea"])
    for last in (False, True):
        e = stories.add_episode(st, len(st["episodes"]) + 1, script)
        asked = {k: st[k] for k in stories.FIELDS}
        t0 = time.time()
        stories.learn(st, e, asked, story_task.remember(
            {"name": st["name"], "topic": st["topic"], "memory": asked, "ep": e["ep"], "text": e["text"],
             "style": st["style"], "script_characters": e["characters"]}))
        print(f"Ghi nhớ tập {e['ep']}: OK {time.time() - t0:.0f}s\nTóm tắt: {e['recap']}")
        print("\n".join(f"[{k}]\n{st[k]}" for k in stories.FIELDS))
        t0 = time.time()
        r = story_task.write({"topic": "x", "series": stories.series(st, last)})
        script = r["script"]
        print(f"Viết tập {e['ep'] + 1}: OK {time.time() - t0:.0f}s, vẽ mới {r['new_images']} ảnh, nhân vật mới {r['new_chars']}")
        print("Nhân vật trong truyện:", st["characters"], "\nNhân vật tập này:", script["characters"])
        print(script["title"] + "\n" + stories.script_text(script))


def check_long(job, length: str):
    """Thử video dài: AI viết thật, giọng đọc thật, dựng thật. Không vẽ ảnh (thay bằng ảnh có sẵn trong kho), không gửi
    Telegram, làm trên bản sao của kho nên không lẫn ảnh giả vào kho thật. Thêm chữ v (vd "60v") thì chỉ viết rồi in kịch bản."""
    import io
    import json
    import random
    import resource
    import shutil

    import story_task

    os.environ.update(LLM_API_KEY=job["api_key"], LLM_BASE_URL=job["base_url"], LLM_MODEL=job["model"])
    only_write, length = length.endswith("v"), length.rstrip("v")
    t0 = time.time()
    r = story_task.write({"topic": os.environ.get("IDEA") or "nhân viên mới phát hiện công ty xoá sạch dấu vết một người",
                          "length": length, "series": None if only_write else {"past": []}})
    story = r["script"]
    print(f"Viết: {time.time() - t0:.0f}s, {len(story['shots'])} câu, {len(app.chapter_starts(story['shots']))} phần, "
          f"vẽ mới {r['new_images']} ảnh, {len({s.get('place') for s in story['shots'] if s.get('place')})} nơi chốn")
    for s in story["shots"]:
        print((f"== {s['chapter']}\n" if s.get('chapter') else "") + f"[{(s.get('kind') or 'insert')[0]}] {s['text']}")
    if only_write:
        return 0
    copy = shutil.copytree(ASSETS, "/tmp/kho_thu", dirs_exist_ok=True)
    app.ASSETS_DIR = copy
    app.chars_store, app.shots_store = FileDict(Path(copy, "_chars.pkl")), FileDict(Path(copy, "_shots.pkl"))
    pics = [p for d in ("shots", "bg_tp") for p in Path(copy, d).rglob("*.*") if p.suffix in (".png", ".jpg")]
    stands = list(Path(copy, app.AI_CHAR_DIR).glob("*/stand.png"))

    def fake(key, prompt, *a, **k):
        is_char = app.TP_CHAR_STYLE in prompt
        im = app.Image.open(random.choice(stands if is_char else pics)).convert("RGBA")
        out = app.Image.new("RGB", im.size, "white")
        out.paste(im, (0, 0), im)
        buf = io.BytesIO()
        out.save(buf, "PNG")
        return buf.getvalue()

    app.topapi_image = fake
    app.save_copy = lambda path: True  # thử thôi, không giữ bản đầy đủ
    t0 = time.time()
    print("Kết quả:", app.run_story_job({**job, "topic": json.dumps(story, ensure_ascii=False)}, [], "x", "auto", t0))
    print(f"Dựng: {time.time() - t0:.0f}s, RAM cao nhất: Python "
          f"{resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB, FFmpeg "
          f"{resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024} MB")
    return 0


SAMPLES = {"mau": """hôm đó là ngày thứ ba tôi đi làm ở siêu thị mini gần nhà ca đêm từ mười giờ tối tới sáu giờ sáng chị quản lý dặn đúng một câu
em bán gì cũng được nhưng mà ba giờ sáng có bà cụ vào mua hộp sữa thì em không được lấy tiền tôi tưởng chị đùa ai ngờ đúng ba giờ thật
cửa tự mở một bà cụ tóc bạc đi dép lê vào lấy đúng một hộp sữa rồi đặt lên quầy hai nghìn đồng tiền cũ tôi nhớ lời nên bảo bà cứ cầm về
bà nhìn tôi rất lâu rồi hỏi con có thấy thằng Tuấn đâu không tôi nói con mới làm con không biết hôm sau tôi hỏi chị quản lý thì chị im lặng
mãi mới nói Tuấn là con trai bà ngày xưa làm ca đêm ở đây có lần cướp vào nó giữ ngăn tiền không chịu đưa nên bị đâm trong ngăn tiền lúc đó
có đúng hai trăm nghìn từ đó đêm nào bà cũng ra mua sữa cho con vì hồi xưa ca đêm nó hay đói tối hôm sau tôi mua sẵn hộp sữa để trên quầy
ba giờ bà vào tôi nói anh Tuấn nhờ con gửi mẹ anh bảo mẹ về ngủ sớm bà cầm hộp sữa cười rồi khóc sáng ra chị quản lý mở camera cho tôi xem
trong hình tôi đứng nói chuyện một mình cửa không hề mở nhưng mà hộp sữa trên quầy thì biến mất thật""",
           "mau_gia_dinh": """ngày cưới mẹ chồng đưa cho tôi một cái phong bì bảo cứ cất đi đừng mở tôi mở ra thì thấy tờ giấy ghi nợ tám mươi triệu đứng tên chồng tôi
tôi giận lắm nhưng nghĩ mới cưới nên im suốt hai năm mẹ chồng bắt tôi ghi từng nghìn tiền chợ mua mớ rau cũng phải hỏi chị chồng thì được cho tiền sửa nhà
mua xe tôi hỏi sao mẹ thiên vị thế bà chỉ nói con dâu thì phải biết tính toán hôm con gái tôi ốm nằm viện tôi xin mẹ năm triệu bà bảo không có tôi bế con
về nhà ngoại quyết định ly hôn chồng tôi đi theo xin lỗi mà tôi không nghe ba hôm sau chị chồng tới khóc nói mẹ nằm viện rồi mẹ giấu bệnh cả năm nay
chị đưa tôi cuốn sổ tay của mẹ trong đó ghi từng đồng mẹ đi rửa bát thuê trả nợ cho chồng tôi trang cuối ghi còn hai triệu nữa là hết nợ rồi sang tên
căn nhà cho con dâu vì nó là đứa biết giữ tiền tôi chạy vào viện nắm tay mẹ mẹ hỏi câu đầu tiên là con bé hết sốt chưa tôi khóc không nói được gì""",
           "mau_hai": """anh Tèo công ty tôi nổi tiếng keo kiệt đi ăn chung lúc nào cũng quên ví sinh nhật sếp cả phòng góp mỗi người hai trăm anh ấy bảo để anh lo phần gói quà
hôm đó anh mang tới một cái hộp to đùng ai cũng tưởng anh đổi tính sếp mở ra bên trong là cái nồi cơm điện sếp tặng anh năm ngoái còn nguyên tấm thiệp
chúc Tèo ăn ngon cả phòng im phăng phắc rồi cười bò anh Tèo tỉnh bơ nói em giữ kỹ để sếp thấy em trân trọng quà của sếp thế nào sếp cũng cười rồi bảo
thế thì năm nay thưởng Tết của em anh cũng gói lại tấm thiệp này nhé từ hôm đó đi ăn anh Tèo tranh trả tiền nhưng trả xong lại xin hoá đơn về để
trừ vào tiền góp sinh nhật năm sau chị kế toán bảo cả đời chưa thấy ai lỗ mà vẫn vui như anh Tèo"""}


def check_rewrite(job, link: str):
    """Thử viết lại từ video có sẵn: link YouTube, hoặc tên một lời mẫu ở trên (mau rùng rợn, mau_gia_dinh, mau_hai). Thêm :b4 hoặc :2d để thử
    kiểu hình đó, :30 để thử truyện audio 30 phút. Chỉ in chữ, không vẽ ảnh, không gửi Telegram."""
    link, _, extra = link.partition(":") if link.split(":")[0] in SAMPLES else (link, "", "")
    from collections import Counter

    import doi_thu
    import story_task

    print(f"\n##### {link} {extra}")
    os.environ.update(LLM_API_KEY=job["api_key"], LLM_BASE_URL=job["base_url"], LLM_MODEL=job["model"])
    src = doi_thu.new_source("" if link in SAMPLES else link, SAMPLES.get(link, ""))
    if not src["text"]:
        src.update(doi_thu.fetch(src["vid"]))
        print(f"Đã đọc: {src['title']} ({src['channel']}), {src['seconds']} giây, {len(src['text'])} chữ")
    for mode, length in ((("giu", extra),) if extra.isdigit() else (("giu", "vua"), ("moi", "vua"))):
        t0 = time.time()
        r = story_task.from_source({"task": "write", "length": length, "style": extra if extra in ("2d", "b1", "b4") else "que", "source": {**src, "mode": mode}}, story_task.write)
        src["brief"] = r["brief"]
        if mode == "giu":
            print("DÀN Ý:", r["brief"])
            print("THỂ LOẠI:", r["brief"].get("kind"), "|", r["brief"].get("mood"))
        shots = r["script"]["shots"]
        print(f"\n{doi_thu.MODES[mode]}, {length}: \"{r['script']['title']}\", {len(shots)} câu, {time.time() - t0:.0f}s, câu trùng lời gốc: {r['shared']}")
        print("Thể loại:", r["script"].get("genre"), "| kiểu hình:", r["script"].get("style"), "| cảm xúc:", dict(Counter(s.get("emotion") for s in shots)))
        print("\n".join(s["text"] for s in shots[:90]))
    return 0


def main():
    test_long = (os.environ.get("TEST_LONG") or "").strip()
    if test_long:
        app.tg_send_message = lambda *a: None
        app.tg_send_video = lambda t, c, path, caption, **kw: print("Video:", caption)
    remote_out()
    keep_copy()
    add_preview()
    send_msg = app.tg_send_message
    if not os.environ.get("MAY_OUT"):
        app.tg_send_message = lambda t, c, m: (print("Telegram:", m[:500]), send_msg(t, c, m))[1]
    job = build_job()
    if job["topic"] and job["telegram_bot_token"] and job["telegram_chat_id"]:
        app.tg_send_message(job["telegram_bot_token"], job["telegram_chat_id"],
                            os.environ.get("START_MSG") or
                            "Máy GitHub đã bắt đầu chạy, đang lấy nhân vật và nền đã lưu (khoảng 1–2 phút)...")
    setup()
    missing = [n for n, f in (("LLM_API_KEY", "api_key"), ("TOPAPI_KEY", "topapi_key"),
                              ("TELEGRAM_BOT_TOKEN", "telegram_bot_token"), ("TELEGRAM_CHAT_ID", "telegram_chat_id"))
               if not job[f]]
    print("Thiếu key:", ", ".join(missing) if missing else "không")
    if (os.environ.get("GIONG") or "").strip().lower() == "mau":
        return send_voice_samples(job)
    if os.environ.get("TEST_REWRITE"):
        return max(check_rewrite(job, x) for x in os.environ["TEST_REWRITE"].split())
    if test_long:
        return check_long(job, test_long)
    if not job["topic"]:
        print("Không có ý tưởng: chỉ kiểm tra key và kho, không tạo video.")
        try:
            out = str(Path(ASSETS, "_tts_test.mp3"))
            app.synth_voice("Xin chào, đây là giọng thử.", job["voice"], out)
            print("Giọng đọc edge-tts: OK", Path(out).stat().st_size, "bytes")
        except Exception as e:
            print("Giọng đọc edge-tts LỖI:", str(e)[:200])
        if job["api_key"]:
            check_writer(job)
        if job["topapi_key"] and (os.environ.get("TEST_TP_VOICE") or "").lower() == "yes":
            try:
                out = str(Path(ASSETS, "_tts_tp.mp3"))
                vs = app.topapi_voices()
                app.tts_topapi("Xin chào, đây là giọng thử.", out, job["topapi_key"], vs["male"][0])
                print("Giọng TopAPI: OK", Path(out).stat().st_size, "bytes")
            except Exception as e:
                print("Giọng TopAPI LỖI:", str(e)[:300])
        return 0
    if missing:
        print("Hãy thêm các key còn thiếu vào Settings > Secrets and variables > Actions của repo.")
        return 1
    t0 = time.time()
    bar = tien_do.follow(job, ASSETS)
    try:
        r = app.make_video.local(job)
    except Exception as e:  # make_video đã gửi lỗi qua Telegram
        r = {"ok": False, "error": str(e)}
    print("Kết quả:", r, f"sau {time.time() - t0:.0f}s")
    ok = isinstance(r, dict) and bool(r.get("ok"))
    if bar:
        bar.close(ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
