from __future__ import annotations

import json
import re
from urllib.parse import urlparse

from jobfinding.adapters.base import OpportunityAdapter
from jobfinding.adapters.http import extract_links, fetch_text, strip_html
from jobfinding.models import RawOpportunity


JSON_LD_PATTERN = re.compile(
    r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)

JOB_PATH_HINTS = ("job", "jobs", "career", "careers", "opening", "openings", "position")


def _flatten_json_ld(blob: object) -> list[dict]:
    if isinstance(blob, list):
        items: list[dict] = []
        for item in blob:
            items.extend(_flatten_json_ld(item))
        return items
    if isinstance(blob, dict):
        if "@graph" in blob:
            return _flatten_json_ld(blob.get("@graph"))
        return [blob]
    return []


def _json_ld_objects(html: str) -> list[dict]:
    objects: list[dict] = []
    for match in JSON_LD_PATTERN.findall(html or ""):
        payload = match.strip()
        if not payload:
            continue
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            continue
        objects.extend(_flatten_json_ld(parsed))
    return objects


def _text_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _extract_location(payload: dict) -> str:
    job_locations = payload.get("jobLocation")
    if isinstance(job_locations, dict):
        job_locations = [job_locations]
    if isinstance(job_locations, list):
        parts = []
        for item in job_locations:
            if not isinstance(item, dict):
                continue
            address = item.get("address", {})
            if isinstance(address, dict):
                city = address.get("addressLocality", "")
                region = address.get("addressRegion", "")
                country = address.get("addressCountry", "")
                joined = ", ".join(part for part in [city, region, country] if part)
                if joined:
                    parts.append(joined)
        if parts:
            return " / ".join(parts)
    applicant_locations = payload.get("applicantLocationRequirements")
    if isinstance(applicant_locations, dict):
        applicant_locations = [applicant_locations]
    if isinstance(applicant_locations, list):
        parts = []
        for item in applicant_locations:
            if not isinstance(item, dict):
                continue
            name = item.get("name", "")
            if name:
                parts.append(str(name))
        if parts:
            return " / ".join(parts)
    return ""


def _build_raw_job(source_name: str, page_url: str, payload: dict) -> RawOpportunity | None:
    object_type = payload.get("@type", "")
    types = object_type if isinstance(object_type, list) else [object_type]
    if "JobPosting" not in {str(item) for item in types}:
        return None

    title = str(payload.get("title", "")).strip()
    if not title:
        return None

    employer = source_name
    hiring_org = payload.get("hiringOrganization")
    if isinstance(hiring_org, dict):
        employer = str(hiring_org.get("name", "") or employer)

    source_url = str(payload.get("url", "") or page_url)
    identifier = payload.get("identifier")
    source_id = ""
    if isinstance(identifier, dict):
        source_id = str(identifier.get("value", "") or identifier.get("name", ""))
    if not source_id:
        source_id = source_url

    description = payload.get("description", "")
    employment_type = ", ".join(_text_list(payload.get("employmentType")))
    location = _extract_location(payload)
    remote_policy = str(payload.get("jobLocationType", "") or "")
    category = payload.get("occupationalCategory") or payload.get("industry") or payload.get("category")
    domains = _text_list(category)

    return RawOpportunity.from_dict(
        {
            "source_type": "official",
            "source_name": source_name,
            "source_url": source_url,
            "source_id": source_id,
            "employer": employer,
            "title": title,
            "description": strip_html(str(description)),
            "location": location,
            "remote_policy": remote_policy,
            "employment_type": employment_type,
            "seniority": "",
            "required_skills": [],
            "preferred_skills": [],
            "domains": domains,
            "work_authorization_required": [],
            "posted_at": str(payload.get("datePosted", "") or ""),
        }
    )


def _job_detail_links(source_url: str, html: str) -> list[str]:
    parsed_source = urlparse(source_url)
    base_path = parsed_source.path.rstrip("/")
    candidates = []
    for href, text in extract_links(html, source_url, same_domain_only=True):
        parsed = urlparse(href)
        path = parsed.path.lower()
        text_lower = text.lower()
        if parsed.path.rstrip("/") == base_path:
            continue
        if any(hint in path for hint in JOB_PATH_HINTS) or any(hint in text_lower for hint in JOB_PATH_HINTS):
            candidates.append(href)
    return candidates[:12]


class OfficialCareersPageAdapter(OpportunityAdapter):
    def __init__(self, source_name: str, source_url: str, max_detail_pages: int = 8) -> None:
        self.source_name = source_name
        self.source_url = source_url
        self.max_detail_pages = max_detail_pages

    def _jobs_from_html(self, page_url: str, html: str) -> list[RawOpportunity]:
        jobs = []
        seen = set()
        for item in _json_ld_objects(html):
            job = _build_raw_job(self.source_name, page_url, item)
            if not job:
                continue
            if job.source_url in seen:
                continue
            seen.add(job.source_url)
            jobs.append(job)
        return jobs

    def load(self) -> list[RawOpportunity]:
        html = fetch_text(self.source_url)
        jobs = self._jobs_from_html(self.source_url, html)
        if jobs:
            return jobs

        discovered = []
        seen_urls = set()
        for href in _job_detail_links(self.source_url, html)[: self.max_detail_pages]:
            if href in seen_urls:
                continue
            seen_urls.add(href)
            try:
                detail_html = fetch_text(href)
            except Exception:
                continue
            discovered.extend(self._jobs_from_html(href, detail_html))
        unique = []
        seen_ids = set()
        for job in discovered:
            key = (job.source_id, job.source_url)
            if key in seen_ids:
                continue
            seen_ids.add(key)
            unique.append(job)
        return unique
