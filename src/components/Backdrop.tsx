import React from 'react';
import {AbsoluteFill, Img, staticFile} from 'remotion';

/** A thing the story names, standing or floating in front of the painting. */
export type Prop = {
	readonly src: string; readonly cx: number; readonly bottom: number; readonly width: number; readonly float?: boolean;
	/** "glide-right": comes in from the upper right with its `flying` picture, then lands */
	readonly enter?: string; readonly flying?: string; readonly flyingWidth?: number;
};

const GLIDE = 45; // frames in the air (1.5 s)
const HOP = 12;

/** Where a prop is `local` frames into its scene. A glide slows as it lands, then gives a tiny hop. */
const propAt = (p: Prop, local: number, frame: number) => {
	const bob = p.float ? 14 * Math.sin((2 * Math.PI * frame) / 60) : 0;
	const rest = {src: p.src, cx: p.cx, bottom: p.bottom - bob, width: p.width, tilt: 0};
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
		cx: 1280 + (p.cx - 1280) * across,
		bottom: 900 + (p.bottom - 900) * down,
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

/**
 * Slow drift on a still painting so it feels alive: a gentle breathing zoom (1.05 to 1.11, 20 s
 * cycle) and a small sideways sway (26 s cycle) that alternates direction per scene. It never stops
 * in a long scene, and the sway stays inside the zoom margin, so no edge of the painting shows.
 * The pivot sits low (where characters stand) so the ground barely moves under their feet.
 */
export const drift = (local: number, index: number) => {
	const t = Math.max(0, local);
	const s = 1.08 + 0.03 * Math.sin((2 * Math.PI * t) / 600);
	const room = (s - 1) * 540 * 0.8;
	const x = (index % 2 === 0 ? 1 : -1) * 0.7 * room * Math.sin((2 * Math.PI * t) / 780);
	return {s, x};
};

const Painting: React.FC<{src: string; local: number; index: number; motion: boolean}> = ({
	src,
	local,
	index,
	motion,
}) => {
	const {s, x} = motion ? drift(local, index) : {s: 1, x: 0};
	return (
		<AbsoluteFill>
			<Img
				src={staticFile(src)}
				style={{
					width: '100%',
					height: '100%',
					objectFit: 'cover',
					transformOrigin: '50% 72%',
					transform: motion ? `translateX(${x}px) scale(${s})` : undefined,
				}}
			/>
		</AbsoluteFill>
	);
};

const TINTS: Record<string, string> = {cloudy: 'rgba(120,135,160,0.30)', rain: 'rgba(95,115,150,0.38)', storm: 'rgba(70,80,125,0.50)'};

/**
 * A painting's weather and time, graded in code so no new art is needed. Kept gentle for ages 3 to 6:
 * soft rain, and one slow, faint glow of lightning every 4 seconds, never a hard flash.
 */
const Weather: React.FC<{weather?: string; time?: string; frame: number}> = ({weather, time, frame}) => {
	const fill = (backgroundColor: string, extra?: React.CSSProperties) => <AbsoluteFill style={{backgroundColor, ...extra}} />;
	const flash = weather === 'storm' ? Math.max(0, 1 - Math.abs((frame % 120) - 40) / 12) * 0.28 : 0;
	return (
		<AbsoluteFill>
			{time === 'night' ? fill('rgb(70,90,160)', {mixBlendMode: 'multiply', opacity: 0.85}) : null}
			{weather && TINTS[weather] ? fill(TINTS[weather], {mixBlendMode: 'multiply'}) : null}
			{weather === 'rain' || weather === 'storm' ? (
				<svg width="100%" height="100%" viewBox="0 0 1080 1920">
					{Array.from({length: 150}, (_, i) => {
						const x = (i * 137) % 1180;
						const y = ((i * 263 + frame * (22 + (i % 5))) % 2000) - 40;
						return <line key={i} x1={x} y1={y} x2={x - 11} y2={y + 46} stroke="#6F8FC4" strokeWidth={4.5} strokeLinecap="round" opacity={0.75} />;
					})}
				</svg>
			) : null}
			{flash ? fill('#FFF8E1', {opacity: flash}) : null}
		</AbsoluteFill>
	);
};

/**
 * The background of a Story: the current place, cutting to the next as its line starts. (A crossfade
 * showed both paintings at once.) Weather that changes over the same painting fades in. Clean images
 * only: no blur or watercolour filter.
 */
export const Backdrop: React.FC<{scenes: readonly Scene[]; frame: number; motion?: boolean}> = ({scenes, frame, motion = true}) => {
	let i = 0;
	while (i + 1 < scenes.length && frame >= scenes[i + 1].from) i++;
	// the painting's drift restarts only when the painting changes
	let first = i;
	while (first > 0 && scenes[first - 1].bg === scenes[i].bg) first--;
	const scene = scenes[i];
	const before = i > first ? scenes[i - 1] : undefined;
	const fade = before && (before.weather !== scene.weather || before.time !== scene.time) ? Math.min(1, (frame - scene.from) / 20) : 1;
	return (
		<AbsoluteFill>
			<Painting src={scene.bg} local={frame - scenes[first].from} index={first} motion={motion} />
			{fade < 1 && before ? <Weather weather={before.weather} time={before.time} frame={frame} /> : null}
			<AbsoluteFill style={{opacity: fade}}>
				<Weather weather={scene.weather} time={scene.time} frame={frame} />
			</AbsoluteFill>
			{(scene.props ?? []).map((p) => {
				const at = propAt(p, frame - scene.from, frame);
				return (
					<Img
						key={p.src}
						src={staticFile(at.src)}
						style={{
							position: 'absolute',
							left: at.cx - at.width / 2,
							bottom: 1920 - at.bottom,
							width: at.width,
							transform: at.tilt ? `rotate(${at.tilt}deg)` : undefined,
						}}
					/>
				);
			})}
		</AbsoluteFill>
	);
};
