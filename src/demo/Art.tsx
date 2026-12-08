import React from 'react';
import {Blob, Cloud, Flower, Paper, Wash, WcDefs} from '../components/watercolor';
import type {Rig} from '../components/Puppet';

/**
 * Placeholder characters and props for the demo, painted in code with the watercolour kit.
 * Each is a Still rendered once to PNG (see `npm run art`); swap in your own painted cut-outs and rigs.
 */
export const WORLD_H = 2200;

type Placeholder = {readonly body: string; readonly belly: string; readonly eyes: readonly [number, number][]; readonly mouth: readonly [number, number]};
const ART: Record<'blob' | 'bean', Placeholder> = {
	blob: {body: '#F4A259', belly: '#FBD5A5', eyes: [[150, 270], [250, 270]], mouth: [200, 335]},
	bean: {body: '#5FB3A6', belly: '#B9E3D6', eyes: [[160, 210], [240, 210]], mouth: [200, 280]},
};
const EYE_R = 26;

/** Face rigs for the placeholder PNGs (400 x 520). */
export const RIGS: Record<'blob' | 'bean', Rig> = {
	blob: {file: 'demo/blob.png', w: 400, h: 520, eyes: ART.blob.eyes.map(([x, y]) => [x, y, EYE_R + 2, EYE_R + 2] as const), lid: ART.blob.body, mouth: [...ART.blob.mouth, 46, 30]},
	bean: {file: 'demo/bean.png', w: 400, h: 520, eyes: ART.bean.eyes.map(([x, y]) => [x, y, EYE_R + 2, EYE_R + 2] as const), lid: ART.bean.body, mouth: [...ART.bean.mouth, 40, 26]},
};

export const PlaceholderArt: React.FC<{readonly id: 'blob' | 'bean'}> = ({id}) => {
	const a = ART[id];
	return (
		<svg viewBox="0 0 400 520" width={400} height={520}>
			<WcDefs seed={id === 'blob' ? 11 : 23} />
			{id === 'blob' ? (
				<>
					<Blob cx={125} cy={150} r={38} ry={70} fill={a.body} rotate={-12} opacity={1} />
					<Blob cx={275} cy={150} r={38} ry={70} fill={a.body} rotate={12} opacity={1} />
					<Blob cx={200} cy={330} r={170} ry={178} fill={a.body} opacity={1} />
					<Blob cx={200} cy={400} r={100} ry={100} fill={a.belly} opacity={0.9} />
				</>
			) : (
				<>
					<Blob cx={200} cy={52} r={30} ry={46} fill="#8CC084" rotate={25} opacity={1} />
					<Wash d="M200 70 Q330 70 330 230 L330 420 Q330 508 200 508 Q70 508 70 420 L70 230 Q70 70 200 70 Z" fill={a.body} />
					<Blob cx={200} cy={390} r={92} ry={100} fill={a.belly} opacity={0.9} />
				</>
			)}
			{/* feet */}
			<Blob cx={140} cy={500} r={44} ry={18} fill={a.body} opacity={1} />
			<Blob cx={260} cy={500} r={44} ry={18} fill={a.body} opacity={1} />
			{/* face: plain shapes, so the rig coordinates are exact */}
			{a.eyes.map(([x, y], i) => (
				<g key={i}>
					<circle cx={x} cy={y} r={EYE_R} fill="#FFFFFF" />
					<circle cx={x + 3} cy={y + 4} r={13} fill="#3A2E39" />
					<circle cx={x + 8} cy={y - 2} r={4} fill="#FFFFFF" />
				</g>
			))}
			<ellipse cx={a.eyes[0][0] - 25} cy={a.eyes[0][1] + 50} rx={22} ry={12} fill="#F08C9C" opacity={0.55} />
			<ellipse cx={a.eyes[1][0] + 25} cy={a.eyes[1][1] + 50} rx={22} ry={12} fill="#F08C9C" opacity={0.55} />
			<path d={`M${a.mouth[0] - 16} ${a.mouth[1] - 6} Q${a.mouth[0]} ${a.mouth[1] + 8} ${a.mouth[0] + 16} ${a.mouth[1] - 6}`} stroke="#3A2E39" strokeWidth={5} fill="none" strokeLinecap="round" />
		</svg>
	);
};

/** A painted star prop, 200 x 200. */
export const StarArt: React.FC = () => {
	const pts = Array.from({length: 10}, (_, i) => {
		const a = (i * Math.PI) / 5 - Math.PI / 2;
		const r = i % 2 ? 40 : 88;
		return `${100 + Math.cos(a) * r} ${108 + Math.sin(a) * r}`;
	}).join(' L');
	return (
		<svg viewBox="0 0 200 200" width={200} height={200}>
			<WcDefs seed={5} />
			<Wash d={`M${pts} Z`} fill="#F9C74F" />
			<ellipse cx={80} cy={88} rx={14} ry={9} fill="#FFFFFF" opacity={0.6} transform="rotate(-30 80 88)" filter="url(#wc)" />
		</svg>
	);
};

/** The demo meadow, 1080 x 2200 (taller than the frame, so the camera can sit low and keep action in the safe zone). */
export const DemoBackground: React.FC = () => (
	<svg viewBox={`0 0 1080 ${WORLD_H}`} width={1080} height={WORLD_H}>
		<WcDefs seed={3} />
		<defs>
			<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
				<stop offset="0" stopColor="#BFE3F2" />
				<stop offset="1" stopColor="#F3F0DC" />
			</linearGradient>
		</defs>
		<rect width="1080" height={WORLD_H} fill="#F7F1E1" />
		<Wash d="M-40 -40 H1120 V1250 H-40 Z" fill="url(#sky)" opacity={0.95} />
		<circle cx={860} cy={420} r={130} fill="#FCE2A4" opacity={0.8} filter="url(#soft)" />
		<Cloud x={250} y={360} s={1.1} />
		<Cloud x={760} y={700} s={0.8} />
		<Wash d="M-60 1150 Q260 980 560 1100 T1140 1060 V1500 H-60 Z" fill="#A8CF8E" opacity={0.85} />
		<Wash d="M-60 1300 Q400 1230 760 1290 T1140 1270 V2300 H-60 Z" fill="#8CC084" />
		<Wash d="M-60 1560 Q420 1510 760 1560 T1140 1540 V2300 H-60 Z" fill="#7BB374" opacity={0.85} />
		{[[110, 1420, '#F28FAD'], [880, 1380, '#FFFFFF'], [200, 1640, '#F9C74F'], [700, 1700, '#F28FAD'], [960, 1600, '#F9C74F'], [420, 1880, '#FFFFFF'], [820, 1980, '#F28FAD'], [130, 2050, '#FFFFFF']].map(([x, y, c], i) => (
			<Flower key={i} x={x as number} y={y as number} color={c as string} size={1.3} />
		))}
		<Blob cx={980} cy={1250} r={120} ry={90} fill="#6FA86A" opacity={0.8} />
		<Paper h={WORLD_H} />
	</svg>
);
