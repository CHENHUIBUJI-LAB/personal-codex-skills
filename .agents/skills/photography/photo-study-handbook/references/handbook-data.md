# 手册数据

UTF-8 JSON，图片相对路径以 JSON 所在目录为基准。不要把网络 URL 写入 `image`；先通过获准的来源取得本地图片。

```json
{
  "title": "夜景人像学习手册",
  "subtitle": "一张参考图，一次有目标的练习",
  "slug": "night-portrait",
  "series_notes": [],
  "photos": [
    {
      "id": "01",
      "title": "红色侧光与街道纵深",
      "image": "reference.jpg",
      "source": {
        "author": "作者署名，未知则写未确认",
        "url": "原帖 URL；没有则省略",
        "note": "输入形式、图像版本及影响分析的限制"
      },
      "crop": [0, 0, 1200, 1800],
      "palette": {
        "colors": 6,
        "exclude": [],
        "note": "取样区域的实际限制"
      },
      "takeaway": "先建立明暗和空间，再用一处主色控制视觉重心。",
      "annotations": [
        {"kind": "rect", "xy": [0.3, 0.2, 0.35, 0.4], "label": "主体"},
        {"kind": "arrow", "xy": [0.1, 0.95, 0.5, 0.6], "label": "引导线"}
      ],
      "diagrams": [
        {
          "title": "机位与灯位",
          "view": "俯视",
          "status": "建议",
          "caption": "供复拍搭建，不代表已知原现场",
          "items": [
            {"kind": "subject", "x": 0.5, "y": 0.3, "label": "人物"},
            {"kind": "camera", "x": 0.5, "y": 0.78, "label": "相机"},
            {"kind": "light", "x": 0.83, "y": 0.25, "label": "红光"}
          ],
          "arrows": [
            {"from": [0.81, 0.25], "to": [0.53, 0.3], "color": "#bc4040", "dashed": true},
            {"from": [0.5, 0.73], "to": [0.5, 0.34], "color": "#52665b", "dashed": true}
          ]
        }
      ],
      "findings": [
        {
          "topic": "构图",
          "status": "观察",
          "text": "主体偏右，左侧留给环境。",
          "evidence": "人脸中心落在画面右半部，左侧可见完整街道。",
          "action": "先留出街道，再调整人物位置。"
        }
      ],
      "recipe": [
        {"step": "搭场景", "text": "选择安全静止的布景，先确定环境亮度。"},
        {"step": "定机位", "text": "调整高度与距离，先匹配人物和背景的相对关系。"}
      ],
      "settings": [
        {"name": "曝光", "value": "按人物运动和环境亮度现场试拍", "basis": "建议"}
      ],
      "exercise": {
        "variable": "灯光的水平角度",
        "fixed": "固定机位、曝光、灯距、灯功率和人物姿态",
        "variants": ["较正面", "侧前方", "更靠侧面"],
        "judge": "比较脸部明暗交界、鼻影和背景分离，选择最接近参考图的一张。"
      },
      "pitfalls": [
        {"symptom": "红色亮部没有层次", "fix": "先检查红通道是否饱和，再降低灯输出或曝光。"}
      ]
    }
  ]
}
```

这是结构示例，不是某张未提供图片的分析结论。实际 JSON 必须针对已查看的图片改写。

## 关键约定

- `title`、`slug`、非空 `photos` 必填；每张图至少有 `title`、`image`、`source.note`、`takeaway`、非空 `findings` 和 `recipe`。其他内容按实际需要填写。
- `slug` 只含小写 ASCII 字母、数字和连字符，用于输出文件名。
- `crop` 为 EXIF 方向校正后原图的 `[左, 上, 宽, 高]` 像素范围。不填则使用整张图片。它只决定显示和取样范围，原文件不改变。
- 横置上传且没有正确 EXIF 方向的图片可用 `rotate: 90/180/270` 指定顺时针阅读方向。先校正 EXIF，再旋转，最后裁切；`crop` 和标注均以旋转后的图为准。源文件不改写。
- 顶层可选 `introduction` 是段落字符串数组。PDF 将其放在带作品索引的首页，HTML 放在正文之前。`source.stats` 可写索引中的“赞 / 藏 / 评”快照；完整日期、取数时间及统计范围仍写入 `source.note` 或引言。`source.url` 在 HTML 和 PDF 中生成可点击的“打开原帖”。
- `palette.colors` 为 3-10 个聚类，默认 6；`exclude` 是相对于作品区域的归一化矩形列表 `[x,y,w,h]`，用于排除界面、边框或已知覆盖物。不要为了“好看”排除作品真实内容。最多缩小到长边 320 像素，用 Pillow 最大覆盖初始化及 `kmeans=10` 细化，不抖动，按实际像素计数；显示百分比使用最大余数法，总和为 100%。透明像素按白底显示，非 sRGB 模式尽可能根据 ICC 转为 sRGB。最大覆盖初始化用于减少白背景占多数时，多个近白聚类挤掉小面积主体颜色的问题。
- 取色是显示图像的近似统计；有 JPEG 压缩、滤镜、截图叠字或色彩管理限制时保留说明。不同文件版本、区域和聚类数的结果不可当作同一口径直接比较。
- `annotations.kind` 支持 `rect`、`line`、`arrow`、`thirds`。`rect.xy` 为 `[x,y,w,h]`；线和箭头为 `[起点x,起点y,终点x,终点y]`。标注坐标相对于作品区域，不是截图全图。`thirds` 不需要 `xy`。`color` 可省略，默认黄色。标签尽量短。
- `diagrams` 建议 1-2 张，也可省略。`items.kind` 支持 `subject`、`camera`、`light`、`reflector`、`background`。图解位置相对于整个示意图；建议 x 在 0.15-0.85，y 在 0.15-0.78，给标签留出空间。可用 `color` 设置灯光/物体颜色。箭头坐标同样归一化。
- 图解 `status` 仅为 `来源`、`推断` 或 `建议`，`view`、`caption` 必填；默认实线箭头表示图中明确关系，推断/建议用 `dashed: true`。`background` 只是局部环境示意，不表示精确比例。
- `findings.status` 与 `settings.basis` 使用 `观察`、`来源`、`推断`、`建议`。`evidence` 写依据，`action` 写可复用做法。没有证据时不写“来源”。
- 脚本读取当前文件的相机、镜头、焦距、快门、光圈、ISO 和拍摄时间 EXIF；以独立说明呈现，不从 JSON 的建议参数伪造 EXIF。
- 若实际检查发现元数据损坏或明显异常，可给该照片写 `exif_warning`，说明具体异常。输出会以警示取代普通参数展示，但脚本的终端测量结果仍保留原始字段。不要只因为参数少见就断言异常。
- 输入保留真实换行；段落用完整自然句。排版会自动续页，不必把必要分析压缩成极短口号。
- 可用 `series_notes` 写系列共性和变化，需注明对应图片编号。单图不必填。

## 调用

```bash
python scripts/build_handbook.py /path/analysis.json --output-dir /path/outputs
python scripts/build_handbook.py /path/analysis.json --output-dir /path/outputs --html-only
```

`--html-only` 只要求 Pillow，不要求 reportlab。它仍生成构图和布光 SVG、色板、练习内容；正常交付优先同时生成 PDF。脚本不会访问网络，不会修改输入图片或分析 JSON，不会运行 JSON 中的命令。
