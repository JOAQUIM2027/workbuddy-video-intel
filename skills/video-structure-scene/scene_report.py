# -*- coding: utf-8 -*-
"""scene_report.py — 视频结构拆解（基于 PySceneDetect）

输出三样东西：
  1) scenes.json   镜头清单 + 节奏统计（可直接给下一步"模仿结构"用）
  2) frames/       每个镜头的中间帧 jpg
  3) contact.jpg   镜头拼图（一眼看全片分镜）

用法：
  python scene_report.py <video> [--out DIR] [--threshold 27] [--min-len 15]
                        [--sheet-cols 6] [--max-frames 120]
"""
import argparse
import json
import os
import statistics
import sys


def fmt_tc(t, fps):
    """秒 -> 00:00:00.000"""
    if fps <= 0:
        fps = 30.0
    total = int(round(t * fps))
    h = total // (3600 * int(round(fps)))
    m = (total // (60 * int(round(fps)))) % 60
    s = (total // int(round(fps))) % 60
    f = total % int(round(fps))
    return "%02d:%02d:%02d.%03d" % (h, m, s, f)


def write_jpg(path, img, quality=88):
    """Windows 中文路径下 cv2.imwrite 会静默失败，必须走 imencode + 文件写入。"""
    import cv2
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise IOError("encode failed: %s" % path)
    with open(path, "wb") as f:
        f.write(buf.tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--out", default=None, help="输出目录，默认 <视频目录>/_scene_report")
    ap.add_argument("--threshold", type=float, default=27.0, help="内容检测阈值，越大切得越少")
    ap.add_argument("--min-len", type=int, default=15, help="最短镜头帧数")
    ap.add_argument("--sheet-cols", type=int, default=6)
    ap.add_argument("--max-frames", type=int, default=120, help="抽帧上限，超过则按等间隔抽")
    ap.add_argument("--thumb-width", type=int, default=320)
    args = ap.parse_args()

    from scenedetect import open_video, SceneManager, ContentDetector

    video_path = os.path.abspath(args.video)
    out_dir = args.out or os.path.join(os.path.dirname(video_path), "_scene_report")
    frames_dir = os.path.join(out_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    video = open_video(video_path)
    fps = float(video.frame_rate or 30.0)
    total_frames = int(video.duration.get_frames()) if video.duration else 0
    duration_s = float(video.duration.get_seconds()) if video.duration else 0.0

    sm = SceneManager()
    sm.add_detector(ContentDetector(threshold=args.threshold, min_scene_len=args.min_len))
    sm.detect_scenes(video, show_progress=False)
    scene_list = sm.get_scene_list()

    scenes = []
    if not scene_list:
        scenes.append({"idx": 0, "start_s": 0.0, "end_s": duration_s,
                       "dur_s": duration_s, "start_frame": 0, "end_frame": total_frames})
    else:
        for i, (start, end) in enumerate(scene_list):
            scenes.append({
                "idx": i,
                "start_s": round(start.get_seconds(), 3),
                "end_s": round(end.get_seconds(), 3),
                "dur_s": round(end.get_seconds() - start.get_seconds(), 3),
                "start_frame": int(start.get_frames()),
                "end_frame": int(end.get_frames()),
            })

    durs = [s["dur_s"] for s in scenes if s["dur_s"] > 0]
    stats = {
        "video": video_path,
        "fps": round(fps, 3),
        "duration_s": round(duration_s, 3),
        "total_frames": total_frames,
        "scene_count": len(scenes),
        "mean_dur": round(sum(durs) / len(durs), 3) if durs else 0,
        "median_dur": round(statistics.median(durs), 3) if durs else 0,
        "min_dur": round(min(durs), 3) if durs else 0,
        "max_dur": round(max(durs), 3) if durs else 0,
        "cuts_per_min": round(len(scenes) / (duration_s / 60.0), 2) if duration_s > 0 else 0,
        "dur_histogram": {},
        "detector": {"name": "ContentDetector", "threshold": args.threshold,
                     "min_scene_len": args.min_len},
    }
    buckets = [(0, 0.5), (0.5, 1), (1, 2), (2, 3), (3, 5), (5, 10), (10, 1e9)]
    for lo, hi in buckets:
        key = "%.1f-%.1f" % (lo, hi) if hi < 1e8 else ">=10"
        stats["dur_histogram"][key] = sum(1 for d in durs if lo <= d < hi)

    # 抽帧
    max_frames = max(1, args.max_frames)
    picked = scenes
    if len(scenes) > max_frames:
        step = len(scenes) / float(max_frames)
        picked = [scenes[int(i * step)] for i in range(max_frames)]

    import cv2
    caps = []
    try:
        for s in picked:
            v = open_video(video_path)
            pos = int((s["start_frame"] + s["end_frame"]) / 2)
            v.seek(pos)
            img = v.read()
            if img is None:
                img = v.read()
            if img is None:
                continue
            name = "s%04d_%06.2fs.jpg" % (s["idx"], s["start_s"])
            fp = os.path.join(frames_dir, name)
            write_jpg(fp, img, 88)
            s["frame_file"] = fp
            caps.append((s["idx"], s["start_s"], img))
    except Exception as e:
        print("[warn] 抽帧部分失败: %s" % e, file=sys.stderr)

    # 拼图
    sheet_path = None
    if caps:
        cols = max(1, args.sheet_cols)
        tw = args.thumb_width
        th = int(tw * caps[0][2].shape[0] / max(1, caps[0][2].shape[1]))
        rows = (len(caps) + cols - 1) // cols
        label_h = 26
        sheet = None
        import numpy as np
        sheet = np.full((rows * (th + label_h), cols * tw, 3), 20, np.uint8)
        for i, (idx, st, img) in enumerate(caps):
            r, c = divmod(i, cols)
            y0 = r * (th + label_h)
            x0 = c * tw
            small = cv2.resize(img, (tw, th), interpolation=cv2.INTER_AREA)
            sheet[y0:y0 + th, x0:x0 + tw] = small
            txt = "#%d %ss" % (idx, ("%.1f" % st))
            cv2.putText(sheet, txt, (x0 + 6, y0 + th + 18),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (240, 240, 240), 1, cv2.LINE_AA)
        sheet_path = os.path.join(out_dir, "contact.jpg")
        write_jpg(sheet_path, sheet, 85)

    report = {"stats": stats, "scenes": scenes, "contact_sheet": sheet_path}
    jp = os.path.join(out_dir, "scenes.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps({"scenes_json": jp, "contact_sheet": sheet_path,
                      "scene_count": len(scenes),
                      "mean_dur": stats["mean_dur"],
                      "duration_s": stats["duration_s"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
