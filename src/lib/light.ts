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

/** The darkest a channel gets on a character when rain or storm falls at night, to keep eyes and mouths readable. */
const FLOOR = 0.5;

/** The light on characters for a shot, or null for no change at all (a clear day). */
export const lightOf = (weather?: string, time?: string): Light | null => {
	const night = time === 'night' ? multiply({rgb: NIGHT.rgb, a: NIGHT.a * NIGHT_ON_CHARACTERS}) : null;
	const sky = weather && TINTS[weather] ? multiply(TINTS[weather]) : null;
	if (!night || !sky) return night ?? sky;
	const [r, g, b] = times(night, sky);
	return weather === 'cloudy' ? [r, g, b] : [Math.max(FLOOR, r), Math.max(FLOOR, g), Math.max(FLOOR, b)];
};

export const FLASH_RGB: Light = [255, 248, 225];

/** A storm's lightning glow at frame f (0 to 0.28), for the painting and the characters alike: soft, every 4 seconds. */
export const flashAt = (weather: string | undefined, f: number) =>
	weather === 'storm' ? Math.max(0, 1 - Math.abs((f % 120) - 40) / 12) * 0.28 : 0;

/** The flash while the weather fades in (t, 0 to 1): the old one stays under the new, as on the painting. */
export const fadeFlash = (before: number, now: number, t: number) => (t >= 1 ? now : 1 - (1 - before) * (1 - t * now));

/** SVG feColorMatrix values: multiply by the light, then lift toward the flash colour. Null = leave as is. */
export const colorMatrix = (light: Light | null, flash: number): string | null => {
	if (!light && !flash) return null;
	const [r, g, b] = (light ?? NONE).map((v) => v * (1 - flash));
	const [x, y, z] = FLASH_RGB.map((c) => (flash * c) / 255);
	return `${r} 0 0 0 ${x}  0 ${g} 0 0 ${y}  0 0 ${b} 0 ${z}  0 0 0 1 0`;
};

/** As the background does when weather changes over one painting: the new look fades in (t, 0 to 1) over the old. */
export const fadeLight = (before: Light | null, now: Light | null, t: number): Light | null => {
	if (t >= 1) return now;
	if (!before && !now) return null;
	const n = now ?? NONE;
	return times(before ?? NONE, [1 + t * (n[0] - 1), 1 + t * (n[1] - 1), 1 + t * (n[2] - 1)]);
};
