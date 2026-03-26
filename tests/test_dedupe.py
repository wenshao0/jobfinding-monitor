import unittest

from jobfinding.dedupe import merge_duplicates
from jobfinding.models import NormalizedOpportunity


def make_opportunity(
    opportunity_id: str,
    source_type: str,
    source_trust: int,
    url: str,
    description: str,
) -> NormalizedOpportunity:
    return NormalizedOpportunity(
        opportunity_id=opportunity_id,
        canonical_url=url,
        source_type=source_type,
        source_name="Example",
        source_trust=source_trust,
        employer_name="Civic Futures",
        employer_name_normalized="civic futures",
        title="Policy Analyst",
        title_normalized="policy analyst",
        description=description,
        location_raw="Remote",
        location_normalized="remote",
        remote_policy="remote",
        employment_type="full-time",
        seniority="mid",
        required_skills=["research"],
        preferred_skills=["python"],
        domains=["public policy"],
        work_authorization_required=["us"],
        posted_at="2026-03-10",
        fingerprint="same-fp",
        data_quality=90,
        source_ids=[opportunity_id],
        seen_urls=[url],
    )


class DedupeTests(unittest.TestCase):
    def test_prefers_higher_trust_record(self) -> None:
        official = make_opportunity(
            "official-1",
            "official",
            95,
            "https://jobs.example.org/policy-analyst",
            "Detailed official description",
        )
        ats = make_opportunity(
            "ats-1",
            "ats",
            90,
            "https://boards.example.org/policy-analyst",
            "Detailed official description",
        )
        merged = merge_duplicates([ats, official])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].source_type, "official")
        self.assertIn("official-1", merged[0].source_ids)
        self.assertIn("ats-1", merged[0].source_ids)


if __name__ == "__main__":
    unittest.main()

