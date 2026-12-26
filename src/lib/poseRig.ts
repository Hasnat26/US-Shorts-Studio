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
	/** rows where the body starts and ends (head top to soles); sets the pose's size */
	readonly body?: readonly [number, number];
	readonly lift?: number;
	readonly mouth_offset?: readonly [number, number];
	readonly eyes_offset?: readonly [number, number];
	readonly shake?: boolean;
	/** false holds the eyes open (wide eyes that the closed-eye patch cannot cover) */
	readonly blink?: boolean;
	/** talk with this mood's mouths (rig.mouths) instead of rig.mouth */
	readonly mouth?: string;
	/** other poses whose PNGs loop while this pose is held (wing frames), and how fast (default 10 a second) */
	readonly flap?: readonly string[];
	readonly flap_fps?: number;
};

export type PoseRig = {
	readonly kind: 'poses';
	readonly default_pose: string;
	readonly ref: readonly [number, number];
	readonly mouth: PatchBox & {readonly files: Readonly<Record<MouthShape, string>>};
	readonly eyes: PatchBox & {readonly file: string};
	readonly mouths?: Readonly<Record<string, PoseRig['mouth']>>;
	/** something the character sits on (a branch), in the default pose's PNG pixels; drawn behind, never moves */
	readonly perch?: PatchBox & {readonly file: string};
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
 * How much bigger to draw `pose`'s PNG than `base`'s: equal body height when both mark their body,
 * else equal head size.
 */
export const sizeRatio = (base: PoseEntry, pose: PoseEntry) =>
	base.body && pose.body ? (base.body[1] - base.body[0]) / (pose.body[1] - pose.body[0]) : base.face[2] / pose.face[2];

/**
 * Scene placement of a pose. `width` is the scene width of the default pose; every other pose is
 * scaled so the body stays the same height, and lined up on the face so the body does not jump sideways.
 */
export const posePlace = (rig: PoseRig, pose: string, cx: number, bottom: number, width: number) => {
	const base = rig.poses[rig.default_pose];
	const p = rig.poses[pose] ?? base;
	const kBase = width / base.w;
	const k = kBase * sizeRatio(base, p);
	const faceX = cx + (base.face[0] - base.w / 2) * kBase;
	const h = p.h * k;
	return {pose: p, k, left: faceX - p.face[0] * k, top: bottom - h - (p.lift ?? 0) * h, w: p.w * k, h};
};

/** Flap frames shown per second when neither the rig nor the cast entry says (3 wing beats with two frames). */
export const FLAP_FPS = 6;

/** The PNG to show for a pose at frame f: its flap frames in turn, or the pose itself. `rate` overrides the rig's flap_fps. */
export const flapFrame = (rig: PoseRig, pose: string, f: number, fps = 30, rate?: number) => {
	const fl = rig.poses[pose]?.flap;
	if (!fl || !fl.length) return pose;
	const per = rate ?? rig.poses[pose].flap_fps ?? FLAP_FPS;
	return fl[Math.floor((Math.max(0, f) * per) / fps) % fl.length];
};

/**
 * Scene placement of a flap frame: the pose is placed as usual, then the frame is scaled and moved so
 * its own face anchor lands on the pose's face. Wings may reach above or below; the head stays put.
 */
export const framePlace = (rig: PoseRig, pose: string, frame: string, cx: number, bottom: number, width: number) => {
	const pl = posePlace(rig, pose, cx, bottom, width);
	const fr = rig.poses[frame];
	if (!fr || frame === pose) return pl;
	const faceX = pl.left + pl.pose.face[0] * pl.k;
	const faceY = pl.top + pl.pose.face[1] * pl.k;
	const k = pl.k * sizeRatio(pl.pose, fr);
	// turn the frame about its face so its head has the pose's own tilt (spin, degrees clockwise)
	const spin = (pl.pose.rot ?? 0) - (fr.rot ?? 0);
	return {pose: fr, k, left: faceX - fr.face[0] * k, top: faceY - fr.face[1] * k, w: fr.w * k, h: fr.h * k, spin};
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
