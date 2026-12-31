import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {EpisodePalette, PuppetPose} from '../types';

interface PuppetRigProps {
  pose?: PuppetPose | null;
  palette: EpisodePalette;
  useFelt?: boolean;
}

export const PuppetRig: React.FC<PuppetRigProps> = ({pose, palette, useFelt}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: {damping: 14, stiffness: 120, mass: 0.9},
  });

  const bounceAmp = pose?.bounce ?? 1.0;
  const bob = Math.sin(frame / 9) * 8 * bounceAmp;
  const headTilt = (pose?.headTilt ?? 0) + Math.sin(frame / 14) * 4;
  const leftArm = (pose?.leftArm ?? -22) + Math.sin(frame / 10) * 9;
  const rightArm = (pose?.rightArm ?? 26) + Math.cos(frame / 11) * 9;

  return (
    <svg
      viewBox="0 0 420 560"
      width={420}
      height={560}
      style={{
        transform: `translateY(${(1 - enter) * 70 + bob}px) scale(${0.86 + enter * 0.14})`,
        filter: useFelt ? 'url(#felt-paper-filter) drop-shadow(0 18px 24px rgba(28,25,23,0.18))' : 'drop-shadow(0 18px 28px rgba(0,0,0,0.28))',
      }}
    >
      {/* Legs */}
      <g transform="translate(175, 390)">
        <rect x={-20} y={0} width={38} height={125} rx={19} fill={palette.secondary} />
        <circle cx={0} cy={12} r={7} fill={palette.accent} />
      </g>
      <g transform="translate(245, 390)">
        <rect x={-18} y={0} width={38} height={125} rx={19} fill={palette.secondary} />
        <circle cx={0} cy={12} r={7} fill={palette.accent} />
      </g>

      {/* Left Arm (jointed pivot pin at shoulder) */}
      <g transform={`translate(132, 232) rotate(${leftArm})`}>
        <rect x={-18} y={-14} width={36} height={148} rx={18} fill={palette.primary} />
        <circle cx={0} cy={0} r={8} fill={palette.accent} stroke={palette.secondary} strokeWidth={3} />
        <circle cx={0} cy={128} r={16} fill={palette.accent} />
      </g>

      {/* Right Arm (jointed pivot pin at shoulder) */}
      <g transform={`translate(288, 232) rotate(${rightArm})`}>
        <rect x={-18} y={-14} width={36} height={148} rx={18} fill={palette.primary} />
        <circle cx={0} cy={0} r={8} fill={palette.accent} stroke={palette.secondary} strokeWidth={3} />
        <circle cx={0} cy={128} r={16} fill={palette.accent} />
      </g>

      {/* Torso */}
      <rect
        x={132}
        y={204}
        width={156}
        height={200}
        rx={46}
        fill={palette.primary}
        stroke={palette.secondary}
        strokeWidth={6}
      />
      {/* Felt stitch badge */}
      <rect
        x={172}
        y={246}
        width={76}
        height={56}
        rx={14}
        fill={palette.secondary}
        stroke={palette.accent}
        strokeWidth={3}
        strokeDasharray="6 5"
      />
      <circle cx={210} cy={274} r={14} fill={palette.caption_highlight} />

      {/* Head (jointed neck pivot) */}
      <g transform={`translate(210, 178) rotate(${headTilt})`}>
        <circle
          cx={0}
          cy={-66}
          r={74}
          fill={palette.accent}
          stroke={palette.secondary}
          strokeWidth={6}
        />
        {/* Eyes */}
        <circle cx={-24} cy={-74} r={9} fill={palette.secondary} />
        <circle cx={24} cy={-74} r={9} fill={palette.secondary} />
        <circle cx={-21} cy={-77} r={3} fill={palette.accent} />
        <circle cx={27} cy={-77} r={3} fill={palette.accent} />
        {/* Warm smile */}
        <path
          d="M -22 -44 Q 0 -24 22 -44"
          fill="none"
          stroke={palette.secondary}
          strokeWidth={6}
          strokeLinecap="round"
        />
        {/* Neck pin */}
        <circle cx={0} cy={0} r={8} fill={palette.primary} stroke={palette.accent} strokeWidth={3} />
      </g>
    </svg>
  );
};
