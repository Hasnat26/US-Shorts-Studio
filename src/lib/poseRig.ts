/**
 * Pose-swap rig: one painted PNG per pose, plus mouth and closed-eye patches cut from a face sheet.
 * Written by scripts/face_rig.py (rig.json); scripts/studio.py copies the PNGs into public/ and
 * rewrites the file names to public paths before rendering.
 */
export type MouthShape = 'rest' | 'ah' | 'ee' | 'oh' | 'oo' | 'm';
export type PatchBox = {readonly cx: number; readonly cy: number; readonly w: number; readonly h: number};

/** A cutout layer over a pose's PNG that turns about a joint (an arm at the shoulder). */
export type PosePart = {
	readonly file: string;
	/** top-left of the part in pose pixels, and its size */
	readonly at: readonly [number, number];
	readonly w: number;
	readonly h: number;
	/** turning point in part pixels */
	readonly pivot: readonly [number, number];
	/** smallest and largest angle in degrees, outward (clockwise for a left-hand part) positive */
	readonly swing: readonly [number, number];
	readonly when: 'speaking';
};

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
	/** the library object painted into this pose's paw; its own prop is hidden while the pose shows */
	readonly holds?: string;
	/** pose shown while the thrown prop this one holds is still coming, such as a raised wing */
	readonly catch?: string;
	/** the row just under the soles and the columns the feet span, read from the PNG by face_rig.load_rig */
	readonly feet?: number;
	readonly foot?: readonly [number, number];
	/** the columns the painted body spans, read with the feet */
	readonly span?: readonly [number, number];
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
	/** cutout layers drawn over the PNG, under the mouth and eye patches */
	readonly parts?: readonly PosePart[];
	/** the way the painted body and face look; missing = straight at the viewer, never flipped */
	readonly faces?: 'left' | 'right';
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
 * `bottom` is where the soles go; `air` is how much of a pose's "lift" applies (see hopAt).
 */
export const posePlace = (rig: PoseRig, pose: string, cx: number, bottom: number, width: number, air = 1) => {
	const base = rig.poses[rig.default_pose];
	const p = rig.poses[pose] ?? base;
	const kBase = width / base.w;
	const k = kBase * sizeRatio(base, p);
	const faceX = cx + (base.face[0] - base.w / 2) * kBase;
	const h = p.h * k;
	// a perched character sits on its branch, not on the ground: placed by the image edge, as its branch was set up
	const soles = rig.perch ? p.h : (p.feet ?? p.h);
	return {pose: p, k, left: faceX - p.face[0] * k, top: bottom - soles * k - (p.lift ?? 0) * air * h, w: p.w * k, h, soles: soles * k};
};

/** Frames a lifted pose (jumping, cheering) takes to go up and land again. */
export const HOP = 24;

/** How much of its lift a pose has, `f` frames after it began: one hop, then feet on the ground. */
export const hopAt = (f: number) => (f > 0 && f < HOP ? Math.sin((Math.PI * f) / HOP) : 0);

/** Neither flying nor perched: its feet belong on the ground. */
export const grounded = (rig: PoseRig) => !rig.perch && rig.default_pose !== 'flying';

/** The ground line of a scene: where its standing characters are, else `fallback` (the camera's pivot line). */
export const groundOf = (cast: readonly {readonly rig: unknown; readonly bottom: number}[], fallback: number) => {
	const feet = cast.filter((c) => (c.rig as PoseRig).kind !== 'poses' || grounded(c.rig as PoseRig)).map((c) => c.bottom);
	return feet.length ? Math.max(...feet) : fallback;
};

/** Where a character's shadow falls: under its own feet when it stands, on the scene's ground when it flies. */
export const shadowLine = (rig: PoseRig, bottom: number, ground: number) => (grounded(rig) ? bottom : ground);

/** Idle life: a flyer bobs in the air; a standing character breathes from its soles, so they never leave the line. */
export const idleMotion = (rig: PoseRig, bob: number) => {
	if (rig.perch) return {dy: 0, stretch: 1};
	return grounded(rig) ? {dy: 0, stretch: 1 + bob * 0.003} : {dy: bob, stretch: 1};
};

/**
 * The soft contact shadow of a pose placed by posePlace: centre, size and strength (0 to 1). It stays on
 * the ground line and gets smaller and fainter the higher the feet are; a flyer's is lighter and smaller.
 */
export const shadowOf = (rig: PoseRig, pl: ReturnType<typeof posePlace>, ground: number, flipAt?: number) => {
	if (rig.perch) return null;
	const flies = !grounded(rig);
	const near = 1 / (1 + Math.max(0, ground - (pl.top + (pl.pose.feet ?? pl.pose.h) * pl.k)) / 300);
	const [x0, x1] = pl.pose.foot ?? [0, pl.pose.w];
	// a flyer's thin legs say little about its size, so it goes by the body's width
	const w = (flies ? pl.w * 0.65 : (x1 - x0) * pl.k * 1.25) * near;
	const cx = pl.left + (flies ? pl.pose.face[0] : (x0 + x1) / 2) * pl.k;
	return {cx: flipAt === undefined ? cx : 2 * flipAt - cx, cy: ground, w, h: w * 0.22, opacity: (flies ? 0.85 : 1) * near};
};

/**
 * How far along its swing a part is (0 to 1), `f` frames into its character's line of `len` frames: whole
 * out-and-back cycles of about 2 seconds, so the line starts and ends at 0. Outside the line it is 0.
 */
export const swingAt = (f: number, len: number, fps = 30) => {
	if (f < 0 || f >= len || len < 2) return 0;
	const cycles = Math.max(1, Math.round(len / (2 * fps)));
	return (1 - Math.cos((2 * Math.PI * cycles * f) / (len - 1))) / 2;
};

/** The part's turn in degrees at `phase` (see swingAt), never outside its swing. */
export const partAngle = (part: PosePart, phase: number) => Math.min(part.swing[1], Math.max(part.swing[0], part.swing[1] * phase));

/** Where a part is drawn inside its pose's box, `k` scene pixels to a pose pixel. A flip mirrors that whole box. */
export const partStyle = (part: PosePart, k: number, phase: number) => {
	const deg = partAngle(part, phase);
	return {
		left: part.at[0] * k,
		top: part.at[1] * k,
		width: part.w * k,
		height: part.h * k,
		transformOrigin: `${part.pivot[0] * k}px ${part.pivot[1] * k}px`,
		transform: deg ? `rotate(${deg}deg)` : undefined,
	};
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
export const framePlace = (rig: PoseRig, pose: string, frame: string, cx: number, bottom: number, width: number, air = 1) => {
	const pl = posePlace(rig, pose, cx, bottom, width, air);
	const fr = rig.poses[frame];
	if (!fr || frame === pose) return pl;
	const faceX = pl.left + pl.pose.face[0] * pl.k;
	const faceY = pl.top + pl.pose.face[1] * pl.k;
	const k = pl.k * sizeRatio(pl.pose, fr);
	// turn the frame about its face so its head has the pose's own tilt (spin, degrees clockwise)
	const spin = (pl.pose.rot ?? 0) - (fr.rot ?? 0);
	return {pose: fr, k, left: faceX - fr.face[0] * k, top: faceY - fr.face[1] * k, w: fr.w * k, h: fr.h * k, soles: (rig.perch ? fr.h : (fr.feet ?? fr.h)) * k, spin};
};

export type PoseLine = {readonly speaker: string; readonly from: number; readonly to: number; readonly pose?: string;
	/** pose a character shows on this line (and the pause after it) while another speaks */
	readonly rest?: Readonly<Record<string, string>>;
	/** the line's props; one with `from` is thrown as the line starts */
	readonly props?: readonly {readonly objects?: readonly string[]; readonly from?: object}[]};

/** frames a thrown prop is in the air (1.2 s) */
export const TOSS = 36;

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

/**
 * Should `who` be mirrored at frame f? It keeps the way it last turned: to whoever last spoke, or, for its
 * own line, to who spoke just before it (else the nearest on screen). `faces` is the way the pose is painted.
 */
export const flippedAt = (lines: readonly {readonly speaker: string; readonly from: number; readonly on?: readonly string[]}[], f: number,
	who: string, cast: Readonly<Record<string, {readonly cx: number}>>, faces: PoseEntry['faces']) => {
	let look: PoseEntry['faces'];
	let before = ''; // the last other character to speak
	for (const l of lines) {
		if (l.from > f) break;
		const on = l.on ?? Object.keys(cast);
		let other = l.speaker;
		if (other === who) {
			const near = on.filter((id) => id !== who && cast[id]).sort((x, y) => Math.abs(cast[x].cx - cast[who].cx) - Math.abs(cast[y].cx - cast[who].cx));
			other = near.includes(before) ? before : near[0];
		} else before = other;
		if (!on.includes(who) || !on.includes(other) || !cast[other]) continue;
		const side = cast[other].cx - cast[who].cx;
		if (side) look = side > 0 ? 'right' : 'left';
	}
	return !!faces && !!look && look !== faces;
};

/**
 * The scene x a flip mirrors about: the middle of the painted body, so it
 * stays where it is. A perched character turns on its feet instead, so they stay on the branch.
 */
export const mirrorX = (rig: PoseRig, pl: ReturnType<typeof posePlace>) => {
	const [x0, x1] = (rig.perch ? pl.pose.foot : pl.pose.span) ?? [0, pl.pose.w];
	return pl.left + ((x0 + x1) / 2) * pl.k;
};

type Member = {readonly cx: number; readonly rig: unknown; readonly idle_default?: boolean};
type NodLine = PoseLine & {readonly on?: readonly string[]; readonly listen?: string};

/** The pose drawn for a character at frame f: held from its latest line, or its default between lines when idle_default. */
export const poseShown = (lines: readonly PoseLine[], who: string, f: number, rig: PoseRig, idleDefault?: boolean) => {
	const speaking = lines.some((l) => l.speaker === who && f >= l.from && f < l.to);
	// before the first line, its listener pose already shows
	const line = [...lines].reverse().find((l) => l.from <= f) ?? lines[0];
	const rest = line?.rest?.[who];
	const shown = speaking ? poseAt(lines, who, f, rig.default_pose)
		: rest ? {pose: rest, since: -1}
		: idleDefault ? {pose: rig.default_pose, since: -1} : poseAt(lines, who, f, rig.default_pose);
	// a catcher, speaking or not, takes the holding pose only when the thrown prop arrives
	const holds = rig.poses[shown.pose]?.holds;
	const coming = !!holds && f < line.from + TOSS && !!line.props?.some((p) => p.from && p.objects?.includes(holds as string));
	return coming ? {pose: rig.poses[shown.pose].catch ?? rig.default_pose, since: -1} : shown;
};

/** The objects held at frame f by the characters in `on`, from the poses really on screen. */
export const heldAt = (lines: readonly PoseLine[], f: number,
	cast: Readonly<Record<string, {readonly rig: object; readonly idle_default?: boolean}>>, on: readonly string[]) =>
	on.flatMap((who) => {
		const rig = cast[who]?.rig as PoseRig | undefined;
		if (rig?.kind !== 'poses') return [];
		return rig.poses[poseShown(lines, who, f, rig, cast[who].idle_default).pose]?.holds ?? [];
	});

/** The way a character is seen to look at frame f: the painted way, mirrored when flipped. */
const seenAt = (lines: readonly NodLine[], f: number, who: string, cast: Readonly<Record<string, Member>>, rig: PoseRig) => {
	const faces = rig.poses[poseShown(lines, who, f, rig, cast[who].idle_default).pose]?.faces;
	if (!faces) return 'front';
	return (faces === 'right') !== flippedAt(lines, f, who, cast, faces) ? 'right' : 'left';
};

/** A listener's nod, in seconds, pixels and degrees. */
const NOD = {len: 0.6, lead: 0.7, minLine: 1.2, settle: 0.3, dy: 14, deg: 2.5};

/**
 * The nod of listener `who` at frame f, or null: one dip per spoken line, shortly before it ends, leaning
 * toward the speaker. None for a short or "still" line, a sad or flapping pose, a listener looking away,
 * or one that turns around then.
 */
export const nodAt = (lines: readonly NodLine[], f: number, who: string, cast: Readonly<Record<string, Member>>, fps = 30) => {
	const len = Math.round(NOD.len * fps);
	const lead = Math.round(NOD.lead * fps);
	const line = lines.find((l) => f >= l.to - lead && f < l.to - lead + len);
	const me = cast[who];
	const rig = me?.rig as PoseRig | undefined;
	if (!line || rig?.kind !== 'poses' || line.speaker === who || !cast[line.speaker]) return null;
	if (line.listen === 'still' || line.to - line.from < NOD.minLine * fps) return null;
	const on = line.on ?? Object.keys(cast);
	if (!on.includes(who) || !on.includes(line.speaker)) return null;
	const start = line.to - lead;
	if (lines.some((l) => l.speaker === who && l.from < start + len && l.to > start)) return null;
	const {pose} = poseShown(lines, who, start, rig, me.idle_default);
	if (pose.startsWith('sad') || rig.poses[pose]?.flap?.length) return null;
	const seen = (g: number) => seenAt(lines, g, who, cast, rig);
	const settle = Math.round(NOD.settle * fps);
	for (let g = start - settle + 1; g <= start + len + settle; g++) if (g > 0 && seen(g) !== seen(g - 1)) return null;
	const side = Math.sign(cast[line.speaker].cx - me.cx);
	const way = seen(start);
	if (way !== 'front' && way !== (side > 0 ? 'right' : 'left')) return null;
	const bump = Math.sin((Math.PI * (f - start)) / len) ** 2;
	return {dy: NOD.dy * bump, deg: NOD.deg * bump * side};
};

/** Anticipation and settle: seconds, and how far the height changes (1 = 100%). */
const MOVE = {windUp: 0.15, settle: 0.25, dip: 0.025, over: 0.03};

/**
 * The height scale (about the feet) that winds up a pose change of `who` and settles it, or null at rest.
 * A dip just before; after it a small overshoot that eases back. A hop is left alone in the air and
 * settles into its landing. None for a "plain" line, or while flapping, nodding or turning around.
 */
export const moveAt = (lines: readonly (NodLine & {readonly move?: string})[], f: number, who: string,
	cast: Readonly<Record<string, Member>>, fps = 30) => {
	const me = cast[who];
	const rig = me?.rig as PoseRig | undefined;
	if (rig?.kind !== 'poses') return null;
	const before = Math.round(MOVE.windUp * fps);
	const after = Math.round(MOVE.settle * fps);
	const shown = (g: number) => poseShown(lines, who, g, rig, me.idle_default);
	const calm = (from: number, to: number, turnTo: number) => {
		for (let g = Math.max(0, from); g < to; g++) if (rig.poses[shown(g).pose]?.flap?.length || nodAt(lines, g, who, cast, fps)) return false;
		for (let g = Math.max(1, from); g <= turnTo; g++) if (seenAt(lines, g, who, cast, rig) !== seenAt(lines, g - 1, who, cast, rig)) return false;
		return true;
	};
	for (let c = Math.max(1, f - HOP - after); c <= f + before; c++) {
		const now = shown(c);
		if (now.pose === shown(c - 1).pose) continue;
		if (lines.filter((l) => l.from <= c).at(-1)?.move === 'plain') continue;
		const hop = now.since === c && !!rig.poses[now.pose]?.lift;
		const land = hop ? c + HOP : c;
		if (f < c && f >= c - before) {
			if (calm(c - before, c, c)) return 1 - MOVE.dip * Math.sin((Math.PI * (f - c + before + 1)) / (before + 1));
		} else if (f >= land && f < land + after && shown(land).pose === now.pose && calm(land, land + after, land + after - 1)) {
			const t = (f - land + 1) / (after + 1);
			return 1 + (hop ? -1 : 1) * MOVE.over * Math.sin(2 * Math.PI * t) * (1 - t);
		}
	}
	return null;
};
