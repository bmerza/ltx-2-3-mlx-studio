# LTX-2.3 MLX Studio

A single-file, zero-dependency web UI for the **LTX-2.3 22B RAM-12GB MLX** video model on Apple Silicon. It wraps the `ltx-2-mlx` command line tool with a local browser interface for text-to-video, image-to-video, video-to-video, **long-form storyboard films**, prompt enhancement with Gemma, live hardware telemetry, and FFmpeg merging — all in one Python file using only the standard library.

> **The headline feature — long videos, not just clips.** The **Storyboard Queue** chains an unlimited number of scenes of variable duration (**0.5–20 s each**) through the previous clip's **last frame** (*extend last frame*). Each new scene literally starts from the exact frame where the previous one ended, so you can assemble **multi-minute, seamless videos** from short LTX generations. Ten ready-made **cinematic templates** get you started instantly.

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-macOS%20Apple%20Silicon-000000.svg?logo=apple)](https://www.apple.com/macos/)
[![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)](#requirements)

> **Status:** experimental tooling built around the `ltx-2-mlx` CLI. The model files and CLI are **not** included in this repository.

---

## Table of contents

- [Screenshots](#screenshots)
- [Long-form video & last-frame chaining](#long-form-video--last-frame-chaining)
- [Cinematic templates](#cinematic-templates)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Quick start](#quick-start)
- [The interface](#the-interface)
- [Storyboard workflow & identity anchor](#storyboard-workflow--identity-anchor)
- [HTTP API](#http-api)
- [Architecture](#architecture)
- [Troubleshooting](#troubleshooting)
- [Project layout](#project-layout)
- [Contributing](#contributing)
- [License](#license)
- [Disclaimer](#disclaimer)

---

## Screenshots

| Main workspace | Storyboard queue |
| --- | --- |
| ![Main workspace](docs/images/overview.png) | ![Storyboard queue](docs/images/storyboard.png) |

| Editable identity anchor | Live telemetry |
| --- | --- |
| ![Identity anchor](docs/images/identity-anchor.png) | ![Telemetry](docs/images/telemetry.png) |

---

## Long-form video & last-frame chaining

LTX generates short clips. The studio turns those clips into **films of any length** by treating the storyboard queue as a chain:

1. **Every scene has its own duration.** Anything from **0.5 s to 20 s**, set independently per clip — a 2-second reaction shot, a 12-second establishing sweep, a 6-second dialogue beat. Mix them freely.
2. **Every scene after the first is chained.** The checkbox **Extend from Clip #N last frame** makes the queue extract the previous clip's final frame with FFmpeg and feed it as Frame 0 of the next clip (V2V `last_frame_extend`, strength `0.78–0.85`). Motion, lighting and composition continue instead of cutting.
3. **There is no hard limit on the number of scenes.** Add as many segments as you need; the total length is simply the sum of the clip durations.
4. **One upload seeds the whole film.** The **Start Image** is used as Frame 0 of *Clip #1* only. Every later clip inherits continuity from the previous clip automatically.
5. **One click merges everything.** **🎬 Merge Completed Clips (FFmpeg)** concatenates the finished segments into a single movie.

**How long can it get?**

| Scenes | Average scene | Resulting film |
| --- | --- | --- |
| 10 | 10 s | ~1 min 40 s |
| 20 | 15 s | ~5 min |
| 40 | 15 s | ~10 min |
| 80 | 15 s | ~20 min |

> Because each scene chains from the previous last frame, the joins are invisible: the model continues the *same* shot rather than starting a new one. Keep segments around 3–8 s for the most stable identity, and reuse the same seed for maximum consistency.

### Recommended loop

1. Load a **Start Image** (or skip it for pure text-to-video).
2. Pick a **cinematic template** (below) or add your own segments.
3. Set per-clip durations; leave **Extend from Clip #N last frame** checked on every clip after the first.
4. **Run Queue**, then **Merge Completed Clips**.

---

## Cinematic templates

Section **2. Storyboard Queue** ships with ten ready-made multi-shot sequences. Pick one from **🎬 Cinematic Template → Load Template**; it replaces the queue with fully composed clips (identity anchor + action + look), correct durations, and last-frame links already enabled on every clip after the first. Edit any line afterwards.

| Template | Shots | Built-in length | Arc |
| --- | --- | --- | --- |
| **Three-Act Short Film** | 3 | ~26 s | Establish → Confront → Resolve |
| **Hero's Journey** | 5 | ~34 s | Ordinary World → Call to Adventure → Crossing the Threshold → Ordeal → Return |
| **Product Commercial** | 4 | ~19 s | Teaser → Macro Detail → Hero Shot → Call to Action |
| **Documentary Montage** | 4 | ~27 s | Establishing → Subject Portrait → Detail Cutaway → Pull-back |
| **Music Video Beat Montage** | 4 | ~22 s | Verse → Build → Chorus → Drop |
| **Horror Slow-Burn** | 4 | ~28 s | Calm → Unease → Reveal → Chase |
| **Travel Postcard** | 4 | ~27 s | Arrival → Explore → Golden Hour → Farewell |
| **Action Chase** | 4 | ~24 s | Setup → Pursuit → Obstacle → Escape |
| **Romance Meet-Cute** | 4 | ~27 s | Glance → Approach → Connection → Parting |
| **Nature Timelapse Epic** | 4 | ~26 s | Dawn → Day → Storm → Dusk |

*Built-in length* is the sum of the template's starting durations. Every clip can be stretched to 20 s and you can append as many extra segments as you like, so each template is a starting point for a much longer film.

---

## Features

- **Text-to-video** generation with distilled, two-stage, two-stages-HQ and one-stage pipelines.
- **Image-to-video (I2V)** with start/end frames, per-frame `strength` and `mode` (`auto`, `replace`, `guide`).
- **Video-to-video (V2V)** with presets (style transfer, relighting, weather, motion extension, detail upscale) and three conditioning strategies: native `--video`, dense keyframes (4/8), and last-frame extension.
- **Long-form storyboard films** — an unlimited number of scenes, each **0.5–20 s** and independently timed, chained end-to-start through **extend last frame**, with automatic duration estimation from prompt complexity, per-clip Gemma enhancement, and one-click FFmpeg merge. Build 5-, 10- or 20-minute videos from short clips.
- **10 cinematic templates** — Three-Act, Hero's Journey, Product Commercial, Documentary, Music Video, Horror, Travel, Action Chase, Romance and Nature Epic, each loading a ready-to-run multi-shot sequence.
- **Editable identity anchor** — a fixed character/style block prepended automatically to every queue clip, so faces, wardrobe and props stay consistent across shots. Includes a matching *look/lighting* block.
- **Prompt assistant** — Gemma-powered prompt enhancement, plus a bold-word synonym picker.
- **Start image for the queue** — the uploaded start frame is used as Frame 0 of the first storyboard segment automatically.
- **Live Apple Silicon telemetry** — CPU/GPU load, unified memory and swap, die temperature, fan RPM and system power (via `macmon` / `smctemp` / IOKit, with graceful fallbacks).
- **Reproducibility** — every clip gets a seed, a matching `.json` preset, and embedded MP4 metadata.
- **Portable** — paths, host and port are configurable through environment variables; output falls back to a local folder when the configured volume is missing.

## Requirements

| Component | Notes |
| --- | --- |
| macOS on Apple Silicon | M1/M2/M3/M4. Unified memory. 16 GB is the practical minimum for the `--low-ram` path; 24 GB+ is more comfortable. |
| Python 3.10+ | Uses only the standard library — no `pip install` required. |
| [`ltx-2-mlx`](https://github.com/) CLI | A working install of the LTX-2 MLX inference CLI. The studio calls it as a subprocess. |
| LTX-2.3 model weights | e.g. `baa-ai/LTX-2.3-22B-RAM-12GB-MLX`, downloaded separately. |
| `ffmpeg` / `ffprobe` | Required for merging clips, extracting frames and writing MP4 metadata. `brew install ffmpeg`. |
| `macmon`, `smctemp` *(optional)* | Better temperature/fan/power readings. Without them the UI falls back to IOKit/`ioreg`. |

## Installation

```bash
git clone https://github.com/bmerza/ltx-2-3-mlx-studio.git
cd ltx-2-3-mlx-studio

# optional: point the studio at your own install
export LTX_MODEL_DIR="$HOME/LTX/LTX-2.3-12GB"
export LTX_BIN="$HOME/LTX/ltx-2-mlx/.venv/bin/ltx-2-mlx"
export LTX_WORK_DIR="$HOME/LTX/ltx-2-mlx"
export LTX_OUTPUT_DIR="$HOME/LTX/outputs"

python3 web_3.py
```

The UI opens at <http://127.0.0.1:7860>.

## Configuration

All settings are environment variables read at startup.

| Variable | Default | Description |
| --- | --- | --- |
| `LTX_MODEL_DIR` | `/Volumes/ComfyUI/LTX/LTX-2.3-12GB` | Path to the model weights passed as `--model`. |
| `LTX_BIN` | `/Volumes/ComfyUI/LTX/ltx-2-mlx/.venv/bin/ltx-2-mlx` | The `ltx-2-mlx` executable. |
| `LTX_WORK_DIR` | `/Volumes/ComfyUI/LTX/ltx-2-mlx` | Working directory for the CLI subprocess. |
| `LTX_OUTPUT_DIR` | `/Volumes/ComfyUI/LTX/outputs` | Where MP4s and metadata JSON are written. Falls back to `./outputs` if not writable. |
| `LTX_STUDIO_HOST` | `127.0.0.1` | HTTP bind address. Keep it on localhost unless you know what you are doing. |
| `LTX_STUDIO_PORT` | `7860` | HTTP port. |
| `LTX_STUDIO_OPEN_BROWSER` | `1` | Set to `0`/`false` to stop auto-opening the browser (useful for servers/screenshots). |

The CLI capabilities (`--video` vs. keyframe fallback, `--no-audio`) are detected automatically at startup from `ltx-2-mlx generate --help`.

## Quick start

1. Start the studio and open <http://127.0.0.1:7860>.
2. In **4. Pipeline, Resolution & Duration**, pick a pipeline and a modest working resolution (e.g. `768 × 448`), set `24` FPS and a duration.
3. Type a prompt in **1. Prompt & Gemma Prompt Enhancer** and press **🚀 Generate Single Clip**.
4. Watch progress in **Live Execution Logs**; the finished clip appears in the player and `LTX_OUTPUT_DIR`.
5. For multi-shot sequences, use the **Storyboard Queue** (section 2) — see the workflow below.

## The interface

| Section | Purpose |
| --- | --- |
| **1. Prompt & Gemma prompt enhancer** | Main prompt, enhancement, bold-word synonym picker, negative prompt. |
| **1b. Identity Anchor & Look** | Editable, fixed blocks prepended to every queue clip. |
| **2. Storyboard Queue** | Long-form chained scenes, 10 cinematic templates, per-clip duration, last-frame continuity, enhancement and merge. |
| **3. Image- & Video-to-Video** | Start/end frames, V2V presets, last-output extension. |
| **4. Pipeline, Resolution, FPS & Duration** | Sampling pipeline, resolution presets, FPS, frame count, seed, steps, tiling, flags. |
| **Right column** | Live telemetry and execution logs. |

The **Computed Frames** field always snaps to the valid `8k + 1` LTX frame count. FPS is clamped to 12–50 and duration to 0.5–20 s.

## Storyboard workflow & identity anchor

The storyboard queue keeps a *fixed* description of your characters (the **identity anchor**) and varies only the action/camera text per clip.

**Prompt structure used by the queue:**

```text
[IDENTITY ANCHOR — FIX]:
<identical in every clip>

[ACTION & CAMERA — VARIABIL PER CLIP]:
<what happens + camera movement for this clip>

[LIGHTING & LOOK — CONSISTENT]:
<identical in every clip>
```

1. *(Optional)* Pick a **🎬 Cinematic Template** and press **Load Template** to start from a ready-made 3–5 shot sequence.
2. Open **1b. Identity Anchor & Look** and adjust the anchor to match your characters (hair, clothing, props, art style). Press **🔄 Apply Anchor to All Clips**.
3. In section 2, tune each clip's **Action & Camera** text. The anchor and look block are re-applied automatically.
4. Add or remove segments to reach the film length you want — there is no limit — and set each clip between **0.5 and 20 s**.
5. Load your **Start Image** in section 3. It becomes Frame 0 of **Clip #1** only; later clips inherit continuity from the previous clip.
6. Leave **Extend from Clip #N last frame** checked on clips 2+ so every scene starts from the previous scene's final frame (last-frame V2V). Strength `0.78–0.85` works well; lower it if the character drifts.
7. Press **▶️ Run Queue**. Completed segments are marked `done`; failures halt the batch.
8. Press **🎬 Merge Completed Clips (FFmpeg)** to concatenate the finished clips into one long movie.

> Tip: reuse the same seed across clips (shown in the metadata panel) for extra consistency, and keep segments around 3–8 s to limit drift while still allowing multi-minute films. A deeper guide, with a complete worked example, is in [`docs/PROMPT_GUIDE.md`](docs/PROMPT_GUIDE.md).

## HTTP API

| Method | Path | Body | Description |
| --- | --- | --- | --- |
| `GET` | `/` | — | The single-page UI. |
| `GET` | `/status` | — | Running state, queue items, logs, last output, hardware stats. |
| `GET` | `/outputs/<file>` | — | Serves a generated MP4. |
| `POST` | `/highlight` | `{"prompt": str}` | Wraps changeable words in `**bold**`. |
| `POST` | `/enhance` | `{"prompt": str, "mode": "t2v"\|"i2v"}` | Runs Gemma prompt enhancement. |
| `POST` | `/generate` | settings object | Starts a single generation. |
| `POST` | `/queue/start` | `{"items": [...], "settings": {...}}` | Starts the storyboard queue. |
| `POST` | `/queue/merge` | `{"files": [str, ...]}` | Concatenates clips with FFmpeg. |
| `POST` | `/stop` | — | Terminates the current subprocess and requests queue stop. |

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full request/queue lifecycle.

## Architecture

There is no framework and no database. A `ThreadingHTTPServer` serves a static HTML/JS string, exposes a small JSON API, and background threads run subprocesses. Shared state lives in a single `STATE` dict guarded by a `threading.Lock`.

```mermaid
flowchart LR
    Browser["Browser UI<br/>(HTML + JS)"] -- POST JSON --> HTTP["ThreadingHTTPServer<br/>StudioHandler"]
    HTTP -- /generate --> Single["run_single_worker"]
    HTTP -- /queue/start --> Queue["run_queue_worker"]
    HTTP -- /queue/merge --> Merge["merge_videos_worker"]
    Single --> Exec["execute_single_generation"]
    Queue --> Exec
    Exec -- subprocess --> CLI["ltx-2-mlx generate"]
    Exec -- ffmpeg --> Meta["MP4 metadata"]
    Merge -- ffmpeg concat --> Out["Merged MP4"]
    CLI --> OutFiles[("LTX_OUTPUT_DIR")]
    Browser -- GET /status --> HTTP
    HTTP -- reads STATE --> Browser
```

Full design notes: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `ltx-2-mlx: command not found` | Set `LTX_BIN` to the CLI inside its virtualenv. |
| Model not found | Set `LTX_MODEL_DIR` to the downloaded weights. |
| Merge fails | Install `ffmpeg` and make sure all clips share the same codec/resolution. |
| `OSError` on startup writing outputs | The configured volume is not mounted; the app falls back to `./outputs`, or set `LTX_OUTPUT_DIR`. |
| Buttons do nothing | Hard-reload the page (`Cmd+Shift+R`) after updating the script; the HTML is generated at startup. |
| Temperature/fan shows `N/A` | Install `macmon` or `smctemp` for better sensors. |
| Very slow / swap thrashing | Lower resolution, enable `--low-ram`, disable audio, and use tiling. |

## Project layout

```text
.
├── web_3.py              # entire application (server + embedded UI)
├── README.md
├── LICENSE               # GNU GPL v3
├── CONTRIBUTING.md
├── .gitignore
└── docs/
    ├── ARCHITECTURE.md
    └── images/           # screenshots used in the README
```

## Contributing

Contributions are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md). Bug reports should include the macOS version, chip, RAM, the exact prompt/settings, and the relevant log excerpt.

## License

This project is licensed under the **GNU General Public License v3.0**. See [`LICENSE`](LICENSE) for the full text.

## Disclaimer

This is an independent wrapper around the `ltx-2-mlx` tool and the LTX-2.3 model. It is not affiliated with or endorsed by the model authors. Follow the model's license and acceptable-use policy, and make sure you have rights to any images or videos you use as conditioning inputs.
