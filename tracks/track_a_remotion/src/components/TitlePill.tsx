import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {EpisodePalette} from '../types';

interface TitlePillProps {
  text?: string | null;
  palette: EpisodePalette;
  fontFamily: string;
}

export const TitlePill: React.FC<TitlePillProps> = ({text, palette, fontFamily}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();

  if (!text) return null;

  const isLandscape = width > height;
  const progress = spring({
    frame,
    fps,
    config: {damping: 16, stiffness: 160},
  });

  return (
    <div
      style={{
        position: 'absolute',
        top: isLandscape ? 92 : 136,
        left: 80,
        maxWidth: isLandscape ? 900 : 600,
        padding: isLandscape ? '12px 26px' : '14px 28px',
        borderRadius: 999,
        backgroundColor: palette.pill_bg,
        color: palette.pill_text,
        fontFamily,
        fontSize: isLandscape ? 26 : 28,
        fontWeight: 700,
        letterSpacing: '0.06em',
        textTransform: 'uppercase',
        boxShadow: '0 10px 26px rgba(0, 0, 0, 0.28)',
        border: `2px solid ${palette.accent}`,
        transform: `translateY(${(1 - progress) * -28}px) scale(${0.92 + progress * 0.08})`,
        opacity: progress,
      }}
    >
      {text}
    </div>
  );
};
