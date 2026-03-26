# Jobfinding Architecture and Product Plan

## 1. Architecture Overview

The product should be organized as a local-first ranking pipeline with clear boundaries between personal inputs, source ingestion, normalization, scoring, deduplication, and output.

Core layers:

1. Candidate profile layer
   - stores resume-derived facts, skills, projects, work samples, preferences, and daily updates
   - keeps personal inputs separate from the reusable public framework
2. Source ingestion layer
   - each source type has its own adapter
   - adapters only extract source-specific data and metadata
3. Normalization layer
   - converts raw source records into a shared opportunity schema
   - assigns source trust and parse quality metadata
4. Resolution and trust layer
   - resolves social discovery items to official or ATS pages when possible
   - promotes official pages as canonical when duplicates exist
5. Deduplication layer
   - merges the same opportunity found on multiple sources
6. Scoring layer
   - computes match and confidence separately
   - uses explicit dimensions, blockers, and reasons
7. Storage and output layer
   - saves normalized opportunities, rankings, and run history to SQLite
   - exports human-readable JSON and CSV

Recommended runtime split:

- CLI-first for local use
- optional FastAPI wrapper later for public/demo use

## 2. Repo Structure

```text
jobfinding/
  docs/
    architecture.md
  examples/
    profile.example.json
    opportunities.example.json
  private/
    profile.json
    opportunities/
  src/jobfinding/
    adapters/
      base.py
      local_json.py
      greenhouse.py
      lever.py
      workday.py
      fellowship_html.py
      linkedin_posts.py
      x_posts.py
    cli.py
    dedupe.py
    models.py
    normalization.py
    pipeline.py
    scoring.py
    storage.py
  tests/
    test_normalization.py
    test_scoring.py
    test_dedupe.py
    test_pipeline.py
  README.md
  pyproject.toml
```

Phase 1 only implements the public framework plus the local JSON adapter and core engine.

## 3. Data Schemas

### Candidate Profile

Fields:

- `name`
- `headline`
- `target_titles[]`
- `target_keywords[]`
- `skills[]`
- `preferred_domains[]`
- `location_preferences[]`
- `remote_ok`
- `work_authorizations[]`
- `years_experience`
- `notes[]`
- `evidence[]`

Evidence item fields:

- `id`
- `kind` (`resume_bullet`, `project`, `work_sample`, `daily_update`)
- `title`
- `summary`
- `skills[]`
- `domains[]`
- `impact_tags[]`

### Raw Opportunity

Adapter output before full normalization:

- `source_type`
- `source_name`
- `source_url`
- `source_id`
- `employer`
- `title`
- `description`
- `location`
- `remote_policy`
- `employment_type`
- `seniority`
- `required_skills[]`
- `preferred_skills[]`
- `domains[]`
- `work_authorization_required[]`
- `posted_at`

### Normalized Opportunity

Canonical fields:

- `opportunity_id`
- `canonical_url`
- `source_type`
- `source_name`
- `source_trust`
- `employer_name`
- `title`
- `title_normalized`
- `description`
- `location_raw`
- `location_normalized`
- `remote_policy`
- `employment_type`
- `seniority`
- `required_skills[]`
- `preferred_skills[]`
- `domains[]`
- `work_authorization_required[]`
- `posted_at`
- `fingerprint`
- `data_quality`

### Ranked Result

- `opportunity`
- `match_percent`
- `confidence_percent`
- `subscores`
- `hard_blockers[]`
- `soft_gaps[]`
- `reasons[]`
- `recommendation`

## 4. Scoring Rubric and Formula

Use explicit weighted dimensions:

- `role_alignment`: 25%
- `skill_alignment`: 35%
- `domain_alignment`: 10%
- `seniority_alignment`: 10%
- `logistics_alignment`: 10%
- `evidence_alignment`: 10%

Formula:

```text
match_percent =
  0.25 * role_alignment +
  0.35 * skill_alignment +
  0.10 * domain_alignment +
  0.10 * seniority_alignment +
  0.10 * logistics_alignment +
  0.10 * evidence_alignment
```

Dimension rules:

- role alignment
  - overlap between target titles/keywords and opportunity title/description
- skill alignment
  - heavy weight on required skill coverage
  - lighter weight on preferred skill coverage
- domain alignment
  - overlap between preferred domains and opportunity domain/mission
- seniority alignment
  - compare stated seniority against years of experience
- logistics alignment
  - remote/location/work authorization/employment-type fit
- evidence alignment
  - overlap between opportunity needs and concrete projects/work samples

Confidence is separate:

```text
confidence_percent =
  0.50 * source_trust +
  0.30 * field_completeness +
  0.20 * normalization_quality
```

Important rule:

- source trust affects confidence much more than match
- official sources rank as more trustworthy than social posts

Hard blockers:

- explicit work authorization mismatch
- explicit location requirement incompatible with profile
- other explicit must-have failures you choose to enforce

Soft gaps:

- missing required skills
- thin domain overlap
- slight seniority mismatch
- unclear logistics or incomplete fields

Recommendation defaults:

- `apply`: no hard blockers, match >= 75, confidence >= 60
- `save`: no hard blockers, match >= 55
- `skip`: otherwise

## 5. Source Adapter Plan

Phase 1:

- `local_json.py`
  - reads locally exported JSON records
  - keeps the rest of the pipeline testable without network scraping

Phase 2:

- official careers page HTML adapter
- ATS adapters for Greenhouse, Lever, Workday, Ashby
- fellowship page adapter for program pages and static application portals
- RSS/Atom or sitemap adapters where available

Phase 3:

- LinkedIn post discovery adapter
- X post discovery adapter
- email/newsletter ingestion adapter
- automatic resolution workflow that tries to locate the official page for a social lead

Adapter contract:

- read source-specific raw records
- preserve source metadata
- never own scoring logic
- hand off to normalization

## 6. Deduplication Strategy

Use a three-stage dedupe process:

1. Exact dedupe
   - same canonical URL or same source id
2. Fingerprint dedupe
   - normalized employer + normalized title + normalized location/remote policy
3. Near-duplicate merge
   - description similarity and skill overlap above threshold

Merge preference order:

1. official page
2. ATS page
3. fellowship page
4. aggregator
5. social discovery post

When duplicates merge:

- keep the highest-trust record as canonical
- fill missing fields from lower-trust records only when needed
- preserve source provenance for debugging

## 7. MVP Scope for Phase 1

Phase 1 should prove the core ranking engine before live crawling.

In scope:

- structured local profile file
- local JSON opportunity ingestion
- normalization into one schema
- explicit scoring with reasons and sub-scores
- separate confidence score
- blocker and gap detection
- trust-aware deduplication
- ranked JSON output
- SQLite persistence
- tests
- README and example files

Out of scope:

- resume parsing from PDF or DOCX
- LLM-based extraction
- live web scraping
- social discovery ingestion
- browser automation
- UI

## 8. Roadmap for Phases 2 and 3

### Phase 2

Goal: real opportunity ingestion from trusted sources.

- add official page and ATS adapters
- add scheduling for recurring local runs
- add richer normalization for compensation, deadlines, and mission tags
- add CSV export and review workflow
- add configurable weighting profiles
- add profile update ingestion from daily notes

### Phase 3

Goal: broader discovery while preserving precision.

- add LinkedIn and X discovery adapters
- resolve social posts to official pages when possible
- add evidence-backed LLM assist for extraction or ranking explanations
- add feedback loop from actual applications and outcomes
- add optional lightweight web UI
- package the project for public GitHub reuse with clear private/public templates

