from __future__ import annotations

from urllib.parse import urlparse

from jobfinding.adapters.base import OpportunityAdapter
from jobfinding.adapters.http import fetch_json, strip_html
from jobfinding.models import RawOpportunity


def _board_token_from_url(url: str) -> str:
    parsed = urlparse(url)
    if "boards-api.greenhouse.io" in parsed.netloc:
        parts = [part for part in parsed.path.split("/") if part]
        if "boards" in parts:
            index = parts.index("boards")
            if index + 1 < len(parts):
                return parts[index + 1]
    if "greenhouse.io" in parsed.netloc:
        parts = [part for part in parsed.path.split("/") if part]
        if parts:
            return parts[0]
    return url.strip().strip("/")


class GreenhouseBoardAdapter(OpportunityAdapter):
    def __init__(self, source_name: str, source_url: str) -> None:
        self.source_name = source_name
        self.source_url = source_url
        self.board_token = _board_token_from_url(source_url)

    @property
    def api_url(self) -> str:
        return f"https://boards-api.greenhouse.io/v1/boards/{self.board_token}/jobs?content=true"

    def load(self) -> list[RawOpportunity]:
        payload = fetch_json(self.api_url)
        jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
        opportunities = []
        for job in jobs:
            metadata_entries = job.get("metadata") or []
            metadata = {
                item.get("name", "").lower(): item.get("value")
                for item in metadata_entries
                if isinstance(item, dict)
            }
            opportunities.append(
                RawOpportunity.from_dict(
                    {
                        "source_type": "ats",
                        "source_name": self.source_name,
                        "source_url": job.get("absolute_url", self.source_url),
                        "source_id": str(job.get("id", "")),
                        "employer": job.get("company_name") or self.board_token.replace("-", " ").title(),
                        "title": job.get("title", ""),
                        "description": strip_html(job.get("content", "")),
                        "location": job.get("location", {}).get("name", ""),
                        "remote_policy": metadata.get("remote", ""),
                        "employment_type": metadata.get("employment type", ""),
                        "seniority": metadata.get("seniority", ""),
                        "required_skills": [],
                        "preferred_skills": [],
                        "domains": [
                            department.get("name", "")
                            for department in (job.get("departments") or [])
                            if isinstance(department, dict) and department.get("name")
                        ],
                        "work_authorization_required": [],
                        "posted_at": job.get("updated_at", ""),
                    }
                )
            )
        return opportunities
