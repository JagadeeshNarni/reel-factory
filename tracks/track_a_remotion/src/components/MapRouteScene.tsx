import React from 'react';
import {
  AbsoluteFill,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {EpisodePalette, MapSpec, MapStyleSpec} from '../types';

interface MapRouteSceneProps {
  episodeId: string;
  mapSpec: MapSpec;
  palette: EpisodePalette;
  fontFamily: string;
  mapStyle?: MapStyleSpec | null;
}

export const MapRouteScene: React.FC<MapRouteSceneProps> = ({
  episodeId,
  mapSpec,
  palette,
  fontFamily,
  mapStyle,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames, width, height} = useVideoConfig();
  const isLandscape = width > height;

  const progress = interpolate(frame, [6, Math.max(12, durationInFrames - 10)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const zoom = interpolate(frame, [0, durationInFrames], [1.04, 1.15], {
    extrapolateRight: 'clamp',
  });

  const routeLineColor = mapStyle?.route_line_color || palette.caption_highlight;
  const routeGlowColor = mapStyle?.route_glow_color || palette.primary;
  const pinColor = mapStyle?.pin_color || palette.secondary;
  const labelTextColor = mapStyle?.label_text_color || palette.text;
  const labelBgColor = mapStyle?.label_bg_color || palette.background;
  const tileFilter =
    mapStyle?.tile_style === 'dark_matter'
      ? 'contrast(1.12) brightness(0.76) saturate(0.85)'
      : mapStyle?.tile_style === 'positron_light'
        ? 'contrast(1.04) brightness(1.02) saturate(0.75)'
        : mapStyle?.tile_style === 'terrain_relief'
          ? 'contrast(1.10) saturate(1.08)'
          : mapStyle?.tile_style === 'voyager'
            ? 'contrast(1.06) brightness(0.94)'
            : 'contrast(1.08) brightness(0.90)';

  const waypoints = mapSpec.waypoints || [];
  // Smooth Catmull-Rom / quadratic spline connecting ALL waypoints accurately
  const pathD = waypoints
    .map((wp, idx) => {
      if (idx === 0) return `M ${wp.x} ${wp.y}`;
      const prev = waypoints[idx - 1];
      const mx = (prev.x + wp.x) * 0.5;
      const my = (prev.y + wp.y) * 0.5;
      return `Q ${mx} ${my}, ${wp.x} ${wp.y}`;
    })
    .join(' ');

  return (
    <AbsoluteFill style={{backgroundColor: palette.background, overflow: 'hidden'}}>
      {/* Exact aspect-locked basemap + SVG overlay container so pins NEVER drift from cities */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          transform: `scale(${zoom})`,
          transformOrigin: '50% 48%',
        }}
      >
        {mapSpec.basemap_image && (
          <Img
            src={staticFile(`episodes/${episodeId}/${mapSpec.basemap_image}`)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'fill',
              filter: tileFilter,
            }}
          />
        )}

        <svg
          viewBox="0 0 1000 1000"
          preserveAspectRatio="none"
          style={{position: 'absolute', inset: 0, width: '100%', height: '100%'}}
        >
          <defs>
            <filter id="route-glow" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="6" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {waypoints.length >= 2 && (
            <>
              <path
                d={pathD}
                fill="none"
                stroke={labelBgColor}
                strokeOpacity={0.75}
                strokeWidth={14}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path
                d={pathD}
                fill="none"
                stroke={routeLineColor}
                strokeWidth={8}
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeDasharray="2400"
                strokeDashoffset={2400 * (1 - progress)}
                filter="url(#route-glow)"
              />
            </>
          )}

          {waypoints.map((wp, idx) => {
            const threshold = waypoints.length > 1 ? idx / (waypoints.length - 1) : 0;
            const revealFrame = Math.round(threshold * (durationInFrames - 18));
            const pinScale = spring({
              frame: Math.max(0, frame - revealFrame),
              fps,
              config: {damping: 12, stiffness: 150},
            });
            const pulse = 1 + Math.sin((frame + idx * 8) / 7) * 0.22;

            return (
              <g
                key={`${wp.name}-${idx}`}
                transform={`translate(${wp.x}, ${wp.y}) scale(${pinScale})`}
              >
                <circle
                  cx={0}
                  cy={0}
                  r={22 * pulse}
                  fill={routeGlowColor}
                  opacity={0.30}
                />
                <circle
                  cx={0}
                  cy={0}
                  r={12}
                  fill={pinColor}
                  stroke={labelTextColor}
                  strokeWidth={3.5}
                />
                <rect
                  x={18}
                  y={-22}
                  width={Math.max(130, wp.name.length * 13 + 28)}
                  height={42}
                  rx={12}
                  fill={labelBgColor}
                  fillOpacity={0.90}
                  stroke={routeLineColor}
                  strokeWidth={2}
                />
                <text
                  x={30}
                  y={6}
                  fill={labelTextColor}
                  fontFamily={fontFamily}
                  fontSize={isLandscape ? 20 : 22}
                  fontWeight={700}
                >
                  {wp.name}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Subtle vignette for caption legibility */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(circle at 50% 45%, rgba(0,0,0,0) 45%, rgba(0,0,0,0.62) 100%)',
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};
