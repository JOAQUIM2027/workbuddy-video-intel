# -*- coding: utf-8 -*-
"""通用版：把一条成片换成交付版配音（不重渲画面）。

新 TTS 用 atempo 夹在 [0.85, 1.25] 填回原段时长 → numpy 重混 → -c:v copy 挂回原片。
同时写 timeline_perf.json（audio 指向已对齐的 _fit.wav），供 tighten 精确切停顿。

用法：
  python remix_perf.py <timeline.json> <src.mp4> <tts_dir> <tts_perf_dir> <out.mp4>
"""
import os, json, subprocess, sys, wave
import numpy as np

FF = r"C:\ffmpeg\bin\ffmpeg.exe"
FFPROBE = r"C:\ffmpeg\bin\ffprobe.exe"
SR = 24000

tl_path, src_mp4, TTS, TTS_PERF, out_mp4 = sys.argv[1:6]
V5 = os.path.dirname(tl_path)
tl = json.load(open(tl_path, encoding="utf-8"))
TOTAL = tl["total"]
AUD = tl["audio"]
SEG = tl["segs"]

AUDKEY = {"ask": "ask", "answer": "answer", "verdict": "verdict", "conc": "conc"}


def dur(p):
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", p], capture_output=True, text=True)
    return float(r.stdout.strip())


JOBS = []
for s in SEG:
    no = s["no"]
    k = s["kind"]
    if no and k in AUDKEY and no in AUD:
        JOBS.append((AUD[no][AUDKEY[k]], s["t0"] + 0.10))
    elif k == "outro_miya":
        JOBS.append((os.path.join(TTS, "zz_m_outro.mp3"), s["t0"] + 0.10))
    elif k == "outro_wang":
        JOBS.append((os.path.join(TTS, "zz_w_outro.mp3"), s["t0"] + 0.10))

CACHE = os.path.join(V5, "perf_wav")
os.makedirs(CACHE, exist_ok=True)

n = int((TOTAL + 1.0) * SR)
mix = np.zeros(n, dtype=np.float32)
fixed = {}
report = []

for mp3, at in JOBS:
    base = os.path.basename(mp3)
    new = os.path.join(TTS_PERF, base)
    src = new if (os.path.exists(new) and os.path.getsize(new) > 2000) else mp3
    L, T = dur(mp3), dur(src)
    ratio = min(max(T / L, 0.85), 1.25)
    wav = os.path.join(CACHE, base.replace(".mp3", "_fit.wav"))
    af = (["atempo=%.6f" % ratio] if abs(ratio - 1.0) >= 0.002 else []) + ["apad"]
    subprocess.run([FF, "-y", "-v", "error", "-i", src, "-filter:a", ",".join(af),
                    "-t", "%.4f" % L, "-ar", str(SR), "-ac", "1", wav], check=True)
    with wave.open(wav, "rb") as w:
        d = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    s0 = int(at * SR)
    e = min(n, s0 + len(d))
    mix[s0:e] += d[:e - s0]
    fixed[mp3] = wav
    report.append("%-24s new=%.2f old=%.2f atempo=%.3f" % (base, T, L, ratio))

pk = float(np.max(np.abs(mix)))
mix = mix / max(1.0, pk / 0.95)
out_wav = os.path.join(V5, "mix_perf.wav")
with wave.open(out_wav, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())

subprocess.run([FF, "-y", "-v", "error", "-i", src_mp4, "-i", out_wav,
                "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-shortest",
                "-movflags", "+faststart", out_mp4], check=True)

# timeline_perf：audio 全部指向对齐后的 wav
for no, d in tl["audio"].items():
    for k, p in list(d.items()):
        if isinstance(p, str) and p in fixed:
            d[k] = fixed[p]
out_tl = os.path.join(V5, "timeline_perf.json")
json.dump(tl, open(out_tl, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print("\n".join(report))
print("OUT", out_mp4, round(os.path.getsize(out_mp4) / 1048576, 1), "MB", "dur", dur(out_mp4))
print("TL", out_tl)
