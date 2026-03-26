from __future__ import annotations

import re
from urllib.parse import urlparse

from jobfinding.adapters.base import OpportunityAdapter
from jobfinding.adapters.http import fetch_text, post_json
from jobfinding.models import RawOpportunity


def _workday_bootstrap(html: str) -> dict[str, object]:
    tenant_match = re.search(r'tenant:\s*"([^"]+)"', html or "")
    site_match = re.search(r'siteId:\s*"([^"]+)"', html or "")
    locale_match = re.search(r'locale:\s*"([^"]+)"', html or "")
    payload = {}
    if tenant_match:
        payload["tenant"] = tenant_match.group(1)
    if site_match:
        payload["siteId"] = site_match.group(1)
    if locale_match:
        payload["locale"] = locale_match.group(1)
    return payload


class WorkdayBoardAdapter(OpportunityAdapter):
    def __init__(self, source_name: str, source_url: str, page_limit: int = 4, page_size: int = 20) -> None:
        self.source_name = source_name
        self.source_url = source_url.rstrip("/")
        self.page_limit = page_limit
        self.page_size = page_size

    def _bootstrap(self) -> dict[str, object]:
        html = fetch_text(self.source_url)
        payload = _workday_bootstrap(html)
        if not payload:
            raise ValueError("Could not extract Workday tenant and site information.")
        return payload

    def _endpoint(self, tenant: str, site_id: str) -> str:
        host = urlparse(self.source_url).netloc
        return f"https://{host}/wday/cxs/{tenant}/{site_id}/jobs"

    def load(self) -> list[RawOpportunity]:
        bootstrap = self._bootstrap()
        tenant = str(bootstrap.get("tenant", "") or "")
        site_id = str(bootstrap.get("siteId", "") or "")
        if not tenant or not site_id:
            raise ValueError("Workday bootstrap is missing tenant or site ID.")

        endpoint = self._endpoint(tenant, site_id)
        opportunities: list[RawOpportunity] = []
        offset = 0
        for _ in range(self.page_limit):
            payload = post_json(
                endpoint,
                {
                    "appliedFacets": {},
                    "limit": self.page_size,
                    "offset": offset,
                    "searchText": "",
                },
            )
            postings = payload.get("jobPostings", []) if isinstance(payload, dict) else []
            if not postings:
                break
            for posting in postings:
                external_path = str(posting.get("externalPath", "") or "")
                opportunities.append(
                    RawOpportunity.from_dict(
                        {
                            "source_type": "ats",
                            "source_name": self.source_name,
                            "source_url": f"{self.source_url}{external_path}" if external_path else self.source_url,
                            "source_id": str(
                                posting.get("bulletFields", [""])[0]
                                or posting.get("title", "")
                            ),
                            "employer": self.source_name,
                            "title": posting.get("title", ""),
                            "description": " ".join(
                                str(item).strip()
                                for item in [
                                    posting.get("title", ""),
                                    posting.get("locationsText", ""),
                                    posting.get("postedOn", ""),
                                    *posting.get("bulletFields", []),
                                ]
                                if str(item).strip()
                            ),
                            "location": posting.get("locationsText", ""),
                            "remote_policy": "remote" if "remote" in str(posting.get("locationsText", "")).lower() else "",
                            "employment_type": "",
                            "seniority": "",
                            "required_skills": [],
                            "preferred_skills": [],
                            "domains": [],
                            "work_authorization_required": [],
                            "posted_at": str(posting.get("postedOn", "") or ""),
                        }
                    )
                )
            total = int(payload.get("total", 0) or 0) if isinstance(payload, dict) else 0
            offset += self.page_size
            if offset >= total:
                break
        return opportunities
