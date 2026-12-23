"""Việc viết lách cho bot Telegram: gợi ý ý tưởng, viết/sửa kịch bản, viết tiêu đề và hashtag YouTube/TikTok.

vps_bot.py chạy file này trong tiến trình riêng (thư viện vẽ ảnh khá nặng, xong là trả lại RAM):
    python story_task.py <vào.json> <ra.json>
Vào: {"task": "ideas" | "write" | "edit" | "post" | "char" | "bg" | "delete", ...}. Ra: {"ok": true, ...} hoặc {"ok": false, "error": "..."}.
Key lấy từ biến môi trường LLM_API_KEY, LLM_BASE_URL, LLM_MODEL. Chỉ ba việc cuối (thêm nhân vật,
thêm ảnh nền của người dùng, xoá) mới ghi vào kho nhân vật/tranh.
"""
import base64
import io
import json
import os
import re
import shutil
import sys
import time
import traceback
import unicodedata
from pathlib import Path

import app
import local_run
import stick_story
from youtube_title import TITLE_MAX, clean, youtube_line

IDEAS_PROMPT = """Bạn là người nghĩ ý tưởng cho một kênh TikTok kể chuyện hoạt hình 2D tiếng Việt có nhiều video triệu view.
Đưa ra 5 ý tưởng thật cuốn, đủ sức giữ người xem tới giây cuối.
Chỉ trả về MỘT object JSON: {"ideas": [{"title": "tên gây tò mò, dưới 60 ký tự", "hook": "câu mở đầu đọc trong 3 giây đầu, dưới 15 chữ", "idea": "2-3 câu: nhân vật là ai, muốn gì, chuyện gì chặn lại, twist cuối là gì"}]}
Một ý tưởng cuốn phải có đủ:
- Hook gây sốc hoặc mở ra một câu hỏi mà người xem phải xem tiếp mới biết. Vào thẳng chuyện, không chào hỏi, không giới thiệu.
- Cái giá thật và gần gũi: mất việc, mất tiền, mất mặt, mất người thân, bị phản bội, bị coi thường. Có con số hoặc thời hạn cụ thể.
- Căng dần: mỗi bước lại tệ hơn hoặc lạ hơn bước trước.
- Twist lật ngược điều người xem đang tin, nhưng nghĩ lại thấy hợp lý vì đã có chi tiết gài từ đầu.
- Người xem thấy mình trong đó hoặc muốn cãi nhau ở phần bình luận.
Tránh: truyện đạo lý chung chung, twist "hoá ra là mơ", người nghèo hoá ra là chủ tịch, kết ai cũng đoán được.
5 ý tưởng khác hẳn nhau về cảm xúc (hả hê, hồi hộp, rợn người, xúc động, hài). Mỗi chuyện 1-3 nhân vật và vài địa điểm đời thường. Không emoji."""

HOOK_HINT = """Mục tiêu số một là giữ người xem tới giây cuối:
- Câu đầu tiên là hook: gây sốc hoặc mở một câu hỏi ngay trong 3 giây, vào thẳng chuyện, không chào hỏi, không tả cảnh dài. Khung hình đầu cũng phải lạ hoặc căng.
- Câu hỏi mở ra ở đầu chỉ được trả lời ở gần cuối. Trả lời xong một điều thì mở ngay một điều mới.
- Cứ 4-6 câu lại có một biến cố làm tình huống căng hơn. Bỏ mọi câu không đẩy chuyện đi tới.
- Gài sớm một chi tiết nhỏ để twist cuối vừa bất ngờ vừa hợp lý.
- Máy có tiếng cười, khóc, thở dài của người thật và tự phát khi lời kể viết đúng các cụm: "bật cười", "cười phá lên", "bật khóc", "khóc nức nở", "thở dài"; hoặc câu thoại mở đầu bằng "Ha ha ha!", "Hu hu hu!". Dùng 1-3 lần ở chỗ cảm xúc mạnh nhất, đặt cụm đó ở cuối câu. Không gượng ép."""

EDIT_PROMPT = """Bạn sửa kịch bản video theo yêu cầu của người dùng. Kịch bản hiện tại là JSON đúng cấu trúc dưới đây.
Trả về TOÀN BỘ kịch bản sau khi sửa, cùng cấu trúc JSON. Chỉ đổi những gì người dùng yêu cầu, các shot khác chép y nguyên từng trường (kể cả place, image, reuse, same_as).
Người dùng gọi shot là "câu", đánh số từ 1: câu 1 là shots[0]. Đổi lời một câu thì đổi cả image/poses/cast/highlight cho khớp lời mới, và bỏ reuse/same_as của câu đó nếu tranh cũ không còn hợp. Thêm hay bớt câu thì tính lại same_as (đánh số từ 0) của các câu sau.
Người dùng đưa nguyên văn lời mới thì dùng đúng từng chữ. Nếu họ muốn dài hơn hoặc ngắn hơn thì thêm hoặc bớt câu, tối đa 46 câu.

Cấu trúc và quy tắc của kịch bản gốc:
"""

POST_PROMPT = """Bạn viết nội dung đăng YouTube và TikTok cho một video kể chuyện tiếng Việt. Chỉ trả về MỘT object JSON:
{"titles": ["3 tiêu đề gây tò mò khác nhau, hay nhất đứng đầu, mỗi cái 8-14 chữ, tối đa 65 ký tự, là câu trọn ý"], "description": "1-2 câu mời xem, không lộ twist, kết bằng một câu hỏi để người xem bình luận", "hashtags": ["#..."]}
Đúng 5 hashtag, viết liền không dấu cách, mỗi cái dưới 18 ký tự, sát nội dung nhất đứng đầu: 2-3 cái sát nội dung video, còn lại là hashtag kể chuyện phổ biến ở Việt Nam. Không emoji, không hứa hẹn sai nội dung video."""
DEFAULT_TAGS = ["#kechuyen", "#hoathinh2d", "#chuyendoithuong", "#truyenngan", "#xuhuong"]
MAX_TAGS = 5  # TikTok chỉ nhận tối đa 5 hashtag mỗi bài


def ask_json(system: str, user: str, temperature: float = 0.9) -> dict:
    return app.llm_json(system, user, os.environ["LLM_API_KEY"], os.environ.get("LLM_BASE_URL"),
                        os.environ.get("LLM_MODEL") or app.KEY_DEFAULTS["model"], temperature)


def saved_chars() -> list:
    """Nhân vật dùng được, mỗi tên một người (mới nhất)."""
    out = {}
    for m in app.list_chars():
        if m.get("status") == "ready":
            out.setdefault(m.get("name", "").strip().lower(), m)
    return list(out.values())


def picked_chars(ids: list) -> list:
    metas = [app._char_meta(c) for c in ids[:3]]
    return [m for m in metas if m and m.get("status") == "ready"]


def story_hint(picked: list, series=None) -> str:
    """Nhân vật phải dùng (nếu đã chọn), và những thứ đã vẽ sẵn để AI ưu tiên dùng lại cho đỡ tốn tiền ảnh."""
    known = picked or saved_chars()[:8]
    if picked:
        cast = app.cast_hint(picked)
    elif known:
        gt = {"male": "nam", "female": "nữ"}
        cast = ("Nhân vật đã vẽ sẵn, vẽ nhân vật mới rất tốn tiền nên hãy dùng lại đúng tên những người này khi hợp vai: "
                + "; ".join(", ".join(str(x) for x in (m["name"], gt.get(m.get("gender")), m.get("age") and
                                                       f"{m['age']} tuổi") if x) for m in known) + ".")
    else:
        cast = ""
    lib, _ = app.library_hint([m["id"] for m in known])
    return "\n".join(x for x in (HOOK_HINT, series_hint(series), cast, lib, app.places_hint(), own_places_hint()) if x)


def own_places_hint() -> str:
    own = [m["place"] for m in (app.shots_store.get(k) for k in app.shots_store.keys())
           if isinstance(m, dict) and m.get("own") and m.get("place")]
    return ("Ảnh nền người dùng tự đưa, ưu tiên dùng cho khung scene ở nơi hợp, chép y nguyên vào place:\n"
            + "\n".join(f"- {p}" for p in own)) if own else ""


def episode(series) -> int:
    """Số tập đang viết; 0 nếu là video lẻ. series: {"past": [các tập trước], "name", "characters", "last"}."""
    return len(series.get("past") or []) + 1 if series is not None else 0


def series_hint(series) -> str:
    if series is None:
        return ""
    k = episode(series)
    out = [f"Đây là TẬP {k} của một truyện nhiều tập, mỗi tập một video."]
    if k > 1:
        out.append("Các tập trước đã kể:\n" + "\n".join(
            f"Tập {p['ep']}: {shorten(p['text'], 4000)}" for p in series["past"][-8:]))
        out.append("Bắt buộc giữ nguyên các nhân vật này (đúng tên, tuổi, look): "
                   + json.dumps(series.get("characters") or [], ensure_ascii=False))
        out.append("Kể tiếp ngay sau tập trước, không mâu thuẫn và không kể lại dài dòng. Câu đầu vừa là hook vừa nhắc "
                   "đúng chỗ tập trước bỏ lửng, để người chưa xem tập trước vẫn hiểu.")
    if series.get("last"):
        out.append("Đây là TẬP CUỐI: giải đáp hết các câu hỏi còn treo, có twist mạnh nhất truyện và cái kết trọn vẹn.")
    else:
        out.append("Tập này CHƯA kết thúc truyện (thay cho quy tắc twist kết ở cuối): vẫn có một cao trào riêng, rồi dừng "
                   f"đúng lúc gay cấn nhất, bỏ lửng một câu hỏi lớn. Câu cuối kêu gọi theo dõi để xem tập {k + 1}.")
    return "\n".join(out)


def strip_episode(title: str) -> str:
    return re.sub(r"[\s\-–:|,(]*\btập\s+(\d+|cuối)\b\)?(\s*\(cuối\))?", "", title, flags=re.I).strip(" :-–|,") or title


def mark_episode(story: dict, series, name: str = "") -> dict:
    """Ghi số tập vào tên video và biển nhỏ ở đầu video."""
    k = episode(series)
    if k:
        label = f"Tập {k}" + (" (cuối)" if series.get("last") else "")
        story["title"] = f"{name or strip_episode(story['title'])} - {label}"
        first = story["shots"][0]
        if not first.get("time_label"):
            first["sign"] = f"TẬP {k}"
    return story


def describe(story: dict, picked: list) -> dict:
    """Kịch bản đã chuẩn hoá -> bản để lưu, kèm số ảnh phải vẽ mới."""
    if story.get("style"):  # người que: mọi thứ vẽ sẵn, trừ vài thứ lạ
        return {"ok": True, "script": story, "new_chars": [], "new_images": stick_story.new_images(story)}
    app.link_saved_chars(story, picked)
    app.reuse_library(story)
    raw = app.story_to_raw(story)
    new_chars = app.chars_to_draw(story)
    return {"ok": True, "script": raw, "new_chars": sorted(c["name"] for c in new_chars),
            "new_images": app.count_new_images(story)}


def ideas(t: dict) -> dict:
    old = "\nĐã gợi ý rồi, đừng lặp lại: " + "; ".join(t["avoid"]) if t.get("avoid") else ""
    if t.get("series") is not None:
        old += ("\nĐây là ý tưởng cho truyện NHIỀU TẬP: mâu thuẫn đủ lớn để kéo dài ít nhất 3-5 tập, có một bí ẩn chính chỉ lộ "
                "ở tập cuối. Trong idea nói thêm cuối tập 1 bỏ lửng ở đâu.")
    data = ask_json(IDEAS_PROMPT, f"Chủ đề: {t['topic']}{old}", temperature=1.0)
    out = []
    for x in data.get("ideas") or []:
        if isinstance(x, dict) and str(x.get("idea") or "").strip():
            idea = str(x["idea"]).strip()[:500]
            out.append({"title": str(x.get("title") or idea).strip()[:80], "idea": idea,
                        "hook": str(x.get("hook") or "").strip()[:150]})
    if not out:
        raise ValueError("AI không đưa ra ý tưởng nào")
    return {"ok": True, "ideas": out[:5]}


def write(t: dict) -> dict:
    picked, series = picked_chars(t.get("chars") or []), t.get("series")
    for last in (False, True):
        try:
            length = t.get("length") or "vua"
            style = t.get("style") or "2d"
            if style != "2d":
                if style == "que":  # các tập sau giữ kiểu của tập đầu
                    style = (series or {}).get("style") or style
                story = stick_story.generate(
                    t["topic"], app.SETTINGS.get(t.get("setting"), "tự chọn cho hợp câu chuyện"), style, length,
                    "\n".join(x for x in (HOOK_HINT, series_hint(series)) if x), os.environ["LLM_API_KEY"],
                    os.environ.get("LLM_BASE_URL"), os.environ.get("LLM_MODEL") or app.KEY_DEFAULTS["model"])
                return describe(mark_episode(story, series, (series or {}).get("name", "")), [])
            story = (app.generate_long_story if length in app.LONG_CHAPTERS else app.generate_story)(
                t["topic"], app.SETTINGS.get(t.get("setting"), "tự chọn cho hợp câu chuyện"), os.environ["LLM_API_KEY"], os.environ.get("LLM_BASE_URL"),
                os.environ.get("LLM_MODEL") or app.KEY_DEFAULTS["model"], hint=story_hint(picked, series),
                length=length)
            return describe(mark_episode(story, series, (series or {}).get("name", "")), picked)
        except ValueError:  # AI trả lời hỏng hoặc rỗng: viết lại một lần
            if last:
                raise


def edit(t: dict) -> dict:
    """Sửa theo yêu cầu. Truyện dài thì chỉ đưa cho AI những phần liên quan, các phần khác giữ nguyên."""
    old, want = t["script"], t["request"].strip()
    starts = app.chapter_starts(old["shots"])
    ends = starts[1:] + [len(old["shots"])]
    todo = [0] if len(starts) == 1 else pick_chapters(old, want, starts, ends)
    exact = re.fullmatch(r"câu\s+(\d+)\s*:\s*(.+)", want, re.I | re.S)  # "câu 3: lời mới" -> đúng từng chữ
    shots = []
    for k, (a, b) in enumerate(zip(starts, ends)):
        part = app.shift_same_as(old["shots"][a:b], -a, b - a)
        if k in todo:
            note = "" if len(starts) == 1 else (
                f"\nĐây là phần {k + 1}/{len(starts)} của truyện dài, gồm câu {a + 1} đến câu {b}: câu {a + 1} là shots[0]. "
                "Chỉ sửa trong phần này, giữ số câu gần như cũ nếu không được yêu cầu khác.")
            data = ask_json(EDIT_PROMPT + (stick_story.prompt(old["style"]) if old.get("style") else app.STORY_PROMPT), f"Kịch bản hiện tại:\n"
                            f"{json.dumps({**old, 'shots': part}, ensure_ascii=False)}\n{note}\nYêu cầu sửa: {want}",
                            temperature=0.5)
            new = [x for x in data.get("shots") or [] if isinstance(x, dict)]
            if not new:
                raise ValueError("AI trả về kịch bản rỗng")
            if exact and len(new) == b - a and a < int(exact[1]) <= b:
                new[int(exact[1]) - 1 - a]["text"] = exact[2]
            for x in new:
                x.pop("chapter", None)
            if part[0].get("chapter"):
                new[0]["chapter"] = part[0]["chapter"]
            if len(starts) == 1:
                old = {**data, "characters": data.get("characters") or old["characters"], "style": old.get("style")}
            part = new
        shots += app.shift_same_as([{**x, "same_as": _index(x.get("same_as"))} for x in part], len(shots))
    old["shots"] = shots
    if old.get("style"):
        return describe(mark_episode(stick_story.normalize(old, old["style"]), t.get("series")), [])
    return describe(mark_episode(app.normalize_story(old), t.get("series")), picked_chars(t.get("chars") or []))


def _index(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return -1


def pick_chapters(script: dict, want: str, starts: list, ends: list) -> list:
    """Yêu cầu sửa đụng tới phần nào: theo số câu, số phần người dùng nói; không nói thì hỏi AI."""
    nums = [int(x) - 1 for x in re.findall(r"câu\s+(\d+)", want, re.I)]
    hit = {k for k, (a, b) in enumerate(zip(starts, ends)) if any(a <= x < b for x in nums)}
    hit |= {int(x) - 1 for x in re.findall(r"phần\s+(\d+)", want, re.I) if 1 <= int(x) <= len(starts)}
    if hit:
        return sorted(hit)
    text = "\n".join(f"PHẦN {k + 1}: " + " ".join(x["text"] for x in script["shots"][a:b])
                     for k, (a, b) in enumerate(zip(starts, ends)))
    got = ask_json("Người dùng muốn sửa một kịch bản dài. Chỉ trả về JSON {\"chapters\": [số thứ tự các phần phải sửa]}. "
                   "Chọn ít phần nhất có thể; yêu cầu áp dụng cho cả truyện thì liệt kê tất cả.",
                   f"{text}\n\nYêu cầu: {want}", temperature=0.2).get("chapters") or []
    hit = {_index(x) - 1 for x in got} & set(range(len(starts)))
    if not hit:
        raise app.LLMError("Chưa rõ cần sửa chỗ nào, bạn ghi thêm số câu hoặc số phần nhé")
    return sorted(hit)


def shorten(text: str, limit: int = 6000) -> str:
    """Lời kể quá dài thì giữ phần đầu và phần cuối."""
    return text if len(text) <= limit else text[:limit // 2] + " (...) " + text[-limit // 2:]


def clean_post(data: dict, title: str, ep: int = 0) -> dict:
    tags = data.get("hashtags")
    titles = data.get("titles")
    titles = [x for x in map(clean, titles if isinstance(titles, list) else [titles or data.get("title") or ""]) if x]
    out = []
    for h in (tags if isinstance(tags, list) else str(tags or "").split()) + DEFAULT_TAGS:
        h = "#" + re.sub(r"\W", "", unicodedata.normalize("NFC", str(h)))
        if len(h) > 1 and h.lower() not in [x.lower() for x in out]:
            out.append(h)
    names = [x if not ep or re.search(rf"tập\s+{ep}\b", x, re.I) else f"{x} - Tập {ep}" for x in titles or [clean(title)]]
    name = next((x for x in names if len(x) <= TITLE_MAX), names[0])
    return {"ok": True, "title": name, "youtube": youtube_line(name, out[:MAX_TAGS]),
            "description": str(data.get("description") or "").strip()[:1000], "hashtags": out[:MAX_TAGS]}


def post(t: dict) -> dict:
    title = t["script"].get("title") or "Video kể chuyện"
    text = shorten(" ".join(s["text"] for s in t["script"]["shots"]))
    ep = episode(t.get("series"))
    note = f"\nĐây là tập {ep} của truyện nhiều tập: ghi \"Tập {ep}\" trong tiêu đề." if ep else ""
    try:
        return clean_post(ask_json(POST_PROMPT, f"Tên kịch bản: {title}\nLời kể: {text}{note}"), title, ep)
    except Exception as e:  # AI lỗi thì vẫn có tiêu đề và hashtag cơ bản
        print("Không viết được nội dung đăng:", type(e).__name__, str(e)[:200])
        return clean_post({}, title, ep)


def char(t: dict) -> dict:
    """Vẽ dáng gốc của nhân vật mới rồi lưu lại. Các tư thế khác được vẽ khi có video cần tới."""
    meta = app.new_char_meta(t["name"], t["gender"], t["age"], t["desc"])
    try:
        app.build_character(meta, os.environ["TOPAPI_KEY"], poses_wanted={"stand"})
    except Exception:  # không để lại nhân vật hỏng trong kho
        app.chars_store.pop(meta["id"], None)
        raise
    return {"ok": True, "id": meta["id"]}


def bg(t: dict) -> dict:
    """Ảnh nền của người dùng: lưu như một nơi chốn đã vẽ, AI viết kịch bản sẽ gọi đúng tên để dùng."""
    from PIL import ImageOps

    im = ImageOps.exif_transpose(app.Image.open(io.BytesIO(base64.b64decode(t["data"])))).convert("RGB")
    key = app.place_key(t["name"])
    folder = Path(app.ASSETS_DIR, app.TP_BG_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    app.fit_cover(im, app.W, app.H).save(folder / f"{key}.png")
    app.shots_store[key] = {"id": key, "place": t["name"], "created": time.time(), "own": True}
    return {"ok": True, "id": key}


def delete(t: dict) -> dict:
    cid = t["id"]
    if t["kind"] == "char":
        app.chars_store.pop(cid, None)
        shutil.rmtree(Path(app.ASSETS_DIR, app.AI_CHAR_DIR, cid), ignore_errors=True)
    elif (app.shots_store.get(cid) or {}).get("own"):
        app.shots_store.pop(cid, None)
        Path(app.ASSETS_DIR, app.TP_BG_DIR, f"{cid}.png").unlink(missing_ok=True)
    return {"ok": True}


def main() -> int:
    task = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        local_run.use_store()
        res = {"ideas": ideas, "write": write, "edit": edit, "post": post, "char": char, "bg": bg, "delete": delete}[task["task"]](task)
    except app.LLMError as e:
        res = {"ok": False, "error": str(e)}
    except Exception as e:
        traceback.print_exc()
        res = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}
    Path(sys.argv[2]).write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
