<div align="center">

<img src="docs/cover.svg" alt="US Shorts Studio: code-driven watercolour animation for vertical videos" width="100%">

# US Shorts Studio

**A Remotion toolkit for watercolour-style vertical stories, animated entirely in code.**

[![Code: MIT](https://img.shields.io/badge/Code-MIT-25324b?style=for-the-badge)](LICENSE)
[![Characters: CC BY 4.0](https://img.shields.io/badge/Characters-CC%20BY%204.0-ef9f27?style=for-the-badge)](characters/LICENSE)
[![Remotion](https://img.shields.io/badge/Remotion-Video%20framework-6c4df6?style=for-the-badge)](https://www.remotion.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-React%20components-3178c6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)

[Demo](#demo) · [What it does](#what-it-does) · [Run locally](#how-to-run) · [Characters](#the-pips-sunny-forest-characters) · [Your own characters](#your-own-characters-and-episodes) · [Licences](#licences-and-credits)

</div>

2D watercolour-style vertical Shorts (1080 × 1920): painted cut-out puppets with a face rig, a keyframed camera, big captions and a YouTube Shorts safe-zone overlay. Local tools only, with no paid APIs.

---

## Demo

Clips rendered with this studio. Each shows one character taking their turn.

<table>
<tr><th>Pip</th><th>Mimi</th><th>Tito</th></tr>
<tr>
<td><img src="docs/media/pip.gif" width="270" alt="Pip the bunny says: Look at my muddy hands"></td>
<td><img src="docs/media/mimi.gif" width="270" alt="Mimi the chick says: Wash hands first"></td>
<td><img src="docs/media/tito.gif" width="270" alt="Tito the turtle cheers: Sparkly clean hands"></td>
</tr>
</table>

Published Shorts: [Wash Your Hands Before You Eat!](https://youtube.com/shorts/nTgex2bJYLs) · [How Do Plants Drink Water?](https://youtube.com/shorts/ROgVwkcjRnA)

## System architecture

The current studio renders vertical video locally with Remotion and generates optional narration with Kokoro. The public demo works with a pre-made timeline. The finished Pip's Sunny Forest art is public in `characters/`; private episodes and private art stay outside Git.

```mermaid
flowchart TD
    S["Episode script"] --> V["Kokoro voice script"]
    V --> A["Narration WAV"]
    V --> T["Frame timeline and captions"]
    T --> R["Remotion scene renderer"]
    P["Character art and props"] --> R
    A --> R
    R --> O["Vertical MP4"]
    O --> Q["Frame and safe-zone checks"]
    classDef input fill:#0e7490,stroke:#67e8f9,color:#fff
    classDef process fill:#166534,stroke:#86efac,color:#fff
    classDef output fill:#6b21a8,stroke:#d8b4fe,color:#fff
    class S,P input
    class V,R,Q process
    class A,T,O output
```

### Independent studio workflow

The optional standalone CLI plans an original episode using an OpenAI-compatible LLM endpoint, voices it locally with Kokoro, and renders it with Remotion. Claude Desktop can help edit or review scripts, but the CLI runs without a Claude or ChatGPT subscription. A local MCP adapter remains a possible future integration. No Vertex AI API is required.

```mermaid
flowchart TD
    L["Local or explicitly configured LLM"] --> S["Review episode script"]
    S --> V["Kokoro audio and timeline"]
    V --> R["Remotion Story renderer"]
    R --> Q["Review MP4 and frame checks"]
    Q --> Y["Optional private YouTube upload"]
    classDef local fill:#166534,stroke:#86efac,color:#fff
    classDef optional fill:#92400e,stroke:#fcd34d,color:#fff
    class S,V,R,Q local
    class L,Y optional
```

To make a video from a browser page instead of the terminal (topic, review the lines, render, play), see [Studio web page](docs/STUDIO-WEB.md).

See [Pipeline](docs/PIPELINE.md) for the exact path from story to a public Short, [Architecture](docs/ARCHITECTURE.md) for how the vendored YouTube skills, the two bridge skills, channel profiles and the studio core fit together, [Independent studio setup](docs/STUDIO-WORKFLOW.md) for Windows commands, private cast configuration, free API caveats and YouTube OAuth, and [Pose-swap characters](docs/POSE-RIG.md) for cutting your own pose and face sheets into a talking character, and [Backgrounds per line](docs/BACKGROUNDS.md) for moving a video between painted places. The default cast is a demo; before publishing, use your own characters or the CC BY 4.0 cast (with credit).

## What it does

| Piece | File | What it gives you |
|---|---|---|
| Puppet rig | `src/components/Puppet.tsx` | A painted PNG cut-out placed by its feet. It has painted eyelids for blinking, a mouth or beak opening driven by the voice-loudness envelope, squash and stretch, tilt, flip, and optional wing layers that flap around a pivot. |
| Camera | `src/lib/camera.ts` | Keyframes `[frame, zoom, focusX, focusY]` with easing, over a painting that can be taller than the frame. The focus is clamped so the view never shows past the painting's edges. It also has `pulse`, `bump` and `shake` helpers for acting in code. |
| Watercolour kit | `src/components/watercolor.tsx` | SVG filters for wobbly, pooled, rimmed edges, plus `Wash`, `Blob`, `Flower`, `Cloud` and `Paper`. Backgrounds and props are rendered once to PNG as Stills, because the filters are too heavy to run every frame. |
| Captions | `src/components/Caption.tsx` | Big rounded captions centred in the safe area. Words wrapped in `*stars*` are highlighted. |
| Safe-zone overlay | `src/components/SafeZone.tsx` | `SAFE = {right: 918, bottom: 1440}`. Render with `--props='{"safeZone":true}'` to tint the areas that the Shorts UI covers. |
| Effects | `src/components/Sparkles.tsx` | Painted sparkle bursts and pop-in number badges. |
| Timeline helpers | `src/lib/episode.ts`, `src/lib/motion.ts` | Line lookup, mouth envelopes and caption lists from `timeline.json`, plus eased tweens, natural blinks, idle bob and hops. |
| Voice | `scripts/make_episode_audio.py`, `scripts/voices_example.py` | Voices a scene's `script.json` with Kokoro-82M on the CPU and trims silences. Writes `narration.wav` and a `timeline.json` with per-frame mouth envelopes. It also makes a procedural thunder sound, `"sfx:thunder"`. |
| Frame check | `scripts/check_frames.py`, `scripts/contact_sheet.py` | Pulls frames from the final MP4 with the unsafe zones drawn in, and tiles them into one sheet. |
| Cut-outs | `scripts/cutout.py` | Cuts a character out of a painted image with rembg (BiRefNet), keeping the soft edges, and writes a check sheet. |
| Studio CLI | `scripts/studio.py` | `plan` (LLM) or `import` a script, then `validate`, `meta` and `render` it; also `recast`, `ping` and `channel`. |
| Story renderer | `src/studio/Story.tsx` | Draws an episode from its timeline: cast, captions and a camera that eases to the speaker. |
| Pose-swap characters | `scripts/sheet_cut.py`, `scripts/face_rig.py`, `src/components/PosePuppet.tsx` | Cuts painted pose and face sheets into a talking, blinking character. See [Pose-swap characters](docs/POSE-RIG.md). |
| Private upload | `scripts/youtube_private_upload.py` | Optional YouTube Data API upload, private only, after `--confirm-upload`. |

## How to run

Requires Node 18+ and ffmpeg (ffmpeg is only needed for the frame checks).

```bash
npm install
npm run render:demo        # paints the Stills to public/demo/, then renders out/demo.mp4
npm run studio             # open Remotion Studio to scrub the demo
```

To check the safe zone:

```bash
npx remotion render Demo out/demo-safe.mp4 --props='{"safeZone":true}'
python scripts/check_frames.py out/demo.mp4 out/check 0.3 2.5 5.0   # needs Pillow
```

The demo ships with a pre-made, silent `src/demo/timeline.json`, so it renders without any voice setup. To voice it (optional, Python 3.12):

```bash
python -m venv .venv-voice
.venv-voice/Scripts/python -m pip install -r requirements-voice.txt --extra-index-url https://download.pytorch.org/whl/cpu
.venv-voice/Scripts/python scripts/make_episode_audio.py src/demo
```

On macOS or Linux, use `.venv-voice/bin/python` instead. The voice script rewrites `timeline.json` with real timings and sets `audio`, and the demo then plays `public/demo/narration.wav`.

To run the checks (the image tests are skipped unless `requirements-art.txt` is installed in the Python you use):

```bash
python -m unittest discover -s test_studio
npm run typecheck
```

## The Pip's Sunny Forest characters

[`characters/`](characters/) holds the six characters of the *Pip's Sunny Forest* children's channel,
created by Md. Abul Hasnat: Pip, Mimi, Bruno, Tito, Grandma Owl and Ducky. Their art is free to
use under **CC BY 4.0** (pose sheets exist for some of them; so far only Pip has a finished pose rig), commercially too, as long as you credit
the creator. The [character bible](characters/CHARACTER_BIBLE.md) says how each one looks, sounds and
behaves, and [characters/README.md](characters/README.md) gives the exact credit line.

To animate one with this renderer, point a cast entry at its rig, for example
`"rig": {"pose_rig": "characters/pip/cut/rig.json"}` (see [Pose-swap characters](docs/POSE-RIG.md)).

## Your own characters and episodes

Keep your own cast and stories in `src/private/` and `scripts/private/`. Both are git-ignored, so they are never published.

- `src/private/index.ts` registers a Root that includes the public demo plus your episodes. Run it with `npm run studio:private`.
- `scripts/private/voices.py` holds your voice table. When it exists, `make_episode_audio.py` uses it instead of `voices_example.py`.
- Painted cut-outs go under `public/` (for the studio, `public/private/`) and source art and pose rigs in `assets/`. Both are ignored, too.

### Pre-commit guard

`.githooks/pre-commit` runs `scripts/check_private.mjs` before every commit. `npm install` switches it on by setting `core.hooksPath`; you can also run it yourself with `npm run check:private`. The guard refuses a commit that stages any of the following:

- anything under `src/private/`, `scripts/private/`, `assets/characters/` or `output/`
- `CHARACTER_*` files outside the public `characters/` folder, and `STORY_BACKLOG*` or `EPISODE_LOG*` files anywhere
- a `v1` folder, `*-check.png` or `calibration.png` inside `characters/`
- `*.mp4` files
- text containing a private character or channel name

The names are stored only as short SHA-256 hashes, so the guard itself does not reveal them. Edit the two hash sets in the script to protect your own names. It still checks files that were force-added with `git add -f`.

## Licences and credits

This repository has two licences:

- **Code** (everything outside `characters/`): the **MIT licence**, see [`LICENSE`](LICENSE).
- **Characters** (`characters/`): the Pip's Sunny Forest characters by Md. Abul Hasnat, **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)**, see [`characters/LICENSE`](characters/LICENSE). Credit line: *Pip's Sunny Forest characters by Md. Abul Hasnat, CC BY 4.0 — https://github.com/Hasnat26/US-Shorts-Studio*. The licence does not cover the channel's name or logo beyond the credit line.

The code depends on, but does not include, the following:

- **[Remotion](https://www.remotion.dev)**: the video framework. **Remotion is not MIT and not open source; it is source-available under the [Remotion License](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md).** It is free for individuals, for for-profit organisations with up to 3 employees, for non-profits, and for evaluation. Larger companies need a paid company licence, and each person or company that runs this project needs the right licence for themselves. The MIT licence here covers only this repository's own code and grants no rights in Remotion. Checked against Remotion's LICENSE.md and licence FAQ on 2026-12-08; see their [licence page](https://www.remotion.dev/docs/license) for the current terms.
- **[Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M)** by hexgrad: text-to-speech model and `kokoro` package, **Apache-2.0**. Used only by the optional voice script.
- **[rembg](https://github.com/danielgatis/rembg)** by Daniel Gatis: background removal, **MIT**. Its default model here is [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) (MIT). Used only by `scripts/cutout.py`.
- React (MIT), TypeScript (Apache-2.0), PyTorch (BSD-style), NumPy (BSD), SciPy (BSD), misaki (Apache-2.0), the Google API client libraries (Apache-2.0), Pillow (MIT-CMU), soundfile (BSD) and ffmpeg (LGPL/GPL; run as an external tool).

The placeholder characters, star and meadow are drawn in code in `src/demo/Art.tsx` and are covered by this repository's MIT licence.
