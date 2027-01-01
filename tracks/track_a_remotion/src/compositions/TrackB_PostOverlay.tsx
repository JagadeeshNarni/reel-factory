import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { CaptionBar } from '../components/CaptionBar';
import { SurfaceFilter } from '../components/SurfaceFilter';
import { SafeZoneDebug } from '../components/SafeZoneDebug';
import { getFontStack } from '../fonts';
import { ActiveEpisodeProps, EpisodePalette } from '../types';
import { Beat2DStage } from './TrackA_2D';

export type TrackBPostProps = ActiveEpisodeProps & {
  availableBeatVideos?: Record<number, 'mp4' | 'still'>;
};

const AnimatedStillPlate: React.FC<{ src: string; beatIndex: number; cameraHint: string }> = ({
  src,
  beatIndex,
  cameraHint,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = interpolate(frame, [0, Math.max(1, durationInFrames - 1)], [0, 1], {
    extrapolateRight: 'clamp',
  });
  const isPullOut = beatIndex % 3 === 0 || cameraHint.includes('aerial');
  const scale = isPullOut ? 1.12 - t * 0.08 : 1.04 + t * 0.09;
  const panX = beatIndex % 2 === 0 ? -18 + t * 36 : 18 - t * 36;
  const panY = cameraHint.includes('low_angle') ? 22 - t * 44 : -10 + t * 20;
  return (
    <Img
      src={src}
      style={{
        width: '100%',
        height: '100%',
        objectFit: 'cover',
        transform: `translate(${panX}px, ${panY}px) scale(${scale})`,
        transformOrigin: '50% 46%',
      }}
    />
  );
};

export const TrackB_PostOverlay: React.FC<TrackBPostProps> = ({
  episodeId,
  manifest,
  captions,
  availableBeatVideos = {},
}) => {
  const { fps } = useVideoConfig();
  const fonts = getFontStack(manifest.language);
  const surfaceTexture =
    manifest.art_direction?.render_2d?.surface_texture ??
    (manifest.use_felt_filter ? 'fabric' : 'none');

  return (
    <AbsoluteFill style={{ backgroundColor: manifest.palette.background }}>
      <SurfaceFilter
        texture={surfaceTexture}
        accentColor={manifest.art_direction?.palette.accent || manifest.palette.accent}
        lightingColor={
          manifest.art_direction?.palette.background_light || manifest.palette.background
        }
      />

      {manifest.beats.map((beat) => {
        const from = Math.max(0, Math.round(beat.start_sec * fps));
        const dur = Math.max(1, Math.round((beat.end_sec - beat.start_sec) * fps));
        const palette: EpisodePalette = {
          ...manifest.palette,
          ...(beat.palette_override || {}),
        };

        const isRouteBeat = beat.scene_cast?.map_spec?.mode === 'route_2d';
        const is3d = beat.render_track === 'track_b_3d' && !isRouteBeat;
        const padded = String(beat.index).padStart(2, '0');
        const mediaMode = availableBeatVideos[beat.index];

        return (
          <Sequence key={beat.index} from={from} durationInFrames={dur}>
            {is3d ? (
              <AbsoluteFill style={{ backgroundColor: palette.background }}>
                {mediaMode === 'mp4' && beat.video_file ? (
                  <OffthreadVideo
                    src={staticFile(`episodes/${episodeId}/${beat.video_file}`)}
                    style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                  />
                ) : mediaMode === 'still' ? (
                    <AnimatedStillPlate
                    src={staticFile(`episodes/${episodeId}/beats/beat_${padded}_still.png`)}
                    beatIndex={beat.index}
                    cameraHint={beat.camera_hint || ''}
                  />
                ) : (
                  <Beat2DStage
                    beat={beat}
                    manifest={manifest}
                    palette={palette}
                    fonts={fonts}
                  />
                )}

                {/* Subtle bottom gradient for subtitle legibility */}
                <div
                  style={{
                    position: 'absolute',
                    left: 0,
                    right: 0,
                    bottom: 0,
                    height: 460,
                    background:
                      'linear-gradient(180deg, rgba(0,0,0,0) 0%, rgba(5,10,20,0.72) 100%)',
                    pointerEvents: 'none',
                  }}
                />
              </AbsoluteFill>
            ) : (
              <Beat2DStage
                beat={beat}
                manifest={manifest}
                palette={palette}
                fonts={fonts}
              />
            )}
          </Sequence>
        );
      })}

      {manifest.audio_file && (
        <Audio src={staticFile(`episodes/${episodeId}/${manifest.audio_file}`)} />
      )}

      {/* v4.0 Clean Cinematic Frame: bottom subtitles ONLY (zero top HUD pills or badges) */}
      <CaptionBar
        captions={captions}
        palette={manifest.palette}
        fontFamily={fonts.body}
        typography={manifest.art_direction?.typography}
      />
      <SafeZoneDebug enabled={manifest.debug_safe_zones} />
    </AbsoluteFill>
  );
};
