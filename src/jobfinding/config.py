from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppPaths:
    root: Path
    private_dir: Path
    app_dir: Path
    profile_dir: Path
    uploads_dir: Path
    sources_dir: Path
    output_dir: Path
    state_path: Path
    profile_path: Path
    documents_path: Path
    database_path: Path
    latest_results_path: Path

    @classmethod
    def from_root(cls, root: str | Path) -> "AppPaths":
        root_path = Path(root).resolve()
        private_dir = root_path / "private"
        app_dir = private_dir / "app"
        profile_dir = app_dir / "profile"
        uploads_dir = profile_dir / "uploads"
        sources_dir = app_dir / "sources"
        output_dir = app_dir / "output"
        return cls(
            root=root_path,
            private_dir=private_dir,
            app_dir=app_dir,
            profile_dir=profile_dir,
            uploads_dir=uploads_dir,
            sources_dir=sources_dir,
            output_dir=output_dir,
            state_path=app_dir / "state.json",
            profile_path=profile_dir / "profile.json",
            documents_path=profile_dir / "documents.json",
            database_path=output_dir / "jobfinding.db",
            latest_results_path=output_dir / "latest_results.json",
        )

    def ensure(self) -> None:
        for path in [
            self.private_dir,
            self.app_dir,
            self.profile_dir,
            self.uploads_dir,
            self.sources_dir,
            self.output_dir,
        ]:
            path.mkdir(parents=True, exist_ok=True)
