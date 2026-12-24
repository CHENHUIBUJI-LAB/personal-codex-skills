"""Build numbered contact sheets from a browser thumbnail bundle."""
import argparse
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("manifest", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
assets = json.loads(args.manifest.read_text(encoding="utf-8-sig"))["assets"]
root = args.manifest.resolve().parent
args.output.mkdir(parents=True, exist_ok=False)
for start in range(0, len(assets), 40):
    page = Image.new("RGB", (8 * 144, 5 * 264), "#252525")
    draw = ImageDraw.Draw(page)
    for offset, item in enumerate(assets[start:start + 40]):
        index = start + offset
        x, y = offset % 8 * 144, offset // 8 * 264
        path = (root / item["path"]).resolve()
        if root not in path.parents:
            raise ValueError(f"Outside bundle at {index}")
        try:
            with Image.open(path) as source:
                photo = ImageOps.exif_transpose(source)
                photo.thumbnail((140, 240))
                page.paste(photo, (x + (144 - photo.width) // 2, y))
        except OSError as error:
            print(f"Unreadable {index}: {error}")
            draw.text((x + 4, y + 90), "RETRY", fill="orange")
        draw.text((x + 4, y + 242), str(index), fill="white")
    page.save(args.output / f"{start:06}.jpg", quality=90)
