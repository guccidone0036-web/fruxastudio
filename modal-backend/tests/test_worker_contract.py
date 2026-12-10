import ast
import pathlib
import re
import unittest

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


class WorkerContractTests(unittest.TestCase):
    def test_exactly_22_reference_voices(self):
        voices = assignment("VOICE_FILES")
        self.assertEqual(len(voices), 22)
        self.assertEqual(len(set(voices.values())), 22)
        self.assertIn("Shima", voices)
        self.assertIn("Mahesh", voices)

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

    def test_worker_has_no_external_fish_api_dependency(self):
        self.assertNotIn("api.fish.audio", SOURCE.lower())
        self.assertNotIn("fish_key", SOURCE.lower())


if __name__ == "__main__":
    unittest.main()
