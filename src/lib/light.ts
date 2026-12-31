/**
 * Scene light: the background is graded with "multiply" colour layers (see Backdrop); characters, props and
 * shadows get the same colours as per-channel factors. No imports, so node can test it.
 */
type Layer = {readonly rgb: readonly [number, number, number]; readonly a: number};

export const NIGHT: Layer = {rgb: [70, 90, 160], a: 0.85};
export const TINTS: Record<string, Layer> = {
	cloudy: {rgb: [120, 135, 160], a: 0.3},
	rain: {rgb: [95, 115, 150], a: 0.38},
	storm: {rgb: [70, 80, 125], a: 0.5},
};
export const css = ({rgb, a}: Layer) => `rgba(${rgb.join(',')},${a})`;

/** How much of the background's night the characters get: all of it hides eyes and mouths. */
const NIGHT_ON_CHARACTERS = 0.65;

export type Light = readonly [number, number, number];

const multiply = ({rgb, a}: Layer): Light => [1 - a + (a * rgb[0]) / 255, 1 - a + (a * rgb[1]) / 255, 1 - a + (a * rgb[2]) / 255];
const times = (x: Light, y: Light): Light => [x[0] * y[0], x[1] * y[1], x[2] * y[2]];
const NONE: Light = [1, 1, 1];

/** The light on characters for a shot, or null for no change at all (day, rain and storm). */
export const lightOf = (weather?: string, time?: string): Light | null => {
	const night = time === 'night' ? multiply({rgb: NIGHT.rgb, a: NIGHT.a * NIGHT_ON_CHARACTERS}) : null;
	const cloud = weather === 'cloudy' ? multiply(TINTS.cloudy) : null;
	return night && cloud ? times(night, cloud) : (night ?? cloud);
};

/** As the background does when weather changes over one painting: the new look fades in (t, 0 to 1) over the old. */
export const fadeLight = (before: Light | null, now: Light | null, t: number): Light | null => {
	if (t >= 1) return now;
	if (!before && !now) return null;
	const n = now ?? NONE;
	return times(before ?? NONE, [1 + t * (n[0] - 1), 1 + t * (n[1] - 1), 1 + t * (n[2] - 1)]);
};
