# LTX-2.3 MLX Studio

A single-file, zero-dependency web UI for the **LTX-2.3 22B RAM-12GB MLX** video model on Apple Silicon. It wraps the `ltx-2-mlx` command line tool with a local browser interface for text-to-video, image-to-video, video-to-video, storyboard queues, prompt enhancement with Gemma, live hardware telemetry, and FFmpeg merging — all in one Python file using only the standard library.

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-macOS%20Apple%20Silicon-000000.svg?logo=apple)](https://www.apple.com/macos/)
[![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)](#requirements)

> **Status:** experimental tooling built around the `ltx-2-mlx` CLI. The model files and CLI are **not** included in this repository.

---

## Table of contents

- [Screenshots](#screenshots)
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

## Features

- **Text-to-video** generation with distilled, two-stage, two-stages-HQ and one-stage pipelines.
- **Image-to-video (I2V)** with start/end frames, per-frame `strength` and `mode` (`auto`, `replace`, `guide`).
- **Video-to-video (V2V)** with presets (style transfer, relighting, weather, motion extension, detail upscale) and three conditioning strategies: native `--video`, dense keyframes (4/8), and last-frame extension.
- **Storyboard queue** — add, edit, reorder-free multi-segment batches; per-clip duration (0.5–20 s), automatic duration estimation from prompt complexity, per-clip Gemma enhancement, and one-click FFmpeg merge.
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
| **2. Storyboard Queue** | Multi-segment batch with per-clip duration, continuity, enhancement and merge. |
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

1. Open **1b. Identity Anchor & Look** and adjust the anchor to match your characters (hair, clothing, props, art style). Press **🔄 Aplică anchorul la toate clipurile**.
2. In section 2, tune each clip's **Action & Camera** text. The anchor and look block are re-applied automatically.
3. Load your **Start Image** in section 3. It becomes Frame 0 of **Clip #1** in the queue.
4. Check **Extend from Clip #N last frame** on clips 2+ to inherit the previous clip's final frame (last-frame V2V). Strength `0.78–0.85` works well; lower it if the character drifts.
5. Press **▶️ Run Queue**. Completed segments are marked `done`; failures halt the batch.
6. Press **🎬 Merge Completed Clips (FFmpeg)** to concatenate the finished clips into one movie.

> Tip: reuse the same seed across clips (shown in the metadata panel) for extra consistency, and keep segments around 3–6 s to limit drift. A deeper guide, with a complete worked example, is in [`docs/PROMPT_GUIDE.md`](docs/PROMPT_GUIDE.md).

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
