import React from 'react';
import {AbsoluteFill, getInputProps} from 'remotion';

/**
 * YouTube Shorts safe zone: the player UI covers roughly the bottom 25% and the right 15% of a 1080 x 1920 frame.
 * Keep key action, objects, numbers and captions inside x < SAFE.right and y < SAFE.bottom.
 * Debug overlay: render with --props='{"safeZone":true}' to tint the unsafe zones red.
 */
export const SAFE = {right: 918, bottom: 1440, centerX: 459} as const;

export const SafeZoneOverlay: React.FC = () => {
	const on = Boolean((getInputProps() as {safeZone?: boolean}).safeZone);
	if (!on) return null;
	const tint = 'rgba(230, 30, 60, 0.28)';
	const line = '3px dashed rgba(200, 0, 40, 0.9)';
	return (
		<AbsoluteFill style={{pointerEvents: 'none'}}>
			<div style={{position: 'absolute', left: 0, top: SAFE.bottom, width: 1080, height: 1920 - SAFE.bottom, background: tint, borderTop: line}} />
			<div style={{position: 'absolute', left: SAFE.right, top: 0, width: 1080 - SAFE.right, height: SAFE.bottom, background: tint, borderLeft: line}} />
		</AbsoluteFill>
	);
};
