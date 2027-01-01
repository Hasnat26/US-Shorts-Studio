/**
 * Blinks at uneven, seeded gaps of 2 to 5 seconds, with now and then a quick double blink, so no two
 * characters blink together and nobody blinks like a clock (RENDER-CHECK A3). The same seed gives the
 * same blinks on every render. Returns how closed the eyes are, 0 to 1 (a blink takes 6 frames).
 */
const rand = (seed: number, n: number) => {
	const x = Math.sin(seed * 12.9898 + n * 78.233) * 43758.5453;
	return x - Math.floor(x);
};

const shut = (d: number) => (d <= 2 ? d / 2 : (5 - d) / 3);

export const DOUBLE_GAP = 8; // frames from the first blink of a double blink to the second

/** whether a lower seed (an earlier character in the cast) has its eyes shut during a blink starting at `at` */
const taken = (at: number, seed: number, fps: number) => {
	for (let s = 1; s < seed; s++) for (let f = at; f <= at + 5; f++) if (blinkSeeded(f, s, fps) > 0) return true;
	return false;
};

export const blinkSeeded = (frame: number, seed: number, fps = 30): number => {
	let at = Math.round((0.5 + rand(seed, 0) * 2) * fps);
	// a blink may be taken early, so look a little past the frame
	for (let k = 1; at <= frame + 36; k++) {
		let start = at;
		// only near the frame asked about: further off the answer cannot change
		if (Math.abs(frame - at) <= 48) while (taken(start, seed, fps)) start -= 12;
		const d = frame - start;
		if (d >= 0 && d <= 5) return shut(d);
		if (rand(seed, 3 * k + 1) < 0.15 && d >= DOUBLE_GAP && d <= DOUBLE_GAP + 5) return shut(d - DOUBLE_GAP);
		at += Math.round((2 + rand(seed, 3 * k) * 3) * fps);
	}
	return 0;
};
