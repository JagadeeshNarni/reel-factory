"""v4.2 Topic-Agnostic Beveled Architectural Archetypes & Environment Dressing (1 BU = 1m)."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy


def _box(bm: bmesh.types.BMesh, size: tuple[float, float, float], loc: tuple[float, float, float]) -> None:
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation(loc) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    )


def _add_bevel(obj: bpy.types.Object, width: float = 0.05, segments: int = 2) -> None:
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(32.0)


def _make_60_30_10(palette: list[str] | None, art_direction: dict | None = None) -> tuple[str, str, str]:
    pal = (art_direction or {}).get("palette") or {}
    dom = pal.get("dominant_60") or (palette[0] if palette else None) or "#B8976A"
    sec = pal.get("secondary_30") or (palette[1] if palette and len(palette) > 1 else None) or "#6B4F37"
    acc = pal.get("accent_10") or pal.get("accent") or "#E2AE4A"
    return dom, sec, acc


def build_parametric_landmark(
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    target_height_m: float = 30.0,
    palette: list[str] | None = None,
    prefix: str = "HeroLandmark",
    art_direction: dict | None = None,
) -> list[bpy.types.Object]:
    """Cohesive 60-30-10 beveled monumental architecture (ZERO random bathroom tiles,
    real recessed archway with steps & warm interior bounce light)."""
    s = target_height_m / 30.0
    dom_60, sec_30, acc_10 = _make_60_30_10(palette, art_direction)

    mat_dom = materials.make_plaster_wall(f"{prefix}_Dom60", dom_60, variation_seed=0)
    mat_dom_alt = materials.make_plaster_wall(f"{prefix}_Dom60Alt", dom_60, variation_seed=2)
    mat_sec = materials.make_weathered_stone(
        f"{prefix}_Sec30", sec_30, materials._vary_hex(sec_30, 5),
        bump_strength=0.32, scale=6.5, roughness_base=0.80, ao_distance=1.4, ao_strength=0.65,
        texture_keyword="stone_wall",
    )
    mat_wood = materials.make_aged_wood(f"{prefix}_DoorWood", "#3D281B", "#1F140D")
    # Dark recessed interior niche shadow stone (ZERO flat peach/cream glowing boxes!)
    mat_glow = materials.make_weathered_stone(
        f"{prefix}_NicheRecess", "#241E1A", "#100D0B",
        bump_strength=0.22, scale=8.0, roughness_base=0.88, ao_distance=1.2, ao_strength=0.72,
        texture_keyword="stone_wall",
    )
    mat_acc = materials.make_polished_gold(f"{prefix}_Accent10")

    bm_dom = bmesh.new()
    bm_alt = bmesh.new()
    bm_sec = bmesh.new()
    bm_door = bmesh.new()
    bm_glow = bmesh.new()
    bm_acc = bmesh.new()

    # 1. Stepped plinth & wide approach stairs (breaks flat ground slab contact)
    _box(bm_sec, (23.0 * s, 16.0 * s, 0.9 * s), (0.0, 0.0, 0.45 * s))
    _box(bm_sec, (21.6 * s, 14.8 * s, 0.7 * s), (0.0, 0.0, 1.25 * s))
    for st in range(4):
        _box(bm_sec, (7.6 * s - st * 0.4 * s, 1.2 * s, 0.35 * s), (0.0, -8.8 * s + st * 0.65 * s, 0.18 * s + st * 0.35 * s))

    # 2. Ground colonnade walls (60% dominant stone) + deep recessed framed archway
    z0 = 1.6 * s
    for sx in (-6.6 * s, 6.6 * s):
        _box(bm_dom, (6.6 * s, 12.6 * s, 7.6 * s), (sx, 0.0, z0 + 3.8 * s))
        # Engaged pilasters catching raking shadows
        for px in (-2.4 * s, 0.0, 2.4 * s):
            _box(bm_sec, (0.85 * s, 0.9 * s, 7.4 * s), (sx + px, -6.5 * s, z0 + 3.7 * s))
            _box(bm_sec, (1.15 * s, 1.15 * s, 0.45 * s), (sx + px, -6.5 * s, z0 + 7.25 * s))
            _box(bm_sec, (1.15 * s, 1.15 * s, 0.45 * s), (sx + px, -6.5 * s, z0 + 0.22 * s))

    # Portal frame + lintel + deeply recessed paneled dark wood double-door (ZERO flat glowing box!)
    _box(bm_dom, (7.2 * s, 4.2 * s, 7.6 * s), (0.0, 4.2 * s, z0 + 3.8 * s))
    _box(bm_sec, (7.4 * s, 1.1 * s, 1.2 * s), (0.0, -6.2 * s, z0 + 7.0 * s))
    _box(bm_sec, (0.7 * s, 0.9 * s, 5.8 * s), (-2.6 * s, 1.4 * s, z0 + 2.9 * s))
    _box(bm_sec, (0.7 * s, 0.9 * s, 5.8 * s), (2.6 * s, 1.4 * s, z0 + 2.9 * s))
    _box(bm_sec, (6.0 * s, 1.0 * s, 0.7 * s), (0.0, 1.4 * s, z0 + 5.7 * s))
    _box(bm_door, (4.6 * s, 0.45 * s, 5.4 * s), (0.0, 1.7 * s, z0 + 2.7 * s))
    # Subtle vertical wood center seam & horizontal rail bars
    _box(bm_glow, (0.14 * s, 0.52 * s, 5.4 * s), (0.0, 1.62 * s, z0 + 2.7 * s))
    for rz in (1.4, 3.0, 4.4):
        _box(bm_glow, (4.4 * s, 0.52 * s, 0.16 * s), (0.0, 1.62 * s, z0 + rz * s))

    # Deep overhanging cornice molding
    _box(bm_sec, (21.6 * s, 14.6 * s, 0.85 * s), (0.0, 0.0, z0 + 7.95 * s))
    _box(bm_dom_alt := bm_alt, (20.4 * s, 13.6 * s, 0.5 * s), (0.0, 0.0, z0 + 8.6 * s))

    # 3. Cohesive 5 stepped architectural stories (subtle value variation ONLY, carved niches & cornices)
    z_cursor = z0 + 8.85 * s
    for t in range(5):
        frac = t / 5.0
        w = 17.8 * s * (1.0 - frac * 0.48)
        d = 11.4 * s * (1.0 - frac * 0.46)
        th = (3.3 - frac * 0.35) * s
        body_bm = bm_dom if t % 2 == 0 else bm_dom_alt

        # Main cohesive masonry tier
        _box(body_bm, (w, d, th), (0.0, 0.0, z_cursor + th * 0.5))
        # Subtle recessed pilasters & molded framing ribs along front/back/sides
        for cx in (-0.38, -0.14, 0.14, 0.38):
            for cy_s in (-1.0, 1.0):
                _box(bm_sec, (w * 0.06, 0.55 * s, th * 0.92), (cx * w, cy_s * (d * 0.50 + 0.2 * s), z_cursor + th * 0.48))
        for cy in (-0.30, 0.30):
            for cx_s in (-1.0, 1.0):
                _box(bm_sec, (0.55 * s, d * 0.08, th * 0.92), (cx_s * (w * 0.50 + 0.2 * s), cy * d, z_cursor + th * 0.48))
        # Central subtle recessed window niche with warm faint glow
        _box(bm_glow, (w * 0.11, d * 1.02, th * 0.42), (0.0, 0.0, z_cursor + th * 0.46))
        _box(bm_sec, (w * 0.15, d * 1.05, 0.28 * s), (0.0, 0.0, z_cursor + th * 0.72))

        # Overhanging cornice ledge casting real AO/shadow line
        _box(bm_sec, (w * 1.07, d * 1.08, 0.42 * s), (0.0, 0.0, z_cursor + th + 0.21 * s))
        z_cursor += th + 0.42 * s

    # 4. Hammered brass/gold crown dome + spire finial (10% accent ONLY)
    top_r = 2.4 * s
    bmesh.ops.create_uvsphere(
        bm_acc, u_segments=24, v_segments=14, radius=top_r,
        matrix=Matrix.Translation((0.0, 0.0, z_cursor + top_r * 0.45)) @ Matrix.Diagonal((1.45, 0.95, 0.72, 1.0)),
    )
    bmesh.ops.create_cone(
        bm_acc, cap_ends=True, cap_tris=False, segments=16,
        radius1=0.34 * s, radius2=0.05 * s, depth=2.3 * s,
        matrix=Matrix.Translation((0.0, 0.0, z_cursor + top_r * 1.48)),
    )

    root = bpy.data.objects.new(prefix, None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)

    objs: list[bpy.types.Object] = [root]
    for label, bm, mat, sm, bev in (
        ("Dom60", bm_dom, mat_dom, False, 0.06),
        ("Dom60Alt", bm_dom_alt, mat_dom_alt, False, 0.05),
        ("Sec30", bm_sec, mat_sec, False, 0.05),
        ("DoorWood", bm_door, mat_wood, False, 0.03),
        ("InteriorGlow", bm_glow, mat_glow, False, 0.0),
        ("Accent10", bm_acc, mat_acc, True, 0.0),
    ):
        if len(bm.verts) == 0:
            bm.free()
            continue
        o = safe_bpy.link_bmesh_object(f"{prefix}_{label}", bm, material=mat, smooth=sm)
        if bev > 0.0:
            _add_bevel(o, width=bev * s, segments=2)
        o.parent = root
        objs.append(o)
    return objs


def build_urban_street_alley(
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    prefix: str = "UrbanStreet",
    art_direction: dict | None = None,
    wet_road: bool = True,
) -> list[bpy.types.Object]:
    """Build a deep receding TWO-SIDED urban street canyon (>=85m) with concrete & brick walls
    (ZERO cobblestones!), BOTH sides lit, dark charcoal wet asphalt with puddle mask,
    and distant city skyline silhouettes at the vanishing point."""
    dom_60, sec_30, acc_10 = _make_60_30_10(None, art_direction)
    mat_wall_a = materials.make_urban_concrete(f"{prefix}_ConcreteA", "#3A4048", variation_seed=0)
    mat_wall_b = materials.make_weathered_stone(f"{prefix}_BrickB", "#4A3A35", "#241C19", bump_strength=0.30, scale=8.0, roughness_base=0.78, texture_keyword="brick_wall")
    mat_curb = materials.make_weathered_stone(f"{prefix}_Curb", "#2F343C", "#1B1E24", bump_strength=0.22, scale=8.0, roughness_base=0.82, texture_keyword="concrete_wall")
    mat_road = materials.make_asphalt(f"{prefix}_WetRoad", wet=wet_road)
    mat_metal = materials.make_brushed_metal(f"{prefix}_Metal", "#252930", roughness=0.40)
    mat_unlit = materials.make_weathered_stone(f"{prefix}_UnlitWin", "#12161D", "#0A0C10", bump_strength=0.05, scale=4.0, roughness_base=0.12, texture_keyword=None)
    mat_warm_win = materials.make_warm_interior_glow(f"{prefix}_WarmWin", "#E8A250", strength=3.4)
    mat_cool_sign = materials.make_warm_interior_glow(f"{prefix}_SignCool", "#42BBE0", strength=4.2)
    mat_acc_sign = materials.make_warm_interior_glow(f"{prefix}_SignAcc", acc_10, strength=4.6)

    bm_a, bm_b, bm_curb, bm_road, bm_met, bm_un, bm_ww, bm_sc, bm_sa = (bmesh.new() for _ in range(9))

    # Dark charcoal wet asphalt roadway (96m) + raised concrete curbs/sidewalks
    _box(bm_road, (13.0, 96.0, 0.14), (0.0, 28.0, 0.07))
    for sx in (-8.4, 8.4):
        _box(bm_curb, (4.2, 96.0, 0.32), (sx, 28.0, 0.16))

    # Flanking multi-height concrete & brick facades receding deep into perspective
    building_specs = [
        (-13.8, -6.0, 8.4, 11.0, 14.0, 0),
        (-14.2, 6.0, 9.0, 12.0, 22.0, 1),
        (-13.6, 19.5, 8.2, 13.0, 16.5, 0),
        (-14.0, 34.0, 8.6, 14.0, 24.5, 1),
        (-13.8, 50.0, 8.4, 14.0, 18.0, 0),
        (13.8, -5.0, 8.4, 11.0, 17.5, 1),
        (14.0, 8.0, 9.0, 12.5, 13.5, 0),
        (13.6, 21.5, 8.2, 12.5, 21.5, 1),
        (14.2, 36.0, 8.8, 14.0, 15.5, 0),
        (13.8, 51.5, 8.4, 14.0, 23.0, 1),
    ]
    for bx, by, bw, bd, bh, side in building_specs:
        target_bm = bm_a if side == 0 else bm_b
        _box(target_bm, (bw, bd, bh), (bx, by, bh * 0.5))
        _box(bm_curb, (bw + 0.45, bd + 0.45, 0.65), (bx, by, bh + 0.32))
        face_x = bx + (bw * 0.5 if bx < 0 else -bw * 0.5)
        sign_dir = 1.0 if bx < 0 else -1.0

        # Ground-floor storefront awning + framed dark glass shopfront (NO solid cream rectangle!)
        _box(bm_met, (1.45, bd * 0.86, 0.24), (face_x + sign_dir * 0.72, by, 3.3))
        _box(bm_met, (0.28, bd * 0.60, 2.7), (face_x + sign_dir * 0.06, by, 1.55))
        _box(bm_un, (0.18, bd * 0.54, 2.35), (face_x + sign_dir * 0.12, by, 1.55))
        # Subtle warm interior strip inside dark shopfront glass
        _box(bm_ww, (0.12, bd * 0.18, 0.22), (face_x + sign_dir * 0.16, by, 2.35))
        for mx in (-0.18, 0.0, 0.18):
            _box(bm_met, (0.24, 0.10, 2.45), (face_x + sign_dir * 0.18, by + mx * bd, 1.55))

        # Framed recessed windows with dark mullions & varied lit vs unlit panes
        rows = int(bh // 3.4)
        for r in range(1, rows):
            wz = r * 3.3 + 0.8
            for wy in (by - 3.3, by, by + 3.3):
                sel = (r * 3 + int(abs(wy))) % 5
                win_bm = bm_un if sel in (0, 2) else (bm_ww if sel in (1, 4) else bm_sc)
                _box(bm_met, (0.26, 1.55, 1.75), (face_x + sign_dir * 0.06, wy, wz))
                _box(win_bm, (0.18, 1.25, 1.45), (face_x + sign_dir * 0.12, wy, wz))
                _box(bm_met, (0.26, 0.10, 1.55), (face_x + sign_dir * 0.14, wy, wz))
                _box(bm_met, (0.50, 1.80, 0.16), (face_x + sign_dir * 0.24, wy, wz - 0.86))

        # Dark metal-framed vertical glowing signboard projecting into street canyon
        if by < 30.0:
            sb_bm = bm_sa if bx < 0 else bm_sc
            _box(bm_met, (0.36, 1.85, 4.4), (face_x + sign_dir * 1.15, by - 1.4, 6.2))
            _box(sb_bm, (0.42, 1.45, 3.9), (face_x + sign_dir * 1.15, by - 1.4, 6.2))
            _box(bm_met, (1.2, 0.22, 0.22), (face_x + sign_dir * 0.55, by - 1.4, 8.0))
            _box(bm_met, (1.2, 0.22, 0.22), (face_x + sign_dir * 0.55, by - 1.4, 4.4))

    # Overhead street utility cables across the canyon
    for cy in (2.0, 14.0, 28.0):
        _box(bm_met, (19.0, 0.08, 0.08), (0.0, cy, 9.2))
        _box(bm_met, (19.0, 0.07, 0.07), (0.0, cy + 1.8, 10.4))

    # Distant city skyline silhouettes with tiny scattered window dots closing the horizon cleanly
    for sx, sy, sw, sd, sh in [
        (-8.0, 88.0, 11.0, 10.0, 32.0),
        (1.5, 96.0, 13.0, 12.0, 44.0),
        (11.0, 86.0, 10.0, 10.0, 28.0),
        (-16.0, 92.0, 12.0, 12.0, 38.0),
    ]:
        _box(bm_a, (sw, sd, sh), (sx, sy, sh * 0.5))
        for wr in range(3, int(sh // 4.5)):
            for wx in (-2.5, 0.5, 3.0):
                if (wr + int(abs(sx + wx))) % 2 == 0:
                    _box(bm_ww, (0.7, 0.2, 0.8), (sx + wx, sy - sd * 0.51, wr * 4.2))

    # Streetlamps along BOTH curbs lighting BOTH left and right facades + dark asphalt pools
    lamp_positions = [(-6.4, -2.0), (6.4, -1.0), (-6.4, 11.5), (6.4, 13.0), (-6.4, 28.0), (6.4, 29.0)]
    root = bpy.data.objects.new(prefix, None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)

    for idx, (lx, ly) in enumerate(lamp_positions):
        arm_dir = 1.0 if lx < 0 else -1.0
        _box(bm_met, (0.24, 0.24, 5.6), (lx, ly, 2.8))
        _box(bm_met, (1.8, 0.22, 0.18), (lx + arm_dir * 0.85, ly, 5.5))
        _box(bm_ww, (0.58, 0.36, 0.20), (lx + arm_dir * 1.55, ly, 5.32))

        ld = bpy.data.lights.new(f"{prefix}_LampSpot_{idx}", type="SPOT")
        ld.energy = 1650.0 if idx < 2 else 1200.0
        ld.color = (1.0, 0.74, 0.42) if idx % 2 == 0 else (0.48, 0.82, 1.0)
        ld.spot_size = math.radians(88.0)
        ld.spot_blend = 0.60
        ld.shadow_soft_size = 0.5
        lo = bpy.data.objects.new(f"{prefix}_LampSpot_{idx}", ld)
        lo.location = (lx + arm_dir * 1.55, ly, 5.1)
        # Keep urban street camera slightly more centered so BOTH left and right facades read clearly
        lo.rotation_euler = (math.radians(8.0), math.radians(arm_dir * -24.0), 0.0)
        bpy.context.scene.collection.objects.link(lo)
        lo.parent = root

    objs: list[bpy.types.Object] = [root]
    for label, bm, mat, bev in (
        ("ConcreteA", bm_a, mat_wall_a, 0.05),
        ("BrickB", bm_b, mat_wall_b, 0.05),
        ("Curb", bm_curb, mat_curb, 0.03),
        ("Road", bm_road, mat_road, 0.0),
        ("Metal", bm_met, mat_metal, 0.02),
        ("UnlitWin", bm_un, mat_unlit, 0.0),
        ("WarmWin", bm_ww, mat_warm_win, 0.0),
        ("SignCool", bm_sc, mat_cool_sign, 0.0),
        ("SignAcc", bm_sa, mat_acc_sign, 0.0),
    ):
        if len(bm.verts) == 0:
            bm.free()
            continue
        o = safe_bpy.link_bmesh_object(f"{prefix}_{label}", bm, material=mat, smooth=False)
        if bev > 0.0:
            _add_bevel(o, width=bev, segments=2)
        o.parent = root
        objs.append(o)
    return objs


def build_background_dressing(
    art_direction: dict | None = None,
    prefix: str = "EnvDressing",
    is_urban: bool = False,
) -> list[bpy.types.Object]:
    """Add low-poly distant buildings & soft rolling backdrop blocks so the horizon never looks bare."""
    dom_60, sec_30, _ = _make_60_30_10(None, art_direction)
    bm = bmesh.new()
    if is_urban:
        mat_bg = materials.make_urban_concrete(f"{prefix}_BG", "#2F343D", variation_seed=1)
        for bx, by, bw, bd, bh in [
            (-36, 48, 16, 14, 34), (-14, 54, 18, 16, 42), (16, 52, 20, 14, 38), (38, 46, 16, 16, 29),
        ]:
            _box(bm, (bw, bd, bh), (bx, by, bh * 0.5))
    else:
        mat_bg = materials.make_plaster_wall(f"{prefix}_BG", materials._vary_hex(dom_60, 2), variation_seed=2)
        # Secondary plaza buildings flanking midground/background + low perimeter wall
        for bx, by, bw, bd, bh in [
            (-26, 8, 11, 9, 7.2), (-29, 22, 14, 11, 8.8), (27, 10, 12, 10, 7.6), (30, 24, 13, 12, 9.2),
            (-16, 36, 15, 11, 8.4), (16, 38, 16, 12, 9.6),
        ]:
            _box(bm, (bw, bd, bh), (bx, by, bh * 0.5))
            _box(bm, (bw + 0.8, bd + 0.8, 0.5), (bx, by, bh + 0.25))
    o = safe_bpy.link_bmesh_object(f"{prefix}_Skyline", bm, material=mat_bg, smooth=False)
    _add_bevel(o, width=0.06, segments=1)
    return [o]


def build_interior_room(
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    width_m: float = 12.0,
    depth_m: float = 12.0,
    height_m: float = 5.0,
    prefix: str = "InteriorHall",
) -> list[bpy.types.Object]:
    """Build a generic stone/wood interior hall with corner columns & hearth backdrop for indoor scenes."""
    wall_mat = materials.make_weathered_stone(f"{prefix}_Wall", "#6B5E50", "#383028", bump_strength=0.30, scale=5.0)
    wood_mat = materials.make_aged_wood(f"{prefix}_Beam")

    bm_w = bmesh.new()
    bm_b = bmesh.new()
    hw, hd = width_m * 0.5, depth_m * 0.5
    _box(bm_w, (width_m, 0.4, height_m), (0.0, hd, height_m * 0.5))
    _box(bm_w, (0.4, depth_m, height_m), (-hw, 0.0, height_m * 0.5))
    _box(bm_w, (0.4, depth_m, height_m), (hw, 0.0, height_m * 0.5))
    for sx in (-hw + 0.8, hw - 0.8):
        for sy in (-hd + 1.2, hd - 0.8):
            _box(bm_w, (0.55, 0.55, height_m), (sx, sy, height_m * 0.5))
    for by in (-2.5, 0.0, 2.5):
        _box(bm_b, (width_m, 0.35, 0.38), (0.0, by, height_m - 0.25))

    root = bpy.data.objects.new(prefix, None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)
    w_obj = safe_bpy.link_bmesh_object(f"{prefix}_Walls", bm_w, material=wall_mat, smooth=False)
    _add_bevel(w_obj, width=0.04, segments=2)
    w_obj.parent = root
    b_obj = safe_bpy.link_bmesh_object(f"{prefix}_Beams", bm_b, material=wood_mat, smooth=False)
    _add_bevel(b_obj, width=0.03, segments=2)
    b_obj.parent = root
    return [root, w_obj, b_obj]
