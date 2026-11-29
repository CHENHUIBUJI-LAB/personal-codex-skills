#!/usr/bin/env python3
"""Guarded ADB control for Reverse: 1999 through M9A's active device."""

from __future__ import annotations

import argparse
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


PACKAGE = "com.shenlan.m.reverse1999"
ACTIVITY = f"{PACKAGE}/com.shenlan.m.reverse1999.GamePlayerActivity"
DEFAULT_M9A_ROOTS = (
    Path(r"D:\M9A"),
    Path.home() / "M9A",
    Path(os.environ.get("LOCALAPPDATA", "")) / "M9A",
)


class AdbSkillError(RuntimeError):
    pass


@dataclass(frozen=True)
class Connection:
    m9a_root: Path
    m9a_version: str
    instance_id: str
    instance_name: str
    adb_path: Path
    serial: str
    resource: str


def _load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise AdbSkillError(f"文件不存在：{path}") from exc
    except json.JSONDecodeError as exc:
        raise AdbSkillError(f"JSON 无法解析：{path}：{exc}") from exc


def _find_m9a_root(explicit: str | None) -> Path:
    candidates = [Path(explicit)] if explicit else []
    if os.environ.get("M9A_HOME"):
        candidates.append(Path(os.environ["M9A_HOME"]))
    candidates.extend(DEFAULT_M9A_ROOTS)
    for candidate in candidates:
        if (candidate / "appsettings.json").is_file() and (candidate / "config").is_dir():
            return candidate.resolve()
    raise AdbSkillError("未找到 M9A；请用 --m9a-home 指定安装目录")


def _tasklist_has_m9a() -> bool | None:
    if os.name != "nt":
        return None
    result = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq m9a.exe", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )
    if result.returncode != 0:
        return None
    return "m9a.exe" in result.stdout.lower()


def resolve_connection(m9a_home: str | None, instance_id: str | None) -> Connection:
    root = _find_m9a_root(m9a_home)
    appsettings = _load_json(root / "appsettings.json")
    active_id = instance_id or str(appsettings.get("Instances.LastActive") or "").strip()
    if not active_id:
        raise AdbSkillError("M9A 没有记录当前活动实例")

    instance_path = root / "config" / "instances" / f"{active_id}.json"
    instance = _load_json(instance_path)
    if instance.get("CurrentControllerName") != "ADB":
        raise AdbSkillError(
            f"M9A 当前实例使用 {instance.get('CurrentControllerName')!r}，不是 ADB"
        )

    adb_device = instance.get("AdbDevice") or {}
    adb_path = Path(str(adb_device.get("AdbPath") or ""))
    serial = str(adb_device.get("AdbSerial") or "").strip()
    if not adb_path.is_file():
        raise AdbSkillError(f"M9A 记录的 ADB 不存在：{adb_path}")
    if not serial:
        raise AdbSkillError("M9A 当前实例没有 ADB 序列号")

    interface = _load_json(root / "interface.json")
    return Connection(
        m9a_root=root,
        m9a_version=str(interface.get("version") or ""),
        instance_id=active_id,
        instance_name=str(adb_device.get("Name") or active_id),
        adb_path=adb_path.resolve(),
        serial=serial,
        resource=str(instance.get("Resource") or ""),
    )


def _run(
    command: list[str],
    *,
    conn: Connection | None = None,
    timeout: int = 30,
    text: bool = True,
) -> subprocess.CompletedProcess[Any]:
    full_command = command
    if conn is not None:
        full_command = [str(conn.adb_path), "-s", conn.serial, *command]
    result = subprocess.run(
        full_command,
        capture_output=True,
        text=text,
        encoding="utf-8" if text else None,
        errors="replace" if text else None,
        timeout=timeout,
    )
    if result.returncode != 0:
        stderr = result.stderr if text else result.stderr.decode("utf-8", "replace")
        stdout = result.stdout if text else result.stdout.decode("utf-8", "replace")
        detail = (stderr or stdout or "").strip()
        raise AdbSkillError(f"ADB 命令失败（{result.returncode}）：{detail}")
    return result


def _adb_text(conn: Connection, *args: str, timeout: int = 30) -> str:
    return _run(["shell", *args], conn=conn, timeout=timeout, text=True).stdout


def _screencap(conn: Connection) -> bytes:
    return _run(
        ["exec-out", "screencap", "-p"],
        conn=conn,
        timeout=30,
        text=False,
    ).stdout


def _png_size(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise AdbSkillError("设备返回的不是有效 PNG 截图")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def current_focus(conn: Connection) -> str:
    dump = _adb_text(conn, "dumpsys", "window", timeout=30)
    match = re.search(r"mCurrentFocus=.*?\s([A-Za-z0-9_.]+)/", dump)
    return match.group(1) if match else ""


def _require_foreground(conn: Connection, force: bool) -> None:
    focus = current_focus(conn)
    if not force and focus != PACKAGE:
        raise AdbSkillError(
            f"前台包是 {focus or '未知'}，不是 {PACKAGE}；确认画面后再用 --force"
        )


def _write_shot(conn: Connection, output: str | None) -> tuple[Path, int, int]:
    data = _screencap(conn)
    width, height = _png_size(data)
    if output:
        path = Path(output)
    else:
        out_dir = Path(tempfile.gettempdir()) / "reverse1999-m9a-adb"
        path = out_dir / f"1999-{datetime.now():%Y%m%d-%H%M%S-%f}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path.resolve(), width, height


def _json_print(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def cmd_doctor(args: argparse.Namespace) -> int:
    conn = resolve_connection(args.m9a_home, args.instance)
    devices = _run([str(conn.adb_path), "devices"], text=True).stdout
    connected = any(
        line.split()[:2] == [conn.serial, "device"]
        for line in devices.splitlines()
        if line.strip()
    )
    focus = current_focus(conn) if connected else ""
    width = height = None
    if connected:
        width, height = _png_size(_screencap(conn))
    _json_print(
        {
            "m9a_root": str(conn.m9a_root),
            "m9a_version": conn.m9a_version,
            "m9a_process_running": _tasklist_has_m9a(),
            "instance_id": conn.instance_id,
            "instance_name": conn.instance_name,
            "resource": conn.resource,
            "adb": str(conn.adb_path),
            "serial": conn.serial,
            "connected": connected,
            "foreground_package": focus,
            "game_foreground": focus == PACKAGE,
            "screenshot_size": [width, height] if width and height else None,
            "device_product_model": _adb_text(conn, "getprop", "ro.product.model").strip()
            if connected
            else None,
        }
    )
    return 0 if connected else 2


def cmd_shot(args: argparse.Namespace) -> int:
    conn = resolve_connection(args.m9a_home, args.instance)
    path, width, height = _write_shot(conn, args.out)
    _json_print({"path": str(path), "width": width, "height": height})
    return 0


def cmd_tap(args: argparse.Namespace) -> int:
    conn = resolve_connection(args.m9a_home, args.instance)
    _require_foreground(conn, args.force)
    _adb_text(conn, "input", "tap", str(args.x), str(args.y))
    _json_print({"action": "tap", "x": args.x, "y": args.y, "serial": conn.serial})
    return 0


def cmd_swipe(args: argparse.Namespace) -> int:
    conn = resolve_connection(args.m9a_home, args.instance)
    _require_foreground(conn, args.force)
    _adb_text(
        conn,
        "input",
        "swipe",
        str(args.x1),
        str(args.y1),
        str(args.x2),
        str(args.y2),
        str(args.duration_ms),
    )
    _json_print(
        {
            "action": "swipe",
            "from": [args.x1, args.y1],
            "to": [args.x2, args.y2],
            "duration_ms": args.duration_ms,
            "serial": conn.serial,
        }
    )
    return 0


def cmd_keyevent(args: argparse.Namespace) -> int:
    conn = resolve_connection(args.m9a_home, args.instance)
    _require_foreground(conn, args.force)
    key = str(args.key).upper()
    allowed = {"BACK", "HOME", "ENTER", "MENU", "APP_SWITCH"}
    if key not in allowed:
        raise AdbSkillError(f"不支持按键 {args.key!r}；可用：{', '.join(sorted(allowed))}")
    _adb_text(conn, "input", "keyevent", key)
    _json_print({"action": "keyevent", "key": key, "serial": conn.serial})
    return 0


def cmd_launch(args: argparse.Namespace) -> int:
    conn = resolve_connection(args.m9a_home, args.instance)
    _adb_text(conn, "am", "start", "-n", ACTIVITY)
    _json_print({"action": "launch", "package": PACKAGE, "serial": conn.serial})
    return 0


def _validate_number(value: Any, field: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise AdbSkillError(f"{field} 必须是整数")
    if not minimum <= value <= maximum:
        raise AdbSkillError(f"{field} 超出范围 [{minimum}, {maximum}]：{value}")
    return value


def _run_step(conn: Connection, step: dict[str, Any], force: bool, dry_run: bool) -> None:
    action = step.get("action")
    if action == "tap":
        x = _validate_number(step.get("x"), "x", minimum=0, maximum=10000)
        y = _validate_number(step.get("y"), "y", minimum=0, maximum=10000)
        event = {"action": "tap", "x": x, "y": y}
        if not dry_run:
            _require_foreground(conn, force)
            _adb_text(conn, "input", "tap", str(x), str(y))
    elif action == "swipe":
        values = [
            _validate_number(step.get(name), name, minimum=0, maximum=10000)
            for name in ("x1", "y1", "x2", "y2")
        ]
        duration = _validate_number(
            step.get("duration_ms", 500), "duration_ms", minimum=50, maximum=10000
        )
        event = {
            "action": "swipe",
            "from": values[:2],
            "to": values[2:],
            "duration_ms": duration,
        }
        if not dry_run:
            _require_foreground(conn, force)
            _adb_text(conn, "input", "swipe", *(str(value) for value in values), str(duration))
    elif action == "wait":
        seconds = step.get("seconds")
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            raise AdbSkillError("wait.seconds 必须是数字")
        if not 0 <= float(seconds) <= 120:
            raise AdbSkillError("wait.seconds 超出范围 [0, 120]")
        event = {"action": "wait", "seconds": float(seconds)}
        if not dry_run:
            time.sleep(float(seconds))
    elif action == "shot":
        event = {"action": "shot", "path": step.get("path")}
        if not dry_run:
            path, width, height = _write_shot(conn, step.get("path"))
            event.update({"saved_path": str(path), "width": width, "height": height})
    elif action == "keyevent":
        key = str(step.get("key") or "").upper()
        if key not in {"BACK", "HOME", "ENTER", "MENU", "APP_SWITCH"}:
            raise AdbSkillError(f"不支持的 keyevent：{key!r}")
        event = {"action": "keyevent", "key": key}
        if not dry_run:
            _require_foreground(conn, force)
            _adb_text(conn, "input", "keyevent", key)
    elif action == "launch":
        event = {"action": "launch", "package": PACKAGE}
        if not dry_run:
            _adb_text(conn, "am", "start", "-n", ACTIVITY)
    else:
        raise AdbSkillError(f"不支持的 action：{action!r}")
    event["dry_run"] = dry_run
    print(json.dumps(event, ensure_ascii=False))


def cmd_run_plan(args: argparse.Namespace) -> int:
    conn = resolve_connection(args.m9a_home, args.instance)
    plan_path = Path(args.plan)
    data = _load_json(plan_path)
    steps = data.get("steps") if isinstance(data, dict) else data
    if not isinstance(steps, list) or not steps:
        raise AdbSkillError("计划必须是步骤数组，或包含非空 steps 数组")
    for index, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            raise AdbSkillError(f"第 {index} 步不是对象")
        print(f"[step {index}/{len(steps)}]", file=sys.stderr)
        _run_step(conn, step, args.force, args.dry_run)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="通过 M9A 当前 ADB 实例安全操作《重返未来：1999》"
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--m9a-home", help="M9A 安装目录；默认自动探测")
    common.add_argument("--instance", help="M9A 实例 ID；默认读取当前活动实例")

    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser("doctor", parents=[common], help="检查连接和前台页面")
    doctor.set_defaults(func=cmd_doctor)

    shot = subparsers.add_parser("shot", parents=[common], help="保存当前设备截图")
    shot.add_argument("--out", help="输出 PNG 路径；默认写入系统临时目录")
    shot.set_defaults(func=cmd_shot)

    tap = subparsers.add_parser("tap", parents=[common], help="按截图原始像素点击")
    tap.add_argument("x", type=int)
    tap.add_argument("y", type=int)
    tap.add_argument("--force", action="store_true", help="跳过 1999 前台包检查")
    tap.set_defaults(func=cmd_tap)

    swipe = subparsers.add_parser("swipe", parents=[common], help="滑动屏幕")
    swipe.add_argument("x1", type=int)
    swipe.add_argument("y1", type=int)
    swipe.add_argument("x2", type=int)
    swipe.add_argument("y2", type=int)
    swipe.add_argument("--duration-ms", type=int, default=500)
    swipe.add_argument("--force", action="store_true", help="跳过 1999 前台包检查")
    swipe.set_defaults(func=cmd_swipe)

    keyevent = subparsers.add_parser("keyevent", parents=[common], help="发送系统按键")
    keyevent.add_argument("key")
    keyevent.add_argument("--force", action="store_true", help="跳过 1999 前台包检查")
    keyevent.set_defaults(func=cmd_keyevent)

    launch = subparsers.add_parser("launch", parents=[common], help="启动 1999")
    launch.set_defaults(func=cmd_launch)

    plan = subparsers.add_parser("run-plan", parents=[common], help="执行 JSON 步骤计划")
    plan.add_argument("plan")
    plan.add_argument("--dry-run", action="store_true", help="只打印步骤，不操作设备")
    plan.add_argument("--force", action="store_true", help="跳过点击前的 1999 前台包检查")
    plan.set_defaults(func=cmd_run_plan)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return int(args.func(args))
    except (AdbSkillError, subprocess.TimeoutExpired) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
