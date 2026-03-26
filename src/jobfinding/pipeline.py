from __future__ import annotations

import json
from pathlib import Path

from jobfinding.adapters.ashby import AshbyBoardAdapter
from jobfinding.intake import build_profile_payload
from jobfinding.adapters.greenhouse import GreenhouseBoardAdapter
from jobfinding.adapters.lever import LeverBoardAdapter
from jobfinding.adapters.local_json import LocalJsonOpportunityAdapter
from jobfinding.adapters.official_page import OfficialCareersPageAdapter
from jobfinding.adapters.phenom import PhenomSearchAdapter
from jobfinding.adapters.workday import WorkdayBoardAdapter
from jobfinding.dedupe import merge_duplicates
from jobfinding.models import CandidateProfile, RankedOpportunity
from jobfinding.normalization import normalize_opportunity
from jobfinding.role_preferences import location_prefilter, title_prefilter
from jobfinding.scoring import rank_opportunity


def load_profile(path: str) -> CandidateProfile:
    profile_path = Path(path)
    with profile_path.open("r", encoding="utf-8") as handle:
        profile_payload = json.load(handle)
    documents_payload = {}
    documents_path = profile_path.parent / "documents.json"
    if documents_path.exists():
        documents_payload = json.loads(documents_path.read_text(encoding="utf-8"))
    hydrated_profile, _, _ = build_profile_payload(
        {},
        uploaded_documents={},
        existing_profile=profile_payload,
        existing_documents=documents_payload,
    )
    return CandidateProfile.from_dict(hydrated_profile)


def load_opportunities(paths: list[str]) -> list:
    opportunities = []
    for path in paths:
        opportunities.extend(LocalJsonOpportunityAdapter(path).load())
    return opportunities


def load_opportunities_from_sources(source_configs: list[dict[str, str]]) -> list:
    opportunities = []
    for config in source_configs:
        opportunities.extend(_load_source_opportunities(config))
    return opportunities


def _load_source_opportunities(config: dict[str, str]) -> list:
    source_mode = config.get("source_mode", "local_json")
    source_kind = config.get("source_kind", "local-json")
    if source_mode == "local_json":
        return LocalJsonOpportunityAdapter(config["data_path"]).load()
    if source_kind == "greenhouse-board":
        return GreenhouseBoardAdapter(config["source_name"], config["source_url"]).load()
    if source_kind == "lever-postings":
        return LeverBoardAdapter(config["source_name"], config["source_url"]).load()
    if source_kind == "ashby-board":
        return AshbyBoardAdapter(config["source_name"], config["source_url"]).load()
    if source_kind == "workday-board":
        return WorkdayBoardAdapter(config["source_name"], config["source_url"]).load()
    if source_kind == "phenom-page":
        return PhenomSearchAdapter(config["source_name"], config["source_url"]).load()
    if source_kind == "official-page":
        return OfficialCareersPageAdapter(config["source_name"], config["source_url"]).load()
    raise ValueError(f"Unsupported source kind: {source_kind}")


def load_opportunities_from_sources_resilient(
    source_configs: list[dict[str, str]],
) -> tuple[list, list[str]]:
    opportunities = []
    errors = []
    for config in source_configs:
        try:
            opportunities.extend(_load_source_opportunities(config))
        except Exception as exc:
            source_name = config.get("source_name", config.get("source_url", "source"))
            errors.append(f"{source_name}: {exc}")
    return opportunities, errors


def run_pipeline(profile_path: str, source_paths: list[str]) -> list[RankedOpportunity]:
    profile = load_profile(profile_path)
    raw_opportunities = load_opportunities(source_paths)
    return rank_opportunities(profile, raw_opportunities)


def run_pipeline_from_sources(
    profile_path: str, source_configs: list[dict[str, str]]
) -> list[RankedOpportunity]:
    profile = load_profile(profile_path)
    raw_opportunities = load_opportunities_from_sources(source_configs)
    return rank_opportunities(profile, raw_opportunities)


def run_pipeline_from_sources_resilient(
    profile_path: str, source_configs: list[dict[str, str]]
) -> tuple[list[RankedOpportunity], list[str]]:
    profile = load_profile(profile_path)
    raw_opportunities, errors = load_opportunities_from_sources_resilient(source_configs)
    return rank_opportunities(profile, raw_opportunities), errors


def rank_opportunities(profile: CandidateProfile, raw_opportunities: list) -> list[RankedOpportunity]:
    normalized = [normalize_opportunity(item) for item in raw_opportunities]
    title_plausible = []
    for item in normalized:
        keep_title, _ = title_prefilter(profile, item)
        if keep_title:
            title_plausible.append(item)
    filtered = title_plausible or normalized
    location_plausible = []
    for item in filtered:
        keep_location, _ = location_prefilter(profile, item)
        if keep_location:
            location_plausible.append(item)
    filtered = location_plausible
    deduped = merge_duplicates(filtered)
    ranked = [rank_opportunity(profile, item) for item in deduped]
    ordered = sorted(
        ranked,
        key=lambda item: (
            item.recommendation != "apply",
            -item.match_percent,
            -item.confidence_percent,
            item.opportunity.employer_name.lower(),
        ),
    )
    return _diversify_by_source(ordered)


def _diversify_by_source(ranked: list[RankedOpportunity]) -> list[RankedOpportunity]:
    remaining = list(ranked)
    diversified: list[RankedOpportunity] = []
    source_counts: dict[str, int] = {}
    recommendation_bonus = {"apply": 40, "save": 15, "skip": 0}

    while remaining:
        best_index = 0
        best_score = None
        for index, item in enumerate(remaining):
            source_name = item.opportunity.source_name or item.opportunity.employer_name
            prior_count = source_counts.get(source_name, 0)
            adjusted_score = (
                recommendation_bonus.get(item.recommendation, 0)
                + item.match_percent
                + (item.confidence_percent * 0.05)
                - (prior_count * 10)
            )
            if best_score is None or adjusted_score > best_score:
                best_score = adjusted_score
                best_index = index
        chosen = remaining.pop(best_index)
        source_name = chosen.opportunity.source_name or chosen.opportunity.employer_name
        source_counts[source_name] = source_counts.get(source_name, 0) + 1
        diversified.append(chosen)
    return diversified


def write_results(path: str, ranked_results: list[RankedOpportunity]) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [item.to_dict() for item in ranked_results]
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
