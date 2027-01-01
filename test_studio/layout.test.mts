import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {colorMatrix, fadeFlash, fadeLight, flashAt, lightOf} from '../src/lib/light.ts';
import {captionParts} from '../src/lib/readAlong.ts';
import {drift, layoutOf, lineCamera, onScreen, rainDrop} from '../src/lib/layout.ts';
import {framePlace, groundOf, HOP, hopAt, idleMotion, flippedAt, mirrorX, heldAt, moveAt, nodAt, posePlace, poseShown, shadowLine, shadowOf, type PoseRig, TOSS, partAngle, partStyle, swingAt} from '../src/lib/poseRig.ts';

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

// a sits left, b in the middle, c right
const cast = {a: {cx: 200}, b: {cx: 500}, c: {cx: 900}};
const said = (speaker: string, from: number, on?: string[]) => ({speaker, from, to: from + 10, on});

test('a listener turns to a speaker on the other side, and never the front or before anyone speaks', () => {
	const talk = [said('a', 10)];
	assert.equal(flippedAt(talk, 15, 'b', cast, 'right'), true);
	assert.equal(flippedAt(talk, 15, 'b', cast, 'left'), false);
	assert.equal(flippedAt(talk, 15, 'b', cast, undefined), false);
	assert.equal(flippedAt(talk, 9, 'b', cast, 'right'), false);
});

test('no flicker: the direction holds through pauses and while speakers stay on one side', () => {
	const talk = [said('a', 10), said('a', 40), said('c', 70)];
	for (const f of [10, 25, 40, 55, 69]) assert.equal(flippedAt(talk, f, 'b', cast, 'right'), true, `frame ${f}`);
	for (const f of [70, 200]) assert.equal(flippedAt(talk, f, 'b', cast, 'right'), false, `frame ${f}`);
});

test('a listener or a speaker that is off screen changes nothing', () => {
	assert.equal(flippedAt([said('a', 10, ['a', 'c'])], 15, 'b', cast, 'right'), false);
	assert.equal(flippedAt([said('a', 10, ['b', 'c'])], 15, 'b', cast, 'right'), false);
});

test('a speaker faces the character who spoke just before, else the nearest on screen', () => {
	// no one before: c is nearer to b than a is (300 against 400)
	assert.equal(flippedAt([said('b', 10)], 15, 'b', cast, 'left'), false);
	assert.equal(flippedAt([said('b', 10)], 15, 'b', {...cast, c: {cx: 700}}, 'left'), true);
	// a spoke before, so b looks left to a although c is nearer
	const reply = [said('a', 10), said('b', 40)];
	assert.equal(flippedAt(reply, 45, 'b', {...cast, c: {cx: 600}}, 'left'), false);
	assert.equal(flippedAt(reply, 45, 'b', {...cast, c: {cx: 600}}, 'right'), true);
	// b's own second line still answers a
	assert.equal(flippedAt([...reply, said('b', 70)], 75, 'b', {...cast, c: {cx: 600}}, 'right'), true);
	// a has left the screen: the nearest one there
	assert.equal(flippedAt([said('a', 10), said('b', 40, ['b', 'c'])], 45, 'b', cast, 'left'), true);
});

test('a flip keeps the painted body where it is, with the shadow under the mirrored feet', () => {
	const p = {file: 'a.png', w: 400, h: 600, face: [150, 100, 1], foot: [100, 200], span: [40, 360]} as const;
	const rig = (name: string, extra = {}) => ({default_pose: name, poses: {[name]: p}, ...extra}) as unknown as PoseRig;
	for (const name of ['standing', 'flying']) {
		const pl = posePlace(rig(name), name, 500, 1500, 400);
		const axis = mirrorX(rig(name), pl);
		assert.equal(axis, pl.left + 200 * pl.k); // the middle of the paint, so both edges land on each other
		const plain = shadowOf(rig(name), pl, 1500)!;
		assert.equal(shadowOf(rig(name), pl, 1500, axis)!.cx, 2 * axis - plain.cx);
	}
	// a perched character turns on its feet, so they stay on the branch
	const sat = rig('perched', {perch: {}});
	const pl = posePlace(sat, 'perched', 500, 1500, 400);
	assert.equal(mirrorX(sat, pl), pl.left + 150 * pl.k);
});

// at 30 fps: a line of frames 30-90 is nodded at from 69 (0.7 s before its end) for 18 frames
const art = (faces?: 'left' | 'right', more = {}) => ({file: 'a.png', w: 400, h: 600, face: [200, 100, 1], faces, ...more});
const member = (cx: number, faces?: 'left' | 'right', more = {}) => ({cx, idle_default: true,
	rig: {kind: 'poses', default_pose: 'standing', poses: {standing: art(faces, more), sad: art(faces)}} as unknown as PoseRig});
const two = {a: member(200), b: member(700, 'right')};
const line = (speaker: string, from: number, to: number, more = {}) => ({speaker, from, to, ...more});

test('a listener nods once, near the end of the line, down and up and toward the speaker', () => {
	const talk = [line('a', 30, 90)];
	assert.equal(nodAt(talk, 68, 'b', two, 30), null);
	assert.equal(nodAt(talk, 87, 'b', two, 30), null);
	const mid = nodAt(talk, 78, 'b', two, 30)!;
	assert.ok(mid.dy > 10 && mid.dy <= 14);
	assert.ok(mid.deg < -1.5 && mid.deg >= -2.5); // the speaker is on the left
	assert.ok(nodAt(talk, 70, 'b', two, 30)!.dy < 1); // eased in
	assert.ok(nodAt([line('b', 30, 90)], 81, 'a', two, 30)!.deg > 0); // a front listener nods too
	assert.equal(nodAt(talk, 81, 'a', two, 30), null); // never the speaker
});

test('no nod for a short line, a still shot, a sad or flapping listener, or someone off screen', () => {
	const talk = [line('a', 30, 90)];
	assert.equal(nodAt([line('a', 55, 90)], 81, 'b', two, 30), null); // 35 frames is under 1.2 s
	assert.equal(nodAt([line('a', 30, 90, {listen: 'still'})], 81, 'b', two, 30), null);
	assert.equal(nodAt(talk, 81, 'b', {...two, b: member(700, 'right', {flap: ['x', 'y']})}, 30), null);
	const sad = [{speaker: 'b', from: 0, to: 20, pose: 'sad'}, ...talk];
	assert.equal(nodAt(sad, 81, 'b', {...two, b: {...two.b, idle_default: false}}, 30), null);
	assert.equal(nodAt([line('a', 30, 90, {on: ['a']})], 81, 'b', two, 30), null);
	assert.equal(nodAt([line('a', 30, 90, {on: ['b']})], 81, 'b', two, 30), null);
});

test('no nod within 0.3 s of a turn', () => {
	// c speaks from the other side right after a, so b turns at 92: 5 frames after the nod would end
	const three = {...two, c: member(900)};
	assert.equal(nodAt([line('a', 30, 90), line('c', 92, 130)], 81, 'b', three, 30), null);
	assert.ok(nodAt([line('a', 30, 90), line('c', 120, 160)], 81, 'b', three, 30));
});

// the 9x16 box: 752 px for text at 92 px; a line of frames 30-120
const BOX = {width: 752, size: 92};
const said30 = (text: string, more = {}) => ({text, caption: '', from: 30, to: 120, ...more});
const flat = (parts: ReturnType<typeof captionParts>) => parts.flatMap((p) => p.words.map((w) => w.text));

test('captions are the whole spoken text, in parts of a few words that fit two lines', () => {
	for (const text of ['Look! I found a red ball!', "Thank you, Pip! Next, it is Tito's turn.",
		"Yum, snack time! But first, let's go inside and wash our hands.", 'Remember everywhere together wonderful butterflies underneath mushrooms.']) {
		const parts = captionParts(said30(text), 30, BOX);
		assert.equal(flat(parts).join(' '), text);
		for (const p of parts) {
			assert.ok(p.words.length <= 5);
			assert.ok(p.words.length === 1 || p.words.map((w) => w.text).join(' ').length <= 30, p.words.map((w) => w.text).join(' '));
		}
	}
	const sizes = captionParts(said30('We look softly, and we do not touch.'), 30, BOX).map((p) => p.words.length);
	assert.ok(sizes.every((n) => n >= 3 && n <= 5), String(sizes));
});

test('each part and word starts when the voice says it, skipping punctuation marks', () => {
	const text = 'Hmm. I wanted to play by myself.';
	const at = [0, 0.4, 0.5, 0.6, 1.0, 1.2, 1.5, 1.8, 2.4];
	const phones = ['hm', '.', 'I', 'wˈɑntᵻd', 'tə', 'plˈA', 'bI', 'mIsˈɛlf', '.'].map((p, i) => [at[i], at[i] + 0.1, p] as const);
	const parts = captionParts(said30(text, {phones}), 30, BOX);
	assert.deepEqual(parts.flatMap((p) => p.words.map((w) => w.from)), [30, 45, 48, 60, 66, 75, 84]);
	assert.equal(parts[0].from, 30);
	assert.equal(parts.at(-1)!.to, 120);
	for (let i = 1; i < parts.length; i++) {
		assert.equal(parts[i].from, parts[i].words[0].from);
		assert.equal(parts[i - 1].to, parts[i].from);
	}
});

test('without word times, or with times that do not match, the words share the line evenly', () => {
	for (const phones of [undefined, [[0, 1, 'wˈʌn']] as const]) {
		const parts = captionParts(said30('one two three four five six', {phones}), 30, BOX);
		assert.deepEqual(parts.flatMap((p) => p.words.map((w) => w.from)), [30, 45, 60, 75, 90, 105]);
	}
});

test('the caption field only marks the key words, punctuation and case aside', () => {
	const keys = (text: string, caption: string) => captionParts(said30(text, {caption}), 30, BOX)
		.flatMap((p) => p.words).filter((w) => w.key).map((w) => w.text);
	assert.deepEqual(keys("Next, it is Tito's turn.", "*Tito's* turn next"), ["Tito's"]);
	assert.deepEqual(keys('Look! A red ball! Share it.', 'A *red ball*'), ['red', 'ball!']);
	assert.deepEqual(keys('When we share, we have fun.', '*Share* with friends'), ['share,']);
	assert.deepEqual(keys('Plants drink.', ''), []);
});

// at 30 fps: a wind-up of 5 frames before a change, a settle of 8 frames from it
const mover = (cx: number, faces?: 'left' | 'right') => ({cx, idle_default: true, rig: {kind: 'poses', default_pose: 'standing', poses: {
	standing: art(faces), sad: art(faces), jump: art(faces, {lift: 0.05}), flying: art(faces, {flap: ['flying']}),
}} as unknown as PoseRig});
const one = {a: mover(500)};
const moves = (lines: ReturnType<typeof line>[], from: number, to: number, cast: Parameters<typeof moveAt>[3] = one, who = 'a') =>
	Array.from({length: to - from}, (_, i) => moveAt(lines, from + i, who, cast, 30));

test('a pose change is wound up with a small dip and settles with a small overshoot, at most 3 percent', () => {
	const talk = [line('a', 30, 90, {pose: 'sad'})];
	assert.equal(moveAt(talk, 24, 'a', one, 30), null);
	const before = moves(talk, 25, 30) as number[];
	assert.ok(before.every((s) => s < 1 && s >= 0.97), String(before));
	const after = moves(talk, 30, 38) as number[];
	assert.ok(after[1] > 1.01 && after.some((s) => s < 1), String(after)); // overshoot, then back
	assert.ok(after.every((s) => Math.abs(s - 1) <= 0.03) && Math.abs(after[7] - 1) < 0.01, String(after));
	assert.equal(moveAt(talk, 38, 'a', one, 30), null);
	// the change back when the line ends moves too
	assert.ok(moveAt(talk, 87, 'a', one, 30)! < 1 && moveAt(talk, 91, 'a', one, 30)! > 1);
	assert.deepEqual(moves([line('a', 30, 90)], 0, 110).filter((s) => s !== null), []); // no change, no move
});

test('a hop is wound up before the takeoff and settles down into the landing', () => {
	const talk = [line('a', 30, 90, {pose: 'jump'})];
	assert.ok(moveAt(talk, 28, 'a', one, 30)! < 1);
	assert.deepEqual(moves(talk, 30, 54).filter((s) => s !== null), []); // in the air
	const landed = moves(talk, 54, 62) as number[];
	assert.ok(landed[1] < 0.99 && landed.every((s) => Math.abs(s - 1) <= 0.03), String(landed));
});

test('no move for a plain shot, a flapping pose, a nod or a turn', () => {
	assert.deepEqual(moves([line('a', 30, 90, {pose: 'sad', move: 'plain'})], 0, 110).filter((s) => s !== null), []);
	// into a flap pose: nothing on its frames, the still pose before it may wind up
	const flap = [line('a', 30, 90, {pose: 'flying'})];
	assert.deepEqual(moves(flap, 30, 38).filter((s) => s !== null), []);
	assert.ok(moveAt(flap, 28, 'a', one, 30)! < 1);
	// a nods at frames 75-86 of b's line; its own change at 88 gets no wind-up over that
	const pair = {a: mover(200), b: mover(700)};
	const talk = [line('b', 30, 90), line('a', 88, 150, {pose: 'sad'})];
	assert.ok(nodAt(talk, 81, 'a', pair, 30));
	assert.deepEqual(moves(talk, 75, 88, pair).filter((s) => s !== null), []);
	assert.ok(moveAt(talk, 89, 'a', pair, 30)! > 1);
	// a turns to face b as its pose changes
	const turners = {a: mover(200, 'left'), b: mover(700)};
	const turn = [line('b', 0, 20), line('a', 60, 120, {pose: 'sad'})];
	assert.ok(moveAt(turn, 61, 'a', turners, 30)! > 1); // already turned: it moves
	assert.deepEqual(moves([line('b', 60, 70), line('a', 60, 120, {pose: 'sad'})], 55, 68, turners).filter((s) => s !== null), []);
});

test('day has no light setting at all, so nothing on screen changes', () => {
	assert.equal(lightOf('clear', 'day'), null);
	assert.equal(lightOf(undefined, undefined), null);
	assert.equal(colorMatrix(null, 0), null);
	assert.equal(fadeLight(null, null, 0.5), null);
});

test('night is darker and soft blue but readable; cloudy is a soft grey', () => {
	const [r, g, bl] = lightOf('clear', 'night')!;
	assert.ok(r < g && g < bl && bl < 1);
	assert.ok(r > 0.55 && g > 0.6, 'eyes and mouths stay readable');
	const grey = lightOf('cloudy', 'day')!;
	assert.ok(grey.every((v) => v > 0.8 && v < 1) && grey[2] - grey[0] < 0.06, String(grey));
	assert.ok(grey.every((v, i) => v > [r, g, bl][i]));
	assert.deepEqual(lightOf('cloudy', 'night'), [r * grey[0], g * grey[1], bl * grey[2]]);
});

test('the light fades in with the background, and follows it back to day', () => {
	const night = lightOf('clear', 'night')!;
	assert.deepEqual(fadeLight(null, night, 0), [1, 1, 1]);
	assert.ok(fadeLight(null, night, 0.5)!.every((v, i) => Math.abs(v - (1 + night[i]) / 2) < 1e-9));
	assert.equal(fadeLight(null, night, 1), night);
	assert.deepEqual(fadeLight(night, null, 0.5), night); // the background keeps the old look until the fade ends
	assert.equal(fadeLight(night, null, 1), null);
});

// what a multiply layer of rgb at opacity a leaves of each channel
const kept = (rgb: number[], a: number) => rgb.map((c) => 1 - a + (a * c) / 255);
const close = (x: readonly number[], y: readonly number[]) => x.every((v, i) => Math.abs(v - y[i]) < 1e-9);

test('rain and storm give the background layer\'s own light; day, night and cloudy are as before', () => {
	assert.ok(close(lightOf('rain', 'day')!, kept([95, 115, 150], 0.38)));
	assert.ok(close(lightOf('storm', 'day')!, kept([70, 80, 125], 0.5)));
	assert.equal(lightOf('clear', 'day'), null);
	assert.ok(close(lightOf('clear', 'night')!, kept([70, 90, 160], 0.85 * 0.65)));
	assert.ok(close(lightOf('cloudy', 'day')!, kept([120, 135, 160], 0.3)));
	const night = lightOf('clear', 'night')!;
	assert.ok(close(lightOf('cloudy', 'night')!, lightOf('cloudy', 'day')!.map((v, i) => v * night[i])));
	// eyes and mouths stay readable even in a storm at night
	for (const w of ['rain', 'storm']) assert.ok(lightOf(w, 'night')!.every((v, i) => v >= 0.5 && v < night[i]), w);
});

test('the storm flash is the background\'s: every 4 seconds, frames 29 to 51, soft, and only in a storm', () => {
	for (let f = 0; f < 240; f++) {
		const lit = f % 120 > 28 && f % 120 < 52;
		assert.equal(flashAt('storm', f) > 0, lit, String(f));
		assert.equal(flashAt('rain', f), 0);
		assert.equal(flashAt(undefined, f), 0);
	}
	assert.equal(flashAt('storm', 160), 0.28);
	assert.equal(fadeFlash(0, 0.28, 0.5), 0.14); // fades in with the weather
	assert.equal(fadeFlash(0.28, 0, 0.5), 0.28);
	assert.equal(fadeFlash(0.28, 0, 1), 0);
});

test('the colour matrix multiplies by the light, then lifts toward the flash colour', () => {
	const light = lightOf('storm', 'day')!;
	const plain = colorMatrix(light, 0)!.split(/\s+/).map(Number);
	assert.deepEqual([plain[0], plain[6], plain[12], plain[4], plain[9], plain[14]], [...light, 0, 0, 0]);
	const lit = colorMatrix(light, 0.28)!.split(/\s+/).map(Number);
	assert.ok(close([lit[0], lit[6], lit[12]], light.map((v) => v * 0.72)));
	assert.ok(close([lit[4], lit[9], lit[14]], [255, 248, 225].map((c) => (0.28 * c) / 255)));
	assert.equal(lit[18], 1); // transparency is left alone
});

test('a held object is held only while its holding pose is on screen', () => {
	const rig = {kind: 'poses', default_pose: 'standing', poses: {standing: {}, holding: {holds: 'red ball'}}};
	const said = [{speaker: 'a', from: 10, to: 20, pose: 'holding'}, {speaker: 'b', from: 30, to: 40}];
	const at = (f: number, idle_default: boolean) => heldAt(said, f, {a: {rig, idle_default}, b: {rig: {}}}, ['a', 'b']);
	assert.deepEqual(at(15, true), ['red ball']);
	assert.deepEqual(at(25, true), []); // the pause: back to the default pose, so the prop is drawn again
	assert.deepEqual(at(35, true), []);
	assert.deepEqual(at(35, false), ['red ball']); // keeps the pose while listening
	assert.deepEqual(at(5, false), []);
});

test('a listener pose holds from the first frame, through the pause, until a line without one', () => {
	const rig = {kind: 'poses', default_pose: 'standing', poses: {standing: {}, holding: {holds: 'red ball'}}};
	const said = [{speaker: 'b', from: 4, to: 20, rest: {a: 'holding'}}, {speaker: 'a', from: 30, to: 40, pose: 'waving'}];
	const at = (f: number) => heldAt(said, f, {a: {rig, idle_default: true}}, ['a']);
	assert.deepEqual([at(0), at(10), at(25), at(30), at(45)], [['red ball'], ['red ball'], ['red ball'], [], []]);
});

test('a catcher takes the holding pose only when the thrown prop lands', () => {
	const rig = {kind: 'poses', default_pose: 'flying', poses: {flying: {}, holding: {holds: 'ball'}}};
	const said = [{speaker: 'b', from: 100, to: 130, rest: {a: 'holding'}, props: [{objects: ['ball'], from: {cx: 0, bottom: 0}}]}];
	const at = (f: number) => heldAt(said, f, {a: {rig, idle_default: true}}, ['a']);
	assert.deepEqual([at(100), at(99 + TOSS), at(100 + TOSS), at(140)], [[], [], ['ball'], ['ball']]);
	const reaching = {...rig, poses: {...rig.poses, holding: {holds: 'ball', catch: 'reach'}, reach: {}}};
	const shown = (f: number) => poseShown(said, 'a', f, reaching as unknown as PoseRig, true).pose;
	assert.deepEqual([shown(110), shown(100 + TOSS)], ['reach', 'holding']);
	// a catcher who is also the speaker waits for the prop too
	const talking = [{...said[0], speaker: 'a', pose: 'holding'}];
	const at2 = (f: number) => poseShown(talking, 'a', f, reaching as unknown as PoseRig, true).pose;
	assert.deepEqual([at2(110), at2(100 + TOSS)], ['reach', 'holding']);
});

const arm = {file: 'arm.png', at: [49, 323], w: 119, h: 198, pivot: [89, 24], swing: [0, 20], when: 'speaking'} as const;

test('a cutout part rests outside its line and swings inside it', () => {
	assert.deepEqual([swingAt(-1, 90), swingAt(90, 90), swingAt(0, 90)], [0, 0, 0]);
	assert.ok(swingAt(89, 90) < 1e-9, 'ends the line at rest');
	const angles = Array.from({length: 200}, (_, f) => partAngle(arm, swingAt(f, 200)));
	assert.ok(angles.every((a) => a >= 0 && a <= 20) && Math.max(...angles) > 19.5);
	assert.ok(angles.every((a, f) => !f || Math.abs(a - angles[f - 1]) < 1.5), 'moves smoothly');
	assert.equal(partAngle(arm, 5), 20);
	assert.equal(partStyle(arm, 2, 0).transform, undefined);
	assert.deepEqual([partStyle(arm, 2, 1).left, partStyle(arm, 2, 1).transformOrigin, partStyle(arm, 2, 1).transform], [98, '178px 48px', 'rotate(20deg)']);
});

test('parts are drawn inside the box a flip mirrors, and a pose without parts draws none', () => {
	const puppet = readFileSync(new URL('../src/components/PosePuppet.tsx', import.meta.url), 'utf8');
	const [flipped, parts, mouth] = ['scaleX(', 'pl.pose.parts?.map', 'patch(talk.files[mouth]'].map((s) => puppet.indexOf(s));
	assert.ok(flipped > 0 && flipped < parts && parts < mouth);
});
