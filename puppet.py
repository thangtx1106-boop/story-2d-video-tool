"""Khớp xương cho nhân vật ảnh AI: tay, chân, đầu cử động thật từ những ảnh đã có, không phải vẽ thêm ảnh nào.

- Dáng đứng: tách hai tay khỏi thân, gập ở vai và khuỷu (vẫy, chỉ, giơ tay, giải thích khi nói).
- Dáng đi: tách tay, bỏ chân trong ảnh, thay bằng chân có khớp hông, gối nên bước đi và chạy thật.
- Các dáng khác (ngồi, gõ máy, gọi điện...): uốn mềm ảnh, gồm đầu gật và nghiêng, thở, bàn tay nhúc nhích.
- Dáng nào nhìn thẳng cũng chớp mắt, nhép miệng theo giọng.

Tự tìm vai, tay, chân, mắt trong ảnh. Không tìm được phần nào thì phần đó đứng yên chứ không làm hỏng hình.
"""
import math

import cv2
import numpy as np

INK = (24, 22, 26)
K_INK = 0.0052  # độ dày viền đen so với chiều cao nhân vật


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def smooth(k):
    k = clamp(k)
    return k * k * (3 - 2 * k)


def _disc(shape, c, r):
    m = np.zeros(shape[:2], np.uint8)
    cv2.circle(m, (int(round(c[0])), int(round(c[1]))), max(1, int(round(r))), 255, -1, cv2.LINE_AA)
    return m


def _kernel(r):
    r = max(1, int(round(r)))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def _erode(alpha, r):
    """Co mặt nạ vào r điểm ảnh; mép ảnh cũng tính là mép hình."""
    return cv2.erode(cv2.copyMakeBorder(alpha, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0), _kernel(r))[1:-1, 1:-1]


def _premul(rgba):
    a = rgba[..., 3:4].astype(np.uint16)
    out = rgba.copy()
    out[..., :3] = (rgba[..., :3].astype(np.uint16) * a + 127) // 255
    return out


def _over(dst, src, x=0, y=0):
    """Chồng src (đã nhân alpha) lên dst (đã nhân alpha) tại (x, y), sửa ngay trong dst."""
    h, w = src.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if x1 <= x0 or y1 <= y0:
        return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    d = dst[y0:y1, x0:x1]
    inv = cv2.merge([255 - s[..., 3]] * 4)
    cv2.add(cv2.multiply(d, inv, scale=1 / 255), s, dst=d)


# --------------------------------------------------------------------------- tìm các bộ phận trong ảnh

def blend(world, img, x, y):
    """Dán ảnh (đã nhân alpha) lên khung PIL RGB."""
    from PIL import Image

    bx, by, bw, bh = cv2.boundingRect(img[..., 3])
    img, x, y = img[by:by + bh, bx:bx + bw], x + bx, y + by
    x0, y0, x1, y1 = max(0, x), max(0, y), min(world.width, x + bw), min(world.height, y + bh)
    if x1 <= x0 or y1 <= y0:
        return
    s = img[y0 - y:y1 - y, x0 - x:x1 - x]
    d = np.asarray(world.crop((x0, y0, x1, y1)))
    inv = cv2.merge([255 - s[..., 3]] * 3)
    world.paste(Image.fromarray(cv2.add(cv2.multiply(d, inv, scale=1 / 255), s[..., :3])), (x0, y0))


def _neck_row(al):
    widths = (al > 100).sum(1).astype(np.float32)
    h = al.shape[0]
    a, b = int(h * 0.25), int(h * 0.45)
    return a + int(np.argmin(cv2.blur(widths[a:b].reshape(-1, 1), (1, 5)).ravel()))


def find_eyes(rgba):
    """Hai mắt (tâm x, tâm y, nửa rộng, nửa cao) trong phần đầu của ảnh nhìn thẳng, hoặc None."""
    h, w = rgba.shape[:2]
    top = rgba[: int(h * 0.42)]
    lum = top[..., :3].max(-1)
    dark = ((lum < 75) & (top[..., 3] > 200)).astype(np.uint8)
    n, _, st, ce = cv2.connectedComponentsWithStats(dark, connectivity=4)
    unit = h if h > w * 0.8 else w
    cand = []
    for i in range(1, n):
        x, y, bw, bh, area = st[i]
        if not (unit * 0.010 < bw < unit * 0.075 and unit * 0.010 < bh < unit * 0.06 and area > 0.45 * bw * bh):
            continue
        ring = top[max(0, y - 5):y + bh + 5, max(0, x - 5):x + bw + 5]
        mask = (ring[..., :3].max(-1) > 130) & (ring[..., 3] > 200)
        if mask.mean() < 0.22:  # quanh mắt phải là da
            continue
        cand.append((ce[i][0], ce[i][1], bw / 2, bh / 2, area))
    best = None
    for i, a in enumerate(cand):
        for b in cand[i + 1:]:
            l, r = (a, b) if a[0] < b[0] else (b, a)
            d = r[0] - l[0]
            if not unit * 0.05 < d < unit * 0.2 or abs(l[1] - r[1]) > d * 0.3:
                continue
            if max(l[4], r[4]) > 2.6 * min(l[4], r[4]):
                continue
            score = l[4] + r[4] - abs(l[1] - r[1]) * 12 + (l[3] / l[2] + r[3] / r[2]) * unit * 0.1
            if best is None or score > best[0]:
                best = (score, l[:4], r[:4])
    if best:
        return [best[1], best[2]]
    # tóc che một mắt: nhận một mắt nếu chỉ có đúng một ứng viên tròn trịa ở nửa dưới của đầu
    one = [c for c in cand if c[1] > h * 0.14 and 0.6 < c[3] / c[2] < 1.7 and c[4] > unit * unit * 0.0003]
    return [one[0][:4]] if len(one) == 1 else None


def _skin_near(rgba, x, y, r):
    """Màu da quanh một điểm (điểm sáng, ít xám nhất)."""
    h, w = rgba.shape[:2]
    p = rgba[max(0, int(y - r)):int(y + r) + 1, max(0, int(x - r)):int(x + r) + 1].reshape(-1, 4)
    p = p[(p[:, 3] > 200) & (p[:, :3].max(1) > 150)]
    return np.median(p[:, :3], axis=0) if len(p) > 20 else None


def close_eyes(rgba, eyes):
    """Bản nhắm mắt của ảnh."""
    out = rgba.copy()
    done = False
    for x, y, rx, ry in eyes or []:
        skin = _skin_near(rgba, x, y, max(rx, ry) * 1.9)
        if skin is None:
            continue
        c = tuple(int(v) for v in skin) + (255,)
        cv2.ellipse(out, (int(x), int(y)), (int(rx + 3), int(ry + 3)), 0, 0, 360, c, -1, cv2.LINE_AA)
        cv2.ellipse(out, (int(x), int(y - ry * 0.1)), (int(rx * 1.15 + 2), int(ry * 0.5 + 1)), 0, 15, 165, INK + (255,),
                    max(3, int(rgba.shape[0] * 0.0045)), cv2.LINE_AA)
        done = True
    return out if done else rgba


def cut_arm(rgba):
    """Tách cánh tay bên TRÁI ảnh. Trả về (mặt nạ tay, vai, đầu bàn tay, bề rộng tay) hoặc None nếu đường cắt không
    đi theo viền đen được (tay lẫn vào váy, tóc che)."""
    tries = [t for t in (_cut_arm(rgba, m) for m in (0.078, 0.064, 0.05)) if t]
    best = min(tries, key=lambda t: t[1], default=None)
    return best[0] if best and best[1] < 0.2 else None


def _cut_arm(rgba, mid):
    al = rgba[..., 3]
    h, w = al.shape
    solid = al > 100
    neck = _neck_row(al)
    out = np.where(solid.any(1), solid.argmax(1), w).astype(np.float32)  # mép ngoài từng hàng
    # Đầu bàn tay: chỗ mép ngoài thụt mạnh vào trong
    a, b, step = int(h * 0.52), int(h * 0.76), max(4, int(h * 0.012))
    jump = np.array([out[y + step] - out[y] for y in range(a, b)])
    tip = a + int(np.argmax(jump)) + step // 2
    if jump.max() < h * 0.012:
        return None
    # Hàng vai: từ cổ xuống tới chỗ thân rộng gần bằng dưới nách
    ref = np.median(out[int(h * 0.44):int(h * 0.5)])
    centre = w / 2 if neck >= h else float(np.mean(np.nonzero(solid[neck])[0]))
    sh = next((y for y in range(neck, int(h * 0.5)) if out[y] < centre - (centre - ref) * 0.72), None)
    if sh is None:
        return None
    lo, hi, mid = int(h * 0.035), int(h * 0.16), h * mid
    lum = rgba[..., :3].max(-1).astype(np.float32)
    cost = np.where(solid, np.minimum(lum, 150), 0.0)
    # Đường cắt ít "tốn" nhất đi theo viền đen giữa tay và thân, từ bàn tay lên vai
    rows = list(range(tip, sh, -1))
    n = hi - lo
    acc = np.zeros((len(rows), n), np.float32)
    back = np.zeros((len(rows), n), np.int32)
    base = np.array([min(out[y], w - hi - 1) for y in rows])
    # gần vai mép ngoài vòng vào cổ: giữ đường cắt thẳng lên, đừng lấn vào ngực
    arm_x = float(np.median(out[sh + int(h * 0.07):sh + int(h * 0.12)]))
    base = np.array([min(b, arm_x) if y < sh + h * 0.12 else b for y, b in zip(rows, base)])
    base = cv2.blur(base.reshape(-1, 1).astype(np.float32), (1, 9)).ravel().astype(int)
    off = np.arange(n)
    for i, y in enumerate(rows):
        c = cost[y, np.clip(base[i] + lo + off, 0, w - 1)] + np.abs(off + lo - mid) * (
            0.15 if y > tip - h * 0.1 else 0.9 if y > sh + h * 0.12 else 2.0)
        if y <= sh + h * 0.12:  # ở vai không lấn vào ngực
            c = c + np.where(off + lo > h * 0.086, 300, 0)
        if i == 0:
            acc[0] = c
            continue
        shift = base[i] - base[i - 1]
        best, arg = np.full(n, 1e9, np.float32), np.zeros(n, np.int32)
        for d in (-2, -1, 0, 1, 2):
            src = off + shift + d
            ok = (src >= 0) & (src < n)
            v = np.where(ok, acc[i - 1][np.clip(src, 0, n - 1)] + abs(d) * 6, 1e9)
            take = v < best
            best, arg = np.where(take, v, best), np.where(take, src, arg)
        best = np.where(best > 1e8, acc[i - 1].min() + 400, best)
        acc[i], back[i] = c + best, np.clip(arg, 0, n - 1)
    seam = {}
    j = int(np.argmin(acc[-1]))
    for i in range(len(rows) - 1, -1, -1):
        seam[rows[i]] = base[i] + lo + j
        j = back[i][j]
    mask = np.zeros((h, w), np.uint8)
    for y, x in seam.items():
        mask[y, :max(0, x)] = 255
    mask[tip:min(h, tip + int(h * 0.02))] = 0
    ys = np.array(rows)
    wid = float(np.median([seam[y] - out[y] for y in rows[len(rows) // 4: len(rows) * 3 // 4]]))
    top = sh + int(wid * 0.55)
    pivot = (out[min(h - 1, top)] + wid * 0.55, float(top))
    mask[:int(pivot[1])] = 0
    mask = cv2.max(mask, cv2.bitwise_and(_disc((h, w), pivot, wid * 0.5), al))
    mask = cv2.bitwise_and(mask, al)
    n_, lab, st, _ = cv2.connectedComponentsWithStats((mask > 100).astype(np.uint8))
    if n_ < 2:
        return None
    mask[lab != 1 + int(np.argmax(st[1:, 4]))] = 0
    band = np.nonzero(mask[tip - int(h * 0.03):tip + 1] > 100)[1]
    if len(band) < 10 or tip - sh < h * 0.15:
        return None
    low = [y for y in rows if y > pivot[1] + h * 0.07]
    miss = np.mean([cost[y, max(0, seam[y] - 3):seam[y] + 4].min() > 80 for y in low]) if low else 1.0
    return (mask, pivot, (float(band.mean()), float(tip)), wid), float(miss)


# --------------------------------------------------------------------------- khúc tay, chân hai khớp

class Limb:
    """Một tay hoặc chân: hai khúc nối ở khuỷu/gối. Bỏ viền cũ, ghép xong mới tô lại viền nên gập góc nào cũng liền."""

    def __init__(self, rgba, mask, p, q, wid, joint=0.48, ink_h=990):
        ys, xs = np.nonzero(mask > 20)
        pad = 4
        x0, x1 = max(0, xs.min() - pad), min(rgba.shape[1], xs.max() + pad + 1)
        y0, y1 = max(0, ys.min() - pad), min(rgba.shape[0], ys.max() + pad + 1)
        img, m = rgba[y0:y1, x0:x1].copy(), mask[y0:y1, x0:x1]
        img[..., 3] = m
        self.ink = max(3.0, ink_h * K_INK)
        band = cv2.subtract(cv2.dilate(m, _kernel(2)), _erode(m, self.ink + 1))
        dark = ((img[..., :3].max(-1) < 95) | (m < 200)) & (band > 60)
        img[..., :3] = cv2.inpaint(img[..., :3], dark.astype(np.uint8) * 255, 4, cv2.INPAINT_TELEA)
        self.p = (p[0] - x0, p[1] - y0)
        self.q = (q[0] - x0, q[1] - y0)
        self.len = math.hypot(q[0] - p[0], q[1] - p[1])
        self.rest = math.atan2(q[0] - p[0], q[1] - p[1])  # 0 = thẳng xuống, dương = sang phải
        self.e = (self.p[0] + (self.q[0] - self.p[0]) * joint, self.p[1] + (self.q[1] - self.p[1]) * joint)
        self.l1, self.l2, self.wid = self.len * joint, self.len * (1 - joint), wid
        ux, uy = (self.q[0] - self.p[0]) / self.len, (self.q[1] - self.p[1]) / self.len
        yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]]
        v = (xx - self.e[0]) * ux + (yy - self.e[1]) * uy
        row = m[int(clamp(self.e[1], 0, m.shape[0] - 1))]
        r = max(4.0, (row > 100).sum() * abs(uy) / 2)
        cx = np.nonzero(row > 100)[0].mean() if (row > 100).any() else self.e[0]
        disc = _disc(img.shape, (cx, self.e[1]), r)
        self.e = (float(cx), self.e[1])
        side = lambda s: np.clip(127 - s * v * 200, 0, 255).astype(np.uint8)  # noqa: E731
        self.parts = []
        for s in (1, -1):
            pm = cv2.min(m, cv2.max(side(s), disc))
            part = img.copy()
            part[..., 3] = pm
            self.parts.append(_premul(part))

    def draw(self, canvas, at, a1, a2, k=1.0, flip=1, no_ink=None, stretch=1.0):
        """Vẽ lên canvas: gốc đặt tại `at`; a1, a2 = góc tuyệt đối (radian) của hai khúc so với hướng thẳng xuống."""
        e2 = (at[0] + math.sin(a1) * self.l1 * k * stretch, at[1] + math.cos(a1) * self.l1 * k * stretch)
        q2 = (e2[0] + math.sin(a2) * self.l2 * k * stretch, e2[1] + math.cos(a2) * self.l2 * k * stretch)
        r = self.wid * k * 1.3 + 14
        x0, x1 = int(min(at[0], e2[0], q2[0]) - r), int(max(at[0], e2[0], q2[0]) + r)
        y0, y1 = int(min(at[1], e2[1], q2[1]) - r), int(max(at[1], e2[1], q2[1]) + r)
        size = (x1 - x0, y1 - y0)
        layer = None
        for part, src, dst, ang, base in ((self.parts[0], self.p, at, a1, self._ang(self.p, self.e)),
                                          (self.parts[1], self.e, e2, a2, self._ang(self.e, self.q))):
            t = base - ang
            c, s = math.cos(t) * k, math.sin(t) * k
            m = np.array([[c, -s, dst[0] - x0 - c * src[0] + s * src[1]], [s, c, dst[1] - y0 - s * src[0] - c * src[1]]])
            img = cv2.warpAffine(part, m, size, flags=cv2.INTER_LINEAR)
            if layer is None:
                layer = img
            else:
                _over(layer, img)
        al = layer[..., 3]
        edge = cv2.subtract(al, _erode(al, self.ink * k))
        if no_ink is not None:  # ở vai: không tô viền chỗ tay nằm trên thân
            shoulder = _disc(edge.shape, (at[0] - x0, at[1] - y0), self.wid * k * 0.62)
            edge = cv2.multiply(edge, cv2.subtract(255, cv2.min(shoulder, _crop(no_ink, x0, y0, *size))), scale=1 / 255)
        _over(layer, cv2.merge([cv2.multiply(edge, np.full_like(edge, c), scale=1 / 255) for c in INK] + [edge]))
        _over(canvas, layer, x0, y0)
        return e2, q2

    @staticmethod
    def _ang(p, q):
        return math.atan2(q[0] - p[0], q[1] - p[1])


def _crop(a, x, y, w, h):
    out = np.zeros((h, w), a.dtype)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(a.shape[1], x + w), min(a.shape[0], y + h)
    if x1 > x0 and y1 > y0:
        out[y0 - y:y1 - y, x0 - x:x1 - x] = a[y0:y1, x0:x1]
    return out


def _mirror(res, w):
    mask, p, q, wid = res
    return mask[:, ::-1].copy(), (w - 1 - p[0], p[1]), (w - 1 - q[0], q[1]), wid


def split_arms(rgba):
    """(thân không tay, tay trái, tay phải); tay nào không tách được thì là None và vẫn nằm trên thân."""
    h, w = rgba.shape[:2]
    found = [cut_arm(rgba), cut_arm(rgba[:, ::-1])]
    if found[1]:
        found[1] = _mirror(found[1], w)
    body = rgba.copy()
    limbs = []
    for res in found:
        if not res:
            limbs.append(None)
            continue
        mask, p, q, wid = res
        limb = Limb(rgba, mask, p, q, wid, ink_h=h)
        limb.at = p
        limbs.append(limb)
        gone = cv2.subtract(mask, _disc((h, w), p, wid * 0.5))
        gone = cv2.dilate(gone, _kernel(1))
        body[..., 3] = cv2.min(body[..., 3], 255 - gone)
    if any(found):  # bỏ mẩu vụn, tô viền chỗ vừa cắt
        n, lab, st, _ = cv2.connectedComponentsWithStats((body[..., 3] > 60).astype(np.uint8))
        keep = 1 + int(np.argmax(st[1:, 4]))
        body[..., 3] = np.where(cv2.dilate((lab == keep).astype(np.uint8), _kernel(2)) > 0, body[..., 3], 0)
        new = cv2.subtract(rgba[..., 3], body[..., 3])
        near = cv2.dilate(new, _kernel(h * K_INK + 1))
        edge = cv2.min(near, cv2.subtract(body[..., 3], _erode(body[..., 3], h * K_INK)))
        for res in found:
            if res:
                edge = cv2.subtract(edge, _disc((h, w), res[1], res[3] * 0.5))
        k = edge[..., None].astype(np.float32) / 255
        body[..., :3] = (body[..., :3] * (1 - k) + np.array(INK) * k).astype(np.uint8)
    return body, limbs[0], limbs[1]


def leg_from_stand(rgba):
    """Chân có khớp gối lấy từ dáng đứng: (Limb, màu áo sát gấu, màu chân sát gấu, hàng gấu áo) hoặc None."""
    al = rgba[..., 3] > 100
    h, w = al.shape
    y0 = int(h * 0.87)

    def runs(y):
        d = np.diff(np.concatenate([[0], al[y].astype(np.int8), [0]]))
        return [(a, b) for a, b in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]) if b - a > h * 0.018]
    rr = runs(y0)
    if len(rr) != 2:
        return None
    (a, b), _ = rr
    x = (a + b) // 2
    col = lambda y: np.median(rgba[y, max(0, x - 6):x + 7, :3].astype(np.float32), axis=0)  # noqa: E731
    leg_c = np.median([col(y) for y in range(int(h * 0.76), int(h * 0.86))], axis=0)
    if np.abs(col(int(h * 0.86)) - leg_c).max() > 40:
        leg_c = np.median([col(y) for y in range(int(h * 0.83), int(h * 0.87))], axis=0)
    hem, miss, skirt = None, 0, False
    for y in range(int(h * 0.85), int(h * 0.45), -1):
        c = col(y)
        if leg_c.max() > 110 and c.max() < 70 and y < h * 0.84 and np.abs(col(y - int(h * 0.02)) - leg_c).max() > 9:
            hem, skirt = y, True  # váy cùng tông với da: nhận ra nhờ nét viền đen ở gấu
            break
        miss = miss + 1 if np.abs(c - leg_c).max() > 26 else 0
        if miss > h * 0.03:
            hem = y + miss
            break
    if hem is None:
        return None
    coat_c = np.median([col(y) for y in range(hem - int(h * 0.055), hem - int(h * 0.02))], axis=0)
    # cổ chân: chỗ bàn chân bắt đầu loe ra
    foot = next((y for y in range(int(h * 0.88), int(h * 0.98)) if runs(y) and
                 (runs(y)[0][1] - runs(y)[0][0]) > (b - a) * 1.22), int(h * 0.945))
    foot = min(foot, int(h * 0.95))
    mid = (rr[0][1] + rr[1][0]) // 2
    img = rgba.copy()
    m = np.zeros((h, w), np.uint8)
    xl = max(0, a - int(h * 0.008))  # không lấy nhầm bàn tay buông cạnh đùi
    m[hem + 4:foot, xl:mid] = rgba[hem + 4:foot, xl:mid, 3]
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, _kernel(h * 0.014))  # bỏ mẩu ngón tay dính vào
    top = hem + int(h * (0.045 if skirt else 0.036))
    up = int(h * 0.09)  # kéo dài lên trên, phần này nằm khuất sau áo
    t0 = max(0, top - up)
    img[t0:top], m[t0:top] = img[top], m[top]
    row = np.nonzero(m[top] > 100)[0]
    if not len(row):
        return None
    p, q = (float(row.mean()), float(t0 + (row[-1] - row[0]) / 2)), (float(x), float(foot))
    return Limb(img, m, p, q, float(row[-1] - row[0]), joint=0.5, ink_h=h), coat_c, leg_c, hem


def side_foot(rgba):
    """Bàn chân nhìn ngang, đế đã đặt phẳng, lấy từ bàn chân trước của dáng đi: (ảnh, cổ chân) hoặc None."""
    al = rgba[..., 3]
    h, w = al.shape
    for top in (0.8, 0.83, 0.86, 0.89):  # hạ dần tới chỗ hai chân rời nhau
        m = (al > 100).astype(np.uint8)
        m[: int(h * top)] = 0
        n, lab, st, ce = cv2.connectedComponentsWithStats(m)
        big = [i for i in range(1, n) if st[i][4] > h * h * 0.002]
        if len(big) >= 2:
            break
    else:
        return None
    i = max(big, key=lambda j: ce[j][0])
    pts = np.column_stack(np.nonzero(lab == i)[::-1]).astype(np.int32)
    best = None
    cx, cy = pts.mean(0)
    for eps in (0.008, 0.014, 0.022):  # đế cong (chân trần): đơn giản hoá thêm cho tới khi ra một cạnh dài
        hull = cv2.approxPolyDP(cv2.convexHull(pts), h * eps, True)[:, 0].astype(np.float32)
        for a, b in zip(hull, np.roll(hull, -1, axis=0)):
            l, r = (a, b) if a[0] < b[0] else (b, a)
            ln, ang = math.hypot(*(r - l)), math.atan2(r[1] - l[1], r[0] - l[0])
            below = (l[1] + r[1]) / 2 > cy
            if below and -1.0 < ang < 0.35 and (best is None or ln > best[0]):
                best = (ln, ang, l, r)
        if best and best[0] > h * 0.055:
            break
    if best is None or best[0] < h * 0.055:
        return None
    ln, ang, l, r = best
    size = int(h * 0.3)
    c, s = math.cos(-ang), math.sin(-ang)
    mt = np.array([[c, -s, size * 0.3 - c * l[0] + s * l[1]], [s, c, size * 0.7 - s * l[0] - c * l[1]]])
    src = rgba.copy()
    src[..., 3] = np.where(lab == i, al, 0)
    foot = cv2.warpAffine(_premul(src), mt, (size, size), flags=cv2.INTER_LINEAR)
    base = int(size * 0.7) + 2
    cut = base - int(h * 0.050)
    foot[:cut] = 0
    t = max(3, int(h * K_INK))
    foot[cut:cut + t, :, :3] = (np.array(INK) * (foot[cut:cut + t, :, 3:] / 255.0)).astype(np.uint8)
    xs = np.nonzero((foot[..., 3] > 100).any(0))[0]
    if not len(xs):
        return None
    return foot, (float(xs[0] + (xs[-1] - xs[0]) * 0.30), float(base - h * 0.044))


# --------------------------------------------------------------------------- nhân vật

class Sprite:
    """Một ảnh tư thế kèm những gì tìm được trong đó."""

    def __init__(self, img, pose):
        self.rgba = np.array(img.convert("RGBA"))
        c = self.rgba[..., :3].astype(np.int16)  # xoá vệt hồng sót lại của nền lúc tách (khe giữa tay và thân)
        pink = (c[..., 0] - c[..., 1] > 38) & (c[..., 2] - c[..., 1] > 38) & (np.abs(c[..., 0] - c[..., 2]) < 70)
        if 0 < pink.sum() < 0.012 * pink.size:  # nhiều hơn thì là quần áo màu hồng, tím
            self.rgba[..., 3][cv2.dilate(pink.astype(np.uint8), _kernel(1)) > 0] = 0
        self.pose = pose
        self.h, self.w = self.rgba.shape[:2]
        self.eyes = find_eyes(self.rgba) if pose != "lie" else None
        self.neck = _neck_row(self.rgba[..., 3])
        cols = np.nonzero(self.rgba[: max(1, self.h // 8), :, 3].max(0) > 100)[0]
        self.hx = float(cols.mean()) if len(cols) else self.w / 2
        self.cache = {}
        self._hands = None

    @property
    def hands(self):
        """Tâm hai bàn tay (vùng màu da dưới cổ), tay to trước. Rỗng nếu không thấy."""
        if self._hands is None:
            self._hands = []
            e = (self.eyes or [None])[0]
            skin = _skin_near(self.rgba, e[0], e[1], self.h * 0.04) if e else None
            if skin is not None:
                m = (np.abs(self.rgba[..., :3].astype(np.int16) - skin).max(-1) < 26) & (self.rgba[..., 3] > 200)
                m[: int(self.neck + self.h * 0.06)] = 0
                m[int(self.h * 0.8):] = 0
                m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, _kernel(self.h * 0.006))
                n, _, st, ce = cv2.connectedComponentsWithStats(m)
                big = sorted((i for i in range(1, n) if st[i][4] > self.h ** 2 * 0.0007), key=lambda i: -st[i][4])[:2]
                self._hands = [(float(ce[i][0]), float(ce[i][1])) for i in big]
        return self._hands

    def variant(self, img, blink, mouth, patch):
        """Ảnh đã nhân alpha, có thể nhắm mắt / mở miệng."""
        key = (blink, mouth)
        if key not in self.cache:
            out = img
            if mouth and patch is not None:
                out = paste_mouth(out, self, patch, mouth)
            if blink:
                out = close_eyes(out, self.eyes)
            self.cache[key] = _premul(out)
        return self.cache[key]


def mouth_patch(stand, talk):
    """Miệng mở cắt từ ảnh nói: (ảnh RGBA, toạ độ theo mắt). None nếu không so được hai ảnh."""
    if talk is None:
        return None
    if len(stand.eyes or ()) < 2 or len(talk.eyes or ()) < 2:
        if talk.rgba.shape != stand.rgba.shape:
            return None
        hh = stand.neck  # hai ảnh khớp nhau từng điểm: lấy chỗ khác nhau lớn nhất ở nửa dưới khuôn mặt
        diff = np.abs(talk.rgba[:hh, :, :3].astype(np.int16) - stand.rgba[:hh, :, :3]).max(-1)
        diff[: int(hh * 0.5)] = 0
        chg = cv2.morphologyEx((diff > 45).astype(np.uint8), cv2.MORPH_OPEN, _kernel(1))
        n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(chg, _kernel(4)))
        if n < 2:
            return None
        x, y, bw, bh, _ = st[1 + int(np.argmax(st[1:, 4]))]
        return {"img": talk.rgba[y:y + bh, x:x + bw].copy(), "abs": (x, y)} if bw < stand.w * 0.4 else None
    (l, r) = talk.eyes
    d = r[0] - l[0]
    mx, my = (l[0] + r[0]) / 2, (l[1] + r[1]) / 2
    x0, x1, y0, y1 = int(mx - d * 0.62), int(mx + d * 0.62), int(my + d * 0.32), int(my + d * 1.25)
    crop = talk.rgba[y0:y1, x0:x1].copy()
    if crop.size == 0 or crop.shape[0] < 12:
        return None
    # chỉ lấy vùng đổi so với miệng ngậm
    k = d / (stand.eyes[1][0] - stand.eyes[0][0])
    sx, sy = (stand.eyes[0][0] + stand.eyes[1][0]) / 2, (stand.eyes[0][1] + stand.eyes[1][1]) / 2
    m = np.array([[k, 0, mx - x0 - k * sx], [0, k, my - y0 - k * sy]])
    ref = cv2.warpAffine(stand.rgba, m, (crop.shape[1], crop.shape[0]), flags=cv2.INTER_LINEAR)
    diff = np.abs(crop[..., :3].astype(np.int16) - ref[..., :3]).max(-1)
    chg = cv2.morphologyEx(((diff > 45) & (crop[..., 3] > 200) & (ref[..., 3] > 200)).astype(np.uint8),
                           cv2.MORPH_OPEN, _kernel(1))
    n, lab, st, ce = cv2.connectedComponentsWithStats(cv2.dilate(chg, _kernel(4)))
    good = [i for i in range(1, n) if abs(ce[i][0] - (mx - x0)) < d * 0.35]
    if not good:
        return None
    i = max(good, key=lambda j: st[j][4])
    x, y, bw, bh, _ = st[i]
    if bw < d * 0.12 or bw > d * 0.95:
        return None
    pad = 3
    x, y, bw, bh = max(0, x - pad), max(0, y - pad), bw + 2 * pad, bh + 2 * pad
    out = crop[y:y + bh, x:x + bw]
    return {"img": out, "d": d, "dx": x0 + x + out.shape[1] / 2 - mx, "dy": y0 + y - my}


def paste_mouth(rgba, sp, patch, level):
    """Dán miệng mở vào ảnh có mắt; level 1 = hé, 2 = mở to."""
    src = patch["img"]
    if "abs" in patch:
        if sp.pose != "stand":
            return rgba
        out, (x, y) = rgba.copy(), patch["abs"]
        out[y:y + src.shape[0], x:x + src.shape[1], :3] = src[..., :3]
        return out
    if len(sp.eyes or ()) < 2:
        return rgba
    l, r = sp.eyes
    k = (r[0] - l[0]) / patch["d"]
    if not 0.75 < k < 1.3:
        return rgba
    w, h = max(4, int(src.shape[1] * k)), max(4, int(src.shape[0] * k))
    ang = math.atan2(r[1] - l[1], r[0] - l[0])
    mx, my = (l[0] + r[0]) / 2, (l[1] + r[1]) / 2
    cx, cy = patch["dx"] * k, patch["dy"] * k + h / 2
    x = int(mx + cx * math.cos(ang) - cy * math.sin(ang) - w / 2)
    y = int(my + cx * math.sin(ang) + cy * math.cos(ang) - h / 2)
    if x < 0 or y < 0 or x + w > rgba.shape[1] or y + h > rgba.shape[0]:
        return rgba
    im = cv2.resize(src, (w, h), interpolation=cv2.INTER_AREA)
    if level == 1:  # hé miệng: ép dẹt, phần còn lại lấp bằng màu da
        skin = _skin_near(src, src.shape[1] / 2, 1, src.shape[1] * 0.3)
        if skin is None:
            return rgba
        small = cv2.resize(src, (w, max(3, int(h * 0.62))), interpolation=cv2.INTER_AREA)
        im[..., :3] = skin
        o = (h - small.shape[0]) // 3
        im[o:o + small.shape[0]] = small
    fe = max(2, int(min(w, h) * 0.12))
    mask = np.zeros((h, w), np.float32)
    mask[fe:h - fe, fe:w - fe] = 1
    mask = cv2.blur(mask, (2 * fe + 1, 2 * fe + 1))[..., None]
    out = rgba.copy()
    roi = out[y:y + h, x:x + w, :3]
    out[y:y + h, x:x + w, :3] = (roi * (1 - mask) + im[..., :3] * mask).astype(np.uint8)
    return out


class Puppet:
    """Nhân vật dựng từ bộ ảnh tư thế {tên: ảnh RGBA}. draw() trả về (ảnh RGBA đã nhân alpha, x, y góc trái trên)."""

    def __init__(self, aiset):
        self.imgs = aiset
        self.sprites = {}
        self.stand = self.sprite("stand")
        talk = aiset.get("talk_merged") or aiset.get("talk")
        self.patch = mouth_patch(self.stand, Sprite(talk, "talk")) if talk is not None else None
        self._front, self._side = {}, None

    def sprite(self, name):
        if name not in self.sprites:
            self.sprites[name] = Sprite(self.imgs[name], name)
        return self.sprites[name]

    def front(self, name="stand"):
        """(thân, tay trái, tay phải) của một dáng nhìn thẳng."""
        if name not in self._front:
            sp = self.sprite(name)
            if name != "stand" and not any(self.front()[1:]):  # dáng đứng đã không tách được thì thôi
                self._front[name] = (sp.rgba, None, None)
                return self._front[name]
            try:
                self._front[name] = split_arms(sp.rgba)
            except (cv2.error, ValueError, IndexError):
                self._front[name] = (sp.rgba, None, None)
        return self._front[name]

    @property
    def side(self):
        """Bộ phận dáng đi, hoặc False nếu ảnh không tách được chân."""
        if self._side is None:
            try:
                self._side = self._build_side() or False
            except (cv2.error, ValueError, IndexError):
                self._side = False
        return self._side

    def _build_side(self):
        if "walk" not in self.imgs:
            return None
        leg = leg_from_stand(self.stand.rgba)
        sp = self.sprite("walk")
        foot = side_foot(sp.rgba)
        if not leg or not foot:
            return None
        limb, coat, legc, hem = leg
        src, h, w = sp.rgba, sp.h, sp.w
        cut = self._hem_row(src, coat, legc) or int(hem / self.stand.h * h)
        near, far = cut_arm(src), cut_arm(src[:, ::-1])
        if not near or not far:
            return None
        far = _mirror(far, w)
        nx = float(np.mean(np.nonzero(src[sp.neck, :, 3] > 100)[0]))
        up = cv2.max(near[0], far[0])[: int(near[2][1] - h * 0.08)] > 60
        if (src[: up.shape[0], :, :3].max(-1)[up] < 60).mean() > 0.3 and coat.max() > 90:  # tóc dài che tay: để tay yên
            body = src.copy()
            body[cut:, :, 3] = 0
            row = np.nonzero(body[cut - int(h * 0.02), :, 3] > 100)[0]
            hip = (float(clamp(row.mean(), nx - h * 0.04, nx + h * 0.04)), float(cut - h * 0.02))
            return {"body": body, "near": None, "far": None, "leg": limb, "foot": foot, "hip": hip, "cut": cut, "sp": sp}
        neck_w = min(h * 0.07, (src[sp.neck, :, 3] > 100).sum() / 2)
        y_sh = max(near[1][1], sp.neck + h * 0.07)
        far = (far[0], (max(far[1][0], nx + h * 0.02), max(far[1][1], y_sh)), far[2], far[3])
        # Mép thân ở gấu áo: đi từ giữa ra tới chỗ trống hoặc gặp da tay
        y = cut - int(h * 0.012)
        ends = []
        for sgn, res in ((-1, near), (1, far)):
            q = res[2]
            hand = src[int(q[1] - h * 0.03), max(0, int(q[0]) - 6):int(q[0]) + 7, :3].astype(np.float32)
            skin = np.median(hand, axis=0)
            x, run = int(nx), 0
            while 0 < x < w - 1 and src[y, x, 3] > 100 and run < 4:
                like = np.abs(src[y, x, :3] - skin).max() < 28 and np.abs(coat - skin).max() > 60
                run = run + 1 if like else 0
                x += sgn
            ends.append(clamp(x - sgn * run, nx - h * 0.17, nx + h * 0.17))
        yy, xx = np.mgrid[0:h, 0:w]
        t = np.clip((yy - y_sh) / max(1.0, cut - y_sh), 0, 1)
        left = (near[1][0] - near[3] * 0.25) * (1 - t) + ends[0] * t
        right = max(far[1][0] + far[3] * 0.4, nx + neck_w) * (1 - t) + ends[1] * t
        body = src.copy()
        fill = (near[0] > 60) & (xx >= left) & (xx <= right) & (yy > y_sh)  # chỗ tay che thân: tô màu áo
        body[fill, :3] = coat.astype(np.uint8)
        body[fill, 3] = 255
        body[((xx < left) | (xx > right)) & (yy > y_sh), 3] = 0
        body[cut:, :, 3] = 0
        n, lab, st, _ = cv2.connectedComponentsWithStats((body[..., 3] > 60).astype(np.uint8))
        body[..., 3] = np.where(lab == 1 + int(np.argmax(st[1:, 4])), body[..., 3], 0)
        edge = cv2.subtract(body[..., 3], _erode(body[..., 3], h * K_INK))
        edge[: int(y_sh)] = 0
        body[edge > 100, :3] = INK
        al, ar = (Limb(src, m_, p_, q_, wd, ink_h=h) for m_, p_, q_, wd in (near, far))
        al.at, ar.at = near[1], far[1]
        row = np.nonzero(body[cut - int(h * 0.02), :, 3] > 100)[0]
        hip = (float(row.mean()), float(cut - h * 0.02))
        return {"body": body, "near": al, "far": ar, "leg": limb, "foot": foot, "hip": hip, "cut": cut, "sp": sp}

    @staticmethod
    def _hem_row(src, coat, legc):
        """Hàng gấu áo trong dáng đi: phía trên màu áo, phía dưới màu quần. None nếu hai màu quá gần nhau."""
        h, w = src.shape[:2]
        rgb = src[..., :3].astype(np.float32)
        solid = src[..., 3] > 200
        like_leg = (np.linalg.norm(rgb - legc, axis=-1) < np.linalg.norm(rgb - coat, axis=-1)) & solid
        ink = rgb.max(-1) < min(45, coat.max() - 12)
        nx = int(np.mean(np.nonzero(solid[int(h * 0.45)])[0]))
        c0, c1 = max(0, nx - int(h * 0.06)), min(w, nx + int(h * 0.06))
        near_leg = like_leg[:, c0:c1] & ~(ink[:, c0:c1] & (legc.max() > 60))
        coatish = ~like_leg[:, c0:c1] & solid[:, c0:c1] & ~ink[:, c0:c1]
        win = int(h * 0.04)
        s_leg, s_coat = np.cumsum(near_leg.sum(1)), np.cumsum(coatish.sum(1))
        score = lambda y: (s_leg[y + win] - s_leg[y]) + (s_coat[y] - s_coat[y - win])  # noqa: E731
        best = max(range(int(h * 0.5), int(h * 0.88) - win), key=score)
        return best + 2 if score(best) > win * (c1 - c0) * 1.2 else None

    # -- vẽ
    def draw(self, pose, act, k=0.8, blink=False, mouth=0, flip=False):
        """act: dict các số điều khiển (góc tính bằng radian, khoảng cách theo chiều cao nhân vật)."""
        name = pose if pose in self.imgs else "stand"
        sp = self.sprite(name)
        cw, chh = int((sp.w + sp.h * 1.3) * k), int(sp.h * 1.42 * k)
        org = (cw / 2, chh - sp.h * 0.06 * k)  # điểm giữa hai bàn chân trên canvas
        canvas = np.zeros((chh, cw, 4), np.uint8)
        if name == "walk" and self.side:
            self._draw_side(canvas, org, act, k, blink, mouth)
        elif name in ("stand", "phone") and any(self.front(name)[1:]):
            self._draw_front(canvas, org, act, k, blink, mouth, name)
        else:
            self._warp(canvas, sp, sp.variant(sp.rgba, blink, mouth, self.patch), org, act, k)
        if flip:
            canvas = canvas[:, ::-1].copy()
        return canvas, org

    def _lift(self, sp, act, y):
        """Thân nhô lên khi thở (điểm ảnh gốc), nhiều nhất ở vai, bằng 0 ở hông."""
        return act.get("breath", 0.0) * sp.h * smooth((sp.h * 0.66 - y) / (sp.h * 0.3))

    def _place(self, sp, org, act, k, pt, flat=False):
        """Toạ độ canvas của một điểm trên ảnh gốc, sau khi nghiêng người, co giãn."""
        sq = act.get("squash", 0.0)
        ky, kx = k * (1 - sq), k * (1 + sq * 0.6)
        up = (sp.h - pt[1]) + (0 if flat else self._lift(sp, act, pt[1]))
        return org[0] + (pt[0] - sp.w / 2) * kx + up * act.get("lean", 0.0) * k, org[1] - up * ky

    def _warp(self, canvas, sp, img, org, act, k):
        """Vẽ ảnh có uốn mềm: nghiêng người, thở, xoay đầu quanh cổ, đẩy nhẹ từng chỗ (bàn tay)."""
        # chỉ tính vùng quanh thân, không phải cả canvas
        mg = sp.h * (0.10 + 1.1 * abs(act.get("lean", 0.0)))
        X0 = max(0, int(org[0] - (sp.w / 2 * 1.06 + mg) * k))
        X1 = min(canvas.shape[1], int(org[0] + (sp.w / 2 * 1.06 + mg) * k))
        Y0 = max(0, int(org[1] - sp.h * 1.12 * k))
        ch, cw = canvas.shape[0] - Y0, X1 - X0
        g = 8
        gx, gy = np.meshgrid((np.arange((cw + g - 1) // g) + 0.5) * g - 0.5 + X0,
                             (np.arange((ch + g - 1) // g) + 0.5) * g - 0.5 + Y0)
        sq = act.get("squash", 0.0)
        ky, kx = k * (1 - sq), k * (1 + sq * 0.6)
        up = (org[1] - gy) / ky
        x = (gx - org[0] - up * act.get("lean", 0.0) * k) / kx + sp.w / 2
        y = sp.h - up
        br = act.get("breath", 0.0) * sp.h
        if br:
            u = np.clip((sp.h * 0.66 - y) / (sp.h * 0.3), 0, 1)
            y = y + br * u * u * (3 - 2 * u)
        th = act.get("head", 0.0)
        ny = sp.neck + sp.h * 0.01
        if (th or act.get("nod")) and sp.pose != "lie":
            u = np.clip((ny + sp.h * 0.035 - y) / (sp.h * 0.085), 0, 1)
            wgt = u * u * (3 - 2 * u)
            a = -th * wgt
            dx, dy = x - sp.hx, y - ny
            nx_ = sp.hx + dx * np.cos(a) - dy * np.sin(a)
            y = ny + dx * np.sin(a) + dy * np.cos(a) - act.get("nod", 0.0) * sp.h * wgt
            x = nx_
        for cx, cy, r, ddx, ddy in act.get("push", ()):
            f = np.exp(-(((x - cx) ** 2 + (y - cy) ** 2) / (2 * r * r)))
            x, y = x - ddx * f, y - ddy * f
        mx = cv2.resize(x.astype(np.float32), None, fx=g, fy=g, interpolation=cv2.INTER_LINEAR)[:ch, :cw]
        my = cv2.resize(y.astype(np.float32), None, fx=g, fy=g, interpolation=cv2.INTER_LINEAR)[:ch, :cw]
        out = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        _over(canvas, out, X0, Y0)
        sil = np.zeros(canvas.shape[:2], np.uint8)
        sil[Y0:, X0:X1] = out[..., 3]
        return sil

    def _draw_front(self, canvas, org, act, k, blink, mouth, name):
        body, al, ar = self.front(name)
        sp = self.sprite(name)
        sil = self._warp(canvas, sp, sp.variant(body, blink, mouth, self.patch), org, act, k)
        for limb, key, s in ((al, "armL", -1), (ar, "armR", 1)):
            if limb is None:
                continue
            up, bend = act.get(key, (0.0, 0.0))  # dang ra ngoài, gập khuỷu thêm
            at = self._place(sp, org, act, k, limb.at)
            a1 = limb._ang(limb.p, limb.e) + s * up - act.get("lean", 0.0)
            a2 = limb._ang(limb.e, limb.q) + s * (up + bend) - act.get("lean", 0.0)
            limb.draw(canvas, at, a1, a2, k, no_ink=sil)

    def _draw_side(self, canvas, org, act, k, blink, mouth):
        s = self.side
        sp = s["sp"]
        ph = act.get("phase", 0.0)  # một vòng = hai bước
        run = act.get("run", 0.0)
        limb, (fimg, ank) = s["leg"], s["foot"]
        L1, L2 = limb.l1, limb.l2
        fh = sp.h * 0.044  # cổ chân cao hơn đế
        reach = sp.h - s["hip"][1]
        hip_drop = reach - (L1 + L2) * 0.985 - fh  # chân lấy từ dáng đứng: hạ hông cho vừa
        amp = sp.h * (0.125 + 0.06 * run)
        lift = sp.h * (0.05 + 0.10 * run)
        bob = sp.h * (0.010 + 0.022 * run) * (1 - math.cos(4 * math.pi * ph)) / 2
        base = {**act, "breath": 0.0}
        dy = hip_drop - bob + sp.h * 0.012 + run * sp.h * 0.02
        o2 = (org[0], org[1] + dy * k)
        hip = self._place(sp, o2, base, k, s["hip"])

        def leg(u):
            u %= 1.0
            if u < 0.5:  # chân trụ: đạp lùi đều theo mặt đất
                fx, fy, roll = amp * (1 - 4 * u), 0.0, -0.35 * smooth((0.12 - u) / 0.12) + 0.65 * smooth((u - 0.36) / 0.14)
                if run:
                    fy = 0.0
            else:
                v = (u - 0.5) * 2
                fx = amp * (-1 + 2 * smooth(v))
                fy = lift * math.sin(math.pi * v) * (1 + run * 0.6 * (1 - v))
                roll = 0.65 * (1 - smooth(v * 1.6)) - 0.35 * smooth((v - 0.6) / 0.4)
            # cổ chân theo góc lăn của bàn chân, gót nhấc khi đẩy đi
            ax = hip[0] + fx * k
            ay = org[1] - (fh + fy + max(0.0, math.sin(roll)) * sp.h * 0.085) * k
            dx, dyy = ax - hip[0], ay - hip[1]
            d = min(math.hypot(dx, dyy), (L1 + L2) * k * 0.999)
            base_a = math.atan2(dx, dyy)
            c1 = clamp((L1 * L1 * k * k + d * d - L2 * L2 * k * k) / (2 * L1 * k * d), -1, 1)
            a1 = base_a + math.acos(c1)
            ex, ey = hip[0] + math.sin(a1) * L1 * k, hip[1] + math.cos(a1) * L1 * k
            a2 = math.atan2(ax - ex, ay - ey)
            return a1, a2, roll

        def draw_leg(u):
            a1, a2, roll = leg(u)
            q = (hip[0] + math.sin(a1) * L1 * k + math.sin(a2) * L2 * k, hip[1] + math.cos(a1) * L1 * k + math.cos(a2) * L2 * k)
            c, sn = math.cos(roll) * k, math.sin(roll) * k
            rr = int(sp.h * 0.24 * k)
            x0, y0 = int(q[0]) - rr, int(q[1]) - rr
            m = np.array([[c, -sn, q[0] - x0 - c * ank[0] + sn * ank[1]], [sn, c, q[1] - y0 - sn * ank[0] - c * ank[1]]])
            _over(canvas, cv2.warpAffine(fimg, m, (2 * rr, 2 * rr), flags=cv2.INTER_LINEAR), x0, y0)
            limb.draw(canvas, hip, a1, a2, k)

        swing = (0.55 + 0.35 * run) * math.cos(2 * math.pi * ph)
        bend = 0.25 + 1.15 * run

        def arm(limb_, sw, sil):
            if limb_ is None:
                return
            at = self._place(sp, o2, base, k, limb_.at)
            a1 = sw - act.get("lean", 0.0)
            limb_.draw(canvas, at, a1, a1 + bend, k, no_ink=sil)
        arm(s["far"], swing, None)
        draw_leg(ph + 0.5)  # chân xa
        draw_leg(ph)
        sil = self._warp(canvas, sp, sp.variant(s["body"], blink, mouth, self.patch), o2, base, k)
        arm(s["near"], -swing, sil)

    def stride(self, run=0.0):
        """Quãng đường (theo chiều cao nhân vật) đi được trong một vòng bước, để chân không trượt."""
        return 4 * (0.125 + 0.06 * run)


# --------------------------------------------------------------------------- diễn xuất

# Hành động nói tới trong lời kể -> động tác. Không tốn ảnh nào.
ACTION_WORDS = [
    ("cheer", ("nhảy cẫng", "nhảy lên", "reo hò", "ăn mừng", "vui sướng", "vỡ oà", "vỡ òa", "sung sướng", "mừng rỡ")),
    ("wave", ("vẫy tay", "vẫy chào", "chào mọi người", "chào tạm biệt", "xin chào")),
    ("point", ("chỉ tay", "chỉ vào", "chỉ thẳng", "chỉ về")),
    ("nod", ("gật đầu", "gật gù", "đồng ý")),
    ("shake", ("lắc đầu", "từ chối", "ngó nghiêng", "nhìn quanh", "ngó quanh")),
    ("shrug", ("nhún vai", "chẳng hiểu", "không hiểu vì sao", "không hiểu sao")),
    ("think", ("gãi đầu", "vò đầu", "suy nghĩ", "nghĩ mãi", "ngẫm nghĩ", "đắn đo")),
    ("tremble", ("run rẩy", "run lẩy bẩy", "run bần bật", "nổi da gà", "lạnh sống lưng", "tay run", "chân run")),
    ("laugh", ("bật cười", "cười lớn", "cười phá", "phì cười", "cười ha hả")),
    ("bow", ("cúi đầu", "cúi chào", "cúi gằm")),
]
ACTIONS = tuple(a for a, _ in ACTION_WORDS) + ("run",)
ARM_ACTIONS = ("cheer", "wave", "point", "shrug", "think")  # cần tay rời: dùng dáng đứng gốc
ACTION_TIME = {"cheer": 9.0, "tremble": 9.0, "point": 2.0, "think": 2.4, "nod": 1.3, "shake": 1.4, "bow": 1.6}
# Cử chỉ khi nói: (tay trái, tay phải), mỗi tay = (dang ra, gập khuỷu)
GESTURES = [((0.06, 0.05), (0.35, 1.5)), ((0.3, 1.45), (0.3, 1.45)), ((0.08, 0.05), (0.75, 0.95)),
            ((0.38, 1.4), (0.08, 0.1)), ((0.06, 0.05), (0.06, 0.05)), ((0.7, 0.9), (0.35, 1.3))]


def _mix(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def perform(p, pose, emotion, t, talk, action=None, ta=0.0, seed=0):
    """Các số điều khiển cho một khung hình. t: giây trong cảnh; talk: 0..1 đang nói; ta: giây từ lúc bắt đầu động tác.
    Trả về (act, độ nhấc khỏi sàn, rung ngang), hai số sau theo chiều cao nhân vật."""
    s = seed * 1.7
    w = 2 * math.pi
    act = {"breath": 0.0045 * (1 + math.sin(w * 0.33 * t + s)), "head": 0.035 * math.sin(w * 0.23 * t + s),
           "lean": 0.012 * math.sin(w * 0.17 * t + s), "nod": 0.0}
    hop = jit = 0.0
    act["head"] += talk * 0.045 * math.sin(w * 0.8 * t + s)
    act["nod"] += talk * 0.006 * (1 + math.sin(w * 1.7 * t + s))
    sp = p.sprite(pose if pose in p.imgs else "stand")
    push = []
    face = (sp.hx, sp.neck * 0.66, sp.h * 0.11)
    # thỉnh thoảng liếc sang bên: mặt xoay nhẹ
    look = 0.010 * smooth(2.2 * math.sin(w * 0.13 * t + s * 2) - 0.6) * (1 if seed % 2 else -1)

    if pose in ("stand", "phone"):
        idle = 0.05 * (1 + math.sin(w * 0.33 * t + s))
        left = right = (idle, 0.06 + idle * 0.5)
        if talk > 0:
            i, f = divmod(t / 0.95 + seed, 1)
            k = smooth(f / 0.4)
            g0, g1 = GESTURES[int(i - 1) % len(GESTURES)], GESTURES[int(i) % len(GESTURES)]
            beat = 0.10 * math.sin(w * 1.6 * t)
            left = _mix(left, _mix(g0[0], g1[0], k), talk)
            right = _mix(right, _mix(g0[1], g1[1], k), talk)
            left, right = (left[0], left[1] + beat * min(1, left[1])), (right[0], right[1] - beat * min(1, right[1]))
        act["armL"], act["armR"] = left, right
    if pose in ("type", "write", "eat", "sit"):
        for i, (hx, hy) in enumerate(sp.hands):
            f = {"type": 4.2, "write": 1.6, "eat": 0.8, "sit": 0.3}[pose]
            a = {"type": 0.010, "write": 0.012, "eat": 0.016, "sit": 0.003}[pose]
            v = math.sin(w * f * t + i * math.pi)
            dx, dy = (v * 0.8, 0.35 * math.sin(w * 2 * f * t)) if pose == "write" else (0.0, v)
            if pose == "write" and i > 0:
                continue
            push.append((hx, hy, sp.h * 0.035, dx * a * sp.h, dy * a * sp.h))
        if pose == "type":
            act["head"] += 0.02 * math.sin(w * 0.7 * t)
            act["nod"] += 0.004 * (1 + math.sin(w * 1.05 * t))

    if emotion == "shock":
        jit = 0.0022 * math.sin(w * 11 * t)
        hop = 0.045 * math.sin(math.pi * clamp(t / 0.28))
        act["squash"] = 0.05 * math.sin(math.pi * clamp((t - 0.28) / 0.2))
    elif emotion == "angry":
        act["head"] += 0.05 * math.sin(w * 1.3 * t)
        act["lean"] += 0.02 * math.sin(w * 0.65 * t)
        act["squash"] = 0.012 * max(0.0, math.sin(w * 2.6 * t))
        for i, (hx, hy) in enumerate(sp.hands):
            push.append((hx, hy, sp.h * 0.05, 0, 0.014 * sp.h * math.sin(w * 2.6 * t + i * math.pi)))
    elif emotion == "sad":
        act["head"] += 0.03 * math.sin(w * 0.3 * t)
        act["nod"] += 0.012 + 0.004 * max(0.0, math.sin(w * 1.5 * t))
        act["breath"] += 0.004 * max(0.0, math.sin(w * 1.5 * t))

    if action:
        end = ACTION_TIME.get(action, 1.8)
        e = smooth(ta / 0.22) * (1 - smooth((ta - end) / 0.3))
        base_l, base_r = act.get("armL", (0, 0)), act.get("armR", (0, 0))
        if action == "wave":
            act["armR"] = _mix(base_r, (2.15, 0.35 + 0.45 * math.sin(w * 2.1 * ta)), e)
            act["head"] += 0.07 * e
        elif action == "point":
            act["armR"] = _mix(base_r, (1.45 + 0.05 * math.sin(w * 2 * ta), 0.05), e)
            act["lean"] += 0.03 * e
        elif action == "cheer":
            u = (ta / 0.52) % 1.0
            hop = 0.10 * 4 * u * (1 - u) * e if u < 1 else 0
            act["squash"] = (0.07 * (1 - smooth(u / 0.16)) + 0.05 * smooth((u - 0.88) / 0.12) - 0.03 * math.sin(math.pi * u)) * e
            arm = (2.45 + 0.25 * math.sin(w * ta / 0.52), 0.25)
            act["armL"], act["armR"] = _mix(base_l, arm, e), _mix(base_r, arm, e)
        elif action == "nod":
            act["nod"] += 0.020 * e * max(0.0, math.sin(w * 1.9 * ta))
        elif action == "shake":
            look = 0.030 * e * math.sin(w * 1.8 * ta)
            act["head"] += 0.03 * e * math.sin(w * 1.8 * ta)
        elif action == "shrug":
            act["breath"] += 0.018 * e
            act["armL"], act["armR"] = _mix(base_l, (0.45, 1.35), e), _mix(base_r, (0.45, 1.35), e)
            act["head"] += 0.10 * e
        elif action == "think":
            act["armR"] = _mix(base_r, (2.05, 1.35 + 0.10 * math.sin(w * 3 * ta)), e)
            act["head"] += -0.09 * e
        elif action == "tremble":
            jit += 0.0045 * e * math.sin(w * 13 * t)
            act["head"] += 0.02 * e * math.sin(w * 9 * t)
        elif action == "laugh":
            act["breath"] += 0.010 * e * abs(math.sin(w * 2.6 * ta))
            act["nod"] -= 0.008 * e * abs(math.sin(w * 2.6 * ta))
            act["head"] += 0.05 * e
        elif action == "bow":
            act["nod"] += 0.045 * e
            act["squash"] = 0.05 * e
    if sp.eyes and pose != "lie":
        push.append((face[0], face[1], face[2], look * sp.h, 0))
    act["push"] = push
    return act, hop, jit
