"""Đo tốc độ đọc giọng khi chia cho nhiều tiến trình: python thu_giong.py <thư mục ra> [số câu] [cách chia...]. In số giây cho từng cách chia."""
import os
import shutil
import sys
import time

import giong_that

T = ["Sáng thứ hai, Minh bước vào văn phòng và thấy bàn làm việc của mình trống trơn.",
     "Anh hỏi đồng nghiệp bên cạnh, nhưng cô ấy nhìn anh như nhìn một người lạ.",
     "Chiếc máy tính, chậu cây, cả tấm ảnh gia đình đều biến mất.",
     "Nhưng tấm thẻ nhân viên trong túi áo anh cũng đã đổi thành tên người khác."]

if __name__ == "__main__":
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 48
    story = {"characters": [], "shots": [{"voice_text": T[i % 4], "emotion": "normal"} for i in range(n)]}
    for way in sys.argv[3:] or ["1x4", "1x8", "1x12", "3x4"]:  # số tiến trình x số luồng mỗi tiến trình
        procs, threads = map(int, way.split("x"))
        os.environ.update(GIONG_TIEN_TRINH=str(procs), GIONG_LUONG=str(threads))
        shutil.rmtree(sys.argv[1], ignore_errors=True)
        t = time.time()
        giong_that.read_story(story, "quangminh", os.path.abspath(sys.argv[1]))
        print(f"KETQUA giong {procs} tien trinh x {threads} luong: {time.time() - t:.0f}s cho {n} cau", flush=True)
    shutil.rmtree(sys.argv[1], ignore_errors=True)
