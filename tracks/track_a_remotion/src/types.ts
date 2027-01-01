export interface PuppetPose {
  headTilt?: number;
  leftArm?: number;
  rightArm?: number;
  bounce?: number;
}

export interface RouteWaypoint {
  name: string;
  lat: number;
  lon: number;
  x: number;
  y: number;
  era_label?: string | null;
}

export interface MapSpec {
  mode: 'osm_3d' | 'route_2d';
  place_name?: string | null;
  lat?: number | null;
  lon?: number | null;
  radius_m?: number;
  osm_layout_file?: string | null;
  basemap_image?: string | null;
  route_title?: string | null;
  waypoints?: RouteWaypoint[];
}

export interface SceneCast {
  environment_type: string;
  era?: string | null;
  biome?: string | null;
  genre?: string | null;
  hdri_preset?: string;
  humans?: Array<{role: string; pose: string; count: number}>;
  animals?: string[];
  foliage?: string[];
  vfx?: string[];
  map_spec?: MapSpec | null;
}

export interface ArtPaletteSpec {
  primary: string;
  secondary: string;
  accent: string;
  background_dark: string;
  background_light: string;
  environment_tones: string[];
  character_tones: string[];
  danger_or_vfx_accent: string;
}

export interface TypographySpec {
  display_font: string;
  subtitle_font: string;
  subtitle_text_color: string;
  subtitle_highlight_color: string;
  subtitle_bg_color: string;
  subtitle_bg_opacity: number;
  subtitle_stroke_color: string;
  subtitle_weight: number;
}

export interface Render2DSpec {
  surface_texture: 'none' | 'paper' | 'fabric' | 'film_grain' | 'halftone' | 'grid';
  stroke_style: 'none' | 'solid' | 'dashed' | 'ink_rough';
  subject_shadow_opacity: number;
  background_dim_factor: number;
  motion_feel: 'snappy' | 'cinematic_slow' | 'energetic' | 'suspenseful';
  spring_damping: number;
  transition_style: 'cut' | 'crossfade' | 'wipe' | 'zoom_match';
}

export interface Render3DSpec {
  hdri_search_query: string;
  sun_elevation_deg: number;
  sun_azimuth_deg: number;
  sun_color_hex: string;
  sun_intensity: number;
  ambient_fill_hex: string;
  fog_density: number;
  fog_color_hex: string;
  agx_look: string;
  exposure: number;
  vignette_strength: number;
  bloom_threshold: number;
  camera_lens_mm: number;
  dof_fstop: number;
  material_finish: 'weathered_realistic' | 'clean_modern' | 'stylized_matte' | 'metallic_scifi' | 'painterly';
  building_palette: string[];
}

export interface MapStyleSpec {
  tile_style: 'satellite' | 'dark_matter' | 'positron_light' | 'terrain_relief' | 'voyager';
  route_line_color: string;
  route_glow_color: string;
  pin_color: string;
  label_text_color: string;
  label_bg_color: string;
}

export interface BeatVisualOverride {
  sun_elevation_deg?: number | null;
  sun_azimuth_deg?: number | null;
  sun_color_hex?: string | null;
  sun_intensity?: number | null;
  ambient_fill_hex?: string | null;
  fog_density?: number | null;
  fog_color_hex?: string | null;
  exposure?: number | null;
  hdri_search_query?: string | null;
  primary_color?: string | null;
  accent_color?: string | null;
  background_color?: string | null;
  vfx_tint_hex?: string | null;
  surface_texture?: 'none' | 'paper' | 'fabric' | 'film_grain' | 'halftone' | 'grid' | null;
  motion_feel?: 'snappy' | 'cinematic_slow' | 'energetic' | 'suspenseful' | null;
}

export interface ArtDirectionSpec {
  visual_treatment: string;
  source: 'extracted_from_refs' | 'topic_generated' | 'user_directed' | 'series_locked';
  palette: ArtPaletteSpec;
  typography: TypographySpec;
  render_2d: Render2DSpec;
  render_3d: Render3DSpec;
  map_style: MapStyleSpec;
  beat_overrides?: Record<string, BeatVisualOverride>;
}

export interface BeatSpec {
  index: number;
  role?: 'hook' | 'reveal_bridge' | 'body' | 'outro_cta';
  start_sec: number;
  end_sec: number;
  narration: string;
  visual_mode: string;
  camera_hint: string;
  on_screen_pill?: string | null;
  counter_overlay?: string | null;
  sfx_cue?: string | null;
  scene_description?: string;
  prop_name?: string | null;
  ref_query?: string | null;
  scene_cast?: SceneCast | null;
  palette_override?: Record<string, string> | null;
  visual_override?: BeatVisualOverride | null;
  puppet_pose?: PuppetPose | null;
  svg_icon?: string | null;
  render_track?: 'track_a_2d' | 'track_b_3d' | null;
  video_file?: string | null;
}

export interface EpisodePalette {
  background: string;
  background_secondary: string;
  primary: string;
  secondary: string;
  accent: string;
  text: string;
  caption_highlight: string;
  pill_bg: string;
  pill_text: string;
}

export interface EpisodeManifest {
  episode_id: string;
  title: string;
  story_mode: 'real' | 'fiction';
  style: string;
  language: string;
  format?: 'short' | 'youtube';
  ending_mode?: 'auto' | 'follow' | 'next_part' | 'youtube_cta';
  series_id?: string | null;
  part_number?: number | null;
  total_parts?: number | null;
  series_badge?: string | null;
  fps: number;
  width: number;
  height: number;
  duration_seconds: number;
  duration_frames: number;
  selected_track: 'track_a_2d' | 'track_b_3d' | 'hybrid';
  composition_id: 'TrackA-2D' | 'TrackB-PostOverlay';
  routing_reason: string;
  tts_backend: string;
  voice: string;
  palette: EpisodePalette;
  art_direction?: ArtDirectionSpec | null;
  use_felt_filter?: boolean;
  show_top_hud?: boolean;
  debug_safe_zones: boolean;
  audio_file: string;
  captions_file: string;
  beats: BeatSpec[];
  assets_used: string[];
  qa_status: 'pending' | 'passed' | 'needs_fix';
  created_at: string;
}

export interface CaptionToken {
  text: string;
  startMs: number;
  endMs: number;
  timestampMs: number | null;
  confidence: number | null;
}

export type ActiveEpisodeProps = {
  episodeId: string;
  manifest: EpisodeManifest;
  captions: CaptionToken[];
};
