#!/usr/bin/env node
// Pre-commit guard: refuses a commit that would publish private material.
//  1. Blocked paths: the private layer, private source art, outputs, planning docs and videos.
//     The public, CC BY 4.0 cast lives in characters/ and is allowed (except the v1 set, which is
//     not the channel's cast, and the rig's check sheets).
//  2. Blocked words in staged text: names you still keep private. They are stored here only as
//     short SHA-256 hashes, so this public file does not reveal them. The six cast names and the
//     channel name were removed from these sets on 2026-12-25, when the cast went public.
// Run by .githooks/pre-commit (enabled by `npm install` via the "prepare" script). Manual run: node scripts/check_private.mjs
import {execSync} from 'node:child_process';
import {createHash} from 'node:crypto';

const BLOCKED_PATHS = [
	/^src\/private\//,
	/^scripts\/private\//,
	/^assets\/characters\//,
	/^output\//,
	/^(?!characters\/)(.*\/)?CHARACTER_[^/]*$/,
	/^characters\/(.*\/)?v1(\/|$)/,
	/^characters\/.*(-check\.png|calibration\.png)$/i,
	/(^|\/)STORY_BACKLOG[^/]*$/,
	/(^|\/)EPISODE_LOG[^/]*$/,
	/\.mp4$/i,
];
const h = (s) => createHash('sha256').update(s).digest('hex').slice(0, 16);
// lower-cased words and two-word phrases
const NAMES_ANY_CASE = new Set(['93b72469371d9f5f']);
// exact-case words (so ordinary lower-case words such as package-manager names are not flagged)
const NAMES_EXACT_CASE = new Set(['be57a4d58f9fa08f']);

const git = (args) => execSync(`git ${args}`, {encoding: 'utf8', maxBuffer: 64 * 1024 * 1024});
const staged = git('diff --cached --name-only --diff-filter=ACMR -z').split('\0').filter(Boolean);
const problems = [];

for (const f of staged) {
	if (BLOCKED_PATHS.some((re) => re.test(f))) problems.push(`${f}: private path`);
}

const TEXT = /\.(tsx?|jsx?|mjs|cjs|json|md|txt|py|ya?ml|toml|css|html|svg|sh|ps1)$|(^|\/)\.[a-z]+ignore$|(^|\/)[^./]+$/i;
for (const f of staged) {
	if (!TEXT.test(f) || f === 'scripts/check_private.mjs') continue;
	let body;
	try {
		body = git(`show ":${f}"`);
	} catch {
		continue;
	}
	body.split(/\r?\n/).forEach((line, i) => {
		const words = line.match(/[A-Za-z]+/g) ?? [];
		const hit = words.some((w, j) => {
			const lw = w.toLowerCase();
			return NAMES_EXACT_CASE.has(h(w)) || NAMES_ANY_CASE.has(h(lw)) || (j > 0 && NAMES_ANY_CASE.has(h(`${words[j - 1].toLowerCase()} ${lw}`)));
		});
		if (hit) problems.push(`${f}:${i + 1}: private name`);
	});
}

if (problems.length) {
	console.error('Commit blocked: private material is staged.\n  ' + problems.join('\n  '));
	console.error('Unstage it (git restore --staged <file>) or move it under src/private/ (git-ignored).');
	process.exit(1);
}
