# Jobfinding

`jobfinding` is a local-first Python toolkit for ranking jobs and fellowships against a structured candidate profile. The repository is designed so the public framework can live on GitHub while personal data stays in an ignored `private/` directory.

## Phase 1 MVP

Phase 1 implements:

- structured profile ingestion from local JSON
- local opportunity ingestion from adapter-friendly JSON
- normalization into a single schema
- explainable scoring with sub-scores and reasons
- separate confidence scoring
- hard blockers, soft gaps, and recommendation output
- near-duplicate consolidation with source trust preference
- SQLite persistence for ranked results
- tests for scoring, normalization, deduplication, and pipeline ranking

Phase 1 intentionally does not include live scraping, browser automation, LLM parsing of resumes, or social-source discovery. Those are planned for later phases.

## Phase 2A Web App

The repo now includes a standard-library local web app for:

- pasting your resume, work sample, and daily update into a browser form
- uploading resume and work-sample files alongside pasted text
- saving your structured profile locally under `private/app/`
- registering live ATS sources and fallback local JSON sources
- rerunning the matcher every 4 hours while the app is running
- reviewing a dashboard with ranked roles, blockers, gaps, apply links, estimated success rate, and resume suggestions

The intake UI is split into three low-pressure modes:

- `Upload Resume`: replace or refresh the resume file only
- `Quick Update`: add a small update without reopening the full profile
- `Edit Details`: adjust structured targets, skills, and preferences

This is still local-first. The monitor can now fetch live Greenhouse and Lever boards directly, while local JSON remains a fallback test path. Generic official career pages and social discovery are still next-phase work.

## Repo Layout

- `src/jobfinding/`: application package
- `tests/`: unit tests
- `examples/`: public example inputs
- `docs/`: architecture, schema, and roadmap notes
- `private/`: ignored by git; put your real profile and source exports here

## Quick Start

Create a virtual environment if you want one, then run:

```bash
python3 -m unittest discover -s tests
PYTHONPATH=src python3 -m jobfinding.cli run \
  --profile examples/profile.example.json \
  --sources examples/opportunities.example.json \
  --output out/results.json \
  --database out/jobfinding.db
```

The command writes ranked results to `out/results.json` and stores the same run in SQLite if `--database` is provided.

To launch the web app:

```bash
PYTHONPATH=src python3 -m jobfinding.web --host 127.0.0.1 --port 8000 --root .
```

Then open `http://127.0.0.1:8000`.

The built-in scheduler runs every 4 hours by default:

```bash
PYTHONPATH=src python3 -m jobfinding.web --host 127.0.0.1 --port 8000 --root . --interval-hours 4
```

Important:

- the scheduler only runs while the web process is active
- `Apply` is a one-click jump to the canonical application page, not a fragile auto-submit bot
- LinkedIn and other social sources are meant for discovery; resolve to official pages when possible
- PDF uploads are stored immediately; automatic PDF text extraction uses `pypdf`
- live source support currently includes `greenhouse-board` and `lever-postings`

## Input Files

### Profile JSON

Use the public example as a template:

- `examples/profile.example.json`

The profile contains:

- target roles and keywords
- location and remote preferences
- work authorization
- years of experience
- skills and preferred domains
- evidence items from projects, work samples, and resume bullets
- daily notes or updates

### Opportunity JSON

Use:

- `examples/opportunities.example.json`

Each record represents one source document before normalization. Phase 1 expects the source data to be exported locally, which keeps the MVP deterministic and easy to test.

## Privacy and Public Sharing

Put personal files in `private/`, for example:

```text
private/
  profile.json
  opportunities/
    official_roles.json
    fellowship_roles.json
```

That directory is ignored in `.gitignore`. Public example files stay under `examples/`.

The web app stores its local state here:

```text
private/app/
  profile/profile.json
  profile/documents.json
  sources/*.json
  output/latest_results.json
  output/jobfinding.db
  state.json
```

Live source registrations are stored as `*.source.json` files under `private/app/sources/`.

## Scoring Model

The match score is a weighted blend of explicit dimensions:

- role alignment
- skill alignment
- domain alignment
- seniority alignment
- logistics alignment
- evidence alignment

Confidence is separate and reflects:

- source trust
- field completeness
- normalization quality

The output includes:

- `match_percent`
- `confidence_percent`
- `subscores`
- `hard_blockers`
- `soft_gaps`
- `reasons`
- `recommendation`

## Customization

To adapt this for your own search:

1. Replace the example profile with your own structured profile in `private/profile.json`.
2. Export opportunity data from trusted sources into local JSON files.
3. Or use the web app to paste your resume, work sample, and daily updates into `private/app/profile/`.
4. Register one or more source exports through the web dashboard.
5. Add or customize adapters under `src/jobfinding/adapters/`.
6. Tune weights and blocker logic in `src/jobfinding/scoring.py`.

## Next Phases

The roadmap is documented in:

- `docs/architecture.md`
