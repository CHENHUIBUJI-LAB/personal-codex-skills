"""Engrave SATB event data and map engraved positions to the performance clock."""

from __future__ import annotations

import io
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import resvg_py
import verovio
from PIL import Image, ImageDraw, ImageFont
from render_variable_practice import flatten
from parts import load_parts

VOICES = "SATB"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
SVG_ID = "id"
SCORE_WIDTH = 1440
SCORE_HEIGHT = 1080
SYSTEMS_PER_PAGE = 3
SYSTEM_HEIGHT = 290
SYSTEM_TOP = 49
SYSTEM_SPACING = 328
PAGE_LEFT = 44
SYSTEM_IMAGE_WIDTH = 1376
DURATIONS = {
    4 / denominator * dots: (str(denominator), str(exponent))
    for denominator in (1, 2, 4, 8, 16, 32, 64)
    for exponent, dots in enumerate((1, 1.5, 1.75))
}


def load_project(folder: Path, loaded=None) -> tuple[dict, set[int], dict[int, dict]]:
    roles, parts = loaded or load_parts(folder)
    if not (folder / 'tracks.json').exists() and any(r == 'voice' for r in roles.values()):
        parts = {k:v for k,v in parts.items() if roles[k] == 'voice'}
    ledger = json.loads((folder / "ledger.json").read_text(encoding="utf-8-sig"))
    breaks = {system["start_measure"] for system in ledger["systems"]}
    states = {
        measure: state
        for state in ledger["state_spans"]
        for measure in range(state["start_measure"], state["end_measure"] + 1)
    }
    return parts, breaks, states


def key_signature(keys: list[str]) -> str:
    flats = [name + "b" for name in "BEADGCF"[: len(keys)]]
    sharps = [name + "#" for name in "FCGDAEB"[: len(keys)]]
    if keys == flats:
        return f"{len(keys)}f"
    if keys == sharps:
        return f"{len(keys)}s"
    if not keys:
        return "0"
    raise ValueError(f"Verovio adapter does not support key signature {keys}")


def meter_attrs(meter: str) -> dict[str, str]:
    count, unit = meter.split("/")
    return {"meter.count": count, "meter.unit": unit}


def clef_attrs(token: str) -> dict[str, str]:
    match = re.fullmatch(r"([GFC])(?:(8)(va|vb))?", token)
    if not match:
        raise ValueError(f"Unsupported clef {token}")
    shape, octave, place = match.groups()
    line = {"G": "2", "F": "4", "C": "3"}[shape]
    attrs = {"clef.shape": shape, "clef.line": line}
    if octave:
        attrs.update(
            {
                "clef.dis": "8",
                "clef.dis.place": "below" if place == "vb" else "above",
            }
        )
    return attrs


def source_signature(state: dict, count=len(VOICES)) -> dict:
    clefs = state["clef"].split("/")
    return {
        "meter": state["meter"],
        "keysig": key_signature(state["key_signature"]),
        "clefs": clefs if len(clefs) == count else None,
    }


def add_staff_group(parent: ET.Element, clefs: list[str]) -> None:
    group = ET.SubElement(parent, "staffGrp", {"bar.thru": "true"})
    for number, clef in enumerate(clefs, 1):
        ET.SubElement(
            group,
            "staffDef",
            n=str(number),
            lines="5",
            **clef_attrs(clef),
        )


def signature_attrs(signature: dict) -> dict[str, str]:
    return {
        **meter_attrs(signature["meter"]),
        "keysig": signature["keysig"],
    }


def add_pitch(
    parent: ET.Element,
    pitch: str,
    voice: str,
    accidentals: dict[tuple[str, int], str],
    key_accidentals: dict[str, str],
    name: str,
    attrs: dict[str, str],
) -> ET.Element:
    letter, accidental, octave_text = re.fullmatch(
        r"([A-G])([#b]?)(-?\d+)", pitch
    ).groups()
    # Verovio already applies the octave displacement encoded on the clef.
    octave = int(octave_text)
    previous = accidentals.get(
        (letter, octave), key_accidentals.get(letter, "")
    )
    if previous != accidental:
        attrs["accid"] = {"b": "f", "#": "s", "": "n"}[accidental]
    elif accidental:
        attrs["accid.ges"] = "f" if accidental == "b" else "s"
    accidentals[letter, octave] = accidental
    return ET.SubElement(
        parent,
        "note",
        {XML_ID: name, "pname": letter.lower(), "oct": str(octave), **attrs},
    )


def add_layer_events(
    layer: ET.Element,
    events: list[dict],
    voice: str,
    key_signature_names: list[str],
    links: list[tuple[str, str]],
) -> None:
    key_accidentals = {name[0]: name[1:] for name in key_signature_names}
    accidentals: dict[tuple[str, int], str] = {}
    beam = None
    beam_id = None
    for event in events:
        name = event["name"]
        beats = event.get("written_beats", event["beats"])
        if event.get("note") == "rest":
            beam = None
            if len(events) == 1:
                ET.SubElement(layer, "mRest", {XML_ID: name})
                continue
            while beats > 1e-6:
                available = [
                    value
                    for value in DURATIONS
                    if value <= beats
                    and (value == beats or DURATIONS[value][1] == "0")
                ]
                value = max(available)
                duration, dots = DURATIONS[value]
                ET.SubElement(
                    layer,
                    "rest",
                    {XML_ID: name, "dur": duration, "dots": dots},
                )
                beats -= value
                name += "r"
            continue

        if event.get("printed_grace"):
            attrs = {"dur": "8", "grace": "unacc"}
        else:
            if beats not in DURATIONS:
                raise ValueError(
                    f"{name}: supply written_beats or a notation adapter for {beats}"
                )
            duration, dots = DURATIONS[beats]
            attrs = {"dur": duration, "dots": dots}

        parent = layer
        if event.get("beam"):
            if beam is None or beam_id != event["beam"]:
                beam_id = event["beam"]
                beam = ET.SubElement(layer, "beam")
            parent = beam
        else:
            beam = None

        if event.get('note') == 'x':
            location = event.get('loc', {'clap': 8, 'stomp': 0}.get(event.get('sound'), 4))
            ET.SubElement(parent, 'note', {XML_ID: name, 'loc': str(location), 'head.shape': 'x', **attrs})
            continue
        pitches = event.get("notes") or [event["note"]]
        if len(pitches) > 1:
            parent = ET.SubElement(parent, "chord", {XML_ID: name, **attrs})
            attrs = {}
        for index, pitch in enumerate(pitches):
            note_name = name if len(pitches) == 1 else f"{name}{index}"
            note = add_pitch(
                parent,
                pitch,
                voice,
                accidentals,
                key_accidentals,
                note_name,
                attrs.copy(),
            )
        if event.get("staccato"):
            ET.SubElement(parent if len(pitches) > 1 else note, "artic", artic="stacc")

        if event.get("upper_mordent"):
            links.append(("mordent", name))
        if event.get("slur_to_next"):
            links.append(("slur", name))
        if event.get("tie_to_next"):
            links.append(("tie", name))


def mark_beams(events: list[dict]) -> None:
    groups = defaultdict(list)
    written_beat = 0.0
    segment = 0
    for event in events:
        duration = event.get("written_beats", event["beats"])
        if (
            not event.get("printed_grace")
            and event.get("note") != "rest"
            and duration < 1
        ):
            groups[int(written_beat + 1e-7), segment].append(event)
        else:
            segment += 1
        if not event.get("printed_grace"):
            written_beat += duration
    for group_id, group in enumerate(groups.values(), 1):
        if len(group) > 1:
            for event in group:
                event["beam"] = group_id


def add_measure(
    section: ET.Element,
    number: int,
    occurrence: int,
    state: dict,
    streams: dict[tuple[int, str], list[dict]],
    voices=VOICES,
) -> tuple[ET.Element, list[tuple[str, str]]]:
    measure = ET.SubElement(
        section,
        "measure",
        {XML_ID: f"m{occurrence}", "n": str(number)},
    )
    links: list[tuple[str, str]] = []
    for staff_number, voice in enumerate(voices, 1):
        layer = ET.SubElement(
            ET.SubElement(measure, "staff", n=str(staff_number)),
            "layer",
            n="1",
        )
        events = streams[occurrence, voice]
        mark_beams(events)
        add_layer_events(
            layer,
            events,
            voice,
            state["key_signature"],
            links,
        )
    return measure, links


def build_mei(parts: dict, breaks: set[int], states: dict) -> tuple[ET.Element, dict]:
    order = next(iter(parts.values()))["performance_order"]
    for voice, part in parts.items():
        if part["performance_order"] != order:
            raise ValueError(f"Performance order differs for {voice}")

    streams: dict[tuple[int, str], list[dict]] = defaultdict(list)
    next_id: dict[str, str] = {}
    partial_ties: dict[str, str] = {}
    for voice, part in parts.items():
        events = flatten(part, 0, 1)
        for index, event in enumerate(events):
            event["name"] = f"{voice}e{index}"
            streams[event["occurrence"], voice].append(event)
            next_id[event["name"]] = f"{voice}e{index + 1}"
        if any(
            isinstance(event.get("tie_to_next"), list)
            for measure in part["measures"]
            for event in measure["events"]
        ):
            second_branch = flatten(part, 1, 1)
            for first, second in zip(events, second_branch):
                if first["tie_to_next"] != second["tie_to_next"]:
                    partial_ties[first["name"]] = str(int(second["tie_to_next"]))
                    first["tie_to_next"] = True

    root = ET.fromstring(
        "<mei meiversion='5.0'><meiHead><fileDesc><titleStmt>"
        "<title>SATB</title></titleStmt><pubStmt/></fileDesc></meiHead>"
        "<music><body><mdiv><score/></mdiv></body></music></mei>"
    )
    root.set("xmlns", "http://www.music-encoding.org/ns/mei")
    score = root.find(".//score")
    initial = source_signature(states[order[0]], len(parts))
    if initial['clefs'] is None:
        raise ValueError('Match the initial ledger clefs to the displayed staff inventory')
    score_def = ET.SubElement(score, "scoreDef", signature_attrs(initial))
    add_staff_group(score_def, initial["clefs"])
    active = initial
    section = ET.SubElement(score, "section")

    for occurrence, number in enumerate(order, 1):
        if occurrence > 1 and number in breaks:
            ET.SubElement(section, "sb")
        state = states[number]
        signature = source_signature(state, len(parts))
        if any(streams[occurrence, v][0]['meter'] != signature['meter'] for v in parts):
            raise ValueError(f'Meter mismatch between the ledger and audio at m{number}')
        if signature["clefs"] is None:
            raise ValueError(f"Check clef count for the displayed staves at m{number}")
        changed = {
            key: value
            for key, value in signature_attrs(signature).items()
            if signature_attrs(active)[key] != value
        }
        if signature["clefs"] != active["clefs"]:
            changed_def = ET.SubElement(section, "scoreDef", changed)
            add_staff_group(changed_def, signature["clefs"])
        elif "keysig" in changed:
            ET.SubElement(section, "scoreDef", {"keysig": changed["keysig"]})
        meter_changed = active["meter"] != signature["meter"]
        active = signature

        measure, links = add_measure(
            section, number, occurrence, state, streams, parts
        )
        if meter_changed:
            count, unit = signature["meter"].split("/")
            for layer in measure.findall("staff/layer"):
                layer.insert(0, ET.Element("meterSig", count=count, unit=unit))
        for kind, start in links:
            if kind == "mordent":
                ET.SubElement(measure, kind, startid=f"#{start}", form="upper")
                continue
            suffix = partial_ties.get(start, "") if kind == "tie" else ""
            ET.SubElement(
                measure,
                kind,
                startid=f"#{start}{suffix}",
                endid=f"#{next_id[start]}{suffix}",
            )
    return root, streams


def render_svgs(parts: dict, breaks: set[int], states: dict) -> tuple[list[str], dict]:
    root, streams = build_mei(parts, breaks, states)
    toolkit = verovio.toolkit()
    toolkit.setOptions(
        {
            "breaks": "encoded",
            "pageWidth": 4750,
            "pageHeight": 50000,
            "spacingStaff": 19,
            "header": "none",
            "footer": "none",
            "svgViewBox": True,
            "mnumInterval": 0,
            "minLastJustification": 0.0,
        }
    )
    if not toolkit.loadData(ET.tostring(root, encoding="unicode")):
        raise ValueError("Verovio rejected the generated MEI")
    return [
        toolkit.renderToSVG(index + 1)
        for index in range(toolkit.getPageCount())
    ], streams


def staff_line(staff: ET.Element) -> list[int]:
    return [int(value) for value in re.findall(r"-?\d+", staff.find("path").get("d"))]


def glyph_x(node: ET.Element) -> int:
    use = node.find('.//g[@class="notehead"]/use')
    if use is None:
        use = node.find(".//use")
    if use is None:
        raise ValueError(f"No SVG glyph found for {node.get(SVG_ID)}")
    return int(re.search(r"translate\((-?\d+)", use.get("transform"))[1]) + 110


def darken_ink(system: ET.Element) -> None:
    for path in system.iter("path"):
        if "stroke-width" in path.attrib:
            path.set("stroke", "black")
            path.set(
                "stroke-width",
                str(max(23, float(path.get("stroke-width")))),
            )
    for number in system.findall('.//g[@class="mNum"]'):
        number.clear()


def system_images(svg: str, count=len(VOICES)):
    root = ET.fromstring(svg.replace(' xmlns="http://www.w3.org/2000/svg"', ""))
    definitions = ET.tostring(root.find("defs"), encoding="unicode")
    for system in root.findall('.//g[@class="system"]'):
        measures = system.findall('g[@class="measure"]')
        staves = measures[0].findall('g[@class="staff"]')
        if len(staves) != count:
            raise ValueError("Engraved staff count differs from inventory")
        staff_y = [staff_line(staff)[1] for staff in staves]
        width = staff_line(measures[-1].find('g[@class="staff"]'))[2] + 40
        top = staff_y[0] - 790
        height = staff_y[-1] + 1260 - top
        darken_ink(system)
        picture = (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 {top} {width} {height}">'
            f"{definitions}{ET.tostring(system, encoding='unicode')}</svg>"
        )
        png = resvg_py.svg_to_bytes(
            svg_string=picture,
            width=SYSTEM_IMAGE_WIDTH * 2,
            background="white",
            skip_system_fonts=True,
        )
        image = Image.open(io.BytesIO(png)).convert("L").resize(
            (SYSTEM_IMAGE_WIDTH, SYSTEM_HEIGHT), Image.Resampling.LANCZOS
        )
        yield (
            image,
            measures,
            [round((y - top) * SYSTEM_HEIGHT / height) for y in staff_y],
            SYSTEM_IMAGE_WIDTH / width,
            SYSTEM_HEIGHT / height,
        )


def font_path() -> str:
    candidates = (
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    for path in candidates:
        if path.is_file():
            return str(path)
    raise FileNotFoundError("A font covering the score lyrics was not found")


def measure_clock(streams: dict, occurrence: int, voices=VOICES) -> tuple[float, float]:
    first = streams[occurrence, next(iter(voices))][0]
    last = streams[occurrence, next(iter(voices))][-1]
    start = first["start"]
    end = last["start"] + last["seconds"]
    for voice in voices:
        events = streams[occurrence, voice]
        tail = events[-1]
        if (
            abs(events[0]["start"] - start) > 0.001
            or abs(tail["start"] + tail["seconds"] - end) > 0.001
        ):
            raise ValueError(
                f"Voice clocks differ at executed measure {occurrence}, {voice}"
            )
    return start, end


def build_pages(project: Path, loaded=None) -> tuple[list[Image.Image], list[dict]]:
    parts, breaks, states = load_project(project, loaded)
    svgs, streams = render_svgs(parts, breaks, states)
    label_font = ImageFont.truetype(font_path(), 20)
    lyric_font = ImageFont.truetype(font_path(), 19)
    images: list[Image.Image] = []
    keyframes: list[dict] = []
    started_systems: set[tuple[int, int]] = set()
    system_index = 0

    for svg in svgs:
        for image, measures, staff_y, x_scale, y_scale in system_images(svg, len(parts)):
            row = system_index % SYSTEMS_PER_PAGE
            if row == 0:
                page = Image.new("L", (SCORE_WIDTH, SCORE_HEIGHT), "white")
                images.append(page)
                page_draw = ImageDraw.Draw(page)
            page_index = len(images) - 1
            y = SYSTEM_TOP + row * SYSTEM_SPACING
            page.paste(image, (PAGE_LEFT, y))
            if measures[0].get(SVG_ID) is None:
                raise ValueError(
                    f"Engraved system {system_index + 1} has no measure identifier"
                )
            first_occurrence = int(measures[0].get(SVG_ID)[1:])
            first_measure = streams[first_occurrence, next(iter(parts))][0]["measure"]
            page_draw.text((12, y + 1), str(first_measure), font=label_font, fill=90)
            for voice, line_y in zip(parts, staff_y):
                page_draw.text(
                    (18, y + line_y + round(360 * y_scale)),
                    voice,
                    font=label_font,
                    fill=10,
                    anchor="mm",
                )

            for measure in measures:
                occurrence = int(measure.get(SVG_ID)[1:])
                nodes = {node.get(SVG_ID): node for node in measure.iter()}
                left, _, right, _ = staff_line(measure.find('g[@class="staff"]'))
                start, end = measure_clock(streams, occurrence, parts)
                for voice, line_y in zip(parts, staff_y):
                    for event in streams[occurrence, voice]:
                        if event.get("lyric"):
                            x = glyph_x(nodes[event["name"]])
                            page_draw.text(
                                (
                                    PAGE_LEFT + round(x * x_scale),
                                    y
                                    + line_y
                                    + round(720 * y_scale)
                                    + 28,
                                ),
                                event["lyric"],
                                font=lyric_font,
                                fill=0,
                                anchor="mm",
                            )
                if (page_index, row) not in started_systems:
                    keyframes.append(
                        {
                            "time": start,
                            "page": page_index,
                            "row": row,
                            "x": PAGE_LEFT + round(left * x_scale),
                        }
                    )
                    started_systems.add((page_index, row))
                keyframes.append(
                    {
                        "time": end,
                        "page": page_index,
                        "row": row,
                        "x": PAGE_LEFT + round(right * x_scale),
                    }
                )
            system_index += 1

    keyframes.sort(
        key=lambda item: (
            item["time"],
            item["page"],
            item["row"],
            item["x"],
        )
    )
    return images, keyframes
