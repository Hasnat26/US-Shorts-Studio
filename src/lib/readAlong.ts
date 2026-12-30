/**
 * Read-along captions: the whole spoken line, shown a few words at a time as the voice says them.
 * The script's caption field only marks key words, with *stars*. No imports, so node can test it.
 */
export type CaptionWord = {readonly text: string; readonly from: number; readonly key: boolean};
export type CaptionPart = {readonly from: number; readonly to: number; readonly text: string; readonly words: readonly CaptionWord[];
	/** fade only where the line starts and ends; the parts in between swap at once */
	readonly fadeIn: boolean; readonly fadeOut: boolean};

type Spoken = {readonly text: string; readonly caption?: string; readonly from: number; readonly to: number;
	readonly phones?: readonly (readonly [number, number, string])[]};

/** Rough width in ems of Segoe UI Black (the caption font). */
const ems = (word: string) => [...word].reduce((w, c) =>
	w + (/[iIjl.,!?'’:;]/.test(c) ? 0.34 : /[ftr]/.test(c) ? 0.46 : /[mwMW]/.test(c) ? 0.98 : /[A-Z0-9]/.test(c) ? 0.74 : 0.64), 0);

const twoLines = (words: readonly string[], max: number) => {
	let lines = 1;
	let used = 0;
	for (const w of words) {
		const need = ems(w);
		if (used && used + 0.28 + need > max) {
			lines++;
			used = need;
		} else used += (used ? 0.28 : 0) + need;
	}
	return lines <= 2;
};

/** Where to cut: parts of 3 to 5 words that fit two lines, preferring to end at punctuation. */
const cuts = (words: readonly string[], max: number) => {
	const best: {cost: number; at: number}[] = [{cost: 0, at: 0}];
	for (let j = 1; j <= words.length; j++) {
		best[j] = {cost: Infinity, at: j - 1};
		for (let i = Math.max(0, j - 5); i < j; i++) {
			const part = words.slice(i, j);
			if (part.length > 1 && !twoLines(part, max)) continue;
			const n = part.length;
			const cost = best[i].cost + (n < 3 ? (3 - n) * 2 : 0) + (n - 4) ** 2 / 4
				+ 3 * part.slice(0, -1).filter((w) => /[.!?]$/.test(w)).length + (j < words.length && !/[.,!?;:]$/.test(words[j - 1]) ? 1 : 0);
			if (cost < best[j].cost) best[j] = {cost, at: i};
		}
	}
	const starts: number[] = [];
	for (let j = words.length; j > 0; j = best[j].at) starts.unshift(best[j].at);
	return starts;
};

const bare = (w: string) => w.toLowerCase().replace(/’/g, "'").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, '');

/** The parts of one line. box = the text width and font size of the caption box, in pixels. */
export const captionParts = (line: Spoken, fps: number, box: {readonly width: number; readonly size: number}): CaptionPart[] => {
	const words = line.text.trim().split(/\s+/).filter(Boolean);
	if (!words.length) return [];
	const keys = new Set((line.caption ?? '').split('*').filter((_, i) => i % 2).join(' ').split(/\s+/).map(bare).filter(Boolean));
	// the voice also times punctuation marks; if the rest do not pair up with the words, share the line evenly
	const timed = (line.phones ?? []).filter((p) => /\p{L}|\p{N}/u.test(p[2]));
	const from = words.map((_, i) => timed.length === words.length
		? Math.min(line.to - 1, line.from + Math.round(timed[i][0] * fps))
		: line.from + Math.round(((line.to - line.from) * i) / words.length));
	const starts = cuts(words, box.width / box.size);
	return starts.map((s, k) => {
		const end = starts[k + 1] ?? words.length;
		const part = words.slice(s, end);
		return {
			from: k ? from[s] : line.from,
			to: end < words.length ? from[end] : line.to,
			text: part.join(' '),
			words: part.map((text, i) => ({text, from: from[s + i], key: keys.has(bare(text))})),
			fadeIn: k === 0,
			fadeOut: end === words.length,
		};
	});
};
