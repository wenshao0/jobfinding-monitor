from __future__ import annotations

import json
from urllib.parse import urlparse

from jobfinding.adapters.base import OpportunityAdapter
from jobfinding.adapters.http import fetch_text
from jobfinding.models import RawOpportunity


def _board_slug_from_url(url: str) -> str:
    parsed = urlparse(url)
    if "jobs.ashbyhq.com" in parsed.netloc:
        parts = [part for part in parsed.path.split("/") if part]
        if parts:
            return parts[0]
    return url.strip().strip("/").split("/")[-1]


def _extract_json_array(text: str, key: str) -> list[dict]:
    marker = f'"{key}":['
    start = text.find(marker)
    if start < 0:
        return []
    decoder = json.JSONDecoder()
    try:
        array, _ = decoder.raw_decode(text[start + len(f'"{key}":') :])
    except json.JSONDecodeError:
        return []
    if not isinstance(array, list):
        return []
    return [item for item in array if isinstance(item, dict)]


def _location_text(posting: dict) -> str:
    locations = []
    primary = str(posting.get("locationName", "") or "")
    if primary:
        locations.append(primary)
    for item in posting.get("secondaryLocations", []) or []:
        if not isinstance(item, dict):
            continue
        location_name = str(item.get("locationName", "") or "")
        if location_name and location_name not in locations:
            locations.append(location_name)
    return " / ".join(locations)


class AshbyBoardAdapter(OpportunityAdapter):
    def __init__(self, source_name: str, source_url: str) -> None:
        self.source_name = source_name
        self.source_url = source_url.rstrip("/")
        self.board_slug = _board_slug_from_url(source_url)

    def load(self) -> list[RawOpportunity]:
        html = fetch_text(self.source_url)
        postings = _extract_json_array(html, "jobPostings")
        opportunities = []
        for posting in postings:
            if posting.get("isListed") is False:
                continue
            posting_id = str(posting.get("id", "") or "")
            if not posting_id:
                continue
            location = _location_text(posting)
            team_name = str(posting.get("teamName", "") or "")
            department_name = str(posting.get("departmentName", "") or "")
            compensation = str(posting.get("compensationTierSummary", "") or "")
            description = " ".join(
                part
                for part in [
                    team_name,
                    department_name,
                    location,
                    compensation,
                ]
                if part
            )
            opportunities.append(
                RawOpportunity.from_dict(
                    {
                        "source_type": "ats",
                        "source_name": self.source_name,
                        "source_url": f"{self.source_url}/{posting_id}",
                        "source_id": posting_id,
                        "employer": self.source_name,
                        "title": posting.get("title", ""),
                        "description": description,
                        "location": location,
                        "remote_policy": posting.get("workplaceType", ""),
                        "employment_type": posting.get("employmentType", ""),
                        "seniority": "",
                        "required_skills": [],
                        "preferred_skills": [],
                        "domains": [team_name, department_name],
                        "work_authorization_required": [],
                        "posted_at": posting.get("publishedDate", "") or posting.get("updatedAt", ""),
                    }
                )
            )
        return opportunities
