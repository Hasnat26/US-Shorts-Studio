import React from 'react';
import {Img, staticFile} from 'remotion';
import {framePlace, mirrorX, partStyle, patchPlace, posePlace, type MouthShape, type PatchBox, type PoseRig} from '../lib/poseRig';

/**
 * A painted character that swaps whole-body pose PNGs, with mouth shapes and closed eyes laid over the face.
 * Placed by the feet (cx, bottom) in scene pixels; `width` is the scene width of the default pose.
 *  - mouth: a mouth shape while speaking, or null to show the pose's own painted mouth
 *  - blink: true shows the closed-eye patch
 *  - squash > 1 = taller/thinner (pivot at the feet), for a pop when the pose changes
 * Clean images only: no blur or watercolour filters here, the art already carries its texture.
 */
export const PosePuppet: React.FC<{
	readonly rig: PoseRig;
	readonly pose: string;
	readonly cx: number;
	readonly bottom: number;
	readonly width: number;
	readonly mouth?: MouthShape | null;
	readonly blink?: boolean;
	readonly squash?: number;
	/** how far the pose's cutout parts are along their swing, 0 to 1 (see swingAt) */
	readonly swing?: number;
	readonly flip?: boolean;
	/** a flap frame of the pose to show instead of its own PNG (see flapFrame) */
	readonly frame?: string;
	/** how much of the pose's lift applies now (see hopAt) */
	readonly air?: number;
	/** a listener's dip and lean about the feet (see nodAt) */
	readonly nod?: {readonly dy: number; readonly deg: number} | null;
}> = ({rig, pose, cx, bottom, width, mouth = null, blink = false, squash = 1, swing = 0, flip = false, frame, air, nod}) => {
	const pl = framePlace(rig, pose, frame ?? pose, cx, bottom, width, air);
	const spin = 'spin' in pl ? pl.spin : 0;
	const patch = (src: string, box: PatchBox, kind: 'mouth' | 'eyes') => {
		const q = patchPlace(pl.pose, box, rig.ref, kind);
		return (
			<Img
				src={staticFile(src)}
				style={{
					position: 'absolute',
					left: (q.x - q.w / 2) * pl.k,
					top: (q.y - q.h / 2) * pl.k,
					width: q.w * pl.k,
					height: q.h * pl.k,
					transform: q.rot ? `rotate(${q.rot}deg)` : undefined,
				}}
			/>
		);
	};
	const talk = (pl.pose.mouth ? rig.mouths?.[pl.pose.mouth] : undefined) ?? rig.mouth;
	const base = rig.perch ? framePlace(rig, rig.default_pose, rig.default_pose, cx, bottom, width) : null;
	return (
		<>
		{base && rig.perch ? (
			<Img
				src={staticFile(rig.perch.file)}
				style={{
					position: 'absolute',
					left: base.left + (rig.perch.cx - rig.perch.w / 2) * base.k,
					top: base.top + (rig.perch.cy - rig.perch.h / 2) * base.k,
					width: rig.perch.w * base.k,
					height: rig.perch.h * base.k,
				}}
			/>
		) : null}
		<div
			style={{
				position: 'absolute',
				left: pl.left,
				top: pl.top,
				width: pl.w,
				height: pl.h,
				// a flap frame turns about its pose's middle, so the pinned head stays put
				transformOrigin: `${flip ? mirrorX(rig, posePlace(rig, pose, cx, bottom, width, air)) - pl.left : pl.w / 2}px ${pl.soles}px`,
				// the nod's dip shortens the body toward the soles, so the feet stay on the ground
				transform: `${nod ? `rotate(${nod.deg}deg) ` : ''}scaleX(${(flip ? -1 : 1) / Math.sqrt(squash)}) scaleY(${squash * (1 - (nod?.dy ?? 0) / pl.h)})`,
			}}
		>
			<div
				style={{
					position: 'absolute',
					inset: 0,
					transformOrigin: `${pl.pose.face[0] * pl.k}px ${pl.pose.face[1] * pl.k}px`,
					transform: spin ? `rotate(${spin}deg)` : undefined,
				}}
			>
				<Img src={staticFile(pl.pose.file)} style={{position: 'absolute', left: 0, top: 0, width: pl.w, height: pl.h}} />
				{pl.pose.parts?.map((part) => <Img key={part.file} src={staticFile(part.file)} style={{position: 'absolute', ...partStyle(part, pl.k, swing)}} />)}
				{mouth ? patch(talk.files[mouth], talk, 'mouth') : null}
				{blink && pl.pose.blink !== false ? patch(rig.eyes.file, rig.eyes, 'eyes') : null}
			</div>
		</div>
		</>
	);
};
