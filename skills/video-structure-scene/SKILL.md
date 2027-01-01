---
name: video-structure-scene
description: 拆解任意视频的分镜与节奏结构（镜头切点、每镜时长、节奏直方图、切点密度），产出 scenes.json + 镜头抽帧 + 拼图，用于对标复刻别人的爆款结构。用户说「扒一下这条片的结构」「看看他怎么剪的」「按这条片的节奏复刻」时使用。
---

# 视频结构拆解（PySceneDetect）

## 何时用
- 要看懂一条参考片的**分镜与节奏**，再按同一结构做自己的片。
- 要量化"这条片为什么看着紧/松"：平均镜头长度、每秒切点、长短镜分布。
- 要拿到每条镜头的中间帧，做逐镜对照表。

不用于：识别画面内容语义（那是视觉模型的事）、配音与字幕对齐（用 SRT/ASR）。

## 环境
- 解释器：`E:\ComfyUI\portable\python_embeded\python.exe`（已装 cv2 5.1 + numpy 2.5 + scenedetect 0.7.4）
- 引擎源码：本仓库 `vendor/PySceneDetect/scenedetect`（上游 Breakthrough/PySceneDetect，BSD-3-Clause）
- 若换机器：`pip install scenedetect --no-deps`（前提是已有 opencv + numpy）

## 跑法
```powershell
$py='E:\ComfyUI\portable\python_embeded\python.exe'
& $py <本技能目录>\scene_report.py "参考片.mp4" --out "输出目录"
```
参数：
- `--threshold 27` 内容检测阈值，调大→切点变少（默认 27，适合剪辑类短视频；动画/渐变转场多时用 32–40）
- `--min-len 15` 最短镜头帧数，防止碎切
- `--max-frames 120` 抽帧上限，超过则等间隔抽
- `--sheet-cols 6` 拼图列数

## 产出
| 文件 | 内容 |
|---|---|
| `scenes.json` | `scenes[]` 每镜 `start_s/end_s/dur_s/start_frame/end_frame/frame_file`；`stats` 含 `scene_count`、`mean_dur`、`median_dur`、`min/max_dur`、`cuts_per_min`、`dur_histogram` |
| `frames/*.jpg` | 每镜中间帧 |
| `contact.jpg` | 全片分镜拼图，带镜号与起始秒 |

## 怎么用它复刻结构
1. 读 `stats.mean_dur` 与 `cuts_per_min`，先定自己的"平均镜头长度目标"。
2. 读 `dur_histogram`，判断片子是"短镜快切型"（0.5–2s 占多数）还是"长镜承接型"（3s+ 占多数）。
3. 按 `scenes[]` 的时间顺序抄**镜头功能序列**（如：双人对话 → 屏幕检索 → 图形分析 → 判词 → 循环），不是抄画面。
4. 用 `contact.jpg` 对照检查自己成片的同类段落时长是否接近。

## 已验证基线（本机实测）
用户认可的示范片（242.77s）：`scene_count=19`、`mean_dur=12.78s`、`median_dur≈3.3s`——说明它是"少数长镜（双人对话）+ 大量 3–5s 信息镜"的交替结构。

## 坑
- **Windows 中文路径**：`cv2.imwrite` 会静默失败（不报错、不落盘）。脚本已改用 `imencode + open().write()`，自己写新脚本时务必照抄 `write_jpg()`。
- 抽帧实现为"每镜重新 open_video + seek"，稳定但慢；长片可减 `--max-frames`。
- 静态卡片型视频（本系列的五力全息卡、检索页）切点会非常密，属正常现象。
