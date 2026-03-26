from __future__ import annotations

import re
from collections import Counter

from jobfinding.models import CandidateProfile, NormalizedOpportunity
from jobfinding.normalization import normalize_text


POSITIVE_TITLE_FAMILIES = {
    "content designer": ("content designer", "ux writer", "content design"),
    "content strategist": ("content strategist", "technical content strategist", "digital content strategist"),
    "communications": ("communications", "communication", "public relations", "pr specialist"),
    "product communications": ("product comms", "product communications", "policy communications"),
    "writer": ("content writer", "technical writer", "thought leadership writer", "copywriter", "news writer"),
    "reporter": ("reporter", "correspondent", "journalist"),
    "editorial": ("editorial", "editor", "help center", "news production"),
    "marketing": ("content marketing", "product marketing", "brand marketer", "creative strategist", "social media"),
    "operations": ("content operations", "product operations", "operations project", "program manager", "operations analyst"),
    "policy": ("policy specialist", "policy communications", "policy reporter"),
    "localization": ("localization", "translation editor"),
    "ai builder": (
        "ai builder",
        "genai builder",
        "llm builder",
        "ai workflow builder",
        "ai product builder",
        "technical evangelist",
    ),
}

POSITIVE_FUNCTION_TERMS = {
    "content",
    "writer",
    "writing",
    "communications",
    "communication",
    "editorial",
    "editor",
    "reporter",
    "journalist",
    "journalism",
    "strategist",
    "marketing",
    "copywriter",
    "policy",
    "adoption",
    "evangelist",
    "localization",
    "translation",
    "social",
    "media",
    "pr",
    "builder",
    "genai",
    "llm",
    "workflow",
    "automation",
    "prompt",
}

STRONG_NEGATIVE_TITLE_TERMS = {
    "engineer",
    "scientist",
    "developer",
    "architect",
    "account executive",
    "sales",
    "recruiter",
}

SENIORITY_NEGATIVE_TITLE_TERMS = {
    "chief",
    "director",
    "vice president",
    "vp",
    "head of",
}

US_STATE_NAMES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut",
    "delaware", "district of columbia", "florida", "georgia", "hawaii", "idaho", "illinois",
    "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts",
    "michigan", "minnesota", "mississippi", "missouri", "montana", "nebraska", "nevada",
    "new hampshire", "new jersey", "new mexico", "new york", "north carolina", "north dakota",
    "ohio", "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina", "south dakota",
    "tennessee", "texas", "utah", "vermont", "virginia", "washington", "west virginia", "wisconsin", "wyoming",
}

US_CITY_HINTS = {
    "san francisco", "mountain view", "new york", "san jose", "seattle", "berkeley", "los angeles",
    "san bruno", "boston", "austin", "chicago", "washington", "oakland",
}

US_STATE_ABBREVIATIONS = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "dc", "de", "fl", "ga", "hi", "ia", "id", "il", "ks",
    "ky", "la", "ma", "md", "mi", "mn", "mo", "ms", "mt", "nc", "nd", "ne", "nh", "nj", "nm", "nv",
    "ny", "oh", "ok", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "va", "vt", "wa", "wi", "wv", "wy",
}

NON_US_LOCATION_HINTS = {
    "british columbia", "canada", "mexico", "mexico city", "london", "uk", "united kingdom",
    "saudi arabia", "riyadh", "china", "singapore", "india", "dublin", "ireland", "germany",
    "netherlands", "australia", "new zealand", "tokyo", "japan", "hong kong",
}


def _compact_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def parse_application_history_entries(text: str) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip().strip('"')
        if not line:
            continue
        parts = [part.strip().strip('"') for part in line.split("\t") if part.strip()]
        if len(parts) >= 3:
            employer = parts[0].strip()
            title = parts[-1].strip()
            if employer and title:
                entries.append((employer, title))
            continue
        date_match = re.search(r"\b\d{1,2}/\d{1,2}/\d{4}\b", line)
        if date_match:
            employer = line[: date_match.start()].strip(" \t-\"")
            title = line[date_match.end() :].strip(" \t-\"")
            if employer and title:
                entries.append((employer, title))
    return entries


def parse_application_history_titles(text: str) -> list[str]:
    return [title for _, title in parse_application_history_entries(text)]


def parse_application_history_employers(text: str) -> list[str]:
    employers = []
    seen = set()
    for employer, _ in parse_application_history_entries(text):
        key = _compact_key(employer)
        if employer and key and key not in seen:
            employers.append(employer)
            seen.add(key)
    return employers


def infer_applied_title_preferences(text: str) -> tuple[list[str], list[str], list[str], list[str]]:
    entries = parse_application_history_entries(text)
    titles = [title for _, title in entries]
    employers = []
    seen_employers = set()
    for employer, _ in entries:
        key = _compact_key(employer)
        if key and key not in seen_employers:
            employers.append(employer)
            seen_employers.add(key)
    family_counter = Counter()
    keyword_counter = Counter()

    for title in titles:
        lowered = normalize_text(title)
        for family, phrases in POSITIVE_TITLE_FAMILIES.items():
            if any(phrase in lowered for phrase in phrases):
                family_counter[family] += 1
        for token in re.findall(r"[a-z0-9]+", lowered):
            if token in POSITIVE_FUNCTION_TERMS:
                keyword_counter[token] += 1

    preferred_families = [item for item, _ in family_counter.most_common(8)]
    preferred_keywords = [item for item, _ in keyword_counter.most_common(12)]
    return titles, employers, preferred_families, preferred_keywords


def derive_title_filters(profile: CandidateProfile) -> tuple[set[str], set[str], set[str]]:
    learned_phrases = set()
    for title in profile.applied_titles + profile.target_titles:
        lowered = normalize_text(title)
        for family, phrases in POSITIVE_TITLE_FAMILIES.items():
            if any(phrase in lowered for phrase in phrases):
                learned_phrases.add(family)
                for phrase in phrases:
                    learned_phrases.add(normalize_text(phrase))

    positive_terms = set(POSITIVE_FUNCTION_TERMS)
    positive_phrases = {
        normalize_text(title) for title in profile.applied_titles + profile.target_titles if title.strip()
    } | learned_phrases
    negative_terms = {term for term in STRONG_NEGATIVE_TITLE_TERMS if term not in positive_phrases}
    return positive_terms, positive_phrases, negative_terms


def title_prefilter(profile: CandidateProfile, opportunity: NormalizedOpportunity) -> tuple[bool, str | None]:
    title = normalize_text(opportunity.title)
    positive_terms, positive_phrases, negative_terms = derive_title_filters(profile)
    title_tokens = set(re.findall(r"[a-z0-9]+", title))

    exact_positive_phrase = any(phrase and phrase in title for phrase in positive_phrases)
    positive_overlap = title_tokens & positive_terms
    negative_hit = any(term in title for term in negative_terms)
    seniority_hit = any(term in title for term in SENIORITY_NEGATIVE_TITLE_TERMS)

    if negative_hit and not exact_positive_phrase:
        return False, "Title looks like a different function family than your past applications."
    if seniority_hit and profile.years_experience < 5 and not exact_positive_phrase:
        return False, "Title looks materially more senior than your target application pattern."
    if not exact_positive_phrase and not positive_overlap:
        return False, "Title does not match the function families in your applied-job history."
    return True, None


def _looks_us_based(opportunity: NormalizedOpportunity) -> bool:
    location_text = (opportunity.location_raw or "").lower()
    if location_text:
        if any(hint in location_text for hint in NON_US_LOCATION_HINTS):
            return False
        if any(phrase in location_text for phrase in {"united states", "usa", "u.s.", "u.s", "us-based", "remote us", "us remote"}):
            return True
        if any(state in location_text for state in US_STATE_NAMES):
            return True
        if any(city in location_text for city in US_CITY_HINTS):
            return True
        if re.search(r",\s*(" + "|".join(sorted(US_STATE_ABBREVIATIONS)) + r")\b", location_text):
            return True
        if "remote" in location_text or "anywhere" in location_text:
            text = " ".join(
                part for part in [opportunity.description, opportunity.title] if part
            ).lower()
            if any(phrase in text for phrase in {"united states", "usa", "u.s.", "u.s", "us-based", "remote us", "us remote"}):
                return True
        return False

    text = " ".join(part for part in [opportunity.description, opportunity.title] if part).lower()
    if any(phrase in text for phrase in {"united states", "usa", "u.s.", "u.s", "us-based", "remote us", "us remote"}):
        return True
    if any(state in text for state in US_STATE_NAMES):
        return True
    if any(city in text for city in US_CITY_HINTS):
        return True
    if re.search(r",\s*(" + "|".join(sorted(US_STATE_ABBREVIATIONS)) + r")\b", text):
        return True
    return False


def location_prefilter(profile: CandidateProfile, opportunity: NormalizedOpportunity) -> tuple[bool, str | None]:
    wants_us_only = any(
        normalize_text(item) in {"united states", "us", "usa", "u.s.", "u.s", "us only"}
        for item in profile.location_preferences
    )
    if not wants_us_only:
        return True, None
    if _looks_us_based(opportunity):
        return True, None
    return False, "Role is not clearly based in the United States."
