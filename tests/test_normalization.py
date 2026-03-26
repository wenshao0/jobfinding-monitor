import unittest

from jobfinding.models import RawOpportunity
from jobfinding.normalization import normalize_location, normalize_opportunity


class NormalizationTests(unittest.TestCase):
    def test_remote_location_normalizes_to_remote(self) -> None:
        self.assertEqual(normalize_location("Remote - United States", "remote"), "remote")

    def test_skill_aliases_are_normalized(self) -> None:
        raw = RawOpportunity.from_dict(
            {
                "source_type": "official",
                "source_name": "Example",
                "source_url": "https://example.org/role",
                "source_id": "1",
                "employer": "Example Org",
                "title": "Analyst",
                "description": "Example role",
                "required_skills": ["Python3", "Structured Query Language"],
                "preferred_skills": ["Writing"],
            }
        )
        normalized = normalize_opportunity(raw)
        self.assertEqual(normalized.required_skills, ["python", "sql"])
        self.assertEqual(normalized.preferred_skills, ["policy writing"])


if __name__ == "__main__":
    unittest.main()

