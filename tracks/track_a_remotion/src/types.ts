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
  hdri_preset?: 'golden_hour' | 'clear_daylight' | 'mountain_dusk' | 'night_stars';
  humans?: Array<{role: string; pose: string; count: number}>;
  animals?: string[];
  foliage?: string[];
  vfx?: string[];
  map_spec?: MapSpec | null;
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
  style: 'felt_2d' | 'motion_2d' | 'explainer_3d' | 'mythology_3d';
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
  use_felt_filter: boolean;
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
  manifest: EpisodeManifest;
  captions: CaptionToken[];
};
