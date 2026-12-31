import React from 'react';
import {useVideoConfig} from 'remotion';

export const SafeZoneDebug: React.FC<{enabled?: boolean}> = ({enabled}) => {
  const {width, height} = useVideoConfig();
  if (!enabled) return null;

  const isLandscape = width > height;

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        pointerEvents: 'none',
        zIndex: 999,
      }}
    >
      {/* Subject safe zone */}
      <div
        style={{
          position: 'absolute',
          left: isLandscape ? 140 : 80,
          top: isLandscape ? 120 : 220,
          width: isLandscape ? 1640 : 860,
          height: isLandscape ? 740 : 1240,
          border: '3px dashed rgba(0, 255, 160, 0.75)',
        }}
      />
      {/* Captions safe zone */}
      <div
        style={{
          position: 'absolute',
          left: isLandscape ? 260 : 90,
          top: isLandscape ? 860 : 1380,
          width: isLandscape ? 1400 : 840,
          height: isLandscape ? 155 : 200,
          border: '3px dashed rgba(255, 215, 0, 0.85)',
        }}
      />
    </div>
  );
};
