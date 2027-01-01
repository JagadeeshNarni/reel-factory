"""v4.1 Smart, Fit-Checked Asset & Cast Resolver.

Strict Reuse Policy ("Check First, Reuse Responsibly, Never Force"):
1) Video-specific override: `assets/` or `workspace/<id>/assets/`
2) Recommended `common-assets/` check with Fit Score / Relevance Gate (`fit_score >= 0.65`):
   - Reuses genuinely fitting assets to save time.
   - Refuses off-era, off-biome, or visually mismatched assets and logs `skipped_common_asset_reason`.
3) External/Generated video-specific asset: Poly Haven (`common-assets/env/` for reusable HDRIs/PBR)
   or `mesh_gen.py` -> `assets/hero_props/`.
4) Dynamic procedural fallback: Blender parameterized builders styled by `art_direction`.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from engine.asset_indexer import FLAT_3D_CATEGORIES, load_or_build_catalog, search_catalog
from engine.polyhaven_fetcher import fetch_cc0_model, fetch_hdri, fetch_pbr_texture
from engine.script_gen import load_beats
from engine.utils import ASSETS_DIR, COMMON_ASSETS_DIR, REPO_ROOT, ensure_episode_workspace

FIT_THRESHOLD = 0.65

_ANIMATION_SYNONYMS: dict[str, tuple[str, ...]] = {
    "idle": ("general", "idle", "stand", "breath"),
    "walk": ("movement_basic", "walk", "movement", "locomotion"),
    "run": ("movement_advanced", "run", "sprint"),
    "sit": ("general", "sit", "idle"),
    "talk": ("general", "talk", "gesture", "idle"),
    "gesture": ("general", "gesture", "interact"),
    "combat": ("combat_melee", "melee", "slash", "sword", "attack"),
    "ranged": ("combat_ranged", "bow", "shoot", "general"),
    "march": ("movement_basic", "walk", "march"),
    "ride": ("general", "ride", "sit"),
}

# Domain conflict rules to prevent forcing off-era / off-biome assets
_CONFLICT_GROUPS: list[tuple[set[str], set[str], str]] = [
    (
        {"scifi", "sci-fi", "cyberpunk", "futuristic", "neon", "spaceship", "laser", "robot", "mech", "hovercar", "cyborg", "modern", "office", "skyscraper"},
        {"medieval", "barbarian", "knight", "wizard", "mage", "witch", "dragon", "goblin", "skeleton", "castle", "archery", "sword", "shield", "crossbow", "catapult", "horse_drawn", "carriage", "tavern", "peasant", "viking", "pirate", "mace", "axe", "halberd"},
        "era/genre mismatch (futuristic/modern request vs medieval/ancient asset)",
    ),
    (
        {"arctic", "snow", "ice", "tundra", "glacier", "polar", "winter"},
        {"palm", "tropical", "cactus", "desert", "bamboo", "coconut", "savanna", "tumbleweed"},
        "biome mismatch (cold/arctic request vs tropical/desert asset)",
    ),
    (
        {"desert", "arid", "dune", "sahara"},
        {"snow", "ice", "glacier", "polar", "igloo", "snowman", "frost"},
        "biome mismatch (arid/desert request vs cold/arctic asset)",
    ),
]


def _tokenize(text: str) -> set[str]:
    raw = [t for t in re.split(r"[^a-z0-9]+", text.lower()) if len(t) >= 2]
    out = set(raw)
    for t in raw:
        if t.endswith("s") and len(t) > 3:
            out.add(t[:-1])
    return out


def _detect_conflict(context_tokens: set[str], asset_stem: str) -> str | None:
    asset_tokens = _tokenize(asset_stem)
    for req_set, banned_set, reason in _CONFLICT_GROUPS:
        if context_tokens & req_set:
            hit = asset_tokens & banned_set
            if hit:
                return f"{reason} (matched conflict token: {sorted(hit)[0]})"
    return None


def scan_common_assets_summary() -> dict[str, int]:
    """Directly scan the 7 flat common-assets/ folders and report asset counts."""
    summary: dict[str, int] = {}
    for cat in FLAT_3D_CATEGORIES:
        folder = COMMON_ASSETS_DIR / cat
        if folder.is_dir():
            files = [
                f
                for f in folder.rglob("*")
                if f.is_file() and f.suffix.lower() in (".glb", ".gltf", ".fbx", ".obj")
            ]
            summary[cat] = len(files)
        else:
            summary[cat] = 0
    return summary


def get_common_assets_inventory(limit_per_category: int = 200) -> dict[str, Any]:
    """Build a live inventory across all flat common-assets/ folders (+ optional env/audio)."""
    inventory: dict[str, Any] = {
        "counts": scan_common_assets_summary(),
        "categories": {},
        "env_files": [],
        "audio_files": [],
    }
    optional_catalog: dict[str, Any] = {}
    opt_cat_path = COMMON_ASSETS_DIR / "catalog.json"
    if opt_cat_path.is_file():
        try:
            optional_catalog = json.loads(opt_cat_path.read_text(encoding="utf-8"))
        except Exception:
            optional_catalog = {}

    for cat in FLAT_3D_CATEGORIES:
        folder = COMMON_ASSETS_DIR / cat
        items: list[dict[str, Any]] = []
        if folder.is_dir():
            for f in sorted(folder.iterdir()):
                if f.is_file() and f.suffix.lower() in (".glb", ".gltf", ".fbx", ".obj"):
                    items.append(
                        {
                            "name": f.stem,
                            "file": f.name,
                            "tags": sorted(_tokenize(f.stem)),
                            "meta": optional_catalog.get(f.name) if isinstance(optional_catalog, dict) else None,
                        }
                    )
                    if len(items) >= limit_per_category:
                        break
        inventory["categories"][cat] = items

    env_dir = COMMON_ASSETS_DIR / "env"
    if env_dir.is_dir():
        inventory["env_files"] = sorted(
            [str(f.relative_to(COMMON_ASSETS_DIR)).replace("\\", "/") for f in env_dir.rglob("*") if f.is_file()]
        )[:100]
    audio_dir = COMMON_ASSETS_DIR / "audio"
    if audio_dir.is_dir():
        inventory["audio_files"] = sorted(
            [str(f.relative_to(COMMON_ASSETS_DIR)).replace("\\", "/") for f in audio_dir.rglob("*") if f.is_file()]
        )[:100]
    return inventory


_CHARACTER_ROLE_SYNONYMS: dict[str, tuple[str, ...]] = {
    "visitor": ("hiker", "teen", "shopkeeper"),
    "traveler": ("hiker", "shopkeeper"),
    "tourist": ("hiker", "teen"),
    "citizen": ("shopkeeper", "teacher", "baker"),
    "person": ("teacher", "shopkeeper", "hiker"),
    "child": ("kid", "toddler"),
    "boy": ("kid", "teen"),
    "girl": ("kid", "teen"),
    "attendant": ("shopkeeper", "market_vendor", "farmer"),
    "servant": ("farmer", "baker", "gardener"),
    "merchant": ("market_vendor", "shopkeeper", "baker"),
    "elder": ("grandpa", "grandma", "librarian"),
    "scholar": ("librarian", "teacher", "grandpa"),
    "ruler": ("grandpa", "teacher"),
    "royal": ("grandma", "grandpa"),
    "couple": ("grandma", "grandpa"),
    "king": ("grandpa", "teacher"),
    "queen": ("grandma", "teacher"),
    "noble": ("teacher", "grandma", "grandpa"),
    "guard": ("warrior", "ranger", "knight"),
    "soldier": ("warrior", "knight", "ranger"),
}

_NON_COMPLETE_CHARACTER_STEMS = (
    "building_",
    "archery_",
    "parking_",
    "milking_stool",
    "smokebomb",
    "viking_helmet",
    "wizard_hat",
    "wizard_staff",
    "male_peasant",
    "female_peasant",
    "qt_male",
    "qt_female",
)

_MODULAR_PART_SUFFIXES = (
    "_arms",
    "_body",
    "_legs",
    "_feet",
    "_boots",
    "_bracer",
    "_belts",
    "_hood",
    "_helmet",
    "_pauldrons",
    "_pauldron",
    "_kneepads",
    "_knee_pads",
)


def _is_complete_character_asset(stem: str) -> bool:
    sl = stem.lower()
    if any(sl.startswith(prefix) or sl == prefix for prefix in _NON_COMPLETE_CHARACTER_STEMS):
        return False
    if any(sl.endswith(suf) for suf in _MODULAR_PART_SUFFIXES):
        return False
    return True


def _score_candidate(
    query: str,
    candidate_stem: str,
    category: str,
    era: str = "",
    biome: str = "",
    genre: str = "",
    visual_treatment: str = "",
) -> tuple[float, str | None]:
    """Compute a normalized fit score in [0.0, 1.0] plus an optional conflict reason."""
    q_tokens = _tokenize(query)
    if not q_tokens:
        return 0.0, "empty query"

    if category == "characters" and not _is_complete_character_asset(candidate_stem):
        return 0.0, "non-character prop or headless modular body part"

    synonym_expanded = False
    if category == "animations":
        for tok in list(q_tokens):
            for syn in _ANIMATION_SYNONYMS.get(tok, ()):
                q_tokens.add(syn)
    elif category == "characters":
        for tok in list(q_tokens):
            syns = _CHARACTER_ROLE_SYNONYMS.get(tok)
            if syns:
                synonym_expanded = True
                for syn in syns:
                    q_tokens.add(syn)

    stem_l = candidate_stem.lower()
    stem_tokens = _tokenize(stem_l)
    context_tokens = q_tokens | _tokenize(f"{era} {biome} {genre} {visual_treatment}")

    conflict = _detect_conflict(context_tokens, stem_l)
    if conflict is not None:
        return 0.0, conflict

    exact_matches = q_tokens & stem_tokens
    partial_matches = {t for t in q_tokens if t in stem_l and t not in exact_matches}

    if not exact_matches and not partial_matches:
        return 0.0, "no keyword/tag overlap"

    # Weighted overlap relative to query specificity
    denom = max(1, len(_tokenize(query)))
    raw_score = (len(exact_matches) * 1.0 + len(partial_matches) * 0.55) / denom
    # Bonus if primary noun matches exactly
    primary_tokens = [t for t in re.split(r"[^a-z0-9]+", query.lower()) if len(t) >= 2]
    if primary_tokens and (primary_tokens[-1] in stem_tokens or primary_tokens[0] in stem_tokens):
        raw_score += 0.20

    # Animations and synonym-matched complete human meshes pass cleanly when non-conflicting
    if category == "animations" and (exact_matches or partial_matches):
        raw_score = max(raw_score, 0.80)
    elif category == "characters" and synonym_expanded and exact_matches:
        raw_score = max(raw_score, 0.72)

    return round(min(1.0, raw_score), 3), None


def _match_in_folder(
    folder: Path,
    query: str,
    category: str,
    era: str = "",
    biome: str = "",
    genre: str = "",
    visual_treatment: str = "",
) -> tuple[Path | None, float, str | None]:
    if not folder.exists():
        return None, 0.0, None
    best_score = 0.0
    best_path: Path | None = None
    best_conflict: str | None = None

    for ext in ("*.glb", "*.gltf", "*.fbx"):
        for cand in sorted(folder.glob(ext)):
            score, conflict = _score_candidate(
                query,
                cand.stem,
                category=category,
                era=era,
                biome=biome,
                genre=genre,
                visual_treatment=visual_treatment,
            )
            if conflict is not None and best_conflict is None:
                best_conflict = f"{cand.name}: {conflict}"
            if score > best_score:
                best_score = score
                best_path = cand

    return best_path, best_score, best_conflict


def resolve_asset_with_fit(
    category: str,
    query: str,
    episode_dir: Path | None = None,
    catalog: dict[str, Any] | None = None,
    era: str = "",
    biome: str = "",
    genre: str = "",
    visual_treatment: str = "",
    min_fit_score: float = FIT_THRESHOLD,
) -> dict[str, Any]:
    """Smart, fit-checked lookup returning structured decision metadata."""
    # 1) Video-specific override in assets/ or workspace/<id>/assets/
    video_dirs: list[Path] = [ASSETS_DIR / category, ASSETS_DIR]
    if episode_dir is not None:
        video_dirs.append(episode_dir / "assets")
    for folder in video_dirs:
        hit, score, _ = _match_in_folder(folder, query, category=category)
        if hit is not None and score >= 0.45:
            return {
                "category": category,
                "query": query,
                "source": "assets",
                "path": str(hit),
                "fit_score": score,
                "fit_note": f"Video-specific override matched {hit.name}",
                "skipped_common_asset_reason": None,
            }

    # 2) Recommended common-assets/ check with Fit Score & Conflict Gate
    direct_hit, direct_score, direct_conflict = _match_in_folder(
        COMMON_ASSETS_DIR / category,
        query,
        category=category,
        era=era,
        biome=biome,
        genre=genre,
        visual_treatment=visual_treatment,
    )

    cat_hit_path: Path | None = None
    cat_score = 0.0
    cat_conflict: str | None = None
    effective_query = query
    if category == "animations":
        syns = _ANIMATION_SYNONYMS.get(query.lower().strip())
        if syns:
            effective_query = f"{query} {' '.join(syns)}"
    cat_hit = search_catalog(category, effective_query, catalog=catalog)
    if cat_hit:
        cand = REPO_ROOT / cat_hit["relative_path"]
        if cand.is_file():
            cat_score, cat_conflict = _score_candidate(
                query,
                cand.stem,
                category=category,
                era=era,
                biome=biome,
                genre=genre,
                visual_treatment=visual_treatment,
            )
            cat_hit_path = cand

    # Choose highest-scoring non-conflicting common-asset candidate
    if direct_score >= cat_score:
        best_path, best_score, conflict_note = direct_hit, direct_score, direct_conflict
    else:
        best_path, best_score, conflict_note = cat_hit_path, cat_score, cat_conflict

    if best_path is not None and best_score >= min_fit_score:
        return {
            "category": category,
            "query": query,
            "source": "common-assets",
            "path": str(best_path),
            "fit_score": best_score,
            "fit_note": f"Reused fitting common-asset {best_path.name} (fit={best_score:.2f} >= {min_fit_score:.2f})",
            "skipped_common_asset_reason": None,
        }

    # Do NOT force mismatched or weak common-assets!
    skip_reason = (
        conflict_note
        if conflict_note
        else (
            f"Best common-asset candidate scored {best_score:.2f} (< {min_fit_score:.2f}) for '{query}'"
            if best_path is not None
            else f"No matching asset in common-assets/{category}/ for '{query}'"
        )
    )
    return {
        "category": category,
        "query": query,
        "source": "procedural",
        "path": None,
        "fit_score": best_score,
        "fit_note": "Skipped common-assets; eligible for generated/procedural asset",
        "skipped_common_asset_reason": skip_reason,
    }


def resolve_asset_path(
    category: str,
    query: str,
    episode_dir: Path | None = None,
    catalog: dict[str, Any] | None = None,
    era: str = "",
    biome: str = "",
    genre: str = "",
    visual_treatment: str = "",
) -> tuple[Path | None, str]:
    """Backwards-compatible wrapper returning (Path | None, source_label)."""
    res = resolve_asset_with_fit(
        category,
        query,
        episode_dir=episode_dir,
        catalog=catalog,
        era=era,
        biome=biome,
        genre=genre,
        visual_treatment=visual_treatment,
    )
    return (Path(res["path"]) if res["path"] else None), res["source"]


def resolve_episode_cast(
    episode_id: str,
    download_polyhaven: bool = True,
) -> dict[str, Any]:
    """Resolve HDRIs, PBR textures, humans, animations, animals, foliage, props, and hero landmarks.

    Logs every reuse/skip decision into `workspace/<id>/asset_resolution_log.json`.
    """
    ep_dir = ensure_episode_workspace(episode_id)
    beats = load_beats(episode_id)
    catalog = load_or_build_catalog()

    art_path = ep_dir / "art_direction.json"
    art_data: dict[str, Any] = {}
    if art_path.is_file():
        try:
            art_data = json.loads(art_path.read_text(encoding="utf-8"))
        except Exception:
            art_data = {}
    visual_treatment = str(art_data.get("visual_treatment", ""))
    hdri_query = str((art_data.get("render_3d") or {}).get("hdri_search_query", "")).strip()

    resolution_log: list[dict[str, Any]] = []

    resolved: dict[str, Any] = {
        "episode_id": episode_id,
        "common_assets_counts": scan_common_assets_summary(),
        "hdris": {},
        "textures": {},
        "humans": {},
        "animations": {},
        "animals": {},
        "foliage": {},
        "weapons_props": {},
        "hero_props": {},
    }

    hdri_presets: set[str] = set()
    need_trees = False

    for b in beats:
        sc = b.scene_cast
        if sc is None:
            if hdri_query:
                hdri_presets.add(hdri_query)
            continue
        hdri_presets.add(hdri_query or sc.hdri_preset)
        era = sc.era or ""
        biome = sc.biome or ""
        genre = sc.genre or ""

        for h in sc.humans:
            if h.role not in resolved["humans"]:
                res = resolve_asset_with_fit(
                    "characters",
                    h.role,
                    ep_dir,
                    catalog=catalog,
                    era=era,
                    biome=biome,
                    genre=genre,
                    visual_treatment=visual_treatment,
                )
                resolution_log.append(res)
                resolved["humans"][h.role] = {
                    "source": res["source"],
                    "path": res["path"],
                    "fit_score": res["fit_score"],
                    "fit_note": res["fit_note"],
                    "skipped_common_asset_reason": res["skipped_common_asset_reason"],
                    "pose": h.pose,
                    "count": h.count,
                }
            action_key = (h.action or h.pose or "idle").lower().strip()
            if action_key not in resolved["animations"]:
                anim_res = resolve_asset_with_fit("animations", action_key, ep_dir, catalog=catalog)
                resolution_log.append(anim_res)
                resolved["animations"][action_key] = {
                    "source": anim_res["source"],
                    "path": anim_res["path"],
                    "fit_score": anim_res["fit_score"],
                }
            if h.held_item and h.held_item not in resolved["weapons_props"]:
                p_res = resolve_asset_with_fit(
                    "weapons_props",
                    h.held_item,
                    ep_dir,
                    catalog=catalog,
                    era=era,
                    biome=biome,
                    genre=genre,
                    visual_treatment=visual_treatment,
                )
                resolution_log.append(p_res)
                resolved["weapons_props"][h.held_item] = {
                    "source": p_res["source"],
                    "path": p_res["path"],
                    "fit_score": p_res["fit_score"],
                    "skipped_common_asset_reason": p_res["skipped_common_asset_reason"],
                }

        for a in sc.animals:
            a_species = a if isinstance(a, str) else getattr(a, "species", str(a))
            a_count = 1 if isinstance(a, str) else getattr(a, "count", 1)
            if a_species not in resolved["animals"]:
                res = resolve_asset_with_fit(
                    "animals",
                    a_species,
                    ep_dir,
                    catalog=catalog,
                    era=era,
                    biome=biome,
                    genre=genre,
                    visual_treatment=visual_treatment,
                )
                resolution_log.append(res)
                resolved["animals"][a_species] = {
                    "source": res["source"],
                    "path": res["path"],
                    "fit_score": res["fit_score"],
                    "skipped_common_asset_reason": res["skipped_common_asset_reason"],
                    "count": a_count,
                }

        if sc.trees > 0:
            need_trees = True
            fol_key = f"{biome} tree".strip() if biome else "tree"
            if fol_key not in resolved["foliage"]:
                res = resolve_asset_with_fit(
                    "foliage",
                    fol_key,
                    ep_dir,
                    catalog=catalog,
                    era=era,
                    biome=biome,
                    genre=genre,
                    visual_treatment=visual_treatment,
                )
                resolution_log.append(res)
                resolved["foliage"][fol_key] = {
                    "source": res["source"],
                    "path": res["path"],
                    "fit_score": res["fit_score"],
                    "skipped_common_asset_reason": res["skipped_common_asset_reason"],
                }

        for prop_name in sc.props:
            if prop_name not in resolved["weapons_props"]:
                p_res = resolve_asset_with_fit(
                    "weapons_props",
                    prop_name,
                    ep_dir,
                    catalog=catalog,
                    era=era,
                    biome=biome,
                    genre=genre,
                    visual_treatment=visual_treatment,
                )
                if p_res["path"] is None:
                    h_res = resolve_asset_with_fit(
                        "hero_props",
                        prop_name,
                        ep_dir,
                        catalog=catalog,
                        era=era,
                        biome=biome,
                        genre=genre,
                        visual_treatment=visual_treatment,
                    )
                    if h_res["path"] is not None:
                        p_res = h_res
                resolution_log.append(p_res)
                resolved["weapons_props"][prop_name] = {
                    "source": p_res["source"],
                    "path": p_res["path"],
                    "fit_score": p_res["fit_score"],
                    "skipped_common_asset_reason": p_res["skipped_common_asset_reason"],
                }

        if b.prop_name and b.prop_name not in resolved["hero_props"]:
            res = resolve_asset_with_fit(
                "hero_props",
                b.prop_name,
                ep_dir,
                catalog=catalog,
                era=era,
                biome=biome,
                genre=genre,
                visual_treatment=visual_treatment,
            )
            src = res["source"]
            path_str = res["path"]
            if path_str is None and os.getenv("KAGGLE_3D_API_URL", "").strip():
                src = "generated"
            resolution_log.append({**res, "source": src})
            resolved["hero_props"][b.prop_name] = {
                "source": src,
                "path": path_str,
                "fit_score": res["fit_score"],
                "skipped_common_asset_reason": res["skipped_common_asset_reason"],
            }

    if download_polyhaven:
        for preset in sorted(hdri_presets):
            path = fetch_hdri(preset)
            if path is not None:
                resolved["hdris"][preset] = str(path)
        for mat in ("stone_wall", "cobblestone", "sand_ground"):
            pbr = fetch_pbr_texture(mat)
            if pbr:
                resolved["textures"][mat] = {k: str(v) for k, v in pbr.items()}
        if need_trees and not resolved["foliage"]:
            tree_model = fetch_cc0_model("tree")
            if tree_model is not None:
                resolved["foliage"]["tree"] = {"source": "polyhaven_env", "path": str(tree_model)}

    out_path = ep_dir / "cast_manifest.json"
    out_path.write_text(json.dumps(resolved, indent=2), encoding="utf-8")

    log_path = ep_dir / "asset_resolution_log.json"
    log_path.write_text(
        json.dumps(
            {
                "episode_id": episode_id,
                "fit_threshold": FIT_THRESHOLD,
                "summary": {
                    "reused_common_assets": sum(1 for r in resolution_log if r["source"] == "common-assets"),
                    "video_assets_override": sum(1 for r in resolution_log if r["source"] == "assets"),
                    "generated": sum(1 for r in resolution_log if r["source"] == "generated"),
                    "procedural_fallback": sum(1 for r in resolution_log if r["source"] == "procedural"),
                },
                "decisions": resolution_log,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[cast_resolver] Saved {out_path} and {log_path}")
    return resolved
