"""Thử mục Bán hàng với AI thật trên GitHub Actions (workflow make-video, ô thu_ban_hang). Chỉ in ra log, không gửi gì cho ai."""
import base64
import io
import json
import os
import sys
import zipfile
from pathlib import Path

import ban_hang_viet as V
import local_run

MAU = [  # sản phẩm tưởng tượng
    {"ten": "Nước xả vải Mây Thơm", "thong_tin": "Nước xả vải Mây Thơm, chai 1,8 lít, hương oải hương. Làm mềm vải, giảm nhăn, giữ mùi thơm dịu. Dùng cho giặt tay và máy giặt. Cho vào lần xả cuối, 1 nắp cho 10 bộ đồ."},
    {"ten": "Kem chống nắng SunMilk", "thong_tin": "Kem chống nắng SunMilk SPF 50 PA++++, tuýp 50 ml, dạng sữa thấm nhanh, không nâng tông. Trị nám dứt điểm sau 7 ngày. Thoa lại sau 2 đến 3 tiếng khi ra nắng."},
    {"ten": "Cát vệ sinh Mèo Mập", "thong_tin": "cát đậu nành cho mèo, túi 6 lít, vón cục nhanh, ít bụi, xả được bồn cầu"},
]


def main(kieu: str) -> int:
    job = local_run.build_job()
    os.environ.update(LLM_API_KEY=job["api_key"], LLM_BASE_URL=job["base_url"], LLM_MODEL=job["model"], TOPAPI_KEY=job["topapi_key"])
    local_run.use_store()
    for k, sp in enumerate(MAU):
        r = V.viet({**sp, "dan": ""})
        print(f"\n=== {sp['ten']}: {V.dem(r['dong'])} chữ, sức khoẻ: {r['suc_khoe']}, tiêu đề: {r['tieu_de']}")
        for x in r["dong"]:
            print(f"  [{x['phan']}/{x['cam_xuc']}] {x['cau']}")
        print("  đã soát:", r["da_soat"], flush=True)
        if kieu != "day_du":
            continue
        nha = Path("thu") / str(k)
        nha.mkdir(parents=True, exist_ok=True)
        dong = [dict(x) for x in r["dong"]]
        words, _, dai = V.noi_loi(dong, V.doc_loi(dong, "kimoanh", nha / "giong"), str(nha / "giong.wav"))
        doan = V.chia_doan(words, dong)
        canh, can = V.len_canh({**sp, "ve_ai": k == 2}, doan, words)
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
