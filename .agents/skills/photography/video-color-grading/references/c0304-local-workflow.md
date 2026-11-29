# C0304：从 S-Log3 原片到成片微调

## 来源与适用范围

案例来自 2026-11-17 至 2026-11-18 的「S-Log3视频转Rec709与人像调色」及「接手并完成 SLog3 调色任务」。前者建立并重做全局基准，尝试多人处理；后者完成重跑、修正红脸和暗脸蒙版，再在成片上微提暗部。「达芬奇与音频修图剪辑软件对比」只是工具选型参考，并未产生这个项目的可编辑工程。

C0304 是室内弱光固定机位群像，1920x1080、`30000/1001` fps、2670 帧、约 89.089 秒，原始 H.264 10-bit 4:2:2 和 48 kHz 立体声 PCM。Sony XML 确认 `S-Log3 / S-Gamut3.Cine`，使用 `SL3SG3CtoR709-800.cube`。C0304 的 YUV 解码用 BT.709 矩阵；这不意味着拍摄 gamma 或 gamut 是 BT.709。

## 迭代取舍

| 信号或反馈 | 怎么定位与处理 |
| --- | --- |
| 第一版整体黄绿，不像预期的 Rec.709 | 同帧对比仅 LUT、去暖色偏移、旧成片，查看灰衣和近中性区域。主要变化来自 LUT 后全局红绿上提、蓝下压。去掉这层、保留基准；不能用正确的 BT.709 标签证明画面无偏色。若按橙色相做选区，仍可能改到木墙。 |
| 画面泛灰、纸张惨白 | 检查黑位、低中间调和亮部纹理。初版低中间调提得过宽，顶端又被统一压低；“白”不是这次抽样中实际高光剪切的证据。先重做基准曲线、保留暗场氛围，才重做脸。 |
| 第一轮人脸处理有硬边和跳变 | 人脸框叠色度阈值不是可靠皮肤分割。人物低分辨率分割也有漏掉深色衣服和后排的记录。改用人物分割与局部肤色解析，并在运动段检查跟踪、羽化和淡入淡出；轨迹计数不等于覆盖或视觉测试。 |
| 人脸略红、最左侧脸和右数第二张暗脸像蒙了灰层 | 不给全场去暖。用皮肤蒙版轻减红；把暗脸的亮度从皮肤内固定抬升改成柔和、限幅的比例增益，面部曝光蒙版比皮肤色度蒙版宽。检查两张脸的脸颊阴影及边缘、灯下正脸是否仍正常。 |
| 在认可的人像版上稍提暗部 | 直接以人像成片为输入，只加亮度曲线，原版保留。第 45 秒同帧中暗侧脸和黑衣更易分辨，黑墙、谱纸和较亮面部基本保留。检查记录包括该同帧和整片解码，不意味着每帧都做了人工视觉检查。 |
| 同时改暗部、主体蒙版和增稳 | 回到 Log 原片，沿用人脸曝光和色度设置，只改主体蒙版，并在最终编码前合入几何变换和暗部曲线。分别检查左侧人物轮廓外的亮边、右数第二位的自然脸部阴影及裁剪后的构图。 |

## 复用原片脚本的边界

案例处理机当时使用 `E:\codex\摄影\scripts\video_subject_face_grade.py`，模型位于同项目 `scripts\models`。脚本已实现 FFmpeg 基础调色、YOLO11n-seg 人物分割（全画面加重叠裁区）、OpenCV YuNet 检测及 IoU 轨迹、BiSeNet 脸部解析、平滑及导出。此技能不包含脚本和权重；在当前主机核实实际位置和依赖后才能复跑，不把历史盘符当成本机路径。

- 用脚本 `--help` 确认当前接口。历史路径要求 `--input`、`--output`、`--ffmpeg`、`--lut-dir`、`--yolo-model`、`--yunet-model` 和 `--face-parser-model`。三种模型分别为 `yolo11n-seg.onnx`、`face_detection_yunet_2023mar.onnx`、`face_parsing_resnet18.onnx`。先用 `--start-time 45 --max-frames 150` 输出约 5 秒工作样片；去掉 `--max-frames` 并回到 `--start-time 0` 才是整片。换一个起点试遮挡或转头，预览开头的轨迹会重新初始化。
- 脚本固定尺寸、帧率、画面分区、LUT 名和导出设置，只映射第一条音轨，并使用 `-shortest`。换片先核对这些、模型输出类别/尺寸和音轨时长，不照搬本片参数。解析结果须缩放回对应人脸裁区再合成。案例用 `sum(alpha * delta) / max(sum(alpha), 1)` 处理蒙版叠加以保留低 alpha 羽化。相对增益是显示域的 RGB 增益，不是场景线性曝光档数。
- 基础转换段 `scale=in_color_matrix=bt709:in_range=auto:out_range=pc,format=gbrpf32le,lut3d=file=SL3SG3CtoR709-800.cube:interp=tetrahedral` 以原 LUT 目录为解码工作目录。后续进入 `bgr24` 的 OpenCV 局部管线，最终为 8-bit `yuv420p`，**不是全程 10-bit**。对 10-bit 交付需求，先换成经过验证的高位深路径。
- 该脚本按当时环境使用 ONNX Runtime DirectML/CPU、FFmpeg NVENC；确认本机可实际运行后再长跑。FFmpeg 与 ffprobe 通常同在安装目录的 `bin`。脚本使用固定 `%TEMP%\codex_face_skin_unify` 暂存模型和日志，不并发运行同一脚本；结束时会替换 `--output`，因此传入新的工作路径。原片中 PCM 在初次出片时转为 AAC，保留了音频内容但不是 bit-for-bit 复制。
- 远程复跑前用 `py -0p` 找已安装的解释器；该机曾遇到 `python` 命中 Microsoft Store 别名，实际用 `py -3.12` 或对应绝对路径。解析模型若报推理异常，对照当前实现确认请求的是 `parser.get_outputs()[0].name`，不把整段失败当无人脸。卡上 `F:\PRIVATE\M4ROOT\GENERAL\LUT` 是历史源；换到长期处理主机时，先确认对应厂家 LUT 和三个模型可在本地读取。

## 成片暗部微提亮的实际曲线

仅对确认是 8-bit limited-range Rec.709 的输入使用以下案例参数。黑、白名义码值为 16、235。`Y <= 22` 与 `Y >= 112` 不动；中间平滑过渡，峰值加 4 个 Y 码值（约 1.8 IRE），`Y=49..78` 是权重平台。U/V 不做调色。不要搬到 full range、10-bit 或 Log；正式编码仍会有损，不能声称所有未调像素逐位相同。

PowerShell。先把 `$src`、`$stage` 改为已确认的输入和不存在的工作输出路径，核实音轨和 NVENC 能力。

```powershell
$src = 'C0304_Rec709_subject_face.mp4'
$stage = 'C0304_Rec709_shadow_lift.encoding.mp4'
$curve = "lutyuv=y='st(0,clip((val-22)/27,0,1));st(1,clip((112-val)/34,0,1));val+floor(0.5+4*ld(0)*ld(0)*(3-2*ld(0))*ld(1)*ld(1)*(3-2*ld(1)))'"

ffmpeg -hide_banner -v error -xerror -n -i $src -map 0:v:0 -map '0:a?' `
  -vf $curve -c:v h264_nvenc -preset p6 -tune hq -rc vbr -b:v 16M `
  -maxrate 20M -bufsize 32M -spatial-aq 1 -temporal-aq 1 -pix_fmt yuv420p `
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv `
  -c:a copy -movflags +faststart $stage
if ($LASTEXITCODE -ne 0) { throw 'Shadow-lift export failed' }

ffprobe -v error -show_streams -show_format -of json $stage
if ($LASTEXITCODE -ne 0) { throw 'Probe failed' }
ffmpeg -hide_banner -v error -xerror -i $stage -map 0:v:0 -map '0:a?' -f null NUL
if ($LASTEXITCODE -ne 0) { throw 'Decode check failed' }
```

在 Unix 上把 `NUL` 换为 `/dev/null`，并用相应的 shell 续行写法。对比 `$src` 和 `$stage` 同一时间点的实际解码画面，确认前后视频帧数/时长、原色/传输/矩阵/范围、音轨数量与时长符合预期，再移至正式文件名。这里的 16 Mbps H.264 是案例交付要求，不是所有分辨率和场景的默认值。

## 已交付的暗部、蒙版和轻增稳版

- 全片从原始 `C0304.MP4` 重跑，使用 `--subject-mask-mode conservative`。在匹配几何和时间轴的基础 Rec.709 全片上估计运动；`--post-filter` 接在脚本内的 BT.709 limited-range `yuv420p` 转换之后，依次应用 `vidstabtransform` 和亮度曲线，只对正式画面做一次有损编码。该版的曲线是把上例的 `+4*` 改为 `+5*`，即峰值多 1 个名义 Y 码值（相对于同一基准，不是新旧成片逐像素之差）；黑位、亮部的曲线端点不变。
- 最终使用 `vidstabtransform=input=full.trf:smoothing=20:optzoom=0:zoom=2:crop=black:maxshift=5:maxangle=0.003:interpol=bicubic`。短样 2.5% 固定放大偏紧，最终减到 2%；变换参数、黑边检查和抽样收益见 [裁剪增稳复跑记录](masks-and-stabilization.md#c0304-正式交付)。换片、裁区或起点时重做运动估计，不能复用该变换文件。
- RTX 5060 主机这次用逐帧分割处理 2670 帧，完整渲染约 29 分钟，不含下载、验收或同步。以实际短样估新片耗时，不能用同一速度外推 4K 或不同人数的素材。成片 1080p、`30000/1001` fps，H.264 BT.709/AAC 48 kHz 双声道，音视频均为 89.089 秒；通过整片解码及开头、中段、近结尾的同帧抽查。文件 `C0304_Rec709_暗部微亮_精细蒙版_轻增稳.mp4` 和 45 秒对比图已写入原录音项目的本地 OneDrive 同步目录，旧版保留；当次未做云端回读。
