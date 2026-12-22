"""Việc viết lách cho bot Telegram: gợi ý ý tưởng, viết/sửa kịch bản, viết tiêu đề và hashtag TikTok.

vps_bot.py chạy file này trong tiến trình riêng (thư viện vẽ ảnh khá nặng, xong là trả lại RAM):
    python story_task.py <vào.json> <ra.json>
Vào: {"task": "ideas" | "write" | "edit" | "post", ...}. Ra: {"ok": true, ...} hoặc {"ok": false, "error": "..."}.
Key lấy từ biến môi trường LLM_API_KEY, LLM_BASE_URL, LLM_MODEL. Kho nhân vật/tranh chỉ đọc.
"""
import json
import os
import re
import sys
from pathlib import Path

import app
import local_run

IDEAS_PROMPT = """Bạn là người nghĩ ý tưởng cho một kênh TikTok kể chuyện hoạt hình 2D tiếng Việt có nhiều video triệu view.
Hãy nghĩ thầm khoảng 15 ý tưởng, tự chấm độ cuốn, rồi chỉ đưa ra 5 ý tưởng cuốn nhất.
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
- Gài sớm một chi tiết nhỏ để twist cuối vừa bất ngờ vừa hợp lý."""

EDIT_PROMPT = """Bạn sửa kịch bản video theo yêu cầu của người dùng. Kịch bản hiện tại là JSON đúng cấu trúc dưới đây.
Trả về TOÀN BỘ kịch bản sau khi sửa, cùng cấu trúc JSON. Chỉ đổi những gì người dùng yêu cầu, các shot khác chép y nguyên từng trường (kể cả place, image, reuse, same_as).
Người dùng gọi shot là "câu", đánh số từ 1: câu 1 là shots[0]. Đổi lời một câu thì đổi cả image/poses/cast/highlight cho khớp lời mới, và bỏ reuse/same_as của câu đó nếu tranh cũ không còn hợp. Thêm hay bớt câu thì tính lại same_as (đánh số từ 0) của các câu sau.
Người dùng đưa nguyên văn lời mới thì dùng đúng từng chữ. Nếu họ muốn dài hơn hoặc ngắn hơn thì thêm hoặc bớt câu, tối đa 46 câu.

Cấu trúc và quy tắc của kịch bản gốc:
"""

POST_PROMPT = """Bạn viết nội dung đăng TikTok cho một video kể chuyện tiếng Việt. Chỉ trả về MỘT object JSON:
{"title": "tiêu đề gây tò mò, dưới 80 ký tự", "description": "1-2 câu mời xem, không lộ twist, kết bằng một câu hỏi để người xem bình luận", "hashtags": ["#..."]}
Đúng 5 hashtag, viết liền không dấu cách: 2-3 cái sát nội dung video, còn lại là hashtag kể chuyện phổ biến ở Việt Nam. Không emoji, không hứa hẹn sai nội dung video."""
DEFAULT_TAGS = ["#kechuyen", "#hoathinh2d", "#chuyendoithuong", "#truyenngan", "#xuhuong"]
MAX_TAGS = 5  # TikTok chỉ nhận tối đa 5 hashtag mỗi bài


def ask_json(system: str, user: str, temperature: float = 0.9) -> dict:
    """Hỏi AI, nhận về một object JSON. Câu trả lời hỏng thì hỏi lại một lần."""
    from openai import OpenAI

    client = OpenAI(api_key=os.environ["LLM_API_KEY"], base_url=os.environ.get("LLM_BASE_URL") or None, timeout=240)
    for last in (False, True):
        resp = client.chat.completions.create(
            model=os.environ.get("LLM_MODEL") or app.KEY_DEFAULTS["model"], temperature=temperature,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        try:
            data = app.parse_json_loose(resp.choices[0].message.content or "")
            if isinstance(data, dict):
                return data
            raise ValueError("AI không trả về đúng định dạng")
        except ValueError:
            if last:
                raise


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
    return "\n".join(x for x in (HOOK_HINT, series_hint(series), cast, lib, app.places_hint()) if x)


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
            f"Tập {p['ep']}: {p['text']}" for p in series["past"][-8:]))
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
        if not first["time_label"]:
            first["sign"] = f"TẬP {k}"
    return story


def describe(story: dict, picked: list) -> dict:
    """Kịch bản đã chuẩn hoá -> bản để lưu, kèm số ảnh phải vẽ mới."""
    raw = app.story_to_raw(story)
    app.link_saved_chars(story, picked)
    new_chars = app.chars_to_draw(story)
    missing = {c["name"] for c in new_chars}
    shot_file = lambda sc: Path(app.ASSETS_DIR, app.SHOT_DIR, f"{sc['reuse']}.jpg")  # noqa: E731
    draw = [sc for sc in story["shots"] if sc["kind"] != "scene" and sc["same_as"] < 0
            and not (sc["reuse"] and shot_file(sc).exists())]
    places = {app.place_key(sc["place"]) for sc in story["shots"] if sc["kind"] == "scene"}
    new_places = [k for k in places if not Path(app.ASSETS_DIR, app.TP_BG_DIR, f"{k}.png").exists()]
    return {"ok": True, "script": raw, "new_chars": sorted(missing),
            "new_images": len(draw) + len(new_places) + len(missing) * len(app.TP_POSES)}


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
            story = app.generate_story(
                t["topic"], "tự chọn cho hợp câu chuyện", os.environ["LLM_API_KEY"], os.environ.get("LLM_BASE_URL"),
                os.environ.get("LLM_MODEL") or app.KEY_DEFAULTS["model"], hint=story_hint(picked, series),
                length=t.get("length") or "vua")
            return describe(mark_episode(story, series, (series or {}).get("name", "")), picked)
        except ValueError:  # AI trả lời hỏng hoặc rỗng: viết lại một lần
            if last:
                raise


def edit(t: dict) -> dict:
    old, want = t["script"], t["request"].strip()
    data = ask_json(EDIT_PROMPT + app.STORY_PROMPT,
                    f"Kịch bản hiện tại:\n{json.dumps(old, ensure_ascii=False)}\n\nYêu cầu sửa: {want}", temperature=0.5)
    exact = re.fullmatch(r"câu\s+(\d+)\s*:\s*(.+)", want, re.I | re.S)  # "câu 3: lời mới" -> đúng từng chữ
    shots = data.get("shots")
    if exact and isinstance(shots, list) and len(shots) == len(old["shots"]) and 1 <= int(exact[1]) <= len(shots):
        if isinstance(shots[int(exact[1]) - 1], dict):
            shots[int(exact[1]) - 1]["text"] = exact[2]
    return describe(mark_episode(app.normalize_story(data), t.get("series")), picked_chars(t.get("chars") or []))


def clean_post(data: dict, title: str, ep: int = 0) -> dict:
    tags = data.get("hashtags")
    out = []
    for h in (tags if isinstance(tags, list) else str(tags or "").split()) + DEFAULT_TAGS:
        h = "#" + re.sub(r"\W", "", str(h))
        if len(h) > 1 and h.lower() not in [x.lower() for x in out]:
            out.append(h)
    name = str(data.get("title") or title).strip()[:130]
    if ep and not re.search(rf"tập\s+{ep}\b", name, re.I):
        name += f" - Tập {ep}"
    return {"ok": True, "title": name,
            "description": str(data.get("description") or "").strip()[:1000], "hashtags": out[:MAX_TAGS]}


def post(t: dict) -> dict:
    title = t["script"].get("title") or "Video kể chuyện"
    text = " ".join(s["text"] for s in t["script"]["shots"])
    ep = episode(t.get("series"))
    note = f"\nĐây là tập {ep} của truyện nhiều tập: ghi \"Tập {ep}\" trong tiêu đề." if ep else ""
    try:
        return clean_post(ask_json(POST_PROMPT, f"Tên kịch bản: {title}\nLời kể: {text}{note}"), title, ep)
    except Exception as e:  # AI lỗi thì vẫn có tiêu đề và hashtag cơ bản
        print("Không viết được nội dung đăng:", type(e).__name__, str(e)[:200])
        return clean_post({}, title, ep)


def main() -> int:
    task = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        local_run.use_store()
        res = {"ideas": ideas, "write": write, "edit": edit, "post": post}[task["task"]](task)
    except Exception as e:
        res = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}
    Path(sys.argv[2]).write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
