import React from 'react';
import {useVideoConfig} from 'remotion';
import {EpisodePalette} from '../types';

interface SeriesBadgeProps {
  badge?: string | null;
  palette: EpisodePalette;
  fontFamily: string;
}

export const SeriesBadge: React.FC<SeriesBadgeProps> = ({
  badge,
  palette,
  fontFamily,
}) => {
  const {width, height} = useVideoConfig();
  if (!badge) return null;

  const isLandscape = width > height;

  return (
    <div
      style={{
        position: 'absolute',
        top: isLandscape ? 36 : 64,
        left: 80,
        padding: isLandscape ? '8px 20px' : '10px 22px',
        borderRadius: 999,
        backgroundColor: palette.primary,
        color: palette.pill_text,
        fontFamily,
        fontSize: isLandscape ? 22 : 24,
        fontWeight: 700,
        letterSpacing: '0.08em',
        textTransform: 'uppercase',
        boxShadow: '0 6px 18px rgba(0, 0, 0, 0.35)',
        border: `2px solid ${palette.caption_highlight}`,
        zIndex: 40,
      }}
    >
      {badge}
    </div>
  );
};
