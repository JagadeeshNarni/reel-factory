import React from 'react';

export const SafeZoneDebug: React.FC<{enabled?: boolean}> = ({enabled}) => {
  if (!enabled) return null;
  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        pointerEvents: 'none',
        zIndex: 999,
      }}
    >
      {/* Subject safe zone: X 80..940, Y 220..1460 */}
      <div
        style={{
          position: 'absolute',
          left: 80,
          top: 220,
          width: 860,
          height: 1240,
          border: '3px dashed rgba(0, 255, 160, 0.75)',
        }}
      />
      {/* Captions safe zone: X 90..930, Y 1380..1580 */}
      <div
        style={{
          position: 'absolute',
          left: 90,
          top: 1380,
          width: 840,
          height: 200,
          border: '3px dashed rgba(255, 215, 0, 0.85)',
        }}
      />
    </div>
  );
};
