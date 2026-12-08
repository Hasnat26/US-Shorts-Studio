import React from 'react';

/** A burst of little painted stars around (x, y); t = 0..1 progress of the burst. */
export const Sparkles: React.FC<{readonly x: number; readonly y: number; readonly t: number; readonly color?: string; readonly n?: number; readonly radius?: number}> = ({
	x,
	y,
	t,
	color = '#F9C74F',
	n = 6,
	radius = 90,
}) => {
	if (t <= 0 || t >= 1) return null;
	const o = Math.sin(t * Math.PI);
	return (
		<svg style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}} width={1} height={1}>
			{Array.from({length: n}, (_, i) => {
				const a = (i / n) * Math.PI * 2 + 0.3;
				const d = radius * (0.4 + 0.6 * t);
				const sx = x + Math.cos(a) * d;
				const sy = y + Math.sin(a) * d;
				const s = 10 + 8 * o;
				return (
					<path
						key={i}
						d={`M${sx} ${sy - s} Q${sx} ${sy} ${sx + s} ${sy} Q${sx} ${sy} ${sx} ${sy + s} Q${sx} ${sy} ${sx - s} ${sy} Q${sx} ${sy} ${sx} ${sy - s} Z`}
						fill={color}
						opacity={o}
					/>
				);
			})}
		</svg>
	);
};

/** Big round number badge that pops in. */
export const NumberPop: React.FC<{readonly x: number; readonly y: number; readonly n: number | string; readonly t: number; readonly size?: number; readonly color?: string}> = ({
	x,
	y,
	n,
	t,
	size = 110,
	color = '#F2711C',
}) => {
	if (t <= 0) return null;
	const pop = t < 1 ? 1 + Math.sin(t * Math.PI) * 0.35 : 1;
	return (
		<div
			style={{
				position: 'absolute',
				left: x - size / 2,
				top: y - size / 2,
				width: size,
				height: size,
				borderRadius: '50%',
				background: 'rgba(255,255,255,0.95)',
				border: `${size * 0.06}px solid ${color}`,
				color,
				fontFamily: "'Segoe UI', 'Arial Rounded MT Bold', Arial, sans-serif",
				fontWeight: 900,
				fontSize: size * 0.62,
				lineHeight: `${size * 0.88}px`,
				textAlign: 'center',
				transform: `scale(${Math.min(1, t * 3) * pop})`,
				boxShadow: '0 6px 0 rgba(58,46,57,0.15)',
			}}
		>
			{n}
		</div>
	);
};
