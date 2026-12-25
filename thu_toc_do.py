"""Đo tốc độ làm video trên một máy: giọng đọc và dựng hình thật, ảnh AI thay bằng hình giả nên không tốn tiền, không gửi đi đâu.

    python thu_toc_do.py <thư mục app> <thư mục ra> <que|2d> <song song> [số câu]
"""
import io, json, os, sys, time, random
from pathlib import Path
if __name__ == "__main__":
    appd, out, kind, par = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3], sys.argv[4]
    n = int(sys.argv[5]) if len(sys.argv) > 5 else 24
    sys.path.insert(0, str(appd)); os.chdir(appd); (out / "ra").mkdir(parents=True, exist_ok=True); (out / "tmp").mkdir(exist_ok=True)
    T = ["Sáng thứ hai, Minh bước vào văn phòng và thấy bàn làm việc của mình trống trơn.", "Chiếc máy tính, chậu cây, cả tấm ảnh gia đình đều biến mất.",
         "Anh hỏi đồng nghiệp bên cạnh, nhưng cô ấy nhìn anh như nhìn một người lạ.", "Anh là ai, sao anh lại vào được đây?",
         "Minh cười gượng, tưởng cả phòng đang bày trò trêu mình.", "Nhưng tấm thẻ nhân viên trong túi áo anh cũng đã đổi thành tên người khác."]
    chars = [{"name": "Minh", "gender": "male", "age": 28, "look": "short black hair, blue shirt"}]
    sh = [{"text": T[i % 6], "emotion": ["normal", "shock", "sad"][i % 3], "cast": ["Minh"], "speaker": "narrator", "kind": ["scene", "insert"][i % 2], "image": f"man in office {i}", "place": "van phong"} for i in range(n)]
    sc = {"title": "Bài thử", "characters": chars, "shots": sh, "genre": "hien_dai", **({"style": "b1"} if kind == "que" else {})}
    (out / "s.json").write_text(json.dumps(sc, ensure_ascii=False), encoding="utf-8")
    os.environ.update(ASSETS=str(out / "kho"), SCRIPT_FILE=str(out / "s.json"), VIDEO_OUT=str(out / "ra" / "full.mp4"), MAY_OUT=str(out / "ra"),
        SONG_SONG=par, TMPDIR=str(out / "tmp"), TEMP=str(out / "tmp"), TMP=str(out / "tmp"), TELEGRAM_BOT_TOKEN="vps", TELEGRAM_CHAT_ID="vps",
        LLM_API_KEY="x", LLM_BASE_URL="http://127.0.0.1:1", LLM_MODEL="x", TOPAPI_KEY="x", QUIET_START="1", GIONG="quangminh", VOICE="nam", MUSIC="on", MUSIC_PICK="auto", START_MSG="bat dau")
    import multiprocessing as mp
    mp.set_start_method("spawn", force=True)
    import app, local_run, may_windows
    may_windows.no_pause()
    def fake(key, prompt, *a, **k):
        im = app.Image.new("RGB", (1024, 1536), "#FF00FF" if app.TP_CHAR_STYLE in prompt else (random.randrange(255), 180, 200))
        from PIL import ImageDraw
        d = ImageDraw.Draw(im); d.ellipse([362, 200, 662, 500], fill="#f5dcb8", outline="black", width=12); d.rectangle([412, 500, 612, 1200], fill="#3366cc", outline="black", width=12)
        b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()
    app.topapi_image = fake
    times = []  # tính riêng giờ dựng hình, không lẫn giờ đọc giọng
    import stick_story
    home = app if kind == "2d" else stick_story
    def timed(*a, _f=(home.render_story if kind == "2d" else home.render), **k):
        t1 = time.time(); r = _f(*a, **k); times.append(time.time() - t1); return r
    setattr(home, "render_story" if kind == "2d" else "render", timed)
    t = time.time(); rc = local_run.main()
    v = out / "ra" / "full.mp4"
    print("KETQUA", kind, "song song", par, "rc", rc, f"{time.time()-t:.0f}s cho video", f"{app.media_duration(str(v)):.0f}s" if v.exists() else "-", f"dựng hình {sum(times):.0f}s", flush=True)
    sys.exit(rc)
