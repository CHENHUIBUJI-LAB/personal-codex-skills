#!/usr/bin/env python3
"""Render evidence-labelled photography notes; never infer content from pixels."""

import argparse
import base64
import html
import io
import json
import math
import re
from pathlib import Path

from PIL import Image, ImageCms, ImageDraw, ImageOps

STATUSES = {"观察", "来源", "推断", "建议"}
INK, MUTED, GREEN, RED = "#232a28", "#59645f", "#2a6a58", "#b84846"


def esc(value):
    return html.escape(str(value), quote=True)


def color(value):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Color must be #RRGGBB: " + str(value))
    return value


def coords(values, size=4):
    if len(values) != size or any(
        not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1
        for v in values
    ):
        raise ValueError("Coordinates must be finite normalized values: " + str(values))
    return values


def box(values):
    x, y, w, h = coords(values)
    if w <= 0 or h <= 0 or x + w > 1.000001 or y + h > 1.000001:
        raise ValueError("Rectangle extends outside the image: " + str(values))
    return x, y, w, h


def status(value):
    if value not in STATUSES:
        raise ValueError("Unknown evidence status: " + str(value))
    return value


def read_photo(data, base):
    path = (base / data["image"]).resolve()
    with Image.open(path) as original:
        exif = original.getexif()
        try:
            exif_detail = exif.get_ifd(0x8769)
        except (KeyError, TypeError, ValueError):
            exif_detail = {}
        fields = {}
        for tag, label in (
            (271, "品牌"), (272, "机身"), (42036, "镜头"), (37386, "焦距"),
            (33434, "曝光时间"), (33437, "光圈"), (34855, "ISO"), (36867, "拍摄时间")
        ):
            val = exif_detail.get(tag, exif.get(tag))
            if val is not None:
                if tag == 33434:
                    seconds = float(val)
                    val = f"1/{round(1 / seconds)} s" if 0 < seconds < 1 else f"{seconds:g} s"
                elif tag == 33437:
                    val = f"f/{float(val):g}"
                elif tag == 37386:
                    val = f"{float(val):g} mm"
                fields[label] = str(val).strip()
        im = ImageOps.exif_transpose(original).copy()
        icc = original.info.get("icc_profile")
    notices = []
    rotation = data.get("rotate", 0)
    if type(rotation) is not int or rotation not in (0, 90, 180, 270):
        raise ValueError("rotate must be 0, 90, 180, or 270 clockwise degrees")
    if rotation:
        im = im.transpose({90: Image.Transpose.ROTATE_270,
                           180: Image.Transpose.ROTATE_180,
                           270: Image.Transpose.ROTATE_90}[rotation])
        notices.append(f"阅读方向顺时针旋转 {rotation} 度，未改变源文件。")
    if icc and im.mode in ("RGB", "RGBA", "CMYK"):
        try:
            alpha = im.getchannel("A") if im.mode == "RGBA" else None
            im = ImageCms.profileToProfile(
                im.convert("RGB") if alpha is not None else im,
                ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                ImageCms.createProfile("sRGB"), outputMode="RGB"
            )
            if alpha is not None:
                im.putalpha(alpha)
        except (ImageCms.PyCMSError, OSError, ValueError) as error:
            notices.append("ICC 转换失败，按普通 RGB 显示；色板存在色彩管理误差：" + str(error))
    elif not icc:
        notices.append("文件没有 ICC 描述，色板按 sRGB 近似解释。")
    if "A" in im.getbands() or "transparency" in im.info:
        rgba = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), rgba).convert("RGB")
        notices.append("透明区域按白底显示并参与取样。")
    else:
        im = im.convert("RGB")
    crop = data.get("crop", [0, 0, im.width, im.height])
    if len(crop) != 4 or any(type(v) is not int for v in crop):
        raise ValueError("crop must contain four integer pixel values")
    x, y, w, h = crop
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > im.width or y + h > im.height:
        raise ValueError(f"crop {crop} is outside {im.size}")
    palette_spec = data.get("palette", {})
    count = palette_spec.get("colors", 6)
    if type(count) is not int or not 3 <= count <= 10:
        raise ValueError("palette.colors must be an integer from 3 to 10")
    # Crop only for pixel measurement; display uses clipping of the full source.
    sample = im.crop((x, y, x + w, y + h))
    sample.thumbnail((320, 320), Image.Resampling.LANCZOS)
    mask = Image.new("L", sample.size, 255)
    pen = ImageDraw.Draw(mask)
    for excluded in palette_spec.get("exclude", []):
        ex, ey, ew, eh = box(excluded)
        left, top = int(ex * sample.width), int(ey * sample.height)
        right = min(sample.width, math.ceil((ex + ew) * sample.width))
        bottom = min(sample.height, math.ceil((ey + eh) * sample.height))
        pen.rectangle((left, top, right - 1, bottom - 1), fill=0)
    sample_pixels, mask_pixels = sample.load(), mask.load()
    pixels = [sample_pixels[x, y] for y in range(sample.height) for x in range(sample.width)
              if mask_pixels[x, y]]
    if not pixels:
        raise ValueError("Palette exclusions removed every pixel")
    packed = Image.new("RGB", (len(pixels), 1))
    packed.putdata(pixels)
    # Preserve distinct accent colors before refining the pixel-weighted centers.
    reduced = packed.quantize(colors=count, method=Image.Quantize.MAXCOVERAGE,
                              kmeans=10, dither=Image.Dither.NONE)
    lookup = reduced.getpalette()
    clusters = sorted(reduced.getcolors(), reverse=True)
    raw_percent = [100 * n / len(pixels) for n, _ in clusters]
    rounded = [math.floor(v) for v in raw_percent]
    for i in sorted(range(len(rounded)), key=lambda i: raw_percent[i] - rounded[i], reverse=True)[:100 - sum(rounded)]:
        rounded[i] += 1
    palette = []
    for (n, index), percent in zip(clusters, rounded):
        rgb = lookup[3 * index:3 * index + 3]
        palette.append({"hex": "#" + "".join(f"{v:02x}" for v in rgb), "percent": percent, "pixels": n})
    buffer = io.BytesIO()
    im.save(buffer, format="PNG")
    return {
        **data, "_image": im, "_uri": "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode(),
        "_crop": crop, "_palette": palette, "_sample_count": len(pixels),
        "_sample_size": sample.size, "_notices": notices, "_exif": fields
    }


def shape(kind, **values):
    return {"kind": kind, **values}


def line(x1, y1, x2, y2, stroke=GREEN, width=1.6, dashed=False):
    return shape("line", x1=x1, y1=y1, x2=x2, y2=y2, stroke=stroke, width=width, dashed=dashed)


def arrow(x1, y1, x2, y2, stroke=GREEN, width=1.6, dashed=False):
    angle = math.atan2(y2 - y1, x2 - x1)
    length = max(5, width * 3)
    points = [(x2, y2)]
    points += [(x2 - length * math.cos(angle + offset), y2 - length * math.sin(angle + offset))
               for offset in (-0.45, 0.45)]
    return [line(x1, y1, x2, y2, stroke, width, dashed),
            shape("polygon", points=points, fill=stroke)]


def text(x, y, value, fill=INK, size=10, anchor="middle"):
    return shape("text", x=x, y=y, text=str(value), fill=fill, size=size, anchor=anchor)


def diagram_scene(spec, width=300, height=152):
    status(spec["status"])
    if spec["status"] == "观察":
        raise ValueError("A reconstructed layout must be labelled 来源, 推断 or 建议")
    if not spec.get("view") or not spec.get("caption"):
        raise ValueError("Diagram needs view and caption")
    result = []
    for item in spec.get("arrows", []):
        ax, ay = coords(item["from"], 2)
        bx, by = coords(item["to"], 2)
        result += arrow(ax * width, ay * height, bx * width, by * height,
                        color(item.get("color", GREEN)), dashed=item.get("dashed", False))
    for item in spec["items"]:
        nx, ny = coords([item["x"], item["y"]], 2)
        x, y, kind = nx * width, ny * height, item["kind"]
        stroke = color(item.get("color", INK))
        if kind == "subject":
            result += [shape("circle", cx=x, cy=y - 4, r=6, fill="#ffffff", stroke=stroke),
                       line(x - 10, y + 8, x + 10, y + 8, stroke)]
        elif kind == "camera":
            result += [shape("rect", x=x - 10, y=y - 6, w=20, h=13, fill="#ffffff", stroke=stroke),
                       shape("circle", cx=x, cy=y, r=4, fill="#ffffff", stroke=stroke)]
        elif kind == "light":
            result += [shape("rect", x=x - 11, y=y - 6, w=22, h=12, fill=stroke, stroke=stroke),
                       line(x, y + 6, x, y + 12, stroke)]
        elif kind == "reflector":
            result += [line(x - 9, y - 8, x + 9, y + 8, stroke, 3)]
        elif kind == "background":
            result += [shape("rect", x=x - 26, y=y - 6, w=52, h=12, fill="#e9eeeb", stroke=stroke)]
        else:
            raise ValueError("Unknown diagram item: " + kind)
        result.append(text(x, y + 27, item["label"], size=10))
    return result


def annotation_scene(photo, width, height):
    result = []
    unit = width / 300
    for item in photo.get("annotations", []):
        kind = item["kind"]
        stroke = color(item.get("color", "#f3cf59"))
        if kind == "thirds":
            for factor in (1 / 3, 2 / 3):
                result.extend([line(width * factor, 0, width * factor, height, stroke, 1.2 * unit, True),
                               line(0, height * factor, width, height * factor, stroke, 1.2 * unit, True)])
            continue
        a, b, c, d = box(item["xy"]) if kind == "rect" else coords(item["xy"])
        if kind == "rect":
            result.append(shape("rect", x=a * width, y=b * height, w=c * width, h=d * height,
                                fill="none", stroke=stroke, width=2 * unit))
        elif kind in ("line", "arrow"):
            args = (a * width, b * height, c * width, d * height, stroke, 2 * unit)
            result.extend(arrow(*args) if kind == "arrow" else [line(*args)])
        else:
            raise ValueError("Unknown annotation: " + kind)
        if item.get("label"):
            label = item["label"]
            label_width = (len(label) * 11 + 8) * unit
            tx = min(a * width, max(0, width - label_width))
            ty = max(15 * unit, b * height)
            result.append(shape("rect", x=tx, y=ty - 14 * unit, w=label_width,
                                h=17 * unit, fill="#1a2520", stroke="none"))
            result.append(text(tx + 4 * unit, ty, label, "#ffffff", 11 * unit, "start"))
    return result


def svg_shapes(scene):
    parts = []
    for item in scene:
        kind = item["kind"]
        stroke = esc(item.get("stroke", "none"))
        fill = esc(item.get("fill", "none"))
        common = f'stroke="{stroke}" fill="{fill}" stroke-width="{item.get("width", 1.2):g}"'
        if kind == "line":
            dash = ' stroke-dasharray="4 3"' if item.get("dashed") else ""
            parts.append(f'<line x1="{item["x1"]:g}" y1="{item["y1"]:g}" x2="{item["x2"]:g}" y2="{item["y2"]:g}" {common}{dash}/>')
        elif kind == "rect":
            parts.append(f'<rect x="{item["x"]:g}" y="{item["y"]:g}" width="{item["w"]:g}" height="{item["h"]:g}" {common}/>')
        elif kind == "circle":
            parts.append(f'<circle cx="{item["cx"]:g}" cy="{item["cy"]:g}" r="{item["r"]:g}" {common}/>')
        elif kind == "polygon":
            points = " ".join(f"{x:g},{y:g}" for x, y in item["points"])
            parts.append(f'<polygon points="{points}" {common}/>')
        elif kind == "text":
            parts.append(f'<text x="{item["x"]:g}" y="{item["y"]:g}" font-size="{item["size"]:g}" text-anchor="{item["anchor"]}" fill="{fill}">{esc(item["text"])}</text>')
    return "".join(parts)


def palette_note(photo):
    w, h = photo["_sample_size"]
    note = (
        f'显示像素近似占比；区域 {photo["_crop"]}；缩小至 {w}×{h}，'
        f'有效取样 {photo["_sample_count"]:,} 像素，最大覆盖初始化及K均值细化，整数占比合计 100%。'
    )
    extra = photo.get("palette", {}).get("note", "")
    return note + (" " + extra if extra else "") + " " + " ".join(photo["_notices"])


def exif_note(photo):
    if photo.get("exif_warning"):
        return "当前文件 EXIF 异常：" + photo["exif_warning"] + " 不作为原拍参数使用。"
    if photo["_exif"]:
        return "当前文件 EXIF：" + "；".join(k + " " + v for k, v in photo["_exif"].items())
    return "当前文件未读到相机曝光 EXIF。下文参数仅按其标签解释。"


def source_note(photo):
    source = photo["source"]
    parts = [source.get("author", "作者未确认"), source["note"]]
    return " | ".join(parts)


def source_markup(photo):
    text = esc(source_note(photo))
    url = photo["source"].get("url")
    if url:
        if not url.startswith(("https://", "http://")):
            raise ValueError("Source links must use HTTP or HTTPS")
        text += f' | <a href="{esc(url)}">打开原帖</a>'
    return text


def html_photo(photo):
    x, y, w, h = photo["_crop"]
    im = photo["_image"]
    drawing = svg_shapes(annotation_scene(photo, w, h))
    check = '<input type="checkbox" checked aria-label="显示新增构图标注"><span>构图标注</span>'
    return (
        '<label class="photo">' + check +
        f'<svg role="img" aria-label="{esc(photo["title"])}" viewBox="0 0 {w} {h}">'
        f'<image x="{-x}" y="{-y}" width="{im.width}" height="{im.height}" href="{photo["_uri"]}"/>'
        f'<g class="annotations">{drawing}</g></svg></label>'
    )


def html_diagram(spec):
    return (
        f'<section class="diagram"><h3>{esc(spec["title"])} <small>{esc(spec["view"])} · {esc(spec["status"])}</small></h3>'
        f'<svg role="img" aria-label="{esc(spec["title"])}" viewBox="0 0 300 152">{svg_shapes(diagram_scene(spec))}</svg>'
        f'<p class="caption">{esc(spec["caption"])}</p></section>'
    )


CSS = """
*{box-sizing:border-box}body{margin:0;background:#e9edeb;color:#232a28;font-family:"DengXian","Microsoft YaHei",sans-serif;line-height:1.7;letter-spacing:0}
main{max-width:1000px;margin:auto;background:white;padding:38px 48px}h1{font-size:30px;line-height:1.35;margin:0 0 10px}h2{font-size:23px;line-height:1.4;margin:0 0 14px}h3{font-size:15px;margin:16px 0 5px}p{margin:8px 0}
header{border-bottom:3px solid #2a6a58;padding-bottom:20px;margin-bottom:28px}.kicker{color:#2a6a58;font-size:12px;font-weight:bold}
.subtitle,.caption,small{color:#59645f}.caption{font-size:12px;overflow-wrap:anywhere}small{font-weight:normal;font-size:11px}
article{padding:12px 0 36px;border-bottom:1px solid #ccd7d0;margin-bottom:28px}.lead{font-size:17px;border-left:3px solid #b84846;padding-left:14px}
.visual{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:24px;align-items:start}.photo{display:block;font-size:12px;color:#59645f}.photo input{accent-color:#2a6a58}.photo svg{display:block;width:100%;height:auto;max-height:620px;margin-top:8px}.photo input:not(:checked)~svg .annotations{display:none}
svg text{font-family:"DengXian","Microsoft YaHei",sans-serif}.diagram{border-bottom:1px solid #d6dfd9;padding-bottom:9px}.diagram svg{display:block;width:100%;height:auto}
.palette{display:flex;height:34px;margin-top:8px}.palette span{min-width:0}.swatches{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:12px;margin:10px 0}.chip{display:inline-block;width:12px;height:12px;margin-right:6px;border:1px solid #ccc;vertical-align:middle}
.finding{padding:10px 0;border-bottom:1px solid #e1e7e3}.finding h3{margin:0}.tag{font-size:11px;font-weight:normal;color:#2a6a58;margin-left:8px}
.recipe{padding-left:22px}.recipe li{padding:6px 0}table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:8px;text-align:left;vertical-align:top;border-bottom:1px solid #d9e1dc;overflow-wrap:anywhere}
.exercise{background:#f2f6f3;border-left:3px solid #2a6a58;padding:12px 16px;margin:20px 0}.pitfall{margin:10px 0}footer{font-size:12px;color:#59645f}
@media(max-width:650px){main{padding:24px 18px}.visual{grid-template-columns:1fr}h1{font-size:26px}h2{font-size:21px}.photo svg{max-height:none}td,th{padding:7px 5px}}
@media print{body{background:white}main{padding:0;max-width:none}.photo input,.photo>span{display:none}article{break-before:page}.visual{grid-template-columns:1fr 1fr}.finding,.diagram,.exercise{break-inside:avoid}}
"""


def render_html(data, photos, target):
    sections = []
    for index, photo in enumerate(photos, 1):
        panels = "".join(html_diagram(d) for d in photo.get("diagrams", []))
        findings = ""
        for f in photo["findings"]:
            findings += f'<section class="finding"><h3>{esc(f["topic"])}<span class="tag">{esc(status(f["status"]))}</span></h3><p>{esc(f["text"])}</p>'
            if f.get("evidence"):
                findings += f'<p class="caption">依据：{esc(f["evidence"])}</p>'
            if f.get("action"):
                findings += f'<p>可复用做法：{esc(f["action"])}</p>'
            findings += "</section>"
        bars = "".join(f'<span style="flex:{c["pixels"]};background:{c["hex"]}"></span>' for c in photo["_palette"])
        swatches = "".join(f'<span><i class="chip" style="background:{c["hex"]}"></i>{c["hex"].upper()} {c["percent"]}%</span>' for c in photo["_palette"])
        steps = "".join(f'<li><strong>{esc(s["step"])}</strong>：{esc(s["text"])}</li>' for s in photo["recipe"])
        settings = ""
        if photo.get("settings"):
            rows = "".join(f'<tr><td>{esc(s["name"])}</td><td>{esc(s["value"])}</td><td>{esc(status(s["basis"]))}</td></tr>' for s in photo["settings"])
            settings = '<h3>设置与调整起点</h3><table><thead><tr><th>项目</th><th>选择依据 / 现场调整</th><th>性质</th></tr></thead><tbody>' + rows + "</tbody></table>"
        exercise = ""
        if photo.get("exercise"):
            ex = photo["exercise"]
            variants = " / ".join(ex["variants"])
            exercise = f'<div class="exercise"><h3>一次只改一个变量：{esc(ex["variable"])}</h3><p>固定条件：{esc(ex["fixed"])}</p><p>拍摄对照：{esc(variants)}</p><p>如何比较：{esc(ex["judge"])}</p></div>'
        pitfalls = "".join(f'<p class="pitfall"><strong>{esc(p["symptom"])}</strong>：{esc(p["fix"])}</p>' for p in photo.get("pitfalls", []))
        sections.append(
            f'<article><div class="kicker">作品 {index:02d} / 视觉拆解</div><h2>{esc(photo["title"])}</h2>'
            f'<p class="lead">{esc(photo["takeaway"])}</p><div class="visual"><div>{html_photo(photo)}'
            f'<p class="caption">{source_markup(photo)}</p></div><div>{panels}<p class="caption">{esc(exif_note(photo))}</p></div></div>'
            f'<h3>实测配色</h3><div class="palette" aria-label="色彩面积比例">{bars}</div><div class="swatches">{swatches}</div>'
            f'<p class="caption">{esc(palette_note(photo))}</p>{findings}'
            f'<h2 style="margin-top:30px">复拍练习</h2><ol class="recipe">{steps}</ol>{settings}{exercise}'
            + ("<h3>偏差与修正</h3>" + pitfalls if pitfalls else "") + "</article>"
        )
    series = ""
    if data.get("series_notes"):
        series = '<section><h2>系列中的共性与变化</h2>' + "".join(f"<p>{esc(n)}</p>" for n in data["series_notes"]) + "</section>"
    document = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{esc(data["title"])}</title><style>{CSS}</style></head><body><main>'
        f'<header><div class="kicker">摄影学习手册</div><h1>{esc(data["title"])}</h1><p class="subtitle">{esc(data.get("subtitle", ""))}</p></header>'
        + "".join(f"<p>{esc(p)}</p>" for p in data.get("introduction", []))
        + "".join(sections) + series + '<footer>保留原作者署名。观察、来源、推断与建议分别标示；机位和布光示意不按实际比例。</footer></main></body></html>'
    )
    target.write_text(document, encoding="utf-8")


def render_pdf(data, photos, target, font_path=None):
    from reportlab import rl_config
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import Flowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    rl_config.warnOnMissingFontGlyphs = 1
    font = "Handbook"
    candidates = [Path(font_path)] if font_path else [
        Path("C:/Windows/Fonts/Deng.ttf"), Path("C:/Windows/Fonts/simhei.ttf")
    ]
    selected = next((p for p in candidates if p.is_file()), None)
    if font_path and selected is None:
        raise FileNotFoundError(font_path)
    if selected:
        pdfmetrics.registerFont(TTFont(font, str(selected)))
        print("PDF font: " + str(selected))
    else:
        font = "STSong-Light"
        pdfmetrics.registerFont(UnicodeCIDFont(font))
        print("PDF font: STSong-Light (viewer CJK support required)")
    pdfmetrics.registerFontFamily(font, normal=font, bold=font, italic=font, boldItalic=font)
    style = ParagraphStyle("body", fontName=font, fontSize=9.5, leading=15,
                           textColor=colors.HexColor(INK), wordWrap="CJK", spaceAfter=6, alignment=TA_LEFT)
    small = ParagraphStyle("small", parent=style, fontSize=7.5, leading=11, textColor=colors.HexColor(MUTED), spaceAfter=5)
    heading = ParagraphStyle("heading", parent=style, fontSize=18, leading=25, spaceAfter=10, keepWithNext=True)
    sub = ParagraphStyle("sub", parent=style, fontSize=11, leading=17, spaceBefore=9, spaceAfter=5, keepWithNext=True)
    lead = ParagraphStyle("lead", parent=style, fontSize=11, leading=17, textColor=colors.HexColor(GREEN), spaceAfter=12)
    width = A4[0] - 72

    def para(value, which=style):
        return Paragraph(esc(value).replace("\n", "<br/>"), which)

    def paint(canvas, scene, height):
        for item in scene:
            canvas.saveState()
            stroke, fill = item.get("stroke", "none"), item.get("fill", "none")
            if stroke != "none":
                canvas.setStrokeColor(colors.HexColor(stroke))
            if fill != "none":
                canvas.setFillColor(colors.HexColor(fill))
            canvas.setLineWidth(item.get("width", 1.2))
            canvas.setDash([4, 3] if item.get("dashed") else [])
            kind = item["kind"]
            if kind == "line":
                canvas.line(item["x1"], height - item["y1"], item["x2"], height - item["y2"])
            elif kind == "rect":
                canvas.rect(item["x"], height - item["y"] - item["h"], item["w"], item["h"],
                            stroke=int(stroke != "none"), fill=int(fill != "none"))
            elif kind == "circle":
                canvas.circle(item["cx"], height - item["cy"], item["r"], stroke=int(stroke != "none"), fill=int(fill != "none"))
            elif kind == "polygon":
                path = canvas.beginPath()
                path.moveTo(item["points"][0][0], height - item["points"][0][1])
                for x, y in item["points"][1:]:
                    path.lineTo(x, height - y)
                path.close()
                canvas.drawPath(path, stroke=int(stroke != "none"), fill=int(fill != "none"))
            elif kind == "text":
                canvas.setFont(font, item["size"])
                method = canvas.drawCentredString if item["anchor"] == "middle" else canvas.drawString
                method(item["x"], height - item["y"], item["text"])
            canvas.restoreState()

    class Photo(Flowable):
        def __init__(self, photo, max_width, max_height):
            Flowable.__init__(self)
            self.photo = photo
            w, h = photo["_crop"][2:]
            self.factor = min(max_width / w, max_height / h)
            self.width, self.height = w * self.factor, h * self.factor

        def draw(self):
            c = self.canv
            im = self.photo["_image"]
            x, y, w, h = self.photo["_crop"]
            c.saveState()
            path = c.beginPath()
            path.rect(0, 0, self.width, self.height)
            c.clipPath(path, stroke=0)
            c.drawImage(ImageReader(im), -x * self.factor, (y + h - im.height) * self.factor,
                        width=im.width * self.factor, height=im.height * self.factor)
            paint(c, annotation_scene(self.photo, self.width, self.height), self.height)
            c.restoreState()

    class Diagram(Flowable):
        def __init__(self, spec, max_width):
            Flowable.__init__(self)
            self.scene = diagram_scene(spec)
            self.width, self.height = max_width, max_width * 152 / 300

        def draw(self):
            self.canv.saveState()
            self.canv.scale(self.width / 300, self.width / 300)
            paint(self.canv, self.scene, 152)
            self.canv.restoreState()

    class Palette(Flowable):
        def __init__(self, palette):
            Flowable.__init__(self)
            self.palette, self.width, self.height = palette, width, 22

        def draw(self):
            left = 0
            total = sum(c["pixels"] for c in self.palette)
            for item in self.palette:
                segment = self.width * item["pixels"] / total
                self.canv.setFillColor(colors.HexColor(item["hex"]))
                self.canv.rect(left, 0, segment, self.height, stroke=0, fill=1)
                left += segment

    story = []
    if data.get("introduction"):
        story += [para(data["title"], heading), para(data.get("subtitle", ""), lead)]
        story.extend(para(p) for p in data["introduction"])
        rows = [[para("作品 / 账号", small), para("赞 / 藏 / 评", small)]]
        rows += [[para(f'{i:02d}  {p["title"]}\n{p["source"].get("author", "")}'),
                  para(p["source"].get("stats", ""), small)]
                 for i, p in enumerate(photos, 1)]
        table = Table(rows, colWidths=[width * 0.76, width * 0.24], repeatRows=1)
        table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d6dfd9")),
                                   ("TOPPADDING", (0, 0), (-1, -1), 4),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        story += [table, PageBreak()]
    for index, photo in enumerate(photos, 1):
        if index > 1:
            story.append(PageBreak())
        story += [para(f'{index:02d} / 视觉拆解', small), para(photo["title"], heading), para(photo["takeaway"], lead)]
        left = [Photo(photo, width * 0.48, 290), Spacer(1, 5), Paragraph(source_markup(photo), small)]
        right = []
        for d in photo.get("diagrams", []):
            right += [para(f'{d["title"]} | {d["view"]} · {d["status"]}', sub),
                      Diagram(d, width * 0.39), para(d["caption"], small)]
        right += [para(exif_note(photo), small)]
        visual = Table([[left, right]], colWidths=[width * 0.52, width * 0.48])
        visual.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 0)]))
        story += [visual, para("实测配色", sub), Palette(photo["_palette"]), Spacer(1, 6)]
        swatches = []
        for item in photo["_palette"]:
            swatches.append(Paragraph(f'<font color="{item["hex"]}">■</font> {item["hex"].upper()} {item["percent"]}%', small))
        swatch_rows = [swatches[i:i + 3] for i in range(0, len(swatches), 3)]
        swatch_table = Table(swatch_rows, colWidths=[width / 3] * 3)
        swatch_table.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story += [swatch_table, para(palette_note(photo), small)]
        for f in photo["findings"]:
            finding = [para(f'{f["topic"]} | {status(f["status"])}', sub), para(f["text"])]
            if f.get("evidence"):
                finding.append(para("依据：" + f["evidence"], small))
            if f.get("action"):
                finding.append(para("可复用做法：" + f["action"]))
            story.append(KeepTogether(finding))
        story += [PageBreak(), para(f'{index:02d} / 复拍练习', small), para(photo["title"], heading)]
        for n, step in enumerate(photo["recipe"], 1):
            story.append(KeepTogether([para(f'{n:02d}  {step["step"]}', sub), para(step["text"])]))
        if photo.get("settings"):
            story.append(para("设置与调整起点", sub))
            rows = [[para("项目", small), para("选择依据 / 现场调整", small), para("性质", small)]]
            rows += [[para(s["name"]), para(s["value"]), para(status(s["basis"]), small)] for s in photo["settings"]]
            table = Table(rows, colWidths=[width * 0.16, width * 0.73, width * 0.11], repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf3ef")),
                                       ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d6dfd9")),
                                       ("LEFTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 5)]))
            story.append(table)
        if photo.get("exercise"):
            ex = photo["exercise"]
            story += [para("一次只改一个变量：" + ex["variable"], sub),
                      para("固定条件：" + ex["fixed"]), para("拍摄对照：" + " / ".join(ex["variants"])),
                      para("如何比较：" + ex["judge"])]
        if photo.get("pitfalls"):
            story.append(para("偏差与修正", sub))
            for p in photo["pitfalls"]:
                story.append(para(p["symptom"] + "：" + p["fix"]))
    if data.get("series_notes"):
        story += [PageBreak(), para("系列中的共性与变化", heading)]
        story.extend(para(n) for n in data["series_notes"])

    def page_frame(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor(GREEN))
        canvas.setLineWidth(1)
        canvas.line(36, A4[1] - 26, A4[0] - 36, A4[1] - 26)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.setFont(font, 7)
        title = data["title"]
        while pdfmetrics.stringWidth(title, font, 7) > width - 40:
            title = title[:-2] + "…"
        canvas.drawString(36, 21, title)
        canvas.drawRightString(A4[0] - 36, 21, str(doc.page))
        canvas.restoreState()

    doc = SimpleDocTemplate(str(target), pagesize=A4, leftMargin=36, rightMargin=36, topMargin=40, bottomMargin=38,
                            title=data["title"], author="摄影学习手册")
    doc.build(story, onFirstPage=page_frame, onLaterPages=page_frame)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--font", help="TrueType font with Chinese glyphs, for PDF embedding")
    parser.add_argument("--html-only", action="store_true")
    args = parser.parse_args()
    data = json.loads(args.analysis.read_text(encoding="utf-8-sig"))
    if not data.get("title") or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", data.get("slug", "")):
        raise ValueError("A title and lowercase alphanumeric-hyphen slug are required")
    if not isinstance(data.get("photos"), list) or not data["photos"]:
        raise ValueError("photos must be a non-empty list")
    photos = []
    for p in data["photos"]:
        for required in ("title", "image", "takeaway", "findings", "recipe"):
            if not p.get(required):
                raise ValueError("Missing photo field: " + required)
        if not p.get("source", {}).get("note"):
            raise ValueError("Every photo needs source.note")
        photos.append(read_photo(p, args.analysis.parent))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    html_target = args.output_dir / (data["slug"] + ".html")
    render_html(data, photos, html_target)
    print("HTML: " + str(html_target.resolve()))
    if not args.html_only:
        pdf_target = args.output_dir / (data["slug"] + ".pdf")
        render_pdf(data, photos, pdf_target, args.font)
        print("PDF: " + str(pdf_target.resolve()))
    for photo in photos:
        print(json.dumps({"photo": photo["title"], "pixels": photo["_sample_count"],
                          "palette": photo["_palette"], "exif": photo["_exif"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
