import React, {useMemo} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {createTikTokStyleCaptions} from '@remotion/captions';
import {CaptionToken, EpisodePalette, TypographySpec} from '../types';

interface CaptionBarProps {
  captions: CaptionToken[];
  palette: EpisodePalette;
  fontFamily: string;
  typography?: TypographySpec | null;
}

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace('#', '').trim();
  const full =
    clean.length === 3
      ? clean
          .split('')
          .map((c) => c + c)
          .join('')
      : clean;
  if (full.length !== 6) {
    return `rgba(0, 0, 0, ${alpha})`;
  }
  const r = parseInt(full.slice(0, 2), 16);
  const g = parseInt(full.slice(2, 4), 16);
  const b = parseInt(full.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/**
 * Clean borderless cinema subtitles with crisp active-word highlight pill
 * (inspired by modern cinematic vertical storytelling — zero heavy dark box covering art).
 */
export const CaptionBar: React.FC<CaptionBarProps> = ({
  captions,
  palette,
  fontFamily,
  typography,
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
      combineTokensWithinMilliseconds: 1050,
    });
    return generated;
  }, [captions]);

  const activePage = pages.find((page, index) => {
    const nextStart =
      index + 1 < pages.length
        ? pages[index + 1].startMs
        : page.startMs + page.durationMs + 350;
    return currentTimeMs >= page.startMs && currentTimeMs < nextStart;
  });

  if (!activePage) return null;

  const textColor = typography?.subtitle_text_color || palette.text;
  const highlightBg =
    typography?.subtitle_highlight_color || palette.caption_highlight;
  const strokeColor = typography?.subtitle_stroke_color || palette.background;
  const resolvedFont = typography?.subtitle_font
    ? `"${typography.subtitle_font}", ${fontFamily}`
    : fontFamily;

  return (
    <div
      style={{
        position: 'absolute',
        top: isLandscape ? 880 : 1405,
        left: isLandscape ? 240 : 72,
        width: isLandscape ? 1440 : 936,
        minHeight: isLandscape ? 120 : 160,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          maxWidth: '100%',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          alignItems: 'center',
          rowGap: 6,
          columnGap: 4,
          textAlign: 'center',
          lineHeight: 1.28,
        }}
      >
        {activePage.tokens.map((token, idx) => {
          const isActive =
            currentTimeMs >= token.fromMs && currentTimeMs <= token.toMs + 60;
          const cleanText = token.text.trim();
          if (!cleanText) return null;
          return (
            <span
              key={`${token.fromMs}-${idx}`}
              style={{
                display: 'inline-block',
                fontFamily: resolvedFont,
                fontSize: isLandscape ? 48 : 52,
                fontWeight: 800,
                padding: isActive ? '3px 14px' : '3px 6px',
                borderRadius: 12,
                backgroundColor: isActive ? highlightBg : 'transparent',
                color: isActive ? strokeColor : textColor,
                WebkitTextStroke: isActive
                  ? '0px transparent'
                  : `2px ${hexToRgba(strokeColor, 0.88)}`,
                paintOrder: 'stroke fill',
                textShadow: isActive
                  ? 'none'
                  : '0 4px 14px rgba(0, 0, 0, 0.92), 0 1px 3px rgba(0, 0, 0, 0.95)',
                boxShadow: isActive
                  ? `0 6px 20px ${hexToRgba(highlightBg, 0.45)}`
                  : 'none',
              }}
            >
              {cleanText}
            </span>
          );
        })}
      </div>
    </div>
  );
};
