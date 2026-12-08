import React from 'react';
import {useCurrentFrame} from 'remotion';
import {progress} from '../lib/motion';
import {SAFE} from './SafeZone';

export const CAPTION_FONT = "'Segoe UI', 'Arial Rounded MT Bold', Arial, sans-serif";
const INK = '#3A2E39';
const HIGHLIGHT = '#F2711C';

/** One caption, timed in frames. */
export type CaptionLine = {readonly from: number; readonly to: number; readonly text: string};

/**
 * Large caption near the top, centred in the Shorts safe zone.
 * Words wrapped in *stars* are highlighted, e.g. "Let's *share*!".
 */
const Line: React.FC<{readonly line: CaptionLine}> = ({line}) => {
	const frame = useCurrentFrame();
	// A caption that starts at frame 0 is fully visible immediately (the hook).
	const fadeIn = line.from === 0 ? 1 : progress(frame, line.from, line.from + 8);
	const fadeOut = 1 - progress(frame, line.to - 8, line.to);
	const opacity = Math.min(fadeIn, fadeOut);
	const parts = line.text.split('*');
	return (
		<div
			style={{
				position: 'absolute',
				top: 230,
				left: 50,
				right: 1080 - SAFE.right + 20,
				display: 'flex',
				justifyContent: 'center',
				opacity,
				translate: `0px ${(1 - fadeIn) * 24}px`,
			}}
		>
			<div
				style={{
					background: 'rgba(255,255,255,0.92)',
					borderRadius: 48,
					padding: '28px 48px',
					fontFamily: CAPTION_FONT,
					fontWeight: 900,
					fontSize: 92,
					lineHeight: 1.12,
					color: INK,
					textAlign: 'center',
					boxShadow: '0 10px 0 rgba(58,46,57,0.12)',
				}}
			>
				{parts.map((p, i) => (
					<span key={i} style={i % 2 ? {color: HIGHLIGHT} : undefined}>
						{p}
					</span>
				))}
			</div>
		</div>
	);
};

export const Captions: React.FC<{readonly lines: readonly CaptionLine[]}> = ({lines}) => {
	const frame = useCurrentFrame();
	const current = lines.filter((l) => frame >= l.from && frame < l.to);
	return (
		<>
			{current.map((l) => (
				<Line key={l.from} line={l} />
			))}
		</>
	);
};
