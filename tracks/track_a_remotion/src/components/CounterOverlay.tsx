import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {EpisodePalette} from '../types';

interface CounterOverlayProps {
  value?: string | null;
  palette: EpisodePalette;
  fontFamily: string;
}

export const CounterOverlay: React.FC<CounterOverlayProps> = ({
  value,
  palette,
  fontFamily,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  if (!value) return null;

  const progress = spring({
    frame: Math.max(0, frame - 3),
    fps,
    config: {damping: 15, stiffness: 150},
  });

  return (
    <div
      style={{
        position: 'absolute',
        top: 136,
        right: 140,
        padding: '12px 24px',
        borderRadius: 18,
        backgroundColor: 'rgba(15, 23, 42, 0.82)',
        color: palette.caption_highlight,
        fontFamily,
        fontSize: 26,
        fontWeight: 700,
        letterSpacing: '0.04em',
        border: `2px solid ${palette.caption_highlight}`,
        boxShadow: '0 8px 22px rgba(0, 0, 0, 0.3)',
        transform: `scale(${0.88 + progress * 0.12})`,
        opacity: progress,
      }}
    >
      {value}
    </div>
  );
};
