"""Use the cast resolver's recorded decisions rather than rescanning asset folders."""

from pathlib import Path


def resolved_asset_path(cast: dict, category: str, key: str) -> Path | None:
    entry = cast.get(category, {}).get(key)
    if not entry or entry.get("source") == "procedural":
        return None
    if entry.get("source") not in ("assets", "common-assets", "polyhaven_env"):
        raise ValueError(f"Unknown cast source for {category}/{key}: {entry.get('source')}")
    path = Path(entry["path"])
    if not path.is_file():
        raise FileNotFoundError(f"Resolved asset for {category}/{key} is missing: {path}")
    return path
