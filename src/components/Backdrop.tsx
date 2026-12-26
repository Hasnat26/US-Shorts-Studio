import React from 'react';
import {AbsoluteFill, Img, staticFile} from 'remotion';

/** A place the story is in from frame `from` on (a public image path). */
export type Scene = {readonly from: number; readonly bg: string};

/** One scene per change of place: lines carry `bg`; a line without one keeps the place before it. */
export const scenesOf = (lines: readonly {readonly from: number; readonly bg?: string}[], fallback: string): Scene[] => {
	const out: Scene[] = [{from: 0, bg: lines[0]?.bg ?? fallback}];
	for (const l of lines) {
		const bg = l.bg ?? out[out.length - 1].bg;
		if (bg !== out[out.length - 1].bg && l.from > out[out.length - 1].from) out.push({from: l.from, bg});
	}
	return out;
};

/**
 * Slow drift on a still painting so it feels alive: a gentle breathing zoom (1.05 to 1.11, 20 s
 * cycle) and a small sideways sway (26 s cycle) that alternates direction per scene. It never stops
 * in a long scene, and the sway stays inside the zoom margin, so no edge of the painting shows.
 * The pivot sits low (where characters stand) so the ground barely moves under their feet.
 */
export const drift = (local: number, index: number) => {
	const t = Math.max(0, local);
	const s = 1.08 + 0.03 * Math.sin((2 * Math.PI * t) / 600);
	const room = (s - 1) * 540 * 0.8;
	const x = (index % 2 === 0 ? 1 : -1) * 0.7 * room * Math.sin((2 * Math.PI * t) / 780);
	return {s, x};
};

const Painting: React.FC<{src: string; local: number; index: number; motion: boolean}> = ({
	src,
	local,
	index,
	motion,
}) => {
	const {s, x} = motion ? drift(local, index) : {s: 1, x: 0};
	return (
		<AbsoluteFill>
			<Img
				src={staticFile(src)}
				style={{
					width: '100%',
					height: '100%',
					objectFit: 'cover',
					transformOrigin: '50% 72%',
					transform: motion ? `translateX(${x}px) scale(${s})` : undefined,
				}}
			/>
		</AbsoluteFill>
	);
};

/**
 * The background of a Story: the current place, cutting to the next as its line starts. (A crossfade
 * showed both paintings at once.) Clean images only: no blur or watercolour filter.
 */
export const Backdrop: React.FC<{scenes: readonly Scene[]; frame: number; motion?: boolean}> = ({scenes, frame, motion = true}) => {
	let i = 0;
	while (i + 1 < scenes.length && frame >= scenes[i + 1].from) i++;
	return <Painting src={scenes[i].bg} local={frame - scenes[i].from} index={i} motion={motion} />;
};
