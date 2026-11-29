"""Read slide order, text, notes and explicit styles without changing a PPTX."""
import argparse
import collections
import json
import posixpath
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
EMU = 914400


def inspect(path):
    with zipfile.ZipFile(path) as z:
        def xml(name):
            return ET.fromstring(z.read(name))

        def rels(name):
            rp = posixpath.join(posixpath.dirname(name), "_rels", posixpath.basename(name) + ".rels")
            if rp not in z.namelist():
                return {}
            return {e.get("Id"): {"type": e.get("Type").rsplit("/", 1)[-1],
                    "target": e.get("Target") if e.get("TargetMode") == "External" else
                    posixpath.normpath(posixpath.join(posixpath.dirname(name), e.get("Target"))),
                    "external": e.get("TargetMode") == "External"}
                    for e in xml(rp).findall(f"{{{REL}}}Relationship")}

        pres = xml("ppt/presentation.xml")
        pr = rels("ppt/presentation.xml")
        size = pres.find("p:sldSz", NS)
        slides = []
        fonts, sizes, colors = collections.Counter(), collections.Counter(), collections.Counter()
        for num, ident in enumerate(pres.findall("p:sldIdLst/p:sldId", NS), 1):
            name = pr[ident.get(f"{{{NS['r']}}}id")]["target"]
            root, links = xml(name), rels(name)
            shapes = []
            for sp in root.findall(".//p:sp", NS):
                props = sp.find("p:nvSpPr/p:cNvPr", NS)
                paragraphs = ["".join(t.text or "" for t in p.findall(".//a:t", NS))
                              for p in sp.findall("p:txBody/a:p", NS)]
                runs = []
                for run in sp.findall(".//a:r", NS):
                    txt = run.findtext("a:t", default="", namespaces=NS)
                    rp = run.find("a:rPr", NS)
                    item = {"text": txt}
                    if rp is not None:
                        item.update(rp.attrib)
                        for typ in ("latin", "ea", "cs"):
                            face = rp.find(f"a:{typ}", NS)
                            if face is not None:
                                item[typ] = face.get("typeface")
                                fonts[face.get("typeface")] += len(txt)
                        if rp.get("sz"):
                            sizes[str(int(rp.get("sz")) / 100)] += len(txt)
                        col = rp.find("a:solidFill/*", NS)
                        if col is not None:
                            item["color"] = col.get("val")
                            colors[col.get("val")] += len(txt)
                    runs.append(item)
                xf = sp.find("p:spPr/a:xfrm", NS)
                geometry = None
                if xf is not None:
                    off, ext = xf.find("a:off", NS), xf.find("a:ext", NS)
                    if off is not None and ext is not None:
                        geometry = [round(int(v) / EMU, 4) for v in
                                    [off.get("x"), off.get("y"), ext.get("cx"), ext.get("cy")]]
                shapes.append({"name": props.get("name") if props is not None else "",
                               "text": "\n".join(paragraphs), "xywh_inches": geometry, "runs": runs})
            notes = []
            for link in links.values():
                if link["type"] == "notesSlide":
                    nr = xml(link["target"])
                    for sp in nr.findall(".//p:sp", NS):
                        ph = sp.find("p:nvSpPr/p:nvPr/p:ph", NS)
                        if ph is not None and ph.get("type") in ("sldImg", "sldNum", "hdr", "ftr", "dt"):
                            continue
                        notes.extend("".join(t.text or "" for t in p.findall(".//a:t", NS))
                                     for p in sp.findall("p:txBody/a:p", NS))
            tables = []
            for table in root.findall(".//a:tbl", NS):
                tables.append([["\n".join("".join(t.text or "" for t in p.findall(".//a:t", NS))
                                            for p in cell.findall("a:txBody/a:p", NS))
                                for cell in row.findall("a:tc", NS)]
                               for row in table.findall("a:tr", NS)])
            pictures = []
            for pic in root.findall(".//p:pic", NS):
                blip = pic.find("p:blipFill/a:blip", NS)
                xf = pic.find("p:spPr/a:xfrm", NS)
                geometry = None
                if xf is not None:
                    off, ext = xf.find("a:off", NS), xf.find("a:ext", NS)
                    if off is not None and ext is not None:
                        geometry = [round(int(v) / EMU, 4) for v in
                                    [off.get("x"), off.get("y"), ext.get("cx"), ext.get("cy")]]
                rid = blip.get(f"{{{NS['r']}}}embed") if blip is not None else None
                pictures.append({"relationship": rid, "target": links.get(rid, {}).get("target"),
                                 "xywh_inches": geometry})
            slides.append({"number": num, "part": name, "hidden": root.get("show") == "0",
                           "shapes": shapes, "notes": "\n".join(notes),
                           "picture_count": len(root.findall(".//p:pic", NS)),
                           "table_count": len(root.findall(".//a:tbl", NS)),
                           "tables": tables, "pictures": pictures,
                           "relationships": links})
        themes = {}
        for name in z.namelist():
            if name.startswith("ppt/theme/theme") and name.endswith(".xml"):
                root = xml(name)
                themes[name] = {
                    "colors": {e.tag.rsplit("}", 1)[-1]: dict(list(e)[0].attrib)
                               for e in root.findall("a:themeElements/a:clrScheme/*", NS)},
                    "fonts": [(e.tag.rsplit("}", 1)[-1], e.attrib)
                              for e in root.findall("a:themeElements/a:fontScheme/*/*", NS)]}
        return {"path": str(Path(path).resolve()), "slide_count": len(slides),
                "size_inches": [round(int(size.get(k)) / EMU, 4) for k in ("cx", "cy")],
                "explicit_fonts_by_char": fonts.most_common(),
                "explicit_sizes_pt_by_char": sizes.most_common(),
                "explicit_colors_by_char": colors.most_common(), "themes": themes, "slides": slides}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = inspect(args.pptx)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{result['slide_count']} slides, {result['size_inches']} inches -> {args.output}")
