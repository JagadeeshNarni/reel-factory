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
import {EpisodePalette, MapSpec} from '../types';

interface MapRouteSceneProps {
  mapSpec: MapSpec;
  palette: EpisodePalette;
  fontFamily: string;
}

export const MapRouteScene: React.FC<MapRouteSceneProps> = ({
  mapSpec,
  palette,
  fontFamily,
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

  const waypoints = mapSpec.waypoints || [];
  const pathD = waypoints
    .map((wp, idx) => `${idx === 0 ? 'M' : 'L'} ${wp.x} ${wp.y}`)
    .join(' ');

  return (
    <AbsoluteFill style={{backgroundColor: '#1B1917', overflow: 'hidden'}}>
      {/* Real Carto/OSM basemap with smooth cinematic zoom */}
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
            src={staticFile(`active_episode/${mapSpec.basemap_image}`)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              filter: 'sepia(0.28) contrast(1.08) brightness(0.86)',
            }}
          />
        )}

        {/* Animated glowing SVG route line & pulsing location pins */}
        <svg
          viewBox="0 0 1000 1000"
          preserveAspectRatio="xMidYMid slice"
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
                stroke="rgba(0,0,0,0.55)"
                strokeWidth={14}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path
                d={pathD}
                fill="none"
                stroke={palette.caption_highlight}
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
                  fill={palette.caption_highlight}
                  opacity={0.28}
                />
                <circle
                  cx={0}
                  cy={0}
                  r={12}
                  fill={palette.primary}
                  stroke="#FFFFFF"
                  strokeWidth={4}
                />
                <rect
                  x={18}
                  y={-22}
                  width={Math.max(130, wp.name.length * 13 + 28)}
                  height={42}
                  rx={12}
                  fill="rgba(12, 16, 26, 0.88)"
                  stroke={palette.caption_highlight}
                  strokeWidth={2}
                />
                <text
                  x={30}
                  y={6}
                  fill="#FFFFFF"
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

      {/* Subtle vignette for HUD & caption contrast */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(circle at 50% 45%, rgba(0,0,0,0) 45%, rgba(8,10,16,0.68) 100%)',
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};
