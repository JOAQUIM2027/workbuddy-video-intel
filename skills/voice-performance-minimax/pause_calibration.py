# -*- coding: utf-8 -*-
"""校准：停顿标记强度 × 语速，找到"有人味但不拖"的组合。"""
import json, os, urllib.request, subprocess

KEY = "sk-api-IrLtBKVUBMoBWv2ezi0fRh4uH_SEy06ttH4ZbeI63kiZ52hF9DV-RmERbRLWdro4Eq4Xq-XbaOnBX_Pls47Ak_XoCxb2fwxkbisdrVw2t2CRMdCW2kbaudM"
GRP = "2052656966546756036"
OUT = r"E:\Doubao\会话生成文件\EP10_对话框_样片\_perf_test"
LAOWANG = "moss_audio_01431efb-e2c6-11f1-8ca5-42b102456dbc"
MIYA = "moss_audio_132c575f-053b-11f2-97e4-c2e54c02131a"

jobs = [
    # 老王：轻停顿 + 提速
    ("D_w_light_s108", LAOWANG, "家庭维修<#0.10#>打分十五<#0.10#>灰<#0.12#>不是不能干<#0.08#>是这行最怕管不住人", 1.08),
    # 老王：一处重停顿（句眼）
    ("E_w_one_s108", LAOWANG, "家庭维修 打分十五 灰<#0.25#>不是不能干 是这行最怕管不住人", 1.08),
    # 米娅：机器人利落感，短停顿
    ("F_m_light_s108", MIYA, "旧手机回收<#0.10#>打分十六<#0.10#>灰<#0.12#>豆包判的是慎干<#0.10#>我认 但它没把话说透", 1.08),
]


def tts(name, vid, text, speed):
    p = os.path.join(OUT, name + ".mp3")
    body = {"model": "speech-2.8-hd", "text": text, "stream": False,
            "voice_setting": {"voice_id": vid, "speed": speed, "vol": 1.0, "pitch": 0},
            "audio_setting": {"sample_rate": 24000, "bitrate": 128000, "format": "mp3", "channel": 1}}
    req = urllib.request.Request("https://api.minimax.cn/v1/t2a_v2?GroupId=" + GRP,
                                 data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + KEY,
                                          "Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=120).read().decode())
    if r.get("data", {}).get("audio"):
        open(p, "wb").write(bytes.fromhex(r["data"]["audio"]))
        return p, r.get("extra_info", {}).get("audio_length")
    return p, "FAIL:" + json.dumps(r.get("base_resp"), ensure_ascii=False)


def dur(p):
    o = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", p], capture_output=True, text=True)
    return round(float(o.stdout.strip()), 3)


for name, vid, text, sp in jobs:
    p, ms = tts(name, vid, text, sp)
    print("%s len=%s d=%.3fs" % (name, ms, dur(p)), flush=True)
