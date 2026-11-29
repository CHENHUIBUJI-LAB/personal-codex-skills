#!/usr/bin/env python3
"""Read operator progression and match copilot JSONs against it.

Subcommands:
  scan   Run MAA's screenshot OperBox task.
  sync   Fetch full skill/mastery/module data from Yituliu OpenAPI.
  match  Compare saved operator data against copilot requirements.
  plan   Select and save the best runnable jobs for requested stages.
  recommend  Aggregate training gaps across selected copilot jobs.
"""

import argparse
import copy
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time
from datetime import datetime
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run_copilot import (  # noqa: E402
    MSG_NAMES,
    MODULE_TYPES,
    NativePrecheck,
    DeviceLock,
    MaaCore,
    configure_console,
    detect_maa_dir,
    normalize_copilot,
    read_gui_settings,
    resolve_connection,
)

YITULIU_OPERATOR_INFO_URL = "https://backend.yituliu.cn/open-api/operator/info"


def default_operbox_path(maa_dir: pathlib.Path) -> pathlib.Path:
    return maa_dir / "config" / "operbox.json"


def default_full_operbox_path(maa_dir: pathlib.Path) -> pathlib.Path:
    return maa_dir / "data" / "OperBoxData.json"


def default_match_operbox_path(maa_dir: pathlib.Path) -> pathlib.Path:
    full = default_full_operbox_path(maa_dir)
    return full if full.exists() else default_operbox_path(maa_dir)


def run_scan(args):
    conn = resolve_connection(args)
    maa_dir = conn["maa_dir"]

    result = {"own_opers": [], "all_opers": []}
    completed_scan = False
    errors = []

    def on_message(msg, details, arg):
        nonlocal completed_scan
        name = MSG_NAMES.get(msg, f"Unknown({msg})")
        if details:
            try:
                data = json.loads(details.decode("utf-8", errors="replace"))
            except Exception:
                data = None
            if msg == 20003 and data and data.get("what") == "OperBoxInfo":
                info = data.get("details", {})
                if info.get("done"):
                    completed_scan = True
                    result["own_opers"] = info.get("own_opers", [])
                    result["all_opers"] = info.get("all_opers", [])
            if msg in (0, 1, 10000, 10004):
                errors.append(name)
            if getattr(args, "verbose", False) or msg in (0, 1, 10000, 10004):
                print(f"[{name}] {details.decode('utf-8', errors='replace')}", flush=True)

    lock = DeviceLock(conn["address"])
    core = None
    try:
        core = MaaCore(maa_dir, on_message=on_message)
        print(f"[core] MaaCore version: {core.version()}", flush=True)
        if conn["mumu_path"]:
            core.set_connection_extras(
                conn["config"],
                {"path": str(conn["mumu_path"]), "touch": True, "client_type": conn["client_type"]},
            )
        if not core.set_touch_mode(conn["touch"]):
            raise RuntimeError(f"MAA rejected touch mode {conn['touch']}")

        if not core.append_task("OperBox", {"enable": True}):
            raise RuntimeError("MAA rejected OperBox task")

        if not core.connect(conn["adb"], conn["address"], conn["config"]):
            print(f"error: connect failed ({conn['address']})", file=sys.stderr)
            return 1
        print(f"[core] connected to {conn['address']}", flush=True)

        if not core.start():
            print("error: AsstStart failed", file=sys.stderr)
            return 1

        start = time.time()
        while core.running():
            if args.timeout and time.time() - start > args.timeout:
                print("error: timed out, stopping", file=sys.stderr)
                core.stop()
                return 1
            time.sleep(1)
    finally:
        if core:
            core.destroy()
        lock.close()

    if errors or not completed_scan or not result["own_opers"]:
        raise RuntimeError("OperBox scan did not finish; existing snapshot retained")

    out = pathlib.Path(args.output) if args.output else default_operbox_path(maa_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] saved {len(result['own_opers'])} operators to {out}", flush=True)
    return 0


def fetch_yituliu_operator_info(token: str, timeout: int) -> list:
    completed = subprocess.run(
        [
            "curl.exe",
            "-sS",
            "--max-time",
            str(timeout),
            "-H",
            f"Authorization: {token}",
            YITULIU_OPERATOR_INFO_URL,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout + 5,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"curl failed with exit code {completed.returncode}")
    payload = json.loads(completed.stdout)
    if payload.get("code") != 200:
        raise RuntimeError(
            f"Yituliu OpenAPI rejected the token: code={payload.get('code')} "
            f"msg={payload.get('msg', '')}"
        )
    return payload.get("data") or []


def run_sync(args):
    maa_dir = detect_maa_dir(args.maa_dir)
    gui = read_gui_settings(maa_dir)
    token = os.environ.get("YITULIU_OPENAPI_TOKEN", "").strip()
    token = token or str(gui.get("yituliu_token") or "").strip()
    if not token:
        print(
            "error: Yituliu OpenAPI token is not configured. Set it in MAA "
            "Settings -> Third-party services, or set YITULIU_OPENAPI_TOKEN.",
            file=sys.stderr,
        )
        print(
            "token page: https://ark.yituliu.cn/account/home",
            file=sys.stderr,
        )
        return 2

    try:
        rows = fetch_yituliu_operator_info(token, args.timeout)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"error: failed to read Yituliu operator data: {exc}", file=sys.stderr)
        return 1

    battle_data_path = maa_dir / "resource" / "battle_data.json"
    battle_data = json.loads(battle_data_path.read_text(encoding="utf-8"))
    all_meta = battle_data.get("chars", {})

    own_opers = []
    for row in rows:
        oper_id = row.get("id") or ""
        meta = all_meta.get(oper_id)
        if not meta:
            continue
        own_opers.append(
            {
                "id": oper_id,
                "name": meta.get("name") or oper_id,
                "elite": int(row.get("evolvePhase") or 0),
                "level": int(row.get("level") or 0),
                "own": True,
                "potential": int(row.get("potentialRank") or 0),
                "rarity": int(meta.get("rarity") or 0),
                "mainSkillLevel": int(row.get("mainSkillLevel") or 0),
                "skills": row.get("skills") or [],
                "equips": row.get("equips") or [],
            }
        )

    own_opers.sort(
        key=lambda oper: (
            -oper["rarity"],
            -oper["elite"],
            -oper["level"],
            oper["name"],
        )
    )
    if not own_opers:
        raise RuntimeError("No recognized progression returned; existing snapshot retained")
    owned_ids = {oper["id"] for oper in own_opers}
    all_opers = [
        {
            "id": oper_id,
            "name": meta.get("name") or oper_id,
            "own": oper_id in owned_ids,
            "rarity": int(meta.get("rarity") or 0),
        }
        for oper_id, meta in all_meta.items()
    ]
    result = {
        "source": "yituliu",
        "syncTime": datetime.now().astimezone().isoformat(timespec="seconds"),
        "own_opers": own_opers,
        "all_opers": all_opers,
    }

    out = pathlib.Path(args.output) if args.output else default_full_operbox_path(maa_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with_skills = sum(1 for oper in own_opers if oper["skills"])
    with_equips = sum(1 for oper in own_opers if oper["equips"])
    print(
        f"[done] saved {len(own_opers)} owned operators "
        f"({with_skills} with mastery data, {with_equips} with module data) to {out}"
    )
    return 0


def curl_json(url: str, timeout: int):
    completed = subprocess.run(
        [
            "curl.exe",
            "-sS",
            "--retry",
            "2",
            "--max-time",
            str(timeout),
            url,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout + 5,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"curl failed with exit code {completed.returncode}")
    return json.loads(completed.stdout)


def stage_name_map(maa_dir: pathlib.Path) -> dict:
    overview = maa_dir / "resource" / "Arknights-Tile-Pos" / "overview.json"
    data = json.loads(overview.read_text(encoding="utf-8"))
    mapping = {}
    for record in data.values():
        stage_id = record.get("stageId")
        if not stage_id:
            continue
        for name in (record.get("code"), stage_id):
            if name:
                mapping[name] = stage_id
    return mapping


def query_copilot_candidates(stage_name: str, timeout: int) -> list:
    url = (
        "https://prts.maa.plus/copilot/query?page=1&limit=100&levelKeyword="
        + quote(stage_name, safe="")
    )
    payload = curl_json(url, timeout)
    return ((payload.get("data") or {}).get("data") or [])


def fetch_copilot_job(job_id: int, timeout: int) -> dict:
    payload = curl_json(
        f"https://prts.maa.plus/copilot/get/{int(job_id)}",
        timeout,
    )
    content = (payload.get("data") or {}).get("content")
    if isinstance(content, str):
        content = json.loads(content)
    if not isinstance(content, dict):
        raise RuntimeError(f"copilot job {job_id} has no content")
    changes = []
    job = normalize_copilot(copy.deepcopy(content), changes)
    if changes:
        print(f"[normalize] job {job_id}: " + "; ".join(changes), flush=True)
    return job


def job_operator_names(copilot: dict) -> set:
    names = {oper.get("name") for oper in copilot.get("opers", []) if oper.get("name")}
    for group in copilot.get("groups", []):
        names.update(
            oper.get("name")
            for oper in group.get("opers", [])
            if oper.get("name")
        )
    return names


def copilot_is_unusable(copilot: dict) -> bool:
    doc = copilot.get("doc") or {}
    text = str(doc.get("title") or "") + "\n" + str(doc.get("details") or "")
    return any(marker in text for marker in ("废案", "已失效", "无法部署干员"))


def prepare_candidate(row: dict, owned_by_name: dict) -> dict:
    content = row.get("content")
    if isinstance(content, str):
        content = json.loads(content)
    content = normalize_copilot(copy.deepcopy(content or {}))
    assessment = assess_copilot(owned_by_name, content)
    blockers = [g["detail"] for g in assessment["gaps"]]
    warnings = assessment["warnings"]
    return {
        "id": int(row.get("id") or 0),
        "views": int(row.get("views") or 0),
        "rating": int(row.get("rating_level") or 0),
        "title": ((content.get("doc") or {}).get("title") or ""),
        "stage_name": content.get("stage_name") or "",
        "content": content,
        "blockers": blockers,
        "assessment": assessment,
        "warnings": warnings,
        "operator_names": job_operator_names(content),
    }


def candidate_sort_key(candidate: dict, preferred_names: set):
    overlap = len(candidate["operator_names"] & preferred_names)
    support_needed = int(candidate["assessment"]["support_possible"])
    return (
        len(candidate["blockers"]),
        len(candidate["warnings"]),
        support_needed,
        -candidate["rating"],
        -candidate["views"],
        -overlap,
        len(candidate["operator_names"]),
    )


def run_plan(args):
    maa_dir = detect_maa_dir(args.maa_dir)
    box_path = pathlib.Path(args.operbox) if args.operbox else default_match_operbox_path(maa_dir)
    box = load_operbox(box_path)
    own_opers = box.get("own_opers", [])
    if box.get("source") != "yituliu" or not any(oper.get("skills") for oper in own_opers):
        raise ValueError("Planning requires a full progression snapshot; use sync when needed")
    if args.allow_support and read_gui_settings(maa_dir).get("support_unit_usage", 0) == 0:
        raise ValueError("--allow-support conflicts with MAA GUI SupportMode=Never")
    print(f"[snapshot] {box.get('syncTime', 'unknown')} | {len(own_opers)} operators", flush=True)
    owned = {oper["name"]: oper for oper in own_opers}
    names = stage_name_map(maa_dir)
    output_dir = pathlib.Path(args.output_dir) if args.output_dir else maa_dir / "config" / "copilot" / "auto"
    output_dir.mkdir(parents=True, exist_ok=True)
    selected, failed, preferred = [], [], set()
    native = NativePrecheck(maa_dir, box_path, args.allow_support)
    try:
        print(f"[core] native precheck {native.core.version()} (no device connection)", flush=True)
        for requested in args.stages:
            stage_name = names.get(requested, requested)
            output = output_dir / f"{stage_name}.json"
            if output.exists() and not args.refresh:
                try:
                    job = normalize_copilot(json.loads(output.read_text(encoding="utf-8")))
                    assessment = assess_copilot(owned, job)
                    if job.get("stage_name") == stage_name and job.get("actions") and not copilot_is_unusable(job) and not assessment["warnings"] and (not assessment["gaps"] or args.allow_support and assessment["support_possible"]):
                        checked = restrict_local_requirements(owned, job)
                        ok, borrowed, reason = native.check(checked)
                        if ok:
                            # 执行器会采用相同的候选过滤，保存的原始选项保持不变。
                            selected.append(output)
                            preferred.update(job_operator_names(checked))
                            print(f"[reuse] {requested}: {output}" + (f" | needs support: {borrowed}" if borrowed else ""), flush=True)
                            continue
                except (OSError, ValueError) as exc:
                    print(f"[refresh-needed] {requested}: {exc}", flush=True)

            print(f"[search] {requested} -> {stage_name}", flush=True)
            try:
                rows = query_copilot_candidates(stage_name, args.timeout)
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                print(f"[blocked] {requested}: search failed: {exc}", flush=True)
                failed.append(requested)
                continue
            candidates = []
            for row in rows:
                try:
                    candidate = prepare_candidate(row, owned)
                except (ValueError, TypeError) as exc:
                    print(f"[skip] job {row.get('id')}: {exc}", flush=True)
                    continue
                if candidate["stage_name"] == stage_name and not copilot_is_unusable(candidate["content"]):
                    candidates.append(candidate)
            candidates.sort(key=lambda c: candidate_sort_key(c, preferred))
            chosen = None
            alternative = None
            reasons = []
            for candidate in candidates[:args.fetch_limit]:
                if chosen is not None and not candidate["assessment"]["gaps"]:
                    continue  # 已选好后，只为有培养价值的备选下载详情。
                try:
                    job = fetch_copilot_job(candidate["id"], args.timeout)
                    if job.get("stage_name") != stage_name or not job.get("actions") or copilot_is_unusable(job):
                        reasons.append(f"{candidate['id']}: incomplete/wrong-stage/withdrawn")
                        continue
                    assessment = assess_copilot(owned, job)
                    if assessment["warnings"]:
                        reasons.append(f"{candidate['id']}: " + "; ".join(assessment["warnings"]))
                        continue
                    if assessment["gaps"] and alternative is None and args.keep_alternatives:
                        alternative = job
                    if chosen is not None:
                        if alternative is not None or not args.keep_alternatives:
                            break
                        continue
                    if assessment["gaps"] and not (args.allow_support and assessment["support_possible"]):
                        reasons.append(f"{candidate['id']}: " + "; ".join(g['detail'] for g in assessment['gaps']))
                        continue
                    checked = restrict_local_requirements(owned, job)
                    ok, borrowed, reason = native.check(checked)
                    if not ok:
                        reasons.append(f"{candidate['id']}: MAA {reason}")
                        continue
                    chosen = (candidate, job, borrowed)
                    if alternative is not None or not args.keep_alternatives:
                        break
                except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                    reasons.append(f"{candidate['id']}: {exc}")
            if alternative is not None:
                closest = output_dir / "closest" / f"{stage_name}.json"
                closest.parent.mkdir(parents=True, exist_ok=True)
                closest.write_text(json.dumps(alternative, ensure_ascii=False, indent=2), encoding="utf-8")
            if chosen is None:
                failed.append(requested)
                print(f"[blocked] {requested}: " + " | ".join(reasons[:3] or ["no candidates"]), flush=True)
                continue
            candidate, job, borrowed = chosen
            output.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
            selected.append(output)
            preferred.update(job_operator_names(job))
            print(f"[selected] {requested}: id={candidate['id']} -> {output}" +
                  (f" | needs support: {borrowed} (availability checked in game by MAA)" if borrowed else ""), flush=True)
        if selected:
            print("[queue]", flush=True)
            for path in selected:
                print(path, flush=True)
        if failed:
            print("[blocked stages] " + ", ".join(failed), flush=True)
        return int(bool(failed))
    finally:
        native.close()


def load_operbox(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def skill_label(level):
    return {8: "专一", 9: "专二", 10: "专三"}.get(level, f"技能等级{level}")


def operator_gap_details(owned, oper):
    """Return known gaps separately from missing/unsupported information."""
    name = oper.get("name")
    try:
        oper = normalize_copilot({"opers": [copy.deepcopy(oper)]})["opers"][0]
    except ValueError as exc:
        return [], [str(exc)]
    req = oper.get("requirements") or {}
    warnings = []
    if not req or not any(req.get(k, 0) > 0 for k in ("elite", "level", "skill_level", "module")):
        warnings.append(f"{name} 作者未声明有效练度要求")
    unknown = set(req) - {"elite", "level", "skill_level", "potentiality", "module", "module_level"}
    if unknown:
        warnings.append(f"{name} 尚未支持的要求字段: {', '.join(sorted(unknown))}")
    if not owned:
        return [{"name": name, "kind": "missing", "need": "", "have": "",
                 "detail": f"缺少 {name}"}], warnings
    gaps = []

    def add(kind, need, have, detail, **extra):
        gaps.append(dict(name=name, kind=kind, need=need, have=have, detail=detail, **extra))

    elite = owned.get("elite", 0) or 0
    required_elite = req.get("elite", 0) or 0
    if elite < required_elite:
        add("elite", required_elite, elite, f"{name} 精英化{required_elite}不足(当前{elite})")
    # 与原生 OperBoxData 的精英阶段/等级比较一致；晋升后等级会重置。
    if req.get("level", 0) > 0 and elite <= required_elite and owned.get("level", 0) < req["level"]:
        add("level", req["level"], owned.get("level", 0),
            f"{name} 精{required_elite}等级{req['level']}不足(当前精{elite}等级{owned.get('level', 0)})",
            elite=required_elite)
    if req.get("potentiality", 0) > owned.get("potential", 1):
        add("potential", req["potentiality"], owned.get("potential", 1), f"{name} 潜能不足")

    skill_level = req.get("skill_level", 0) or 0
    skill_index = oper.get("skill", 0) or 0
    if not isinstance(skill_index, int) or skill_index not in (0, 1, 2, 3):
        warnings.append(f"{name} 无法理解的技能编号 {skill_index!r}")
    elif skill_index and skill_level <= 0:
        warnings.append(f"{name} 技能{skill_index}未声明等级/专精要求")
    elif skill_level > 0 and not (owned.get("rarity") == 2 and skill_level == 1 and not skill_index):
        skills = owned.get("skills")
        if skill_index == 0 or not isinstance(skills, list) or len(skills) < skill_index or not owned.get("mainSkillLevel"):
            warnings.append(f"{name} 技能等级/专精数据不足，需{skill_label(skill_level)}")
        else:
            actual = int(owned["mainSkillLevel"]) + int(skills[skill_index - 1].get("level") or 0)
            if actual < skill_level:
                add("skill", skill_level, actual, f"{name} 技能{skill_index}{skill_label(actual)}不足(需{skill_label(skill_level)})", skill=skill_index)

    module = req.get("module", 0) or 0
    module_level = req.get("module_level", 0) or 0
    if module_level > 0 and module <= 0:
        warnings.append(f"{name} 模组等级要求缺少明确模组类型")
    if module > 0:
        module_type = MODULE_TYPES.get(module)
        equips = owned.get("equips")
        if not module_type:
            warnings.append(f"{name} 未支持的模组类型编号 {module}")
        elif not isinstance(equips, list):
            warnings.append(f"{name} 模组{module_type}数据未知")
        else:
            actual = max((int(e.get("level") or 0) for e in equips if e.get("type") == module_type), default=0)
            needed = max(1, module_level)
            if actual < needed:
                add("module", needed, actual, f"{name} 模组{module_type}等级{actual}不足(需{needed})", module=module_type)
    return gaps, warnings


def oper_check(owned, oper):
    gaps, warnings = operator_gap_details(owned, oper)
    return [gap["detail"] for gap in gaps], warnings


def assess_copilot(owned_by_name, copilot):
    """Local information checks; native MAA owns global assignment/support choice."""
    try:
        copilot = normalize_copilot(copy.deepcopy(copilot))
    except ValueError as exc:
        return {"gaps": [], "warnings": [str(exc)], "unmatched": [], "support_possible": False}
    slots = []
    for oper in copilot.get("opers", []):
        slots.append((oper.get("name"), [oper]))
    slots.extend((group.get("name"), group.get("opers", [])) for group in copilot.get("groups", []) if group.get("opers"))
    result = {"gaps": [], "warnings": [], "unmatched": [], "support_possible": False}
    for label, opers in slots:
        checks = [(oper, *operator_gap_details(owned_by_name.get(oper.get("name")), oper)) for oper in opers]
        confirmed = [item for item in checks if not item[1] and not item[2]]
        if confirmed:
            continue
        # 不把未知的候选当成已满足；选择信息最完整的候选展示原因。
        oper, gaps, warnings = min(checks, key=lambda x: (bool(x[2]), len(x[1]), len(x[2])))
        result["gaps"].extend(gaps)
        result["warnings"].extend(warnings)
        if gaps:
            native_supported = all((o.get("requirements") or {}).get("module_level", 0) <= 1 and
                                   (o.get("requirements") or {}).get("potentiality", 0) <= 1 for o in opers)
            result["unmatched"].append({"slot": label, "candidates": [o.get("name") for o in opers],
                                        "gaps": gaps, "native_support_checks": native_supported})
    if not slots:
        result["warnings"].append("作业没有可核实的干员配置")
    # 助战由 MAA 决定；未知要求及原生尚未检查的模组等级/潜能不能靠借人跳过。
    result["support_possible"] = (len(result["unmatched"]) == 1 and
                                  result["unmatched"][0]["native_support_checks"] and all(
        g["kind"] in ("missing", "elite", "level", "skill") or
        g["kind"] == "module" and g["need"] == 1
        for g in result["gaps"]
    ))
    return result


def match_copilot(owned_by_name, copilot):
    assessment = assess_copilot(owned_by_name, copilot)
    return [gap["detail"] for gap in assessment["gaps"]], assessment["warnings"]


def restrict_local_requirements(owned_by_name, copilot):
    """Prevent native assignment choosing a known-inadequate alternate module level/potential."""
    job = copy.deepcopy(copilot)
    for group in job.get("groups", []):
        eligible = [oper for oper in group.get("opers", [])
                    if not any(operator_gap_details(owned_by_name.get(oper.get("name")), oper))]
        if eligible:
            group["opers"] = eligible
    return job


def gap_cost(gap):
    kind = gap["kind"]
    if kind == "missing":
        return 10000
    if kind in ("elite", "elite2", "module", "skill_data"):
        return 1000
    if kind == "skill":
        return max(1, int(gap.get("need", 0)) - int(gap.get("have", 0))) * 100
    if kind == "level":
        return max(1, int(gap.get("need", 0)) - int(gap.get("have", 0)))
    if kind == "potential":
        return 500
    return 100


def group_gap_candidate(owned_by_name, group):
    """Return gaps for the closest owned candidate, or one group-level gap."""
    owned_candidates = []
    for oper in group.get("opers", []):
        owned = owned_by_name.get(oper.get("name"))
        gaps, warnings = operator_gap_details(owned, oper)
        if not gaps and not warnings:
            return []
        if owned:
            owned_candidates.append(gaps)
    if owned_candidates:
        return min(owned_candidates, key=lambda gaps: sum(gap_cost(gap) for gap in gaps))

    names = ", ".join(oper.get("name", "") for oper in group.get("opers", []))
    return [
        {
            "name": group.get("name") or "干员组",
            "kind": "group_missing",
            "need": "",
            "have": "",
            "detail": f"组「{group.get('name')}」无可用干员({names})",
        }
    ]


def collect_copilot_gaps(owned_by_name, copilot):
    gaps = []
    for oper in copilot.get("opers", []):
        oper_gaps, _ = operator_gap_details(owned_by_name.get(oper.get("name")), oper)
        gaps.extend(oper_gaps)
    for group in copilot.get("groups", []):
        gaps.extend(group_gap_candidate(owned_by_name, group))
    return gaps


def copilot_label(src, copilot):
    stage = copilot.get("stage_name") or src.stem
    title = (copilot.get("doc") or {}).get("title")
    return f"{stage}（{title}）" if title else stage


def format_gap_target(gap):
    kind = gap["kind"]
    if kind == "skill":
        return f"技能{gap.get('skill')}: {skill_label(gap.get('have'))} → {skill_label(gap.get('need'))}"
    if kind == "module":
        return f"模组{gap.get('module')}: {gap['have']}级 → {gap['need']}级"
    if kind == "elite":
        return f"精英化: {gap.get('have')} → {gap.get('need')}"
    if kind == "elite2":
        return "精英化: 需精二"
    if kind == "level":
        return f"精{gap.get('elite', 0)}等级: {gap.get('have')} → {gap.get('need')}"
    if kind == "potential":
        return f"潜能: {gap.get('have')} → {gap.get('need')}"
    if kind == "missing":
        return "尚未拥有"
    if kind == "skill_data":
        return "缺少技能数据，请重新同步"
    return gap["detail"]


def run_recommend(args):
    box_path = pathlib.Path(args.operbox) if args.operbox else default_match_operbox_path(
        detect_maa_dir(args.maa_dir)
    )
    box = load_operbox(box_path)
    own_opers = box.get("own_opers", [])
    if box.get("source") != "yituliu" or not any(oper.get("skills") for oper in own_opers):
        print(
            "error: training recommendations require full Yituliu progression; run `operbox.py sync` first.",
            file=sys.stderr,
        )
        return 2
    owned_by_name = {oper["name"]: oper for oper in own_opers}

    sources = []
    for stage in args.stages:
        candidate = pathlib.Path(stage)
        if candidate.is_dir():
            sources.extend(sorted(candidate.glob("*.json")))
        elif candidate.exists():
            sources.append(candidate)
        else:
            print(f"warning: not found {stage}", file=sys.stderr)
    if not sources:
        print("error: no copilot files given", file=sys.stderr)
        return 2

    collected = {}
    missing = {}
    job_count = 0
    processed = 0
    seen_jobs = set()
    unverified = []
    for src in sources:
        try:
            copilot = normalize_copilot(json.loads(src.read_text(encoding="utf-8")))
        except ValueError as exc:
            unverified.append(f"{src.name}: {exc}")
            continue
        if not copilot.get("stage_name"):
            continue
        if copilot_is_unusable(copilot):
            print(f"warning: skipping withdrawn copilot {src}", file=sys.stderr)
            continue
        identity = hashlib.sha256(json.dumps(copilot, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if identity in seen_jobs:
            continue
        seen_jobs.add(identity)
        job_count += 1
        label = copilot_label(src, copilot)
        assessment = assess_copilot(owned_by_name, copilot)
        if assessment["warnings"]:
            unverified.append(label + ": " + "; ".join(assessment["warnings"]))
        gaps = collect_copilot_gaps(owned_by_name, copilot)
        if not gaps:
            continue
        processed += 1
        for gap in gaps:
            key = (
                gap["name"],
                gap["kind"],
                gap.get("skill", ""),
                gap.get("module", ""),
                gap.get("elite", ""),
            )
            target = missing if gap["kind"] in ("missing", "group_missing") else collected
            entry = target.setdefault(
                key,
                {
                    "gap": dict(gap),
                    "stages": set(),
                    "jobs": set(),
                    "details": set(),
                },
            )
            if isinstance(gap.get("need"), int) and gap["need"] > entry["gap"].get("need", 0):
                entry["gap"] = dict(gap)
            entry["stages"].add(copilot["stage_name"])
            entry["jobs"].add(identity)
            entry["details"].add(gap["detail"])

    if not job_count:
        for warning in unverified[:3]:
            print(f"[unverified] {warning}", file=sys.stderr)
        print("error: no valid copilot JSON files given", file=sys.stderr)
        return 2

    training = sorted(
        collected.values(),
        key=lambda entry: (
            -len(entry["stages"]),
            min(gap_cost(entry["gap"]), 9999),
            entry["gap"]["name"],
        ),
    )
    unavailable = sorted(
        missing.values(),
        key=lambda entry: (-len(entry["stages"]), entry["gap"]["name"]),
    )

    lines = [
        "# 干员培养推荐",
        "",
        f"- 作业样本：{job_count} 份",
        f"- 存在未满足要求的作业：{processed} 份",
        f"- 完整练度来源：`{box_path}`",
        "",
        "## 优先培养",
        "",
    ]
    if training:
        lines.extend(
            [
                "| 优先级 | 干员 | 当前 → 目标 | 作业数 | 独立关卡数 | 涉及关卡 |",
                "| --- | --- | --- | ---: | ---: | --- |",
            ]
        )
        for index, entry in enumerate(training, 1):
            gap = entry["gap"]
            stages = "<br>".join(sorted(entry["stages"]))
            lines.append(
                f"| {index} | {gap['name']} | {format_gap_target(gap)} "
                f"| {len(entry['jobs'])} | {len(entry['stages'])} | {stages} |"
            )
    else:
        lines.append("已核实要求中没有已拥有干员的练度缺口。" if unverified else "所选作业没有已拥有干员的练度缺口。")

    lines.extend(["", "## 未拥有或无法替代", ""])
    if unavailable:
        lines.extend(
            [
                "| 干员/组 | 缺口 | 独立关卡数 | 涉及关卡 |",
                "| --- | --- | ---: | --- |",
            ]
        )
        for entry in unavailable:
            gap = entry["gap"]
            stages = "<br>".join(sorted(entry["stages"]))
            lines.append(
                f"| {gap['name']} | {gap['detail']} | {len(entry['stages'])} | {stages} |"
            )
    else:
        lines.append("无。")

    if unverified:
        lines.extend(["", "## 信息不足，未作为已满足要求", ""])
        lines.extend("- " + item for item in unverified)

    result = "\n".join(lines) + "\n"
    if args.output:
        output = pathlib.Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(result, encoding="utf-8")
        print(f"[done] saved training recommendations to {output}")
    else:
        print(result, end="")
    return 0


def run_match(args):
    box_path = pathlib.Path(args.operbox) if args.operbox else None
    if box_path is None:
        box_path = default_match_operbox_path(detect_maa_dir(args.maa_dir))
    box = load_operbox(box_path)
    owned_by_name = {o["name"]: o for o in box.get("own_opers", [])}

    sources = []
    for stage in args.stages:
        candidate = pathlib.Path(stage)
        if candidate.is_dir():
            sources.extend(sorted(candidate.glob("*.json")))
        elif candidate.exists():
            sources.append(candidate)
        else:
            print(f"warning: not found {stage}", file=sys.stderr)

    results = []
    for src in sources:
        copilot = json.loads(src.read_text(encoding="utf-8"))
        if copilot_is_unusable(copilot):
            print(f"[已失效] {src.stem:16s} {src}", flush=True)
            continue
        blockers, warnings = match_copilot(owned_by_name, copilot)
        results.append((len(blockers), len(warnings), blockers, warnings, src, src.stem))

    results.sort(key=lambda r: (r[0], r[1], r[5]))
    for n_block, _n_warn, blockers, warnings, src, stage in results:
        status = f"缺{n_block}项" if blockers else ("待核实" if warnings else "要求满足")
        print(f"[{status:5s}] {stage:16s} {src}", flush=True)
        for b in blockers:
            print(f"          缺 - {b}", flush=True)
        for w in warnings:
            print(f"          提示 - {w}", flush=True)
    return 0


def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan the operator box")
    scan.add_argument("--maa-dir", default=None)
    scan.add_argument("--output", default=None, help="output JSON path")
    scan.add_argument("--adb", default=None)
    scan.add_argument("--address", default=None)
    scan.add_argument("--config", default=None)
    scan.add_argument("--touch", default=None)
    scan.add_argument("--mumu", action="store_true", default=None)
    scan.add_argument("--no-mumu", dest="mumu", action="store_false")
    scan.add_argument("--mumu-path", default=None)
    scan.add_argument("--client-type", default=None)
    scan.add_argument("--timeout", type=int, default=900)
    scan.add_argument("--verbose", action="store_true")

    sync = sub.add_parser("sync", help="fetch full progression from Yituliu OpenAPI")
    sync.add_argument("--maa-dir", default=None)
    sync.add_argument("--output", default=None, help="output JSON path")
    sync.add_argument("--timeout", type=int, default=30)

    plan = sub.add_parser("plan", help="select the best runnable jobs for stages")
    plan.add_argument(
        "stages",
        nargs="*",
        help="stage codes or MAA stage names, in execution order",
    )
    plan.add_argument("--maa-dir", default=None)
    plan.add_argument("--operbox", default=None, help="operator box JSON path")
    plan.add_argument("--output-dir", default=None, help="directory for selected jobs")
    plan.add_argument("--fetch-limit", type=int, default=12)
    plan.add_argument("--timeout", type=int, default=30)
    plan.add_argument("--refresh", action="store_true", help="search again instead of reusing valid saved jobs")
    plan.add_argument("--no-alternatives", dest="keep_alternatives", action="store_false", default=True, help="skip saving one training alternative per stage")
    plan.add_argument(
        "--allow-support",
        action="store_true",
        help="let native MAA precheck choose one required support unit",
    )

    match = sub.add_parser("match", help="match copilot JSONs against the box")
    match.add_argument("stages", nargs="*", help="copilot JSON files or directories")
    match.add_argument("--maa-dir", default=None)
    match.add_argument("--operbox", default=None, help="operator box JSON path")

    recommend = sub.add_parser(
        "recommend",
        help="aggregate training gaps from the selected copilot jobs",
    )
    recommend.add_argument(
        "stages",
        nargs="*",
        help="selected copilot JSON files or directories",
    )
    recommend.add_argument("--maa-dir", default=None)
    recommend.add_argument("--operbox", default=None, help="operator box JSON path")
    recommend.add_argument("--output", default=None, help="write Markdown to this path")
    return p.parse_args(argv)


def main(argv=None):
    configure_console()
    args = parse_args(argv if argv is not None else sys.argv[1:])
    if args.command == "scan":
        return run_scan(args)
    if args.command == "sync":
        return run_sync(args)
    if args.command == "plan":
        if not args.stages:
            print("error: no stages given", file=sys.stderr)
            return 2
        return run_plan(args)
    if args.command == "recommend":
        return run_recommend(args)
    return run_match(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
