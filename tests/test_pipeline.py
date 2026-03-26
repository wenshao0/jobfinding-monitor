import os
import tempfile
import unittest

from jobfinding.pipeline import run_pipeline


ROOT = os.path.dirname(os.path.dirname(__file__))


class PipelineTests(unittest.TestCase):
    def test_pipeline_ranks_best_fit_first(self) -> None:
        profile = os.path.join(ROOT, "examples", "profile.example.json")
        opportunities = os.path.join(ROOT, "examples", "opportunities.example.json")
        ranked = run_pipeline(profile, [opportunities])
        self.assertGreaterEqual(len(ranked), 2)
        self.assertEqual(ranked[0].opportunity.employer_name, "Civic Futures")
        self.assertEqual(ranked[0].recommendation, "save")
        self.assertGreaterEqual(ranked[0].match_percent, 75)
        self.assertEqual(ranked[-1].recommendation, "save")


if __name__ == "__main__":
    unittest.main()
