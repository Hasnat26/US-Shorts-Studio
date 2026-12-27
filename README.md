<a id="top"></a>

<div align="center">

<img src="docs/media/hero.webp" alt="US Shorts Studio, home of Pip's Sunny Forest: Pip, Mimi, Tito, Bruno, Grandma Owl and Ducky on a watercolour meadow" width="100%">

<h3>A Remotion toolkit for watercolour-style vertical stories, animated entirely in code.</h3>

[![Code: MIT](https://img.shields.io/badge/code-MIT-25324b?style=flat-square)](LICENSE)
[![Characters: CC BY 4.0](https://img.shields.io/badge/characters-CC%20BY%204.0-ef9f27?style=flat-square)](characters/LICENSE)
[![Remotion 4](https://img.shields.io/badge/Remotion-4-6c4df6?style=flat-square)](https://www.remotion.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178c6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776ab?style=flat-square&logo=python&logoColor=white)](requirements-voice.txt)
[![Output: 1080 × 1920](https://img.shields.io/badge/output-1080%20%C3%97%201920-3f7d4e?style=flat-square)](#what-it-does)

**[Demo](#demo)** &nbsp;·&nbsp; **[What it does](#what-it-does)** &nbsp;·&nbsp; **[How it works](#how-it-works)** &nbsp;·&nbsp; **[Run locally](#run-locally)** &nbsp;·&nbsp; **[Characters](#the-cast)** &nbsp;·&nbsp; **[Your own characters](#your-own-characters-and-episodes)** &nbsp;·&nbsp; **[Licences](#licences-and-credits)**

</div>

<br>

## Demo

Clips rendered with this studio. Each shows one character taking their turn.

<table align="center">
<tr>
<td align="center" width="33%"><img src="docs/media/pip.gif" width="250" alt="Pip the bunny says: Look at my muddy hands"><br><b>Pip</b><br><sub>“Look at my muddy hands”</sub></td>
<td align="center" width="33%"><img src="docs/media/mimi.gif" width="250" alt="Mimi the chick says: Wash hands first"><br><b>Mimi</b><br><sub>“Wash hands first”</sub></td>
<td align="center" width="33%"><img src="docs/media/tito.gif" width="250" alt="Tito the turtle cheers: Sparkly clean hands"><br><b>Tito</b><br><sub>“Sparkly clean hands”</sub></td>
</tr>
</table>

<div align="center">

**Published Shorts**

[![YouTube: Wash Your Hands Before You Eat!](https://img.shields.io/badge/YouTube-Wash%20Your%20Hands%20Before%20You%20Eat!-ff0000?style=for-the-badge&logo=youtube&logoColor=white)](https://youtube.com/shorts/nTgex2bJYLs)
[![YouTube: How Do Plants Drink Water?](https://img.shields.io/badge/YouTube-How%20Do%20Plants%20Drink%20Water%3F-ff0000?style=for-the-badge&logo=youtube&logoColor=white)](https://youtube.com/shorts/ROgVwkcjRnA)

</div>

## What it does

2D watercolour-style vertical Shorts (1080 × 1920): painted cut-out puppets with a face rig, a keyframed camera, big captions and a YouTube Shorts safe-zone overlay. Local tools only, with no paid APIs.

<table>
<tr>
<td width="33%" valign="top"><b>Talking puppets</b><br><sub>Painted cut-outs that blink, and open their mouth or beak with the loudness of the voice. Pose-swap characters switch between painted poses and faces.</sub></td>
<td width="33%" valign="top"><b>A camera that acts</b><br><sub>Keyframed zoom and focus with easing over a painting taller than the frame, plus <code>pulse</code>, <code>bump</code> and <code>shake</code> helpers.</sub></td>
<td width="33%" valign="top"><b>Watercolour in code</b><br><sub>SVG filters for wobbly, pooled, rimmed edges, with washes, blobs, flowers, clouds and paper.</sub></td>
</tr>
<tr>
<td valign="top"><b>Made for Shorts</b><br><sub>Big rounded captions centred in the safe area, and an overlay that tints what the Shorts UI covers.</sub></td>
<td valign="top"><b>Local voice</b><br><sub>Kokoro-82M on the CPU writes the narration and a timeline with per-frame mouth envelopes.</sub></td>
<td valign="top"><b>Checked before upload</b><br><sub>Frames pulled from the final MP4 with the unsafe zones drawn in, tiled into one contact sheet.</sub></td>
</tr>
</table>

<details>
<summary><b>Every piece, file by file</b></summary>
<br>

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
| Private upload | `scripts/youtube_private_upload.py` | Optional YouTube Data API upload (private unless `--privacy public`), after `--confirm-upload`. `make-video.ps1` runs topic to upload, asking first. |


</details>

## How it works

The current studio renders vertical video locally with Remotion and generates optional narration with Kokoro. The public demo works with a pre-made timeline. The finished Pip's Sunny Forest art is public in `characters/`; private episodes and private art stay outside Git.

```mermaid
flowchart TD
    S(["Episode script"]) --> V(["Kokoro voice script"])
    V --> A(["Narration WAV"])
    V --> T(["Frame timeline and captions"])
    T --> R(["Remotion scene renderer"])
    P(["Character art and props"]) --> R
    A --> R
    R --> O(["Vertical MP4"])
    O --> Q(["Frame and safe-zone checks"])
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
flowchart LR
    L(["LLM, local or configured"]) --> S(["Review script"])
    S --> V(["Kokoro audio + timeline"])
    V --> R(["Remotion Story"])
    R --> Q(["Review MP4 + frames"])
    Q --> Y(["Private upload, optional"])
    classDef local fill:#166534,stroke:#86efac,color:#fff
    classDef optional fill:#92400e,stroke:#fcd34d,color:#fff
    class S,V,R,Q local
    class L,Y optional
```


To make a video from a browser page instead of the terminal (topic, review the lines, render, play), see [Studio web page](docs/STUDIO-WEB.md).

The default cast is a demo; before publishing, use your own characters or the CC BY 4.0 cast (with credit).

### Guides

| Guide | What it covers |
|---|---|
| [Pipeline](docs/PIPELINE.md) | The exact path from story to a public Short |
| [Architecture](docs/ARCHITECTURE.md) | How the vendored YouTube skills, the two bridge skills, channel profiles and the studio core fit together |
| [Independent studio setup](docs/STUDIO-WORKFLOW.md) | Windows commands, private cast configuration, free API caveats and YouTube OAuth |
| [Studio web page](docs/STUDIO-WEB.md) | Making a video from a browser page: topic, review the lines, render, play |
| [Pose-swap characters](docs/POSE-RIG.md) | Cutting your own pose and face sheets into a talking character |
| [Backgrounds per line](docs/BACKGROUNDS.md) | Moving a video between painted places |

## Run locally

Requires Node 18+ and ffmpeg (ffmpeg is only needed for the frame checks).

```bash
npm install
npm run render:demo        # paints the Stills to public/demo/, then renders out/demo.mp4
npm run studio             # open Remotion Studio to scrub the demo
```

**Check the safe zone**

```bash
npx remotion render Demo out/demo-safe.mp4 --props='{"safeZone":true}'
python scripts/check_frames.py out/demo.mp4 out/check 0.3 2.5 5.0   # needs Pillow
```

**Add a voice (optional, Python 3.12)**

The demo ships with a pre-made, silent `src/demo/timeline.json`, so it renders without any voice setup. To voice it:

```bash
python -m venv .venv-voice
.venv-voice/Scripts/python -m pip install -r requirements-voice.txt --extra-index-url https://download.pytorch.org/whl/cpu
.venv-voice/Scripts/python scripts/make_episode_audio.py src/demo
```

On macOS or Linux, use `.venv-voice/bin/python` instead. The voice script rewrites `timeline.json` with real timings and sets `audio`, and the demo then plays `public/demo/narration.wav`.

**Run the checks**

The image tests are skipped unless `requirements-art.txt` is installed in the Python you use.

```bash
python -m unittest discover -s test_studio
npm run typecheck
```

## The cast

[`characters/`](characters/) holds the six characters of the *Pip's Sunny Forest* children's channel,
created by Md. Abul Hasnat. Their art is free to use under **CC BY 4.0**, commercially too, as long as you credit the creator.

<table>
<tr>
<td align="center" valign="top" width="16%"><a href="characters/pip/"><img src="docs/media/cast/pip.webp" height="120" alt="Pip"></a><br><b>Pip</b><br><sub>cream-white bunny in blue denim overalls, the lead</sub></td>
<td align="center" valign="top" width="16%"><a href="characters/mimi/"><img src="docs/media/cast/mimi.webp" height="120" alt="Mimi"></a><br><b>Mimi</b><br><sub>small yellow bird, always mid-flap</sub></td>
<td align="center" valign="top" width="16%"><a href="characters/tito/"><img src="docs/media/cast/tito.webp" height="120" alt="Tito"></a><br><b>Tito</b><br><sub>green turtle with a mosaic shell</sub></td>
<td align="center" valign="top" width="16%"><a href="characters/bruno/"><img src="docs/media/cast/bruno.webp" height="120" alt="Bruno"></a><br><b>Bruno</b><br><sub>baby brown bear in a blue star-and-cloud pyjama shirt</sub></td>
<td align="center" valign="top" width="16%"><a href="characters/grandma-owl/"><img src="docs/media/cast/grandma-owl.webp" height="120" alt="Grandma Owl"></a><br><b>Grandma Owl</b><br><sub>brown-speckled owl with gold spectacles</sub></td>
<td align="center" valign="top" width="16%"><a href="characters/ducky/"><img src="docs/media/cast/ducky.webp" height="120" alt="Ducky"></a><br><b>Ducky</b><br><sub>tiny yellow duckling</sub></td>
</tr>
</table>

Pose sheets exist for some of them; so far only Pip has a finished pose rig. The [character bible](characters/CHARACTER_BIBLE.md) says how each one looks, sounds and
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


---

<div align="center">
<sub>Pip's Sunny Forest characters by Md. Abul Hasnat, CC BY 4.0 &nbsp;·&nbsp; Code under the MIT licence &nbsp;·&nbsp; <a href="#top">Back to top</a></sub>
</div>
