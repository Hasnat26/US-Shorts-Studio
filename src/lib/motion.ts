import {Easing, interpolate} from 'remotion';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** Eased 0→1 progress between two frames. */
export const progress = (frame: number, from: number, to: number) =>
	interpolate(frame, [from, to], [0, 1], {...clamp, easing: Easing.bezier(0.33, 1, 0.68, 1)});

/** Move a value between two numbers over a frame range (eased). */
export const tween = (frame: number, from: number, to: number, a: number, b: number) =>
	a + (b - a) * progress(frame, from, to);

/**
 * Natural blink: closes for ~5 frames every `period` frames.
 * `offset` keeps characters from blinking together.
 */
export const blinkAt = (frame: number, period = 96, offset = 0) => {
	const t = (frame + offset) % period;
	if (t > 5) return 0;
	return t <= 2 ? t / 2 : (5 - t) / 3;
};

/** Gentle idle breathing bob in px. */
export const bob = (frame: number, amplitude = 6, period = 60, offset = 0) =>
	Math.sin(((frame + offset) / period) * Math.PI * 2) * amplitude;

/** Hop height in px while moving between two frames (n hops). */
export const hop = (frame: number, from: number, to: number, hops = 2, height = 70) => {
	if (frame < from || frame > to) return 0;
	const t = (frame - from) / (to - from);
	return -Math.abs(Math.sin(t * Math.PI * hops)) * height;
};
