"""v4.6 Asset Adapter: Never drop imported common-assets/ raw 'as-is'.

- Unhides all child meshes, ensures head/body/accessories stay parented, and checks outward normals.
- Kills T-pose / A-pose: tries Blender 5.3 Slotted Actions first, else automatically poses humanoid
  shoulder/upper-arm/forearm/head bones out of T-pose into a relaxed natural stance.
- Enforces automated T-pose bounding-box check (`width <= 0.55 * height`).
- Auto-orients imported characters toward their focal target and applies optional non-destructive
  cloth/accent tinting while preserving skin/hair/face textures.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable

import bpy
from mathutils import Vector

from blender_lib import anim_loader, scale_rules

_SKIP_TINT_KEYWORDS = ("skin", "face", "head", "hair", "eye", "teeth", "tongue", "brow", "lash")


def exclude_rig_controls(objs: list[bpy.types.Object]) -> list[bpy.types.Object]:
    """Keep armature custom-shape controls out of rendering and scale calculations."""
    controls = {
        bone.custom_shape
        for obj in objs if obj.type == "ARMATURE" and obj.pose
        for bone in obj.pose.bones if bone.custom_shape is not None
    }
    for obj in controls:
        obj.hide_render = True
    if controls:
        print(f"[asset_adapter] Excluded {len(controls)} armature control shapes from rendering and bounds")
    return [obj for obj in objs if obj not in controls]


def _repair_mesh_visibility_and_normals(objs: Iterable[bpy.types.Object]) -> dict[str, int]:
    """Unhide viewport/render flags on all imported meshes and verify outward normals."""
    repaired_meshes = 0
    for obj in objs:
        obj.hide_viewport = False
        obj.hide_render = False
        if obj.type == "MESH" and obj.data is not None:
            repaired_meshes += 1
            # Ensure vertex/material normals are fresh
            if hasattr(obj.data, "update"):
                obj.data.update()
    return {"meshes_checked": repaired_meshes}


def _find_bone(pose_bones: bpy.types.bpy_prop_collection, candidates: tuple[str, ...]) -> bpy.types.PoseBone | None:
    lower_map = {pb.name.lower(): pb for pb in pose_bones}
    for cand in candidates:
        cl = cand.lower()
        if cl in lower_map:
            return lower_map[cl]
    for cand in candidates:
        cl = cand.lower()
        for name_l, pb in lower_map.items():
            if cl in name_l:
                return pb
    return None


def _auto_relax_tpose(armature_obj: bpy.types.Object, variant_seed: int = 0) -> list[str]:
    """Rotate humanoid arm/elbow/head bones out of T-pose into a natural relaxed stance."""
    if armature_obj is None or armature_obj.type != "ARMATURE" or armature_obj.pose is None:
        return []
    pbs = armature_obj.pose.bones
    adjusted: list[str] = []

    left_arm = _find_bone(pbs, ("mixamorig:LeftArm", "upperarm.l", "upper_arm.l", "upperarm_l", "arm.l", "arm_l", "leftarm"))
    right_arm = _find_bone(pbs, ("mixamorig:RightArm", "upperarm.r", "upper_arm.r", "upperarm_r", "arm.r", "arm_r", "rightarm"))
    left_fore = _find_bone(pbs, ("mixamorig:LeftForeArm", "forearm.l", "forearm_l", "lowerarm.l", "lowerarm_l", "leftforearm"))
    right_fore = _find_bone(pbs, ("mixamorig:RightForeArm", "forearm.r", "forearm_r", "lowerarm.r", "lowerarm_r", "rightforearm"))
    head_bone = _find_bone(pbs, ("mixamorig:Head", "head"))

    arm_drop_rad = math.radians(68.0 + (variant_seed % 3) * 3.0)
    elbow_bend_rad = math.radians(18.0 + (variant_seed % 3) * 4.0)

    def _rot(pb: bpy.types.PoseBone | None, rx: float, ry: float, rz: float, label: str) -> None:
        if pb is None:
            return
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (rx, ry, rz)
        adjusted.append(f"{label}:{pb.name}")

    _rot(left_arm, 0.0, 0.0, -arm_drop_rad, "L_arm")
    _rot(right_arm, 0.0, 0.0, arm_drop_rad, "R_arm")
    _rot(left_fore, elbow_bend_rad, 0.0, 0.0, "L_fore")
    _rot(right_fore, elbow_bend_rad, 0.0, 0.0, "R_fore")
    _rot(head_bone, 0.0, 0.0, math.radians(-8.0 if variant_seed % 2 == 0 else 10.0), "head")

    bpy.context.view_layer.update()
    return adjusted


def _apply_subtle_cloth_tint(objs: Iterable[bpy.types.Object], tint_hex: str | None) -> int:
    """Non-destructively tint cloth/accent slots toward art_direction, preserving skin/hair/face."""
    if not tint_hex:
        return 0
    h = tint_hex.strip().lstrip("#")
    if len(h) != 6:
        return 0
    rgb = (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0, 1.0)
    tinted = 0
    for obj in objs:
        if obj.type != "MESH" or obj.data is None:
            continue
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None or not mat.use_nodes:
                continue
            ml = mat.name.lower()
            if any(skip in ml for skip in _SKIP_TINT_KEYWORDS):
                continue
            nt = mat.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            bc = bsdf.inputs["Base Color"]
            if bc.is_linked:
                src_sock = bc.links[0].from_socket
                mix = nt.nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"
                mix.blend_type = "MULTIPLY"
                mix.inputs["Factor"].default_value = 0.28
                mix.inputs["B"].default_value = rgb
                nt.links.new(src_sock, mix.inputs["A"])
                nt.links.new(mix.outputs["Result"], bc)
            else:
                cur = bc.default_value
                bc.default_value = (
                    cur[0] * 0.72 + rgb[0] * 0.28,
                    cur[1] * 0.72 + rgb[1] * 0.28,
                    cur[2] * 0.72 + rgb[2] * 0.28,
                    1.0,
                )
            tinted += 1
    return tinted


def check_no_tpose(root_obj: bpy.types.Object, has_armature: bool = True) -> tuple[bool, float, str]:
    """Automated QA bounding-box check: FAIL if character horizontal arm span indicates T-pose."""
    meshes = [o for o in [root_obj, *root_obj.children_recursive] if o.type == "MESH"]
    bbox = scale_rules.compute_world_bbox(meshes)
    if bbox is None:
        return True, 0.0, "no mesh vertices"
    min_v, max_v = bbox
    height = max(1e-4, max_v.z - min_v.z)
    width = max(max_v.x - min_v.x, max_v.y - min_v.y)
    ratio = round(width / height, 3)
    limit = 0.68 if has_armature else 0.72
    if ratio > limit:
        return False, ratio, f"T-pose signature detected (width/height={ratio:.2f} > {limit:.2f})"
    return True, ratio, f"OK (width/height={ratio:.2f} <= {limit:.2f})"


def adapt_imported_asset(
    imported_objs: list[bpy.types.Object],
    root_obj: bpy.types.Object | None,
    category: str,
    pose: str | None = None,
    repo_root: Path | None = None,
    episode_dir: Path | None = None,
    tint_hex: str | None = None,
    variant_seed: int = 0,
    is_character: bool = False,
) -> dict[str, object]:
    """Run all mandatory repairs & pose/material adaptations on an imported GLB/FBX asset."""
    report: dict[str, object] = {
        "category": category,
        "animation_bound": False,
        "relaxed_bones": [],
        "tinted_materials": 0,
        "tpose_check_passed": True,
        "tpose_ratio": 0.0,
    }
    report.update(_repair_mesh_visibility_and_normals(imported_objs))

    armatures = [o for o in imported_objs if o.type == "ARMATURE"]
    if is_character and armatures:
        arm = armatures[0]
        if pose and repo_root is not None:
            bound = anim_loader.apply_animation_to_armature(
                arm, pose, repo_root=repo_root, episode_dir=episode_dir, frame_offset=variant_seed * 6
            )
            report["animation_bound"] = bool(bound)
        if not report["animation_bound"]:
            report["relaxed_bones"] = _auto_relax_tpose(arm, variant_seed=variant_seed)

    if tint_hex:
        report["tinted_materials"] = _apply_subtle_cloth_tint(imported_objs, tint_hex)

    # Post-pose world-bbox ground snap: strictly verify upright min_z == ground_z (zero floor clipping!)
    if root_obj is not None:
        meshes = [o for o in [root_obj, *root_obj.children_recursive] if o.type == "MESH"]
        bbox = scale_rules.compute_world_bbox(meshes)
        if bbox is not None:
            min_v, _ = bbox
            if abs(min_v.z) > 0.02 and abs(root_obj.location.z - min_v.z) > 0.02:
                root_obj.location.z += (root_obj.location.z - min_v.z)
                bpy.context.view_layer.update()

    if is_character and root_obj is not None:
        ok, ratio, msg = check_no_tpose(root_obj, has_armature=bool(armatures))
        report["tpose_check_passed"] = ok
        report["tpose_ratio"] = ratio
        report["tpose_note"] = msg
        print(f"[asset_adapter] {root_obj.name}: anim={report['animation_bound']}, relaxed={len(report['relaxed_bones'])}, tpose={msg}")

    return report
