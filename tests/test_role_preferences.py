import unittest

from jobfinding.models import CandidateProfile, NormalizedOpportunity
from jobfinding.role_preferences import (
    infer_applied_title_preferences,
    parse_application_history_employers,
    location_prefilter,
    parse_application_history_titles,
    title_prefilter,
)


def make_opportunity(title: str) -> NormalizedOpportunity:
    return NormalizedOpportunity(
        opportunity_id=title,
        canonical_url="https://example.org/role",
        source_type="ats",
        source_name="Example",
        source_trust=90,
        employer_name="Example",
        employer_name_normalized="example",
        title=title,
        title_normalized=title.lower(),
        description=title,
        location_raw="Remote",
        location_normalized="remote",
        remote_policy="remote",
        employment_type="full-time",
        seniority="mid",
        required_skills=[],
        preferred_skills=[],
        domains=["ai"],
        work_authorization_required=[],
        posted_at="2026-03-24",
        fingerprint=title.lower().replace(" ", "-"),
        data_quality=90,
    )


class RolePreferencesTests(unittest.TestCase):
    def test_parse_application_history_titles_extracts_titles(self) -> None:
        text = (
            "Adobe\t12/7/2025\t2026 Intern - Content Strategist (R159614)\n"
            "Google\t12/8/2025\tUX Writer and Content Designer, Google Identity Engagement\n"
        )
        titles = parse_application_history_titles(text)
        self.assertEqual(len(titles), 2)
        self.assertIn("2026 Intern - Content Strategist (R159614)", titles)

    def test_infer_applied_title_preferences_learns_content_and_reporting(self) -> None:
        text = (
            "Adobe\t12/7/2025\t2026 Intern - Content Strategist (R159614)\n"
            "Google\t12/8/2025\tUX Writer and Content Designer, Google Identity Engagement\n"
            "Yahoo\t1/23/2026\tTech News Writer, Yahoo Tech\n"
        )
        titles, employers, families, keywords = infer_applied_title_preferences(text)
        self.assertEqual(len(titles), 3)
        self.assertEqual(employers, ["Adobe", "Google", "Yahoo"])
        self.assertIn("content strategist", families)
        self.assertIn("writer", families)
        self.assertIn("content", keywords)

    def test_parse_application_history_employers_extracts_employers(self) -> None:
        text = (
            "Adobe\t12/7/2025\t2026 Intern - Content Strategist (R159614)\n"
            '"Canva"\t12/11/2025\tContent Marketing Manager, B2B (12 Month Contract)\n'
        )
        employers = parse_application_history_employers(text)
        self.assertEqual(employers, ["Adobe", "Canva"])

    def test_title_prefilter_rejects_engineering_role(self) -> None:
        profile = CandidateProfile(
            name="Wen",
            headline="",
            target_titles=["content strategist", "ux writer"],
            applied_titles=["Content Designer, Ads", "Tech Reporter"],
        )
        keep, reason = title_prefilter(profile, make_opportunity("Applied AI Engineer, Enterprise"))
        self.assertFalse(keep)
        self.assertIn("different function family", reason or "")

    def test_title_prefilter_keeps_content_role(self) -> None:
        profile = CandidateProfile(
            name="Wen",
            headline="",
            target_titles=["content strategist", "ux writer"],
            applied_titles=["Content Designer, Ads", "Tech Reporter"],
        )
        keep, reason = title_prefilter(profile, make_opportunity("Technical Content Strategist, Search AI"))
        self.assertTrue(keep)
        self.assertIsNone(reason)

    def test_title_prefilter_keeps_ai_builder_role(self) -> None:
        profile = CandidateProfile(
            name="Wen",
            headline="",
            target_titles=["content strategist", "ai builder"],
            applied_titles=["Content Designer, Ads", "Technical Evangelist"],
        )
        keep, reason = title_prefilter(profile, make_opportunity("GenAI Builder, Enterprise Workflows"))
        self.assertTrue(keep)
        self.assertIsNone(reason)

    def test_location_prefilter_enforces_us_only(self) -> None:
        profile = CandidateProfile(
            name="Wen",
            headline="",
            location_preferences=["United States"],
        )
        keep, reason = location_prefilter(
            profile,
            make_opportunity("Content Strategist"),
        )
        self.assertFalse(keep)
        self.assertIn("United States", reason or "")

    def test_location_prefilter_accepts_us_city(self) -> None:
        profile = CandidateProfile(
            name="Wen",
            headline="",
            location_preferences=["United States"],
        )
        opportunity = make_opportunity("Content Strategist")
        opportunity.location_raw = "San Francisco, CA"
        opportunity.description = "Based in San Francisco, CA."
        keep, reason = location_prefilter(profile, opportunity)
        self.assertTrue(keep)
        self.assertIsNone(reason)

    def test_location_prefilter_rejects_explicit_non_us_location_even_if_description_mentions_us(self) -> None:
        profile = CandidateProfile(
            name="Wen",
            headline="",
            location_preferences=["United States"],
        )
        opportunity = make_opportunity("Operations Associate")
        opportunity.location_raw = "Mexico City, MX"
        opportunity.description = "Support U.S. enterprise customers from Mexico City."
        keep, reason = location_prefilter(profile, opportunity)
        self.assertFalse(keep)
        self.assertIn("United States", reason or "")


if __name__ == "__main__":
    unittest.main()
