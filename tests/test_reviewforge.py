import json
import tempfile
import unittest
from pathlib import Path

from reviewforge.config import Config, ScreenItem, Subset, yaml
from reviewforge.scaffold import init_project
from reviewforge.screen import Screen
from reviewforge import validate
from reviewforge.verify import Verifier


class TestReviewForge(unittest.TestCase):
    @unittest.skipIf(yaml is None, "pyyaml not installed in base Python environment")
    def test_scaffold_and_config_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "sample_review"
            init_project(str(proj))
            self.assertTrue((proj / "config.yaml").exists())
            cfg = Config.load(proj / "config.yaml")
            self.assertEqual(cfg.validate(), [])

    @unittest.skipIf(yaml is None, "pyyaml not installed in base Python environment")
    def test_example_zinc_air_config_validates(self):
        repo_root = Path(__file__).resolve().parent.parent
        cfg = Config.load(repo_root / "examples" / "zinc_air_batteries.yaml")
        self.assertEqual(cfg.validate(), [])
        self.assertGreaterEqual(len(cfg.screen_items), 4)

    def test_lexical_screen_and_proximity_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "textcache"
            cache_dir.mkdir()
            (cache_dir / "p1.txt").write_text(
                "This zinc-air cell was cycled in ambient air at 10 mA cm-2 with 6 M KOH electrolyte. "
                "The zinc-air battery showed stable discharge.",
                encoding="utf-8",
            )
            (cache_dir / "p2.txt").write_text(
                "A catalyst was calcined in air at 800 C for lithium-air batteries.",
                encoding="utf-8",
            )
            cfg = Config(
                query="zinc-air battery",
                topic_terms=["zinc-air", "Zn-air"],
                competing_terms=["lithium-air"],
                subsets=[
                    Subset(name="All", min_topic_hits=0),
                    Subset(name="Primary", min_topic_hits=2, require_full_context=True, exclude_reviews=True),
                ],
                screen_items=[
                    ScreenItem(
                        key="feed_gas",
                        label="Feed gas stated",
                        patterns=["ambient air", "pure O2"],
                        window=120,
                        context_terms=["cell", "cycled"],
                        exclude_terms=["calcined in air"],
                    )
                ],
            )
            sc = Screen(cfg, cache_dir)
            index = {
                "p1.pdf": {"cache": "p1.txt", "title": "Primary zinc-air study"},
                "p2.pdf": {"cache": "p2.txt", "title": "Review of lithium-air catalysts"},
            }
            out_json = Path(tmp) / "screen.json"
            report = sc.run(index, out_json)
            self.assertEqual(report["n_corpus"], 2)
            self.assertEqual(report["subset_sizes"]["Primary"], 1)
            self.assertEqual(report["rates"]["Primary"]["feed_gas"]["count"], 1)

    def test_validate_score_and_verifier(self):
        verdicts = [
            {"file": "a.pdf", "auto": True, "reader": "yes", "note": ""},
            {"file": "b.pdf", "auto": False, "reader": "no", "note": ""},
            {"file": "c.pdf", "auto": False, "reader": "yes", "note": "in table"},
            {"file": "d.pdf", "auto": False, "reader": "not_applicable", "note": "review"},
        ]
        res = validate.score(verdicts, "feed_gas")
        self.assertEqual(res["n_real"], 3)
        self.assertEqual(res["raw_agreement"], 2)
        self.assertIsNotNone(res["kappa"])

        with tempfile.TemporaryDirectory() as tmp:
            v = Verifier(Path(tmp))
            v.validation_done(res)
            v.citations([{"marker": "[Author 2024]", "ok": True, "best": 95, "runner": 50}])
            v.ai_declaration("This manuscript used AI-assisted screening verified by human reading.", ai_used=True)
            ok, report_txt = v.report()
            self.assertTrue(ok, report_txt)


if __name__ == "__main__":
    unittest.main()
