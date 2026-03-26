import tempfile
import unittest
from unittest.mock import patch

from jobfinding.adapters.ashby import AshbyBoardAdapter
from jobfinding.adapters.greenhouse import GreenhouseBoardAdapter
from jobfinding.adapters.lever import LeverBoardAdapter
from jobfinding.adapters.official_page import OfficialCareersPageAdapter
from jobfinding.adapters.phenom import PhenomSearchAdapter
from jobfinding.adapters.workday import WorkdayBoardAdapter
from jobfinding.config import AppPaths
from jobfinding.models import CandidateProfile
from jobfinding.intake import list_registered_sources, save_live_source_submission
from jobfinding.pipeline import load_opportunities_from_sources
from jobfinding.role_preferences import parse_application_history_employers
from jobfinding.source_catalog import recommend_source_configs
from jobfinding.starter_sources import seed_starter_sources


class LiveAdapterTests(unittest.TestCase):
    def test_greenhouse_adapter_parses_jobs(self) -> None:
        payload = {
            "jobs": [
                {
                    "id": 101,
                    "title": "Policy Analyst",
                    "absolute_url": "https://boards.greenhouse.io/example/jobs/101",
                    "content": "<p>Research and policy writing</p>",
                    "location": {"name": "Remote"},
                    "departments": [{"name": "Policy"}],
                    "updated_at": "2026-03-20T12:00:00Z",
                }
            ]
        }
        with patch("jobfinding.adapters.greenhouse.fetch_json", return_value=payload):
            jobs = GreenhouseBoardAdapter(
                "Example Greenhouse",
                "https://boards.greenhouse.io/example",
            ).load()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "Policy Analyst")
        self.assertIn("Research and policy writing", jobs[0].description)

    def test_lever_adapter_parses_jobs(self) -> None:
        payload = [
            {
                "id": "abc",
                "text": "Research Associate",
                "hostedUrl": "https://jobs.lever.co/example/abc",
                "descriptionPlain": "Run research projects.",
                "categories": {
                    "location": "Remote",
                    "team": "Research",
                    "commitment": "Full-time",
                    "level": "Mid",
                },
                "lists": [{"content": "<p>Policy analysis</p>"}],
                "createdAt": "2026-03-20T10:00:00Z",
            }
        ]
        with patch("jobfinding.adapters.lever.fetch_json", return_value=payload):
            jobs = LeverBoardAdapter(
                "Example Lever",
                "https://jobs.lever.co/example",
            ).load()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "Research Associate")
        self.assertIn("Policy analysis", jobs[0].description)

    def test_ashby_adapter_discovers_detail_pages(self) -> None:
        board_html = """
        <script>
          window.data = {
            "jobPostings":[
              {
                "id":"role-1",
                "title":"Content Designer",
                "teamName":"Design",
                "departmentName":"Product",
                "locationName":"San Francisco",
                "workplaceType":"Hybrid",
                "employmentType":"FullTime",
                "publishedDate":"2026-03-24",
                "isListed":true
              },
              {
                "id":"role-2",
                "title":"AI Builder",
                "teamName":"Applied AI",
                "departmentName":"Product",
                "locationName":"San Francisco",
                "workplaceType":"Hybrid",
                "employmentType":"FullTime",
                "publishedDate":"2026-03-24",
                "secondaryLocations":[{"locationName":"Remote - US"}],
                "compensationTierSummary":"$200K - $300K",
                "isListed":true
              }
            ]
          };
        </script>
        """
        with patch(
            "jobfinding.adapters.ashby.fetch_text",
            return_value=board_html,
        ):
            jobs = AshbyBoardAdapter("OpenAI", "https://jobs.ashbyhq.com/openai").load()
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0].source_type, "ats")
        self.assertEqual(jobs[0].employer, "OpenAI")
        self.assertIn("Applied AI", jobs[1].description)
        self.assertEqual(jobs[1].source_url, "https://jobs.ashbyhq.com/openai/role-2")

    def test_official_page_adapter_parses_listing_or_detail_pages(self) -> None:
        listing_html = """
        <html><body>
          <a href="/careers/job-1">Content Strategist</a>
        </body></html>
        """
        detail_html = """
        <html><head>
          <script type="application/ld+json">
            {
              "@context": "https://schema.org",
              "@type": "JobPosting",
              "title": "Content Strategist",
              "description": "<p>Own product messaging.</p>",
              "datePosted": "2026-03-24",
              "employmentType": ["Full-time"],
              "url": "https://example.com/careers/job-1",
              "hiringOrganization": {"name": "Example Inc"},
              "jobLocation": {"address": {"addressLocality": "New York", "addressRegion": "NY", "addressCountry": "US"}}
            }
          </script>
        </head></html>
        """
        with patch(
            "jobfinding.adapters.official_page.fetch_text",
            side_effect=[listing_html, detail_html],
        ):
            jobs = OfficialCareersPageAdapter(
                "Example Careers",
                "https://example.com/careers",
            ).load()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].source_type, "official")
        self.assertEqual(jobs[0].title, "Content Strategist")
        self.assertEqual(jobs[0].location, "New York, NY, US")

    def test_workday_adapter_parses_job_postings(self) -> None:
        bootstrap_html = """
        <script type="text/javascript">
        window.workday = window.workday || {
            tenant: "example",
            siteId: "ExampleCareers",
            locale: "en-US",
            isExternal: true,
            appName: "cxs"
        };
        </script>
        """
        payload = {
            "total": 1,
            "jobPostings": [
                {
                    "title": "Policy Communications Manager",
                    "externalPath": "/job/New-York/Policy-Communications-Manager_JR-101",
                    "locationsText": "New York, NY, United States of America",
                    "postedOn": "2026-03-24",
                    "bulletFields": ["JR-101", "United States of America", "Example Inc"],
                }
            ],
        }
        with patch(
            "jobfinding.adapters.workday.fetch_text",
            return_value=bootstrap_html,
        ), patch(
            "jobfinding.adapters.workday.post_json",
            return_value=payload,
        ):
            jobs = WorkdayBoardAdapter(
                "Example Workday",
                "https://example.wd5.myworkdayjobs.com/ExampleCareers",
            ).load()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "Policy Communications Manager")
        self.assertIn("/job/New-York/", jobs[0].source_url)
        self.assertEqual(jobs[0].source_type, "ats")

    def test_phenom_adapter_parses_embedded_search_results(self) -> None:
        html = """
        <script>
          var phApp = phApp || {};
          phApp.ddo = {
            "eagerLoadRefineSearch":{
              "status":200,
              "hits":1,
              "totalHits":1,
              "data":{
                "jobs":[
                  {
                    "title":"UX Content Strategist",
                    "reqId":"R159614",
                    "descriptionTeaser":"Own UX content systems.",
                    "type":"Full time",
                    "experienceLevel":"Experienced",
                    "multi_category":["Design","Marketing"],
                    "multi_location":["San Francisco, California, United States of America"],
                    "applyUrl":"https://careers.example.com/job/R159614/apply"
                  }
                ]
              }
            }
          };
        </script>
        """
        with patch("jobfinding.adapters.phenom.fetch_text", return_value=html):
            jobs = PhenomSearchAdapter(
                "Adobe",
                "https://careers.adobe.com/us/en/search-results",
            ).load()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "UX Content Strategist")
        self.assertEqual(jobs[0].source_url, "https://careers.example.com/job/R159614/apply")
        self.assertEqual(jobs[0].source_type, "official")

    def test_live_source_registration_and_pipeline_loading(self) -> None:
        payload = {
            "jobs": [
                {
                    "id": 201,
                    "title": "Policy Analyst",
                    "absolute_url": "https://boards.greenhouse.io/example/jobs/201",
                    "content": "<p>Public policy role.</p>",
                    "location": {"name": "Remote"},
                    "departments": [{"name": "Policy"}],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            save_live_source_submission(
                paths,
                "Example Greenhouse",
                "greenhouse-board",
                "https://boards.greenhouse.io/example",
            )
            sources = list_registered_sources(paths)
            self.assertEqual(len(sources), 1)
            self.assertEqual(sources[0]["source_mode"], "live")

            with patch("jobfinding.adapters.greenhouse.fetch_json", return_value=payload):
                opportunities = load_opportunities_from_sources(
                    [
                        {
                            "source_name": "Example Greenhouse",
                            "source_kind": "greenhouse-board",
                            "source_mode": "live",
                            "source_url": "https://boards.greenhouse.io/example",
                        }
                    ]
                )
            self.assertEqual(len(opportunities), 1)
            self.assertEqual(opportunities[0].employer, "Example")

    def test_starter_sources_seed_live_configs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = AppPaths.from_root(temp_dir)
            added = seed_starter_sources(paths)
            sources = list_registered_sources(paths)
            self.assertGreaterEqual(added, 1)
            self.assertGreaterEqual(len(sources), 1)
            self.assertTrue(all(source["source_mode"] == "live" for source in sources))

    def test_application_history_parses_employers(self) -> None:
        employers = parse_application_history_employers(
            "Adobe\t12/7/2025\t2026 Intern - Content Strategist\nGoogle\t12/8/2025\tUX Writer and Content Designer"
        )
        self.assertEqual(employers, ["Adobe", "Google"])

    def test_recommend_source_configs_uses_profile_terms_and_employers(self) -> None:
        profile = CandidateProfile(
            name="Wen",
            headline="Policy and research communicator",
            target_titles=["policy analyst", "research communications"],
            applied_employers=["Adobe", "OpenAI", "Google"],
            target_keywords=["policy", "research", "communications"],
            skills=["research", "writing", "python"],
            preferred_domains=["public policy", "ai research"],
        )
        sources = recommend_source_configs(profile, limit=4)
        self.assertEqual(len(sources), 4)
        source_names = {source["source_name"] for source in sources}
        self.assertIn("Adobe", source_names)
        self.assertIn("Google", source_names)
        self.assertIn("OpenAI", source_names)

    def test_pipeline_loads_new_source_kinds(self) -> None:
        official_listing = '<html><body><a href="/careers/job-1">Writer</a></body></html>'
        official_detail = """
        <script type="application/ld+json">
          {"@context":"https://schema.org","@type":"JobPosting","title":"Writer","description":"<p>Write docs.</p>","url":"https://example.com/careers/job-1","hiringOrganization":{"name":"Example"}}
        </script>
        """
        ashby_listing = '<html><body><a href="/openai/role-1">AI Builder</a></body></html>'
        ashby_listing = '{"jobPostings":[{"id":"role-1","title":"AI Builder","teamName":"Applied AI","departmentName":"Product","locationName":"San Francisco","workplaceType":"Hybrid","employmentType":"FullTime","publishedDate":"2026-03-24","isListed":true}]}'
        workday_bootstrap = '<script>window.workday = window.workday || {tenant: "example", siteId: "ExampleCareers", locale: "en-US"};</script>'
        workday_payload = {
            "total": 1,
            "jobPostings": [
                {
                    "title": "Writer",
                    "externalPath": "/job/New-York/Writer_JR-1",
                    "locationsText": "New York, NY, United States of America",
                    "postedOn": "2026-03-24",
                    "bulletFields": ["JR-1"],
                }
            ],
        }
        with patch(
            "jobfinding.adapters.official_page.fetch_text",
            side_effect=[official_listing, official_detail],
        ), patch(
            "jobfinding.adapters.ashby.fetch_text",
            return_value=ashby_listing,
        ), patch(
            "jobfinding.adapters.workday.fetch_text",
            return_value=workday_bootstrap,
        ), patch(
            "jobfinding.adapters.workday.post_json",
            return_value=workday_payload,
        ), patch(
            "jobfinding.adapters.phenom.fetch_text",
            return_value='{"eagerLoadRefineSearch":{"status":200,"hits":1,"totalHits":1,"data":{"jobs":[{"title":"UX Content Strategist","reqId":"R159614","descriptionTeaser":"Own UX content systems.","type":"Full time","experienceLevel":"Experienced","multi_category":["Design"],"multi_location":["San Francisco, California, United States of America"],"applyUrl":"https://careers.example.com/job/R159614/apply"}]}}}',
        ):
            jobs = load_opportunities_from_sources(
                [
                    {
                        "source_name": "Example Careers",
                        "source_kind": "official-page",
                        "source_mode": "live",
                        "source_url": "https://example.com/careers",
                    },
                    {
                        "source_name": "Adobe",
                        "source_kind": "phenom-page",
                        "source_mode": "live",
                        "source_url": "https://careers.adobe.com/us/en/search-results",
                    },
                    {
                        "source_name": "OpenAI",
                        "source_kind": "ashby-board",
                        "source_mode": "live",
                        "source_url": "https://jobs.ashbyhq.com/openai",
                    },
                    {
                        "source_name": "Example Workday",
                        "source_kind": "workday-board",
                        "source_mode": "live",
                        "source_url": "https://example.wd5.myworkdayjobs.com/ExampleCareers",
                    },
                ]
            )
        self.assertEqual(len(jobs), 4)
        self.assertEqual({job.source_type for job in jobs}, {"official", "ats"})


if __name__ == "__main__":
    unittest.main()
