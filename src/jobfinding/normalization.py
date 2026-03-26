from __future__ import annotations

import hashlib
import re
from typing import Iterable

from jobfinding.models import NormalizedOpportunity, RawOpportunity

SKILL_ALIASES = {
    "python3": "python",
    "postgres": "sql",
    "structured query language": "sql",
    "writing": "policy writing",
}

DOMAIN_ALIASES = {
    "public interest technology": "civic tech",
}

SOURCE_TRUST = {
    "official": 95,
    "ats": 90,
    "fellowship": 85,
    "aggregator": 65,
    "social": 35,
}


def slugify(value: str) -> str:
    lowered = value.strip().lower()
    lowered = re.sub(r"[^a-z0-9]+", "-", lowered)
    return lowered.strip("-")


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def normalize_location(value: str, remote_policy: str) -> str:
    raw = normalize_text(value)
    if "remote" in raw or remote_policy.strip().lower() == "remote":
        return "remote"
    return raw


def normalize_list(values: Iterable[str], aliases: dict[str, str] | None = None) -> list[str]:
    aliases = aliases or {}
    normalized = []
    seen = set()
    for value in values:
        item = normalize_text(value)
        item = aliases.get(item, item)
        if item and item not in seen:
            normalized.append(item)
            seen.add(item)
    return normalized


def estimate_data_quality(raw: RawOpportunity) -> int:
    fields = [
        raw.source_url,
        raw.employer,
        raw.title,
        raw.description,
        raw.location,
        raw.remote_policy,
        ",".join(raw.required_skills),
        ",".join(raw.domains),
    ]
    filled = sum(1 for field in fields if field.strip())
    return round((filled / len(fields)) * 100)


def infer_seniority(raw_title: str, raw_seniority: str) -> str:
    stated = normalize_text(raw_seniority)
    if stated:
        return stated
    title = normalize_text(raw_title)
    if any(token in title for token in ["chief", "director", "head of", "vp", "vice president"]):
        return "staff"
    if any(token in title for token in ["lead", "principal", "staff ", "manager"]):
        return "senior"
    if "senior" in title:
        return "senior"
    if any(token in title for token in ["intern", "assistant", "associate"]):
        return "junior"
    if any(token in title for token in ["analyst", "reporter", "writer", "strategist"]):
        return "mid"
    return ""


def build_fingerprint(employer: str, title: str, location: str, remote_policy: str) -> str:
    base = "|".join(
        [
            slugify(employer),
            slugify(title),
            slugify(location or remote_policy),
        ]
    )
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


def normalize_opportunity(raw: RawOpportunity) -> NormalizedOpportunity:
    employer_name_normalized = normalize_text(raw.employer)
    title_normalized = normalize_text(raw.title)
    location_normalized = normalize_location(raw.location, raw.remote_policy)
    required_skills = normalize_list(raw.required_skills, SKILL_ALIASES)
    preferred_skills = normalize_list(raw.preferred_skills, SKILL_ALIASES)
    domains = normalize_list(raw.domains, DOMAIN_ALIASES)
    work_auth = normalize_list(raw.work_authorization_required)
    source_trust = SOURCE_TRUST.get(normalize_text(raw.source_type), 50)
    fingerprint = build_fingerprint(raw.employer, raw.title, location_normalized, raw.remote_policy)
    opportunity_id = raw.source_id or fingerprint
    return NormalizedOpportunity(
        opportunity_id=opportunity_id,
        canonical_url=raw.source_url.strip(),
        source_type=normalize_text(raw.source_type),
        source_name=raw.source_name.strip(),
        source_trust=source_trust,
        employer_name=raw.employer.strip(),
        employer_name_normalized=employer_name_normalized,
        title=raw.title.strip(),
        title_normalized=title_normalized,
        description=raw.description.strip(),
        location_raw=raw.location.strip(),
        location_normalized=location_normalized,
        remote_policy=normalize_text(raw.remote_policy),
        employment_type=normalize_text(raw.employment_type),
        seniority=infer_seniority(raw.title, raw.seniority),
        required_skills=required_skills,
        preferred_skills=preferred_skills,
        domains=domains,
        work_authorization_required=work_auth,
        posted_at=raw.posted_at.strip(),
        fingerprint=fingerprint,
        data_quality=estimate_data_quality(raw),
        source_ids=[raw.source_id] if raw.source_id else [],
        seen_urls=[raw.source_url] if raw.source_url else [],
    )
