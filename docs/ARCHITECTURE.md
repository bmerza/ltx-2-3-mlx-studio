# Architecture

LTX-2.3 MLX Studio is deliberately a **single-file application**. `web_3.py` contains the HTTP server, the embedded single-page UI, the generation orchestration and the local telemetry probes. The only dependencies are the Python standard library, the `ltx-2-mlx` CLI and `ffmpeg`.

## Design goals

1. **One file to run** — copy `web_3.py` next to a working LTX install and start it.
2. **No build step** — the UI is a Python string with CSS and vanilla JavaScript; no bundler, no `node_modules`.
3. **Local-first** — binds to `127.0.0.1`, keeps state in memory, never phones home.
4. **Observable** — the same state that drives the UI (logs, queue, metadata) is exposed through `/status`.
5. **Reproducible** — every generation records its seed and full CLI command.

## Process model

```mermaid
flowchart TB
    subgraph Main["Main thread"]
        SRV["ThreadingHTTPServer<br/>StudioHandler"]
    end
    subgraph Workers["Daemon threads"]
        SW["run_single_worker"]
        QW["run_queue_worker"]
        MW["merge_videos_worker"]
        EW["run_enhance_worker<br/>(synchronous, in request)"]
    end
    subgraph Children["Child processes"]
        LTX["ltx-2-mlx generate"]
        FF["ffmpeg / ffprobe"]
    end
    SRV -- thread --> SW
    SRV -- thread --> QW
    SRV -- thread --> MW
    SRV -- inline --> EW
    SW --> LTX
    QW --> LTX
    SW --> FF
    QW --> FF
    MW --> FF
    EW --> LTX
```

- `StudioHandler` is a `BaseHTTPRequestHandler`. Every HTTP request gets its own thread from `ThreadingHTTPServer`.
- Generation and merge requests spawn **daemon threads** so the HTTP response returns immediately.
- Prompt enhancement (`/enhance`) runs **inline** in the request thread because the UI awaits it.
- Only one generation can run at a time. `/generate` and `/queue/start` return HTTP `409` when `STATE["running"]` or `STATE["queue_running"]` is already set.
- The active subprocess handle is stored in the global `CURRENT_PROC`; `/stop` calls `terminate()` and sets `queue_stop_requested`.

## Shared state

All mutable state is a single dictionary guarded by `LOCK`:

| Key | Type | Meaning |
| --- | --- | --- |
| `running` | bool | A single generation subprocess is active. |
| `enhancing` | bool | Gemma enhancement is running. |
| `queue_running` | bool | The storyboard worker is active. |
| `queue_stop_requested` | bool | Cooperative cancellation flag for the queue. |
| `queue_items` | list | Per-clip state: prompt, duration, status, output path, URL. |
| `queue_current_idx` | int | Index of the clip currently generating (`-1` when idle). |
| `logs` | str | Tail-buffered execution log (trimmed to ~24 k chars). |
| `video_url` | str | URL of the most recent output. |
| `last_video_path` | str | Absolute path of the most recent output. |
| `last_seed` | int | Seed actually used. |
| `last_metadata` | dict | Reproducibility metadata for the last clip. |

The status endpoint snapshots these values under the lock, then merges in fresh hardware telemetry.

## Startup sequence

1. Resolve configuration from environment variables (`LTX_*`), create `OUTPUT_DIR` with a local fallback.
2. Probe `ltx-2-mlx generate --help` to discover the V2V flag (`--video`, `--input-video`, …) and the audio-disable flag. Results are cached in `V2V_CLI_FLAG` / `NO_AUDIO_CLI_FLAG`.
3. Build `HTML_PAGE` by injecting JSON data (`SYNONYMS`, `V2V_TRANSFORMS`, identity defaults) and `<option>` markup into the template string.
4. Start `ThreadingHTTPServer` on `HOST:PORT`; optionally open the browser.

## Generation pipeline

`execute_single_generation(params, file_prefix)` is the core routine used by both single runs and the queue.

```mermaid
sequenceDiagram
    participant UI
    participant API as StudioHandler
    participant W as Worker
    participant G as execute_single_generation
    participant CLI as ltx-2-mlx
    UI->>API: POST /generate {settings, prompt, images, v2v…}
    API->>W: thread start
    API-->>UI: {"status":"started"}
    W->>G: run(params)
    G->>G: sanitize prompt, seed, frames, width/height
    G->>G: materialize base64 images / video to temp files
    G->>G: build argv (pipeline, tiling, steps, conditioning)
    G->>CLI: subprocess.Popen(argv)
    CLI-->>G: stdout streamed line by line
    G-->>UI: STATE["logs"] grows (polled via /status)
    CLI-->>G: exit code 0 + output file
    G->>G: write .json metadata, embed MP4 tags
    G-->>UI: STATE["video_url"], last_metadata
```

Key steps:

1. **Prompt** — bold markers (`**word**`) are stripped; if a V2V transform preset is selected, its prefix/suffix wrap the prompt.
2. **Seed** — `-1` becomes a random 31-bit integer, recorded in state and metadata.
3. **Frames** — duration mode uses `seconds_to_ltx_frames()` (clamped 0.5–20 s, 12–50 FPS, snapped to `8k+1`); otherwise the requested frame count is snapped.
4. **Resolution** — width/height are clamped to 256–1920 and floored to multiples of 64.
5. **Conditioning**:
   - Start image → `--image <png> 0 <strength> <mode>`
   - End image → `--image <png> last <strength> <mode>`
   - V2V last-frame → extract final frame with `ffmpeg -sseof -0.1`, feed as frame 0
   - V2V native → `--video <path> <strength>` when the CLI supports it
   - V2V keyframes → extract 4 or 8 evenly spaced PNGs and add `--image … guide`
6. **Environment** — `AGX_RELAX_CDM_CTXSTORE_TIMEOUT`, `LTX2_GEMMA_MAX_LENGTH`, `LTX2_DIT_EVAL_EVERY`, optional `LTX2_COMPUTE_DTYPE=float16`.
7. **Execution** — `subprocess.Popen`, stdout streamed into `STATE["logs"]`.
8. **Finalization** — on exit code 0, write `<name>.json`, embed metadata into the MP4 with `ffmpeg -c copy`, update state, and clean up temp files.

## Storyboard queue state machine

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> running: worker picks clip
    running --> done: exit code 0 + file exists
    running --> error: non-zero exit
    error --> [*]: batch halts
    done --> pending: user resets
    done --> [*]: merge
```

`run_queue_worker(items, settings)`:

1. Marks the queue running and clears the stop flag.
2. Iterates clips. A clip already `done` with an existing file is skipped and becomes the continuity source.
3. Builds `job_params` from global settings plus the clip prompt and duration.
4. **Start image handling** — the uploaded start image is applied to the **first** segment only (or to any segment that carries a per-item `start_img`, e.g. from imported JSON). For later segments the image fields are removed, and they are also removed whenever last-frame V2V continuity is active (i2v and v2v are mutually exclusive conditioning paths).
5. If `link_prev` is set and a previous output exists, adds `v2v_server_path`, `v2v_mode = last_frame_extend` and the per-clip strength.
6. On success, stores `output_file` and `video_url`, and advances the continuity source. On failure, marks the clip `error` and stops the batch.

## Prompt composition (front-end)

The identity anchor is global UI state, not server state:

- `IDENTITY_DEFAULTS` is injected from Python (`IDENTITY_ANCHOR_DEFAULT`, `LOOK_BLOCK_DEFAULT`, `CLIP_ACTIONS_DEFAULT`).
- `CINEMATIC_TEMPLATES` is injected from Python and generates both the `<select>` options and the `CINEMATIC_TEMPLATES` JS object. `loadCinematicTemplate()` replaces `queueItems`, composes each prompt through `composeClipPrompt()`, and enables `link_prev` on every clip after the first.
- Each queue item stores `action` (the variable part) and `prompt` (the composed text).
- `composeClipPrompt(action)` builds the three labelled blocks.
- `extractClipAction(text)` recovers the action when a user pastes a full prompt (marker-based, with a prefix/suffix fallback).
- Editing the anchor and pressing **Apply Anchor to All Clips** recomposes every item's prompt while preserving its action.

## Image and video handling

- Browser uploads arrive as base64 data URLs in the JSON body.
- Images are decoded to temporary `.png` files; videos to `.mp4`/`.mov` depending on the MIME header.
- `extract_video_keyframes()` uses `ffmpeg select='eq(n,N)'` to dump evenly spaced frames.
- `extract_last_video_frame()` uses `ffmpeg -sseof -0.1 -update 1`.
- All temp files are tracked in a list and removed in a `finally` block.

## Hardware telemetry

`get_mac_stats()` composes several probes, each with a fallback:

| Metric | Primary source | Fallback |
| --- | --- | --- |
| CPU load | `ps -A -o %cpu` normalized by `hw.ncpu` | — |
| RAM / swap | `sysctl hw.memsize`, `vm_stat`, `vm.swapusage` | — |
| GPU | `macmon pipe` | `ioreg IOAccelerator` utilization |
| Temperature | `macmon` | IOKit HID die sensors, then `smctemp` |
| Fans / power | `macmon` | `smctemp -f`, then `ioreg` |

Telemetry is collected synchronously per `/status` poll (once per second from the UI). Probes are best-effort and silent on failure.

## Reproducibility metadata

Each successful generation writes a sibling JSON file and embeds the same object into the MP4 (`comment`, `description`, `seed` tags). It records:

- timestamp, model path, output path and metadata path
- final prompt, raw highlighted prompt, negative prompt
- seed, pipeline, width/height, frames, FPS, duration
- steps, tiling, low-RAM/FP16/audio flags
- image/V2V conditioning details
- the exact command line

## Security notes

- The server binds to `127.0.0.1` by default and is intended for a single trusted user.
- `/outputs/<file>` resolves the requested path and rejects anything whose parent is not `OUTPUT_DIR`, preventing path traversal.
- User prompts are passed as separate `argv` elements (no shell interpolation); `extra_flags` is the only field split on whitespace by design.
- Uploaded media is written to system temp files and deleted after use.
- There is no authentication: do not expose the port to untrusted networks.

## Extension points

- **New pipelines/presets** — extend the `<select>` markup and, if needed, the argv builder.
- **New V2V transforms** — add entries to `V2V_TRANSFORMS`; the UI options and JS presets are generated automatically.
- **New cinematic templates** — add an entry to `CINEMATIC_TEMPLATES`; the dropdown, composed prompts and last-frame links are generated automatically.
- **New prompts/anchor** — change the `IDENTITY_*` / `CLIP_ACTIONS_DEFAULT` constants.
- **Persistence** — the queue can be exported/imported as JSON from the UI; a database is intentionally out of scope.

## Limitations

- One generation at a time; there is no scheduler beyond the in-order queue.
- Queue continuity relies on FFmpeg frame extraction, so `ffmpeg` must be on `PATH`.
- Telemetry availability depends on macOS version and optional CLI tools.
- The UI is regenerated on startup; changes to `HTML_PAGE` require a restart and a hard reload.
