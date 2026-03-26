from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from jobfinding.advisory import build_dashboard_rows, build_result_counts, suggest_resume_changes
from jobfinding.config import AppPaths
from jobfinding.intake import list_registered_source_configs
from jobfinding.pipeline import load_profile, run_pipeline_from_sources_resilient, write_results
from jobfinding.source_catalog import recommend_source_configs
from jobfinding.storage import get_latest_run_summary, list_ranked_results, save_ranked_results


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class MonitorStatus:
    interval_seconds: int
    last_run_at: str | None = None
    next_run_at: str | None = None
    last_error: str | None = None
    last_run_id: int | None = None
    last_result_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "interval_seconds": self.interval_seconds,
            "last_run_at": self.last_run_at,
            "next_run_at": self.next_run_at,
            "last_error": self.last_error,
            "last_run_id": self.last_run_id,
            "last_result_count": self.last_result_count,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any], interval_seconds: int) -> "MonitorStatus":
        return cls(
            interval_seconds=interval_seconds,
            last_run_at=payload.get("last_run_at"),
            next_run_at=payload.get("next_run_at"),
            last_error=payload.get("last_error"),
            last_run_id=payload.get("last_run_id"),
            last_result_count=int(payload.get("last_result_count", 0)),
        )


class MonitoringService:
    def __init__(self, paths: AppPaths, interval_seconds: int = 4 * 60 * 60) -> None:
        self.paths = paths
        self.interval_seconds = interval_seconds
        self.paths.ensure()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._status = self._load_status()
        if not self._status.next_run_at:
            self._status.next_run_at = self._timestamp_for(_utcnow() + timedelta(seconds=interval_seconds))
            self._save_status()

    def _timestamp_for(self, value: datetime) -> str:
        return value.astimezone(timezone.utc).isoformat()

    def _load_status(self) -> MonitorStatus:
        if self.paths.state_path.exists():
            payload = json.loads(self.paths.state_path.read_text(encoding="utf-8"))
            return MonitorStatus.from_dict(payload, self.interval_seconds)
        latest = get_latest_run_summary(str(self.paths.database_path))
        status = MonitorStatus(interval_seconds=self.interval_seconds)
        if latest:
            status.last_run_at = latest["created_at"]
            status.last_run_id = latest["run_id"]
            status.last_result_count = latest["result_count"]
        return status

    def _save_status(self) -> None:
        self.paths.state_path.write_text(
            json.dumps(self._status.to_dict(), indent=2),
            encoding="utf-8",
        )

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="jobfinding-monitor")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            if self.should_run():
                self.safe_run_now()
            self._stop_event.wait(timeout=30)

    def should_run(self, now: datetime | None = None) -> bool:
        now = now or _utcnow()
        if not self._status.next_run_at:
            return True
        next_run = datetime.fromisoformat(self._status.next_run_at)
        return now >= next_run

    def _schedule_next_run(self) -> None:
        self._status.next_run_at = self._timestamp_for(
            _utcnow() + timedelta(seconds=self.interval_seconds)
        )

    def _effective_sources(self) -> list[dict[str, Any]]:
        profile = load_profile(str(self.paths.profile_path))
        auto_sources = recommend_source_configs(profile)
        saved_sources = list_registered_source_configs(self.paths)
        merged_sources = []
        seen_urls = set()
        for source in auto_sources + saved_sources:
            source_url = source.get("source_url") or source.get("data_path", "")
            if source_url in seen_urls:
                continue
            seen_urls.add(source_url)
            merged_sources.append(source)
        return merged_sources

    def run_now(self) -> int:
        with self._lock:
            if not self.paths.profile_path.exists():
                raise FileNotFoundError("Save a profile before running monitoring.")
            sources = self._effective_sources()
            if not sources:
                raise FileNotFoundError("No source catalog entries are available for monitoring.")
            valid_sources = [source for source in sources if source.get("source_valid", True)]
            skipped_sources = [
                f"{source.get('source_name', 'source')}: {source.get('source_error', 'invalid source')}"
                for source in sources
                if not source.get("source_valid", True)
            ]
            if not valid_sources:
                raise FileNotFoundError(
                    "Add at least one valid live source before running monitoring."
                )
            ranked, source_errors = run_pipeline_from_sources_resilient(
                str(self.paths.profile_path),
                valid_sources,
            )
            all_errors = skipped_sources + source_errors
            if not ranked and all_errors:
                raise RuntimeError("; ".join(all_errors[:3]))
            write_results(str(self.paths.latest_results_path), ranked)
            run_id = save_ranked_results(str(self.paths.database_path), ranked)
            self._status.last_run_at = self._timestamp_for(_utcnow())
            self._status.last_run_id = run_id
            self._status.last_result_count = len(ranked)
            self._status.last_error = (
                "Some sources were skipped: " + "; ".join(all_errors[:3])
                if all_errors
                else None
            )
            self._schedule_next_run()
            self._save_status()
            return run_id

    def safe_run_now(self) -> tuple[int | None, str | None]:
        try:
            run_id = self.run_now()
            return run_id, None
        except Exception as exc:
            with self._lock:
                self._status.last_error = str(exc)
                self._schedule_next_run()
                self._save_status()
            return None, str(exc)

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status.to_dict()

    def dashboard_context(self) -> dict[str, Any]:
        summary = get_latest_run_summary(str(self.paths.database_path))
        results = []
        if summary:
            results = list_ranked_results(str(self.paths.database_path), summary["run_id"])
        rows = build_dashboard_rows(results)
        return {
            "monitor": self.status(),
            "latest_run": summary,
            "result_counts": build_result_counts(results),
            "results": rows,
            "resume_suggestions": suggest_resume_changes(results),
        }
