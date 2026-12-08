import React from 'react';
import {Img, staticFile} from 'remotion';

/** [cx, cy, rx, ry] of one eye, in pixels of the cut-out PNG. */
export type Eye = readonly [number, number, number, number];

/**
 * Face rig for one painted cut-out (all coordinates in the PNG's own pixels).
 *  - eyes: where the painted lids close
 *  - lid: lid colour (sample it from the art just above the eye)
 *  - mouth: [cx, cy, maxWidth, maxHeight] of the opening drawn while speaking
 *  - wings (optional): two extra layers that rotate around a pivot, drawn behind `body`
 */
export type Rig = {
	readonly file: string;
	readonly w: number;
	readonly h: number;
	readonly eyes: readonly Eye[];
	readonly lid: string;
	readonly mouth: readonly [number, number, number, number];
	readonly beak?: boolean;
	readonly wings?: {
		readonly left: {readonly file: string; readonly pivot: readonly [number, number]};
		readonly right: {readonly file: string; readonly pivot: readonly [number, number]};
		readonly body: string;
	};
};

/**
 * A painted cut-out with a light face rig, placed by the centre of its feet (cx, bottom) in scene pixels.
 *  - blink 0..1 closes painted lids over the eyes
 *  - mouth 0..1 opens a soft mouth/beak shape (drive it with the voice-loudness envelope)
 *  - squash > 1 = taller/thinner, < 1 = shorter/wider (pivot at the feet)
 *  - tilt in degrees (pivot at the feet); flap in degrees for wing layers
 */
export const Puppet: React.FC<{
	readonly rig: Rig;
	readonly cx: number;
	readonly bottom: number;
	readonly width: number;
	readonly blink?: number;
	readonly mouth?: number;
	readonly squash?: number;
	readonly tilt?: number;
	readonly flap?: number;
	readonly flip?: boolean;
	readonly opacity?: number;
}> = ({rig: r, cx, bottom, width, blink = 0, mouth = 0, squash = 1, tilt = 0, flap = 0, flip = false, opacity = 1}) => {
	const s = width / r.w;
	const height = r.h * s;
	const px = (v: number) => v * s;
	const layer: React.CSSProperties = {position: 'absolute', left: 0, top: 0, width, height};
	const wingStyle = (side: 'left' | 'right', angle: number): React.CSSProperties => {
		const [x, y] = r.wings![side].pivot;
		return {...layer, transformOrigin: `${px(x)}px ${px(y)}px`, rotate: `${angle}deg`};
	};
	const [mx, my, mw, mh] = r.mouth;
	const open = Math.max(0, Math.min(1, mouth));
	return (
		<div
			style={{
				position: 'absolute',
				left: cx - width / 2,
				top: bottom - height,
				width,
				height,
				opacity,
				transformOrigin: '50% 100%',
				transform: `scaleX(${(flip ? -1 : 1) * (1 / Math.sqrt(squash))}) scaleY(${squash}) rotate(${tilt}deg)`,
			}}
		>
			{r.wings ? (
				<>
					<Img src={staticFile(r.wings.left.file)} style={wingStyle('left', -flap)} />
					<Img src={staticFile(r.wings.right.file)} style={wingStyle('right', flap)} />
					<Img src={staticFile(r.wings.body)} style={layer} />
				</>
			) : (
				<Img src={staticFile(r.file)} style={layer} />
			)}
			{open > 0.04 ? (
				<div
					style={{
						position: 'absolute',
						left: px(mx) - (px(mw) * (0.65 + 0.35 * open)) / 2,
						top: px(my) - px(mh) * 0.3,
						width: px(mw) * (0.65 + 0.35 * open),
						height: Math.max(2, px(mh) * open),
						borderRadius: '45% 45% 50% 50%',
						background: r.beak
							? 'radial-gradient(ellipse at 50% 70%, #E8806A 0%, #8A3F22 70%)'
							: 'radial-gradient(ellipse at 50% 80%, #F08C9C 0%, #F08C9C 30%, #6B3A2E 60%)',
						boxShadow: '0 0 1.5px rgba(70,40,30,0.6)',
						filter: 'blur(0.4px)',
					}}
				/>
			) : null}
			{blink > 0.02
				? r.eyes.map(([ex, ey, rx, ry], i) => (
						<div
							key={i}
							style={{
								position: 'absolute',
								left: px(ex - rx - 2),
								top: px(ey - ry - 3),
								width: px(2 * rx + 4),
								height: px(2 * ry + 5),
								borderRadius: '50%',
								background: r.lid,
								transformOrigin: '50% 0%',
								transform: `scaleY(${blink})`,
								borderBottom: blink > 0.6 ? `${Math.max(2, px(3))}px solid rgba(80,55,45,0.85)` : undefined,
								filter: 'blur(0.6px)',
							}}
						/>
					))
				: null}
		</div>
	);
};

/** Scene position of a puppet's mouth when placed at (cx, bottom) with this width (no flip/squash). */
export const mouthPoint = (r: Rig, cx: number, bottom: number, width: number) => {
	const s = width / r.w;
	return {x: cx - width / 2 + r.mouth[0] * s, y: bottom - (r.h - r.mouth[1]) * s};
};
