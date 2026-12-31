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
  const {fps} = useVideoConfig();
  const currentTimeMs = (frame / fps) * 1000;

  const pages = useMemo(() => {
    if (!captions || captions.length === 0) return [];
    const {pages: generated} = createTikTokStyleCaptions({
      captions,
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
        top: 1390,
        left: 90,
        width: 840,
        minHeight: 170,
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
          backgroundColor: 'rgba(10, 14, 24, 0.86)',
          padding: '16px 26px',
          borderRadius: 24,
          border: `2px solid rgba(255, 255, 255, 0.14)`,
          boxShadow: '0 14px 36px rgba(0, 0, 0, 0.42)',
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
                fontSize: 42,
                fontWeight: 700,
                color: isActive ? palette.caption_highlight : '#F8FAFC',
                textShadow: '0 3px 10px rgba(0, 0, 0, 0.65)',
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
