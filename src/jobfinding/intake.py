from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jobfinding.config import AppPaths
from jobfinding.role_preferences import infer_applied_title_preferences


SKILL_HINTS = {
    "python": "python",
    "sql": "sql",
    "excel": "excel",
    "data analysis": "data analysis",
    "data structuring": "data structuring",
    "pattern identification": "pattern identification",
    "cross-source verification": "cross-source verification",
    "workflow design": "workflow design",
    "technical explanation": "technical explanation",
    "cross-functional alignment": "cross-functional alignment",
    "research": "research",
    "policy": "policy analysis",
    "reporting": "reporting",
    "journalism": "journalism",
    "communications": "research communications",
}

DOMAIN_HINTS = {
    "ai research": "ai research",
    "foundation models": "ai research",
    "multimodal": "ai research",
    "robotics": "robotics",
    "housing": "housing policy",
    "governance": "governance",
    "local government": "governance",
    "policy": "public policy",
    "public decision-making": "public policy",
    "neuroscience": "neuroscience",
    "semiconductors": "semiconductors",
    "journalism": "journalism",
    "public data": "civic tech",
    "geospatial": "civic tech",
}

TITLE_HINTS = {
    "policy reporter": "policy analyst",
    "talent strategist": "talent strategist",
    "science writer": "research communications",
    "research communications": "research communications",
    "tech reporter": "research analyst",
    "journalism": "research associate",
    "decision-support": "research associate",
}

KEYWORD_HINTS = {
    "ai": "ai",
    "research": "research",
    "policy": "policy",
    "housing": "housing",
    "governance": "governance",
    "journalism": "journalism",
    "data": "data",
    "semiconductors": "semiconductors",
    "communications": "communications",
    "reporting": "reporting",
}


def _split_lines(value: str) -> list[str]:
    separators_normalized = value.replace(",", "\n")
    items = [item.strip() for item in separators_normalized.splitlines()]
    return [item for item in items if item]


def _slugify(value: str) -> str:
    lowered = "".join(char.lower() if char.isalnum() else "-" for char in value.strip())
    parts = [part for part in lowered.split("-") if part]
    return "-".join(parts) or "source"


def _safe_filename(value: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip(".-")
    return cleaned or fallback


def _decode_text_bytes(content: bytes) -> str:
    for encoding in ("utf-8", "utf-16", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="ignore")


def _normalize_for_match(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _compact_for_match(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _contains_phrase(text: str, phrase: str) -> bool:
    normalized_text = _normalize_for_match(text)
    compact_text = _compact_for_match(text)
    normalized_phrase = _normalize_for_match(phrase)
    compact_phrase = _compact_for_match(phrase)
    return normalized_phrase in normalized_text or compact_phrase in compact_text


def _merge_unique(existing_values: list[str], inferred_values: list[str]) -> list[str]:
    merged = []
    seen = set()
    for value in existing_values + inferred_values:
        item = value.strip()
        lowered = item.lower()
        if item and lowered not in seen:
            merged.append(item)
            seen.add(lowered)
    return merged


def _extract_inferred_values(text: str, hints: dict[str, str], limit: int = 8) -> list[str]:
    matches = []
    for phrase, label in hints.items():
        if _contains_phrase(text, phrase):
            matches.append(label)
    return _merge_unique([], matches)[:limit]


def _extract_years_experience(text: str) -> float | None:
    normalized = text.replace("–", "-").replace("—", "-")
    experience_section = normalized
    if "Experience" in normalized and "Education" in normalized:
        experience_section = normalized.split("Experience", 1)[1].split("Education", 1)[0]
    years = [int(item) for item in re.findall(r"\b20\d{2}\b", experience_section)]
    if not years:
        return None
    current_year = 2026
    earliest = min(years)
    latest = current_year if "Present" in experience_section or "present" in experience_section else max(years)
    return float(max(0, min(15, latest - earliest)))


def _infer_profile_fields(
    resume_text: str,
    work_sample_text: str,
    daily_update_text: str,
    application_history_text: str,
    existing_profile: dict[str, Any],
    form: dict[str, str],
) -> dict[str, Any]:
    combined_text = "\n".join(
        item
        for item in [resume_text, work_sample_text, daily_update_text, application_history_text]
        if item.strip()
    )
    if not combined_text.strip():
        return {}

    inferred_skills = _extract_inferred_values(combined_text, SKILL_HINTS)
    inferred_domains = _extract_inferred_values(combined_text, DOMAIN_HINTS)
    inferred_titles = _extract_inferred_values(combined_text, TITLE_HINTS, limit=5)
    inferred_keywords = _extract_inferred_values(combined_text, KEYWORD_HINTS, limit=10)
    inferred_years = _extract_years_experience(resume_text)
    applied_titles, applied_employers, applied_families, applied_keywords = infer_applied_title_preferences(
        application_history_text
    )

    payload: dict[str, Any] = {}
    if not form.get("headline", "").strip() and not existing_profile.get("headline") and inferred_titles:
        payload["headline"] = inferred_titles[0].title()
    if not form.get("target_titles", "").strip():
        payload["target_titles"] = _merge_unique(
            list(existing_profile.get("target_titles", []) or []),
            inferred_titles + applied_families,
        )
    if not form.get("target_keywords", "").strip():
        payload["target_keywords"] = _merge_unique(
            list(existing_profile.get("target_keywords", []) or []),
            inferred_keywords + applied_keywords,
        )
    if not form.get("skills", "").strip():
        payload["skills"] = _merge_unique(
            list(existing_profile.get("skills", []) or []),
            inferred_skills,
        )
    if not form.get("preferred_domains", "").strip():
        payload["preferred_domains"] = _merge_unique(
            list(existing_profile.get("preferred_domains", []) or []),
            inferred_domains,
        )
    if not form.get("years_experience", "").strip() and not existing_profile.get("years_experience"):
        if inferred_years is not None:
            payload["years_experience"] = inferred_years
    payload["applied_titles"] = _merge_unique(
        list(existing_profile.get("applied_titles", []) or []),
        applied_titles,
    )
    payload["applied_employers"] = _merge_unique(
        list(existing_profile.get("applied_employers", []) or []),
        applied_employers,
    )
    return payload


def _normalize_live_source_url(source_kind: str, source_url: str) -> str:
    raw = source_url.strip()
    if not raw:
        raise ValueError("Enter a Greenhouse or Lever board URL.")
    if "<" in raw or ">" in raw:
        raise ValueError("Replace placeholder text with a real company board URL.")

    kind = source_kind.strip()
    if kind == "greenhouse-board":
        if "://" not in raw:
            raw = f"https://boards.greenhouse.io/{raw.strip('/')}"
        parsed = urlparse(raw)
        token = ""
        if "boards.greenhouse.io" in parsed.netloc:
            parts = [part for part in parsed.path.split("/") if part]
            token = parts[0] if parts else ""
        elif "boards-api.greenhouse.io" in parsed.netloc:
            parts = [part for part in parsed.path.split("/") if part]
            if "boards" in parts:
                index = parts.index("boards")
                if index + 1 < len(parts):
                    token = parts[index + 1]
        if not token:
            raise ValueError("Greenhouse source must look like https://boards.greenhouse.io/company.")
        return f"https://boards.greenhouse.io/{token}"

    if kind == "lever-postings":
        if "://" not in raw:
            raw = f"https://jobs.lever.co/{raw.strip('/')}"
        parsed = urlparse(raw)
        site = ""
        if "jobs.lever.co" in parsed.netloc:
            parts = [part for part in parsed.path.split("/") if part]
            site = parts[0] if parts else ""
        elif "api.lever.co" in parsed.netloc:
            parts = [part for part in parsed.path.split("/") if part]
            if "postings" in parts:
                index = parts.index("postings")
                if index + 1 < len(parts):
                    site = parts[index + 1]
        if not site:
            raise ValueError("Lever source must look like https://jobs.lever.co/company.")
        return f"https://jobs.lever.co/{site}"

    if kind == "ashby-board":
        if "://" not in raw:
            raw = f"https://jobs.ashbyhq.com/{raw.strip('/')}"
        parsed = urlparse(raw)
        if "jobs.ashbyhq.com" not in parsed.netloc:
            raise ValueError("Ashby source must look like https://jobs.ashbyhq.com/company.")
        parts = [part for part in parsed.path.split("/") if part]
        if not parts:
            raise ValueError("Ashby source must look like https://jobs.ashbyhq.com/company.")
        return f"https://jobs.ashbyhq.com/{parts[0]}"

    if kind == "official-page":
        if "://" not in raw:
            raw = f"https://{raw.strip('/')}"
        parsed = urlparse(raw)
        if not parsed.scheme.startswith("http") or not parsed.netloc:
            raise ValueError("Official page source must be a valid HTTPS URL.")
        return raw.rstrip("/")

    if kind == "workday-board":
        if "://" not in raw:
            raw = f"https://{raw.strip('/')}"
        parsed = urlparse(raw)
        if "myworkdayjobs.com" not in parsed.netloc:
            raise ValueError("Workday source must look like https://company.wdX.myworkdayjobs.com/site.")
        return raw.rstrip("/")

    if kind == "phenom-page":
        if "://" not in raw:
            raw = f"https://{raw.strip('/')}"
        parsed = urlparse(raw)
        if not parsed.scheme.startswith("http") or not parsed.netloc:
            raise ValueError("Phenom source must be a valid HTTPS careers search URL.")
        return raw.rstrip("/")

    raise ValueError(f"Unsupported live source kind: {kind or 'unknown'}")


def validate_live_source(source_kind: str, source_url: str) -> tuple[bool, str | None, str | None]:
    try:
        normalized = _normalize_live_source_url(source_kind, source_url)
    except ValueError as exc:
        return False, None, str(exc)
    return True, normalized, None


def load_saved_payloads(paths: AppPaths) -> tuple[dict[str, Any], dict[str, Any]]:
    profile = {}
    documents = {}
    if paths.profile_path.exists():
        profile = json.loads(paths.profile_path.read_text(encoding="utf-8"))
    if paths.documents_path.exists():
        documents = json.loads(paths.documents_path.read_text(encoding="utf-8"))
    return profile, documents


def _source_config_path(paths: AppPaths, slug: str) -> Path:
    return paths.sources_dir / f"{slug}.source.json"


def _extract_pdf_text(content: bytes) -> tuple[str, str | None]:
    try:
        from pypdf import PdfReader
    except ModuleNotFoundError:
        return "", "PDF upload saved, but text extraction requires installing `pypdf`."

    import io

    try:
        reader = PdfReader(io.BytesIO(content))
        text = "\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()
    except Exception as exc:
        return "", f"PDF upload saved, but extraction failed: {exc}"
    if not text:
        return "", "PDF upload saved, but no extractable text was found."
    return text, None


def _store_upload(paths: AppPaths, field_name: str, upload: dict[str, Any]) -> dict[str, Any]:
    filename = _safe_filename(upload.get("filename", ""), f"{field_name}.bin")
    destination = paths.uploads_dir / f"{field_name}-{filename}"
    content = upload.get("content", b"")
    destination.write_bytes(content)
    content_type = str(upload.get("content_type", "") or "")
    extracted_text = ""
    warning = None

    lower_name = filename.lower()
    if lower_name.endswith(".pdf") or content_type == "application/pdf":
        extracted_text, warning = _extract_pdf_text(content)
    else:
        extracted_text = _decode_text_bytes(content).strip()

    return {
        "field_name": field_name,
        "filename": filename,
        "content_type": content_type,
        "saved_path": str(destination),
        "text": extracted_text.strip(),
        "warning": warning,
    }


def build_profile_payload(
    form: dict[str, str],
    uploaded_documents: dict[str, dict[str, Any]] | None = None,
    existing_profile: dict[str, Any] | None = None,
    existing_documents: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    uploaded_documents = uploaded_documents or {}
    existing_profile = existing_profile or {}
    existing_documents = existing_documents or {}
    resume_upload = uploaded_documents.get("resume_file", {})
    work_sample_upload = uploaded_documents.get("work_sample_file", {})
    intake_mode = form.get("intake_mode", "edit_profile")

    def merged_string(field_name: str, existing_value: str = "") -> str:
        value = form.get(field_name, "").strip()
        if value:
            return value
        return str(existing_value or "")

    def merged_lines(field_name: str, existing_values: list[str] | None = None) -> list[str]:
        raw_value = form.get(field_name, "")
        if raw_value.strip():
            return _split_lines(raw_value)
        return list(existing_values or [])

    existing_resume_text = str(existing_documents.get("resume_text", "") or "")
    existing_work_sample_text = str(existing_documents.get("work_sample_text", "") or "")
    existing_daily_update_text = str(existing_documents.get("daily_update_text", "") or "")
    existing_daily_history = list(existing_documents.get("daily_updates_history", []) or [])
    existing_application_history_text = str(existing_documents.get("application_history_text", "") or "")

    resume_text = existing_resume_text
    if form.get("resume_text", "").strip():
        resume_text = form["resume_text"].strip()
    elif resume_upload.get("text", "").strip():
        resume_text = resume_upload["text"].strip()

    work_sample_text = existing_work_sample_text
    if form.get("work_sample_text", "").strip():
        work_sample_text = form["work_sample_text"].strip()
    elif work_sample_upload.get("text", "").strip():
        work_sample_text = work_sample_upload["text"].strip()

    daily_update_text = form.get("daily_update_text", "").strip() or existing_daily_update_text
    if form.get("daily_update_text", "").strip():
        existing_daily_history.append(form["daily_update_text"].strip())
    application_history_text = (
        form.get("application_history_text", "").strip() or existing_application_history_text
    )

    inferred_profile = _infer_profile_fields(
        resume_text,
        work_sample_text,
        daily_update_text,
        application_history_text,
        existing_profile,
        form,
    )

    skills = merged_lines(
        "skills",
        inferred_profile.get("skills", existing_profile.get("skills", [])),
    )
    domains = merged_lines(
        "preferred_domains",
        inferred_profile.get("preferred_domains", existing_profile.get("preferred_domains", [])),
    )
    notes = merged_lines("notes", existing_profile.get("notes", []))
    evidence = []
    warnings = [item["warning"] for item in uploaded_documents.values() if item.get("warning")]

    if intake_mode == "quick_update" and form.get("daily_update_text", "").strip():
        update_note = f"Latest update: {form['daily_update_text'].strip()}"
        if update_note not in notes:
            notes.append(update_note)

    if resume_text:
        evidence.append(
            {
                "id": "resume-text",
                "kind": "resume_bullet",
                "title": "Resume narrative",
                "summary": resume_text,
                "skills": skills,
                "domains": domains,
                "impact_tags": ["resume"],
            }
        )
    if work_sample_text:
        evidence.append(
            {
                "id": "work-sample-text",
                "kind": "work_sample",
                "title": form.get("work_sample_title", "Primary work sample").strip()
                or "Primary work sample",
                "summary": work_sample_text,
                "skills": skills,
                "domains": domains,
                "impact_tags": ["work-sample"],
            }
        )
    if daily_update_text:
        evidence.append(
            {
                "id": "daily-update-text",
                "kind": "daily_update",
                "title": "Latest job search update",
                "summary": daily_update_text,
                "skills": skills,
                "domains": domains,
                "impact_tags": ["daily-update"],
            }
        )

    profile_payload = {
        "name": merged_string("name", existing_profile.get("name", "")),
        "headline": merged_string(
            "headline",
            inferred_profile.get("headline", existing_profile.get("headline", "")),
        ),
        "target_titles": merged_lines(
            "target_titles",
            inferred_profile.get("target_titles", existing_profile.get("target_titles", [])),
        ),
        "applied_titles": list(inferred_profile.get("applied_titles", existing_profile.get("applied_titles", []))),
        "applied_employers": list(
            inferred_profile.get("applied_employers", existing_profile.get("applied_employers", []))
        ),
        "target_keywords": merged_lines(
            "target_keywords",
            inferred_profile.get("target_keywords", existing_profile.get("target_keywords", [])),
        ),
        "skills": skills,
        "preferred_domains": domains,
        "location_preferences": merged_lines(
            "location_preferences", existing_profile.get("location_preferences", [])
        ),
        "remote_ok": (
            form.get("remote_ok", "off") == "on"
            if form.get("remote_ok_present") == "1"
            else bool(existing_profile.get("remote_ok", True))
        ),
        "work_authorizations": merged_lines(
            "work_authorizations", existing_profile.get("work_authorizations", [])
        ),
        "years_experience": float(
            form.get("years_experience", "").strip()
            or inferred_profile.get("years_experience", existing_profile.get("years_experience", 0))
            or 0
        ),
        "notes": notes,
        "evidence": evidence,
    }
    documents_payload = {
        "resume_text": resume_text,
        "work_sample_title": merged_string(
            "work_sample_title", existing_documents.get("work_sample_title", "")
        ),
        "work_sample_text": work_sample_text,
        "daily_update_text": daily_update_text,
        "daily_updates_history": existing_daily_history,
        "application_history_text": application_history_text,
        "uploads": {
            key: {
                "filename": value.get("filename", ""),
                "content_type": value.get("content_type", ""),
                "saved_path": value.get("saved_path", ""),
                "warning": value.get("warning"),
            }
            for key, value in uploaded_documents.items()
        },
    }
    return profile_payload, documents_payload, warnings


def save_profile_submission(
    paths: AppPaths,
    form: dict[str, str],
    files: dict[str, dict[str, Any]] | None = None,
) -> list[str]:
    paths.ensure()
    existing_profile, existing_documents = load_saved_payloads(paths)
    uploaded_documents = {}
    for field_name, upload in (files or {}).items():
        if upload.get("content"):
            uploaded_documents[field_name] = _store_upload(paths, field_name, upload)
    profile_payload, documents_payload, warnings = build_profile_payload(
        form,
        uploaded_documents,
        existing_profile,
        existing_documents,
    )
    documents_payload["uploads"] = {
        **existing_documents.get("uploads", {}),
        **documents_payload.get("uploads", {}),
    }
    paths.profile_path.write_text(json.dumps(profile_payload, indent=2), encoding="utf-8")
    paths.documents_path.write_text(json.dumps(documents_payload, indent=2), encoding="utf-8")
    return warnings


def load_profile_submission(paths: AppPaths) -> dict[str, Any]:
    profile, documents = load_saved_payloads(paths)
    if not profile and not documents:
        return {}
    return {
        "name": profile.get("name", ""),
        "headline": profile.get("headline", ""),
        "target_titles": "\n".join(profile.get("target_titles", [])),
        "target_keywords": "\n".join(profile.get("target_keywords", [])),
        "skills": "\n".join(profile.get("skills", [])),
        "preferred_domains": "\n".join(profile.get("preferred_domains", [])),
        "location_preferences": "\n".join(profile.get("location_preferences", [])),
        "work_authorizations": "\n".join(profile.get("work_authorizations", [])),
        "years_experience": profile.get("years_experience", 0),
        "notes": "\n".join(profile.get("notes", [])),
        "remote_ok": bool(profile.get("remote_ok", True)),
        "resume_text": documents.get("resume_text", ""),
        "resume_upload_name": documents.get("uploads", {}).get("resume_file", {}).get("filename", ""),
        "work_sample_title": documents.get("work_sample_title", ""),
        "work_sample_text": documents.get("work_sample_text", ""),
        "work_sample_upload_name": documents.get("uploads", {}).get("work_sample_file", {}).get("filename", ""),
        "daily_update_text": documents.get("daily_update_text", ""),
        "daily_updates_history": list(documents.get("daily_updates_history", []) or []),
        "application_history_text": documents.get("application_history_text", ""),
        "upload_warnings": [
            item["warning"]
            for item in documents.get("uploads", {}).values()
            if item.get("warning")
        ],
    }


def save_source_submission(
    paths: AppPaths, source_name: str, source_kind: str, source_payload_text: str
) -> Path:
    paths.ensure()
    slug = _slugify(source_name)
    payload = json.loads(source_payload_text)
    if not isinstance(payload, list):
        raise ValueError("Source JSON must be a list of opportunity objects.")
    file_path = paths.sources_dir / f"{slug}.data.json"
    source_config = {
        "source_name": source_name.strip(),
        "source_kind": source_kind.strip() or "local-json",
        "source_mode": "local_json",
        "record_count": len(payload),
        "data_path": str(file_path),
    }
    file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    _source_config_path(paths, slug).write_text(json.dumps(source_config, indent=2), encoding="utf-8")
    return file_path


def save_live_source_submission(
    paths: AppPaths, source_name: str, source_kind: str, source_url: str
) -> Path:
    paths.ensure()
    normalized_url = _normalize_live_source_url(source_kind, source_url)
    slug = _slugify(source_name or normalized_url)
    source_config = {
        "source_name": source_name.strip() or normalized_url.strip(),
        "source_kind": source_kind.strip(),
        "source_mode": "live",
        "source_url": normalized_url,
        "record_count": 0,
    }
    config_path = _source_config_path(paths, slug)
    config_path.write_text(json.dumps(source_config, indent=2), encoding="utf-8")
    return config_path


def delete_registered_source(paths: AppPaths, source_slug: str) -> None:
    config_path = _source_config_path(paths, source_slug)
    if not config_path.exists():
        return
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    data_path = payload.get("data_path", "")
    if data_path:
        candidate = Path(data_path)
        if candidate.exists():
            candidate.unlink()
    config_path.unlink()


def list_registered_source_configs(paths: AppPaths) -> list[dict[str, Any]]:
    if not paths.sources_dir.exists():
        return []
    configs = []
    for config_path in sorted(paths.sources_dir.glob("*.source.json")):
        payload = json.loads(config_path.read_text(encoding="utf-8"))
        payload["config_path"] = str(config_path)
        if payload.get("source_mode") == "live":
            is_valid, normalized_url, error = validate_live_source(
                payload.get("source_kind", ""),
                payload.get("source_url", ""),
            )
            payload["source_valid"] = is_valid
            payload["source_error"] = error
            if normalized_url:
                payload["source_url"] = normalized_url
        else:
            payload["source_valid"] = True
            payload["source_error"] = None
        configs.append(payload)
    return configs


def list_registered_sources(paths: AppPaths) -> list[dict[str, Any]]:
    sources = []
    for config in list_registered_source_configs(paths):
        if config.get("source_mode") == "live":
            is_valid, normalized_url, error = validate_live_source(
                config.get("source_kind", ""),
                config.get("source_url", ""),
            )
            sources.append(
                {
                    "file_path": normalized_url or config.get("source_url", ""),
                    "file_name": normalized_url or config.get("source_url", ""),
                    "source_name": config.get("source_name", "Live source"),
                    "source_kind": config.get("source_kind", "live"),
                    "record_count": config.get("record_count", 0),
                    "source_mode": "live",
                    "source_slug": Path(config["config_path"]).name.replace(".source.json", ""),
                    "source_valid": is_valid,
                    "source_error": error,
                }
            )
        else:
            data_path = config.get("data_path", "")
            sources.append(
                {
                    "file_path": data_path,
                    "file_name": Path(data_path).name if data_path else "",
                    "source_name": config.get("source_name", "Local source"),
                    "source_kind": config.get("source_kind", "local-json"),
                    "record_count": config.get("record_count", 0),
                    "source_mode": "local_json",
                    "source_slug": Path(config["config_path"]).name.replace(".source.json", ""),
                    "source_valid": True,
                    "source_error": None,
                }
            )
    return sources


def source_file_paths(paths: AppPaths) -> list[str]:
    return [item["file_path"] for item in list_registered_sources(paths)]
