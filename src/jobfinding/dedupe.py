from __future__ import annotations

from copy import deepcopy
from difflib import SequenceMatcher

from jobfinding.models import NormalizedOpportunity


def _description_similarity(left: NormalizedOpportunity, right: NormalizedOpportunity) -> float:
    return SequenceMatcher(None, left.description.lower(), right.description.lower()).ratio()


def _skill_overlap(left: NormalizedOpportunity, right: NormalizedOpportunity) -> float:
    left_skills = set(left.required_skills + left.preferred_skills)
    right_skills = set(right.required_skills + right.preferred_skills)
    if not left_skills or not right_skills:
        return 0.0
    return len(left_skills & right_skills) / len(left_skills | right_skills)


def is_near_duplicate(left: NormalizedOpportunity, right: NormalizedOpportunity) -> bool:
    if left.canonical_url and left.canonical_url == right.canonical_url:
        return True
    if left.fingerprint == right.fingerprint:
        return True
    same_employer = left.employer_name_normalized == right.employer_name_normalized
    same_title = left.title_normalized == right.title_normalized
    same_location = left.location_normalized == right.location_normalized
    if same_employer and same_title and same_location:
        return True
    return same_employer and same_title and (
        _description_similarity(left, right) >= 0.78 or _skill_overlap(left, right) >= 0.7
    )


def _field_count(opp: NormalizedOpportunity) -> int:
    fields = [
        opp.canonical_url,
        opp.description,
        opp.location_raw,
        opp.remote_policy,
        opp.employment_type,
        opp.seniority,
        ",".join(opp.required_skills),
        ",".join(opp.preferred_skills),
        ",".join(opp.domains),
    ]
    return sum(1 for field in fields if field)


def _preferred_record(left: NormalizedOpportunity, right: NormalizedOpportunity) -> NormalizedOpportunity:
    left_rank = (left.source_trust, _field_count(left), left.data_quality)
    right_rank = (right.source_trust, _field_count(right), right.data_quality)
    return left if left_rank >= right_rank else right


def merge_duplicates(opportunities: list[NormalizedOpportunity]) -> list[NormalizedOpportunity]:
    merged: list[NormalizedOpportunity] = []
    for opportunity in opportunities:
        match_index = next(
            (index for index, existing in enumerate(merged) if is_near_duplicate(existing, opportunity)),
            None,
        )
        if match_index is None:
            merged.append(deepcopy(opportunity))
            continue
        current = merged[match_index]
        preferred = deepcopy(_preferred_record(current, opportunity))
        fallback = opportunity if preferred.opportunity_id == current.opportunity_id else current

        for field_name in [
            "canonical_url",
            "description",
            "location_raw",
            "location_normalized",
            "remote_policy",
            "employment_type",
            "seniority",
            "posted_at",
        ]:
            if not getattr(preferred, field_name):
                setattr(preferred, field_name, getattr(fallback, field_name))

        for field_name in [
            "required_skills",
            "preferred_skills",
            "domains",
            "work_authorization_required",
        ]:
            preferred_values = list(getattr(preferred, field_name))
            for value in getattr(fallback, field_name):
                if value not in preferred_values:
                    preferred_values.append(value)
            setattr(preferred, field_name, preferred_values)

        preferred.source_ids = sorted(set(current.source_ids + opportunity.source_ids))
        preferred.seen_urls = sorted(set(current.seen_urls + opportunity.seen_urls))
        preferred.source_trust = max(current.source_trust, opportunity.source_trust)
        preferred.data_quality = max(current.data_quality, opportunity.data_quality)
        merged[match_index] = preferred
    return merged

