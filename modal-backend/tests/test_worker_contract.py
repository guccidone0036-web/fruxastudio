import ast
import json
import pathlib
import re
import unittest
from unittest.mock import Mock

WORKER = pathlib.Path(__file__).parents[1] / "worker.py"
SOURCE = WORKER.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def assignment(name):
    for node in TREE.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return ast.literal_eval(node.value)
    raise AssertionError(f"Missing assignment: {name}")


def load_split_text():
    node = next(
        item for item in TREE.body
        if isinstance(item, ast.FunctionDef) and item.name == "split_text"
    )
    module = ast.Module(body=[node], type_ignores=[])
    namespace = {"re": re, "CHUNK_CHARS": 220}
    exec(compile(module, str(WORKER), "exec"), namespace)
    return namespace["split_text"]


def load_compute_guard():
    node = next(
        item for item in TREE.body
        if isinstance(item, ast.FunctionDef) and item.name == "assert_compute_allowed"
    )
    module = ast.Module(body=[node], type_ignores=[])
    namespace = {
        "urllib": __import__("urllib"),
        "_current_month_start": lambda: "2026-12-01",
        "_admin_request": Mock(return_value=[{
            "manual_enabled": True, "paused": False, "billing_pause_reason": None
        }]),
        "_pause_and_alert": Mock(),
        "modal": Mock(),
    }
    namespace["modal"].Workspace.from_context.return_value.billing.summary.return_value.metered_cost = 24.99
    exec(compile(module, str(WORKER), "exec"), namespace)
    return namespace["assert_compute_allowed"], namespace


class WorkerContractTests(unittest.TestCase):
    def test_reference_voices_load_from_separate_registry(self):
        registry_path = WORKER.parents[1] / "voices" / "registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        entries = registry["voices"]
        names = [entry["name"] for entry in entries]
        filenames = [entry["file"] for entry in entries]
        self.assertEqual(registry["version"], 1)
        self.assertEqual(len(entries), 22)
        self.assertEqual(len(set(names)), 22)
        self.assertEqual(len(set(filenames)), 22)
        self.assertIn("Shima", names)
        self.assertIn("Mahesh", names)
        self.assertTrue(all(re.fullmatch(r"[0-9]{2}_[a-z0-9_]+\\.mp3", name) for name in filenames))
        self.assertIn("_load_voice_registry()", SOURCE)

    def test_natural_baseline_is_preserved(self):
        self.assertEqual(assignment("EXAGGERATION"), 0.35)
        self.assertEqual(assignment("CFG_WEIGHT"), 0.5)
        self.assertEqual(assignment("TEMPERATURE"), 0.1)
        self.assertEqual(assignment("RANDOM_SEED"), 4)

    def test_hindi_source_revision_is_immutable(self):
        revision = assignment("MODEL_REVISION")
        self.assertRegex(revision, r"^[0-9a-f]{40}$")

    def test_split_text_keeps_all_words_and_bounds_chunks(self):
        split_text = load_split_text()
        source = "पहला वाक्य। दूसरा वाक्य बहुत लंबा है और इसे कई हिस्सों में बाँटना चाहिए। " * 20
        chunks = split_text(source, max_chars=80)
        self.assertTrue(chunks)
        self.assertTrue(all(0 < len(chunk) <= 80 for chunk in chunks))
        self.assertEqual(" ".join(" ".join(chunks).split()), " ".join(source.split()))

    def test_billing_guard_uses_metered_cost_and_25_usd_cutoff(self):
        self.assertIn("summary.metered_cost", SOURCE)
        self.assertIn("metered_cost >= 25.0", SOURCE)
        self.assertIn('modal.Cron("*/1 * * * *")', SOURCE)
        self.assertIn("def assert_compute_allowed", SOURCE)
        self.assertGreaterEqual(SOURCE.count("assert_compute_allowed()"), 3)

    def test_compute_guard_allows_only_manual_on_and_below_25(self):
        guard, env = load_compute_guard()
        guard()
        env["_admin_request"].assert_called_once()
        env["modal"].Workspace.from_context.return_value.billing.summary.assert_called_once()

    def test_compute_guard_blocks_when_manual_switch_is_off(self):
        guard, env = load_compute_guard()
        env["_admin_request"].return_value = [{
            "manual_enabled": False, "paused": False, "billing_pause_reason": None
        }]
        with self.assertRaisesRegex(RuntimeError, "paused or billing guard unavailable"):
            guard()
        env["modal"].Workspace.from_context.return_value.billing.summary.assert_not_called()

    def test_compute_guard_pauses_at_or_above_25(self):
        guard, env = load_compute_guard()
        env["modal"].Workspace.from_context.return_value.billing.summary.return_value.metered_cost = 25.0
        with self.assertRaisesRegex(RuntimeError, "25 Modal usage cutoff"):
            guard()
        env["_pause_and_alert"].assert_called_once()

    def test_worker_has_no_external_fish_api_dependency(self):
        self.assertNotIn("api.fish.audio", SOURCE.lower())
        self.assertNotIn("fish_key", SOURCE.lower())


if __name__ == "__main__":
    unittest.main()
