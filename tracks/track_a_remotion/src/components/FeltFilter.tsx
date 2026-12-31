import React from 'react';

export const FeltFilter: React.FC<{id?: string}> = ({id = 'felt-paper-filter'}) => {
  return (
    <svg
      width={0}
      height={0}
      style={{position: 'absolute', pointerEvents: 'none'}}
      aria-hidden="true"
    >
      <defs>
        <filter id={id} x="-5%" y="-5%" width="110%" height="110%">
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.65"
            numOctaves="3"
            seed="7"
            result="noise"
          />
          <feDiffuseLighting
            in="noise"
            lightingColor="#fff8ea"
            surfaceScale="1.2"
            result="light"
          >
            <feDistantLight azimuth="45" elevation="55" />
          </feDiffuseLighting>
          <feBlend in="SourceGraphic" in2="light" mode="multiply" result="blended" />
          <feComposite in="blended" in2="SourceAlpha" operator="in" />
        </filter>
      </defs>
    </svg>
  );
};
