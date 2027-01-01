# -*- coding: utf-8 -*-
"""按示范标准收紧成片：清掉 TTS 内停顿与段间空白，检索展示段 3.5 倍速，尾部收短。

用法: python tighten.py <timeline.json> <input.mp4> <output.mp4> [--speed 3.5]
"""
import os, sys, json, subprocess, re

FF = r"C:\ffmpeg\bin\ffmpeg.exe"
FFPROBE = r"C:\ffmpeg\bin\ffprobe.exe"
W, H, FPS, SR = 1920, 1440, 30, 24000
NOISE = "-30dB"
MIN_SIL = 0.18


def detect_silence(mp3, min_sil=MIN_SIL):
    r = subprocess.run([FF, "-hide_banner", "-i", mp3, "-af",
                        "silencedetect=noise=%s:d=%s" % (NOISE, min_sil), "-f", "null", "-"],
                       capture_output=True, text=True)
    txt = r.stderr
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", txt)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", txt)]
    return starts, ends


def keep_intervals(mp3, start_in_video, head_pad=0.04, tail_pad=0.06, whole=None,
                   min_sil=MIN_SIL):
    """返回视频时间轴上的 (t0,t1) 语音保留区间。
    min_sil 放大（如 0.85）时，段内短于该值的「表演停顿」会被保留下来。"""
    d = whole if whole else float(subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp3],
        capture_output=True, text=True).stdout.strip())
    ss, se = detect_silence(mp3, min_sil)
    spans, cur = [], 0.0
    for s, e in zip(ss, se):
        if s > cur + 0.05:
            spans.append((cur, s))
        cur = e
    if d - cur > 0.05:
        spans.append((cur, d))
    out = []
    for a, b in spans:
        a = max(0.0, a - head_pad)
        b = min(d, b + tail_pad)
        out.append((start_in_video + a, start_in_video + b))
    return out


def main():
    tl_path, src, dst = sys.argv[1], sys.argv[2], sys.argv[3]
    speed = 3.5
    if "--speed" in sys.argv:
        speed = float(sys.argv[sys.argv.index("--speed") + 1])
    tl = json.load(open(tl_path, encoding="utf-8"))
    segs = tl["segs"]
    D = os.path.dirname(tl_path)
    clips = []  # (t0, t1, speed)

    # 开头榜单/封面：留一点，保证能看清
    b = segs[0]
    hold = 1.6 if b["kind"] == "cover" else 1.2
    clips.append((b["t0"], min(b["t0"] + hold, b["t1"]), 1.0))

    ACCEL = {"doubao": speed, "plat": speed, "holo": speed, "book": 2.5}
    AUDKEY = {"ask": "ask", "verdict": "verdict", "answer": "answer", "conc": "conc"}
    PJ = os.path.dirname(D)

    i = 1
    while i < len(segs):
        s = segs[i]
        if s["kind"] in ACCEL:
            end = s["t1"]
            j = i
            while j + 1 < len(segs) and segs[j + 1]["kind"] in ACCEL:
                j += 1
                end = segs[j]["t1"]
            clips.append((s["t0"], end, ACCEL[s["kind"]]))
            i = j + 1
            continue
        if s["kind"] == "search":
            mp3 = os.path.join(D, "v3", "m_search.mp3") if os.path.exists(os.path.join(D, "v3", "m_search.mp3")) \
                else os.path.join(PJ, "v3", "m_search.mp3")
            clips += [(a, c, 1.0) for a, c in keep_intervals(mp3, s["t0"] + 0.08)]
            i += 1
            continue
        mp3 = None
        if s["kind"] in AUDKEY and s["no"] in tl["audio"]:
            mp3 = tl["audio"][s["no"]][AUDKEY[s["kind"]]]
            start = s["t0"] + 0.10
        elif s["kind"] == "outro_miya":
            mp3 = os.path.join(PJ, "tts", "zz_m_outro.mp3"); start = s["t0"] + 0.10
        elif s["kind"] == "outro_wang":
            mp3 = os.path.join(PJ, "tts", "zz_w_outro.mp3"); start = s["t0"] + 0.10
        elif s["kind"] == "outro":
            mp3 = None; start = 0
            clips.append((s["t0"], min(s["t0"] + 1.5, s["t1"]), 1.0))
        if mp3 and os.path.exists(mp3):
            # verdict/answer 段：每个语音段尾部多留 0.30s，让「表演停顿」活下来，其余照剪
            if s["kind"] in ("verdict", "answer"):
                clips += [(a, c, 1.0) for a, c in
                          keep_intervals(mp3, start, tail_pad=0.20)]
            else:
                clips += [(a, c, 1.0) for a, c in keep_intervals(mp3, start)]
        i += 1

    total = sum((c[1] - c[0]) / c[2] for c in clips)
    print("clips", len(clips), "预计时长 %.1fs (%.2f min)" % (total, total / 60))

    # 生成 filter script
    lines, parts = [], []
    for idx, (t0, t1, sp) in enumerate(clips):
        d = max(1.0 / FPS, t1 - t0)
        v = "[0:v]trim=start=%.3f:end=%.3f,setpts=(PTS-STARTPTS)/%.3f,fps=%d,scale=%d:%d,setsar=1[v%d]" % (
            t0, t0 + d, sp, FPS, W, H, idx)
        lines.append(v)
        if sp > 1.0001:
            lines.append("aevalsrc=0:c=mono:s=%d:d=%.3f,atrim=0:%.3f,asetpts=PTS-STARTPTS[a%d]" % (
                SR, d / sp, d / sp, idx))
        else:
            lines.append("[0:a]atrim=start=%.3f:end=%.3f,asetpts=PTS-STARTPTS,aresample=%d,"
                         "apad=whole_dur=%.3f[a%d]" % (t0, t0 + d, SR, d, idx))
        parts.append("[v%d][a%d]" % (idx, idx))
    lines.append("%sconcat=n=%d:v=1:a=1[outv][outa]" % ("".join(parts), len(clips)))

    fs = os.path.join(os.path.dirname(dst), "_tighten_filter.txt")
    open(fs, "w", encoding="utf-8").write(";\n".join(lines))
    print("filter script", fs, os.path.getsize(fs), "bytes")

    cmd = [FF, "-y", "-hide_banner", "-v", "error", "-i", src,
           "-filter_complex_script", fs, "-map", "[outv]", "-map", "[outa]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-r", str(FPS), "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", dst]
    subprocess.run(cmd, check=True)
    dd = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                         "-of", "csv=p=0", dst], capture_output=True, text=True).stdout.strip()
    print("DONE", dst, "%.2fs" % float(dd), round(os.path.getsize(dst) / 1048576, 1), "MB")


if __name__ == "__main__":
    main()

