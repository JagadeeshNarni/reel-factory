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
import {SurfaceFilter} from '../components/SurfaceFilter';
import {MapRouteScene} from '../components/MapRouteScene';
import {PuppetRig} from '../components/PuppetRig';
import {SafeZoneDebug} from '../components/SafeZoneDebug';
import {SvgLayer} from '../components/SvgLayer';
import {getFontStack} from '../fonts';
import {ActiveEpisodeProps, BeatSpec, EpisodeManifest, EpisodePalette} from '../types';

export const Beat2DStage: React.FC<{
  beat: BeatSpec;
  manifest: EpisodeManifest;
  palette: EpisodePalette;
  fonts: {display: string; body: string};
}> = ({beat, manifest, palette, fonts}) => {
  const frame = useCurrentFrame();
  const {durationInFrames, width, height} = useVideoConfig();
  const isLandscape = width > height;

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
  const routeSpec =
    beat.scene_cast?.map_spec?.mode === 'route_2d'
      ? beat.scene_cast.map_spec
      : null;

  if (routeSpec) {
    return (
      <AbsoluteFill>
        <MapRouteScene
          episodeId={manifest.episode_id}
          mapSpec={routeSpec}
          palette={palette}
          fontFamily={fonts.display}
          mapStyle={manifest.art_direction?.map_style}
        />
      </AbsoluteFill>
    );
  }

  const shadowOp = manifest.art_direction?.render_2d?.subject_shadow_opacity ?? 0.35;
  const bgDim = manifest.art_direction?.render_2d?.background_dim_factor ?? 0.12;

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at 50% 38%, ${palette.background} 0%, ${palette.background_secondary} 100%)`,
        overflow: 'hidden',
      }}
    >
      {/* Dynamic background dim layer for crisp foreground subject separation */}
      {bgDim > 0 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundColor: `rgba(0, 0, 0, ${bgDim})`,
            pointerEvents: 'none',
          }}
        />
      )}
      {/* Responsive subject stage inside format-specific safe zone */}
      <div
        style={{
          position: 'absolute',
          left: isLandscape ? 160 : 80,
          top: isLandscape ? 170 : 230,
          width: isLandscape ? 1600 : 860,
          height: isLandscape ? 670 : 1120,
          borderRadius: 48,
          backgroundColor: 'rgba(255, 255, 255, 0.22)',
          border: `3px solid ${palette.secondary}33`,
          boxShadow: `0 18px 46px rgba(0, 0, 0, ${shadowOp})`,
          transform: `translateX(${camPanX}px) scale(${camScale})`,
          display: 'flex',
          flexDirection: isLandscape ? 'row' : 'column',
          gap: isLandscape ? 56 : 0,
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
            useFelt={
              (beat.visual_override?.surface_texture ??
                manifest.art_direction?.render_2d?.surface_texture ??
                'none') === 'fabric' ||
              Boolean(manifest.use_felt_filter)
            }
          />
        ) : (
          <SvgLayer
            icon={beat.svg_icon}
            palette={palette}
            useFelt={
              (beat.visual_override?.surface_texture ??
                manifest.art_direction?.render_2d?.surface_texture ??
                'none') === 'fabric' ||
              Boolean(manifest.use_felt_filter)
            }
          />
        )}

        <div
          style={{
            marginTop: isLandscape ? 0 : 34,
            maxWidth: isLandscape ? 680 : 720,
            textAlign: isLandscape ? 'left' : 'center',
            fontFamily: fonts.display,
            fontSize: isLandscape ? 42 : 38,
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
    </AbsoluteFill>
  );
};

export const TrackA_2D: React.FC<ActiveEpisodeProps> = ({episodeId, manifest, captions}) => {
  const {fps} = useVideoConfig();
  const fonts = getFontStack(manifest.language);
  const surfaceTexture =
    manifest.art_direction?.render_2d?.surface_texture ??
    (manifest.use_felt_filter ? 'fabric' : 'none');

  return (
    <AbsoluteFill style={{backgroundColor: manifest.palette.background}}>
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
        return (
          <Sequence key={beat.index} from={from} durationInFrames={dur}>
            <Beat2DStage beat={beat} manifest={manifest} palette={palette} fonts={fonts} />
          </Sequence>
        );
      })}

      {manifest.audio_file && (
        <Audio src={staticFile(`episodes/${episodeId}/${manifest.audio_file}`)} />
      )}

      {/* v4.0 Clean Cinematic Frame: bottom subtitles ONLY (show_top_hud = false globally) */}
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
