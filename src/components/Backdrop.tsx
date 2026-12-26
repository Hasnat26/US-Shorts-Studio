import React from 'react';
import {AbsoluteFill, Easing, Img, interpolate, staticFile} from 'remotion';

/** A place the story is in from frame `from` on (a public image path). */
export type Scene = {readonly from: number; readonly bg: string};

/** Frames of the crossfade into a new place (0.4 s at 30 fps). It ends as the line starts. */
export const FADE = 12;

/** One scene per change of place: lines carry `bg`; a line without one keeps the place before it. */
export const scenesOf = (lines: readonly {readonly from: number; readonly bg?: string}[], fallback: string): Scene[] => {
	const out: Scene[] = [{from: 0, bg: lines[0]?.bg ?? fallback}];
	for (const l of lines) {
		const bg = l.bg ?? out[out.length - 1].bg;
		if (bg !== out[out.length - 1].bg && l.from > out[out.length - 1].from) out.push({from: l.from, bg});
	}
	return out;
};

/** When a scene's crossfade starts: FADE frames before it, but never before the scene ahead of it. */
const fadeStart = (scenes: readonly Scene[], i: number) => (i === 0 ? 0 : Math.max(scenes[i].from - FADE, scenes[i - 1].from + 1));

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

const Painting: React.FC<{src: string; local: number; index: number; opacity: number; motion: boolean}> = ({
	src,
	local,
	index,
	opacity,
	motion,
}) => {
	const {s, x} = motion ? drift(local, index) : {s: 1, x: 0};
	return (
		<AbsoluteFill style={{opacity}}>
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
 * The background of a Story: the current place, crossfading into the next when a line changes it.
 * Clean images only: no blur or watercolour filter, the paintings already carry their texture.
 */
export const Backdrop: React.FC<{scenes: readonly Scene[]; frame: number; motion?: boolean}> = ({scenes, frame, motion = true}) => {
	let i = 0;
	while (i + 1 < scenes.length && frame >= fadeStart(scenes, i + 1)) i++;
	const start = fadeStart(scenes, i);
	const opacity =
		i === 0 ? 1 : interpolate(frame, [start, scenes[i].from], [0, 1], {easing: Easing.inOut(Easing.quad), extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
	const prev = i > 0 && opacity < 1 ? i - 1 : -1;
	return (
		<>
			{prev >= 0 ? (
				<Painting src={scenes[prev].bg} local={frame - fadeStart(scenes, prev)} index={prev} opacity={1} motion={motion} />
			) : null}
			<Painting src={scenes[i].bg} local={frame - start} index={i} opacity={opacity} motion={motion} />
		</>
	);
};
