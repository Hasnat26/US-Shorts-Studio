# Third-Party Notices

## youtube-agent-skill

- Source: https://github.com/maverickmaltin/youtube-agent-skill
- Pinned commit: `42a7d373fe24dd7102678cc9618623edf81f5716`
- License: MIT (full text in `.claude/skills/LICENSE-youtube-agent-skill`)
- Vendored into: `.claude/skills/` (11 skills: yt-audit, yt-chapters, yt-comment, yt-edit, yt-package, yt-plan, yt-retention, yt-script, yt-seo, yt-shorts, yt-viral)
- Status: copied unmodified from the pinned commit.

### Usage note

`/yt-comment` drives a signed-in YouTube session in the browser to post replies.
Do not run it on made-for-kids channels: YouTube disables comments on
made-for-kids content, and automated replies there are not appropriate.

`yt-viral/collect.py` makes GET requests to youtube.com and writes only under
`~/.claude/youtube/`.
