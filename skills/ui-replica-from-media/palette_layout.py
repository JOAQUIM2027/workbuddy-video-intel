# -*- coding: utf-8 -*-
"""palette_layout.py — 从视频关键帧 / 照片提炼配色、版式与文字层级

不依赖任何云端 API：纯本地 numpy + cv2。
输出：
  1) design_tokens.json  主色板（含占比）、明暗/饱和分布、版式块矩形、字号层级
  2) palette.png         色板图（一眼看配色）
  3) layout.png          版式块标注图（一眼看结构分区）

用法：
  python palette_layout.py <img_or_video> [--out DIR] [--frames 6] [--top 8]
"""
import argparse
import json
import os

import numpy as np


def write_png(path, img):
    """Windows 中文路径必须走 imencode。"""
    import cv2
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise IOError(path)
    with open(path, "wb") as f:
        f.write(buf.tobytes())


def hexc(bgr):
    b, g, r = [int(v) for v in bgr[:3]]
    return "#%02X%02X%02X" % (r, g, b)


def kmeans_palette(img_bgr, k=8, iters=18, seed=7):
    """简易 k-means，返回 [(bgr, ratio)]，按占比降序。"""
    h, w = img_bgr.shape[:2]
    scale = 200.0 / max(1, w)
    small = cv2_resize(img_bgr, max(1, int(w * scale)), max(1, int(h * scale)))
    px = small.reshape(-1, 3).astype(np.float32)
    if len(px) > 40000:
        idx = np.random.RandomState(seed).choice(len(px), 40000, replace=False)
        px = px[idx]
    rng = np.random.RandomState(seed)
    # 用分位数初始化，避免全落到暗部
    centers = px[rng.choice(len(px), k, replace=False)].copy()
    for _ in range(iters):
        d = ((px[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        lab = d.argmin(axis=1)
        for i in range(k):
            m = lab == i
            if m.any():
                centers[i] = px[m].mean(axis=0)
    d = ((px[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
    lab = d.argmin(axis=1)
    counts = np.bincount(lab, minlength=k).astype(np.float32)
    order = np.argsort(-counts)
    out = []
    for i in order:
        if counts[i] <= 0:
            continue
        out.append((centers[i].astype(np.uint8), float(counts[i] / counts.sum())))
    return out


def cv2_resize(img, w, h):
    import cv2
    return cv2.resize(img, (max(1, w), max(1, h)), interpolation=cv2.INTER_AREA)


def layout_blocks(img_bgr, bg_bgr, thresh=26, min_ratio=0.006):
    """以背景色为基底做前景掩膜，行列投影切分块，返回归一化矩形列表。"""
    import cv2
    h, w = img_bgr.shape[:2]
    diff = np.abs(img_bgr.astype(np.int16) - np.array(bg_bgr, np.int16)[None, None, :]).sum(axis=2)
    mask = (diff > thresh * 3).astype(np.uint8)
    # 闭运算连字成块
    kx = max(3, int(w * 0.012)) | 1
    ky = max(3, int(h * 0.006)) | 1
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((ky, kx), np.uint8))
    rowsum = mask.sum(axis=1)
    colsum = mask.sum(axis=0)
    rows = _segments(rowsum > max(3, w * 0.004))
    blocks = []
    for r0, r1 in rows:
        if r1 - r0 < h * 0.008:
            continue
        band = mask[r0:r1]
        cs = band.sum(axis=0)
        for c0, c1 in _segments(cs > 1):
            if (c1 - c0) < w * 0.02:
                continue
            area = (r1 - r0) * (c1 - c0)
            if area < h * w * min_ratio:
                continue
            blocks.append({
                "x": round(c0 / w, 4), "y": round(r0 / h, 4),
                "w": round((c1 - c0) / w, 4), "h": round((r1 - r0) / h, 4),
            })
    blocks.sort(key=lambda b: (b["y"], b["x"]))
    return blocks


def _segments(flags):
    segs, start = [], None
    for i, v in enumerate(flags):
        if v and start is None:
            start = i
        elif not v and start is not None:
            segs.append((start, i))
            start = None
    if start is not None:
        segs.append((start, len(flags)))
    return segs


def text_levels(img_bgr):
    """按前景连通域高度聚类，估出文字层级（大/中/小 三级 px）。"""
    import cv2
    g = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    _, bw = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(bw, 8)
    hs = []
    for i in range(1, n):
        x, y, w_, h_, a = stats[i]
        if h_ < 6 or h_ > img_bgr.shape[0] * 0.2:
            continue
        if w_ / max(1, h_) > 12:
            continue
        hs.append(h_)
    if not hs:
        return []
    hs = np.array(sorted(hs))
    t1, t2 = np.percentile(hs, 60), np.percentile(hs, 88)
    groups = {"small": hs[hs <= t1], "medium": hs[(hs > t1) & (hs <= t2)], "large": hs[hs > t2]}
    out = []
    for k in ("large", "medium", "small"):
        arr = groups[k]
        if arr.size:
            out.append({"level": k, "px_median": int(np.median(arr)),
                        "px_range": [int(arr.min()), int(arr.max())],
                        "count": int(arr.size)})
    return out


def grab_frames(path, n=6):
    """图片返回自身；视频抽 n 张等间隔帧。"""
    import cv2
    low = path.lower()
    if low.endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp")):
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None:
            raise IOError("无法读取图片: %s" % path)
        return [img]
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise IOError("无法打开视频: %s" % path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    frames = []
    for i in range(n):
        pos = int(total * (i + 0.5) / max(1, n))
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, pos))
        ok, fr = cap.read()
        if ok and fr is not None:
            frames.append(fr)
    cap.release()
    return frames


def render_palette(palette, path, cell=88):
    import cv2
    cols = len(palette)
    strip = np.full((cell + 34, cell * cols, 3), 28, np.uint8)
    for i, (bgr, ratio) in enumerate(palette):
        x0 = i * cell
        strip[0:cell, x0:x0 + cell] = bgr
        cv2.putText(strip, "%d%%" % int(round(ratio * 100)), (x0 + 6, cell + 24),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (235, 235, 235), 1, cv2.LINE_AA)
        cv2.putText(strip, hexc(bgr), (x0 + 4, cell + 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (200, 200, 200), 1, cv2.LINE_AA)
    write_png(path, strip)


def render_layout(img_bgr, blocks, path):
    import cv2
    vis = img_bgr.copy()
    h, w = vis.shape[:2]
    for i, b in enumerate(blocks):
        p1 = (int(b["x"] * w), int(b["y"] * h))
        p2 = (int((b["x"] + b["w"]) * w), int((b["y"] + b["h"]) * h))
        cv2.rectangle(vis, p1, p2, (80, 200, 250), 2)
        cv2.putText(vis, "#%d" % i, (p1[0] + 4, p1[1] + 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (80, 200, 250), 2, cv2.LINE_AA)
    write_png(path, vis)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--out", default=None)
    ap.add_argument("--frames", type=int, default=6)
    ap.add_argument("--top", type=int, default=8)
    args = ap.parse_args()

    out_dir = args.out or os.path.join(os.path.dirname(os.path.abspath(args.input)),
                                       "_design_tokens")
    os.makedirs(out_dir, exist_ok=True)

    frames = grab_frames(args.input, args.frames)
    if not frames:
        raise SystemExit("没有取到任何帧")

    # 全片代表帧：优先中间帧做为版式基准
    base = frames[len(frames) // 2]
    palette = kmeans_palette(base, k=max(4, args.top))
    bg = palette[0][0]
    blocks = layout_blocks(base, bg)
    levels = text_levels(base)

    g = __import__("cv2").cvtColor(base, __import__("cv2").COLOR_BGR2GRAY)
    hsv = __import__("cv2").cvtColor(base, __import__("cv2").COLOR_BGR2HSV)

    tokens = {
        "source": os.path.abspath(args.input),
        "frames_sampled": len(frames),
        "canvas": {"w": int(base.shape[1]), "h": int(base.shape[0]),
                   "ratio": round(base.shape[1] / base.shape[0], 4)},
        "palette": [{"hex": hexc(c), "ratio": round(r, 4),
                     "rgb": [int(c[2]), int(c[1]), int(c[0])]} for c, r in palette],
        "luminance": {"mean": int(g.mean()), "std": int(g.std()),
                      "dark_ratio": round(float((g < 60).mean()), 4),
                      "light_ratio": round(float((g > 190).mean()), 4)},
        "saturation": {"mean": int(hsv[:, :, 1].mean())},
        "layout_blocks": blocks,
        "text_levels": levels,
        "notes": "layout_blocks 为归一化矩形(x,y,w,h)，text_levels.px_median 为实际像素字高",
    }

    pj = os.path.join(out_dir, "design_tokens.json")
    with open(pj, "w", encoding="utf-8") as f:
        json.dump(tokens, f, ensure_ascii=False, indent=2)
    pp = os.path.join(out_dir, "palette.png")
    render_palette(palette, pp)
    lp = os.path.join(out_dir, "layout.png")
    render_layout(base, blocks, lp)

    print(json.dumps({"tokens": pj, "palette_png": pp, "layout_png": lp,
                      "colors": len(palette), "blocks": len(blocks)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
