import React from 'react';
import {AbsoluteFill, Audio, Img, staticFile, useCurrentFrame} from 'remotion';
import {Captions} from '../components/Caption';
import {Puppet} from '../components/Puppet';
import {SafeZoneOverlay} from '../components/SafeZone';
import {NumberPop, Sparkles} from '../components/Sparkles';
import {bump, cameraAt, pulse, shake, type CameraKey} from '../lib/camera';
import {episode, type Timeline} from '../lib/episode';
import {blinkAt, bob, hop, progress} from '../lib/motion';
import {RIGS, WORLD_H} from './Art';
import timeline from './timeline.json';

const TL = timeline as Timeline;
const EP = episode(TL);
export const DEMO_FRAMES = TL.durationInFrames;

const STAR_W = 95;
const GROUND = 1400; // feet line, inside the safe zone in every shot
// counted left to right; the middle one drops first (the hook)
const STARS = [405, 460, 515].map((x) => ({x, y: GROUND - 10}));
const DROP_ORDER = [1, 0, 2];

/** A star that falls from above, lands with a squash and a bounce. */
const Star: React.FC<{readonly x: number; readonly y: number; readonly t0: number; readonly glow: number}> = ({x, y, t0, glow}) => {
	const f = useCurrentFrame();
	if (f < t0) return null;
	const fall = progress(f, t0, t0 + 12);
	const sy = y - (1 - fall) * 700 + (f > t0 + 12 ? hop(f, t0 + 12, t0 + 24, 1, 30) : 0);
	const sq = pulse(f, t0 + 12, 0.3, 8);
	return (
		<>
			{glow > 0.02 ? (
				<div style={{position: 'absolute', left: x - 90, top: sy - 130, width: 180, height: 180, borderRadius: '50%', background: 'radial-gradient(circle, rgba(255,236,150,0.85) 0%, rgba(255,236,150,0) 70%)', opacity: glow}} />
			) : null}
			<Img
				src={staticFile('demo/star.png')}
				style={{position: 'absolute', left: x - STAR_W / 2, top: sy - STAR_W, width: STAR_W, height: STAR_W, transformOrigin: '50% 100%', transform: `scale(${1 / Math.sqrt(sq)}, ${sq}) rotate(${(1 - fall) * 90}deg)`}}
			/>
		</>
	);
};

export const Demo: React.FC = () => {
	const f = useCurrentFrame();
	const {at, mouthOf, captions} = EP;
	const L = {hook: at('hook'), count: at('count'), end: at('end')};
	const dropAt = [0, L.count.from - 14, L.count.from - 8];
	const drops = STARS.map((_, i) => dropAt[DROP_ORDER.indexOf(i)]);
	const counts = [0, 1, 2].map((i) => L.count.from + 6 + Math.round(((L.count.to - L.count.from - 6) / 3) * i));
	const landed = 12;

	// camera: hook close-up on the first star and both faces, pull back for the count, push in at the end
	// the group (world x 205..705) is centred on screen x ≈ 459, the middle of the safe area: focusX = 455 + 81 / zoom
	const K: CameraKey[] = [
		[0, 1.75, 501, 1240],
		[L.hook.to, 1.75, 501, 1240],
		[L.count.from - 16, 1.55, 507, 1200],
		[L.end.from, 1.55, 507, 1200],
		[L.end.to + 10, 1.7, 503, 1220],
	];
	const cam = cameraAt(f, K, {w: 1080, h: WORLD_H}, {x: shake(f, landed, 10, 6), y: shake(f, landed + 1, 10, 4)});

	// acting in code: Blob jumps at the landing, Bean leans in to count, both hop at the end
	const blobHop = hop(f, landed + 4, landed + 22, 1, 70) + hop(f, L.end.from, L.end.from + 24, 2, 50);
	const beanHop = hop(f, L.end.from + 4, L.end.from + 28, 2, 45);
	const lean = bump(f, L.count.from - 4, L.count.to - L.count.from + 8);

	return (
		<AbsoluteFill style={{backgroundColor: '#F7F1E1'}}>
			<AbsoluteFill style={{transformOrigin: '0 0', transform: cam.transform}}>
				<Img src={staticFile('demo/bg.png')} style={{position: 'absolute', left: 0, top: 0, width: 1080, height: WORLD_H}} />
				<Puppet
					rig={RIGS.blob}
					cx={300}
					bottom={GROUND + blobHop + bob(f, 3, 50)}
					width={190}
					blink={blinkAt(f, 90, 0)}
					mouth={mouthOf('blob', f)}
					squash={pulse(f, landed + 2, -0.12, 8) * pulse(f, landed + 22, 0.12, 8)}
					tilt={4 + lean * 6}
				/>
				<Puppet
					rig={RIGS.bean}
					cx={610}
					bottom={GROUND - 4 + beanHop + bob(f, 3, 56, 20)}
					width={170}
					blink={blinkAt(f, 110, 40)}
					mouth={mouthOf('bean', f)}
					tilt={-4 - lean * 10}
				/>
				{STARS.map((s, i) => {
					const t = f - counts[i];
					return (
						<React.Fragment key={i}>
							<Star x={s.x} y={s.y} t0={drops[i]} glow={t >= 0 ? Math.max(0, 1 - t / 30) : 0} />
							<Sparkles x={s.x} y={s.y - 60} t={t / 18} />
							<NumberPop x={s.x} y={s.y - 165} n={i + 1} t={t >= 0 ? Math.min(1, t / 10) : 0} size={64} />
						</React.Fragment>
					);
				})}
			</AbsoluteFill>
			<Captions lines={captions} />
			{TL.audio ? <Audio src={staticFile(TL.audio)} /> : null}
			<SafeZoneOverlay />
		</AbsoluteFill>
	);
};
