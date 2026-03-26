from __future__ import annotations

import json
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from jobfinding.adapters.base import OpportunityAdapter
from jobfinding.adapters.http import fetch_text
from jobfinding.models import RawOpportunity


def _extract_json_value(text: str, key: str) -> object | None:
    marker = f'"{key}":'
    start = text.find(marker)
    if start < 0:
        return None
    decoder = json.JSONDecoder()
    try:
        value, _ = decoder.raw_decode(text[start + len(marker) :])
    except json.JSONDecodeError:
        return None
    return value


def _page_url(source_url: str, offset: int) -> str:
    parsed = urlparse(source_url)
    query = parse_qs(parsed.query)
    if offset:
        query["from"] = [str(offset)]
        query["s"] = ["1"]
    else:
        query.pop("from", None)
        query.pop("s", None)
    return urlunparse(
        parsed._replace(query=urlencode(query, doseq=True))
    )


class PhenomSearchAdapter(OpportunityAdapter):
    def __init__(self, source_name: str, source_url: str, page_limit: int = 4, page_size: int = 10) -> None:
        self.source_name = source_name
        self.source_url = source_url.rstrip("/")
        self.page_limit = page_limit
        self.page_size = page_size

    def _jobs_for_page(self, offset: int) -> tuple[list[dict], int]:
        html = fetch_text(_page_url(self.source_url, offset))
        payload = _extract_json_value(html, "eagerLoadRefineSearch")
        if not isinstance(payload, dict):
            return [], 0
        data = payload.get("data", {})
        jobs = data.get("jobs", []) if isinstance(data, dict) else []
        total_hits = int(payload.get("totalHits", 0) or 0)
        return [item for item in jobs if isinstance(item, dict)], total_hits

    def load(self) -> list[RawOpportunity]:
        opportunities = []
        seen_ids = set()
        total_hits = 0
        for page_index in range(self.page_limit):
            jobs, total_hits = self._jobs_for_page(page_index * self.page_size)
            if not jobs:
                break
            for job in jobs:
                source_id = str(job.get("reqId", "") or job.get("jobSeqNo", "") or job.get("title", ""))
                if source_id in seen_ids:
                    continue
                seen_ids.add(source_id)
                locations = job.get("multi_location", []) or []
                location = " / ".join(str(item) for item in locations if str(item).strip())
                if not location:
                    location = ", ".join(
                        part for part in [str(job.get("city", "") or ""), str(job.get("state", "") or "")]
                        if part
                    )
                opportunities.append(
                    RawOpportunity.from_dict(
                        {
                            "source_type": "official",
                            "source_name": self.source_name,
                            "source_url": job.get("applyUrl", self.source_url),
                            "source_id": source_id,
                            "employer": self.source_name,
                            "title": job.get("title", ""),
                            "description": job.get("descriptionTeaser", ""),
                            "location": location,
                            "remote_policy": "",
                            "employment_type": job.get("type", ""),
                            "seniority": job.get("experienceLevel", ""),
                            "required_skills": [],
                            "preferred_skills": [],
                            "domains": [str(item) for item in (job.get("multi_category", []) or []) if str(item).strip()],
                            "work_authorization_required": [],
                            "posted_at": job.get("createdDate", "") or job.get("jobPostingDate", ""),
                        }
                    )
                )
            if total_hits and len(opportunities) >= total_hits:
                break
        return opportunities
