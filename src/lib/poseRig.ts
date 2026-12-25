/**
 * Pose-swap rig: one painted PNG per pose, plus mouth and closed-eye patches cut from a face sheet.
 * Written by scripts/face_rig.py (rig.json); scripts/studio.py copies the PNGs into public/ and
 * rewrites the file names to public paths before rendering.
 */
export type MouthShape = 'rest' | 'ah' | 'ee' | 'oh' | 'oo' | 'm';
export type PatchBox = {readonly cx: number; readonly cy: number; readonly w: number; readonly h: number};

export type PoseEntry = {
	readonly file: string;
	readonly w: number;
	readonly h: number;
	/** where the reference face centre sits in this PNG, and the head's size relative to the face sheet */
	readonly face: readonly [number, number, number];
	readonly rot?: number;
	readonly lift?: number;
	readonly mouth_offset?: readonly [number, number];
	readonly eyes_offset?: readonly [number, number];
	readonly shake?: boolean;
};

export type PoseRig = {
	readonly kind: 'poses';
	readonly default_pose: string;
	readonly ref: readonly [number, number];
	readonly mouth: PatchBox & {readonly files: Readonly<Record<MouthShape, string>>};
	readonly eyes: PatchBox & {readonly file: string};
	readonly poses: Readonly<Record<string, PoseEntry>>;
};

/** Centre, size and tilt of a patch on a pose, in that pose's PNG pixels (same formula as face_rig.py). */
export const patchPlace = (pose: PoseEntry, patch: PatchBox, ref: readonly [number, number], kind: 'mouth' | 'eyes') => {
	const [fx, fy, s] = pose.face;
	const rotDeg = pose.rot ?? 0;
	const r = (rotDeg * Math.PI) / 180;
	const dx = (patch.cx - ref[0]) * s;
	const dy = (patch.cy - ref[1]) * s;
	const [ox, oy] = (kind === 'mouth' ? pose.mouth_offset : pose.eyes_offset) ?? [0, 0];
	return {
		x: fx + dx * Math.cos(r) - dy * Math.sin(r) + ox,
		y: fy + dx * Math.sin(r) + dy * Math.cos(r) + oy,
		w: patch.w * s,
		h: patch.h * s,
		rot: rotDeg,
	};
};

/**
 * Scene placement of a pose. `width` is the scene width of the default pose; every other pose is
 * scaled so the head stays the same size, and lined up on the face so the body does not jump sideways.
 */
export const posePlace = (rig: PoseRig, pose: string, cx: number, bottom: number, width: number) => {
	const base = rig.poses[rig.default_pose];
	const p = rig.poses[pose] ?? base;
	const kBase = width / base.w;
	const k = (kBase * base.face[2]) / p.face[2];
	const faceX = cx + (base.face[0] - base.w / 2) * kBase;
	const h = p.h * k;
	return {pose: p, k, left: faceX - p.face[0] * k, top: bottom - h - (p.lift ?? 0) * h, w: p.w * k, h};
};

export type PoseLine = {readonly speaker: string; readonly from: number; readonly to: number; readonly pose?: string};

/** The pose a character holds at frame f: the pose of its latest started line (or the default), and when it began. */
export const poseAt = (lines: readonly PoseLine[], who: string, f: number, fallback: string) => {
	let pose = fallback;
	let since = -1;
	for (const l of lines) {
		if (l.speaker !== who || l.from > f) continue;
		const next = l.pose ?? fallback;
		if (next !== pose) since = l.from;
		pose = next;
	}
	return {pose, since};
};
