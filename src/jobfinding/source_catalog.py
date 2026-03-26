from __future__ import annotations

from dataclasses import dataclass

from jobfinding.models import CandidateProfile
from jobfinding.normalization import normalize_list, normalize_text


@dataclass(frozen=True)
class SourceCatalogEntry:
    source_name: str
    source_kind: str
    source_url: str
    tags: tuple[str, ...]
    priority: int = 50
    employer_name: str = ""
    employer_aliases: tuple[str, ...] = ()

    def to_config(self) -> dict[str, str]:
        return {
            "source_name": self.source_name,
            "source_kind": self.source_kind,
            "source_mode": "live",
            "source_url": self.source_url,
        }


def _entry(
    employer_name: str,
    source_kind: str,
    source_url: str,
    *,
    source_name: str | None = None,
    aliases: tuple[str, ...] = (),
    tags: tuple[str, ...] = (),
    priority: int = 60,
) -> SourceCatalogEntry:
    return SourceCatalogEntry(
        source_name=source_name or employer_name,
        source_kind=source_kind,
        source_url=source_url,
        tags=tags,
        priority=priority,
        employer_name=employer_name,
        employer_aliases=aliases,
    )


SOURCE_CATALOG = [
    _entry(
        "Adobe",
        "phenom-page",
        "https://careers.adobe.com/us/en/search-results",
        tags=("content", "design", "marketing", "communications", "product", "ai"),
        priority=95,
    ),
    _entry(
        "Google",
        "official-page",
        "https://www.google.com/about/careers/applications/jobs/results/",
        tags=("content", "ux writing", "communications", "policy", "product", "ai"),
        priority=95,
    ),
    _entry(
        "TikTok",
        "official-page",
        "https://careers.tiktok.com/search",
        aliases=("bytedance",),
        tags=("content", "operations", "policy", "communications", "marketing", "ai"),
        priority=94,
    ),
    _entry(
        "Amazon",
        "official-page",
        "https://www.amazon.jobs/en/search",
        tags=("content", "communications", "technical writing", "product", "operations"),
        priority=90,
    ),
    _entry(
        "PayPal",
        "official-page",
        "https://careers.pypl.com/global/en/search-results",
        aliases=("paypal", "pypl"),
        tags=("content", "design", "communications", "product", "marketing"),
        priority=88,
    ),
    _entry(
        "Canva",
        "official-page",
        "https://www.canva.com/careers/jobs/",
        tags=("content", "communications", "marketing", "design", "ai"),
        priority=92,
    ),
    _entry(
        "Figma",
        "greenhouse-board",
        "https://job-boards.greenhouse.io/figma",
        tags=("content", "design", "product", "ux writing"),
        priority=92,
    ),
    _entry(
        "Notion",
        "ashby-board",
        "https://jobs.ashbyhq.com/notion",
        tags=("content", "editorial", "product", "design", "help center"),
        priority=91,
    ),
    _entry(
        "Ramp",
        "ashby-board",
        "https://jobs.ashbyhq.com/ramp",
        tags=("content", "marketing", "editorial", "product", "operations"),
        priority=88,
    ),
    _entry(
        "Meter",
        "official-page",
        "https://www.meter.com/careers",
        tags=("content", "product", "ai builder", "enterprise", "workflow"),
        priority=84,
    ),
    _entry(
        "Mintlify",
        "official-page",
        "https://mintlify.com/careers",
        tags=("content", "technical writing", "developer tools", "ai builder"),
        priority=88,
    ),
    _entry(
        "Cisco",
        "official-page",
        "https://jobs.cisco.com/jobs/SearchJobs/",
        tags=("content", "communications", "adoption", "product", "journeys"),
        priority=84,
    ),
    _entry(
        "Inkitt",
        "official-page",
        "https://careers.inkitt.com/",
        tags=("content", "creative writing", "editorial", "marketing"),
        priority=80,
    ),
    _entry(
        "Scale AI",
        "greenhouse-board",
        "https://boards.greenhouse.io/scaleai",
        aliases=("scaleai",),
        tags=("ai", "builder", "genai", "operations", "policy", "communications", "product"),
        priority=86,
    ),
    _entry(
        "The Information",
        "official-page",
        "https://www.theinformation.com/jobs",
        tags=("journalism", "reporter", "editorial", "ai", "venture"),
        priority=86,
    ),
    _entry(
        "Forbes",
        "official-page",
        "https://www.forbes.com/careers/",
        tags=("editorial", "reporter", "content", "media"),
        priority=78,
    ),
    _entry(
        "Fortune",
        "official-page",
        "https://fortune.com/careers/",
        tags=("editorial", "reporter", "content", "media"),
        priority=78,
    ),
    _entry(
        "Tanium",
        "official-page",
        "https://www.tanium.com/careers/",
        tags=("thought leadership", "writer", "content", "security"),
        priority=74,
    ),
    _entry(
        "Instawork",
        "greenhouse-board",
        "https://boards.greenhouse.io/instawork",
        tags=("operations", "product", "analytics", "content"),
        priority=74,
    ),
    _entry(
        "RJI Fellowships",
        "official-page",
        "https://www.rjionline.org/fellowships/",
        aliases=("rji", "reynolds journalism institute"),
        tags=("journalism", "fellowship", "innovation", "editorial"),
        priority=87,
    ),
    _entry(
        "The New York Times",
        "workday-board",
        "https://nytimes.wd5.myworkdayjobs.com/en-US/NYT",
        aliases=("nyt", "new york times"),
        tags=("journalism", "editorial", "analytics", "storytelling"),
        priority=84,
    ),
    _entry(
        "LinkedIn",
        "official-page",
        "https://careers.linkedin.com/",
        tags=("communications", "content", "editorial", "product"),
        priority=82,
    ),
    _entry(
        "Arm",
        "official-page",
        "https://careers.arm.com/search-jobs",
        tags=("content", "marketing", "communications", "semiconductors", "ai"),
        priority=83,
    ),
    _entry(
        "a16z",
        "official-page",
        "https://a16z.com/careers/",
        aliases=("andreessen horowitz",),
        tags=("content", "communications", "editorial", "venture", "marketing"),
        priority=80,
    ),
    _entry(
        "CBS",
        "official-page",
        "https://careers.paramount.com/",
        tags=("journalism", "news", "editorial", "communications"),
        priority=76,
    ),
    _entry(
        "Yahoo",
        "official-page",
        "https://www.yahooinc.com/careers/",
        tags=("editorial", "journalism", "writer", "content", "tech"),
        priority=78,
    ),
    _entry(
        "Apple",
        "official-page",
        "https://jobs.apple.com/en-us/search",
        tags=("writer", "content", "communications", "product", "ai"),
        priority=82,
    ),
    _entry(
        "NVIDIA",
        "workday-board",
        "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite",
        aliases=("nvidia",),
        tags=("communications", "pr", "ai", "semiconductors", "content"),
        priority=86,
    ),
    _entry(
        "Sony",
        "workday-board",
        "https://sonyglobal.wd1.myworkdayjobs.com/SonyGlobalCareers",
        tags=("editorial", "communications", "content", "gaming", "media"),
        priority=72,
    ),
    _entry(
        "OpenAI",
        "ashby-board",
        "https://jobs.ashbyhq.com/openai",
        aliases=("openai",),
        tags=("content", "communications", "creative", "ai builder", "genai"),
        priority=94,
    ),
    _entry(
        "Okta",
        "official-page",
        "https://www.okta.com/company/careers/",
        tags=("communications", "content", "security", "marketing"),
        priority=76,
    ),
    _entry(
        "Bloomberg",
        "official-page",
        "https://careers.bloomberg.com/job/search",
        tags=("editorial", "journalism", "reporter", "markets", "translation"),
        priority=84,
    ),
    _entry(
        "Netflix",
        "official-page",
        "https://explore.jobs.netflix.net/careers",
        tags=("communications", "entertainment", "editorial", "content"),
        priority=80,
    ),
    _entry(
        "Amplitude",
        "greenhouse-board",
        "https://boards.greenhouse.io/amplitude",
        tags=("content", "communications", "social media", "ai", "product"),
        priority=82,
    ),
    _entry(
        "Roblox",
        "official-page",
        "https://careers.roblox.com/jobs",
        tags=("program manager", "communications", "product", "content"),
        priority=78,
    ),
    _entry(
        "Nintendo",
        "official-page",
        "https://careers.nintendo.com/job-openings/",
        tags=("localization", "writer", "editorial", "gaming"),
        priority=76,
    ),
    _entry(
        "Business Insider",
        "official-page",
        "https://www.businessinsider.com/careers",
        tags=("journalism", "reporter", "editorial", "ai"),
        priority=82,
    ),
    _entry(
        "Science",
        "official-page",
        "https://www.science.org/careers",
        tags=("journalism", "science writing", "editorial", "internship"),
        priority=76,
    ),
    _entry(
        "FGS Global",
        "official-page",
        "https://fgsglobal.com/careers/",
        tags=("communications", "strategic communications", "policy", "pr"),
        priority=78,
    ),
    _entry(
        "ServiceNow",
        "official-page",
        "https://careers.servicenow.com/jobs",
        tags=("communications", "content", "product", "workflow", "enterprise"),
        priority=82,
    ),
    _entry(
        "Dow Jones",
        "official-page",
        "https://dowjones.jobs/",
        tags=("journalism", "reporter", "editorial", "venture"),
        priority=84,
    ),
    _entry(
        "Meta",
        "official-page",
        "https://www.metacareers.com/jobs/",
        tags=("communications", "content", "policy", "ai", "product"),
        priority=84,
    ),
    _entry(
        "Roku",
        "official-page",
        "https://www.roku.com/jobs",
        tags=("communications", "content", "product", "internal communications"),
        priority=76,
    ),
    _entry(
        "Cloudflare",
        "official-page",
        "https://www.cloudflare.com/careers/jobs/",
        tags=("communications", "marketing", "content", "security", "ai"),
        priority=78,
    ),
    _entry(
        "Plug and Play",
        "official-page",
        "https://www.plugandplaytechcenter.com/careers/",
        tags=("communications", "social media", "venture", "content"),
        priority=74,
    ),
    _entry(
        "Center for AI Safety",
        "lever-postings",
        "https://jobs.lever.co/aisafety",
        aliases=("cais", "center for ai safety"),
        tags=("ai", "policy", "communications", "operations", "research"),
        priority=66,
    ),
    _entry(
        "Center for Humane Technology",
        "lever-postings",
        "https://jobs.lever.co/humanetech",
        tags=("policy", "communications", "research", "public interest"),
        priority=60,
    ),
    _entry(
        "Chamber of Progress",
        "lever-postings",
        "https://jobs.lever.co/ChamberofProgress",
        tags=("policy", "communications", "public interest"),
        priority=58,
    ),
]


def _profile_terms(profile: CandidateProfile) -> set[str]:
    terms = normalize_list(
        profile.target_titles
        + profile.applied_titles
        + profile.applied_employers
        + profile.target_keywords
        + profile.skills
        + profile.preferred_domains
        + profile.notes
        + [profile.headline]
        + [item.title for item in profile.evidence]
        + [item.summary for item in profile.evidence]
    )
    tokenized = set()
    for term in terms:
        tokenized.add(term)
        tokenized.update(normalize_text(term).split())
    return {item for item in tokenized if item}


def _compact_key(value: str) -> str:
    return "".join(char for char in normalize_text(value) if char.isalnum())


def _normalize_employer_keys(profile: CandidateProfile) -> set[str]:
    return {_compact_key(name) for name in profile.applied_employers if _compact_key(name)}


def recommend_source_configs(profile: CandidateProfile, limit: int = 30) -> list[dict[str, str]]:
    profile_terms = _profile_terms(profile)
    employer_keys = _normalize_employer_keys(profile)
    scored_entries = []
    for entry in SOURCE_CATALOG:
        source_terms = set(entry.tags)
        source_terms.update(normalize_text(entry.source_name).split())
        source_terms.update(normalize_text(entry.employer_name).split())
        for alias in entry.employer_aliases:
            source_terms.update(normalize_text(alias).split())

        overlap = len(profile_terms & source_terms)
        exact_employer_match = any(
            _compact_key(candidate) == employer_key
            for candidate in (entry.employer_name, entry.source_name, *entry.employer_aliases)
            for employer_key in employer_keys
        )
        fuzzy_employer_match = bool(
            employer_keys
            and {_compact_key(candidate) for candidate in (entry.employer_name, entry.source_name, *entry.employer_aliases)}
            & employer_keys
        )
        source_kind_bonus = {
            "phenom-page": 14,
            "workday-board": 12,
            "ashby-board": 11,
            "greenhouse-board": 10,
            "official-page": 6,
            "lever-postings": 6,
        }.get(entry.source_kind, 0)
        score = entry.priority + (overlap * 12) + source_kind_bonus
        if exact_employer_match:
            score += 160
        elif fuzzy_employer_match:
            score += 110
        scored_entries.append((score, entry.priority, entry))

    scored_entries.sort(key=lambda item: (-item[0], -item[1], item[2].source_name.lower()))
    selected: list[SourceCatalogEntry] = []
    seen_urls = set()
    seen_employers: dict[str, int] = {}
    for _, _, entry in scored_entries:
        if entry.source_url in seen_urls:
            continue
        employer_key = _compact_key(entry.employer_name or entry.source_name)
        if seen_employers.get(employer_key, 0) >= 2:
            continue
        seen_urls.add(entry.source_url)
        seen_employers[employer_key] = seen_employers.get(employer_key, 0) + 1
        selected.append(entry)
        if len(selected) >= limit:
            break
    return [entry.to_config() for entry in selected]
