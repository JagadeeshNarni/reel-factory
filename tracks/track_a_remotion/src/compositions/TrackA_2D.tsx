import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {CaptionBar} from '../components/CaptionBar';
import {CounterOverlay} from '../components/CounterOverlay';
import {FeltFilter} from '../components/FeltFilter';
import {PuppetRig} from '../components/PuppetRig';
import {SafeZoneDebug} from '../components/SafeZoneDebug';
import {SvgLayer} from '../components/SvgLayer';
import {TitlePill} from '../components/TitlePill';
import {getFontStack} from '../fonts';
import {ActiveEpisodeProps, BeatSpec, EpisodeManifest, EpisodePalette} from '../types';

export const Beat2DStage: React.FC<{
  beat: BeatSpec;
  manifest: EpisodeManifest;
  palette: EpisodePalette;
  fonts: {display: string; body: string};
}> = ({beat, manifest, palette, fonts}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  const camScale =
    beat.camera_hint === 'push_in'
      ? interpolate(frame, [0, durationInFrames], [1.0, 1.06], {
          extrapolateRight: 'clamp',
        })
      : 1.0;

  const camPanX =
    beat.camera_hint === 'pan_left'
      ? interpolate(frame, [0, durationInFrames], [14, -14], {
          extrapolateRight: 'clamp',
        })
      : 0;

  const isPuppet = beat.visual_mode === 'puppet_2d';

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at 50% 38%, ${palette.background} 0%, ${palette.background_secondary} 100%)`,
        overflow: 'hidden',
      }}
    >
      {/* Subtle decorative layered backdrop inside safe zone */}
      <div
        style={{
          position: 'absolute',
          left: 80,
          top: 230,
          width: 860,
          height: 1120,
          borderRadius: 48,
          backgroundColor: 'rgba(255, 255, 255, 0.22)',
          border: `3px solid ${palette.secondary}33`,
          transform: `translateX(${camPanX}px) scale(${camScale})`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: 48,
          boxSizing: 'border-box',
        }}
      >
        {isPuppet ? (
          <PuppetRig
            pose={beat.puppet_pose}
            palette={palette}
            useFelt={manifest.use_felt_filter}
          />
        ) : (
          <SvgLayer
            icon={beat.svg_icon}
            palette={palette}
            useFelt={manifest.use_felt_filter}
          />
        )}

        <div
          style={{
            marginTop: 34,
            maxWidth: 720,
            textAlign: 'center',
            fontFamily: fonts.display,
            fontSize: 38,
            fontWeight: 700,
            color: palette.text,
            lineHeight: 1.25,
            padding: '18px 28px',
            borderRadius: 24,
            backgroundColor: `${palette.background}CC`,
            border: `2px solid ${palette.secondary}33`,
          }}
        >
          {beat.on_screen_pill || manifest.title}
        </div>
      </div>

      <TitlePill text={beat.on_screen_pill} palette={palette} fontFamily={fonts.display} />
      <CounterOverlay value={beat.counter_overlay} palette={palette} fontFamily={fonts.display} />
    </AbsoluteFill>
  );
};

export const TrackA_2D: React.FC<ActiveEpisodeProps> = ({manifest, captions}) => {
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
        return (
          <Sequence key={beat.index} from={from} durationInFrames={dur}>
            <Beat2DStage beat={beat} manifest={manifest} palette={palette} fonts={fonts} />
          </Sequence>
        );
      })}

      {manifest.audio_file && (
        <Audio src={staticFile(`active_episode/${manifest.audio_file}`)} />
      )}

      <CaptionBar captions={captions} palette={manifest.palette} fontFamily={fonts.body} />
      <SafeZoneDebug enabled={manifest.debug_safe_zones} />
    </AbsoluteFill>
  );
};
