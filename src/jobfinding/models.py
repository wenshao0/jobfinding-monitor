from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class EvidenceItem:
    id: str
    kind: str
    title: str
    summary: str
    skills: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    impact_tags: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvidenceItem":
        return cls(
            id=str(data.get("id", "")),
            kind=str(data.get("kind", "")),
            title=str(data.get("title", "")),
            summary=str(data.get("summary", "")),
            skills=[str(item) for item in data.get("skills", [])],
            domains=[str(item) for item in data.get("domains", [])],
            impact_tags=[str(item) for item in data.get("impact_tags", [])],
        )


@dataclass
class CandidateProfile:
    name: str
    headline: str
    target_titles: list[str] = field(default_factory=list)
    applied_titles: list[str] = field(default_factory=list)
    applied_employers: list[str] = field(default_factory=list)
    target_keywords: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    preferred_domains: list[str] = field(default_factory=list)
    location_preferences: list[str] = field(default_factory=list)
    remote_ok: bool = True
    work_authorizations: list[str] = field(default_factory=list)
    years_experience: float = 0.0
    notes: list[str] = field(default_factory=list)
    evidence: list[EvidenceItem] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CandidateProfile":
        return cls(
            name=str(data.get("name", "")),
            headline=str(data.get("headline", "")),
            target_titles=[str(item) for item in data.get("target_titles", [])],
            applied_titles=[str(item) for item in data.get("applied_titles", [])],
            applied_employers=[str(item) for item in data.get("applied_employers", [])],
            target_keywords=[str(item) for item in data.get("target_keywords", [])],
            skills=[str(item) for item in data.get("skills", [])],
            preferred_domains=[str(item) for item in data.get("preferred_domains", [])],
            location_preferences=[str(item) for item in data.get("location_preferences", [])],
            remote_ok=bool(data.get("remote_ok", True)),
            work_authorizations=[str(item) for item in data.get("work_authorizations", [])],
            years_experience=float(data.get("years_experience", 0.0)),
            notes=[str(item) for item in data.get("notes", [])],
            evidence=[EvidenceItem.from_dict(item) for item in data.get("evidence", [])],
        )


@dataclass
class RawOpportunity:
    source_type: str
    source_name: str
    source_url: str
    source_id: str
    employer: str
    title: str
    description: str
    location: str = ""
    remote_policy: str = ""
    employment_type: str = ""
    seniority: str = ""
    required_skills: list[str] = field(default_factory=list)
    preferred_skills: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    work_authorization_required: list[str] = field(default_factory=list)
    posted_at: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RawOpportunity":
        return cls(
            source_type=str(data.get("source_type", "")),
            source_name=str(data.get("source_name", "")),
            source_url=str(data.get("source_url", "")),
            source_id=str(data.get("source_id", "")),
            employer=str(data.get("employer", "")),
            title=str(data.get("title", "")),
            description=str(data.get("description", "")),
            location=str(data.get("location", "")),
            remote_policy=str(data.get("remote_policy", "")),
            employment_type=str(data.get("employment_type", "")),
            seniority=str(data.get("seniority", "")),
            required_skills=[str(item) for item in data.get("required_skills", [])],
            preferred_skills=[str(item) for item in data.get("preferred_skills", [])],
            domains=[str(item) for item in data.get("domains", [])],
            work_authorization_required=[
                str(item) for item in data.get("work_authorization_required", [])
            ],
            posted_at=str(data.get("posted_at", "")),
        )


@dataclass
class NormalizedOpportunity:
    opportunity_id: str
    canonical_url: str
    source_type: str
    source_name: str
    source_trust: int
    employer_name: str
    employer_name_normalized: str
    title: str
    title_normalized: str
    description: str
    location_raw: str
    location_normalized: str
    remote_policy: str
    employment_type: str
    seniority: str
    required_skills: list[str]
    preferred_skills: list[str]
    domains: list[str]
    work_authorization_required: list[str]
    posted_at: str
    fingerprint: str
    data_quality: int
    source_ids: list[str] = field(default_factory=list)
    seen_urls: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RankedOpportunity:
    opportunity: NormalizedOpportunity
    match_percent: int
    confidence_percent: int
    subscores: dict[str, int]
    hard_blockers: list[str]
    soft_gaps: list[str]
    reasons: list[str]
    recommendation: str

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["opportunity"] = self.opportunity.to_dict()
        return payload
