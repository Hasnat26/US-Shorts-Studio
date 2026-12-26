# Architecture

US Shorts Studio turns an idea into a reviewed vertical Short. It has two layers that share one set of
files. How the channel actually publishes (through YouTube Studio) is in [PIPELINE.md](PIPELINE.md).

- **The studio core** (`scripts/studio.py`, Kokoro, Remotion). Deterministic Python and Node. It checks
  every script before it is voiced, renders locally and uploads only on an explicit command.
- **The skills** (`.claude/skills/`). Instructions for an agent (Claude Desktop, Claude Code CLI) that
  write ideas, hooks, titles and descriptions. They never render or upload. Two small bridge skills,
  `studio-episode` and `studio-package`, connect the 11 vendored YouTube skills to the core.

The core does not need the agent. If the agent or its skills are unavailable, `studio.py plan` still
calls the LLM endpoint directly and produces the same files.

## Pipeline

```mermaid
flowchart TD
    subgraph Agent["Agent lane: Claude Desktop or Claude CLI, optional"]
        V["/yt-viral: what works in the niche"] --> H["/yt-script or /yt-shorts: hooks"]
        H --> E["/studio-episode: writes a draft JSON"]
        PK["/yt-package + /yt-seo"] --> SP["/studio-package: writes a metadata draft"]
    end
    T["Topic"] --> PL["studio.py plan: LLM call + validator retry loop"]
    PL --> EP
    E --> IM["studio.py import: validator"]
    IM -->|INVALID: exact problems| E
    IM -->|OK| EP["src/private/episodes/studio-NAME/ script.json + metadata.json"]
    EP --> RV["Human review of the script"]
    RV --> RD["studio.py render: Kokoro voice, timeline, Remotion"]
    RD --> MP4["out/studio-NAME.mp4"]
    MP4 --> PK
    SP --> MT["studio.py meta: validator, merges metadata.json"]
    MT -->|INVALID| SP
    MT --> UP["youtube_private_upload.py --confirm-upload: private only"]
    PR["Channel profile: profile.json + voice.md"] -.-> PL
    PR -.-> IM
    PR -.-> UP
    PR -.->|studio.py channel --activate| VM["~/.claude/youtube/voice.md"]
    VM -.-> H
    VM -.-> PK
```

## Components

| Component | File | Notes |
|---|---|---|
| Planner, validator, CLI | `scripts/studio.py` | Existing. Now reads a channel profile, lists every problem in a draft, retries the model with those problems, and has `import`, `validate`, `meta`, `ping` and `channel` commands. |
| Voice and lip-sync timeline | `scripts/make_episode_audio.py`, `scripts/studio_voices.py` | Existing. Accepts the optional sixth item (pose) and seventh item (background) on a script line. |
| Renderer | `src/studio/Story.tsx`, `src/components/*`, `src/lib/*` | Existing. `Story` now also draws pose-swap characters and eases the camera to the speaker at each line. |
| Private upload | `scripts/youtube_private_upload.py` | Existing. Now takes the made-for-kids flag and category from the channel profile, sends `tags` and refuses metadata that fails `metadata_errors`. Still private-only and needs `--confirm-upload`. |
| Sheet cutter | `scripts/sheet_cut.py` | New. Cuts a sheet of painted figures on plain paper into transparent PNGs; keeps near-paper fills inside the ink outline. |
| Pose-swap face rig | `scripts/face_rig.py`, `src/lib/poseRig.ts`, `src/components/PosePuppet.tsx` | New. Mouth and blink patches from a face sheet, face anchors per pose, a calibration sheet, lip-sync shapes. See [Pose-swap characters](POSE-RIG.md). |
| Frame checks | `scripts/check_frames.py`, `scripts/contact_sheet.py` | Existing, unchanged. |
| Privacy guard | `scripts/check_private.mjs`, `.githooks/pre-commit` | Existing, unchanged. Blocks private cast and channel names from commits. |
| Channel profiles | `config/channels/<id>/profile.json` + `voice.md` | New. Two public examples: `example-kids` (made for kids) and `example-explainer` (not made for kids). Real profiles live in `src/private/channels/<id>/`. |
| FreeLLMAPI config example | `config/studio.freellmapi.example.json` | New. |
| Bridge skills | `.claude/skills/studio-episode/`, `.claude/skills/studio-package/` | New. Short, step-by-step, and they let the validator decide. |
| YouTube skills | `.claude/skills/yt-*` | Vendored unmodified from youtube-agent-skill@42a7d37 (MIT). See `THIRD_PARTY_NOTICES.md`. |

## Where each vendored skill fits

| Stage | Skills | Notes |
|---|---|---|
| Research | `yt-viral`, `yt-audit`, `yt-plan` | Read public YouTube pages. `yt-plan` plans a week. |
| Idea and hook | `yt-script`, `yt-shorts` | `yt-shorts` assumes a long source video; useful once a channel has long videos. |
| Script into the studio | `studio-episode` | New bridge. |
| Packaging | `yt-package`, `yt-seo`, then `studio-package` | New bridge writes the result into `metadata.json`. |
| After publishing | `yt-retention`, `yt-chapters`, `yt-comment` | `yt-chapters` is for long videos. Do not run `yt-comment` on made-for-kids channels. |
| Recorded footage | `yt-edit` | Finds dead air in recordings; not needed for the TTS pipeline. |

## File contracts

| File | Written by | Read by | Shape |
|---|---|---|---|
| `studio.local.json` (ignored) | You | `studio.py`, upload | `llm`, `channel_profile`, `background`, `cast`, `youtube.channel_id`. Example: `config/studio.freellmapi.example.json`. |
| `<profile dir>/profile.json` | You | `studio.py`, upload | `id`, `audience`, `language`, `made_for_kids` (required, true or false), `category_id`, `format`, `story_rules`. `format` may only be stricter than the hard limits: 16 lines for a `9x16` Short (48 when `frame` is `16x9`), 180 characters spoken, 45 characters per caption, 3 s pause. `frame` is `9x16` (default) or `16x9`. |
| `<profile dir>/voice.md` | You | Copied to `~/.claude/youtube/voice.md` by `studio.py channel --activate` | The vendored `voice-template.md` layout. |
| `src/private/drafts/NAME.json` (ignored) | `studio-episode` or you | `studio.py import` | `{"title", "description", "lines": [[id, speaker, spoken text, caption, pause_seconds, pose?, background?], ...]}`. |
| `src/private/episodes/studio-NAME/script.json` | `plan` or `import` | `render`, voice script | `{"lines": [...]}`. |
| `src/private/episodes/studio-NAME/metadata.json` | `plan`/`import`, then `meta` | upload | `title`, `description`, optional `tags` (15 at most, 30 characters each, 500 in total), optional `thumbnail` (`text` at most 3 words, `idea`). No other keys. |
| `voices.json` | `render` | voice script | Voice, speed and pitch per character. |
| `timeline.json`, `props.json` | voice script, `render` | Remotion | Frame timing, captions, cast. |
| `out/studio-NAME.mp4` (ignored) | `render` | You, upload | Unchanged. |
| `upload-receipt.json` | upload | upload (prevents a second upload) | Now also records `made_for_kids`. |

Validator output is plain text an agent can act on: `OK ...`, or `INVALID` followed by one `- problem`
line per problem with the line number, exit code 2.

## What runs where

| Step | Runs on | Model |
|---|---|---|
| `studio.py plan`, `ping` | Your laptop, Python | FreeLLMAPI at `http://127.0.0.1:31415/v1`, model `auto`. Loopback HTTP, so `allow_remote` stays false. |
| Skills | Claude Desktop in third-party gateway mode (FreeLLMAPI), or Claude Code CLI | Whatever the gateway routes to. |
| `import`, `validate`, `meta`, `channel` | Your laptop, Python | None. Deterministic. |
| `render` | Your laptop: Kokoro on CPU, Remotion with Chromium | None. |
| Upload | Your laptop, Google OAuth in the browser | None. |

With these defaults only the LLM calls (through FreeLLMAPI's providers) and the upload leave the
laptop, and nothing costs money.

### Designed for free models

Free models routed by `auto` vary from call to call and often ignore long instructions. So:

- The planner prompt is short, gives one example line and asks for JSON only.
- Replies are cleaned before parsing: `<think>` blocks, code fences and text around the JSON are dropped.
- Every check lists all problems at once, with line numbers and limits, and the planner sends them
  back to the model (2 retries by default, `--retries` 0 to 5).
- The bridge skills are short numbered steps that end in a command whose output decides what happens
  next. The model is never asked to judge its own work.
- `llm.timeout_seconds` defaults to 120; the FreeLLMAPI example uses 180 because free providers can be slow.
- `llm.max_tokens` caps each `plan` reply (default: 250 per line of the profile's `max_lines`, and at least 4096). Reasoning models spend part of it thinking, so a lower cap can cut the JSON short. `plan` prints every problem it sends back to the model, and saves a reply it could not read to `src/private/plan-debug/attempt-N.txt` (git-ignored).

## Channel data: `~/.claude/youtube/` kept, with repo-local profiles as the source

The vendored skills read `~/.claude/youtube/voice.md`, `swipe.md`, `plan.md` and
`channel-ids.json` from a fixed path, and they stay unmodified. Moving that folder would mean
editing all of them and losing upstream updates. So the folder stays, but it holds only the
**active** channel:

- Each channel's source of truth is `src/private/channels/<id>/profile.json` and `voice.md`
  (git-ignored, backed up with the rest of `src/private/`).
- `studio.py channel --activate` copies that `voice.md` to `~/.claude/youtube/voice.md`, keeps the
  previous file as `voice.md.bak` and writes the channel id to `~/.claude/youtube/ACTIVE_CHANNEL`.
- `swipe.md` and `plan.md` are rewritten by the skills on each run, so they follow the active
  channel. Run `channel --activate` before switching channels.

This keeps several channels (made for kids or not) side by side without touching the vendored code.

## Privacy

- Private channel profiles, art and episodes stay in ignored folders (`src/private/`,
  `scripts/private/`, `public/private/`, `assets/`). The demo and example configs use the placeholder
  cast (`blob`, `bean`). The Pip's Sunny Forest art in `characters/` is public (CC BY 4.0).
- The pre-commit guard still blocks private names in staged text.
- Uploads by the script are private, need `--confirm-upload`, check the authenticated channel ID and
  write a receipt.

## Open risks and unverified points

1. **Unverified:** whether Claude Desktop in third-party gateway mode loads project skills from
   `.claude/skills/` and can run Python. If it cannot, use the core directly (`studio.py plan`) and
   use the skills from Claude Code CLI only.
2. FreeLLMAPI may need an API key (the owner's local launcher sets one). Set `STUDIO_LLM_API_KEY` in
   the shell; never put it in the repository.
3. The vendored skills call `python3`. On Windows that name may open the Microsoft Store instead of
   Python. The bridge skills use `.venv-voice\Scripts\python.exe`; the vendored ones may need
   `python3` on the PATH.
4. Free models write weaker stories. The validator checks shape and limits, not truth, safety or
   quality. Human review of every script and every MP4 stays required, above all for children.
5. The vendored hook rules are written for adult creator channels. For a made-for-kids channel the
   profile's `story_rules` and `voice.md` must say which rules do not apply, as the example does.
6. A line can switch the background, but each character keeps one fixed position for the whole episode.
7. Remotion's licence is not MIT; see the README before commercial use by a larger company.
