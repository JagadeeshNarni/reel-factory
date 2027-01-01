import React from 'react';
import {Composition, staticFile} from 'remotion';
import {TrackA_2D} from './compositions/TrackA_2D';
import {TrackB_PostOverlay} from './compositions/TrackB_PostOverlay';
import {CaptionToken, EpisodeManifest} from './types';

const FALLBACK_MANIFEST: EpisodeManifest = {
  episode_id: 'empty_preview',
  title: 'reel-factory Ready',
  story_mode: 'real',
  style: 'dynamic',
  language: 'en',
  fps: 30,
  width: 1080,
  height: 1920,
  duration_seconds: 5,
  duration_frames: 150,
  selected_track: 'track_a_2d',
  composition_id: 'TrackA-2D',
  routing_reason: 'Default fallback when active_episode/ is empty.',
  tts_backend: 'kokoro_onnx',
  voice: 'am_adam',
  palette: {
    background: 'transparent',
    background_secondary: 'transparent',
    primary: 'currentColor',
    secondary: 'currentColor',
    accent: 'currentColor',
    text: 'currentColor',
    caption_highlight: 'currentColor',
    pill_bg: 'transparent',
    pill_text: 'currentColor',
  },
  use_felt_filter: false,
  show_top_hud: false,
  debug_safe_zones: false,
  audio_file: '',
  captions_file: '',
  beats: [
    {
      index: 1,
      start_sec: 0,
      end_sec: 5,
      narration: 'Stage an episode with engine/stager.py to preview.',
      visual_mode: 'puppet_2d',
      camera_hint: 'push_in',
      on_screen_pill: 'REEL-FACTORY',
      counter_overlay: 'READY',
      puppet_pose: {headTilt: 0, leftArm: -20, rightArm: 25, bounce: 1},
    },
  ],
  assets_used: [],
  qa_status: 'pending',
  created_at: new Date(0).toISOString(),
};

async function loadActiveEpisode(episodeId: string): Promise<{
  manifest: EpisodeManifest;
  captions: CaptionToken[];
  availableBeatVideos: Record<number, 'mp4' | 'still'>;
}> {
  if (!episodeId) return {manifest: FALLBACK_MANIFEST, captions: [], availableBeatVideos: {}};
  if (!/^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(episodeId)) throw new Error('Invalid episode ID');
  {
    const res = await fetch(staticFile(`episodes/${episodeId}/episode_manifest.json`));
    if (!res.ok) {
      throw new Error(`Episode manifest not found: ${episodeId}`);
    }
    const manifest = (await res.json()) as EpisodeManifest;

    let captions: CaptionToken[] = [];
    if (manifest.captions_file) {
      try {
        const capRes = await fetch(
          staticFile(`episodes/${episodeId}/${manifest.captions_file}`)
        );
        if (capRes.ok) {
          captions = (await capRes.json()) as CaptionToken[];
        }
      } catch {
        captions = [];
      }
    }

    const availableBeatVideos: Record<number, 'mp4' | 'still'> = {};
    for (const beat of manifest.beats) {
      if (beat.render_track !== 'track_b_3d') continue;
      const padded = String(beat.index).padStart(2, '0');
      if (beat.video_file) {
        try {
          const vidRes = await fetch(
            staticFile(`episodes/${episodeId}/${beat.video_file}`),
            {method: 'HEAD'}
          );
          if (vidRes.ok) {
            availableBeatVideos[beat.index] = 'mp4';
            continue;
          }
        } catch {
          // fall through to still check
        }
      }
      try {
        const stillRes = await fetch(
          staticFile(`episodes/${episodeId}/beats/beat_${padded}_still.png`),
          {method: 'HEAD'}
        );
        if (stillRes.ok) {
          availableBeatVideos[beat.index] = 'still';
        }
      } catch {
        // leave undefined so TrackB_PostOverlay uses clean 2D fallback
      }
    }

    return {manifest, captions, availableBeatVideos};
  }
}

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="TrackA-2D"
        component={TrackA_2D}
        durationInFrames={FALLBACK_MANIFEST.duration_frames}
        fps={FALLBACK_MANIFEST.fps}
        width={FALLBACK_MANIFEST.width}
        height={FALLBACK_MANIFEST.height}
        defaultProps={{
          episodeId: '',
          manifest: FALLBACK_MANIFEST,
          captions: [],
        }}
        calculateMetadata={async ({props}) => {
          const {manifest, captions} = await loadActiveEpisode(props.episodeId);
          return {
            durationInFrames: Math.max(1, manifest.duration_frames),
            fps: manifest.fps,
            width: manifest.width,
            height: manifest.height,
            props: {episodeId: props.episodeId, manifest, captions},
          };
        }}
      />
      <Composition
        id="TrackB-PostOverlay"
        component={TrackB_PostOverlay}
        durationInFrames={FALLBACK_MANIFEST.duration_frames}
        fps={FALLBACK_MANIFEST.fps}
        width={FALLBACK_MANIFEST.width}
        height={FALLBACK_MANIFEST.height}
        defaultProps={{
          episodeId: '',
          manifest: FALLBACK_MANIFEST,
          captions: [],
          availableBeatVideos: {},
        }}
        calculateMetadata={async ({props}) => {
          const {manifest, captions, availableBeatVideos} =
            await loadActiveEpisode(props.episodeId);
          return {
            durationInFrames: Math.max(1, manifest.duration_frames),
            fps: manifest.fps,
            width: manifest.width,
            height: manifest.height,
            props: {episodeId: props.episodeId, manifest, captions, availableBeatVideos},
          };
        }}
      />
    </>
  );
};

