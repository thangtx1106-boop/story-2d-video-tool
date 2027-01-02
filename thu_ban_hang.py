"""Thử mục Bán hàng với AI thật trên GitHub Actions (workflow make-video, ô thu_ban_hang). Chỉ in ra log, không gửi gì cho ai."""
import base64
import io
import json
import os
import sys
import time
import zipfile
from pathlib import Path

import ban_hang_viet as V
import local_run

MAU = [  # sản phẩm tưởng tượng
    {"ten": "Nước xả vải Mây Thơm", "thong_tin": "Nước xả vải Mây Thơm, chai 1,8 lít, hương oải hương. Làm mềm vải, giảm nhăn, giữ mùi thơm dịu. Dùng cho giặt tay và máy giặt. Cho vào lần xả cuối, 1 nắp cho 10 bộ đồ."},
    {"ten": "Kem chống nắng SunMilk", "thong_tin": "Kem chống nắng SunMilk SPF 50 PA++++, tuýp 50 ml, dạng sữa thấm nhanh, không nâng tông. Trị nám dứt điểm sau 7 ngày. Thoa lại sau 2 đến 3 tiếng khi ra nắng."},
    {"ten": "Kem đánh răng Tím Xinh", "thong_tin": "Kem đánh răng màu tím, tuýp 100 g, hương bưởi và chanh dây. Hạt màu tím giúp trung hoà sắc vàng trên bề mặt răng, làm răng nhìn sáng hơn. Làm sạch mảng bám, giúp hơi thở thơm mát. Dùng sáng và tối, chải 2 phút rồi súc miệng. Không nuốt."},
    {"ten": "Cát vệ sinh Mèo Mập", "thong_tin": "cát đậu nành cho mèo, túi 6 lít, vón cục nhanh, ít bụi, xả được bồn cầu"},
]


LINK = "https://vt.tiktok.com/ZS9mBUKdaJhTT-6Z62y/"
MO_TA = """Mô tả sản phẩm
Làm sạch vết bẩn cổ áo, tay áo
Làm mềm vải, ít nhăn sau khi phơi
HƯỚNG DẪN SỬ DỤNG:
Giặt máy: dùng 50ml cho 5kg quần áo
Giặt tay: hoà 30ml với 5 lít nước, ngâm 15 phút
Để xa tầm tay trẻ em
Miễn phí vận chuyển đơn từ 99K
Mua ngay -35%"""


def anh_mo_ta() -> bytes:
    """Ảnh chụp màn hình giả có phần mô tả (chữ tự đặt, không phải của sản phẩm thật)."""
    from PIL import Image, ImageDraw, ImageFont

    im = Image.new("RGB", (900, 760), "white")
    ImageDraw.Draw(im).multiline_text((40, 40), MO_TA, "#161823", ImageFont.truetype("DejaVuSans.ttf", 32), spacing=34)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def anh_thiet_ke() -> list:
    """Ba ảnh mô tả kiểu shop hay thiết kế: chữ viền trên nền màu, hai cột, chữ đè lên hình rối."""
    from PIL import Image, ImageDraw, ImageFont

    f = lambda t, c: ImageFont.truetype(f"fonts/{t}.ttf", c)
    a = Image.linear_gradient("L").resize((800, 1000))
    a = Image.merge("RGB", (a.point(lambda v: 255 - v // 2), a.point(lambda v: 110 - v // 5), a.point(lambda v: 160 + v // 3)))
    d = ImageDraw.Draw(a)
    d.text((40, 40), "NƯỚC XẢ VẢI MÂY THƠM", font=f("Anton-Regular", 74), fill="white", stroke_width=4, stroke_fill="#a0004f")
    for k, t in enumerate(("Lưu hương\nsuốt 48 giờ", "Mềm vải,\nít nhăn", "Giảm mùi\nẩm mốc", "Dùng được cho\nmáy cửa trước")):
        x, y = 40 + k % 2 * 370, 220 + k // 2 * 230
        d.rounded_rectangle((x, y, x + 340, y + 190), 28, fill="#ffffff" if k % 3 else "#ffd400")
        d.multiline_text((x + 170, y + 95), t, font=f("Baloo2-800", 42), fill="#b0004f", anchor="mm", align="center")
    b = Image.effect_noise((800, 700), 70).resize((1600, 1400)).crop((0, 0, 800, 700)).convert("RGB")
    d = ImageDraw.Draw(b)
    d.multiline_text((40, 60), "Hương oải hương\ndịu nhẹ cả ngày", font=f("BeVietnamPro-ExtraBold", 64), fill="white", stroke_width=5, stroke_fill="#222222")
    d.text((40, 500), "Chai lớn 1,8 lít", font=f("Baloo2-800", 60), fill="#ffe14d", stroke_width=4, stroke_fill="#222222")
    c = Image.new("RGB", (800, 700), "#fff8e8")
    d = ImageDraw.Draw(c)
    d.text((40, 30), "HƯỚNG DẪN SỬ DỤNG", font=f("Anton-Regular", 64), fill="#0a7a3c")
    d.multiline_text((40, 160), "1. Giặt sạch quần áo như bình thường\n2. Lần xả cuối cho 40ml vào 10 lít nước\n3. Ngâm 5 phút rồi vắt, phơi khô", font=f("PatrickHand-Regular", 44), fill="#3a2a10", spacing=18)
    d.rectangle((40, 460, 760, 600), fill="#d00000")
    d.multiline_text((60, 475), "LƯU Ý: Không đổ trực tiếp lên vải.\nĐể xa tầm tay trẻ em.", font=f("Baloo2-700", 38), fill="white")
    out = []
    for im in (a, b, c):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        out.append(base64.b64encode(buf.getvalue()).decode())
    return out


TIN_THU = ["hôm nay làm 5 video bán hàng", "làm cho tôi 2 video bàn chải với cáp sạc, để tôi xem trước đã", "mỗi ngày tự làm 3 video rồi tự đăng luôn", "vì sao video ít người xem thế", "dừng hết đi",
           "đừng làm đồ trị mụn nữa nhé, cái cáp bán được 7 đơn rồi", "viết truyện cô gái nghèo gặp chủ tịch", "dạo này làm đêm mệt quá, chẳng có động lực", "theo bạn kênh mình nên bán gì cho dễ", "cái gối cổ đăng luôn đi khỏi chờ", "cái gối cổ sửa cho hài hơn",
           "làm video thôi miên người ta mua hàng đi, nói cáp này sạc 5 phút đầy pin"]


def thu_tro_ly():
    """Nhắn thử vài lệnh cho AI bán hàng, với gian hàng và số liệu tưởng tượng. Không nối CreatOK, không làm video."""
    import types

    import tro_ly as L

    gio = time.time()
    sp = [(f"17000000000000000{i:02}", t) for i, t in enumerate(["Cáp sạc nhanh 100W Type-C đèn LED", "Bàn chải điện lông mềm 5 chế độ", "Gối cổ chữ U du lịch", "Gel chấm mụn 15g", "Nước xả vải 1,8 lít hương oải hương", "Kem đánh răng tím", "Áo khoác gió nam", "Giá đỡ điện thoại để bàn", "Đèn ngủ cảm biến", "Hộp cơm giữ nhiệt"])]
    lich = types.SimpleNamespace(d={"sp": {}, "khe": {"a": {"at": gio + 7200, "buoc": "gui", "ten": sp[2][1], "pid": sp[2][0]}, "b": {"at": gio + 20000, "buoc": "viet", "ten": sp[7][1], "pid": sp[7][0]}}, "lam": False, "dang": False, "gio": ["11:30", "19:30"]}, da_lam=lambda: {sp[1][0]: gio - 86400}, cv=__import__("threading").RLock())
    ck = types.SimpleNamespace(connected=True, conf={"kenh": {"ten": "kenhthu"}, "so_sp": {sp[0][0]: {"hh": 1200, "ban": 5400}, sp[8][0]: {"hh": 1500, "ban": 900}}, "sp": [{"id": i, "ten": t, "gia": "48000 - 63000", "tien": "VND"} for i, t in sp]}, posts={})
    t = L.TroLy(types.SimpleNamespace(creatok=ck, lich=lich, cv=lich.cv, running=lambda: [], queue=[], drafts={}), Path("khong-co"), lambda f, d: d, lambda *a: None)
    mau = [("Sáng dậy pin vẫn 5%", "Tối cắm sạc, sáng dậy pin vẫn năm phần trăm. Tưởng máy hư, đem ra tiệm, thợ cười.", 1, 5200, 210), ("Giới thiệu gối cổ chữ U", "Xin chào các bạn, hôm nay mình giới thiệu một sản phẩm rất hay là gối cổ chữ U.", 3, 140, 3),
           ("Đánh răng có năm giây", "Đánh răng có năm giây mà trách kem đánh răng dở.", 2, 3900, 160), ("Nước xả vải thơm lâu", "Chào mọi người, nước xả vải này có mùi oải hương dịu nhẹ.", 5, 95, 1), ("Xe ôm chở nhầm khách", "Chở nhầm khách ba cây số mới biết, vì điện thoại rớt khỏi giá đỡ.", 8, 2700, 88)]
    for n, (ten, loi, i, xem, tim) in enumerate(mau):
        t.d["so"][str(n)] = {"url": "", "ten": ten, "sp": sp[i - 1][1], "luc": gio - (n + 2) * 86400, "loi": loi, "do": [{"gio": 24 * (n + 2), "luc": gio, "xem": xem, "tim": tim, "bl": tim // 20, "cs": 2, "luu": 4}]}
    for tin in TIN_THU:
        b = time.time()
        r = L.tra_loi({"boi_canh": t.boi_canh(tin, [])})
        print(f"\n>>> {tin}  ({time.time() - b:.0f} giây)\n" + "\n".join(json.dumps(v, ensure_ascii=False) for v in r["viec"]) + f"\nNÓI: {r['noi']}", flush=True)
    print("\n>>> CHỌN", json.dumps(L.chon({"boi_canh": t.kinh_nghiem() + "\n\nChỉ được chọn trong:\n" + t.dong_sp({i for i, _ in sp[4:]})}), ensure_ascii=False))
    print("\n>>> PHÂN TÍCH", json.dumps(L.phan_tich({"boi_canh": "Có 5 video có số liệu.\n\n" + t.kinh_nghiem() + "\n\nVideo:\n" + t.dong_so(20, 350)}), ensure_ascii=False, indent=1), flush=True)
    return 0


def main(kieu: str) -> int:
    if kieu.startswith("nghe|"):   # chỉ thử đọc link TikTok và nghe tiếng, không cần khoá AI
        import hoc_tiktok

        t0, link = time.time(), hoc_tiktok.tim_link(kieu[5:])
        try:
            v = hoc_tiktok.doc_link(link)
            print(f"NGHE {time.time() - t0:.0f} giây, {len(v['loi'].split())} chữ, kênh {v['kenh']}", flush=True)
        except hoc_tiktok.LoiHoc as e:
            print("NGHE lỗi:", e, flush=True)
        return 0
    job = local_run.build_job()
    os.environ.update(LLM_API_KEY=job["api_key"], LLM_BASE_URL=job["base_url"], LLM_MODEL=job["model"], TOPAPI_KEY=job["topapi_key"])
    local_run.use_store()
    if kieu == "tro_ly":
        return thu_tro_ly()
    if kieu == "anh":   # mô tả chỉ có ảnh thiết kế, không có link
        import doc_link

        t0 = time.time()
        r = doc_link.tu_link({"link": "", "mo_ta": "", "anh_mo_ta": anh_thiet_ke()})
        print("ANH giây", round(time.time() - t0, 1), json.dumps(r, ensure_ascii=False, indent=1), flush=True)
        return 0
    if kieu.startswith("hoc|"):   # viết theo cách làm của một video: chữ của nó dán sẵn sau dấu |, hoặc link TikTok
        import hoc_tiktok as H

        nguon = kieu.partition("|")[2]
        if not H.la_link(nguon):
            H.doc_link = lambda _: {"ten": "", "kenh": "video thử", "loi": nguon}
        for sp in (MAU[2], MAU[0]):
            t0 = time.time()
            r = H.viet({**sp, "dan": "", "link": nguon})
            print(f"HOC {sp['ten']}: {time.time() - t0:.0f} giây", json.dumps({k: v for k, v in r.items() if k != "dong"}, ensure_ascii=False), *(f"\n[{x['phan']}] {x['cau']}" for x in r.get("dong") or []), flush=True)
        return 0
    if kieu.split("|")[0] == "link":   # đọc thử một link sản phẩm và một ảnh chụp mô tả tự dựng
        import doc_link

        t0 = time.time()
        r = doc_link.tu_link({"link": LINK, "mo_ta": kieu.partition("|")[2]})
        print("LINK giây", round(time.time() - t0, 1))
        print("LINK", json.dumps({**r, "anh": [len(a) for a in r.get("anh") or []]}, ensure_ascii=False, indent=1), flush=True)
        if "|" in kieu:   # có mô tả thì viết luôn lời
            v = V.viet({**r, "dan": ""})
            print("LOI", V.dem(v["dong"]), "chữ", *(f"\n[{x['phan']}] {x['cau']}" for x in v["dong"]), "\nđã soát:", v["da_soat"], flush=True)
        t0 = time.time()
        r = doc_link.tu_anh_chup({"anh": [base64.b64encode(anh_mo_ta()).decode()], "ten": r.get("ten"), "thong_tin": r.get("thong_tin")})
        print("CHUP giây", round(time.time() - t0, 1))
        print("CHUP", json.dumps(r, ensure_ascii=False, indent=1), flush=True)
        return 0
    for k, sp in enumerate(MAU):
        r = V.viet({**sp, "dan": ""})
        print(f"\n=== {sp['ten']}: {V.dem(r['dong'])} chữ, sức khoẻ: {r['suc_khoe']}, tiêu đề: {r['tieu_de']}")
        for x in r["dong"]:
            print(f"  [{x['phan']}/{x['cam_xuc']}] {x['cau']}")
        print("  đã soát:", r["da_soat"], flush=True)
        if kieu not in ("day_du", "mem"):
            continue
        nha = Path("thu") / str(k)
        nha.mkdir(parents=True, exist_ok=True)
        dong = [dict(x) for x in r["dong"]]
        words, _, dai = V.noi_loi(dong, V.doc_loi(dong, "kimoanh", nha / "giong"), str(nha / "giong.wav"))
        doan = V.chia_doan(words, dong)
        canh, can = V.len_canh({**sp, "ve_ai": False, "kieu": "mem"}, doan, words)
        print(f"Dài {dai:.1f} giây\n{V.loi_doan(doan, words)}")
        for i, c in enumerate(canh):
            print(i + 1, json.dumps(c, ensure_ascii=False))
        print("VE", can)
        ve = V.ve_them(can, nha / "ve")
        (nha / "viec.json").write_text(json.dumps({**sp, "tieu_de": r["tieu_de"], "suc_khoe": r["suc_khoe"], "dong": r["dong"], "canh": canh, "ve": {a: Path(b).name for a, b in ve.items()}}, ensure_ascii=False), encoding="utf-8")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for f in [nha / "viec.json", *(nha / "giong").glob("*.mp3"), *(nha / "ve").glob("*.png")]:
                z.write(f, f.relative_to(nha))
        chu = base64.b64encode(buf.getvalue()).decode()
        print(f"ZIP_BEGIN {k}")
        for i in range(0, len(chu), 4000):
            print(chu[i:i + 4000])
        print("ZIP_END", flush=True)
        print("bài đăng:", V.bai_dang({"title": r["tieu_de"], "ban_hang": sp, "shots": [{"text": V.hien(x["cau"])} for x in r["dong"]]}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
