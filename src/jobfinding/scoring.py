from __future__ import annotations

import re

from jobfinding.models import CandidateProfile, NormalizedOpportunity, RankedOpportunity
from jobfinding.normalization import normalize_list, normalize_text

WEIGHTS = {
    "role_alignment": 0.25,
    "skill_alignment": 0.35,
    "domain_alignment": 0.10,
    "seniority_alignment": 0.10,
    "logistics_alignment": 0.10,
    "evidence_alignment": 0.10,
}

SENIORITY_MIN_YEARS = {
    "entry": 0,
    "junior": 1,
    "mid": 3,
    "senior": 6,
    "staff": 8,
}

WORK_AUTH_SCORE_CAP = 40
YEARS_GAP_SCORE_CAP = 60
DOMAIN_GAP_SCORE_CAP = 65


def _tokenize(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]+", value.lower()) if token}


def _ratio(overlap: set[str], universe: set[str]) -> float:
    if not universe:
        return 0.0
    return len(overlap) / len(universe)


def _percent(value: float) -> int:
    return max(0, min(100, round(value)))


def _bounded_penalty(count: int, minimum: int, maximum: int) -> int:
    if count <= 0:
        return 0
    if count == 1:
        return minimum
    if count == 2:
        return round((minimum + maximum) / 2)
    return maximum


def _compress_match_score(raw_score: float) -> int:
    # Calibration curve: most middling opportunities should fall into the 40-75 band,
    # while elite opportunities need near-perfect raw fit to exceed 85.
    compressed = 100 * ((max(0.0, min(100.0, raw_score)) / 100) ** 1.35)
    return _percent(compressed)


def score_role_alignment(profile: CandidateProfile, opportunity: NormalizedOpportunity) -> tuple[int, list[str]]:
    target_titles = [normalize_text(item) for item in (profile.target_titles + profile.applied_titles)]
    target_keywords = [normalize_text(item) for item in profile.target_keywords]
    title_text = normalize_text(opportunity.title)
    description_tokens = _tokenize(opportunity.description)
    title_tokens = _tokenize(title_text)
    title_keyword_overlap = title_tokens & _tokenize(" ".join(target_keywords))
    leadership_terms = {"chief", "director", "head", "lead", "principal", "manager", "staff"}
    leadership_title = bool(title_tokens & leadership_terms)

    if not target_titles and not target_keywords:
        return (
            30,
            [
                "Role alignment 30: profile has no target titles or keywords yet, so role fit stays conservative."
            ],
        )
    exact_title = any(
        target and re.search(rf"\b{re.escape(target)}\b", title_text)
        for target in target_titles
    )
    partial_title = any(
        _ratio(title_tokens & _tokenize(target), _tokenize(target)) >= 0.6
        for target in target_titles
        if _tokenize(target)
    )
    keyword_support = _ratio(
        description_tokens & _tokenize(" ".join(target_keywords)),
        _tokenize(" ".join(target_keywords)),
    )

    # Rule-based exact title matches should dominate. Heuristic keyword support can
    # move borderline roles upward, but should not create inflated scores by itself.
    if exact_title:
        score = 90 + 6 * min(1.0, keyword_support)
        comment = "Role alignment uses the rule-based exact title match with keyword support."
    elif partial_title:
        score = 72 + 12 * min(1.0, keyword_support)
        comment = "Role alignment uses partial title overlap plus description keyword support."
    elif keyword_support >= 0.5:
        score = 55 + 10 * keyword_support
        comment = "Role alignment is heuristic: strong keyword overlap but no title match."
    elif title_keyword_overlap:
        score = 40 + 10 * keyword_support
        comment = "Role alignment is weak: some title tokens overlap but no strong title match."
    else:
        score = 18 + 20 * keyword_support
        comment = "Role alignment is low because target titles and keywords barely appear."

    if leadership_title and profile.years_experience < 6:
        score = min(score, 24)
        comment += " Leadership-title heuristic lowered the score because the role looks managerial or executive."

    reasons = [
        f"Role alignment {_percent(score)}: {comment}"
    ]
    return _percent(score), reasons


def score_skill_alignment(
    profile: CandidateProfile, opportunity: NormalizedOpportunity
) -> tuple[int, list[str], list[str], int, int]:
    profile_skills = set(normalize_list(profile.skills))
    evidence_skills = {
        skill for item in profile.evidence for skill in normalize_list(item.skills)
    }
    all_candidate_skills = profile_skills | evidence_skills
    required = set(opportunity.required_skills)
    preferred = set(opportunity.preferred_skills)
    required_overlap = required & all_candidate_skills
    preferred_overlap = preferred & all_candidate_skills
    required_coverage = _ratio(required_overlap, required)
    preferred_coverage = _ratio(preferred_overlap, preferred)

    # Required skills are scored with harsher bands than preferred skills so weak
    # coverage does not quietly average into a flattering overall fit.
    if required:
        if required_coverage == 1:
            required_score = 92
        elif required_coverage >= 0.75:
            required_score = 78
        elif required_coverage >= 0.5:
            required_score = 58
        elif required_coverage > 0:
            required_score = 35
        else:
            required_score = 10
    else:
        required_score = 52

    if preferred:
        if preferred_coverage >= 0.8:
            preferred_score = 82
        elif preferred_coverage >= 0.5:
            preferred_score = 65
        elif preferred_coverage > 0:
            preferred_score = 45
        else:
            preferred_score = 28
    else:
        preferred_score = 48

    score = 0.8 * required_score + 0.2 * preferred_score
    reasons = []
    soft_gaps = []
    missing_required = sorted(required - all_candidate_skills)
    missing_preferred = sorted(preferred - all_candidate_skills)

    if not required and not preferred:
        reasons.append(
            "Skill alignment "
            f"{_percent(score)}: heuristic fallback because the source did not publish structured required or preferred skills."
        )
    else:
        reasons.append(
            "Skill alignment "
            f"{_percent(score)}: rule-based coverage is {len(required_overlap)}/{len(required) or 0} "
            f"required and {len(preferred_overlap)}/{len(preferred) or 0} preferred skills."
        )
    if missing_required:
        soft_gaps.append(f"Missing required skills: {', '.join(missing_required[:5])}.")
    if missing_preferred:
        soft_gaps.append(f"Missing preferred skills: {', '.join(missing_preferred[:5])}.")
    required_penalty = _bounded_penalty(len(missing_required), 15, 30)
    preferred_penalty = _bounded_penalty(len(missing_preferred), 5, 10)
    return _percent(score), reasons, soft_gaps, required_penalty, preferred_penalty


def score_domain_alignment(
    profile: CandidateProfile, opportunity: NormalizedOpportunity
) -> tuple[int, list[str], list[str], int | None]:
    preferred_domains = set(normalize_list(profile.preferred_domains))
    opportunity_domains = set(opportunity.domains)
    overlap = preferred_domains & opportunity_domains
    cap = None
    reasons = []
    soft_gaps = []
    if not opportunity_domains:
        score = 55
        soft_gaps.append("Domain tags are missing, so domain fit is uncertain.")
        reasons.append(
            "Domain alignment 55: heuristic fallback because the opportunity does not state a clear domain."
        )
    elif overlap:
        if _ratio(overlap, opportunity_domains) >= 0.75:
            score = 86
        else:
            score = 72
        reasons.append(
            "Domain alignment "
            f"{_percent(score)}: rule-based overlap on {', '.join(sorted(overlap)[:5])}."
        )
    else:
        score = 28
        cap = DOMAIN_GAP_SCORE_CAP
        soft_gaps.append("Limited domain overlap with stated interests.")
        reasons.append(
            "Domain alignment 28: no overlap between opportunity domains and stated target domains."
        )
    return _percent(score), reasons, soft_gaps, cap


def score_seniority_alignment(
    profile: CandidateProfile, opportunity: NormalizedOpportunity
) -> tuple[int, list[str], list[str], int | None]:
    minimum_years = SENIORITY_MIN_YEARS.get(opportunity.seniority, 0)
    years = profile.years_experience
    cap = None
    if years >= minimum_years:
        if years <= minimum_years + 2:
            score = 88
        else:
            score = 78
        return (
            _percent(score),
            [
                f"Seniority alignment {_percent(score)}: years of experience meet or exceed the stated level."
            ],
            [],
            cap,
        )
    delta = minimum_years - years
    if delta >= 3:
        score = 24
        cap = YEARS_GAP_SCORE_CAP
    elif delta >= 2:
        score = 38
        cap = YEARS_GAP_SCORE_CAP
    else:
        score = 55
    return (
        _percent(score),
        [
            f"Seniority alignment {_percent(score)}: candidate appears about {delta:.0f} year(s) short of the stated level."
        ],
        [f"Experience may be light for {opportunity.seniority or 'stated'} level."],
        cap,
    )


def score_logistics(
    profile: CandidateProfile, opportunity: NormalizedOpportunity
) -> tuple[int, list[str], list[str], list[str], list[int]]:
    reasons = []
    soft_gaps = []
    hard_blockers = []
    score = 85
    caps: list[int] = []

    if opportunity.work_authorization_required:
        required = set(opportunity.work_authorization_required)
        available = set(normalize_list(profile.work_authorizations))
        if required.isdisjoint(available):
            hard_blockers.append("Work authorization requirement does not match profile.")
            caps.append(WORK_AUTH_SCORE_CAP)
            score = min(score, 0)
        else:
            reasons.append("Logistics alignment: work authorization appears compatible.")

    prefers_remote = profile.remote_ok
    if opportunity.remote_policy == "onsite":
        allowed_locations = set(normalize_list(profile.location_preferences))
        if opportunity.location_normalized not in allowed_locations:
            hard_blockers.append("Role is onsite in a location outside stated preferences.")
            caps.append(40)
            score = min(score, 15)
        else:
            reasons.append("Logistics alignment: onsite location is within stated preferences.")
    elif opportunity.remote_policy == "remote":
        if prefers_remote:
            reasons.append("Logistics alignment: remote policy fits stated preference.")
            score = 92
        else:
            score = 78
    elif opportunity.remote_policy == "hybrid":
        score = 78

    if opportunity.remote_policy not in {"remote", "hybrid", "onsite"}:
        soft_gaps.append("Remote policy is unclear.")
        score = min(score, 75)

    reasons.insert(
        0,
        f"Logistics alignment {_percent(score)}: rule-based checks cover work authorization and location compatibility."
    )
    return _percent(score), reasons, soft_gaps, hard_blockers, caps


def score_evidence_alignment(
    profile: CandidateProfile, opportunity: NormalizedOpportunity
) -> tuple[int, list[str], list[str], int]:
    evidence_hits = []
    desired_terms = set(opportunity.required_skills + opportunity.preferred_skills + opportunity.domains)
    for item in profile.evidence:
        evidence_terms = set(normalize_list(item.skills + item.domains + item.impact_tags))
        overlap = desired_terms & evidence_terms
        if overlap:
            evidence_hits.append((item.title, overlap))
    if not evidence_hits:
        return (
            30,
            [
                "Evidence alignment 30: no strong project or work-sample overlap with the opportunity."
            ],
            ["Profile evidence does not strongly map to this role yet."],
            15,
        )
    strongest = max(evidence_hits, key=lambda item: len(item[1]))
    overlap_count = len(strongest[1])
    if overlap_count >= 4:
        coverage = 90
    elif overlap_count >= 2:
        coverage = 72
    else:
        coverage = 55
    confidence_penalty = 0 if coverage >= 70 else 8
    return (
        _percent(coverage),
        [
            f"Evidence alignment {_percent(coverage)}: strongest supporting evidence is '{strongest[0]}'."
        ],
        [],
        confidence_penalty,
    )


def score_confidence(opportunity: NormalizedOpportunity, evidence_confidence_penalty: int) -> int:
    completeness_fields = [
        opportunity.canonical_url,
        opportunity.employer_name,
        opportunity.title,
        opportunity.description,
        opportunity.location_raw or opportunity.remote_policy,
        ",".join(opportunity.required_skills + opportunity.preferred_skills),
        ",".join(opportunity.domains),
    ]
    filled = sum(1 for field in completeness_fields if field)
    field_completeness = (filled / len(completeness_fields)) * 100
    confidence = (
        0.55 * opportunity.source_trust
        + 0.25 * field_completeness
        + 0.20 * opportunity.data_quality
    )
    confidence -= evidence_confidence_penalty
    return _percent(confidence)


def recommendation_for(match_percent: int, confidence_percent: int, hard_blockers: list[str]) -> str:
    absolute_blockers = {
        "Work authorization requirement does not match profile.",
        "Role is onsite in a location outside stated preferences.",
    }
    if any(blocker in absolute_blockers for blocker in hard_blockers):
        return "skip"
    if match_percent >= 80 and confidence_percent >= 65:
        return "apply"
    if match_percent >= 55:
        return "save"
    return "skip"


def rank_opportunity(profile: CandidateProfile, opportunity: NormalizedOpportunity) -> RankedOpportunity:
    role_score, role_reasons = score_role_alignment(profile, opportunity)
    skill_score, skill_reasons, skill_gaps, required_penalty, preferred_penalty = score_skill_alignment(
        profile, opportunity
    )
    domain_score, domain_reasons, domain_gaps, domain_cap = score_domain_alignment(profile, opportunity)
    seniority_score, seniority_reasons, seniority_gaps, seniority_cap = score_seniority_alignment(
        profile, opportunity
    )
    logistics_score, logistics_reasons, logistics_gaps, hard_blockers, logistics_caps = score_logistics(
        profile, opportunity
    )
    evidence_score, evidence_reasons, evidence_gaps, evidence_confidence_penalty = score_evidence_alignment(
        profile, opportunity
    )

    subscores = {
        "role_alignment": role_score,
        "skill_alignment": skill_score,
        "domain_alignment": domain_score,
        "seniority_alignment": seniority_score,
        "logistics_alignment": logistics_score,
        "evidence_alignment": evidence_score,
    }
    raw_match = sum(subscores[key] * WEIGHTS[key] for key in WEIGHTS)
    penalty_total = required_penalty + preferred_penalty
    penalized_match = max(0.0, raw_match - penalty_total)
    compressed_match = _compress_match_score(penalized_match)
    score_caps = [100, *logistics_caps]
    if domain_cap is not None:
        score_caps.append(domain_cap)
        hard_blockers.append("Required domain context is missing from the profile.")
    if seniority_cap is not None:
        score_caps.append(seniority_cap)
        hard_blockers.append("Required years appear materially above the candidate profile.")
    match_percent = min(compressed_match, min(score_caps))
    confidence_percent = score_confidence(opportunity, evidence_confidence_penalty)
    reasons = [
        reason
        for reason in (
            role_reasons
            + skill_reasons
            + domain_reasons
            + seniority_reasons
            + logistics_reasons
            + evidence_reasons
        )
        if reason
    ]
    soft_gaps = [
        gap
        for gap in (skill_gaps + domain_gaps + seniority_gaps + logistics_gaps + evidence_gaps)
        if gap
    ]
    if required_penalty:
        soft_gaps.append(
            f"Penalty -{required_penalty}: missing required skills materially reduced match calibration."
        )
    if preferred_penalty:
        soft_gaps.append(
            f"Penalty -{preferred_penalty}: missing preferred skills reduced match calibration."
        )
    if evidence_confidence_penalty:
        reasons.append(
            f"Confidence penalty -{evidence_confidence_penalty}: evidence is weak, so confidence is reduced more than fit."
        )
    if min(score_caps) < 100:
        reasons.append(
            f"Final match capped at {min(score_caps)} due to blocker-based calibration rules."
        )
    return RankedOpportunity(
        opportunity=opportunity,
        match_percent=_percent(match_percent),
        confidence_percent=confidence_percent,
        subscores=subscores,
        hard_blockers=sorted(set(hard_blockers)),
        soft_gaps=soft_gaps,
        reasons=reasons,
        recommendation=recommendation_for(match_percent, confidence_percent, hard_blockers),
    )
