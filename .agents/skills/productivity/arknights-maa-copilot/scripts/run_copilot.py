#!/usr/bin/env python3
"""Run Arknights auto-combat (Copilot) through the locally installed MAA 6.

This script drives MaaCore.dll directly via ctypes, reusing the MAA install
and its resources instead of installing a separate engine. It connects to the
MuMu emulator over ADB, starts the game, and runs one or more copilot JSONs.
"""

import argparse
import ctypes
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from typing import Optional

# MAA 内部任务名集中在此；资源变化时明确报错，不猜测新协议。
SETTLEMENT_TASK = "Copilot@WaitUntilEndOfAction"
THREE_STAR_TASK = "StageDrops-Stars-3"
CHALLENGE_TASK = "StageDrops-Stars-Adverse"
MODULE_TYPES = {1: "X", 2: "Y", 3: "A", 4: "D", 5: "B"}


def configure_console():
    """Keep non-GBK operator names from crashing callback prints."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


class MaaCore:
    """Minimal ctypes wrapper around the Asst* C API exported by MaaCore.dll."""

    CallbackType = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p)

    def __init__(self, maa_dir: pathlib.Path, on_message=None):
        self.maa_dir = pathlib.Path(maa_dir)
        libpath = self.maa_dir / "MaaCore.dll"
        if not libpath.exists():
            raise FileNotFoundError(f"MaaCore.dll not found under {self.maa_dir}")

        # MaaCore loads sibling DLLs (MaaUtils, MaaAdbControlUnit, ...) from
        # its own directory. Put it on PATH so ctypes dependency resolution works.
        os.environ["PATH"] = str(self.maa_dir) + os.pathsep + os.environ.get("PATH", "")

        self.lib = ctypes.WinDLL(str(libpath))
        required = ("AsstLoadResource", "AsstCreate", "AsstCreateEx", "AsstDestroy",
                    "AsstSetInstanceOption", "AsstConnect", "AsstAppendTask",
                    "AsstStart", "AsstStop", "AsstRunning", "AsstGetVersion")
        missing = [name for name in required if not hasattr(self.lib, name)]
        if missing:
            raise RuntimeError("MAA C API changed; missing exports: " + ", ".join(missing))
        self._set_signatures()

        # 原生日志也留在 MAA 目录，避免随调用工作目录散落文件。
        if hasattr(self.lib, "AsstSetUserDir"):
            self.lib.AsstSetUserDir.argtypes = [ctypes.c_char_p]
            self.lib.AsstSetUserDir.restype = ctypes.c_bool
            if not self.lib.AsstSetUserDir(str(self.maa_dir).encode("utf-8")):
                raise RuntimeError("AsstSetUserDir failed")

        # Resources must be loaded before an instance can be created.
        if not self.lib.AsstLoadResource(str(self.maa_dir).encode("utf-8")):
            raise RuntimeError("AsstLoadResource failed")

        self._on_message = on_message
        if on_message:
            self._callback = self.CallbackType(on_message)
            self.handle = self.lib.AsstCreateEx(self._callback, None)
        else:
            self._callback = None
            self.handle = self.lib.AsstCreate()
        if not self.handle:
            raise RuntimeError("AsstCreate returned a null handle")

    def _set_signatures(self):
        lib = self.lib
        lib.AsstLoadResource.restype = ctypes.c_bool
        lib.AsstLoadResource.argtypes = [ctypes.c_char_p]

        lib.AsstCreate.restype = ctypes.c_void_p
        lib.AsstCreate.argtypes = []
        lib.AsstCreateEx.restype = ctypes.c_void_p
        lib.AsstCreateEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        lib.AsstDestroy.argtypes = [ctypes.c_void_p]

        lib.AsstSetInstanceOption.restype = ctypes.c_bool
        lib.AsstSetInstanceOption.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]

        lib.AsstConnect.restype = ctypes.c_bool
        lib.AsstConnect.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
        if hasattr(lib, "AsstSetConnectionExtras"):
            lib.AsstSetConnectionExtras.restype = None
            lib.AsstSetConnectionExtras.argtypes = [ctypes.c_char_p, ctypes.c_char_p]

        lib.AsstAppendTask.restype = ctypes.c_int
        lib.AsstAppendTask.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]

        lib.AsstStart.restype = ctypes.c_bool
        lib.AsstStart.argtypes = [ctypes.c_void_p]
        lib.AsstStop.restype = ctypes.c_bool
        lib.AsstStop.argtypes = [ctypes.c_void_p]
        lib.AsstRunning.restype = ctypes.c_bool
        lib.AsstRunning.argtypes = [ctypes.c_void_p]

        lib.AsstGetVersion.restype = ctypes.c_char_p
        lib.AsstGetVersion.argtypes = []

    def set_touch_mode(self, mode: str) -> bool:
        # InstanceOptionType.touch_type == 2
        return bool(self.lib.AsstSetInstanceOption(self.handle, 2, mode.encode("utf-8")))

    def set_connection_extras(self, name: str, extras: dict) -> None:
        # Global per-process setting; must be called before connect.
        if not hasattr(self.lib, "AsstSetConnectionExtras"):
            raise RuntimeError("This MaaCore lacks AsstSetConnectionExtras; use --no-mumu for ADB")
        payload = json.dumps(extras, ensure_ascii=False).encode("utf-8")
        self.lib.AsstSetConnectionExtras(name.encode("utf-8"), payload)

    def connect(self, adb_path: str, address: str, config: str) -> bool:
        return bool(
            self.lib.AsstConnect(
                self.handle,
                adb_path.encode("utf-8"),
                address.encode("utf-8"),
                config.encode("utf-8"),
            )
        )

    def append_task(self, task_type: str, params: dict) -> int:
        payload = json.dumps(params, ensure_ascii=False).encode("utf-8")
        return int(self.lib.AsstAppendTask(self.handle, task_type.encode("utf-8"), payload))

    def start(self) -> bool:
        return bool(self.lib.AsstStart(self.handle))

    def stop(self) -> bool:
        return bool(self.lib.AsstStop(self.handle))

    def running(self) -> bool:
        return bool(self.lib.AsstRunning(self.handle))

    def version(self) -> str:
        raw = self.lib.AsstGetVersion()
        return raw.decode("utf-8", errors="replace") if raw else "unknown"

    def destroy(self):
        if getattr(self, "handle", None):
            self.lib.AsstDestroy(self.handle)
            self.handle = None


MSG_NAMES = {
    0: "InternalError",
    1: "InitFailed",
    2: "ConnectionInfo",
    3: "AllTasksCompleted",
    4: "AsyncCallInfo",
    5: "Destroyed",
    10000: "TaskChainError",
    10001: "TaskChainStart",
    10002: "TaskChainCompleted",
    10003: "TaskChainExtraInfo",
    10004: "TaskChainStopped",
    20000: "SubTaskError",
    20001: "SubTaskStart",
    20002: "SubTaskCompleted",
    20003: "SubTaskExtraInfo",
    20004: "SubTaskStopped",
    30000: "ReportRequest",
}


def resolve_stage(stage: str, copilot_dir: pathlib.Path) -> pathlib.Path:
    """Return the JSON path for a stage name or an explicit file path."""
    candidate = pathlib.Path(stage)
    if candidate.exists():
        return candidate.resolve()

    if candidate.suffix.lower() == ".json" and (candidate.parent != pathlib.Path(".")):
        return candidate.resolve()

    by_name = copilot_dir / f"{stage}.json"
    if by_name.exists():
        return by_name.resolve()

    # Allow a relative path from the current directory.
    cwd_rel = (pathlib.Path.cwd() / candidate).resolve()
    if cwd_rel.exists():
        return cwd_rel

    raise FileNotFoundError(f"stage JSON not found: {stage} (searched {copilot_dir})")


def normalize_copilot(data: dict, changes=None) -> dict:
    """Repair requirements exported with impossible elite/skill combinations."""

    def normalize_oper(oper: dict):
        req = oper.get("requirements")
        if req is None:
            return
        if not isinstance(req, dict):
            raise ValueError(f"{oper.get('name')}: requirements must be an object")

        for key in ("elite", "level", "skill_level", "potentiality", "module", "module_level"):
            if key not in req:
                continue
            try:
                raw = req[key]
                if isinstance(raw, bool) or not (isinstance(raw, int) or
                        isinstance(raw, str) and raw.lstrip('-').isdigit()):
                    raise ValueError()
                value = int(raw)
            except (TypeError, ValueError):
                raise ValueError(f"{oper.get('name')}: invalid {key}={req[key]!r}; requirement preserved")
            if value < -1:
                raise ValueError(f"{oper.get('name')}: invalid {key}={value}")
            req[key] = value

        skill_level = req.get("skill_level", 0) or 0
        min_elite = 0
        if skill_level >= 8:
            min_elite = 2
        elif skill_level >= 5:
            min_elite = 1
        if req.get("module", -1) > 0:
            min_elite = 2
        if min_elite and req.get("elite", 0) < min_elite:
            if changes is not None:
                changes.append(f"{oper.get('name')}: elite {req.get('elite', 0)} -> {min_elite}")
            req["elite"] = min_elite

        for key in ("elite", "level", "potentiality", "module", "module_level"):
            if req.get(key) == -1:
                req.pop(key)
        if not req:
            oper.pop("requirements", None)

    for oper in data.get("opers", []):
        normalize_oper(oper)
    for group in data.get("groups", []):
        for oper in group.get("opers", []):
            normalize_oper(oper)
    return data


COMMON_MAA_DIRS = [
    r"D:\MAA",
    r"E:\MAA",
    r"C:\MAA",
    r"D:\Program Files\MAA",
    r"C:\Program Files\MAA",
    r"D:\Program Files (x86)\MAA",
    r"E:\codex\MAA",
]

COMMON_MUMU_DIRS = [
    r"D:\MuMu",
    r"C:\Program Files\Netease\MuMuPlayer-12.0",
    r"C:\Program Files\Netease\MuMu Player 12",
    r"C:\Program Files\Netease\MuMuPlayer",
    r"D:\Program Files\Netease\MuMuPlayer-12.0",
    r"D:\Program Files\Netease\MuMu Player 12",
    r"D:\Program Files\Netease\MuMuPlayer",
]


def detect_maa_dir(explicit=None) -> pathlib.Path:
    """Find a usable MAA install without hard-coding its path."""
    if explicit:
        candidate = pathlib.Path(explicit)
        if (candidate / "MaaCore.dll").exists():
            return candidate
        raise FileNotFoundError(f"MaaCore.dll not found under {candidate}")
    for cand in COMMON_MAA_DIRS:
        if (pathlib.Path(cand) / "MaaCore.dll").exists():
            return pathlib.Path(cand)
    raise FileNotFoundError("MAA install not found; pass --maa-dir explicitly")


def read_gui_settings(maa_dir: pathlib.Path) -> dict:
    """Read MAA's own persisted GUI config for connection settings.

    MAA rewrites gui.new.json whenever the user changes the emulator, adb path,
    or touch mode. Following it keeps this script working across MAA and MuMu
    updates and across a re-pointed MuMu install, without hard-coding paths.
    """
    maa_dir = pathlib.Path(maa_dir)
    gui = maa_dir / "config" / "gui.new.json"
    if not gui.exists():
        return {}
    try:
        data = json.loads(gui.read_text(encoding="utf-8"))
        current = data.get("Current", "Default")
        if not isinstance(data.get("Configurations"), dict) or current not in data["Configurations"]:
            raise ValueError("unrecognized GUI configuration schema/current profile")
        conf = data.get("Configurations", {}).get(current, {})
        conn = conf.get("Gui", {}).get("ConnectSettings", {})
        runtime = conf.get("Gui", {}).get("RuntimeSettings", {})
        startup = conf.get("Gui", {}).get("StartUpSettings", {})
        copilot = conf.get("Gui", {}).get("Copilot", {})
        third_party = conf.get("Gui", {}).get("ThirdParty", {})

        config_name = conn.get("Config") or "MuMuEmulator12"
        extras = conn.get("Extras", {}).get(config_name) or {}
        support_modes = {
            "Never": 0,
            "WhenNeeded": 1,
            "Always": 2,
        }
        support_mode = copilot.get("SupportMode", "WhenNeeded")
        if support_mode not in support_modes:
            raise ValueError(f"unknown MAA support mode: {support_mode!r}")
        support_usage = support_modes[support_mode]
        return {
            "config": config_name,
            "adb": conn.get("AdbPath") or None,
            "address": conn.get("Address") or None,
            "touch_mode": conn.get("TouchMode") or None,
            "client_type": runtime.get("ClientType") or "Official",
            "mumu_path": extras.get("EmulatorPath") or None,
            "mumu_extras_enabled": bool(extras.get("IsEnabled", False)),
            "emulator_exe": startup.get("EmulatorPath") or None,
            "support_unit_usage": support_usage,
            "yituliu_token": third_party.get("YituliuOpenApiToken") or "",
            "operbox_use_yituliu": bool(third_party.get("OperBoxUseYituliuApi")),
        }
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        raise RuntimeError(f"Cannot read MAA GUI settings {gui}: {exc}") from exc


def _mumu_path_from_registry():
    uninstall_keys = [
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
    ]
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for base in uninstall_keys:
            try:
                with winreg.OpenKey(hive, base) as key:
                    index = 0
                    while True:
                        try:
                            sub = winreg.EnumKey(key, index)
                        except OSError:
                            break
                        index += 1
                        try:
                            with winreg.OpenKey(hive, base + "\\" + sub) as subkey:
                                display = str(winreg.QueryValueEx(subkey, "DisplayName")[0] or "")
                                if "mumu" not in display.lower():
                                    continue
                                loc = str(winreg.QueryValueEx(subkey, "InstallLocation")[0] or "")
                                if loc and pathlib.Path(loc).exists():
                                    return loc
                        except OSError:
                            continue
            except OSError:
                continue
    return None


def detect_mumu_path(maa_dir: pathlib.Path, explicit=None, gui_path=None):
    """Locate the MuMu install root, or None when extras are unavailable."""
    if explicit:
        candidate = pathlib.Path(explicit)
        if candidate.exists():
            return candidate
        raise FileNotFoundError(f"MuMu dir not found: {explicit}")
    candidates = [gui_path, _mumu_path_from_registry(), *COMMON_MUMU_DIRS]
    for cand in candidates:
        if cand and pathlib.Path(cand).exists():
            return pathlib.Path(cand)
    return None


def detect_adb(mumu_path, explicit=None, gui_adb=None) -> str:
    """Resolve an adb binary, preferring MAA GUI config then MuMu's own adb."""
    if explicit:
        return explicit
    if gui_adb and pathlib.Path(gui_adb).exists():
        return str(pathlib.Path(gui_adb))
    if mumu_path:
        direct = mumu_path / "nx_main" / "adb.exe"
        if direct.exists():
            return str(direct)
        for adb in sorted(mumu_path.rglob("adb.exe")):
            return str(adb)
    return "adb"


def resolve_connection(args) -> dict:
    """Resolve connection inputs: CLI overrides > MAA GUI config > defaults."""
    maa_dir = detect_maa_dir(getattr(args, "maa_dir", None))
    gui = read_gui_settings(maa_dir)
    mumu_flag = getattr(args, "mumu", None)
    mumu_enabled = gui.get("mumu_extras_enabled", False) if mumu_flag is None else mumu_flag
    mumu_path = detect_mumu_path(
        maa_dir,
        getattr(args, "mumu_path", None),
        gui.get("mumu_path"),
    ) if mumu_enabled else None
    return {
        "maa_dir": maa_dir,
        "gui": gui,
        "mumu_path": mumu_path,
        "mumu_enabled": mumu_enabled,
        "adb": getattr(args, "adb", None) or gui.get("adb") or detect_adb(mumu_path, None),
        "config": getattr(args, "config", None) or gui.get("config") or "MuMuEmulator12",
        "address": getattr(args, "address", None) or gui.get("address") or "127.0.0.1:16384",
        "touch": getattr(args, "touch", None) or gui.get("touch_mode") or "maatouch",
        "client_type": getattr(args, "client_type", None) or gui.get("client_type") or "Official",
        "support_unit_usage": gui.get("support_unit_usage", 1),
    }


def append_copilot_list(
    core,
    sources,
    work_dir: pathlib.Path,
    formation: bool,
    support_unit_usage: int,
    operbox_data_path: Optional[pathlib.Path],
    raid: bool = False,
):
    """Append one Copilot task over a job list; MAA navigates between stages.

    Single ``filename`` mode expects an open stage card. ``copilot_list``
    includes MultiCopilotTaskPlugin; event navigation needs the activity map.
    """

    def payload(paths):
        task = {
            "enable": True,
            "copilot_list": [
                {
                    "filename": str(p),
                    "id": i,
                    **({"is_raid": True} if raid else {}),
                }
                for i, p in enumerate(paths)
            ],
            "formation": formation,
            "support_unit_usage": support_unit_usage,
        }
        if operbox_data_path:
            task["operbox_data_path"] = str(operbox_data_path)
        return task

    task_id = core.append_task("Copilot", payload(sources))
    return sources, task_id


def append_copilot_direct(
    core,
    src: pathlib.Path,
    work_dir: pathlib.Path,
    formation: bool,
    support_unit_usage: int,
    operbox_data_path: Optional[pathlib.Path],
):
    """Append a single job that starts from the current stage screen."""
    base_task = {
        "enable": True,
        "filename": str(src),
        "formation": formation,
        "support_unit_usage": support_unit_usage,
    }
    if operbox_data_path:
        base_task["operbox_data_path"] = str(operbox_data_path)
    task_id = core.append_task(
        "Copilot",
        base_task,
    )
    return src, task_id


def find_operbox_data(maa_dir: pathlib.Path):
    """Return MAA's full operator snapshot when it contains skill data."""
    path = maa_dir / "data" / "OperBoxData.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Invalid progression snapshot {path}: {exc}") from exc
    own_opers = data.get("own_opers") or []
    if data.get("source") == "yituliu" and any(oper.get("skills") for oper in own_opers):
        return path
    return None


def launch_emulator(exe: pathlib.Path, wait_seconds: int):
    if not exe.exists():
        raise FileNotFoundError(f"emulator exe not found: {exe}")
    subprocess.Popen([str(exe)], cwd=str(exe.parent))
    print(f"[emu] launched {exe.name}, waiting {wait_seconds}s", flush=True)
    time.sleep(wait_seconds)


class NativePrecheck:
    """仅提交任务，绝不连接/启动；复用 MAA 的解析、地图和全局编队预检。"""

    def __init__(self, maa_dir, operbox_path, allow_support=False):
        self.events = []
        self.operbox_path = operbox_path
        self.allow_support = allow_support
        self.core = MaaCore(maa_dir, on_message=self.on_message)
        try:
            self.tmp = tempfile.TemporaryDirectory(prefix="maa-precheck-")
        except OSError:
            self.core.destroy()
            raise

    def on_message(self, msg, details, arg):
        if details and msg in (20000, 20003, 10000):
            try:
                self.events.append(json.loads(details.decode("utf-8")))
            except (ValueError, UnicodeError):
                self.events.append({"what": "UnreadableNativeCallback"})

    def check(self, job):
        self.events.clear()
        path = pathlib.Path(self.tmp.name) / "candidate.json"
        path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        task = {"filename": str(path), "formation": True,
                "support_unit_usage": int(self.allow_support),
                "operbox_data_path": str(self.operbox_path)}
        accepted = bool(self.core.append_task("Copilot", task))
        borrowed = [e.get("details", {}).get("may_borrow_oper") for e in self.events
                    if e.get("what") == "BattleFormationOperbox1Unmatched"]
        reason = next((e.get("why") or e.get("what") for e in reversed(self.events)
                       if e.get("why") or e.get("what")), "native task rejected")
        return accepted, next((name for name in borrowed if name), None), reason

    def close(self):
        self.core.destroy()
        self.tmp.cleanup()


class DeviceLock:
    """同一设备的本 Skill 运行器互斥；系统在进程退出时释放句柄。"""

    def __init__(self, address):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        self.kernel.CreateMutexW.restype = ctypes.c_void_p
        self.kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        key = hashlib.sha256(address.encode("utf-8")).hexdigest()[:20]
        self.handle = self.kernel.CreateMutexW(None, False, "Local\\MAACodex-" + key)
        error = ctypes.get_last_error()
        if not self.handle:
            raise OSError(error, "Cannot create device lock")
        if error == 183:
            self.close()
            raise RuntimeError(f"Another skill runner is using {address}")

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


class RunProgress:
    """从原生回调汇总结果；不截图轮询，不把任务结束当成三星。"""

    def __init__(self, stages, direct=False, raid=False):
        self.results = [{"stage": s, "status": "not_started"} for s in stages]
        self.active = None
        self.direct = direct
        self.raid = raid
        self.errors = []
        self.stopped = False
        self.last_stage_time = time.monotonic()

    def consume(self, msg, data):
        detail = data.get("details") or {}
        if data.get("what") == "CopilotListLoadTaskFileSuccess":
            index = detail.get("id")
            if isinstance(index, int) and 0 <= index < len(self.results) and self.results[index]["stage"] == detail.get("stage_name"):
                self.active = index
                self.results[index]["status"] = "unconfirmed"
                self.last_stage_time = time.monotonic()
            else:
                self.active = None
                self.errors.append("Unrecognized stage callback; check MAA compatibility")
        if self.direct and msg == 10001 and data.get("taskchain") == "Copilot":
            self.active = 0
            self.results[0]["status"] = "unconfirmed"
            self.last_stage_time = time.monotonic()
        if msg == 20002 and self.active is not None and data.get("taskchain") in ("Copilot", "Custom"):
            task = detail.get("task", "").split("@")[-1]
            if task == THREE_STAR_TASK:
                self.results[self.active]["status"] = "three_star"
            elif self.raid and task == CHALLENGE_TASK:
                self.results[self.active]["status"] = "challenge_clear"
            elif task == "FightMissionFailed":
                self.results[self.active]["status"] = "failed"
        if msg in (0, 1, 10000):
            self.errors.append(data.get("why") or data.get("what") or data.get("taskchain") or MSG_NAMES.get(msg))
        if msg == 10004:
            self.stopped = True
            if self.active is not None and self.results[self.active]["status"] == "unconfirmed":
                self.results[self.active]["status"] = "stopped"

    def exit_code(self):
        if self.errors or self.stopped:
            return 1
        success = {"three_star", "challenge_clear"}
        return 0 if all(r["status"] in success for r in self.results) else 3


def check_settlement_resource(maa_dir):
    path = maa_dir / "resource" / "tasks" / "tasks.json"
    if not path.exists():
        path = maa_dir / "resource" / "tasks.json"
    tasks = json.loads(path.read_text(encoding="utf-8"))
    if SETTLEMENT_TASK not in tasks or THREE_STAR_TASK not in tasks or CHALLENGE_TASK not in tasks:
        raise RuntimeError(f"MAA settlement resources changed in {path}; update the adapter before running")


def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stages", nargs="*", help="stage names or JSON paths, e.g. AD-EX-2 ./x.json")
    p.add_argument("--maa-dir", default=None, help="MAA install directory (auto-detected when omitted)")
    p.add_argument("--copilot-dir", default=None, help="directory holding copilot JSONs")
    p.add_argument("--adb", default=None, help="adb executable path (MAA GUI config when omitted)")
    p.add_argument("--address", default=None, help="emulator ADB address (MAA GUI config when omitted)")
    p.add_argument("--config", default=None, help="connection config name (MAA GUI config when omitted)")
    p.add_argument("--touch", default=None, help="touch mode (MAA GUI config when omitted)")
    p.add_argument("--mumu", action="store_true", default=None, help="enable MuMu extras (default: follow MAA GUI)")
    p.add_argument("--no-mumu", dest="mumu", action="store_false", help="disable MuMu extras")
    p.add_argument("--mumu-path", default=None, help="MuMu install directory (auto-detected when omitted)")
    p.add_argument("--client-type", default=None, help="game client type (MAA GUI config when omitted)")
    p.add_argument("--no-start-game", action="store_true", help="do not run StartUp task")
    p.add_argument("--direct", action="store_true", help="run one job from the current stage screen (implies --no-start-game)")
    p.add_argument("--raid", action="store_true", help="run list jobs in challenge/raid mode")
    p.add_argument("--close-game", action="store_true", help="run CloseDown after copilot")
    p.add_argument("--formation", action="store_true", default=True, help="enable auto formation")
    p.add_argument("--no-formation", dest="formation", action="store_false", help="disable auto formation")
    p.add_argument(
        "--skip-local-precheck",
        action="store_true",
        help="do not block on the saved roster snapshot; MAA native formation precheck still applies",
    )
    p.add_argument("--launch-emulator", default=None, help="path to emulator exe to launch first")
    p.add_argument("--wait", type=int, default=60, help="seconds to wait after launching emulator")
    p.add_argument("--timeout", type=int, default=0, help="abort after N seconds (0 = no limit)")
    p.add_argument("--stage-timeout", type=int, default=900, help="maximum seconds per stage, including navigation (0 disables)")
    p.add_argument("--check", action="store_true", help="native import/precheck only; never connect or start the game")
    p.add_argument("--verbose", action="store_true", help="print every callback instead of compact progress")
    p.add_argument("--log", default=None, help="callback log (default: MAA/debug/codex-copilot.jsonl; replaced each run)")
    return p.parse_args(argv)


def main(argv=None):
    configure_console()
    args = parse_args(argv if argv is not None else sys.argv[1:])
    core = lock = log = None
    work_dir = None
    progress = None
    started = False
    try:
        conn = resolve_connection(args)
        maa_dir = conn["maa_dir"]
        copilot_dir = pathlib.Path(args.copilot_dir) if args.copilot_dir else maa_dir / "config" / "copilot"
        source_paths = []
        for stage in args.stages:
            resolved = resolve_stage(stage, copilot_dir)
            source_paths.extend(sorted(resolved.glob("*.json")) if resolved.is_dir() else [resolved])
        if not source_paths or args.direct and len(source_paths) != 1:
            raise ValueError("Supply jobs; --direct requires exactly one JSON")
        if args.direct and args.raid:
            raise ValueError("--raid applies to list mode; open the challenge stage before using --direct")
        check_settlement_resource(maa_dir)
        box_path = find_operbox_data(maa_dir) if args.formation else None
        owned = None
        if box_path:
            box = json.loads(box_path.read_text(encoding="utf-8"))
            owned = {o["name"]: o for o in box["own_opers"]}
            print(f"[snapshot] {box.get('syncTime', 'unknown')} {box_path}", flush=True)
        else:
            print("[warning] full progression unavailable or formation disabled; native progression precheck disabled", flush=True)

        work_dir = pathlib.Path(tempfile.mkdtemp(prefix="maa-copilot-")).resolve()
        paths, stages = [], []
        # 只修正有依据的字段；原文件不变，未知要求不静默消失。
        from operbox import assess_copilot, restrict_local_requirements, copilot_is_unusable
        for index, src in enumerate(source_paths):
            changes = []
            job = normalize_copilot(json.loads(src.read_text(encoding="utf-8")), changes)
            if not job.get("stage_name") or not job.get("actions") or copilot_is_unusable(job):
                raise ValueError(f"Incomplete/withdrawn copilot: {src}")
            if changes:
                print("[normalize] " + "; ".join(changes), flush=True)
            if owned is not None:
                assessment = assess_copilot(owned, job)
                if args.skip_local_precheck:
                    if assessment["gaps"]:
                        print(
                            f"[snapshot-warning] {src.name}: "
                            + "; ".join(g["detail"] for g in assessment["gaps"])
                            + " | deferring to MAA native precheck",
                            flush=True,
                        )
                else:
                    if assessment["gaps"] and not (conn["support_unit_usage"] and assessment["support_possible"]):
                        raise ValueError(f"{src.name}: " + "; ".join(g['detail'] for g in assessment['gaps']))
                    job = restrict_local_requirements(owned, job)
                if assessment["warnings"]:
                    print(f"[unverified] {src.name}: " + "; ".join(assessment["warnings"]), flush=True)
            dst = work_dir / f"{index:02d}_{src.name}"
            dst.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
            paths.append(dst)
            stages.append(job["stage_name"])
        progress = RunProgress(stages, direct=args.direct, raid=args.raid)
        if not args.check:
            lock = DeviceLock(conn["address"])
        log_path = pathlib.Path(args.log) if args.log else maa_dir / "debug" / (
            "codex-check.jsonl" if args.check else "codex-copilot.jsonl")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log = log_path.open("w", encoding="utf-8", buffering=1)
        print(f"[log] {log_path}", flush=True)

        def on_message(msg, details, arg):
            try:
                data = json.loads(details.decode("utf-8")) if details else {}
                log.write(json.dumps({"msg": msg, "data": data}, ensure_ascii=False) + "\n")
                progress.consume(msg, data)
                if args.verbose:
                    print(f"[{MSG_NAMES.get(msg, msg)}] {json.dumps(data, ensure_ascii=False)}", flush=True)
                elif data.get("what") == "CopilotListLoadTaskFileSuccess":
                    print(f"[stage] {data.get('details', {}).get('stage_name')}", flush=True)
                elif msg in (0, 1, 10000, 10004, 20000):
                    print(f"[native] {MSG_NAMES.get(msg, msg)}: {data.get('why') or data.get('what') or data.get('taskchain')}", flush=True)
            except (ValueError, TypeError, AttributeError, UnicodeError) as exc:
                progress.errors.append(f"Unsupported callback: {exc}")

        core = MaaCore(maa_dir, on_message=on_message)
        print(f"[core] {core.version()} | {maa_dir}", flush=True)
        log.write(json.dumps({"version": core.version(), "sources": [str(p) for p in source_paths],
                              "stages": stages, "direct": args.direct, "raid": args.raid}, ensure_ascii=False) + "\n")
        if not args.direct and not args.no_start_game:
            if not core.append_task("StartUp", {"client_type": conn["client_type"], "start_game_enabled": True}):
                raise RuntimeError("MAA rejected StartUp parameters")
        if args.direct:
            _, task_id = append_copilot_direct(core, paths[0], work_dir, args.formation, conn["support_unit_usage"], box_path)
        else:
            _, task_id = append_copilot_list(
                core,
                paths,
                work_dir,
                args.formation,
                conn["support_unit_usage"],
                box_path,
                raid=args.raid,
            )
        if not task_id:
            raise RuntimeError("MAA rejected Copilot; inspect native reason above and callback log")
        if args.direct and not core.append_task("Custom", {"task_names": [SETTLEMENT_TASK]}):
            raise RuntimeError("MAA rejected native settlement task")
        if args.close_game and not core.append_task("CloseDown", {"client_type": conn["client_type"]}):
            raise RuntimeError("MAA rejected CloseDown parameters")
        if args.check:
            if progress.errors:
                raise RuntimeError("; ".join(progress.errors))
            print(f"[checked] {len(paths)} jobs accepted by MaaCore; no device connection or battle", flush=True)
            return 0

        if args.launch_emulator:
            launch_emulator(pathlib.Path(args.launch_emulator), args.wait)
        if conn["mumu_path"]:
            core.set_connection_extras(conn["config"], {"path": str(conn["mumu_path"]), "touch": True, "client_type": conn["client_type"]})
        if not core.set_touch_mode(conn["touch"]):
            raise RuntimeError(f"MAA rejected touch mode {conn['touch']}")
        if not core.connect(conn["adb"], conn["address"], conn["config"]):
            raise RuntimeError(f"Connection failed: {conn['address']} ({conn['config']})")
        if not core.start():
            raise RuntimeError("AsstStart failed")
        started = True
        start = progress.last_stage_time = time.monotonic()
        while core.running():
            now = time.monotonic()
            if (args.timeout and now - start > args.timeout) or (args.stage_timeout and now - progress.last_stage_time > args.stage_timeout):
                if progress.active is not None and progress.results[progress.active]["status"] not in ("three_star", "challenge_clear"):
                    progress.results[progress.active]["status"] = "timeout"
                progress.errors.append("timeout; inspect game before any retry")
                core.stop()
                break
            time.sleep(1)
        return progress.exit_code()
    except KeyboardInterrupt:
        if core:
            core.stop()
        if progress:
            progress.stopped = True
        return 130
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        if core:
            core.destroy()
        if progress and started:
            for result in progress.results:
                print(f"[result] {result['stage']}: {result['status']}", flush=True)
            if progress.errors:
                print("[error] " + "; ".join(progress.errors), flush=True)
        if log:
            log.close()
        if lock:
            lock.close()
        if work_dir:
            if work_dir.parent != pathlib.Path(tempfile.gettempdir()).resolve() or not work_dir.name.startswith("maa-copilot-"):
                raise RuntimeError(f"Refusing to remove unexpected temporary directory: {work_dir}")
            shutil.rmtree(work_dir)


if __name__ == "__main__":
    sys.modules.setdefault("run_copilot", sys.modules[__name__])
    raise SystemExit(main())
