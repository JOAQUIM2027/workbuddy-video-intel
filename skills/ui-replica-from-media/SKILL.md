---
name: ui-replica-from-media
description: 从视频关键帧或照片里提炼配色板、明暗饱和分布、版式分区矩形与文字层级（字号 px），产出 design_tokens.json + 色板图 + 版式标注图，用于按别人的视觉做自己的页面、封面、卡片。用户说「照这个配色做」「扒他的版式」「这套视觉我要复刻」时使用。
---

# 配色与版式提炼（本地免 key）

## 何时用
- 拿到一条参考片/一张参考海报，要**复刻它的配色与版式**到自己的封面、卡片、落地页。
- 要检查自己的成片色彩是否跑偏（主色占比、暗部比例）。
- 要给一张新图定设计 token（背景色/文字色/强调色 + 三档字号）。

不用于：语义识别（图里是什么产品、什么人）、OCR 长文本。

## 环境
- 解释器：`E:\ComfyUI\portable\python_embeded\python.exe`（cv2 + numpy，纯本地，不需任何 API key）
- 上游参考实现：本仓库 `vendor/screenshot-to-code`（abi/screenshot-to-code，截图→HTML，需自备 LLM key，属可选增强）

## 跑法
```powershell
$py='E:\ComfyUI\portable\python_embeded\python.exe'
& $py <本技能目录>\palette_layout.py "参考.mp4" --out "输出目录" --frames 6 --top 8
```
- 图片输入直接给路径；视频按 `--frames` 等间隔抽帧，取中间帧为版式基准。
- `--top 8` 主色板色数。

## 产出
| 文件 | 内容 |
|---|---|
| `design_tokens.json` | `palette[]`（hex/rgb/占比，按占比降序）、`luminance`（均值/std/暗部比/亮部比）、`saturation`、`layout_blocks[]`（归一化 x,y,w,h）、`text_levels[]`（大/中/小三级 px 中位数与范围） |
| `palette.png` | 色板条（hex + 占比） |
| `layout.png` | 原图叠版式块框，带块号 |

## 怎么用它落地
1. `palette[0]` → 画布底色；`palette[1..2]` → 压暗边/渐变；`palette` 中**占比小但饱和度高**的那色 → 强调色（钩子数字、警示）。
2. `layout_blocks` 的 y 值就是**纵向节奏**：标题在 y<0.15、主视觉 0.2–0.6、结论条 0.78–0.85、字幕 0.88+ 这类规律可直接抄。
3. `text_levels.large/medium/small` 的 px 中位数换算出字号比例（大:中:小），迁移到自己画布按宽度比例缩放。

## 本机实测基线
示范片取中间帧：主色 `#0F2646` 41%、`#0A1C37` 23%、`#0C1F3B` 15%——与既定深蓝科技底一致；识别出 6 个版式块（标题、五力图形、结论文字、字幕条、人物小窗、底栏）。

## 坑
- **中文路径**：读图用 `np.fromfile + imdecode`，写图用 `imencode + open().write()`（脚本已处理）。
- `cv2.VideoCapture` 打开中文路径视频在部分 Windows 环境会失败；若报"无法打开视频"，先用 ffmpeg 抽帧到纯英文路径再喂图片。
- k-means 为自实现简化版（无 sklearn），同色系会被拆成多档属正常。
- `layout_blocks` 只做"块级"分区，不识别控件类型；控件语义交给视觉模型判断。
