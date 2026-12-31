import React, {useMemo} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {createTikTokStyleCaptions} from '@remotion/captions';
import {CaptionToken, EpisodePalette} from '../types';

interface CaptionBarProps {
  captions: CaptionToken[];
  palette: EpisodePalette;
  fontFamily: string;
}

export const CaptionBar: React.FC<CaptionBarProps> = ({
  captions,
  palette,
  fontFamily,
}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const isLandscape = width > height;
  const currentTimeMs = (frame / fps) * 1000;

  const pages = useMemo(() => {
    if (!captions || captions.length === 0) return [];
    const cleaned = captions.map((c) => ({
      ...c,
      text: c.text.replace(/—|--/g, ' '),
    }));
    const {pages: generated} = createTikTokStyleCaptions({
      captions: cleaned,
      combineTokensWithinMilliseconds: 1350,
    });
    return generated;
  }, [captions]);

  const activePage = pages.find((page, index) => {
    const nextStart =
      index + 1 < pages.length
        ? pages[index + 1].startMs
        : page.startMs + page.durationMs + 400;
    return currentTimeMs >= page.startMs && currentTimeMs < nextStart;
  });

  if (!activePage) return null;

  return (
    <div
      style={{
        position: 'absolute',
        top: isLandscape ? 865 : 1385,
        left: isLandscape ? 260 : 90,
        width: isLandscape ? 1400 : 840,
        minHeight: isLandscape ? 130 : 175,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          maxWidth: '100%',
          boxSizing: 'border-box',
          backgroundColor: 'rgba(8, 12, 22, 0.90)',
          padding: isLandscape ? '14px 30px' : '18px 28px',
          borderRadius: 24,
          border: `2px solid rgba(255, 255, 255, 0.22)`,
          boxShadow: '0 14px 38px rgba(0, 0, 0, 0.55)',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          textAlign: 'center',
          lineHeight: 1.24,
        }}
      >
        {activePage.tokens.map((token, idx) => {
          const isActive =
            currentTimeMs >= token.fromMs && currentTimeMs <= token.toMs + 60;
          return (
            <span
              key={`${token.fromMs}-${idx}`}
              style={{
                whiteSpace: 'pre',
                fontFamily,
                fontSize: isLandscape ? 44 : 46,
                fontWeight: 700,
                color: isActive ? palette.caption_highlight : '#FFFFFF',
                WebkitTextStroke: '1px rgba(0, 0, 0, 0.65)',
                textShadow: '0 4px 12px rgba(0, 0, 0, 0.85)',
              }}
            >
              {token.text}
            </span>
          );
        })}
      </div>
    </div>
  );
};
