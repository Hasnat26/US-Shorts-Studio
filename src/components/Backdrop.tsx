import React from 'react';
import {AbsoluteFill, Img, staticFile} from 'remotion';
import {TOSS} from '../lib/poseRig';
import {drift, layoutOf, propShadow, rainDrop, type Layout} from '../lib/layout';
import {colorMatrix, css, fadeFlash, fadeLight, FLASH_RGB, flashAt, lightOf, NIGHT, TINTS} from '../lib/light';
import {Lit} from './Lit';
import {Shadow} from './Shadow';

/** A thing the story names, standing or floating in front of the painting. */
export type Prop = {
	readonly src: string; readonly cx: number; readonly bottom: number; readonly width: number; readonly float?: boolean; readonly shadow?: boolean;
	/** "glide-right": comes in from the upper right with its `flying` picture, then lands */
	readonly enter?: string; readonly flying?: string; readonly flyingWidth?: number;
	/** its library names; not drawn while someone holds one of them */
	readonly objects?: readonly string[];
	/** handed over: it travels from here to its place when its scene starts */
	readonly from?: {readonly cx: number; readonly bottom: number};
	/** sideways swing of that path in pixels, negative is left */
	readonly bend?: number;
};

const GLIDE = 45; // frames in the air (1.5 s)
const HOP = 12;

/** Where a prop is `local` frames into its scene. A glide slows as it lands, then gives a tiny hop. */
const propAt = (p: Prop, local: number, frame: number, L: Layout) => {
	const from = L.width + 200; // just past the right edge
	const bob = p.float ? 14 * Math.sin((2 * Math.PI * frame) / 60) : 0;
	const rest = {src: p.src, cx: p.cx, bottom: p.bottom - bob, width: p.width, tilt: 0};
	if (p.from && local < TOSS) {
		const t = Math.max(0, local) / TOSS;
		const e = t * t * (3 - 2 * t);
		// bend swings the path to one side, out early and back late, to go around a face
		const s = Math.sin(Math.PI * t);
		return {...rest, cx: p.from.cx + (p.cx - p.from.cx) * e + (p.bend ?? 0) * (1 - (1 - s) ** 2.5),
			bottom: p.from.bottom + (p.bottom - p.from.bottom) * e - 60 * s};
	}
	if (p.enter !== 'glide-right' || !p.flying) return rest;
	if (local >= GLIDE) {
		const hop = local < GLIDE + HOP ? 18 * Math.sin((Math.PI * (local - GLIDE)) / HOP) : 0;
		return {...rest, bottom: rest.bottom - hop};
	}
	const t = Math.max(0, local) / GLIDE;
	const across = 1 - (1 - t) * (1 - t);
	const down = (1 - Math.cos(Math.PI * t)) / 2; // later than across, so the path curves
	return {
		src: p.flying,
		cx: from + (p.cx - from) * across,
		bottom: L.glideY + (p.bottom - L.glideY) * down,
		width: p.flyingWidth ?? p.width,
		tilt: -8 * (1 - t),
	};
};

type Look = {readonly weather?: string; readonly time?: string; readonly props?: readonly Prop[]};

/** A place (and its weather and props) the story is in from frame `from` on (a public image path). */
export type Scene = {readonly from: number; readonly bg: string} & Look;

const same = (a: Scene, b: Scene) =>
	a.bg === b.bg && a.weather === b.weather && a.time === b.time && JSON.stringify(a.props) === JSON.stringify(b.props);

/** One scene per change: lines carry `bg`; a line without one keeps the place before it. */
export const scenesOf = (lines: readonly ({readonly from: number; readonly bg?: string} & Look)[], fallback: string): Scene[] => {
	const look = (l: Look | undefined) => ({weather: l?.weather, time: l?.time, props: l?.props});
	const out: Scene[] = [{from: 0, bg: lines[0]?.bg ?? fallback, ...look(lines[0])}];
	for (const l of lines) {
		const last = out[out.length - 1];
		const next: Scene = {from: l.from, bg: l.bg ?? last.bg, ...look(l)};
		if (!same(next, last) && l.from > last.from) out.push(next);
	}
	return out;
};

const Painting: React.FC<{src: string; local: number; index: number; motion: boolean; layout: Layout}> = ({
	src,
	local,
	index,
	motion,
	layout,
}) => {
	const {s, x} = motion ? drift(local, index, layout.width) : {s: 1, x: 0};
	return (
		<AbsoluteFill>
			<Img
				src={staticFile(src)}
				style={{
					width: '100%',
					height: '100%',
					objectFit: 'cover',
					transformOrigin: `50% ${layout.originY}`, // low, so the ground barely moves
					transform: motion ? `translateX(${x}px) scale(${s})` : undefined,
				}}
			/>
		</AbsoluteFill>
	);
};

/**
 * A painting's weather and time, graded in code so no new art is needed. Kept gentle for ages 3 to 6:
 * soft rain, and one slow, faint glow of lightning every 4 seconds, never a hard flash.
 */
const Weather: React.FC<{weather?: string; time?: string; frame: number; layout: Layout}> = ({weather, time, frame, layout}) => {
	const fill = (backgroundColor: string, extra?: React.CSSProperties) => <AbsoluteFill style={{backgroundColor, ...extra}} />;
	const flash = flashAt(weather, frame);
	return (
		<AbsoluteFill>
			{time === 'night' ? fill(`rgb(${NIGHT.rgb.join(',')})`, {mixBlendMode: 'multiply', opacity: NIGHT.a}) : null}
			{weather && TINTS[weather] ? fill(css(TINTS[weather]), {mixBlendMode: 'multiply'}) : null}
			{weather === 'rain' || weather === 'storm' ? (
				<svg width="100%" height="100%" viewBox={`0 0 ${layout.width} ${layout.height}`}>
					{Array.from({length: 150}, (_, i) => {
						const {x, y} = rainDrop(i, frame, layout);
						return <line key={i} x1={x} y1={y} x2={x - 11} y2={y + 46} stroke="#6F8FC4" strokeWidth={4.5} strokeLinecap="round" opacity={0.75} />;
					})}
				</svg>
			) : null}
			{flash ? fill(`rgb(${FLASH_RGB.join(',')})`, {opacity: flash}) : null}
		</AbsoluteFill>
	);
};

/** The scene showing at a frame, the one before it on the same painting, and how far the new weather has faded in. */
const sceneAt = (scenes: readonly Scene[], frame: number) => {
	let i = 0;
	while (i + 1 < scenes.length && frame >= scenes[i + 1].from) i++;
	// the painting's drift restarts only when the painting changes
	let first = i;
	while (first > 0 && scenes[first - 1].bg === scenes[i].bg) first--;
	const scene = scenes[i];
	const before = i > first ? scenes[i - 1] : undefined;
	const fade = before && (before.weather !== scene.weather || before.time !== scene.time) ? Math.min(1, (frame - scene.from) / 20) : 1;
	return {first, scene, before, fade};
};

/** The colour matrix for characters and props at a frame, or null on a clear day (see light.ts). */
export const sceneLight = (scenes: readonly Scene[], frame: number): string | null => {
	const {scene, before, fade} = sceneAt(scenes, frame);
	return colorMatrix(
		fadeLight(before ? lightOf(before.weather, before.time) : null, lightOf(scene.weather, scene.time), fade),
		fadeFlash(flashAt(before?.weather, frame), flashAt(scene.weather, frame), fade),
	);
};

const inFlight = (p: Prop, local: number) => !!p.from && local < TOSS;
const isHeld = (p: Prop, held: readonly string[]) => !!p.objects?.some((o) => held.includes(o));

const PropView: React.FC<{p: Prop; local: number; frame: number; layout: Layout}> = ({p, local, frame, layout}) => {
	const at = propAt(p, local, frame, layout);
	const shade = inFlight(p, local) ? null : propShadow(p, at, p.bottom);
	return (
		<>
			{shade ? <Shadow at={shade} /> : null}
			<Img
				src={staticFile(at.src)}
				style={{
					position: 'absolute',
					left: at.cx - at.width / 2,
					bottom: layout.height - at.bottom,
					width: at.width,
					transform: at.tilt ? `rotate(${at.tilt}deg)` : undefined,
				}}
			/>
		</>
	);
};

/** Props on their way from a paw: drawn in front of the characters, so the hand-over is seen. */
export const Thrown: React.FC<{scenes: readonly Scene[]; frame: number; layout?: Layout}> = ({scenes, frame, layout = layoutOf()}) => {
	const {scene} = sceneAt(scenes, frame);
	return (
		<AbsoluteFill>
			{(scene.props ?? []).filter((p) => inFlight(p, frame - scene.from)).map((p) => (
				<PropView key={p.src} p={p} local={frame - scene.from} frame={frame} layout={layout} />
			))}
		</AbsoluteFill>
	);
};

/**
 * The background of a Story: the current place, cutting to the next as its line starts. (A crossfade
 * showed both paintings at once.) Weather that changes over the same painting fades in. Clean images
 * only: no blur or watercolour filter.
 */
export const Backdrop: React.FC<{scenes: readonly Scene[]; frame: number; motion?: boolean; layout?: Layout; held?: readonly string[]}> = ({scenes, frame, motion = true, layout = layoutOf(), held = []}) => {
	const {first, scene, before, fade} = sceneAt(scenes, frame);
	return (
		<AbsoluteFill>
			<Painting src={scene.bg} local={frame - scenes[first].from} index={first} motion={motion} layout={layout} />
			{fade < 1 && before ? <Weather weather={before.weather} time={before.time} frame={frame} layout={layout} /> : null}
			<AbsoluteFill style={{opacity: fade}}>
				<Weather weather={scene.weather} time={scene.time} frame={frame} layout={layout} />
			</AbsoluteFill>
			<Lit matrix={sceneLight(scenes, frame)} id="prop-light">
			{(scene.props ?? []).filter((p) => !inFlight(p, frame - scene.from) && !isHeld(p, held)).map((p) => (
				<PropView key={p.src} p={p} local={frame - scene.from} frame={frame} layout={layout} />
			))}
			</Lit>
		</AbsoluteFill>
	);
};
