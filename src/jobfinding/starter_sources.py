from __future__ import annotations

from jobfinding.config import AppPaths
from jobfinding.intake import list_registered_source_configs, save_live_source_submission
from jobfinding.source_catalog import SOURCE_CATALOG


def seed_starter_sources(paths: AppPaths) -> int:
    existing_urls = {
        config.get("source_url", "")
        for config in list_registered_source_configs(paths)
        if config.get("source_mode") == "live"
    }
    added = 0
    for source in SOURCE_CATALOG:
        config = source.to_config()
        if config["source_url"] in existing_urls:
            continue
        save_live_source_submission(
            paths,
            config["source_name"],
            config["source_kind"],
            config["source_url"],
        )
        added += 1
    return added
