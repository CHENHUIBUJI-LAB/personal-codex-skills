"""离线回归：练度误判、培养汇总、原生回调与无设备预检边界。

运行 python -B scripts/test_skill.py；不连接模拟器，不请求网络。
"""
import contextlib
import copy
import io
import json
import pathlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import operbox as box
import run_copilot as runner


def owned():
    return {"A": {"name": "A", "elite": 2, "level": 60, "potential": 1,
                  "mainSkillLevel": 7, "skills": [{"level": 0}],
                  "equips": [{"type": "X", "level": 1}]}}


def oper(skill_level=7):
    return {"name": "A", "skill": 1,
            "requirements": {"elite": 2, "level": 60, "skill_level": skill_level}}


def job(member=None, stage="stage"):
    return {"stage_name": stage, "opers": [member or oper()], "actions": [{"type": "SpeedUp"}]}


class RegressionTests(unittest.TestCase):
    def test_unknown_group_not_confirmed(self):
        roster = owned()
        del roster["A"]["skills"]
        grouped = {"groups": [{"name": "output", "opers": [oper(10)]}]}
        blockers, warnings = box.match_copilot(roster, grouped)
        self.assertFalse(blockers)
        self.assertTrue(warnings)

    def test_missing_author_requirements_not_confirmed(self):
        self.assertTrue(box.match_copilot(owned(), job({"name": "A", "skill": 1}))[1])

    def test_invalid_requirements_are_not_erased(self):
        member = oper()
        member["requirements"]["skill_level"] = "M3"
        original = job(member)
        with self.assertRaises(ValueError):
            runner.normalize_copilot(copy.deepcopy(original))
        self.assertEqual(original["opers"][0]["requirements"]["skill_level"], "M3")
        self.assertTrue(box.match_copilot(owned(), original)[1])

    def test_promoted_level_uses_native_order(self):
        member = oper()
        member["requirements"].update(elite=1, level=80)
        self.assertFalse(box.match_copilot(owned(), job(member))[0])

    def test_module_type_and_level_are_separate(self):
        member = oper()
        member["requirements"].update(module=1, module_level=3)
        gaps, warnings = box.operator_gap_details(owned()["A"], member)
        self.assertFalse(warnings)
        self.assertEqual([(g["kind"], g["have"], g["need"]) for g in gaps], [("module", 1, 3)])
        member["requirements"]["module"] = 999
        self.assertTrue(box.operator_gap_details(owned()["A"], member)[1])

    def test_owned_undertrained_support_is_native_candidate(self):
        assessment = box.assess_copilot(owned(), job(oper(10)))
        self.assertTrue(assessment["support_possible"])
        member = oper(10)
        member["requirements"].update(module=1, module_level=3)
        self.assertFalse(box.assess_copilot(owned(), job(member))["support_possible"])

    def test_native_group_does_not_choose_bad_module_alternate(self):
        good, bad = oper(), oper()
        good["name"] = "B"
        bad["requirements"].update(module=1, module_level=3)
        roster = owned()
        roster["B"] = dict(roster["A"], name="B")
        grouped = {"groups": [{"name": "x", "opers": [bad, good]}]}
        filtered = box.restrict_local_requirements(roster, grouped)
        self.assertEqual([o["name"] for o in filtered["groups"][0]["opers"]], ["B"])
        self.assertEqual(len(grouped["groups"][0]["opers"]), 2)

    def test_training_targets_deduplicate_and_take_maximum(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            roster = root / "box.json"
            roster.write_text(json.dumps({"source": "yituliu", "own_opers": list(owned().values())}), encoding="utf-8")
            paths = []
            for name, requirement in (("low", 8), ("high", 10), ("duplicate", 10)):
                path = root / (name + ".json")
                path.write_text(json.dumps(job(oper(requirement))), encoding="utf-8")
                paths.append(str(path))
            args = SimpleNamespace(operbox=str(roster), stages=paths, output=None)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(box.run_recommend(args), 0)
            text = output.getvalue()
            self.assertIn("作业样本：2 份", text)
            self.assertIn("→ 专三", text)
            self.assertIn("| 2 | 1 | stage |", text)

    def test_task_completion_alone_is_not_three_star(self):
        progress = runner.RunProgress(["stage"], direct=True)
        progress.consume(10001, {"taskchain": "Copilot"})
        progress.consume(10002, {"taskchain": "Copilot"})
        self.assertEqual(progress.exit_code(), 3)
        progress.consume(20002, {"taskchain": "Custom", "details": {"task": "StageDrops-Stars-3"}})
        self.assertEqual(progress.exit_code(), 0)

    def test_list_results_stay_bound_to_stage(self):
        progress = runner.RunProgress(["first", "second"])
        progress.consume(20003, {"what": "CopilotListLoadTaskFileSuccess", "details": {"id": 0, "stage_name": "first"}})
        progress.consume(20002, {"taskchain": "Copilot", "details": {"task": "Copilot@StageDrops-Stars-3"}})
        progress.consume(20003, {"what": "CopilotListLoadTaskFileSuccess", "details": {"id": 1, "stage_name": "second"}})
        progress.consume(10004, {"taskchain": "Copilot"})
        self.assertEqual([r["status"] for r in progress.results], ["three_star", "stopped"])
        self.assertNotEqual(progress.exit_code(), 0)

    def test_check_never_launches_connects_or_starts(self):
        class FakeCore:
            def __init__(self, *args, **kwargs):
                pass

            def version(self):
                return "fixture"

            def append_task(self, *args):
                return 1

            def destroy(self):
                pass

            def connect(self, *args):
                raise AssertionError("check must not connect")

            def start(self):
                raise AssertionError("check must not start")

        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            path = root / "job.json"
            path.write_text(json.dumps(job()), encoding="utf-8")
            conn = {"maa_dir": root, "support_unit_usage": 0}
            with patch.object(runner, "MaaCore", FakeCore), patch.object(runner, "resolve_connection", return_value=conn), \
                 patch.object(runner, "check_settlement_resource"), patch.object(runner, "find_operbox_data", return_value=None), \
                 patch.object(runner, "launch_emulator", side_effect=AssertionError("must not launch")), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(runner.main([str(path), "--direct", "--check", "--launch-emulator", "never.exe"]), 0)

    def test_changed_resources_fail_before_native_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "resource").mkdir()
            (root / "resource" / "tasks.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                runner.check_settlement_resource(root)

    def test_connection_follows_gui_and_rejects_unknown_schema(self):
        args = SimpleNamespace(maa_dir=None, mumu=None)
        with patch.object(runner, "detect_maa_dir", return_value=pathlib.Path("fixture")), \
             patch.object(runner, "read_gui_settings", return_value={"mumu_extras_enabled": False}), \
             patch.object(runner, "detect_mumu_path", side_effect=AssertionError("disabled extras must not probe MuMu")):
            self.assertIsNone(runner.resolve_connection(args)["mumu_path"])
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "config").mkdir()
            (root / "config" / "gui.new.json").write_text('{"new_schema": true}', encoding="utf-8")
            with self.assertRaises(RuntimeError):
                runner.read_gui_settings(root)

    def test_plan_uses_native_rejection_and_validates_full_stage(self):
        class Precheck:
            def __init__(self, *args):
                self.core = SimpleNamespace(version=lambda: "fixture")

            def check(self, candidate):
                return candidate.get("doc", {}).get("title") != "reject", None, "OperatorMissing"

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            roster = root / "box.json"
            roster.write_text(json.dumps({"source": "yituliu", "own_opers": list(owned().values())}), encoding="utf-8")
            jobs = {i: job() for i in (1, 2, 3)}
            jobs[1]["doc"] = {"title": "reject"}
            jobs[2]["stage_name"] = "wrong-stage"
            rows = [{"id": i, "content": job(), "views": 10 - i} for i in (1, 2, 3)]
            args = SimpleNamespace(maa_dir=str(root), operbox=str(roster), allow_support=False,
                                   stages=["stage"], output_dir=str(root / "jobs"), refresh=True,
                                   timeout=1, fetch_limit=12, keep_alternatives=False)
            with patch.object(box, "detect_maa_dir", return_value=root), \
                 patch.object(box, "stage_name_map", return_value={}), \
                 patch.object(box, "NativePrecheck", Precheck), \
                 patch.object(box, "query_copilot_candidates", return_value=rows) as query, \
                 patch.object(box, "fetch_copilot_job", side_effect=lambda i, timeout: jobs[i]), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(box.run_plan(args), 0)
                saved = json.loads((root / "jobs" / "stage.json").read_text(encoding="utf-8"))
                self.assertEqual(saved, jobs[3])
                # 第二次复用，只做本地/原生预检，不再访问网络。
                args.refresh = False
                query.reset_mock()
                self.assertEqual(box.run_plan(args), 0)
                query.assert_not_called()

    def test_plan_saves_training_alternative_after_success(self):
        class Precheck:
            def __init__(self, *args):
                self.core = SimpleNamespace(version=lambda: "fixture")

            def check(self, candidate):
                return True, None, "ok"

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            roster = root / "box.json"
            roster.write_text(json.dumps({"source": "yituliu", "own_opers": list(owned().values())}), encoding="utf-8")
            jobs = {1: job(), 2: job(oper(10))}
            rows = [{"id": i, "content": content} for i, content in jobs.items()]
            args = SimpleNamespace(maa_dir=str(root), operbox=str(roster), allow_support=False,
                                   stages=["stage"], output_dir=str(root / "jobs"), refresh=True,
                                   timeout=1, fetch_limit=12, keep_alternatives=True)
            with patch.object(box, "detect_maa_dir", return_value=root), \
                 patch.object(box, "stage_name_map", return_value={}), \
                 patch.object(box, "NativePrecheck", Precheck), \
                 patch.object(box, "query_copilot_candidates", return_value=rows), \
                 patch.object(box, "fetch_copilot_job", side_effect=lambda i, timeout: jobs[i]), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(box.run_plan(args), 0)
            self.assertTrue((root / "jobs" / "stage.json").exists())
            self.assertEqual(json.loads((root / "jobs" / "closest" / "stage.json").read_text(encoding="utf-8")), jobs[2])


if __name__ == "__main__":
    unittest.main()
