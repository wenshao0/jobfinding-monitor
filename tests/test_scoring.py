import unittest

from jobfinding.models import CandidateProfile, EvidenceItem, NormalizedOpportunity
from jobfinding.scoring import rank_opportunity


def make_opportunity(**overrides) -> NormalizedOpportunity:
    base = {
        "opportunity_id": "base",
        "canonical_url": "https://example.org/role",
        "source_type": "official",
        "source_name": "Example",
        "source_trust": 95,
        "employer_name": "Example Org",
        "employer_name_normalized": "example org",
        "title": "Policy Analyst",
        "title_normalized": "policy analyst",
        "description": "Policy research and writing with data analysis.",
        "location_raw": "Remote",
        "location_normalized": "remote",
        "remote_policy": "remote",
        "employment_type": "full-time",
        "seniority": "mid",
        "required_skills": ["research", "policy writing"],
        "preferred_skills": ["python"],
        "domains": ["public policy"],
        "work_authorization_required": ["us"],
        "posted_at": "2026-03-10",
        "fingerprint": "fp1",
        "data_quality": 100,
        "source_ids": ["1"],
        "seen_urls": ["https://example.org/role"],
    }
    base.update(overrides)
    return NormalizedOpportunity(**base)


class ScoringTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = CandidateProfile(
            name="Candidate",
            headline="Policy builder",
            target_titles=["policy analyst", "fellow"],
            target_keywords=["policy", "research", "data"],
            skills=["python", "research", "policy writing", "data analysis"],
            preferred_domains=["public policy", "civic tech", "democracy"],
            location_preferences=["remote", "new york, ny"],
            remote_ok=True,
            work_authorizations=["us"],
            years_experience=4,
            evidence=[
                EvidenceItem(
                    id="e1",
                    kind="project",
                    title="Civic dashboard",
                    summary="Example",
                    skills=["python", "research"],
                    domains=["civic tech"],
                    impact_tags=["delivery", "data analysis"],
                )
            ],
        )

    def test_strong_match_scores_above_85(self) -> None:
        opportunity = make_opportunity(
            required_skills=["research", "policy writing", "python"],
            preferred_skills=["data analysis"],
            domains=["public policy", "civic tech"],
            description="Policy analyst role focused on public policy research, data analysis, and writing.",
        )
        ranked = rank_opportunity(self.profile, opportunity)
        self.assertGreater(ranked.match_percent, 85)
        self.assertGreaterEqual(ranked.confidence_percent, 80)
        self.assertEqual(ranked.recommendation, "apply")

    def test_medium_match_falls_between_60_and_75(self) -> None:
        opportunity = make_opportunity(
            opportunity_id="medium",
            title="Research Fellowship",
            title_normalized="research fellowship",
            description="Applied research fellowship with writing and field work.",
            seniority="entry",
            required_skills=["research", "policy writing"],
            preferred_skills=["data analysis"],
            domains=["democracy"],
            remote_policy="hybrid",
            location_raw="New York, NY",
            location_normalized="new york, ny",
        )
        ranked = rank_opportunity(self.profile, opportunity)
        self.assertGreaterEqual(ranked.match_percent, 60)
        self.assertLessEqual(ranked.match_percent, 75)
        self.assertEqual(ranked.recommendation, "save")

    def test_weak_match_falls_below_50(self) -> None:
        opportunity = make_opportunity(
            opportunity_id="weak",
            title="Operations Coordinator",
            title_normalized="operations coordinator",
            description="Coordinate facilities operations and vendor workflows.",
            required_skills=["budgeting", "vendor management"],
            preferred_skills=["excel"],
            domains=["logistics"],
        )
        ranked = rank_opportunity(self.profile, opportunity)
        self.assertLess(ranked.match_percent, 50)
        self.assertEqual(ranked.recommendation, "skip")

    def test_work_authorization_cap_applies(self) -> None:
        opportunity = make_opportunity(
            opportunity_id="work-auth-cap",
            canonical_url="https://example.org/intl-role",
            work_authorization_required=["canada"],
        )
        ranked = rank_opportunity(self.profile, opportunity)
        self.assertLessEqual(ranked.match_percent, 40)
        self.assertIn("Work authorization requirement does not match profile.", ranked.hard_blockers)
        self.assertEqual(ranked.recommendation, "skip")

    def test_required_years_gap_cap_applies(self) -> None:
        opportunity = make_opportunity(
            opportunity_id="years-gap-cap",
            title="Senior Policy Lead",
            title_normalized="senior policy lead",
            seniority="staff",
        )
        ranked = rank_opportunity(self.profile, opportunity)
        self.assertLessEqual(ranked.match_percent, 60)
        self.assertIn(
            "Required years appear materially above the candidate profile.",
            ranked.hard_blockers,
        )

    def test_required_domain_missing_cap_applies(self) -> None:
        opportunity = make_opportunity(
            opportunity_id="domain-gap-cap",
            domains=["robotics"],
            required_skills=["research"],
        )
        ranked = rank_opportunity(self.profile, opportunity)
        self.assertLessEqual(ranked.match_percent, 65)
        self.assertIn(
            "Required domain context is missing from the profile.",
            ranked.hard_blockers,
        )

    def test_weak_evidence_reduces_confidence(self) -> None:
        profile_without_evidence = CandidateProfile(
            name=self.profile.name,
            headline=self.profile.headline,
            target_titles=self.profile.target_titles,
            target_keywords=self.profile.target_keywords,
            skills=self.profile.skills,
            preferred_domains=self.profile.preferred_domains,
            location_preferences=self.profile.location_preferences,
            remote_ok=self.profile.remote_ok,
            work_authorizations=self.profile.work_authorizations,
            years_experience=self.profile.years_experience,
            notes=self.profile.notes,
            evidence=[],
        )
        opportunity = make_opportunity(opportunity_id="weak-evidence")
        strong_evidence_ranked = rank_opportunity(self.profile, opportunity)
        weak_evidence_ranked = rank_opportunity(profile_without_evidence, opportunity)
        self.assertLess(
            weak_evidence_ranked.confidence_percent,
            strong_evidence_ranked.confidence_percent,
        )


if __name__ == "__main__":
    unittest.main()
