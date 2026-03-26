import tempfile
import unittest
from unittest.mock import patch

from jobfinding.config import AppPaths
from jobfinding.intake import save_live_source_submission, save_profile_submission, save_source_submission
from jobfinding.models import RawOpportunity
from jobfinding.monitoring import MonitoringService


class MonitoringTests(unittest.TestCase):
    def test_monitor_run_persists_results_and_suggestions(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_profile_submission(
                paths,
                {
                    "name": "Candidate",
                    "headline": "Policy builder",
                    "target_titles": "policy analyst\nfellow",
                    "target_keywords": "policy\nresearch\ndata",
                    "skills": "python\nresearch\npolicy writing\ndata analysis",
                    "preferred_domains": "public policy\ncivic tech\ndemocracy",
                    "location_preferences": "remote\nnew york, ny",
                    "work_authorizations": "us",
                    "years_experience": "4",
                    "notes": "Interested in strong writing roles",
                    "remote_ok": "on",
                    "resume_text": "Research and policy writing with data analysis.",
                    "work_sample_title": "Housing analysis",
                    "work_sample_text": "Built a civic analysis workflow with Python and SQL.",
                    "daily_update_text": "Still prioritizing fellowships and civic tech roles.",
                },
            )
            save_source_submission(
                paths,
                "Example Export",
                "official-json",
                """
                [
                  {
                    "source_type": "official",
                    "source_name": "Example",
                    "source_url": "https://example.org/policy",
                    "source_id": "policy-1",
                    "employer": "Example Org",
                    "title": "Policy Analyst",
                    "description": "Policy research, writing, stakeholder engagement, and data analysis.",
                    "location": "Remote",
                    "remote_policy": "remote",
                    "employment_type": "full-time",
                    "seniority": "mid",
                    "required_skills": ["research", "policy writing", "data analysis"],
                    "preferred_skills": ["python"],
                    "domains": ["public policy", "civic tech"],
                    "work_authorization_required": ["us"],
                    "posted_at": "2026-03-20"
                  }
                ]
                """,
            )

            service = MonitoringService(paths, interval_seconds=60)
            run_id = service.run_now()
            dashboard = service.dashboard_context()

            self.assertIsInstance(run_id, int)
            self.assertTrue(paths.latest_results_path.exists())
            self.assertEqual(dashboard["latest_run"]["run_id"], run_id)
            self.assertGreaterEqual(len(dashboard["results"]), 1)
            self.assertGreaterEqual(dashboard["result_counts"]["high_match"], 1)
            self.assertGreaterEqual(len(dashboard["resume_suggestions"]), 1)
            self.assertIsNotNone(service.status()["next_run_at"])

    def test_safe_run_reports_missing_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            service = MonitoringService(paths, interval_seconds=60)
            run_id, error = service.safe_run_now()
            self.assertIsNone(run_id)
            self.assertIn("Save a profile", error)

    def test_run_now_uses_auto_sources_without_manual_source_setup(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_profile_submission(
                paths,
                {
                    "resume_text": "Policy analyst with research and writing experience.",
                    "target_titles": "policy analyst",
                    "target_keywords": "policy\nresearch",
                    "skills": "research\npolicy writing",
                    "preferred_domains": "public policy",
                    "work_authorizations": "us",
                    "years_experience": "4",
                },
            )
            service = MonitoringService(paths, interval_seconds=60)
            with patch(
                "jobfinding.monitoring.recommend_source_configs",
                return_value=[
                    {
                        "source_name": "Auto Example",
                        "source_kind": "greenhouse-board",
                        "source_mode": "live",
                        "source_url": "https://boards.greenhouse.io/example",
                    }
                ],
            ), patch(
                "jobfinding.pipeline._load_source_opportunities",
                return_value=[
                    RawOpportunity.from_dict(
                        {
                            "source_type": "official",
                            "source_name": "Auto Example",
                            "source_url": "https://example.org/policy",
                            "source_id": "policy-1",
                            "employer": "Example Org",
                            "title": "Policy Analyst",
                            "description": "Policy research and analysis.",
                            "location": "Remote",
                            "remote_policy": "remote",
                            "employment_type": "full-time",
                            "seniority": "mid",
                            "required_skills": ["research"],
                            "preferred_skills": ["policy writing"],
                            "domains": ["public policy"],
                            "work_authorization_required": ["us"],
                            "posted_at": "2026-03-20",
                        }
                    )
                ],
            ):
                run_id = service.run_now()

            self.assertIsInstance(run_id, int)
            self.assertEqual(service.status()["last_result_count"], 1)

    def test_run_now_skips_invalid_or_failing_live_sources_when_others_work(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_profile_submission(
                paths,
                {
                    "resume_text": "Policy analyst with Python and research experience.",
                    "skills": "python\nresearch",
                    "preferred_domains": "public policy",
                    "target_titles": "policy analyst",
                    "work_authorizations": "us",
                    "years_experience": "4",
                },
            )
            save_source_submission(
                paths,
                "Example Export",
                "official-json",
                """
                [
                  {
                    "source_type": "official",
                    "source_name": "Example",
                    "source_url": "https://example.org/policy",
                    "source_id": "policy-1",
                    "employer": "Example Org",
                    "title": "Policy Analyst",
                    "description": "Policy research and analysis.",
                    "location": "Remote",
                    "remote_policy": "remote",
                    "employment_type": "full-time",
                    "seniority": "mid",
                    "required_skills": ["research"],
                    "preferred_skills": ["python"],
                    "domains": ["public policy"],
                    "work_authorization_required": ["us"],
                    "posted_at": "2026-03-20"
                  }
                ]
                """,
            )
            (paths.sources_dir / "broken.source.json").write_text(
                '{"source_name":"Broken","source_kind":"greenhouse-board","source_mode":"live","source_url":"https://boards.greenhouse.io/<Broken>","record_count":0}',
                encoding="utf-8",
            )
            save_live_source_submission(
                paths,
                "Working Lever",
                "lever-postings",
                "https://jobs.lever.co/example",
            )
            service = MonitoringService(paths, interval_seconds=60)
            with patch(
                "jobfinding.pipeline._load_source_opportunities",
                side_effect=[
                    [
                        RawOpportunity.from_dict(
                            {
                                "source_type": "official",
                                "source_name": "Example",
                                "source_url": "https://example.org/policy",
                                "source_id": "policy-1",
                                "employer": "Example Org",
                                "title": "Policy Analyst",
                                "description": "Policy research and analysis.",
                                "location": "Remote",
                                "remote_policy": "remote",
                                "employment_type": "full-time",
                                "seniority": "mid",
                                "required_skills": ["research"],
                                "preferred_skills": ["python"],
                                "domains": ["public policy"],
                                "work_authorization_required": ["us"],
                                "posted_at": "2026-03-20",
                            }
                        )
                    ],
                    RuntimeError("HTTP Error 400: Bad Request"),
                ],
            ):
                run_id = service.run_now()

            self.assertIsInstance(run_id, int)
            self.assertIn("Some sources were skipped", service.status()["last_error"])


if __name__ == "__main__":
    unittest.main()
