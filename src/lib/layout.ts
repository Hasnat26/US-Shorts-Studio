/** Everything that depends on the frame size. Pure, so node can test it (test_studio/layout.test.mts). */
import type {CameraKey} from './camera';

export type Format = '9x16' | '16x9';

export const LAYOUTS = {
	// pivot y = SAFE.bottom, so feet never drop into the Shorts UI
	'9x16': {width: 1080, height: 1920, pivotX: [500, 700], pivotY: 1440, caption: {top: 230, left: 50, right: 182, size: 92}, originY: '72%', glideY: 900},
	// pivot y = the ground line, so feet never move; pivot x stays near the middle so nobody is pushed out
	'16x9': {width: 1920, height: 1080, pivotX: [800, 1120], pivotY: 900, caption: {top: 40, left: 160, right: 160, size: 72}, originY: '83%', glideY: 506},
} as const;

export type Layout = (typeof LAYOUTS)[Format];

export const layoutOf = (format?: Format): Layout => LAYOUTS[format ?? '9x16'];

const ZOOMS = [1.0, 1.05, 1.025];
const MOVE = 9; // frames for each push

/**
 * One camera framing per line: wide, close, medium in turn. Each zoom grows about a point on the pivot
 * line, between the speaker and the middle of the cast. faceX = the scene x of a speaker's face.
 */
export const lineCamera = (lines: readonly {readonly from: number; readonly speaker: string}[],
	faceX: (speaker: string) => number | undefined, L: Layout): CameraKey[] => {
	const midX = L.width / 2;
	const midY = L.height / 2;
	const keys: CameraKey[] = [[0, 1, midX, midY]];
	let prev: CameraKey = keys[0];
	lines.forEach((l, i) => {
		const x = faceX(l.speaker);
		if (x === undefined || l.from <= prev[0]) return;
		const z = ZOOMS[i % ZOOMS.length];
		const px = Math.min(L.pivotX[1], Math.max(L.pivotX[0], x));
		const next: CameraKey = [l.from + MOVE, z, px + (midX - px) / z, L.pivotY + (midY - L.pivotY) / z];
		keys.push([l.from, prev[1], prev[2], prev[3]], next);
		prev = next;
	});
	return keys;
};

/** Who is drawn at frame f: the "on" list of the latest started line (the first line's before that), else everyone. */
export const onScreen = (lines: readonly {readonly from: number; readonly on?: readonly string[]}[], f: number,
	cast: readonly string[]): readonly string[] => {
	let line = lines[0];
	for (const l of lines) if (l.from <= f) line = l;
	return line?.on ?? cast;
};

/**
 * Slow drift on a still painting so it feels alive: a gentle breathing zoom (1.05 to 1.11, 20 s
 * cycle) and a small sideways sway (26 s cycle) that alternates direction per scene. It never stops
 * in a long scene, and the sway stays inside the zoom margin, so no edge of the painting shows.
 */
export const drift = (local: number, index: number, width = 1080) => {
	const t = Math.max(0, local);
	const s = 1.08 + 0.03 * Math.sin((2 * Math.PI * t) / 600);
	const room = (s - 1) * (width / 2) * 0.8;
	const x = (index % 2 === 0 ? 1 : -1) * 0.7 * room * Math.sin((2 * Math.PI * t) / 780);
	return {s, x};
};

/** Top end of raindrop i at a frame. */
export const rainDrop = (i: number, frame: number, L: Layout) => ({
	x: (i * 137) % (L.width + 100),
	y: ((i * 263 + frame * (22 + (i % 5))) % (L.height + 80)) - 40,
});

/**
 * The soft contact shadow of a prop (issue #15): on its ground line, under where it stands. A floating
 * prop has none, and neither has one whose library entry says "shadow": false (a rainbow). A prop in the air (gliding in, or the little landing hop) casts a smaller, fainter one
 * that grows as it comes down, like a character's. `bottom` is where the prop is now, `ground` its line.
 */
export const propShadow = (p: {readonly float?: boolean; readonly shadow?: boolean}, at: {readonly cx: number; readonly bottom: number; readonly width: number}, ground: number) => {
	if (p.float || p.shadow === false) return null;
	const near = 1 / (1 + Math.max(0, ground - at.bottom) / 300);
	const w = at.width * 0.85 * near;
	return {cx: at.cx, cy: ground, w, h: w * 0.22, opacity: 0.9 * near};
};
