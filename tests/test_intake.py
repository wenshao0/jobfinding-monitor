import json
import tempfile
import unittest
from unittest.mock import patch

from jobfinding.config import AppPaths
from jobfinding.intake import (
    delete_registered_source,
    list_registered_sources,
    load_profile_submission,
    save_profile_submission,
    save_live_source_submission,
    save_source_submission,
)


class IntakeTests(unittest.TestCase):
    def test_profile_submission_round_trips(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            warnings = save_profile_submission(
                paths,
                {
                    "name": "Vane",
                    "headline": "Policy analyst",
                    "target_titles": "policy analyst\nresearch associate",
                    "target_keywords": "policy\ndata",
                    "skills": "python\nsql",
                    "preferred_domains": "public policy\ncivic tech",
                    "location_preferences": "remote",
                    "work_authorizations": "us",
                    "years_experience": "4",
                    "notes": "Prefers fellowships",
                    "remote_ok": "on",
                    "resume_text": "Built policy tools.",
                    "work_sample_title": "Housing analysis",
                    "work_sample_text": "Analyzed housing inspections.",
                    "daily_update_text": "Looking for remote roles.",
                },
            )

            loaded = load_profile_submission(paths)
            profile_payload = json.loads(paths.profile_path.read_text(encoding="utf-8"))

            self.assertEqual(warnings, [])
            self.assertEqual(loaded["name"], "Vane")
            self.assertTrue(profile_payload["remote_ok"])
            self.assertEqual(len(profile_payload["evidence"]), 3)

    def test_text_file_upload_populates_profile_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            warnings = save_profile_submission(
                paths,
                {
                    "name": "Vane",
                    "headline": "Policy analyst",
                    "skills": "python",
                    "preferred_domains": "public policy",
                    "years_experience": "4",
                },
                files={
                    "resume_file": {
                        "filename": "resume.txt",
                        "content_type": "text/plain",
                        "content": b"Policy analyst with Python and SQL experience.",
                    }
                },
            )
            loaded = load_profile_submission(paths)
            documents_payload = json.loads(paths.documents_path.read_text(encoding="utf-8"))

            self.assertEqual(warnings, [])
            self.assertIn("Python", documents_payload["resume_text"])
            self.assertEqual(loaded["resume_upload_name"], "resume.txt")

    def test_resume_upload_infers_profile_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_profile_submission(
                paths,
                {"intake_mode": "upload_resume"},
                files={
                    "resume_file": {
                        "filename": "resume.txt",
                        "content_type": "text/plain",
                        "content": (
                            b"Experience\n"
                            b"Policy Reporter - Housing and Governance 2024-2025\n"
                            b"Tech Reporter - AI and Semiconductors 2021-Present\n"
                            b"Skills: Python, SQL, Excel, cross-source verification\n"
                        ),
                    }
                },
            )
            loaded = load_profile_submission(paths)

            self.assertIn("python", loaded["skills"].lower())
            self.assertIn("public policy", loaded["preferred_domains"].lower())
            self.assertIn("policy analyst", loaded["target_titles"].lower())
            self.assertGreaterEqual(float(loaded["years_experience"]), 4.0)

    def test_application_history_infers_applied_titles_and_keywords(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_profile_submission(
                paths,
                {
                    "intake_mode": "edit_profile",
                    "application_history_text": (
                        "Adobe\t12/7/2025\t2026 Intern - Content Strategist (R159614)\n"
                        "Google\t12/8/2025\tUX Writer and Content Designer, Google Identity Engagement\n"
                    ),
                },
            )
            loaded = load_profile_submission(paths)
            profile_payload = json.loads(paths.profile_path.read_text(encoding="utf-8"))

            self.assertIn("content strategist", loaded["target_titles"].lower())
            self.assertIn("content", loaded["target_keywords"].lower())
            self.assertGreaterEqual(len(profile_payload["applied_titles"]), 2)
            self.assertEqual(profile_payload["applied_employers"], ["Adobe", "Google"])

    def test_pdf_upload_without_parser_returns_warning_and_stores_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            with patch(
                "jobfinding.intake._extract_pdf_text",
                return_value=("", "PDF upload saved, but text extraction requires installing `pypdf`."),
            ):
                warnings = save_profile_submission(
                    paths,
                    {
                        "name": "Vane",
                        "headline": "Policy analyst",
                        "years_experience": "4",
                    },
                    files={
                        "resume_file": {
                            "filename": "resume.pdf",
                            "content_type": "application/pdf",
                            "content": b"%PDF-1.4 fake pdf bytes",
                        }
                    },
                )
            documents_payload = json.loads(paths.documents_path.read_text(encoding="utf-8"))

            self.assertEqual(len(warnings), 1)
            self.assertEqual(documents_payload["uploads"]["resume_file"]["filename"], "resume.pdf")
            self.assertTrue(paths.uploads_dir.exists())
            self.assertEqual(len(list(paths.uploads_dir.iterdir())), 1)

    def test_resume_upload_preserves_existing_profile_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_profile_submission(
                paths,
                {
                    "intake_mode": "edit_profile",
                    "name": "Vane",
                    "headline": "Policy analyst",
                    "target_titles": "policy analyst",
                    "skills": "python\nsql",
                    "preferred_domains": "public policy",
                    "years_experience": "4",
                    "remote_ok_present": "1",
                    "remote_ok": "on",
                },
            )
            save_profile_submission(
                paths,
                {"intake_mode": "upload_resume"},
                files={
                    "resume_file": {
                        "filename": "resume.txt",
                        "content_type": "text/plain",
                        "content": b"Updated resume text",
                    }
                },
            )
            loaded = load_profile_submission(paths)
            self.assertEqual(loaded["name"], "Vane")
            self.assertEqual(loaded["headline"], "Policy analyst")
            self.assertIn("policy analyst", loaded["target_titles"])
            self.assertEqual(loaded["resume_upload_name"], "resume.txt")

    def test_quick_update_appends_history(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_profile_submission(
                paths,
                {
                    "intake_mode": "quick_update",
                    "daily_update_text": "Completed a new housing memo.",
                },
            )
            save_profile_submission(
                paths,
                {
                    "intake_mode": "quick_update",
                    "daily_update_text": "Now targeting fellowships with stronger writing components.",
                },
            )
            loaded = load_profile_submission(paths)
            self.assertEqual(len(loaded["daily_updates_history"]), 2)
            self.assertIn("Now targeting fellowships", loaded["daily_update_text"])

    def test_source_registration_writes_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_source_submission(
                paths,
                "Official Export",
                "official-json",
                '[{"source_type":"official","source_name":"Example","source_url":"https://example.org/1","source_id":"1","employer":"Example","title":"Policy Analyst","description":"Role"}]',
            )
            sources = list_registered_sources(paths)
            self.assertEqual(len(sources), 1)
            self.assertEqual(sources[0]["source_name"], "Official Export")
            self.assertEqual(sources[0]["record_count"], 1)

    def test_live_source_rejects_placeholder_url(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            with self.assertRaises(ValueError):
                save_live_source_submission(
                    paths,
                    "Meta",
                    "greenhouse-board",
                    "https://boards.greenhouse.io/<Meta>",
                )

    def test_invalid_saved_live_source_is_listed_but_marked_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            paths.ensure()
            broken_path = paths.sources_dir / "broken.source.json"
            broken_path.write_text(
                json.dumps(
                    {
                        "source_name": "Broken",
                        "source_kind": "greenhouse-board",
                        "source_mode": "live",
                        "source_url": "https://boards.greenhouse.io/<Broken>",
                        "record_count": 0,
                    }
                ),
                encoding="utf-8",
            )
            sources = list_registered_sources(paths)
            self.assertEqual(len(sources), 1)
            self.assertFalse(sources[0]["source_valid"])
            self.assertIn("Replace placeholder text", sources[0]["source_error"])

    def test_delete_registered_source_removes_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_source_submission(
                paths,
                "Official Export",
                "official-json",
                '[{"source_type":"official","source_name":"Example","source_url":"https://example.org/1","source_id":"1","employer":"Example","title":"Policy Analyst","description":"Role"}]',
            )
            delete_registered_source(paths, "official-export")
            self.assertEqual(list_registered_sources(paths), [])


if __name__ == "__main__":
    unittest.main()
