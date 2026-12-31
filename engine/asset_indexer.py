"""Reusable 3D/environment asset organizer, deduplicator, GLB normalizer, and catalog indexer."""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.utils import (
    ASSETS_DIR,
    BLENDER_LIB_DIR,
    COMMON_ASSETS_DIR,
    REPO_ROOT,
    WORKSPACE_DIR,
    resolve_blender,
    run_cmd,
)

CATALOG_PATH = COMMON_ASSETS_DIR / "asset_catalog.json"
STAGING_DIR = WORKSPACE_DIR / "_asset_staging"

FLAT_3D_CATEGORIES = (
    "characters",
    "animations",
    "animals",
    "foliage",
    "weapons_props",
    "structures",
    "hero_props",
)

STANDARD_DIRS = [
    COMMON_ASSETS_DIR / "characters",
    COMMON_ASSETS_DIR / "animations",
    COMMON_ASSETS_DIR / "animals",
    COMMON_ASSETS_DIR / "foliage",
    COMMON_ASSETS_DIR / "weapons_props",
    COMMON_ASSETS_DIR / "structures",
    COMMON_ASSETS_DIR / "hero_props",
    COMMON_ASSETS_DIR / "env" / "hdri",
    COMMON_ASSETS_DIR / "env" / "textures",
]

MODEL_EXTS = {".glb", ".gltf", ".fbx", ".obj", ".blend"}
HDRI_EXTS = {".hdr", ".exr"}
IGNORE_DIR_PARTS = {
    "__macosx",
    "unity",
    "unreal",
    "godot",
    "previews",
    "preview",
    "renders",
    "screenshots",
    "icons",
    "documentation",
    "docs",
}

# Format priority for non-Mixamo deduplication (lower is better)
FORMAT_PRIORITY = {".glb": 0, ".gltf": 1, ".fbx": 2, ".obj": 3, ".blend": 4}

# Category keyword rules (checked in priority order)
ANIMATION_HINTS = ("rig_medium", "rig_large", "animation", "anim_", "without_skin", "locomotion", "movementbasic", "combatmelee", "general_anim")
HERO_PROP_HINTS = ("temple", "gopuram", "monument", "statue", "deity", "shiva", "meenakshi", "pagoda", "shrine", "pyramid", "obelisk", "colosseum", "taj", "cathedral", "mosque", "buddha")
CHARACTER_HINTS = ("character", "adventurer", "knight", "mage", "barbarian", "rogue", "ranger", "king", "queen", "priest", "villager", "warrior", "soldier", "peasant", "human", "mannequin", "base_character", "outfit", "cleric", "paladin", "archer", "wizard", "samurai", "viking", "pirate", "astronaut", "farmer", "blacksmith", "guard", "merchant", "monk")
ANIMAL_HINTS = ("horse", "elephant", "lion", "cow", "bull", "deer", "stag", "snake", "tiger", "bird", "eagle", "hawk", "owl", "crow", "wolf", "fox", "bear", "dog", "cat", "sheep", "goat", "pig", "chicken", "duck", "fish", "whale", "shark", "dolphin", "turtle", "frog", "rabbit", "hare", "camel", "giraffe", "zebra", "rhino", "hippo", "monkey", "gorilla", "panda", "penguin", "flamingo", "peacock", "crocodile", "alligator", "dinosaur", "dragon", "butterfly", "bee", "crab", "octopus", "jellyfish", "boar", "moose", "bison", "donkey", "mule", "llama", "alpaca", "kangaroo", "koala", "squirrel", "rat", "mouse", "bat", "swan", "parrot", "pigeon", "rooster", "hen", "turkey")
FOLIAGE_HINTS = ("tree", "palm", "banyan", "pine", "oak", "birch", "maple", "willow", "cypress", "spruce", "cedar", "bamboo", "bush", "shrub", "grass", "flower", "lotus", "lily", "rose", "tulip", "sunflower", "fern", "moss", "vine", "ivy", "cactus", "aloe", "succulent", "mushroom", "fungus", "rock", "boulder", "stone_pile", "pebble", "cliff", "stump", "log", "trunk", "branch", "leaf", "leaves", "hedge", "crop", "wheat", "corn", "pumpkin", "reed", "seaweed", "coral", "acorn", "pinecone", "berry", "sapling", "bonsai", "grove", "forest", "nature", "plant", "clover", "dandelion", "lavender", "orchid", "poppy", "daisy")
STRUCTURE_HINTS = ("house", "cabin", "hut", "chalet", "cottage", "villa", "mansion", "barn", "silo", "windmill", "mill", "farm", "building", "tower", "castle", "fort", "wall", "gate", "arch", "pillar", "column", "ruin", "bridge", "stair", "stairs", "step", "roof", "window", "door", "fence", "well", "fountain", "tent", "pavilion", "gazebo", "market", "stall", "tavern", "inn", "church", "chapel", "lighthouse", "dock", "pier", "boathouse", "stable", "forge", "smithy", "barracks", "keep", "citadel", "dungeon", "floor", "tile", "hex", "road", "path", "street", "city", "town", "village", "bank", "hotel", "hospital", "school", "station", "airport", "factory", "warehouse", "shop", "bakery", "store", "apartment", "skyscraper", "greenhouse", "igloo", "tipi", "yurt", "palace", "courtyard", "balcony", "chimney", "scaffolding", "rampart", "battlement", "watchtower", "portcullis", "drawbridge", "aqueduct", "dam", "tunnel", "corridor", "hallway", "room")
WEAPON_PROP_HINTS = ("sword", "axe", "bow", "arrow", "shield", "spear", "lance", "dagger", "knife", "mace", "hammer", "staff", "wand", "crossbow", "quiver", "halberd", "katana", "scimitar", "club", "flail", "trident", "boomerang", "slingshot", "cannon", "catapult", "trebuchet", "armor", "helmet", "breastplate", "gauntlet", "crown", "tiara", "ring", "amulet", "gem", "crystal", "coin", "chest", "crate", "barrel", "pot", "vase", "urn", "jar", "jug", "kalash", "bottle", "flask", "potion", "cup", "goblet", "mug", "plate", "bowl", "lamp", "lantern", "diya", "torch", "candle", "brazier", "campfire", "firepit", "chariot", "cart", "wagon", "carriage", "sled", "boat", "ship", "canoe", "raft", "banner", "flag", "sign", "table", "chair", "bench", "stool", "bed", "bedroll", "shelf", "bookcase", "desk", "throne", "altar", "anvil", "book", "scroll", "map", "compass", "clock", "hourglass", "key", "lock", "chain", "rope", "ladder", "bucket", "broom", "shovel", "pickaxe", "hoe", "rake", "scythe", "saw", "wrench", "backpack", "bag", "sack", "basket", "cauldron", "kettle", "pan", "drum", "lute", "harp", "horn", "bell", "trophy", "skull", "bone", "gravestone", "tombstone", "coffin", "cage", "lever", "wheel", "gear", "lever")

# Role prefix normalizations so cast_resolver matches effortlessly
ROLE_PREFIX_RULES: list[tuple[str, str]] = [
    ("horse", "horse"),
    ("elephant", "elephant"),
    ("palm", "palm_tree"),
    ("sword", "sword"),
    ("bow", "bow"),
    ("lantern", "lamp"),
    ("diya", "lamp"),
    ("chariot", "chariot"),
    ("king", "king"),
    ("queen", "queen"),
    ("priest", "priest"),
    ("villager", "villager"),
    ("warrior", "warrior"),
    ("knight", "warrior"),
]


def _ensure_standard_dirs() -> None:
    for d in STANDARD_DIRS:
        d.mkdir(parents=True, exist_ok=True)


def clean_snake_name(raw_stem: str, pack_hint: str = "") -> str:
    """Normalize any messy filename into clean lowercase snake_case without hashes or junk suffixes."""
    s = raw_stem
    # Strip bracketed noise like [Standard], (1), (FREE)
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s)
    # Strip trailing random hex hashes (6+ hex chars)
    s = re.sub(r"[\s_-]+[0-9a-fA-F]{6,}$", "", s)
    # Strip resolution/marketing tokens
    s = re.sub(r"(?i)\b(2k|4k|8k|1k|standard|free|lowpoly|low_poly|final|v\d+\.\d+)\b", " ", s)
    # Split camelCase -> snake_case
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    s = re.sub(r"_+", "_", s)
    if not s:
        s = "asset"

    # Apply clear role prefixes when helpful (without duplicating the keyword)
    tokens = s.split("_")
    for keyword, prefix in ROLE_PREFIX_RULES:
        if keyword in tokens and not s.startswith(prefix + "_") and s != prefix:
            remaining = [t for t in tokens if t != keyword]
            s = f"{prefix}_{'_'.join(remaining)}" if remaining else prefix
            break

    # Add short pack disambiguator for generic names like "wall", "floor", "tree_1"
    if pack_hint and len(s) <= 10 and not s.startswith(pack_hint):
        s = f"{pack_hint}_{s}"
    return s[:72]


def classify_model(rel_path_str: str, stem_snake: str) -> str:
    """Classify a 3D model into one of the 7 standard assets/3d/<category>/ folders."""
    full_l = f"{rel_path_str} {stem_snake}".lower().replace("-", "_")
    tokens = set(stem_snake.split("_"))

    if any(h in full_l for h in ANIMATION_HINTS) or "character_animations" in full_l:
        return "animations"
    if any(h in tokens or (len(h) >= 5 and h in stem_snake) for h in HERO_PROP_HINTS):
        return "hero_props"
    if "modular_character" in full_l or "universal_base_characters" in full_l or "kaykit_adventurers" in full_l:
        if any(w in tokens for w in ("sword", "axe", "bow", "staff", "shield", "dagger", "wand", "quiver", "book", "spellbook", "mug", "arrow", "crossbow")):
            return "weapons_props"
        return "characters"
    if any(h in tokens for h in ANIMAL_HINTS):
        if any(x in tokens for x in ("bath", "feeder", "house", "statue", "cart", "wagon", "saddle", "head", "hive", "crate")):
            return "weapons_props"
        return "animals"
    if any(h in full_l for h in ("nature_megakit", "forest_nature", "nature_kit")) or any(
        h in tokens for h in FOLIAGE_HINTS
    ):
        if any(x in tokens for x in ("house", "cabin", "chalet", "bridge", "fence", "camp", "tent", "sign", "bench", "path", "road", "crate")):
            return "structures"
        return "foliage"
    if any(h in tokens for h in CHARACTER_HINTS):
        return "characters"
    if "weaponsbits" in full_l or any(h in tokens for h in WEAPON_PROP_HINTS):
        return "weapons_props"
    if any(h in full_l for h in ("castle_kit", "fantasy_town", "medieval_village", "farm_buildings", "dungeon_pack", "medieval_hexagon", "fantasy_rts")) or any(
        h in tokens for h in STRUCTURE_HINTS
    ):
        return "structures"
    return "weapons_props"


def _is_ignored_path(path: Path) -> bool:
    for part in path.parts:
        if part.lower() in IGNORE_DIR_PARTS or part.startswith("."):
            return True
    return path.name.lower() in {".ds_store", "thumbs.db"}


def _pack_short_hint(pack_name: str) -> str:
    low = pack_name.lower()
    if "kaykit" in low:
        return "kk"
    if "kenney" in low:
        return "kn"
    if "modular" in low or "universal" in low or "stylized" in low or "quaternius" in low:
        return "qt"
    if "medieval_village" in low:
        return "mv"
    if "farm" in low:
        return "fm"
    if "rts" in low:
        return "rts"
    return ""


def _unique_dest(folder: Path, base_name: str, ext: str) -> Path:
    cand = folder / f"{base_name}{ext}"
    if not cand.exists():
        return cand
    idx = 2
    while True:
        cand = folder / f"{base_name}_{idx:02d}{ext}"
        if not cand.exists():
            return cand
        idx += 1


def ingest_assets(
    source_dir: Path,
    convert_to_glb: bool = True,
    cleanup_staging: bool = True,
) -> dict[str, Any]:
    """Extract, deduplicate, normalize to .glb, sort, and rename all assets from source_dir into assets/."""
    _ensure_standard_dirs()
    source_dir = source_dir.resolve()
    if not source_dir.exists():
        raise FileNotFoundError(f"Source asset folder not found: {source_dir}")

    if STAGING_DIR.exists():
        shutil.rmtree(STAGING_DIR)
    STAGING_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Extract all .zip archives into workspace/_asset_staging/<pack>/
    extracted_packs: list[tuple[str, Path]] = []
    skipped_files: list[dict[str, str]] = []

    for zp in sorted(source_dir.rglob("*.zip")):
        pack_slug = clean_snake_name(zp.stem)
        pack_out = STAGING_DIR / pack_slug
        pack_out.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(zp, "r") as zf:
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    mp = Path(member.filename)
                    if _is_ignored_path(mp):
                        continue
                    target = pack_out / mp
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member) as src_f, target.open("wb") as dst_f:
                        shutil.copyfileobj(src_f, dst_f)
            extracted_packs.append((pack_slug, pack_out))
            print(f"[asset_indexer] Extracted {zp.name} -> {pack_slug}/")
        except Exception as exc:
            skipped_files.append({"file": str(zp), "reason": f"zip extract error: {exc}"})

    # Also collect loose files directly inside source_dir
    loose_models: list[Path] = []
    loose_hdris: list[Path] = []
    for f in sorted(source_dir.rglob("*")):
        if not f.is_file() or _is_ignored_path(f):
            continue
        ext = f.suffix.lower()
        if ext in MODEL_EXTS:
            loose_models.append(f)
        elif ext in HDRI_EXTS:
            loose_hdris.append(f)
        elif ext in (".rar", ".7z"):
            skipped_files.append({"file": f.name, "reason": f"unsupported archive format {ext}"})

    # 2. Deduplicate models inside each extracted pack (1 canonical format per unique stem)
    # List of (src_path, pack_name, rel_hint, is_mixamo)
    selected_models: list[tuple[Path, str, str, bool]] = []
    for f in loose_models:
        selected_models.append((f, "", f.name, "mixamo" in f.name.lower()))

    for pack_slug, pack_dir in extracted_packs:
        groups: dict[str, list[Path]] = defaultdict(list)
        for f in sorted(pack_dir.rglob("*")):
            if not f.is_file() or _is_ignored_path(f):
                continue
            ext = f.suffix.lower()
            if ext in HDRI_EXTS:
                loose_hdris.append(f)
                continue
            if ext not in MODEL_EXTS:
                continue
            # Normalize stem for dedup across FBX/glTF/OBJ/GLB subfolders
            norm_stem = re.sub(r"[^a-z0-9]+", "_", f.stem.lower()).strip("_")
            groups[norm_stem].append(f)

        for norm_stem, candidates in sorted(groups.items()):
            is_mixamo = any(
                "mixamo" in str(c).lower() or "without skin" in str(c).lower()
                for c in candidates
            )
            if is_mixamo:
                candidates.sort(key=lambda p: (0 if p.suffix.lower() == ".fbx" else 1, len(str(p))))
            else:
                candidates.sort(key=lambda p: (FORMAT_PRIORITY.get(p.suffix.lower(), 99), len(str(p))))
            winner = candidates[0]
            rel_hint = f"{pack_slug}/{winner.relative_to(pack_dir)}"
            selected_models.append((winner, pack_slug, rel_hint, is_mixamo))

    print(f"[asset_indexer] Deduplicated to {len(selected_models)} canonical 3D models + {len(loose_hdris)} HDRIs.")

    # 3. Copy HDRIs cleanly
    category_counts: dict[str, int] = defaultdict(int)
    category_samples: dict[str, list[str]] = defaultdict(list)

    for hdr in loose_hdris:
        clean_name = clean_snake_name(hdr.stem)
        dest = _unique_dest(COMMON_ASSETS_DIR / "env" / "hdri", clean_name, hdr.suffix.lower())
        shutil.copy2(hdr, dest)
        category_counts["hdri"] += 1
        if len(category_samples["hdri"]) < 8:
            category_samples["hdri"].append(dest.name)

    # 4. Copy native .glb (and Mixamo .fbx) directly; queue non-GLB models for single-process Blender batch conversion
    convert_jobs: list[dict[str, str]] = []
    job_meta: dict[str, tuple[Path, str, str]] = {}  # dst_str -> (src, category, clean_name)

    for src, pack_slug, rel_hint, is_mixamo in selected_models:
        hint = _pack_short_hint(pack_slug)
        clean_name = clean_snake_name(src.stem, pack_hint=hint)
        category = classify_model(rel_hint, clean_name)
        target_dir = COMMON_ASSETS_DIR / category
        ext = src.suffix.lower()

        if ext == ".glb" or (is_mixamo and ext == ".fbx"):
            dest = _unique_dest(target_dir, clean_name, ext)
            shutil.copy2(src, dest)
            category_counts[category] += 1
            if len(category_samples[category]) < 8:
                category_samples[category].append(dest.name)
        elif convert_to_glb:
            dest = _unique_dest(target_dir, clean_name, ".glb")
            # Reserve path via empty placeholder so two queued jobs never collide
            dest.touch()
            convert_jobs.append({"src": str(src), "dst": str(dest)})
            job_meta[str(dest)] = (src, category, clean_name)
        else:
            dest = _unique_dest(target_dir, clean_name, ext)
            shutil.copy2(src, dest)
            category_counts[category] += 1
            if len(category_samples[category]) < 8:
                category_samples[category].append(dest.name)

    # 5. Execute single-process Blender 5.3 batch GLB conversion
    if convert_jobs:
        jobs_json = STAGING_DIR / "convert_jobs.json"
        jobs_json.write_text(json.dumps(convert_jobs, indent=2), encoding="utf-8")
        blender_exe = resolve_blender()
        script = BLENDER_LIB_DIR / "asset_convert_and_probe.py"
        print(f"[asset_indexer] Batch-converting {len(convert_jobs)} non-GLB models to self-contained .glb in Blender 5.3 ...")
        res = run_cmd(
            [blender_exe, "--background", "--factory-startup", "--python", str(script), "--", "--convert-jobs", str(jobs_json)],
            check=False,
        )
        results_json = STAGING_DIR / "convert_jobs_results.json"
        if results_json.is_file():
            for row in json.loads(results_json.read_text(encoding="utf-8")):
                dst = Path(row["dst"])
                src, category, clean_name = job_meta[str(dst)]
                if row["status"] == "ok" and dst.is_file() and dst.stat().st_size > 100:
                    category_counts[category] += 1
                    if len(category_samples[category]) < 8:
                        category_samples[category].append(dst.name)
                else:
                    dst.unlink(missing_ok=True)
                    skipped_files.append({"file": str(src.name), "reason": row["status"]})
        else:
            raise RuntimeError(
                f"Blender batch conversion failed (exit {res.returncode}):\n{res.stderr[-1500:]}"
            )

    if cleanup_staging and STAGING_DIR.exists():
        shutil.rmtree(STAGING_DIR)

    # 6. Rebuild gitignored assets/asset_catalog.json automatically
    catalog = index_assets(probe_blender=False)

    summary = {
        "counts_by_category": dict(sorted(category_counts.items())),
        "samples_by_category": dict(category_samples),
        "skipped_count": len(skipped_files),
        "skipped_files": skipped_files[:30],
        "catalog_total_assets": len(catalog.get("assets", [])),
    }
    return summary


def index_assets(probe_blender: bool = False, max_probe: int = 80) -> dict[str, Any]:
    """Scan flat common-assets/{animals,animations,characters,foliage,hero_props,structures,weapons_props}
    and common-assets/env/ into gitignored common-assets/asset_catalog.json.
    """
    _ensure_standard_dirs()
    entries: list[dict[str, Any]] = []

    # 1. Scan flat common-assets/<category>/ directly (never nested under 3d/)
    for category in FLAT_3D_CATEGORIES:
        cat_dir = COMMON_ASSETS_DIR / category
        if not cat_dir.is_dir():
            continue
        for f in sorted(cat_dir.rglob("*")):
            if not f.is_file() or f.name == ".gitkeep":
                continue
            ext = f.suffix.lower().lstrip(".")
            if ext not in ("glb", "gltf", "fbx", "obj", "blend"):
                continue
            rel = f.relative_to(REPO_ROOT).as_posix()
            tokens = [t for t in re.split(r"[^a-z0-9]+", f.stem.lower()) if len(t) >= 2]
            tags = sorted(set([category] + tokens))
            entries.append(
                {
                    "name": f.stem,
                    "relative_path": rel,
                    "category": category,
                    "scope": "common",
                    "format": ext,
                    "tags": tags,
                    "file_size_kb": round(f.stat().st_size / 1024.0, 1),
                }
            )

    # 2. Scan common-assets/env/hdri/
    hdri_dir = COMMON_ASSETS_DIR / "env" / "hdri"
    if hdri_dir.exists():
        for f in sorted(hdri_dir.glob("*")):
            if f.is_file() and f.suffix.lower() in HDRI_EXTS:
                rel = f.relative_to(REPO_ROOT).as_posix()
                tags = sorted(set(["hdri", "sky"] + re.split(r"[^a-z0-9]+", f.stem.lower())))
                entries.append(
                    {
                        "name": f.stem,
                        "relative_path": rel,
                        "category": "hdri",
                        "scope": "common",
                        "format": f.suffix.lower().lstrip("."),
                        "tags": [t for t in tags if t],
                        "file_size_kb": round(f.stat().st_size / 1024.0, 1),
                    }
                )

    # 3. Scan common-assets/env/textures/<material_name>/
    tex_dir = COMMON_ASSETS_DIR / "env" / "textures"
    if tex_dir.exists():
        for mat_dir in sorted(tex_dir.iterdir()):
            if not mat_dir.is_dir():
                continue
            maps = sorted(p.name for p in mat_dir.glob("*") if p.is_file())
            if not maps:
                continue
            rel = mat_dir.relative_to(REPO_ROOT).as_posix()
            total_kb = sum(p.stat().st_size for p in mat_dir.glob("*") if p.is_file()) / 1024.0
            tags = sorted(set(["texture", "pbr"] + re.split(r"[^a-z0-9]+", mat_dir.name.lower())))
            entries.append(
                {
                    "name": mat_dir.name,
                    "relative_path": rel,
                    "category": "textures",
                    "scope": "common",
                    "format": "pbr_set",
                    "maps": maps,
                    "tags": [t for t in tags if t],
                    "file_size_kb": round(total_kb, 1),
                }
            )

    counts: dict[str, int] = defaultdict(int)
    for e in entries:
        counts[e["category"]] += 1

    catalog = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_assets": len(entries),
        "counts_by_category": dict(sorted(counts.items())),
        "assets": entries,
    }
    CATALOG_PATH.write_text(json.dumps(catalog, indent=2), encoding="utf-8")

    if probe_blender and entries:
        blender_exe = resolve_blender()
        script = BLENDER_LIB_DIR / "asset_convert_and_probe.py"
        run_cmd(
            [
                blender_exe,
                "--background",
                "--factory-startup",
                "--python",
                str(script),
                "--",
                "--probe-catalog",
                str(CATALOG_PATH),
                "--max-probe",
                str(max_probe),
            ],
            check=False,
        )
        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

    print(f"[asset_indexer] Indexed {catalog['total_assets']} assets -> {CATALOG_PATH}")
    return catalog


def load_or_build_catalog() -> dict[str, Any]:
    """Load assets/asset_catalog.json, rebuilding automatically if missing."""
    if not CATALOG_PATH.is_file():
        return index_assets(probe_blender=False)
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return index_assets(probe_blender=False)


def search_catalog(category: str, query: str, catalog: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Return best matching asset entry in assets/asset_catalog.json for a category + keyword query."""
    cat = catalog or load_or_build_catalog()
    q_tokens = set(t for t in re.split(r"[^a-z0-9]+", query.lower()) if len(t) >= 2)
    # Strip trailing plural 's' for matching ("horses" -> "horse", "palms" -> "palm")
    q_expanded = set(q_tokens)
    for t in q_tokens:
        if t.endswith("s") and len(t) > 3:
            q_expanded.add(t[:-1])

    best_score = 0
    best_item: dict[str, Any] | None = None
    for item in cat.get("assets", []):
        if item.get("category") != category:
            continue
        item_tags = set(item.get("tags") or [])
        score = len(q_expanded & item_tags) * 3
        name_l = item.get("name", "").lower()
        for t in q_expanded:
            if t in name_l:
                score += 2
        if score > best_score:
            best_score = score
            best_item = item
    return best_item
