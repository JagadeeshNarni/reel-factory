import React from 'react';

export type SurfaceTextureType =
  | 'none'
  | 'paper'
  | 'fabric'
  | 'film_grain'
  | 'halftone'
  | 'grid';

interface SurfaceFilterProps {
  texture: SurfaceTextureType;
  id?: string;
  accentColor?: string;
  lightingColor?: string;
}

/**
 * Dynamic topic-driven surface overlay filter (v4.1).
 * Replaces legacy FeltFilter with configurable textures driven purely by art_direction.
 */
export const SurfaceFilter: React.FC<SurfaceFilterProps> = ({
  texture,
  id = 'surface-texture-filter',
  accentColor,
  lightingColor,
}) => {
  if (!texture || texture === 'none') {
    return null;
  }

  if (texture === 'grid') {
    const lineColor = accentColor ?? 'currentColor';
    return (
      <div
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          opacity: 0.14,
          backgroundImage: `linear-gradient(${lineColor} 1px, transparent 1px), linear-gradient(90deg, ${lineColor} 1px, transparent 1px)`,
          backgroundSize: '48px 48px',
        }}
      />
    );
  }

  if (texture === 'halftone') {
    const dotColor = accentColor ?? 'currentColor';
    return (
      <div
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          opacity: 0.12,
          backgroundImage: `radial-gradient(${dotColor} 1.4px, transparent 1.4px)`,
          backgroundSize: '14px 14px',
        }}
      />
    );
  }

  const baseFreq =
    texture === 'film_grain'
      ? '0.85'
      : texture === 'fabric'
        ? '0.22'
        : '0.04';
  const octaves = texture === 'film_grain' ? 2 : texture === 'fabric' ? 4 : 3;
  const opacity = texture === 'film_grain' ? 0.12 : texture === 'fabric' ? 0.16 : 0.18;

  return (
    <>
      <svg
        width="0"
        height="0"
        style={{position: 'absolute', pointerEvents: 'none'}}
        aria-hidden="true"
      >
        <defs>
          <filter id={id} x="-5%" y="-5%" width="110%" height="110%">
            <feTurbulence
              type="fractalNoise"
              baseFrequency={baseFreq}
              numOctaves={octaves}
              result="noise"
            />
            <feDiffuseLighting
              in="noise"
              lightingColor={lightingColor ?? 'currentColor'}
              surfaceScale={texture === 'paper' ? 1.5 : 1.1}
              result="light"
            >
              <feDistantLight azimuth={45} elevation={58} />
            </feDiffuseLighting>
          </filter>
        </defs>
      </svg>
      <div
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          filter: `url(#${id})`,
          opacity,
          mixBlendMode: 'overlay',
        }}
      />
    </>
  );
};
