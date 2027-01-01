# workbuddy-video-intel

豆包 / WorkBuddy 可调用的**视频结构拆解**与**视觉复刻**能力包。两个开源项目 + 两套已跑通的封装脚本。

## 一、装了什么

| 能力 | 上游项目 | 热度（核实于 2027-01-01） | 许可 |
|---|---|---|---|
| 视频结构拆解（分镜/节奏/转场时间轴） | [Breakthrough/PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | ★5,961 · forks 666 · 最近推送 2026-12-31 | BSD-3-Clause |
| 截图/关键帧→页面复刻（配色、版式、代码） | [abi/screenshot-to-code](https://github.com/abi/screenshot-to-code) | ★81,977 · forks 10,006 · 最近推送 2026-11-15 | MIT |

两个项目均为社区高热度、issue 活跃、近期仍在维护。源码快照在 `vendor/`，仅保留运行所需部分（去除 .git / CI / 博客站点）。

## 二、目录

```
skills/
  video-structure-scene/     scene_report.py + SKILL.md    视频结构拆解（可直接被豆包调用）
  ui-replica-from-media/     palette_layout.py + SKILL.md  配色与版式提炼（免 API key）
  video-pacing-tighten/      tighten.py + SKILL.md         成片紧凑化（去停顿/检索段3.5×/截长尾）
  voice-performance-minimax/ pause_calibration.py + SKILL.md  Minimax 配音表演（句眼停顿+语速）
vendor/
  PySceneDetect/             上游源码快照（scenedetect 包）
  screenshot-to-code/        上游源码快照（React + FastAPI，可选增强，需自备 LLM key）
```

## 三、本机安装状态

- `scenedetect 0.7.4` 已装入 `E:\ComfyUI\portable\python_embeded`（该环境已有 cv2 5.1.0 + numpy 2.5.4）
- CLI：`E:\ComfyUI\portable\python_embeded\Scripts\scenedetect.exe`
- 无需额外 API key 即可跑全部拆解与提炼功能

## 四、快速验证

```powershell
$py='E:\ComfyUI\portable\python_embeded\python.exe'
$root='E:\Doubao\工具\workbuddy-video-intel'
& $py "$root\skills\video-structure-scene\scene_report.py" "参考片.mp4" --out "$root\_test\scene"
& $py "$root\skills\ui-replica-from-media\palette_layout.py" "参考片.mp4" --out "$root\_test\tokens"
```

## 五、可选增强：screenshot-to-code

`vendor/screenshot-to-code` 为完整可运行项目（后端 FastAPI + 前端 Vite）。把界面截图直接转成 HTML/Tailwind 代码需要 LLM API key（OpenAI / Anthropic / Gemini 任一）。在 `.env` 里配置后：

```powershell
cd vendor\screenshot-to-code
docker compose up -d            # 或分别启动 backend / frontend
```

无 key 时，用 `skills/ui-replica-from-media` 的本地提炼结果（配色 + 版式块 + 字号层级）配合视觉模型手写页面，效果足够复刻封面与卡片。

## 六、坑位备忘

- **Windows 中文路径**：`cv2.imwrite / imread` 会静默失败，全部脚本改用 `imencode/imdecode + 文件流`。
- `cv2.VideoCapture` 打开中文路径视频可能失败，必要时先用 ffmpeg 抽帧到英文路径。
- 阈值调参：`--threshold` 越大切点越少；动画与渐变转场多的片子用 32–40。

## 七、许可证

- `vendor/PySceneDetect`：BSD-3-Clause，见其 LICENSE
- `vendor/screenshot-to-code`：MIT，见其 LICENSE
本仓库自身的封装脚本（`skills/*/`）随本仓库分发，可自由复用。
