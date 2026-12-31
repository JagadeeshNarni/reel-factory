import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  OffthreadVideo,
  Sequence,
  staticFile,
  useVideoConfig,
} from 'remotion';
import {CaptionBar} from '../components/CaptionBar';
import {CounterOverlay} from '../components/CounterOverlay';
import {FeltFilter} from '../components/FeltFilter';
import {SafeZoneDebug} from '../components/SafeZoneDebug';
import {SeriesBadge} from '../components/SeriesBadge';
import {TitlePill} from '../components/TitlePill';
import {getFontStack} from '../fonts';
import {ActiveEpisodeProps, EpisodePalette} from '../types';
import {Beat2DStage} from './TrackA_2D';

export type TrackBPostProps = ActiveEpisodeProps & {
  availableBeatVideos?: Record<number, 'mp4' | 'still'>;
};

export const TrackB_PostOverlay: React.FC<TrackBPostProps> = ({
  manifest,
  captions,
  availableBeatVideos = {},
}) => {
  const {fps} = useVideoConfig();
  const fonts = getFontStack(manifest.language);

  return (
    <AbsoluteFill style={{backgroundColor: manifest.palette.background}}>
      {manifest.use_felt_filter && <FeltFilter />}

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
              <AbsoluteFill style={{backgroundColor: palette.background}}>
                {mediaMode === 'mp4' && beat.video_file ? (
                  <OffthreadVideo
                    src={staticFile(`active_episode/${beat.video_file}`)}
                    style={{width: '100%', height: '100%', objectFit: 'cover'}}
                  />
                ) : mediaMode === 'still' ? (
                  <Img
                    src={staticFile(`active_episode/beats/beat_${padded}_still.png`)}
                    style={{width: '100%', height: '100%', objectFit: 'cover'}}
                  />
                ) : (
                  <Beat2DStage
                    beat={beat}
                    manifest={manifest}
                    palette={palette}
                    fonts={fonts}
                  />
                )}

                {/* Subtle bottom gradient for caption contrast */}
                <div
                  style={{
                    position: 'absolute',
                    left: 0,
                    right: 0,
                    bottom: 0,
                    height: 540,
                    background:
                      'linear-gradient(180deg, rgba(0,0,0,0) 0%, rgba(5,10,20,0.78) 100%)',
                    pointerEvents: 'none',
                  }}
                />
                <TitlePill
                  text={beat.on_screen_pill}
                  palette={palette}
                  fontFamily={fonts.display}
                />
                <CounterOverlay
                  value={beat.counter_overlay}
                  palette={palette}
                  fontFamily={fonts.display}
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
        <Audio src={staticFile(`active_episode/${manifest.audio_file}`)} />
      )}

      <SeriesBadge badge={manifest.series_badge} palette={manifest.palette} fontFamily={fonts.display} />
      <CaptionBar captions={captions} palette={manifest.palette} fontFamily={fonts.body} />
      <SafeZoneDebug enabled={manifest.debug_safe_zones} />
    </AbsoluteFill>
  );
};
