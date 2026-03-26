from __future__ import annotations

from urllib.parse import urlparse

from jobfinding.adapters.base import OpportunityAdapter
from jobfinding.adapters.http import fetch_json, strip_html
from jobfinding.models import RawOpportunity


def _site_from_url(url: str) -> str:
    parsed = urlparse(url)
    if "api.lever.co" in parsed.netloc:
        parts = [part for part in parsed.path.split("/") if part]
        if "postings" in parts:
            index = parts.index("postings")
            if index + 1 < len(parts):
                return parts[index + 1]
    if "jobs.lever.co" in parsed.netloc:
        parts = [part for part in parsed.path.split("/") if part]
        if parts:
            return parts[0]
    return url.strip().strip("/")


class LeverBoardAdapter(OpportunityAdapter):
    def __init__(self, source_name: str, source_url: str) -> None:
        self.source_name = source_name
        self.source_url = source_url
        self.site = _site_from_url(source_url)

    @property
    def api_url(self) -> str:
        return f"https://api.lever.co/v0/postings/{self.site}?mode=json"

    def load(self) -> list[RawOpportunity]:
        payload = fetch_json(self.api_url)
        jobs = payload if isinstance(payload, list) else []
        opportunities = []
        for job in jobs:
            categories = job.get("categories") or {}
            all_lists = job.get("lists", []) or []
            description_parts = [
                job.get("descriptionPlain", ""),
                " ".join(strip_html(item.get("content", "")) for item in all_lists if item.get("content")),
            ]
            opportunities.append(
                RawOpportunity.from_dict(
                    {
                        "source_type": "ats",
                        "source_name": self.source_name,
                        "source_url": job.get("hostedUrl", self.source_url),
                        "source_id": job.get("id", ""),
                        "employer": self.site.replace("-", " ").title(),
                        "title": job.get("text", ""),
                        "description": " ".join(part.strip() for part in description_parts if part.strip()),
                        "location": categories.get("location", ""),
                        "remote_policy": categories.get("commitment", ""),
                        "employment_type": categories.get("commitment", ""),
                        "seniority": categories.get("level", ""),
                        "required_skills": [],
                        "preferred_skills": [],
                        "domains": [categories.get("team", ""), categories.get("department", "")],
                        "work_authorization_required": [],
                        "posted_at": job.get("createdAt", ""),
                    }
                )
            )
        return opportunities
