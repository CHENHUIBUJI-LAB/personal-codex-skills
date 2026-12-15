"""Resolve the reviewed staff inventory and performed parts for both renderers."""

import json
import re
from pathlib import Path

import render_variable_practice as engine


def inventory(project: Path):
    path = project / "tracks.json"
    if path.exists():
        roles = json.loads(path.read_text(encoding="utf-8-sig"))
    else:
        # Legacy project convention. Other registers require an explicit inventory.
        extra = [
            p.stem
            for p in project.glob("*.json")
            if re.fullmatch(r"[A-Z][0-9]?", p.stem) and p.stem not in set("SATBRL")
        ]
        if extra:
            raise ValueError(f"Classify additional staves in tracks.json: {extra}")
        roles = {v: "voice" for v in "SATB" if (project / f"{v}.json").exists()}
        roles.update({v: "piano" for v in "RL" if (project / f"{v}.json").exists()})
    if (
        not isinstance(roles, dict)
        or not roles
        or len({k.casefold() for k in roles}) != len(roles)
        or not all(
            re.fullmatch(r"[A-Za-z][\w-]*", k) and v in ("voice", "piano", "body")
            for k, v in roles.items()
        )
    ):
        raise ValueError("Provide tracks.json with staff IDs and voice, piano or body roles")
    return roles


def load_parts(project):
    roles = inventory(project)
    parts = {}
    reference = None
    for name in roles:
        raw = json.loads((project / f"{name}.json").read_text(encoding="utf-8-sig"))
        part = engine.normalize_score(dict(raw, role=roles[name]))
        events = engine.flatten(part, 0, 1)
        clock = [
            (b["measure"], b["meter"], b["beat"], round(b["start"] * engine.SAMPLE_RATE))
            for b in engine.beat_clock(events)
        ]
        clock.append(round((events[-1]["start"] + events[-1]["seconds"]) * engine.SAMPLE_RATE))
        if reference is not None and reference != clock:
            raise ValueError(f"Performance clock differs for {name}")
        reference = clock
        parts[name] = part
    return roles, parts


def practice_plan(roles, parts):
    targets = {}
    for name, part in parts.items():
        if roles[name] == "piano" or (roles[name] == "body" and not part.get("practice_track", False)):
            continue
        decision = engine.divisi_decision(part, part.get("divisi_mode", "auto"))
        if decision["mode"] == "separate":
            labels = part.get("branch_names", [name + "1", name + "2"])
            if len(labels) != 2:
                raise ValueError("Supply both branch names")
        else:
            labels = [name]
        for index, label in enumerate(labels):
            if not re.fullmatch(r"[\w-]+", label) or label.casefold() in {
                k.casefold() for k in targets
            }:
                raise ValueError(f"Invalid or duplicate output label {label}")
            targets[label] = (name, index if len(labels) == 2 else None)
    ensemble = "SATB" if [v for v in roles if roles[v] == "voice"] == list("SATB") else "ALL"
    if ensemble.lower() in {k.lower() for k in targets}:
        raise ValueError("Ensemble label conflicts with a practice part")
    return targets, ensemble
