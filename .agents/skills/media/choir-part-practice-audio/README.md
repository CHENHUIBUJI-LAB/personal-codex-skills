# 合唱分声部练习 · v2.1.1

将合唱谱转写成分声部钢琴练习音频和带游标的四声部五线谱视频。扫描谱需要先识谱、校对并生成结构化工程，之后可以在本地反复渲染。

- 默认输出女高、女低、男高、男低及合唱各一份 MP3 和 MP4。
- 分声部用钢琴演奏目标声部，其余三部全程以较弱的长笛音色伴奏，峰值为 5040/32768。合唱版使用钢琴。
- 视频为 1440 × 1080、30 fps，每页三组四声部谱表，右上角常驻中文声部标记。

## 安装与使用

将整个 `choir-part-practice-audio` 文件夹复制到 `~/.codex/skills/`。准备 Python 3.10+、支持 libx264 和 AAC 的 FFmpeg、中文字体，并安装依赖。

```sh
python -m pip install numpy Pillow verovio resvg-py pypdfium2
```

**钢琴渲染需要另行准备两个音色文件**，放入技能的 `assets/` 目录。仓库提供了[来源、许可和处理说明](assets/LICENSE.txt)。

- `salamander-piano-v8-stereo.npz`
- `steinman-recording-suite-ir.wav`

在 Codex 中附上乐谱并输入以下请求。

> 用 $choir-part-practice-audio 逐小节校对这份合唱谱，生成原速四声部练习音频、合唱音频和对应的五个动态曲谱视频。

已有结构化工程时，按[工程格式与渲染命令](references/dynamic-score-video.md)运行。FFmpeg 可加入 PATH，或用 `--ffmpeg` 指定可执行文件路径。
