import assert from 'node:assert/strict';
import {test} from 'node:test';
import {drift, layoutOf, lineCamera, onScreen, rainDrop} from '../src/lib/layout.ts';

const lines = [{from: 30, speaker: 'a'}, {from: 60, speaker: 'b'}, {from: 90, speaker: 'c'}];
const faces: Record<string, number> = {a: 100, b: 1850, c: 960};

test('the format picks the frame size; no format is a Short', () => {
	assert.deepEqual([layoutOf('16x9').width, layoutOf('16x9').height], [1920, 1080]);
	assert.deepEqual([layoutOf().width, layoutOf().height], [1080, 1920]);
});

test('a Short keeps the camera it had', () => {
	const keys = lineCamera(lines.slice(0, 2), (s) => ({a: 465, b: 900})[s], layoutOf('9x16'));
	assert.deepEqual(keys.at(-3), [39, 1, 540, 960]);
	assert.deepEqual(keys.at(-1), [69, 1.05, 700 + (540 - 700) / 1.05, 1440 + (960 - 1440) / 1.05]);
});

test('16:9 camera stays inside the painting and keeps the whole cast in view', () => {
	const L = layoutOf('16x9');
	const keys = lineCamera(lines, (s) => faces[s], L);
	assert.equal(keys.length, 7);
	for (const [, z, x, y] of keys) {
		assert.ok(x - 960 / z >= -1e-6 && x + 960 / z <= 1920 + 1e-6);
		assert.ok(y - 540 / z >= -1e-6 && y + 540 / z <= 1080 + 1e-6);
		assert.ok(x - 960 / z <= 68 && x + 960 / z >= 1852);
	}
});

test('only the characters a line puts on screen are drawn', () => {
	const scenes = [{from: 10, on: ['a', 'b']}, {from: 50, on: ['c']}, {from: 90}];
	const all = ['a', 'b', 'c'];
	assert.deepEqual(onScreen(scenes, 0, all), ['a', 'b']);
	assert.deepEqual(onScreen(scenes, 50, all), ['c']);
	assert.deepEqual(onScreen(scenes, 95, all), all);
});

test('drift never shows an edge of a wide painting', () => {
	for (let f = 0; f < 800; f += 7) {
		const {s, x} = drift(f, 0, 1920);
		assert.ok(Math.abs(x) <= (s - 1) * 960);
	}
});

test('rain covers the frame, and a Short looks as before', () => {
	assert.deepEqual(rainDrop(3, 10, layoutOf('9x16')), {x: 411, y: ((3 * 263 + 10 * 25) % 2000) - 40});
	const xs = Array.from({length: 150}, (_, i) => rainDrop(i, 0, layoutOf('16x9')).x);
	assert.ok(Math.max(...xs) > 1850);
});
