import assert from 'node:assert/strict';
import {test} from 'node:test';
import {blinkSeeded} from '../src/lib/blink.ts';

const starts = (seed: number, frames = 30 * 60) => {
	const out: number[] = [];
	for (let f = 1; f < frames; f++) if (blinkSeeded(f, seed) > 0 && blinkSeeded(f - 1, seed) === 0) out.push(f);
	return out;
};

test('blinks come at uneven gaps of about 2 to 5 seconds', () => {
	const s = starts(1);
	const gaps = s.slice(1).map((v, i) => v - s[i]).filter(g => g > 20); // leave out the double blinks
	assert.ok(s.length >= 12 && s.length <= 40, `blinks in a minute: ${s.length}`);
	assert.ok(Math.min(...gaps) >= 60 && Math.max(...gaps) <= 150, `gaps ${Math.min(...gaps)}..${Math.max(...gaps)}`);
	assert.ok(new Set(gaps).size > gaps.length / 2, 'not a fixed beat');
});

test('two characters never have their eyes shut on the same frame', () => {
	const both: string[] = [];
	for (let f = 0; f < 30 * 60; f++) {
		const shut = [1, 2, 3].filter((seed) => blinkSeeded(f, seed) > 0);
		if (shut.length > 1) both.push(`${f}: ${shut}`);
	}
	assert.deepEqual(both, []);
});

test('the same seed blinks the same way every render, and the eyes close fully', () => {
	assert.deepEqual(starts(3), starts(3));
	const closed = Array.from({length: 600}, (_, f) => blinkSeeded(f, 3));
	assert.equal(Math.max(...closed), 1);
	assert.equal(Math.min(...closed), 0);
});
