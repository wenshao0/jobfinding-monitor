from __future__ import annotations

from collections import Counter
from typing import Any

from jobfinding.models import RankedOpportunity


def estimate_success_rate(result: RankedOpportunity) -> int:
    blocker_penalty = 20 * len(result.hard_blockers)
    gap_penalty = min(18, 4 * len(result.soft_gaps))
    base = 0.65 * result.match_percent + 0.35 * result.confidence_percent
    estimate = max(3, min(92, round(base - blocker_penalty - gap_penalty)))
    return estimate


def needs_resume_revision(result: RankedOpportunity) -> bool:
    if result.recommendation == "skip":
        return False
    if result.match_percent >= 85 and not result.soft_gaps:
        return False
    for gap in result.soft_gaps:
        lowered = gap.lower()
        if "missing required skills" in lowered or "penalty -" in lowered or "evidence" in lowered:
            return True
    return result.match_percent < 78


def short_description(value: str, limit: int = 180) -> str:
    cleaned = " ".join(value.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "..."


def suggest_resume_changes(results: list[RankedOpportunity], limit: int = 5) -> list[str]:
    if not results:
        return ["Add your profile and at least one source export, then run a monitoring pass."]

    top_results = results[: min(8, len(results))]
    missing_required = Counter()
    missing_preferred = Counter()
    evidence_flags = 0
    domain_flags = 0

    for result in top_results:
        for gap in result.soft_gaps:
            if gap.startswith("Missing required skills:"):
                for part in gap.split(":", 1)[1].split(","):
                    skill = part.strip().rstrip(".")
                    if skill:
                        missing_required[skill] += 1
            elif gap.startswith("Missing preferred skills:"):
                for part in gap.split(":", 1)[1].split(","):
                    skill = part.strip().rstrip(".")
                    if skill:
                        missing_preferred[skill] += 1
            elif "evidence" in gap.lower():
                evidence_flags += 1
            elif "domain" in gap.lower():
                domain_flags += 1

    suggestions: list[str] = []
    if missing_required:
        skills = ", ".join(skill for skill, _ in missing_required.most_common(3))
        suggestions.append(
            f"Strengthen your resume around recurring required skills: {skills}."
        )
    if missing_preferred:
        skills = ", ".join(skill for skill, _ in missing_preferred.most_common(3))
        suggestions.append(
            f"Add optional but frequently requested skills or phrasing: {skills}."
        )
    if evidence_flags:
        suggestions.append(
            "Add stronger work-sample evidence with shipped outcomes, metrics, and role-specific artifacts."
        )
    if domain_flags:
        suggestions.append(
            "Make your target domains explicit in the headline, summary, and project descriptions."
        )
    if not suggestions:
        suggestions.append(
            "Your profile is already aligned with current top matches; focus on tailoring bullets to the top employer and mission."
        )
    return suggestions[:limit]


def build_dashboard_rows(results: list[RankedOpportunity], limit: int = 25) -> list[dict[str, Any]]:
    rows = []
    for result in results[:limit]:
        rows.append(
            {
                "employer_name": result.opportunity.employer_name,
                "title": result.opportunity.title,
                "recommendation": result.recommendation,
                "match_percent": result.match_percent,
                "confidence_percent": result.confidence_percent,
                "success_rate_percent": estimate_success_rate(result),
                "resume_revision_needed": needs_resume_revision(result),
                "canonical_url": result.opportunity.canonical_url,
                "description": result.opportunity.description,
                "description_short": short_description(result.opportunity.description),
                "hard_blockers": result.hard_blockers,
                "soft_gaps": result.soft_gaps,
                "reasons": result.reasons,
                "source_type": result.opportunity.source_type,
            }
        )
    return rows


def build_result_counts(results: list[RankedOpportunity]) -> dict[str, int]:
    counts = {"apply": 0, "save": 0, "skip": 0, "high_match": 0}
    for result in results:
        counts[result.recommendation] = counts.get(result.recommendation, 0) + 1
        if result.match_percent >= 75:
            counts["high_match"] += 1
    return counts
