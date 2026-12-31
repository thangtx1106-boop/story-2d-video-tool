"""Thử tạm: soạn gói bằng giọng giả rồi cho may_windows.Job dựng, chạy trên Windows thật."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
T = Path(os.environ["MAY_DIR"]); T.mkdir(parents=True, exist_ok=True)
os.environ["DATA_DIR"] = str(T / "data")
import ban_hang_viet as V
import may_windows as M
from PIL import Image, ImageDraw
im = Image.new("RGBA", (700, 420)); ImageDraw.Draw(im).rounded_rectangle((20, 60, 680, 360), 90, fill=(70, 80, 95, 255)); im.save(T / "a.png")
D = [("mo", "Đêm qua bạn ngủ, còn cái cổ thì tăng ca."), ("nguyen_nhan", "Gối xẹp làm ông cai, vừa tắt đèn đã bỏ về."), ("san_pham", "Rồi mời anh trực đêm, Gối vải lưới.")]
K = {"vai": {"chinh": {"loai": "nguoi", "kieu": "nam"}, "goi": {"loai": "goi", "ten": "Gối xẹp", "do": ["mu_bao_hiem"]}}, "vai_sp": "bao_ve", "canh": [
    dict(so=1, man="nam_ngu", ai=[dict(vai="chinh", mood="dau"), "goi"], luc="cái cổ"), dict(so=2, man="am_muu", nen="dem", bien="Công trường", ai=[dict(vai="goi", mood="gian")]),
    dict(so=3, man="cuu", nen="dem", bien="Công trường", ai=["goi"], luc="trực đêm")]}
def doc(dong, giong, kho):
    kho.mkdir(parents=True, exist_ok=True); out = []
    for i in range(len(dong)):
        f = str(kho / f"{i}.mp3"); subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=300:d=2", f], check=True); out.append(f)
    return out
V.doc_loi, V._ask = doc, lambda *a: json.loads(json.dumps(K))
V._do_to = lambda raw, sr: [.5] * (len(raw) * 100 // sr)   # phần này chỉ VPS chạy
v = dict(thu_muc=str(T / "sp"), ra="", ten="Gối", thong_tin="Gối vải lưới", tieu_de="Gối thử", dong=[dict(phan=p, cau=c, cam_xuc="normal") for p, c in D], giong="adam", kieu="truyen", nhac="off", nguoi="nam", suc_khoe=True, anh=[dict(file=str(T / "a.png"), khung=False)])
(T / "sp").mkdir(exist_ok=True)
V.lam(v, str(T / "goi.zip"))
class Vps:
    xong = None
    def call(self, p, data=None, method="POST", **k):
        if p == "goi" and method == "GET":
            return type("R", (), {"content": (T / "goi.zip").read_bytes()})
        if p == "xong":
            Vps.xong = data
        return {"co": True, "go": True}
    def send(self, kind, name, path):
        shutil.copy(path, T / f"{kind}.mp4")
class Kho:
    def push(self, *a): pass
    pull = push
t = time.time(); j = M.Job(Vps(), Kho(), {"vid": "1", "env": {}, "script": {"title": "Gối thử"}, "goi": True}, True); j.thread.join(900)
print((T / "log-video-gan-nhat.txt").read_text(encoding="utf-8")[-2500:]); print("XONG", Vps.xong, round(time.time() - t), "s")
print("CON LAI", list(M.WORK.glob("*")))
assert Vps.xong["rc"] == 0 and (T / "full.mp4").stat().st_size > 100000
subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,duration,width", "-of", "csv", str(T / "full.mp4")], check=True)
