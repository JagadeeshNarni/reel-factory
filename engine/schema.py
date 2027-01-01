"""Pydantic schemas and strict platform validators for reel-factory."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

URL_PATTERN = re.compile(r"https?://\S+")


def twitter_weighted_length(text: str) -> int:
    """Compute X/Twitter weighted character count (URLs=23, emojis/astral=2)."""
    urls = URL_PATTERN.findall(text)
    stripped = URL_PATTERN.sub("", text)
    weight = len(urls) * 23
    for ch in stripped:
        code = ord(ch)
        # Supplementary plane emojis / wide CJK / variation-paired symbols
        if code > 0xFFFF or (0x2600 <= code <= 0x27BF):
            weight += 2
        else:
            weight += 1
    return weight


VideoFormat = Literal["short", "youtube"]
EndingMode = Literal["auto", "follow", "next_part", "youtube_cta"]
BeatRole = Literal["hook", "reveal_bridge", "body", "outro_cta"]
BeatEmotion = Literal[
    "curious_hook",
    "excited",
    "suspense",
    "dramatic_reveal",
    "warm_storyteller",
    "urgent_cliffhanger",
    "energetic_cta",
]
SeriesApprovalStatus = Literal[
    "planned",
    "part1_awaiting_confirmation",
    "part1_rework_requested",
    "approved_for_remaining",
    "completed",
]


class ArtPaletteSpec(BaseModel):
    primary: str
    secondary: str
    accent: str
    background_dark: str
    background_light: str
    dominant_60: str | None = None
    secondary_30: str | None = None
    accent_10: str | None = None
    environment_tones: list[str] = Field(default_factory=list)
    character_tones: list[str] = Field(default_factory=list)
    hero_structure_tones: list[str] = Field(default_factory=list)
    danger_or_vfx_accent: str


class TypographySpec(BaseModel):
    display_font: str
    subtitle_font: str
    subtitle_text_color: str
    subtitle_highlight_color: str
    subtitle_bg_color: str
    subtitle_bg_opacity: float = Field(default=0.72, ge=0.0, le=1.0)
    subtitle_stroke_color: str
    subtitle_weight: int = Field(default=700, ge=400, le=900)


class Render2DSpec(BaseModel):
    surface_texture: Literal["none", "paper", "fabric", "film_grain", "halftone", "grid"] = "none"
    stroke_style: Literal["none", "solid", "dashed", "ink_rough"] = "none"
    subject_shadow_opacity: float = Field(default=0.35, ge=0.0, le=0.85)
    background_dim_factor: float = Field(default=0.12, ge=0.0, le=0.65)
    motion_feel: Literal["snappy", "cinematic_slow", "energetic", "suspenseful"] = "cinematic_slow"
    spring_damping: float = Field(default=16.0, ge=6.0, le=40.0)
    transition_style: Literal["cut", "crossfade", "wipe", "zoom_match"] = "crossfade"


class Render3DSpec(BaseModel):
    hdri_search_query: str = "clear sky outdoor"
    sun_elevation_deg: float = Field(default=32.0, ge=-10.0, le=89.0)
    sun_azimuth_deg: float = Field(default=135.0, ge=0.0, le=360.0)
    sun_color_hex: str
    sun_intensity: float = Field(default=2.8, ge=0.0, le=20.0)
    ambient_fill_hex: str
    ambient_fill_strength: float = Field(default=0.45, ge=0.1, le=2.0)
    rim_light_color_hex: str = "#DCE8FF"
    rim_light_intensity: float = Field(default=2.4, ge=0.2, le=8.0)
    fog_density: float = Field(default=0.008, ge=0.0, le=0.2)
    fog_start_m: float = Field(default=24.0, ge=4.0, le=200.0)
    fog_color_hex: str
    agx_look: Literal[
        "AgX - Base Contrast",
        "AgX - Medium High Contrast",
        "AgX - High Contrast",
        "AgX - Punchy",
    ] = "AgX - Medium High Contrast"
    exposure: float = Field(default=-0.18, ge=-0.6, le=0.4)
    vignette_strength: float = Field(default=0.22, ge=0.0, le=1.0)
    bloom_threshold: float = Field(default=1.8, ge=0.8, le=4.0)
    camera_lens_mm: float = Field(default=35.0, ge=14.0, le=120.0)
    dof_fstop: float = Field(default=4.0, ge=1.2, le=16.0)
    material_finish: Literal[
        "weathered_realistic",
        "clean_modern",
        "stylized_matte",
        "metallic_scifi",
        "painterly",
    ] = "weathered_realistic"
    building_palette: list[str] = Field(default_factory=list)


class MapStyleSpec(BaseModel):
    tile_style: Literal[
        "satellite",
        "dark_matter",
        "positron_light",
        "terrain_relief",
        "voyager",
    ] = "satellite"
    route_line_color: str
    route_glow_color: str
    pin_color: str
    label_text_color: str
    label_bg_color: str


class BeatVisualOverride(BaseModel):
    sun_elevation_deg: float | None = Field(default=None, ge=-10.0, le=89.0)
    sun_azimuth_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    sun_color_hex: str | None = None
    sun_intensity: float | None = Field(default=None, ge=0.0, le=20.0)
    ambient_fill_hex: str | None = None
    fog_density: float | None = Field(default=None, ge=0.0, le=0.2)
    fog_color_hex: str | None = None
    exposure: float | None = Field(default=None, ge=-1.0, le=0.5)
    hdri_search_query: str | None = None
    primary_color: str | None = None
    accent_color: str | None = None
    background_color: str | None = None
    vfx_tint_hex: str | None = None
    surface_texture: Literal["none", "paper", "fabric", "film_grain", "halftone", "grid"] | None = None
    motion_feel: Literal["snappy", "cinematic_slow", "energetic", "suspenseful"] | None = None


class ArtDirectionSpec(BaseModel):
    visual_treatment: str
    source: Literal["extracted_from_refs", "topic_generated", "user_directed", "series_locked"] = "topic_generated"
    palette: ArtPaletteSpec
    typography: TypographySpec
    render_2d: Render2DSpec
    render_3d: Render3DSpec
    map_style: MapStyleSpec
    beat_overrides: dict[str, BeatVisualOverride] = Field(default_factory=dict)


class StoryBible(BaseModel):
    protagonist: str
    setting: str
    visual_motif: str
    three_act_arc: list[str] = Field(min_length=3, max_length=3)
    payoff_or_twist: str
    locked_character_appearance: str


class StoryBrief(BaseModel):
    episode_id: str
    topic: str
    mode: Literal["real", "fiction"]
    style: str = "dynamic"
    language: str = "en"
    format: VideoFormat = "short"
    ending_mode: EndingMode = "auto"
    series_id: str | None = None
    part_number: int | None = None
    total_parts: int | None = None
    series_badge: str | None = None
    title: str
    hook: str
    premise: str
    target_duration_sec: float = Field(default=60.0, ge=8.0, le=600.0)
    source_notes: list[str] = Field(default_factory=list)
    key_story_beats: list[str] = Field(default_factory=list)
    story_bible: StoryBible | None = None
    spatial_cues: list[str] = Field(default_factory=list)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @model_validator(mode="after")
    def _validate_mode_requirements(self) -> "StoryBrief":
        if self.mode == "real" and not self.source_notes:
            raise ValueError("real mode requires at least one source_notes entry.")
        if self.mode == "fiction" and self.story_bible is None:
            raise ValueError("fiction mode requires a populated story_bible.")
        return self


class CharacterPalette(BaseModel):
    skin: str | None = None
    hair: str | None = None
    outfit_primary: str | None = None
    outfit_secondary: str | None = None
    accent: str | None = None


class HumanCastItem(BaseModel):
    role: str
    pose: str = "standing"
    action: str | None = None
    count: int = Field(default=1, ge=1, le=30)
    size_class: Literal["human_adult", "human_child"] = "human_adult"
    height_m: float | None = Field(default=None, ge=0.5, le=2.4)
    silhouette_style: Literal["fitted", "layered_robe", "armored", "cloak", "casual"] = "casual"
    headgear_type: Literal["none", "crown", "helmet", "hat", "hood", "turban"] = "none"
    held_item: str | None = None
    palette: CharacterPalette | None = None


class RouteWaypoint(BaseModel):
    name: str
    lat: float
    lon: float
    x: float = 0.0
    y: float = 0.0
    era_label: str | None = None


class MapSpec(BaseModel):
    mode: Literal["osm_3d", "route_2d"] = "osm_3d"
    place_name: str | None = None
    lat: float | None = None
    lon: float | None = None
    radius_m: int = Field(default=500, ge=100, le=2000)
    osm_layout_file: str | None = None
    basemap_image: str | None = None
    route_title: str | None = None
    waypoints: list[RouteWaypoint] = Field(default_factory=list)


LightingMood = Literal[
    "golden_hour",
    "bright_day",
    "overcast_moody",
    "blue_hour",
    "night_moonlit",
    "night_neon",
    "indoor_warm_fire",
    "indoor_dramatic",
    "clear_daylight",
    "mountain_dusk",
    "night_stars",
]


class SceneCast(BaseModel):
    environment_type: str = "outdoor_plaza"
    era: str | None = None
    biome: str | None = None
    genre: str | None = None
    hdri_preset: LightingMood = "golden_hour"
    lighting_mood: LightingMood | None = None
    humans: list[HumanCastItem] = Field(default_factory=list)
    animals: list[str] = Field(default_factory=list)
    foliage: list[str] = Field(default_factory=list)
    trees: int = 0
    props: list[str] = Field(default_factory=list)
    vfx: list[str] = Field(default_factory=list)
    particles: list[str] = Field(default_factory=list)
    building_palette: list[str] = Field(default_factory=list)
    hero_height_m: float | None = None
    map_spec: MapSpec | None = None


class Beat(BaseModel):
    index: int = Field(ge=1)
    role: BeatRole = "body"
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(gt=0.0)
    narration: str = Field(min_length=1)
    visual_mode: str
    camera_hint: str = "push_in"
    on_screen_pill: str | None = None
    counter_overlay: str | None = None
    sfx_cue: str | None = None
    scene_description: str = ""
    prop_name: str | None = None
    ref_query: str | None = None
    scene_cast: SceneCast | None = None
    palette_override: dict[str, str] | None = None
    visual_override: BeatVisualOverride | None = None
    allow_dark_silhouette: bool = False
    emotion: BeatEmotion = "warm_storyteller"
    puppet_pose: dict[str, Any] | None = None
    svg_icon: str | None = None
    render_track: Literal["track_a_2d", "track_b_3d"] | None = None
    video_file: str | None = None
    covers_key_beat: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _check_times(self) -> "Beat":
        if self.end_sec <= self.start_sec:
            raise ValueError(f"Beat {self.index}: end_sec must be > start_sec")
        return self


class RoutingDecision(BaseModel):
    episode_id: str
    requested_track: Literal["auto", "2d", "3d", "hybrid"]
    selected_track: Literal["track_a_2d", "track_b_3d", "hybrid"]
    spatial_3d_ratio: float = Field(ge=0.0, le=1.0)
    symbolic_2d_ratio: float = Field(ge=0.0, le=1.0)
    routing_reason: str
    composition_id: Literal["TrackA-2D", "TrackB-PostOverlay"]


class CaptionToken(BaseModel):
    text: str
    startMs: int = Field(ge=0)
    endMs: int = Field(ge=0)
    timestampMs: int | None = None
    confidence: float | None = None


class InstagramDetails(BaseModel):
    hook_line: str
    caption: str
    hashtags: list[str]
    cover_frame_timestamp_sec: float = Field(ge=0.0)
    cover_text: str
    topics: list[str] = Field(min_length=1, max_length=3)
    location_suggestion: str | None = None
    first_comment_cta: str | None = None
    ai_disclosure_note: str

    @field_validator("hook_line")
    @classmethod
    def _check_hook(cls, v: str) -> str:
        if len(v) > 125:
            raise ValueError(f"Instagram hook_line exceeds 125 chars ({len(v)}).")
        return v

    @field_validator("caption")
    @classmethod
    def _check_caption(cls, v: str) -> str:
        if len(v) > 2200:
            raise ValueError(f"Instagram caption exceeds 2200 chars ({len(v)}).")
        return v

    @field_validator("hashtags")
    @classmethod
    def _check_hashtags(cls, v: list[str]) -> list[str]:
        if not (3 <= len(v) <= 5):
            raise ValueError(
                f"Instagram hashtags must have 3-5 items, got {len(v)}."
            )
        for tag in v:
            if not tag.startswith("#") or " " in tag:
                raise ValueError(f"Invalid hashtag format: {tag!r}")
        return v


class TwitterDetails(BaseModel):
    post_text: str
    hashtags: list[str]
    reply_thread_or_cta: str | None = None
    video_title: str
    video_description: str
    alt_or_caption_note: str
    reply_setting: Literal["Everyone", "Verified", "Mentioned"] = "Everyone"

    @field_validator("post_text")
    @classmethod
    def _check_post_text(cls, v: str) -> str:
        weighted = twitter_weighted_length(v)
        if weighted > 280:
            raise ValueError(
                f"Twitter post_text exceeds 280 weighted chars ({weighted})."
            )
        return v

    @field_validator("hashtags")
    @classmethod
    def _check_hashtags(cls, v: list[str]) -> list[str]:
        if not (1 <= len(v) <= 3):
            raise ValueError(f"Twitter hashtags must have 1-3 items, got {len(v)}.")
        for tag in v:
            if not tag.startswith("#") or " " in tag:
                raise ValueError(f"Invalid Twitter hashtag: {tag!r}")
        return v

    @field_validator("reply_thread_or_cta")
    @classmethod
    def _check_reply(cls, v: str | None) -> str | None:
        if v is not None:
            weighted = twitter_weighted_length(v)
            if weighted > 280:
                raise ValueError(
                    f"Twitter reply_thread_or_cta exceeds 280 weighted chars ({weighted})."
                )
        return v


class YouTubeDetails(BaseModel):
    title: str
    description: str
    tags: list[str]
    category: str
    made_for_kids: Literal["No", "Yes"] = "No"
    altered_synthetic_content: Literal["Yes", "No"]
    altered_synthetic_reason: str
    thumbnail_frame_timestamp_sec: float = Field(ge=0.0)
    thumbnail_text: str
    pinned_comment_cta: str
    language_and_captions: str

    @field_validator("title")
    @classmethod
    def _check_title(cls, v: str) -> str:
        if len(v) > 100:
            raise ValueError(f"YouTube title exceeds 100 chars ({len(v)}).")
        if "<" in v or ">" in v:
            raise ValueError("YouTube title must not contain '<' or '>'.")
        return v

    @field_validator("description")
    @classmethod
    def _check_description(cls, v: str) -> str:
        byte_len = len(v.encode("utf-8"))
        if byte_len > 5000:
            raise ValueError(
                f"YouTube description exceeds 5000 UTF-8 bytes ({byte_len})."
            )
        if "<" in v or ">" in v:
            raise ValueError("YouTube description must not contain '<' or '>'.")
        if "#Shorts" not in v and "#shorts" not in v:
            raise ValueError("YouTube description must include #Shorts.")
        return v

    @field_validator("tags")
    @classmethod
    def _check_tags(cls, v: list[str]) -> list[str]:
        joined = ", ".join(v)
        if len(joined) > 500:
            raise ValueError(
                f"YouTube tags exceed 500 chars including commas ({len(joined)})."
            )
        return v


class SocialUploadPackage(BaseModel):
    instagram: InstagramDetails
    twitter: TwitterDetails
    youtube: YouTubeDetails


class EpisodeSpec(BaseModel):
    story: StoryBrief
    narration_text: str
    beats: list[Beat] = Field(min_length=1)
    social: SocialUploadPackage

    @model_validator(mode="after")
    def _validate_beat_roles(self) -> "EpisodeSpec":
        if self.beats[0].role != "hook":
            raise ValueError(
                f"Beat 1 must have role='hook' (cold-open hook), got {self.beats[0].role!r}."
            )
        if len(self.beats) >= 3 and self.beats[1].role != "reveal_bridge":
            raise ValueError(
                f"Beat 2 must have role='reveal_bridge', got {self.beats[1].role!r}."
            )
        if self.beats[-1].role != "outro_cta":
            raise ValueError(
                f"Final beat ({self.beats[-1].index}) must have role='outro_cta', got {self.beats[-1].role!r}."
            )
        return self


class EpisodeManifest(BaseModel):
    episode_id: str
    title: str
    story_mode: Literal["real", "fiction"]
    style: str = "dynamic"
    language: str = "en"
    format: VideoFormat = "short"
    ending_mode: EndingMode = "follow"
    series_id: str | None = None
    part_number: int | None = None
    total_parts: int | None = None
    series_badge: str | None = None
    fps: int = 30
    width: int = 1080
    height: int = 1920
    duration_seconds: float
    duration_frames: int
    selected_track: Literal["track_a_2d", "track_b_3d", "hybrid"]
    composition_id: Literal["TrackA-2D", "TrackB-PostOverlay"]
    routing_reason: str
    tts_backend: str = "kokoro_onnx"
    voice: str = "am_adam"
    palette: dict[str, str] = Field(default_factory=dict)
    art_direction: ArtDirectionSpec | None = None
    use_felt_filter: bool = False
    show_top_hud: bool = False
    debug_safe_zones: bool = False
    audio_file: str = "master_audio.wav"
    captions_file: str = "captions.json"
    beats: list[Beat]
    assets_used: list[str] = Field(default_factory=list)
    qa_status: Literal["pending", "passed", "needs_fix"] = "pending"
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class RefPhotoItem(BaseModel):
    subject: str
    prop_name: str
    local_path: str
    source_url: str
    attribution: str
    dominant_palette: list[str] = Field(default_factory=list)
    width: int = 0
    height: int = 0


class RefsManifest(BaseModel):
    episode_id: str
    series_id: str | None = None
    refs: list[RefPhotoItem] = Field(default_factory=list)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class SeriesPart(BaseModel):
    part_number: int = Field(ge=1)
    episode_id: str
    title: str
    story_arc_summary: str
    opening_callback: str | None = None
    ending_mode: Literal["follow", "next_part", "youtube_cta"]
    cliffhanger_hook: str | None = None
    status: Literal["pending", "rendered", "approved"] = "pending"


class SeriesContinuity(BaseModel):
    style_preset: str = "dynamic"
    palette: dict[str, str] = Field(default_factory=dict)
    art_direction: ArtDirectionSpec | None = None
    badge_format: str = "PART {part:02d} / {total:02d}"
    voice: str = "am_adam"
    bgm_asset: str | None = None
    shared_refs_dir: str
    shared_assets_dir: str
    hero_glb_paths: dict[str, str] = Field(default_factory=dict)


class SeriesManifest(BaseModel):
    series_id: str
    series_title: str
    topic: str
    story_mode: Literal["real", "fiction"]
    format: VideoFormat = "short"
    language: str = "en"
    track: Literal["auto", "2d", "3d", "hybrid"] = "auto"
    style_preset: str = "dynamic"
    voice: str = "am_adam"
    total_parts: int = Field(ge=1, le=5)
    approval_status: SeriesApprovalStatus = "planned"
    locked_continuity: SeriesContinuity
    parts: list[SeriesPart] = Field(min_length=1)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    updated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
