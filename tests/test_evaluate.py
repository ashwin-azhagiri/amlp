"""The held-out evaluation runs once per model."""
import tempfile
import unittest
from pathlib import Path

from training import evaluate


class EvaluateTests(unittest.TestCase):
    def test_refuses_to_score_a_model_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "holdout_evaluation.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "scored once"):
                evaluate.evaluate("unused.sqlite", folder)


if __name__ == "__main__":
    unittest.main()
