"""Blender 5.3 Slotted Actions Animation Loader for common-assets/animations/ and assets/animations/."""

from __future__ import annotations

from pathlib import Path

import bpy

ACTION_SYNONYMS: dict[str, tuple[str, ...]] = {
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


def find_animation_file(
    pose_or_action: str,
    repo_root: Path,
    episode_dir: Path | None = None,
) -> Path | None:
    """Resolve an animation .fbx/.glb from video-specific assets/animations/ first, then common-assets/animations/."""
    search_dirs: list[Path] = []
    if episode_dir is not None:
        search_dirs.append(episode_dir / "assets" / "animations")
    search_dirs.extend(
        [
            repo_root / "assets" / "animations",
            repo_root / "common-assets" / "animations",
        ]
    )

    key = pose_or_action.lower().strip()
    keywords = ACTION_SYNONYMS.get(key, (key, "general", "movement_basic"))

    for folder in search_dirs:
        if not folder.exists():
            continue
        files = sorted(list(folder.glob("*.fbx")) + list(folder.glob("*.glb")))
        if not files:
            continue
        for kw in keywords:
            for f in files:
                if kw in f.stem.lower():
                    return f
        # Fallback to first general/movement clip in folder
        return files[0]
    return None


def _configure_slotted_action_cyclic(
    action: bpy.types.Action,
    slot: object | None,
    frame_offset: int = 0,
) -> int:
    """Traverse F-curves via Blender 5.3 Slotted Action API: action.layers[0].strips[0].channelbag(slot)."""
    fcurve_count = 0
    try:
        if hasattr(action, "layers") and len(action.layers) > 0 and slot is not None:
            layer = action.layers[0]
            if hasattr(layer, "strips") and len(layer.strips) > 0:
                strip = layer.strips[0]
                if hasattr(strip, "channelbag"):
                    cbag = strip.channelbag(slot)
                    if cbag is not None and hasattr(cbag, "fcurves"):
                        for fc in cbag.fcurves:
                            fcurve_count += 1
                            if frame_offset != 0:
                                for kp in fc.keyframe_points:
                                    kp.co.x += frame_offset
                                    kp.handle_left.x += frame_offset
                                    kp.handle_right.x += frame_offset
                            try:
                                mod = fc.modifiers.new(type="CYCLES")
                                mod.mode_before = "REPEAT"
                                mod.mode_after = "REPEAT"
                            except Exception:
                                pass
    except Exception as exc:
        print(f"[anim_loader] Slotted channelbag traversal note: {exc}")
    return fcurve_count


def bind_action_to_armature(
    armature_obj: bpy.types.Object,
    action: bpy.types.Action,
    cyclic: bool = True,
    frame_offset: int = 0,
) -> bool:
    """Bind an Action to an Armature using Blender 5.3 Slotted Actions (explicitly sets BOTH action & action_slot)."""
    if armature_obj is None or armature_obj.type != "ARMATURE" or action is None:
        return False

    if armature_obj.animation_data is None:
        armature_obj.animation_data_create()

    anim_data = armature_obj.animation_data
    anim_data.action = action

    chosen_slot = None
    if hasattr(action, "slots") and len(action.slots) > 0:
        # Prefer slot targeting OBJECT / matching armature, else slots[0]
        for s in action.slots:
            if getattr(s, "target_id_type", "") == "OBJECT":
                chosen_slot = s
                break
        if chosen_slot is None:
            chosen_slot = action.slots[0]
        if hasattr(anim_data, "action_slot"):
            anim_data.action_slot = chosen_slot

    if cyclic or frame_offset != 0:
        _configure_slotted_action_cyclic(action, chosen_slot, frame_offset=frame_offset)

    return True


def apply_animation_to_armature(
    armature_obj: bpy.types.Object,
    pose_or_action: str,
    repo_root: Path,
    episode_dir: Path | None = None,
    frame_offset: int = 0,
) -> bool:
    """Load a matching animation clip from common-assets/animations/ (or assets/animations/)
    and bind its Action to armature_obj via Blender 5.3 Slotted Actions.
    """
    if armature_obj is None or armature_obj.type != "ARMATURE":
        return False

    anim_path = find_animation_file(pose_or_action, repo_root=repo_root, episode_dir=episode_dir)
    if anim_path is None:
        return False

    before_objs = set(bpy.data.objects)
    before_actions = set(bpy.data.actions)

    try:
        if anim_path.suffix.lower() == ".fbx":
            bpy.ops.import_scene.fbx(filepath=str(anim_path))
        else:
            bpy.ops.import_scene.gltf(filepath=str(anim_path))
    except Exception as exc:
        print(f"[anim_loader] Import failed for {anim_path.name}: {exc}")
        return False

    new_objs = [o for o in bpy.data.objects if o not in before_objs]
    new_actions = [a for a in bpy.data.actions if a not in before_actions]

    # Remove temporary imported rig/helper objects while keeping the imported Action(s)
    for o in new_objs:
        bpy.data.objects.remove(o, do_unlink=True)

    if not new_actions:
        return False

    # Pick best matching action name
    key = pose_or_action.lower()
    chosen = next((a for a in new_actions if key in a.name.lower()), new_actions[0])
    ok = bind_action_to_armature(armature_obj, chosen, cyclic=True, frame_offset=frame_offset)
    if ok:
        print(f"[anim_loader] Bound Blender 5.3 slotted action '{chosen.name}' -> '{armature_obj.name}'")
    return ok
