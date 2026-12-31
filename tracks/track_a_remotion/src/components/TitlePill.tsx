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
  const {fps} = useVideoConfig();

  if (!text) return null;

  const progress = spring({
    frame,
    fps,
    config: {damping: 16, stiffness: 160},
  });

  return (
    <div
      style={{
        position: 'absolute',
        top: 136,
        left: 80,
        maxWidth: 600,
        padding: '14px 28px',
        borderRadius: 999,
        backgroundColor: palette.pill_bg,
        color: palette.pill_text,
        fontFamily,
        fontSize: 28,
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
