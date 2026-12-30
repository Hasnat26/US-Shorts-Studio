import assert from 'node:assert/strict';
import {test} from 'node:test';
import {drift, layoutOf, lineCamera, onScreen, rainDrop} from '../src/lib/layout.ts';
import {framePlace, groundOf, HOP, hopAt, idleMotion, mirrorX, posePlace, turnsToSpeaker, shadowLine, shadowOf, type PoseRig} from '../src/lib/poseRig.ts';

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

const pose = {file: 'p.png', w: 100, h: 200, face: [50, 60, 1] as const, feet: 180, foot: [30, 70] as const};
const rigOf = (default_pose: string, more = {}) => ({kind: 'poses', default_pose, poses: {[default_pose]: pose}, ...more}) as unknown as PoseRig;
const standing = rigOf('standing');
const flyer = rigOf('flying');
const soles = (pl: {top: number; k: number}) => pl.top + pose.feet * pl.k;

test('the soles, not the image edge, sit on the anchor line', () => {
	assert.equal(soles(posePlace(standing, 'standing', 500, 900, 50)), 900);
	const hop = {...standing, poses: {standing: {...pose, lift: 0.1}}} as PoseRig;
	assert.equal(soles(posePlace(hop, 'standing', 500, 900, 50)), 900 - 0.1 * 200 * 0.5);
});

test('a standing character casts a shadow as wide as its feet, smaller while it hops', () => {
	const down = shadowOf(standing, posePlace(standing, 'standing', 500, 900, 100), 900)!;
	assert.equal(down.cx, 500);
	assert.equal(down.cy, 900);
	assert.equal(down.w, 40 * 1.25);
	assert.ok(down.h < down.w / 3);
	const up = shadowOf(standing, posePlace(standing, 'standing', 500, 830, 100), 900)!;
	assert.ok(up.w < down.w && up.opacity < down.opacity);
	assert.equal(up.cy, 900);
});

test('a flyer casts a lighter, smaller shadow that shrinks as it rises; a perched one casts none', () => {
	const stand = shadowOf(standing, posePlace(standing, 'standing', 500, 900, 100), 900)!;
	const low = shadowOf(flyer, posePlace(flyer, 'flying', 500, 800, 100), 900)!;
	const high = shadowOf(flyer, posePlace(flyer, 'flying', 500, 500, 100), 900)!;
	assert.ok(low.opacity < stand.opacity && low.w < stand.w);
	assert.ok(low.opacity > 0.5 && low.w > stand.w * 0.8); // still easy to see
	assert.ok(high.w < low.w && high.opacity < low.opacity);
	assert.equal(high.cy, 900);
	assert.equal(shadowOf(rigOf('perched', {perch: {}}), posePlace(standing, 'standing', 500, 900, 100), 900), null);
});

test('the ground is where the standing characters are, else the camera pivot line', () => {
	const cast = [{rig: flyer, bottom: 940}, {rig: standing, bottom: 1420}, {rig: standing, bottom: 1425}];
	assert.equal(groundOf(cast, 1440), 1425);
	assert.equal(groundOf([cast[0]], 1440), 1440);
});

test('only a flyer bobs; a standing character breathes from its soles', () => {
	assert.deepEqual(idleMotion(flyer, 2), {dy: 2, stretch: 1});
	assert.deepEqual(idleMotion(standing, 2), {dy: 0, stretch: 1.006});
	assert.deepEqual(idleMotion(rigOf('perched', {perch: {}}), 2), {dy: 0, stretch: 1});
});

test('a lifted pose hops once and then stands on the line', () => {
	assert.equal(hopAt(0), 0);
	assert.equal(hopAt(HOP / 2), 1);
	assert.equal(hopAt(HOP), 0);
	assert.equal(hopAt(300), 0);
	assert.equal(hopAt(-1), 0);
	const jump = {...standing, poses: {standing: {...pose, lift: 0.1}}} as PoseRig;
	assert.equal(soles(posePlace(jump, 'standing', 500, 900, 50, hopAt(300))), 900);
	assert.equal(soles(posePlace(jump, 'standing', 500, 900, 50, hopAt(HOP / 2))), 890);
});

test('a standing character casts its shadow on its own line, a flyer on the scene ground', () => {
	assert.equal(shadowLine(standing, 1300, 1560), 1300);
	assert.equal(shadowLine(flyer, 940, 1560), 1560);
});

test('a perched character is placed by the image edge in every pose, so it stays put on its branch', () => {
	const owl = {...rigOf('perched', {perch: {}}), poses: {perched: pose, waving: {...pose, feet: 190}}} as PoseRig;
	for (const name of ['perched', 'waving']) assert.equal(posePlace(owl, name, 500, 900, 50).top, 900 - 200 * 0.5);
});

test('a flap frame still lands its face on the pose once the pose stands on its soles', () => {
	const bird = {...flyer, poses: {flying: pose, up: {...pose, h: 260, feet: 250, face: [50, 120, 1]}}} as unknown as PoseRig;
	const still = posePlace(bird, 'flying', 500, 900, 100);
	const up = framePlace(bird, 'flying', 'up', 500, 900, 100);
	assert.equal(up.top + 120 * up.k, still.top + 60 * still.k);
});

test('the pop stretches about the same row that is anchored, on a branch too', () => {
	const owl = rigOf('perched', {perch: {}});
	const sat = posePlace(owl, 'perched', 500, 900, 50);
	assert.equal(sat.top + sat.soles, 900);
	const stood = posePlace(standing, 'standing', 500, 900, 50);
	assert.equal(stood.top + stood.soles, 900);
	assert.equal(sat.soles, 200 * sat.k);
});

test('a prop on the ground gets a contact shadow on its line; floating and sky props get none', async () => {
	const {propShadow} = await import('../src/lib/layout.ts');
	const at = {cx: 700, bottom: 1400, width: 160};
	const s = propShadow({}, at, 1400);
	assert.ok(s && s.cx === 700 && s.cy === 1400 && s.opacity > 0.8 && s.w > 100);
	assert.equal(propShadow({float: true}, at, 1400), null);
	assert.equal(propShadow({shadow: false}, at, 1400), null);
	const high = propShadow({}, {...at, bottom: 1000}, 1400);
	assert.ok(high && high.cy === 1400 && high.w < s.w && high.opacity < s.opacity, 'in the air: smaller and fainter, still on the ground');
});

test('a listener turns only when the speaker is on the other side of where the pose faces', () => {
	const talk = [{speaker: 'b', from: 10, to: 20}];
	const cast = {a: {cx: 300}, b: {cx: 700}};
	const turn = (faces: 'left' | 'right' | undefined, f = 15, on = ['a', 'b'], who = 'a', c = cast) =>
		turnsToSpeaker(talk, f, who, on, c, faces);
	assert.equal(turn('left'), true);
	assert.equal(turn('right'), false); // already looking at the speaker
	assert.equal(turn(undefined), false); // front
	assert.equal(turn('left', 9), false); // nobody speaking yet
	assert.equal(turn('left', 20), false); // the line is over
	assert.equal(turn('left', 15, ['b']), false); // listener off screen
	assert.equal(turn('left', 15, ['a']), false); // speaker off screen
	assert.equal(turn('left', 15, ['a', 'b'], 'b'), false); // never the speaker
	assert.equal(turn('right', 15, ['a', 'b'], 'a', {a: {cx: 900}, b: {cx: 700}}), true);
	assert.equal(turn('left', 15, ['a', 'b'], 'a', {a: {cx: 700}, b: {cx: 700}}), false);
});

test('a flip mirrors about the point the shadow is under', () => {
	const p = {file: 'a.png', w: 400, h: 600, face: [150, 100, 1], foot: [100, 200]} as const;
	const rig = (name: string) => ({default_pose: name, poses: {[name]: p}}) as unknown as PoseRig;
	for (const name of ['standing', 'flying']) {
		const pl = posePlace(rig(name), name, 500, 1500, 400);
		assert.equal(pl.left + mirrorX(rig(name), pl), shadowOf(rig(name), pl, 1500)!.cx);
	}
});
