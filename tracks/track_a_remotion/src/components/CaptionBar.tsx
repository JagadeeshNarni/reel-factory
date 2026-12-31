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

  const textColor = typography?.subtitle_text_color || palette.text;
  const highlightColor =
    typography?.subtitle_highlight_color || palette.caption_highlight;
  const bgHex = typography?.subtitle_bg_color || palette.background;
  const bgOpacity = typography?.subtitle_bg_opacity ?? 0.78;
  const strokeColor = typography?.subtitle_stroke_color || bgHex;
  const fontWeight = typography?.subtitle_weight ?? 700;
  const resolvedFont = typography?.subtitle_font
    ? `"${typography.subtitle_font}", ${fontFamily}`
    : fontFamily;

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
          backgroundColor: hexToRgba(bgHex, bgOpacity),
          padding: isLandscape ? '14px 30px' : '18px 28px',
          borderRadius: 24,
          border: `2px solid ${hexToRgba(textColor, 0.22)}`,
          boxShadow: '0 14px 38px rgba(0, 0, 0, 0.50)',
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
                fontFamily: resolvedFont,
                fontSize: isLandscape ? 44 : 46,
                fontWeight,
                color: isActive ? highlightColor : textColor,
                WebkitTextStroke: `1px ${hexToRgba(strokeColor, 0.65)}`,
                textShadow: '0 4px 12px rgba(0, 0, 0, 0.80)',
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
