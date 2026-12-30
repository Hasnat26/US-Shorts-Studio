/**
 * One voiced line from a timeline.json (written by scripts/make_episode_audio.py).
 * studio.py adds `pose` (from the script) and `vis` (one mouth shape per frame) for pose-swap characters,
 * and `bg`, the public path of the line's background.
 */
export type Line = {id: string; speaker: string; text: string; caption: string; from: number; to: number; env: number[]; pose?: string; vis?: string[]; bg?: string; weather?: string; time?: string; on?: string[]; listen?: string; move?: string; phones?: [number, number, string][]; props?: import('../components/Backdrop').Prop[]};
export type Timeline = {fps: number; durationInFrames: number; audio: string | null; lines: Line[]};

/** Helpers over a timeline: find lines, drive mouths, build the caption list. */
export const episode = (tl: Timeline) => {
	const lines = tl.lines;
	const at = (id: string) => {
		const l = lines.find((x) => x.id === id);
		if (!l) throw new Error(`no line ${id}`);
		return l;
	};
	/** Mouth opening 0..1 for a speaker at frame f (from its own voice lines). */
	const mouthOf = (who: string, f: number) => {
		const l = lines.find((x) => x.speaker === who && f >= x.from && f < x.to);
		return l ? (l.env[f - l.from] ?? 0) : 0;
	};
	/** Caption list: lines with a caption; the first is on screen from frame 0 (hook). */
	const captions = lines
		.filter((l) => l.caption)
		.map((l, i) => ({from: i === 0 ? 0 : l.from, to: l.to + 12, text: l.caption}));
	return {lines, at, mouthOf, captions};
};
