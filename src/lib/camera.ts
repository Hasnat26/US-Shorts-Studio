import {Easing, interpolate} from 'remotion';

/** One camera keyframe: [frame, zoom, focusX, focusY] in world (painting) pixels. */
export type CameraKey = readonly [number, number, number, number];

const ease = Easing.bezier(0.45, 0, 0.55, 1);

/**
 * Keyframed 9:16 camera over a painting that may be taller than the frame.
 * The focus is clamped so the view never shows past the painting's edges.
 * `offset` adds a shake (world px) after interpolation.
 * Apply `transform` to an <AbsoluteFill style={{transformOrigin: '0 0'}}> holding the world.
 */
export const cameraAt = (
	frame: number,
	keys: readonly CameraKey[],
	world = {w: 1080, h: 1920},
	offset = {x: 0, y: 0},
	frameSize = {w: 1080, h: 1920},
) => {
	const kf = keys.map((k) => k[0]);
	const at = (i: 1 | 2 | 3) =>
		interpolate(frame, kf, keys.map((k) => k[i]), {easing: ease, extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
	const hw = frameSize.w / 2;
	const hh = frameSize.h / 2;
	const s = at(1);
	const fx = Math.min(world.w - hw / s, Math.max(hw / s, at(2) + offset.x));
	const fy = Math.min(world.h - hh / s, Math.max(hh / s, at(3) + offset.y));
	return {s, fx, fy, transform: `translate(${hw}px, ${hh}px) scale(${s}) translate(${-fx}px, ${-fy}px)`};
};

/** Squash pulse around 1 (e.g. a landing): 1 - amt at the middle of [t0, t0 + len]. */
export const pulse = (f: number, t0: number, amt = 0.1, len = 10) =>
	f < t0 || f > t0 + len ? 1 : 1 - amt * Math.sin((Math.PI * (f - t0)) / len);

/** 0 → 1 → 0 bump over [t0, t0 + len] (lean in, recoil). */
export const bump = (f: number, t0: number, len: number) => (f < t0 || f > t0 + len ? 0 : Math.sin((Math.PI * (f - t0)) / len));

/** Decaying shake starting at t0 (camera or a character). */
export const shake = (f: number, t0: number, len = 12, amp = 1) =>
	f < t0 || f > t0 + len ? 0 : Math.sin((f - t0) * 2.1) * amp * (1 - (f - t0) / len);
