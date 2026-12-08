#!/usr/bin/env node
// Pre-commit guard: refuses a commit that would publish private material.
//  1. Blocked paths: the private layer, character art, outputs, planning docs and videos.
//  2. Blocked words in staged text: your private cast and channel names. They are stored here
//     only as short SHA-256 hashes, so this public file does not reveal them.
// Run by .githooks/pre-commit (enabled by `npm install` via the "prepare" script). Manual run: node scripts/check_private.mjs
import {execSync} from 'node:child_process';
import {createHash} from 'node:crypto';

const BLOCKED_PATHS = [
	/^src\/private\//,
	/^scripts\/private\//,
	/^assets\/characters\//,
	/^output\//,
	/(^|\/)CHARACTER_[^/]*$/,
	/(^|\/)STORY_BACKLOG[^/]*$/,
	/(^|\/)EPISODE_LOG[^/]*$/,
	/\.mp4$/i,
];
const h = (s) => createHash('sha256').update(s).digest('hex').slice(0, 16);
// lower-cased words and two-word phrases
const NAMES_ANY_CASE = new Set(['c6b438b0c071b087', 'ccc68482d9e0eee0', '504db5aeeabd937a', '5bee6bcf8d8bf2de', 'ba8d3e6a2d8b5ed6', '4da6dbff6ff752d3', 'fff4807d2e3203c2', '93b72469371d9f5f']);
// exact-case words (so ordinary lower-case words such as package-manager names are not flagged)
const NAMES_EXACT_CASE = new Set(['cf648810607d3a3e', 'be57a4d58f9fa08f']);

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
