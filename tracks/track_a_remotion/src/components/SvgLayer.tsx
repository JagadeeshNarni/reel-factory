import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {EpisodePalette} from '../types';

interface SvgLayerProps {
  icon?: string | null;
  palette: EpisodePalette;
  useFelt?: boolean;
}

export const SvgLayer: React.FC<SvgLayerProps> = ({icon = 'spark', palette, useFelt}) => {
  const frame = useCurrentFrame();
  const spin = interpolate(frame, [0, 180], [0, 360]);
  const pulse = 1 + Math.sin(frame / 10) * 0.05;

  const filterStyle = useFelt
    ? 'url(#felt-paper-filter) drop-shadow(0 16px 24px rgba(0,0,0,0.16))'
    : 'drop-shadow(0 16px 28px rgba(0,0,0,0.3))';

  if (icon === 'gears') {
    return (
      <svg viewBox="0 0 420 420" width={420} height={420} style={{filter: filterStyle}}>
        <g transform={`translate(165, 190) rotate(${spin})`}>
          <circle cx={0} cy={0} r={96} fill={palette.primary} stroke={palette.secondary} strokeWidth={10} strokeDasharray="24 14" />
          <circle cx={0} cy={0} r={34} fill={palette.background} stroke={palette.secondary} strokeWidth={8} />
        </g>
        <g transform={`translate(285, 275) rotate(${-spin * 1.4})`}>
          <circle cx={0} cy={0} r={66} fill={palette.secondary} stroke={palette.accent} strokeWidth={10} strokeDasharray="18 12" />
          <circle cx={0} cy={0} r={22} fill={palette.caption_highlight} />
        </g>
      </svg>
    );
  }

  if (icon === 'compass') {
    return (
      <svg viewBox="0 0 420 420" width={420} height={420} style={{filter: filterStyle, transform: `scale(${pulse})`}}>
        <circle cx={210} cy={210} r={148} fill={palette.secondary} stroke={palette.accent} strokeWidth={12} />
        <circle cx={210} cy={210} r={112} fill={palette.background_secondary} />
        <g transform={`translate(210, 210) rotate(${Math.sin(frame / 14) * 28})`}>
          <polygon points="0,-96 24,0 0,24 -24,0" fill={palette.primary} />
          <polygon points="0,96 24,0 0,-24 -24,0" fill={palette.caption_highlight} />
          <circle cx={0} cy={0} r={14} fill={palette.secondary} />
        </g>
      </svg>
    );
  }

  // Default: spark / diagram rings
  return (
    <svg viewBox="0 0 420 420" width={420} height={420} style={{filter: filterStyle, transform: `scale(${pulse})`}}>
      <circle cx={210} cy={210} r={150} fill="none" stroke={palette.secondary} strokeWidth={10} strokeDasharray="16 12" />
      <g transform={`translate(210, 210) rotate(${spin * 0.4})`}>
        <polygon
          points="0,-125 32,-32 125,0 32,32 0,125 -32,32 -125,0 -32,-32"
          fill={palette.primary}
          stroke={palette.accent}
          strokeWidth={6}
        />
        <circle cx={0} cy={0} r={28} fill={palette.caption_highlight} />
      </g>
    </svg>
  );
};
