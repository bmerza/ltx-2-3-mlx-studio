import base64
import ctypes
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

# All paths can be overridden with environment variables, so the studio can run
# anywhere without editing this file.
MODEL_DIR = os.environ.get("LTX_MODEL_DIR", "/Volumes/ComfyUI/LTX/LTX-2.3-12GB")
LTX_BIN = os.environ.get("LTX_BIN", "/Volumes/ComfyUI/LTX/ltx-2-mlx/.venv/bin/ltx-2-mlx")
WORK_DIR = os.environ.get("LTX_WORK_DIR", "/Volumes/ComfyUI/LTX/ltx-2-mlx")
OUTPUT_DIR = Path(os.environ.get("LTX_OUTPUT_DIR", "/Volumes/ComfyUI/LTX/outputs"))
try:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    # Fall back to a local folder when the configured volume is not mounted.
    OUTPUT_DIR = Path(__file__).resolve().parent / "outputs"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

HOST = os.environ.get("LTX_STUDIO_HOST", "127.0.0.1")
PORT = int(os.environ.get("LTX_STUDIO_PORT", "7860"))
OPEN_BROWSER = os.environ.get("LTX_STUDIO_OPEN_BROWSER", "1").lower() not in ("0", "false", "no", "off")

STATE = {
    "running": False,
    "enhancing": False,
    "queue_running": False,
    "queue_stop_requested": False,
    "queue_items": [],
    "queue_current_idx": -1,
    "logs": "Ready for generation.\n",
    "video_url": "",
    "last_video_path": "",
    "last_seed": None,
    "last_metadata": None,
}
LOCK = threading.Lock()

SYNONYMS = {
    "cinematic": ["cinematic", "photorealistic", "documentary-style", "anamorphic", "IMAX-grade", "vintage 35mm"],
    "drone": ["drone", "steadicam", "aerial", "crane", "handheld", "tracking", "dolly"],
    "misty": ["misty", "foggy", "sun-drenched", "stormy", "snow-covered", "hazy", "crisp"],
    "pine": ["pine", "ancient oak", "alpine", "redwood", "snow-dusted", "autumnal"],
    "mountains": ["mountains", "peaks", "cliffs", "valleys", "ridges", "highlands"],
    "sunrise": ["sunrise", "golden hour", "sunset", "twilight", "blue hour", "midday", "overcast"],
    "dramatic": ["dramatic", "soft", "volumetric", "moody", "diffused", "natural", "neon"],
    "lighting": ["lighting", "illumination", "backlighting", "rim light", "sunbeams", "glow"],
    "slow": ["slow", "smooth", "sweeping", "gentle", "rapid", "dynamic", "steady"],
    "walking": ["walking", "running", "sprinting", "strolling", "gliding", "moving"],
    "ocean": ["ocean", "sea", "lake", "river", "coastline", "waterfall"],
    "waves": ["waves", "ripples", "surf", "tides", "currents", "mist"],
    "forest": ["forest", "woods", "jungle", "grove", "wilderness", "taiga"],
    "city": ["city", "metropolis", "street", "alleyway", "skyline", "cyberpunk city"],
    "rain": ["rain", "downpour", "drizzle", "snowfall", "mist", "thunderstorm"],
    "glowing": ["glowing", "shimmering", "radiant", "luminous", "flickering", "neon-lit"],
    "portrait": ["portrait", "close-up", "medium shot", "wide shot", "extreme close-up"],
    "serene": ["serene", "tranquil", "vibrant", "chaotic", "ethereal", "melancholic"],
    "clouds": ["clouds", "storm clouds", "wispy clouds", "overcast sky", "starry sky"],
    "wind": ["wind", "breeze", "gale", "gusts", "still air"],
}

V2V_TRANSFORMS = {
    "none": {
        "label": "None (Use Prompt As-Is)",
        "prompt_prefix": "",
        "prompt_suffix": "",
        "default_strength": 0.75,
        "default_method": "auto",
    },
    "style_anime": {
        "label": "Style Transfer: Anime / Cel-Shaded",
        "prompt_prefix": "High-budget Japanese anime style, crisp cel-shaded linework, vibrant hand-painted backgrounds, ",
        "prompt_suffix": ", studio anime aesthetic, fluid motion",
        "default_strength": 0.65,
        "default_method": "keyframes_8",
    },
    "style_cyberpunk": {
        "label": "Style Transfer: Cyberpunk Neon Noir",
        "prompt_prefix": "Cyberpunk neon noir cinematography, wet reflective surfaces, cyan and magenta volumetric neon glow, ",
        "prompt_suffix": ", anamorphic lens flare, blade runner atmosphere",
        "default_strength": 0.65,
        "default_method": "keyframes_8",
    },
    "style_oil_painting": {
        "label": "Style Transfer: Impressionist Oil Painting",
        "prompt_prefix": "Animated oil painting on canvas, expressive impasto brushstrokes, rich painterly textures, ",
        "prompt_suffix": ", fine art motion painting",
        "default_strength": 0.60,
        "default_method": "keyframes_8",
    },
    "style_vintage_film": {
        "label": "Style Transfer: 1970s 35mm Vintage Film",
        "prompt_prefix": "Shot on 1970s Kodak 35mm film stock, warm analog color grading, subtle film grain, halation, ",
        "prompt_suffix": ", authentic vintage cinema look",
        "default_strength": 0.75,
        "default_method": "keyframes_8",
    },
    "style_claymation": {
        "label": "Style Transfer: Stop-Motion Claymation",
        "prompt_prefix": "Tactile stop-motion claymation animation, handcrafted miniature set, soft studio rim lighting, ",
        "prompt_suffix": ", subtle fingerprint textures on clay",
        "default_strength": 0.60,
        "default_method": "keyframes_8",
    },
    "relight_golden_hour": {
        "label": "Relighting: Golden Hour Sunset",
        "prompt_prefix": "Bathed in warm golden hour sunset sunlight, long dramatic shadows, glowing amber rim lighting, ",
        "prompt_suffix": ", warm atmospheric haze",
        "default_strength": 0.70,
        "default_method": "keyframes_8",
    },
    "relight_night_rain": {
        "label": "Relighting: Moody Night & Rain",
        "prompt_prefix": "Moody overcast night scene, falling rain streaks, glistening wet ground reflections, cool moonlight, ",
        "prompt_suffix": ", cinematic low-key lighting",
        "default_strength": 0.68,
        "default_method": "keyframes_8",
    },
    "weather_winter_snow": {
        "label": "Environment: Winter Snowstorm",
        "prompt_prefix": "Transformed into a freezing winter landscape, thick snow covering surfaces, gentle falling snowflakes, ",
        "prompt_suffix": ", crisp cold blue-white atmosphere",
        "default_strength": 0.65,
        "default_method": "keyframes_8",
    },
    "motion_extend": {
        "label": "Temporal Continuation (Extend from Last Frame)",
        "prompt_prefix": "Seamless continuation of the scene, natural forward motion, ",
        "prompt_suffix": ", consistent lighting and camera trajectory",
        "default_strength": 0.85,
        "default_method": "last_frame_extend",
    },
    "upscale_detail": {
        "label": "Detail Enhancement & Photorealistic Polish",
        "prompt_prefix": "Ultra-detailed photorealistic 8k cinema capture, sharp focus, rich micro-textures, natural lighting, ",
        "prompt_suffix": ", physically accurate materials",
        "default_strength": 0.85,
        "default_method": "keyframes_8",
    },
}

# Default story: mother + little girl riding a horse in a park.
# The identity anchor and look block stay IDENTICAL in every clip; only CLIP_ACTIONS_DEFAULT changes.
IDENTITY_ANCHOR_DEFAULT = (
    "3D animated feature film character design, a loving mother in her early 30s with "
    "shoulder-length wavy chestnut hair, warm fair skin, wearing a soft sage-green knit "
    "cardigan over a cream top and light-blue jeans, gently smiling; her cheerful "
    "5-year-old daughter with blonde hair in two small braids, wearing a coral coat and "
    "tiny brown boots, sitting upright in the saddle; a gentle chestnut horse with a "
    "white blaze on its face and white socks, simple brown leather saddle and reins, "
    "standing on a sun-dappled park path; stylized 3D CGI proportions, Pixar-inspired "
    "character design, clean detailed textures, identical character models, faces, "
    "hairstyles and outfits across all shots,"
)

LOOK_BLOCK_DEFAULT = (
    "warm golden hour sunlight filtering through park trees, soft global illumination, "
    "gentle rim light on the mother's hair, the girl's braids and the horse's mane, "
    "shallow depth of field, cinematic 3D animation render."
)

CLIP_ACTIONS_DEFAULT = [
    "She walks slowly along the sunlit park path beside the horse, one hand resting "
    "gently on the saddle, while the little girl waves happily at the camera from the "
    "saddle and the horse takes calm, unhurried steps; medium-wide tracking shot, gentle "
    "slow camera push-in, both faces clearly visible.",
    "The girl leans forward and pats the horse's neck, laughing, while the mother looks "
    "up at her tenderly and steadies the saddle; the horse lowers its head slightly; "
    "smooth slight arc movement of the camera around the trio, shallow depth of field.",
    "They stop under a large park tree; the mother reaches up and helps the girl slide "
    "down from the saddle, both smiling as the girl raises her arms; gentle camera "
    "tilt-up revealing golden light through the leaves, soft bokeh.",
]

# Cinematic storyboard templates: ready-made multi-shot sequences for long-form video.
# Each clip stores only the variable "[ACTION & CAMERA]" block; the front-end composes
# it with the identity anchor and look block, so any cast or art style can be used.
# Every clip after the first is chained to the previous one via "extend last frame".
CINEMATIC_TEMPLATES = {
    "three_act": {
        "label": "Three-Act Short Film (Establish, Confront, Resolve)",
        "description": "A complete narrative arc in three connected shots.",
        "clips": [
            {"action": "Wide establishing shot of the scene at a calm moment; the main subject is introduced in the environment, slow dolly-in, natural ambient motion, clear sense of place.", "duration_sec": 8.0, "strength": 0.85},
            {"action": "Medium shot as a conflict or tension arrives; the subject reacts and turns toward the source, handheld camera pushes in, rising drama, sharper lighting contrast.", "duration_sec": 10.0, "strength": 0.83},
            {"action": "Resolution beat: the subject makes a decisive move, the tension releases into a warm final image, camera pulls back and settles, gentle slow motion.", "duration_sec": 8.0, "strength": 0.83},
        ],
    },
    "heros_journey": {
        "label": "Hero's Journey (Ordinary World to Return)",
        "description": "Five beats of the classic mythic structure, built to chain seamlessly.",
        "clips": [
            {"action": "Ordinary World: calm establishing shot of the hero at home or work, small daily actions, ambient light, slow lateral dolly, peaceful atmosphere.", "duration_sec": 6.0, "strength": 0.85},
            {"action": "Call to Adventure: an unexpected event draws the hero's attention; the hero turns, eyes widen, camera pushes in quickly, light shifts and wind picks up.", "duration_sec": 6.0, "strength": 0.83},
            {"action": "Crossing the Threshold: the hero steps into a new environment; wide tracking shot follows from behind, the world opens up, mist and depth.", "duration_sec": 7.0, "strength": 0.82},
            {"action": "Ordeal: the hero faces the greatest obstacle; fast handheld camera, dynamic action, debris and sparks, high contrast rim light, peak intensity.", "duration_sec": 8.0, "strength": 0.82},
            {"action": "Return: the hero emerges changed and walks toward the light; slow-motion hero shot, warm backlight, camera cranes up, triumphant calm.", "duration_sec": 7.0, "strength": 0.83},
        ],
    },
    "product_ad": {
        "label": "Product Commercial (Teaser, Detail, Hero, CTA)",
        "description": "A polished four-shot spot for a product or brand.",
        "clips": [
            {"action": "Teaser: the product is revealed in silhouette on a dark seamless background, a single rim light traces its edge, slow orbit, subtle floating particles.", "duration_sec": 4.0, "strength": 0.85},
            {"action": "Macro detail: extreme close-up glides across the product's materials and textures, shallow depth of field, crisp specular highlights, precise mechanical motion.", "duration_sec": 5.0, "strength": 0.83},
            {"action": "Hero shot: the product rotates on a reflective pedestal, studio softboxes bloom, light sweeps across the surface, confident slow push-in.", "duration_sec": 6.0, "strength": 0.83},
            {"action": "Call to action: the product settles into a clean final composition, logo space opens, shallow bokeh background, gentle camera drift to a lock-up.", "duration_sec": 4.0, "strength": 0.84},
        ],
    },
    "documentary": {
        "label": "Documentary Montage (Establish, Portrait, Detail, Pull-back)",
        "description": "Observational, naturalistic coverage of a real subject.",
        "clips": [
            {"action": "Establishing shot of the location at golden hour, natural handheld movement, people and activity in the background, documentary realism, available light.", "duration_sec": 7.0, "strength": 0.85},
            {"action": "Subject portrait: medium close-up of the main subject speaking or working, subtle handheld sway, honest expression, soft window light, shallow focus.", "duration_sec": 8.0, "strength": 0.84},
            {"action": "Detail cutaway: hands, tools or environment in close-up, observational framing, natural motion, texture and authenticity, gentle rack focus.", "duration_sec": 5.0, "strength": 0.83},
            {"action": "Pull-back: the camera slowly retreats from the subject into the wider world, revealing context and scale, natural sound-stage atmosphere, dusk light.", "duration_sec": 7.0, "strength": 0.83},
        ],
    },
    "music_video": {
        "label": "Music Video Beat Montage (Verse, Build, Chorus, Drop)",
        "description": "Rhythm-driven cuts designed to follow a track's energy.",
        "clips": [
            {"action": "Verse: moody medium shot of the performer in low-key light, slow swaying motion, drifting haze, restrained camera movement, intimate atmosphere.", "duration_sec": 5.0, "strength": 0.84},
            {"action": "Build: energy rises, lights pulse faster, the camera begins to orbit, clothing and hair move with the beat, lens flares bloom.", "duration_sec": 5.0, "strength": 0.83},
            {"action": "Chorus: explosive wide shot, saturated color wash, confetti or sparks, fast whip-pan into the performer, high-energy choreography, strobe accents.", "duration_sec": 6.0, "strength": 0.82},
            {"action": "Drop: freeze into a stylized hero pose, slow-motion hair and fabric, dramatic backlight, camera snap-zooms out, crowd silhouettes in the haze.", "duration_sec": 6.0, "strength": 0.82},
        ],
    },
    "horror": {
        "label": "Horror Slow-Burn (Calm, Unease, Reveal, Chase)",
        "description": "A tension curve that escalates from quiet dread to pursuit.",
        "clips": [
            {"action": "Calm: wide shot of an empty hallway or forest at night, still air, dim practical light, almost imperceptible camera drift, deep shadows.", "duration_sec": 8.0, "strength": 0.85},
            {"action": "Unease: the subject notices something off-camera, breathing quickens, camera creeps forward at a crawl, a distant sound, colder light.", "duration_sec": 8.0, "strength": 0.84},
            {"action": "Reveal: a shape emerges from the dark, the subject recoils, hard snap-zoom, harsh flickering light, desaturated palette, high contrast.", "duration_sec": 6.0, "strength": 0.82},
            {"action": "Chase: frantic handheld run through tight spaces, motion blur, swinging lights, the camera whips around corners, breathless momentum.", "duration_sec": 6.0, "strength": 0.82},
        ],
    },
    "travel": {
        "label": "Travel Postcard (Arrival, Explore, Golden Hour, Farewell)",
        "description": "A warm, aspirational travel sequence.",
        "clips": [
            {"action": "Arrival: wide shot of a destination revealed from a moving vehicle or doorway, bright daylight, inviting color, slow push-in, sense of discovery.", "duration_sec": 6.0, "strength": 0.85},
            {"action": "Explore: tracking shot through a lively street or landscape, the subject walks and looks around, natural motion, rich detail, gentle handheld energy.", "duration_sec": 7.0, "strength": 0.84},
            {"action": "Golden hour: the subject pauses at a viewpoint as sunlight flares across the frame, slow orbit, warm haze, lens flare, serene expression.", "duration_sec": 8.0, "strength": 0.83},
            {"action": "Farewell: the subject walks away toward the horizon, camera holds and slowly pulls up, long shadows, nostalgic warm grade, soft fade in light.", "duration_sec": 6.0, "strength": 0.83},
        ],
    },
    "action_chase": {
        "label": "Action Chase (Setup, Pursuit, Obstacle, Escape)",
        "description": "High-tempo pursuit with escalating stakes.",
        "clips": [
            {"action": "Setup: the subject spots the threat and breaks into motion, quick handheld push-in, tense framing, urban or industrial background, urgent energy.", "duration_sec": 5.0, "strength": 0.85},
            {"action": "Pursuit: low tracking shot racing alongside the subject, motion blur, weaving through obstacles, dust and sparks, aggressive camera shake.", "duration_sec": 7.0, "strength": 0.82},
            {"action": "Obstacle: a sudden barrier forces a dramatic evasion, slow-motion near-miss, debris flying, high shutter clarity, dramatic side light.", "duration_sec": 6.0, "strength": 0.82},
            {"action": "Escape: the subject bursts into open space and does not look back, camera cranes up as the threat recedes, dust settling, exhale of relief.", "duration_sec": 6.0, "strength": 0.83},
        ],
    },
    "romance": {
        "label": "Romance Meet-Cute (Glance, Approach, Connection, Parting)",
        "description": "A soft, intimate four-beat love story.",
        "clips": [
            {"action": "Glance: two subjects notice each other across a room or street, shallow depth of field, warm ambient light, time seems to slow, gentle push-in.", "duration_sec": 6.0, "strength": 0.85},
            {"action": "Approach: one subject crosses the space toward the other, smooth tracking shot, soft bokeh background, hopeful expression, natural light bloom.", "duration_sec": 7.0, "strength": 0.84},
            {"action": "Connection: close two-shot, they laugh and lean in, intimate handheld framing, golden hour glow, delicate rim light on hair and faces.", "duration_sec": 8.0, "strength": 0.83},
            {"action": "Parting: they separate with a lingering look, one walks away while the camera stays, warm city lights, soft focus, bittersweet atmosphere.", "duration_sec": 6.0, "strength": 0.83},
        ],
    },
    "nature_epic": {
        "label": "Nature Timelapse Epic (Dawn, Day, Storm, Dusk)",
        "description": "A sweeping landscape arc across a single day.",
        "clips": [
            {"action": "Dawn: misty valley at first light, camera glides low over the terrain, cool blue shadows giving way to warm pink highlights, serene stillness.", "duration_sec": 6.0, "strength": 0.85},
            {"action": "Day: bright aerial sweep across mountains, rivers and forest, crisp detail, drifting clouds, smooth forward motion, vast scale.", "duration_sec": 7.0, "strength": 0.84},
            {"action": "Storm: dark clouds roll in, wind bends the trees, rain and lightning in the distance, dramatic contrast, heightened motion, ominous energy.", "duration_sec": 6.0, "strength": 0.82},
            {"action": "Dusk: the storm clears into a glowing sunset, reflections on wet ground, camera rises to reveal the horizon, calm after the storm, rich amber light.", "duration_sec": 7.0, "strength": 0.83},
        ],
    },
}


def seconds_to_ltx_frames(seconds: float, fps: int) -> int:
    """Convert target duration (up to 20s) and FPS (up to 50) into valid 8k + 1 frame count."""
    sec = max(0.5, min(20.0, float(seconds)))
    fps_clamped = max(12, min(50, int(fps)))
    raw = round(sec * fps_clamped)
    k = max(1, round((raw - 1) / 8))
    frames = 8 * k + 1
    while frames > 1001:  # safety cap for 20s @ 50fps
        frames -= 8
    return frames


def highlight_changeable_words(text: str) -> str:
    clean = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    tokens = re.split(r"(\b[A-Za-z][A-Za-z-]*\b)", clean)
    out = []
    for tok in tokens:
        low = tok.lower()
        if low in SYNONYMS:
            out.append(f"**{tok}**")
        else:
            out.append(tok)
    return "".join(out)


def strip_bold_markers(text: str) -> str:
    return re.sub(r"\*\*(.*?)\*\*", r"\1", text).strip()


def _find_cli_bin(name: str) -> str | None:
    """Resolve CLI tools even when launched from GUI/Finder where /opt/homebrew/bin isn't in PATH."""
    found = shutil.which(name)
    if found:
        return found
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin", os.path.expanduser("~/.cargo/bin")):
        candidate = os.path.join(prefix, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _read_macmon_metrics() -> dict:
    """Query `macmon pipe -s 1` (no sudo required) for Apple Silicon temps, fan RPM, and power."""
    res = {}
    macmon_bin = _find_cli_bin("macmon")
    if not macmon_bin:
        return res
    try:
        out = subprocess.check_output(
            [macmon_bin, "pipe", "-s", "1"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2.5,
        ).strip()
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                data = json.loads(line)
                temp_obj = data.get("temp") or {}
                cpu_t = temp_obj.get("cpu_temp_avg")
                gpu_t = temp_obj.get("gpu_temp_avg")
                if isinstance(cpu_t, (int, float)) and cpu_t > 0:
                    if isinstance(gpu_t, (int, float)) and gpu_t > 0:
                        res["temp_c"] = f"{cpu_t:.1f} °C (GPU {gpu_t:.0f}°)"
                    else:
                        res["temp_c"] = f"{cpu_t:.1f} °C"

                fans = data.get("fans")
                if isinstance(fans, list):
                    if len(fans) == 0:
                        res["fan_rpm"] = "0 RPM / Passive"
                    else:
                        first = fans[0]
                        rpm = first.get("rpm", first.get("speed", first)) if isinstance(first, dict) else first
                        if isinstance(rpm, (int, float)):
                            res["fan_rpm"] = f"{int(rpm)} RPM" if rpm > 0 else "0 RPM (Idle)"
                elif isinstance(data.get("fan_rpm"), (int, float)):
                    rpm = int(data["fan_rpm"])
                    res["fan_rpm"] = f"{rpm} RPM" if rpm > 0 else "0 RPM (Idle)"

                gpu_usage = data.get("gpu_usage")
                if isinstance(gpu_usage, list) and len(gpu_usage) >= 2 and isinstance(gpu_usage[1], (int, float)):
                    res["gpu_pct"] = f"{gpu_usage[1] * 100:.0f}%"
                elif isinstance(gpu_usage, (int, float)):
                    val = gpu_usage * 100 if gpu_usage <= 1.0 else gpu_usage
                    res["gpu_pct"] = f"{val:.0f}%"

                sys_w = data.get("sys_power")
                if isinstance(sys_w, (int, float)) and sys_w > 0:
                    res["sys_power"] = f"{sys_w:.1f}W"
                break
    except Exception:
        pass
    return res


def _read_apple_silicon_temps() -> list[float]:
    """Fallback: read Apple Silicon die temperatures via IOHIDEventSystem API."""
    temps = []
    try:
        iokit = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/IOKit.framework/IOKit")
        cf = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")

        cf.CFNumberCreate.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        cf.CFNumberCreate.restype = ctypes.c_void_p
        cf.CFDictionaryCreateMutable.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
        cf.CFDictionaryCreateMutable.restype = ctypes.c_void_p
        cf.CFDictionarySetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFArrayGetCount.argtypes = [ctypes.c_void_p]
        cf.CFArrayGetCount.restype = ctypes.c_long
        cf.CFArrayGetValueAtIndex.argtypes = [ctypes.c_void_p, ctypes.c_long]
        cf.CFArrayGetValueAtIndex.restype = ctypes.c_void_p
        cf.CFRelease.argtypes = [ctypes.c_void_p]

        iokit.IOHIDEventSystemClientCreate.argtypes = [ctypes.c_void_p]
        iokit.IOHIDEventSystemClientCreate.restype = ctypes.c_void_p
        iokit.IOHIDEventSystemClientSetMatching.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        iokit.IOHIDEventSystemClientCopyServices.argtypes = [ctypes.c_void_p]
        iokit.IOHIDEventSystemClientCopyServices.restype = ctypes.c_void_p
        iokit.IOHIDServiceClientCopyEvent.argtypes = [ctypes.c_void_p, ctypes.c_int64, ctypes.c_int32, ctypes.c_int64]
        iokit.IOHIDServiceClientCopyEvent.restype = ctypes.c_void_p
        iokit.IOHIDEventGetFloatValue.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        iokit.IOHIDEventGetFloatValue.restype = ctypes.c_double

        kCFStringEncodingUTF8 = 0x08000100
        kCFNumberIntType = 9
        page_val = ctypes.c_int(0xFF00)
        usage_val = ctypes.c_int(5)

        page_key = cf.CFStringCreateWithCString(None, b"PrimaryUsagePage", kCFStringEncodingUTF8)
        usage_key = cf.CFStringCreateWithCString(None, b"PrimaryUsage", kCFStringEncodingUTF8)
        page_num = cf.CFNumberCreate(None, kCFNumberIntType, ctypes.byref(page_val))
        usage_num = cf.CFNumberCreate(None, kCFNumberIntType, ctypes.byref(usage_val))

        matching = cf.CFDictionaryCreateMutable(None, 0, None, None)
        cf.CFDictionarySetValue(matching, page_key, page_num)
        cf.CFDictionarySetValue(matching, usage_key, usage_num)

        client = iokit.IOHIDEventSystemClientCreate(None)
        if client:
            iokit.IOHIDEventSystemClientSetMatching(client, matching)
            services = iokit.IOHIDEventSystemClientCopyServices(client)
            if services:
                count = cf.CFArrayGetCount(services)
                for i in range(count):
                    svc = cf.CFArrayGetValueAtIndex(services, i)
                    event = iokit.IOHIDServiceClientCopyEvent(svc, 15, 0, 0)
                    if event:
                        val = iokit.IOHIDEventGetFloatValue(event, 0x000F0000)
                        if 15.0 <= val <= 115.0:
                            temps.append(val)
                        cf.CFRelease(event)
                cf.CFRelease(services)
            cf.CFRelease(client)
        for ref in (page_key, usage_key, page_num, usage_num, matching):
            if ref:
                cf.CFRelease(ref)
    except Exception:
        pass
    return temps


def get_mac_stats() -> dict:
    stats = {
        "cpu_pct": "N/A",
        "gpu_pct": "N/A",
        "ram_used_gb": "N/A",
        "ram_total_gb": "N/A",
        "ram_pct": 0,
        "swap_used": "N/A",
        "swap_total": "N/A",
        "temp_c": "N/A",
        "fan_rpm": "N/A",
        "sys_power": "",
        "timestamp": datetime.now().strftime("%H:%M:%S"),
    }

    try:
        mem_bytes = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip())
        total_gb = mem_bytes / (1024 ** 3)
        stats["ram_total_gb"] = f"{total_gb:.1f}"

        vm_out = subprocess.check_output(["vm_stat"], text=True)
        page_size = 16384
        m_ps = re.search(r"page size of (\d+) bytes", vm_out)
        if m_ps:
            page_size = int(m_ps.group(1))
        pages = {}
        for line in vm_out.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                v_num = re.sub(r"[^0-9]", "", v)
                if v_num:
                    pages[k.strip()] = int(v_num)
        active = pages.get("Pages active", 0)
        wired = pages.get("Pages wired down", 0)
        compressed = pages.get("Pages occupied by compressor", 0)
        used_bytes = (active + wired + compressed) * page_size
        used_gb = used_bytes / (1024 ** 3)
        stats["ram_used_gb"] = f"{used_gb:.2f}"
        stats["ram_pct"] = min(100, round((used_gb / total_gb) * 100, 1))
    except Exception:
        pass

    try:
        swap_out = subprocess.check_output(["sysctl", "-n", "vm.swapusage"], text=True).strip()
        m_used = re.search(r"used\s*=\s*([0-9.]+[A-Z])", swap_out)
        m_tot = re.search(r"total\s*=\s*([0-9.]+[A-Z])", swap_out)
        if m_used:
            stats["swap_used"] = m_used.group(1)
        if m_tot:
            stats["swap_total"] = m_tot.group(1)
    except Exception:
        pass

    try:
        ncpu = int(subprocess.check_output(["sysctl", "-n", "hw.ncpu"], text=True).strip())
        ps_out = subprocess.check_output(["ps", "-A", "-o", "%cpu"], text=True)
        total_cpu = sum(float(x.strip()) for x in ps_out.splitlines()[1:] if x.strip())
        cpu_pct = min(100.0, total_cpu / max(1, ncpu))
        stats["cpu_pct"] = f"{cpu_pct:.1f}%"
    except Exception:
        pass

    mm = _read_macmon_metrics()
    if mm.get("temp_c"):
        stats["temp_c"] = mm["temp_c"]
    if mm.get("fan_rpm"):
        stats["fan_rpm"] = mm["fan_rpm"]
    if mm.get("gpu_pct"):
        stats["gpu_pct"] = mm["gpu_pct"]
    if mm.get("sys_power"):
        stats["sys_power"] = mm["sys_power"]

    if stats["gpu_pct"] == "N/A":
        try:
            ioreg_out = subprocess.check_output(
                ["ioreg", "-r", "-d", "1", "-w", "0", "-c", "IOAccelerator"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            m_gpu = re.search(r'"Device Utilization %"\s*=\s*(\d+)', ioreg_out)
            if not m_gpu:
                m_gpu = re.search(r'"Renderer Utilization %"\s*=\s*(\d+)', ioreg_out)
            if m_gpu:
                stats["gpu_pct"] = f"{m_gpu.group(1)}%"
        except Exception:
            pass

    if stats["temp_c"] == "N/A":
        die_temps = _read_apple_silicon_temps()
        if die_temps:
            avg_t = sum(die_temps) / len(die_temps)
            max_t = max(die_temps)
            stats["temp_c"] = f"{avg_t:.1f} °C (peak {max_t:.0f}°)"
        else:
            smctemp_bin = _find_cli_bin("smctemp")
            if smctemp_bin:
                try:
                    t_out = subprocess.check_output([smctemp_bin, "-c"], text=True, stderr=subprocess.DEVNULL).strip()
                    m_t = re.search(r"([0-9]+\.?[0-9]*)", t_out)
                    if m_t and float(m_t.group(1)) > 0:
                        stats["temp_c"] = f"{float(m_t.group(1)):.1f} °C"
                except Exception:
                    pass

    if stats["fan_rpm"] == "N/A":
        smctemp_bin = _find_cli_bin("smctemp")
        if smctemp_bin:
            try:
                f_out = subprocess.check_output([smctemp_bin, "-f"], text=True, stderr=subprocess.DEVNULL).strip()
                m_f = re.search(r"(\d+(?:\.\d+)?)", f_out)
                if m_f:
                    rpm = int(float(m_f.group(1)))
                    stats["fan_rpm"] = f"{rpm} RPM" if rpm > 0 else "0 RPM (Idle)"
            except Exception:
                pass

    if stats["fan_rpm"] == "N/A":
        try:
            ioreg_out = subprocess.check_output(
                ["ioreg", "-r", "-w", "0", "-c", "IOService"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
            m_fan = re.search(r'"(?:CurrentSpeed|FanSpeed|ActualSpeed)"\s*=\s*(\d+)', ioreg_out)
            if m_fan:
                rpm = int(m_fan.group(1))
                stats["fan_rpm"] = f"{rpm} RPM" if rpm > 0 else "0 RPM (Idle)"
        except Exception:
            pass

    if stats["fan_rpm"] == "N/A":
        stats["fan_rpm"] = "0 RPM / Passive"

    return stats


def detect_cli_flags() -> tuple[str, str]:
    """Inspect `ltx-2-mlx generate --help` for V2V and no-audio flags."""
    v2v_flag = "keyframes_fallback"
    no_audio_flag = ""
    try:
        help_out = subprocess.check_output(
            [LTX_BIN, "generate", "--help"],
            cwd=WORK_DIR,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=5,
        )
        for flag in ("--video", "--input-video", "--condition-video", "--vid2vid"):
            if flag in help_out:
                v2v_flag = flag
                break
        for aflag in ("--no-audio", "--disable-audio", "--without-audio"):
            if aflag in help_out:
                no_audio_flag = aflag
                break
    except Exception:
        pass
    return v2v_flag, no_audio_flag


V2V_CLI_FLAG, NO_AUDIO_CLI_FLAG = detect_cli_flags()


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>LTX-2.3 MLX Studio (16GB Mac)</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f1117; color: #e5e7eb; margin: 0; padding: 20px; }
  .header { max-width: 1400px; margin: 0 auto 16px auto; display: flex; justify-content: space-between; align-items: center; }
  .header h1 { margin: 0; font-size: 1.35rem; color: #f9fafb; }
  .badge { background: #1e293b; border: 1px solid #334155; color: #38bdf8; padding: 4px 10px; border-radius: 999px; font-size: 0.8rem; }
  .container { max-width: 1400px; margin: 0 auto; display: grid; grid-template-columns: 1.18fr 0.82fr; gap: 20px; }
  .card { background: #161922; border: 1px solid #262b38; border-radius: 12px; padding: 18px; margin-bottom: 16px; }
  h2 { margin: 0 0 12px 0; font-size: 1.05rem; color: #f3f4f6; border-bottom: 1px solid #262b38; padding-bottom: 8px; }
  label { display: block; margin-top: 10px; margin-bottom: 4px; font-size: 0.85rem; color: #9ca3af; }
  textarea, select, input[type="number"], input[type="text"], input[type="file"] {
    width: 100%; background: #0d0f14; color: #f3f4f6;
    border: 1px solid #303646; border-radius: 8px; padding: 9px 10px; font-size: 0.9rem;
  }
  textarea:focus, select:focus, input:focus { outline: none; border-color: #3b82f6; }
  .row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .row-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
  .btn-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  button {
    padding: 9px 13px; border: none; border-radius: 8px;
    font-size: 0.88rem; font-weight: 600; cursor: pointer; transition: opacity 0.15s;
  }
  button:disabled { opacity: 0.5; cursor: not-allowed; }
  .btn-primary { background: #2563eb; color: #fff; flex: 1; }
  .btn-enhance { background: #7c3aed; color: #fff; }
  .btn-success { background: #059669; color: #fff; }
  .btn-secondary { background: #262b38; color: #e5e7eb; }
  .btn-danger { background: #dc2626; color: #fff; }
  .checks { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 12px; }
  .checks label { display: flex; align-items: center; gap: 6px; margin: 0; color: #e5e7eb; cursor: pointer; font-size: 0.85rem; }
  .stats-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
  .stat-box { background: #0d0f14; border: 1px solid #262b38; border-radius: 8px; padding: 10px 12px; }
  .stat-label { font-size: 0.75rem; color: #9ca3af; text-transform: uppercase; letter-spacing: 0.04em; }
  .stat-val { font-size: 1.05rem; font-weight: 700; color: #38bdf8; margin-top: 4px; }
  .stat-sub { font-size: 0.74rem; color: #6b7280; margin-top: 2px; }
  .bar-bg { width: 100%; height: 6px; background: #1f2430; border-radius: 4px; margin-top: 6px; overflow: hidden; }
  .bar-fill { height: 100%; background: #3b82f6; width: 0%; transition: width 0.4s; }
  pre {
    background: #090b0f; border: 1px solid #262b38; border-radius: 8px; padding: 12px;
    height: 260px; overflow-y: auto; font-size: 0.8rem; line-height: 1.4; white-space: pre-wrap; color: #34d399; margin: 0;
  }
  .word-chip-box { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .word-chip {
    background: #1e293b; border: 1px solid #3b82f6; color: #93c5fd;
    padding: 4px 9px; border-radius: 6px; font-size: 0.82rem; cursor: pointer; font-weight: 600;
  }
  .word-chip:hover { background: #2563eb; color: #fff; }
  .alt-panel, .v2v-panel { background: #0d0f14; border: 1px solid #303646; border-radius: 8px; padding: 10px; margin-top: 10px; }
  .preview-thumb { max-height: 90px; border-radius: 6px; margin-top: 6px; display: none; border: 1px solid #303646; }
  .meta-box { font-size: 0.8rem; color: #9ca3af; background: #0d0f14; padding: 8px 10px; border-radius: 6px; margin-top: 10px; border: 1px solid #262b38; }
  video { width: 100%; border-radius: 8px; margin-top: 8px; background: #000; border: 1px solid #303646; }
  .warn-note { font-size: 0.78rem; color: #fbbf24; margin-top: 6px; }
  .identity-panel { border-left: 3px solid #a78bfa; }
  .identity-hint { font-size: 0.78rem; color: #c4b5fd; margin-top: 6px; }

  /* Storyboard Queue Styles */
  .queue-summary {
    display: flex; justify-content: space-between; align-items: center;
    background: #0d0f14; border: 1px solid #2d3748; border-radius: 8px;
    padding: 8px 12px; margin-top: 8px; font-size: 0.83rem; color: #93c5fd;
  }
  .queue-list { max-height: 410px; overflow-y: auto; margin-top: 10px; display: flex; flex-direction: column; gap: 8px; }
  .q-item { background: #0d0f14; border: 1px solid #2d3748; border-radius: 8px; padding: 10px; }
  .q-item.running { border-color: #f59e0b; background: #1c1917; }
  .q-item.done { border-color: #10b981; }
  .q-item.error { border-color: #ef4444; }
  .q-header { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; font-size: 0.82rem; flex-wrap: wrap; }
  .q-badge { padding: 2px 7px; border-radius: 999px; font-size: 0.72rem; font-weight: 700; text-transform: uppercase; background: #1e293b; color: #93c5fd; }
  .q-badge.done { background: #064e3b; color: #6ee7b7; }
  .q-badge.running { background: #78350f; color: #fcd34d; }
  .q-badge.error { background: #7f1d1d; color: #fca5a5; }
  .q-controls { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-top: 6px; font-size: 0.8rem; color: #cbd5e1; }
  .q-controls input[type="number"] { width: 68px; padding: 4px 6px; font-size: 0.8rem; }
  .q-calc { color: #38bdf8; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.76rem; }
</style>
</head>
<body>
<div class="header">
  <h1>🎬 LTX-2.3 MLX Studio</h1>
  <span class="badge">baa-ai/LTX-2.3-22B-RAM-12GB-MLX • Up to 1080p • 50 FPS • 20s/clip</span>
</div>

<div class="container">
  <!-- LEFT COLUMN: SINGLE CLIP & STORYBOARD QUEUE -->
  <div>
    <div class="card">
      <h2>1. Prompt & Gemma Prompt Enhancer</h2>
      <label>Prompt (words wrapped in **bold** can be swapped via the dropdown below)</label>
      <textarea id="prompt" rows="3" oninput="parseBoldWords()">A **cinematic** **drone** shot over **misty** **pine** **mountains** at **sunrise**, **dramatic** **lighting**</textarea>

      <div class="btn-row">
        <button type="button" class="btn-enhance" id="enhanceBtn" onclick="enhancePrompt()">✨ Enhance Prompt (Gemma 3 12B)</button>
        <button type="button" class="btn-secondary" onclick="highlightLocal()">🔍 Highlight Words</button>
        <button type="button" class="btn-success" onclick="addCurrentToQueue()">➕ Add to Storyboard Queue</button>
      </div>

      <div class="alt-panel">
        <div style="font-size:0.8rem; color:#9ca3af;">Click a bold word chip to choose an alternative from the dropdown:</div>
        <div id="wordChips" class="word-chip-box"></div>
        <div class="row-2" style="margin-top:8px; align-items:end;">
          <div>
            <label style="margin-top:0;">Selected Word</label>
            <input type="text" id="selectedWord" readonly placeholder="Click a bold word above">
          </div>
          <div>
            <label style="margin-top:0;">Alternative Suggestions</label>
            <select id="altSelect" onchange="applyAlternative()">
              <option value="">-- Select alternative --</option>
            </select>
          </div>
        </div>
      </div>

      <label>Negative Prompt (used with NAG / CFG modes)</label>
      <input type="text" id="negPrompt" placeholder="blurry, distorted, low quality, artifacts, watermark">
    </div>

    <!-- EDITABLE FIXED IDENTITY ANCHOR -->
    <div class="card identity-panel">
      <h2>🎭 1b. Identity Anchor &amp; Look (Fixed &amp; Editable)</h2>
      <div style="font-size:0.82rem; color:#9ca3af;">
        The text here is automatically prepended/appended to <strong>all</strong> clips in the Storyboard Queue. Adjust it to match your character reference (hair, clothing, props, art style). Changes apply when clicking the button below or exiting the field.
      </div>
      <label>Identity Anchor (Identical across all clips)</label>
      <textarea id="identityAnchor" rows="6" onchange="applyIdentityToQueue()"></textarea>
      <label>Lighting &amp; Look (Identical across all clips)</label>
      <textarea id="lookBlock" rows="2" onchange="applyIdentityToQueue()"></textarea>
      <div class="btn-row">
        <button type="button" class="btn-secondary" onclick="applyIdentityToQueue()">🔄 Apply Anchor to All Clips</button>
      </div>
      <div class="identity-hint">In each clip, you only edit the variable part (Action &amp; Camera) between <code>[ACTION &amp; CAMERA]</code> and <code>[LIGHTING &amp; LOOK]</code>.</div>
    </div>

    <!-- STORYBOARD MULTI-SEGMENT QUEUE -->
    <div class="card">
      <h2>🎞️ 2. Storyboard Queue (Custom Duration per Clip)</h2>
      <div style="font-size:0.82rem; color:#9ca3af;">
        Adjust each clip's duration (<strong>0.5s – 20.0s</strong>) based on prompt complexity, auto-estimate duration from prompt length, enhance each segment individually with Gemma, and merge into a final movie.
      </div>
      <div class="identity-hint">ℹ️ If you uploaded a <strong>Start Image</strong> in section 3, it is automatically used as Frame 0 for <strong>Clip #1</strong> in the queue. Subsequent clips use the "Extend from Clip #N last frame" option.</div>
      <div class="btn-row" style="margin-top:8px;">
        <label style="margin:0; white-space:nowrap; color:#93c5fd;">🎬 Cinematic Template:</label>
        <select id="templateSelect" onchange="describeTemplate()" style="flex:1; min-width:220px;">__CINEMATIC_TEMPLATE_OPTIONS__</select>
        <button type="button" class="btn-secondary" onclick="loadCinematicTemplate()">Load Template</button>
      </div>
      <div class="identity-hint" id="templateHint">Load a ready-made multi-shot sequence, then fine-tune each clip. The identity anchor and look block are applied automatically.</div>
      <div class="queue-summary" id="queueSummary">
        <span>Total Clips: 0</span>
        <span>Total Duration: 0.0s (0 frames)</span>
      </div>
      <div class="btn-row">
        <button type="button" class="btn-secondary" onclick="addQueueSegment()">➕ Add Segment</button>
        <button type="button" class="btn-secondary" onclick="autoDurationAll()">⏱️ Auto-Duration by Complexity</button>
        <button type="button" class="btn-enhance" id="enhanceAllBtn" onclick="enhanceAllQueue()">✨ Enhance All Pending</button>
        <button type="button" class="btn-primary" id="runQueueBtn" onclick="startQueue()">▶️ Run Queue</button>
        <button type="button" class="btn-danger" id="stopQueueBtn" onclick="stopQueue()" disabled>⏹ Stop</button>
      </div>
      <div class="btn-row">
        <button type="button" class="btn-success" onclick="mergeCompletedQueue()">🎬 Merge Completed Clips (FFmpeg)</button>
        <button type="button" class="btn-secondary" onclick="exportQueueJson()">💾 Export JSON</button>
        <button type="button" class="btn-secondary" onclick="document.getElementById('importQueueFile').click()">📂 Import JSON</button>
        <input type="file" id="importQueueFile" accept=".json" style="display:none;" onchange="importQueueJson()">
        <button type="button" class="btn-secondary" onclick="clearQueue()">🗑️ Clear</button>
      </div>
      <div id="queueList" class="queue-list"></div>
    </div>

    <div class="card">
      <h2>3. Image-to-Video & Video-to-Video Conditioning (Single Run)</h2>
      <div class="row-2">
        <div>
          <label>Start Image (Frame 0)</label>
          <input type="file" id="startImgInput" accept="image/*" onchange="loadImg('startImgInput', 'startPreview', 'start')">
          <img id="startPreview" class="preview-thumb">
          <div class="identity-hint">Also applies to <strong>Clip #1</strong> in the Storyboard Queue (not just Generate Single Clip).</div>
          <div class="row-2">
            <div>
              <label>Strength</label>
              <input type="number" id="startStrength" value="0.85" step="0.05" min="0.1" max="1.0">
            </div>
            <div>
              <label>Mode</label>
              <select id="startMode">
                <option value="auto" selected>auto</option>
                <option value="replace">replace</option>
                <option value="guide">guide</option>
              </select>
            </div>
          </div>
        </div>

        <div>
          <label>End Image (Last Frame - Interpolation)</label>
          <input type="file" id="endImgInput" accept="image/*" onchange="loadImg('endImgInput', 'endPreview', 'end')">
          <img id="endPreview" class="preview-thumb">
          <div class="row-2">
            <div>
              <label>Strength</label>
              <input type="number" id="endStrength" value="0.85" step="0.05" min="0.1" max="1.0">
            </div>
            <div>
              <label>Mode</label>
              <select id="endMode">
                <option value="guide" selected>guide</option>
                <option value="auto">auto</option>
                <option value="replace">replace</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      <!-- VIDEO TO VIDEO SECTION -->
      <div class="v2v-panel">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap;">
          <strong style="font-size:0.9rem; color:#93c5fd;">🎞️ Video-to-Video (V2V) Conditioning</strong>
          <div style="display:flex; gap:6px;">
            <button type="button" class="btn-enhance" style="padding:4px 8px; font-size:0.75rem;" onclick="useLastOutputAsV2V()">♻️ Extend Last Output</button>
            <button type="button" class="btn-secondary" style="padding:4px 8px; font-size:0.75rem;" onclick="clearVideo()">Clear Video</button>
          </div>
        </div>
        <div id="serverV2vBadge" style="font-size:0.78rem; color:#34d399; margin-top:4px; display:none;"></div>
        <div class="row-2" style="margin-top:6px;">
          <div>
            <label>Input Source Video (.mp4/.mov)</label>
            <input type="file" id="v2vInput" accept="video/*" onchange="loadVideo()">
          </div>
          <div>
            <label>Transformation Preset</label>
            <select id="v2vTransform" onchange="onTransformChange()">
              __V2V_TRANSFORM_OPTIONS__
            </select>
          </div>
        </div>
        <div class="row-2" style="margin-top:4px;">
          <div>
            <label>V2V Strength (0.50 = creative, 0.85 = faithful)</label>
            <input type="number" id="v2vStrength" value="0.75" step="0.05" min="0.1" max="1.0">
          </div>
          <div>
            <label>Conditioning Method</label>
            <select id="v2vMode">
              <option value="auto" selected>Auto (Native / Keyframes)</option>
              <option value="keyframes_8">8-Frame Dense Temporal Guide</option>
              <option value="keyframes_4">4-Frame Temporal Guide</option>
              <option value="last_frame_extend">Extend from Last Frame (Frame 0)</option>
              <option value="native_video">Native --video CLI Flag</option>
            </select>
          </div>
        </div>
        <video id="v2vPreview" controls style="display:none; max-height:150px;"></video>
      </div>
    </div>

    <div class="card">
      <h2>4. Pipeline, Resolution (up to 1080p), FPS (up to 50) & Duration (up to 20s)</h2>
      <div class="row-3">
        <div>
          <label>Pipeline Mode</label>
          <select id="pipelineMode">
            <option value="--distilled" selected>Distilled (Fastest)</option>
            <option value="--two-stage">Two-Stage (Dev + CFG)</option>
            <option value="--two-stages-hq">Two-Stages HQ</option>
            <option value="--one-stage">One-Stage</option>
          </select>
        </div>
        <div>
          <label>Resolution Preset (W × H)</label>
          <select id="resPreset" onchange="applyResPreset()">
            <option value="512x320" selected>512 × 320 (Fast 16GB)</option>
            <option value="640x384">640 × 384 (Balanced 16GB)</option>
            <option value="768x448">768 × 448 (SD+ Wide)</option>
            <option value="832x480">832 × 480 (480p Wide)</option>
            <option value="1024x576">1024 × 576 (576p Wide)</option>
            <option value="1280x704">1280 × 704 (720p HD - mult. 64)</option>
            <option value="1920x1088">1920 × 1088 (1080p Full HD - mult. 64)</option>
            <option value="1088x1920">1088 × 1920 (1080p Vertical 9:16)</option>
            <option value="custom">Custom (mult. of 64)</option>
          </select>
        </div>
        <div>
          <label>Frame Rate (FPS: 12–50)</label>
          <input type="number" id="fps" value="24" min="12" max="50" oninput="syncSingleDurationToFrames(); renderQueue();">
        </div>
      </div>

      <div class="row-3">
        <div>
          <label>Width (W - mult. 64)</label>
          <input type="number" id="width" value="512" step="64" min="256" max="1920" onchange="document.getElementById('resPreset').value='custom'; check16GbAdvisory();">
        </div>
        <div>
          <label>Height (H - mult. 64)</label>
          <input type="number" id="height" value="320" step="64" min="256" max="1920" onchange="document.getElementById('resPreset').value='custom'; check16GbAdvisory();">
        </div>
        <div>
          <label>Single Clip Duration (0.5s – 20s)</label>
          <input type="number" id="singleDuration" value="2.0" step="0.5" min="0.5" max="20.0" oninput="syncSingleDurationToFrames()">
        </div>
      </div>

      <div class="row-3">
        <div>
          <label>Computed Frames (8k + 1)</label>
          <input type="number" id="frames" value="49" step="8" min="9" max="1001" oninput="syncFramesToDuration()">
        </div>
        <div>
          <label>Seed (-1 = auto random)</label>
          <div style="display:flex; gap:6px;">
            <input type="number" id="seed" value="-1" step="1">
            <button type="button" class="btn-secondary" style="padding:8px 10px;" onclick="randomSeed()" title="Generate random seed">🎲</button>
          </div>
        </div>
        <div>
          <label>Gemma Max Tokens</label>
          <select id="gemmaMaxLen">
            <option value="128">128</option>
            <option value="256" selected>256 (16GB Safe)</option>
            <option value="512">512</option>
            <option value="1024">1024</option>
          </select>
        </div>
      </div>

      <div class="row-3">
        <div>
          <label>Stage 1 Steps (0 = default)</label>
          <input type="number" id="stage1Steps" value="0" min="0" max="50">
        </div>
        <div>
          <label>Stage 2 Steps (0 = default)</label>
          <input type="number" id="stage2Steps" value="0" min="0" max="20">
        </div>
        <div>
          <label>Extra CLI Flags</label>
          <input type="text" id="extraFlags" placeholder="e.g. --nag --nag-scale 11">
        </div>
      </div>

      <div class="row-2">
        <div>
          <label>Tile Frames (1 = off, 2-8 recommended for 8s–20s)</label>
          <input type="number" id="tileFrames" value="1" min="1" max="8">
        </div>
        <div>
          <label>Tile Spatial (1 = off, 2-4 recommended for 720p–1080p)</label>
          <input type="number" id="tileSpatial" value="1" min="1" max="4">
        </div>
      </div>

      <div class="checks">
        <label><input type="checkbox" id="lowRam" checked> --low-ram (16GB Required)</label>
        <label><input type="checkbox" id="fp16" checked> FP16 Compute</label>
        <label><input type="checkbox" id="noAudio" checked> Disable Audio (Faster + Less RAM)</label>
        <label><input type="checkbox" id="agxRelax" checked> AGX Timeout Guard</label>
        <label><input type="checkbox" id="teaCache"> --enable-teacache</label>
      </div>
      <div id="advisoryNote" class="warn-note" style="display:none;"></div>

      <div class="btn-row" style="margin-top:16px;">
        <button type="button" class="btn-primary" id="runBtn" onclick="startGen()">🚀 Generate Single Clip</button>
        <button type="button" class="btn-danger" id="stopBtn" onclick="stopGen()" disabled>⏹ Stop</button>
      </div>
    </div>
  </div>

  <!-- RIGHT COLUMN: REAL-TIME MAC STATS & LIVE LOGS -->
  <div>
    <div class="card">
      <h2>📊 Live Apple Silicon Hardware Telemetry</h2>
      <div class="stats-grid">
        <div class="stat-box">
          <div class="stat-label">CPU Load</div>
          <div class="stat-val" id="statCpu">--</div>
          <div class="stat-sub">System-wide active</div>
        </div>
        <div class="stat-box">
          <div class="stat-label">GPU (Metal)</div>
          <div class="stat-val" id="statGpu">--</div>
          <div class="stat-sub" id="statPower">AGX Accelerator</div>
        </div>
        <div class="stat-box">
          <div class="stat-label">Temperature</div>
          <div class="stat-val" id="statTemp">--</div>
          <div class="stat-sub">Apple Silicon Die (°C)</div>
        </div>
        <div class="stat-box">
          <div class="stat-label">Unified RAM</div>
          <div class="stat-val" id="statRam">--</div>
          <div class="bar-bg"><div class="bar-fill" id="ramBar"></div></div>
        </div>
        <div class="stat-box">
          <div class="stat-label">Swap Memory</div>
          <div class="stat-val" id="statSwap">--</div>
          <div class="stat-sub" id="statSwapSub">macOS VM Swap</div>
        </div>
        <div class="stat-box">
          <div class="stat-label">Fan Speed</div>
          <div class="stat-val" id="statFan">--</div>
          <div class="stat-sub" id="statTime">Updated --</div>
        </div>
      </div>

      <div class="meta-box" id="metaBox">
        <strong>Last Saved Output & Reproducibility Metadata:</strong> None yet. All videos save embedded MP4 metadata + a matching <code>.json</code> preset file in <code>/Volumes/ComfyUI/LTX/outputs/</code>.
      </div>
      <video id="outputVideoPlayer" controls style="display:none;"></video>
    </div>

    <div class="card">
      <h2>📟 Live Execution Logs</h2>
      <pre id="logsBox">Ready for generation.</pre>
    </div>
  </div>
</div>

<script>
const SYNONYMS = __SYNONYMS_JSON__;
const V2V_TRANSFORMS = __V2V_TRANSFORMS_JSON__;
const IDENTITY_DEFAULTS = __IDENTITY_DEFAULTS_JSON__;
const CINEMATIC_TEMPLATES = __CINEMATIC_TEMPLATES_JSON__;
let imagesData = { start: null, end: null };
let videoData = null;
let serverV2vPath = null;
let lastGeneratedServerPath = null;
let activeMatchIndex = -1;
let lastVideoUrl = "";

let queueItems = [
  {
    id: 1,
    action: IDENTITY_DEFAULTS.actions[0],
    prompt: "",
    duration_sec: 3.5,
    link_prev: false,
    strength: 0.85,
    status: "pending",
    output_file: "",
    video_url: ""
  },
  {
    id: 2,
    action: IDENTITY_DEFAULTS.actions[1],
    prompt: "",
    duration_sec: 4.5,
    link_prev: true,
    strength: 0.82,
    status: "pending",
    output_file: "",
    video_url: ""
  },
  {
    id: 3,
    action: IDENTITY_DEFAULTS.actions[2],
    prompt: "",
    duration_sec: 4.0,
    link_prev: true,
    strength: 0.82,
    status: "pending",
    output_file: "",
    video_url: ""
  }
];

const ACTION_MARKER = "[ACTION & CAMERA — VARIABIL PER CLIP]:";
const LOOK_MARKER = "[LIGHTING & LOOK — CONSISTENT]:";

function getIdentityAnchor() {
  const el = document.getElementById('identityAnchor');
  return ((el && el.value) || IDENTITY_DEFAULTS.anchor).trim();
}
function getLookBlock() {
  const el = document.getElementById('lookBlock');
  return ((el && el.value) || IDENTITY_DEFAULTS.look).trim();
}
function composeClipPrompt(actionText) {
  const parts = [];
  const anchor = getIdentityAnchor();
  if (anchor) parts.push("[IDENTITY ANCHOR — FIX]:\\n" + anchor);
  parts.push(ACTION_MARKER + "\\n" + String(actionText || "").trim());
  const look = getLookBlock();
  if (look) parts.push(LOOK_MARKER + "\\n" + look);
  return parts.join("\\n\\n");
}
function extractClipAction(text) {
  const raw = String(text || "");
  const i = raw.indexOf(ACTION_MARKER);
  if (i >= 0) {
    let rest = raw.slice(i + ACTION_MARKER.length).trim();
    const j = rest.indexOf(LOOK_MARKER);
    if (j >= 0) rest = rest.slice(0, j).trim();
    return rest;
  }
  let t = raw.trim();
  const anchor = getIdentityAnchor();
  if (anchor && t.indexOf(anchor) === 0) t = t.slice(anchor.length).trim();
  const look = getLookBlock();
  if (look && t.endsWith(look)) t = t.slice(0, -look.length).trim();
  return t;
}
function applyIdentityToQueue() {
  queueItems.forEach(item => {
    const action = item.action || extractClipAction(item.prompt);
    item.action = action;
    item.prompt = composeClipPrompt(action);
  });
  renderQueue();
}

function describeTemplate() {
  const key = document.getElementById('templateSelect').value;
  const tpl = CINEMATIC_TEMPLATES[key];
  const hint = document.getElementById('templateHint');
  if (!tpl) {
    hint.textContent = 'Load a ready-made multi-shot sequence, then fine-tune each clip. The identity anchor and look block are applied automatically.';
    return;
  }
  let total = 0;
  tpl.clips.forEach(c => { total += parseFloat(c.duration_sec) || 0; });
  hint.textContent = tpl.description + ' ' + tpl.clips.length + ' clips, about ' + total.toFixed(1) + 's before last-frame extension.';
}

function loadCinematicTemplate() {
  const key = document.getElementById('templateSelect').value;
  const tpl = CINEMATIC_TEMPLATES[key];
  if (!tpl) return;
  if (queueItems.length > 0 && !confirm('Replace the current storyboard queue with the "' + tpl.label + '" template?')) return;
  const base = Date.now();
  queueItems = tpl.clips.map((c, idx) => ({
    id: base + idx,
    action: c.action,
    prompt: composeClipPrompt(c.action),
    duration_sec: c.duration_sec || 4.0,
    link_prev: idx > 0,
    strength: c.strength || 0.82,
    status: 'pending',
    output_file: '',
    video_url: ''
  }));
  renderQueue();
  describeTemplate();
}

function computeValidFrames(sec, fps) {
  const s = Math.max(0.5, Math.min(20.0, parseFloat(sec) || 4.0));
  const f = Math.max(12, Math.min(50, parseInt(fps) || 24));
  const raw = Math.round(s * f);
  const k = Math.max(1, Math.round((raw - 1) / 8));
  let frames = 8 * k + 1;
  while (frames > 1001) frames -= 8;
  return frames;
}

function estimateComplexityDuration(promptText) {
  const clean = (promptText || "").replace(/\\*\\*(.*?)\\*\\*/g, '$1').trim();
  if (!clean) return 3.0;
  const words = clean.split(/\\s+/).length;
  const clauses = clean.split(/[,.;:]+/).filter(Boolean).length;
  const actionTerms = (clean.match(/\\b(then|followed by|while|transitions|slowly|pan|zoom|orbit|track|transforms|turns|walks|runs|flies|explodes|emerges)\\b/gi) || []).length;
  let sec = 2.5 + (words * 0.14) + (clauses * 0.5) + (actionTerms * 0.8);
  sec = Math.round(sec * 2) / 2;
  return Math.max(2.0, Math.min(20.0, sec));
}

function syncSingleDurationToFrames() {
  const sec = parseFloat(document.getElementById('singleDuration').value) || 2.0;
  const fps = parseInt(document.getElementById('fps').value) || 24;
  document.getElementById('frames').value = computeValidFrames(sec, fps);
  check16GbAdvisory();
}

function syncFramesToDuration() {
  const frames = parseInt(document.getElementById('frames').value) || 49;
  const fps = parseInt(document.getElementById('fps').value) || 24;
  const sec = Math.min(20.0, Math.max(0.5, Math.round((frames / fps) * 10) / 10));
  document.getElementById('singleDuration').value = sec;
  check16GbAdvisory();
}

function applyResPreset() {
  const val = document.getElementById('resPreset').value;
  if (val === 'custom') return;
  const [w, h] = val.split('x').map(Number);
  document.getElementById('width').value = w;
  document.getElementById('height').value = h;
  if (w >= 1280 || h >= 1280) {
    if (parseInt(document.getElementById('tileSpatial').value) < 2) {
      document.getElementById('tileSpatial').value = 2;
    }
  }
  check16GbAdvisory();
}

function check16GbAdvisory() {
  const w = parseInt(document.getElementById('width').value) || 512;
  const h = parseInt(document.getElementById('height').value) || 320;
  const frames = parseInt(document.getElementById('frames').value) || 49;
  const note = document.getElementById('advisoryNote');
  const warnings = [];
  if (w * h >= 1280 * 704) {
    warnings.push("HD/1080p on 16GB RAM: keep Tile Spatial ≥ 2 and Tile Frames ≥ 2 to prevent Metal OOM/swap.");
  }
  if (frames > 145) {
    warnings.push(`High frame count (${frames} frames): enable Tile Frames = 4 on 16GB Unified Memory.`);
  }
  if (warnings.length > 0) {
    note.textContent = "⚠️ 16GB Advisory: " + warnings.join(" ");
    note.style.display = "block";
  } else {
    note.style.display = "none";
  }
}

function updateQueueSummary() {
  const fps = parseInt(document.getElementById('fps').value) || 24;
  let totalSec = 0;
  let totalFrames = 0;
  queueItems.forEach(item => {
    const d = parseFloat(item.duration_sec) || 4.0;
    const f = computeValidFrames(d, fps);
    totalSec += (f / fps);
    totalFrames += f;
  });
  const mins = Math.floor(totalSec / 60);
  const remSec = (totalSec % 60).toFixed(1);
  document.getElementById('queueSummary').innerHTML =
    `<span>Total Clips: <strong>${queueItems.length}</strong></span>` +
    `<span>Est. Movie Length: <strong>${mins}m ${remSec}s</strong> (${totalSec.toFixed(1)}s • ${totalFrames} frames @ ${fps} FPS)</span>`;
}

function renderQueue() {
  const container = document.getElementById('queueList');
  const fps = parseInt(document.getElementById('fps').value) || 24;
  container.innerHTML = '';
  queueItems.forEach((item, idx) => {
    const dur = parseFloat(item.duration_sec) || 4.0;
    const calcFrames = computeValidFrames(dur, fps);
    const actualSec = (calcFrames / fps).toFixed(2);
    const div = document.createElement('div');
    div.className = `q-item ${item.status}`;
    div.innerHTML = `
      <div class="q-header">
        <div>
          <strong>Clip #${idx + 1}</strong>
          <span class="q-badge ${item.status}">${item.status}</span>
          <span class="q-calc">[${actualSec}s • ${calcFrames}f @ ${fps}fps]</span>
          ${item.output_file ? `<code style="font-size:0.72rem; color:#9ca3af;">${item.output_file.split('/').pop()}</code>` : ''}
        </div>
        <div style="display:flex; gap:5px;">
          <button type="button" class="btn-secondary" style="padding:3px 7px; font-size:0.74rem;" onclick="autoDurationItem(${idx})" title="Estimate seconds from prompt complexity">⏱️ Auto-Sec</button>
          <button type="button" class="btn-enhance" style="padding:3px 8px; font-size:0.75rem;" onclick="enhanceQueueItem(${idx})">✨ Gemma</button>
          ${item.status !== 'pending' ? `<button type="button" class="btn-secondary" style="padding:3px 8px; font-size:0.75rem;" onclick="resetQueueItem(${idx})">↺ Reset</button>` : ''}
          <button type="button" class="btn-danger" style="padding:3px 8px; font-size:0.75rem;" onclick="removeQueueItem(${idx})">✕</button>
        </div>
      </div>
      <textarea rows="6" onchange="updateQueuePrompt(${idx}, this.value)" placeholder="Describe this segment...">${String(item.prompt || composeClipPrompt(item.action)).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")}</textarea>
      <div class="q-controls">
        <span>Duration (s):</span>
        <input type="number" value="${dur}" step="0.5" min="0.5" max="20.0" onchange="updateQueueDuration(${idx}, this.value)">
        <label style="margin:0; display:flex; align-items:center; gap:5px; color:#e5e7eb; cursor:pointer;">
          <input type="checkbox" ${item.link_prev ? 'checked' : ''} ${idx === 0 ? 'disabled' : ''} onchange="updateQueueLink(${idx}, this.checked)">
          Extend from Clip #${idx} last frame
        </label>
        <span>Strength:</span>
        <input type="number" value="${item.strength}" step="0.05" min="0.1" max="1.0" onchange="updateQueueStrength(${idx}, this.value)">
      </div>
    `;
    container.appendChild(div);
  });
  updateQueueSummary();
}

function addQueueSegment(promptText = "", durSec = null) {
  const idx = queueItems.length;
  const action = String(promptText || "Continuation of the scene with smooth camera motion").trim();
  const d = durSec !== null ? durSec : estimateComplexityDuration(action);
  queueItems.push({
    id: Date.now() + idx,
    action: action,
    prompt: composeClipPrompt(action),
    duration_sec: d,
    link_prev: idx > 0,
    strength: 0.82,
    status: "pending",
    output_file: "",
    video_url: ""
  });
  renderQueue();
}

function addCurrentToQueue() {
  const prompt = document.getElementById('prompt').value.replace(/\\*\\*(.*?)\\*\\*/g, '$1').trim();
  const dur = parseFloat(document.getElementById('singleDuration').value) || estimateComplexityDuration(prompt);
  addQueueSegment(prompt, dur);
}

function updateQueuePrompt(idx, val) {
  queueItems[idx].action = extractClipAction(val);
  queueItems[idx].prompt = val;
}
function updateQueueDuration(idx, val) {
  queueItems[idx].duration_sec = Math.max(0.5, Math.min(20.0, parseFloat(val) || 4.0));
  renderQueue();
}
function autoDurationItem(idx) {
  queueItems[idx].duration_sec = estimateComplexityDuration(queueItems[idx].prompt);
  renderQueue();
}
function autoDurationAll() {
  queueItems.forEach((item, idx) => {
    queueItems[idx].duration_sec = estimateComplexityDuration(item.prompt);
  });
  renderQueue();
}
function updateQueueLink(idx, val) { queueItems[idx].link_prev = val; }
function updateQueueStrength(idx, val) { queueItems[idx].strength = parseFloat(val) || 0.82; }
function resetQueueItem(idx) { queueItems[idx].status = 'pending'; renderQueue(); }
function removeQueueItem(idx) {
  queueItems.splice(idx, 1);
  if (queueItems.length > 0) queueItems[0].link_prev = false;
  renderQueue();
}
function clearQueue() {
  queueItems = [];
  renderQueue();
}

async function enhanceQueueItem(idx) {
  const item = queueItems[idx];
  const mode = item.link_prev ? 'i2v' : 't2v';
  const res = await fetch('/enhance', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt: item.action || extractClipAction(item.prompt), mode })
  });
  const data = await res.json();
  if (data.enhanced) {
    queueItems[idx].action = data.enhanced.replace(/\\*\\*(.*?)\\*\\*/g, '$1');
    queueItems[idx].prompt = composeClipPrompt(queueItems[idx].action);
    renderQueue();
  }
}

async function enhanceAllQueue() {
  const btn = document.getElementById('enhanceAllBtn');
  btn.disabled = true;
  btn.textContent = '⏳ Enhancing Queue...';
  try {
    for (let i = 0; i < queueItems.length; i++) {
      if (queueItems[i].status === 'pending') {
        await enhanceQueueItem(i);
      }
    }
  } finally {
    btn.disabled = false;
    btn.textContent = '✨ Enhance All Pending';
  }
}

function collectBaseSettings() {
  return {
    neg_prompt: document.getElementById('negPrompt').value,
    pipeline_mode: document.getElementById('pipelineMode').value,
    start_img: imagesData.start,
    start_strength: parseFloat(document.getElementById('startStrength').value),
    start_mode: document.getElementById('startMode').value,
    width: parseInt(document.getElementById('width').value),
    height: parseInt(document.getElementById('height').value),
    frames: parseInt(document.getElementById('frames').value),
    fps: Math.max(12, Math.min(50, parseInt(document.getElementById('fps').value) || 24)),
    seed: parseInt(document.getElementById('seed').value),
    stage1_steps: parseInt(document.getElementById('stage1Steps').value),
    stage2_steps: parseInt(document.getElementById('stage2Steps').value),
    gemma_max_len: parseInt(document.getElementById('gemmaMaxLen').value),
    tile_frames: parseInt(document.getElementById('tileFrames').value),
    tile_spatial: parseInt(document.getElementById('tileSpatial').value),
    extra_flags: document.getElementById('extraFlags').value,
    low_ram: document.getElementById('lowRam').checked,
    fp16: document.getElementById('fp16').checked,
    no_audio: document.getElementById('noAudio').checked,
    agx_relax: document.getElementById('agxRelax').checked,
    tea_cache: document.getElementById('teaCache').checked
  };
}

async function startQueue() {
  if (queueItems.length === 0) return;
  const payload = {
    items: queueItems.map(it => Object.assign({}, it, {
      prompt: it.prompt || composeClipPrompt(it.action),
      action: it.action || extractClipAction(it.prompt)
    })),
    settings: collectBaseSettings()
  };
  await fetch('/queue/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
}

async function stopQueue() {
  await fetch('/stop', { method: 'POST' });
}

async function mergeCompletedQueue() {
  const files = queueItems.filter(x => x.status === 'done' && x.output_file).map(x => x.output_file);
  if (files.length < 2) {
    alert('Need at least 2 completed clips in the queue to merge.');
    return;
  }
  await fetch('/queue/merge', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ files })
  });
}

function exportQueueJson() {
  const blob = new Blob([JSON.stringify(queueItems, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `ltx_storyboard_${Date.now()}.json`;
  a.click();
}

function importQueueJson() {
  const file = document.getElementById('importQueueFile').files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = e => {
    try {
      const parsed = JSON.parse(e.target.result);
      if (Array.isArray(parsed)) {
        queueItems = parsed.map((it, idx) => {
          const merged = Object.assign({
            id: Date.now() + idx,
            action: "",
            prompt: "",
            duration_sec: 4.0,
            link_prev: idx > 0,
            strength: 0.82,
            status: "pending",
            output_file: "",
            video_url: ""
          }, it);
          merged.action = merged.action || extractClipAction(merged.prompt);
          merged.prompt = merged.prompt || composeClipPrompt(merged.action);
          return merged;
        });
        renderQueue();
      }
    } catch (err) {
      alert('Invalid JSON file.');
    }
  };
  reader.readAsText(file);
}

function randomSeed() {
  document.getElementById('seed').value = Math.floor(Math.random() * 2147483647);
}

function loadImg(inputId, previewId, key) {
  const files = document.getElementById(inputId).files;
  const img = document.getElementById(previewId);
  if (!files || files.length === 0) {
    imagesData[key] = null;
    img.style.display = 'none';
    return;
  }
  const reader = new FileReader();
  reader.onload = e => {
    imagesData[key] = e.target.result;
    img.src = e.target.result;
    img.style.display = 'block';
  };
  reader.readAsDataURL(files.item(0));
}

function loadVideo() {
  const files = document.getElementById('v2vInput').files;
  const vid = document.getElementById('v2vPreview');
  serverV2vPath = null;
  document.getElementById('serverV2vBadge').style.display = 'none';
  if (!files || files.length === 0) {
    videoData = null;
    vid.style.display = 'none';
    return;
  }
  const reader = new FileReader();
  reader.onload = e => {
    videoData = e.target.result;
    vid.src = e.target.result;
    vid.style.display = 'block';
  };
  reader.readAsDataURL(files.item(0));
}

function useLastOutputAsV2V() {
  if (!lastGeneratedServerPath) {
    alert('Generate a clip first before extending it.');
    return;
  }
  document.getElementById('v2vInput').value = '';
  videoData = null;
  serverV2vPath = lastGeneratedServerPath;
  document.getElementById('v2vTransform').value = 'motion_extend';
  document.getElementById('v2vStrength').value = 0.85;
  document.getElementById('v2vMode').value = 'last_frame_extend';
  const badge = document.getElementById('serverV2vBadge');
  badge.textContent = `✓ Extending from last frame of: ${serverV2vPath.split('/').pop()}`;
  badge.style.display = 'block';
  const vid = document.getElementById('v2vPreview');
  vid.src = lastVideoUrl;
  vid.style.display = 'block';
}

function clearVideo() {
  document.getElementById('v2vInput').value = '';
  videoData = null;
  serverV2vPath = null;
  document.getElementById('serverV2vBadge').style.display = 'none';
  const vid = document.getElementById('v2vPreview');
  vid.removeAttribute('src');
  vid.style.display = 'none';
}

function onTransformChange() {
  const key = document.getElementById('v2vTransform').value;
  const preset = V2V_TRANSFORMS[key];
  if (!preset) return;
  document.getElementById('v2vStrength').value = preset.default_strength;
  document.getElementById('v2vMode').value = preset.default_method;
}

function parseBoldWords() {
  const text = document.getElementById('prompt').value;
  const regex = /\\*\\*(.*?)\\*\\*/g;
  const container = document.getElementById('wordChips');
  container.innerHTML = '';
  let match;
  let idx = 0;
  while ((match = regex.exec(text)) !== null) {
    const word = match[1];
    const currentIdx = idx;
    const chip = document.createElement('span');
    chip.className = 'word-chip';
    chip.textContent = word;
    chip.onclick = () => selectBoldWord(word, currentIdx);
    container.appendChild(chip);
    idx++;
  }
}

function selectBoldWord(word, idx) {
  activeMatchIndex = idx;
  document.getElementById('selectedWord').value = word;
  const select = document.getElementById('altSelect');
  select.innerHTML = '<option value="">-- Choose replacement --</option>';
  const key = word.toLowerCase();
  const options = SYNONYMS[key] || [word, "dramatic", "cinematic", "soft", "vibrant", "smooth", "detailed", "atmospheric"];
  options.forEach(opt => {
    const o = document.createElement('option');
    o.value = opt;
    o.textContent = opt;
    if (opt.toLowerCase() === key) o.selected = true;
    select.appendChild(o);
  });
}

function applyAlternative() {
  const newWord = document.getElementById('altSelect').value;
  if (!newWord || activeMatchIndex < 0) return;
  const textarea = document.getElementById('prompt');
  let count = 0;
  textarea.value = textarea.value.replace(/\\*\\*(.*?)\\*\\*/g, (full, inner) => {
    if (count++ === activeMatchIndex) {
      document.getElementById('selectedWord').value = newWord;
      return `**${newWord}**`;
    }
    return full;
  });
  parseBoldWords();
}

async function highlightLocal() {
  const prompt = document.getElementById('prompt').value;
  const res = await fetch('/highlight', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt })
  });
  const data = await res.json();
  document.getElementById('prompt').value = data.prompt;
  parseBoldWords();
}

async function enhancePrompt() {
  const btn = document.getElementById('enhanceBtn');
  btn.disabled = true;
  btn.textContent = '⏳ Enhancing with Gemma...';
  try {
    const prompt = document.getElementById('prompt').value;
    const mode = (imagesData.start || videoData || serverV2vPath) ? 'i2v' : 't2v';
    const res = await fetch('/enhance', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt, mode })
    });
    const data = await res.json();
    if (data.enhanced) {
      document.getElementById('prompt').value = data.enhanced;
      parseBoldWords();
    }
  } finally {
    btn.disabled = false;
    btn.textContent = '✨ Enhance Prompt (Gemma 3 12B)';
  }
}

async function startGen() {
  const payload = Object.assign(collectBaseSettings(), {
    prompt: document.getElementById('prompt').value,
    start_img: imagesData.start,
    start_strength: parseFloat(document.getElementById('startStrength').value),
    start_mode: document.getElementById('startMode').value,
    end_img: imagesData.end,
    end_strength: parseFloat(document.getElementById('endStrength').value),
    end_mode: document.getElementById('endMode').value,
    v2v_video: videoData,
    v2v_server_path: serverV2vPath,
    v2v_transform: document.getElementById('v2vTransform').value,
    v2v_strength: parseFloat(document.getElementById('v2vStrength').value),
    v2v_mode: document.getElementById('v2vMode').value
  });
  await fetch('/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
}

async function stopGen() {
  await fetch('/stop', { method: 'POST' });
}

setInterval(async () => {
  try {
    const res = await fetch('/status');
    const data = await res.json();
    const box = document.getElementById('logsBox');
    box.textContent = data.logs;
    box.scrollTop = box.scrollHeight;

    document.getElementById('runBtn').disabled = data.running;
    document.getElementById('stopBtn').disabled = !data.running;
    document.getElementById('runQueueBtn').disabled = data.running || data.queue_running;
    document.getElementById('stopQueueBtn').disabled = !data.running && !data.queue_running;

    if (Array.isArray(data.queue_items) && data.queue_items.length > 0 && (data.queue_running || queueItems.some(q => q.status === 'running'))) {
      queueItems = data.queue_items;
      renderQueue();
    }

    if (data.stats) {
      document.getElementById('statCpu').textContent = data.stats.cpu_pct;
      document.getElementById('statGpu').textContent = data.stats.gpu_pct;
      document.getElementById('statPower').textContent = data.stats.sys_power ? `System: ${data.stats.sys_power}` : 'AGX Accelerator';
      document.getElementById('statTemp').textContent = data.stats.temp_c;
      document.getElementById('statRam').textContent = `${data.stats.ram_used_gb} / ${data.stats.ram_total_gb} GB`;
      document.getElementById('ramBar').style.width = `${data.stats.ram_pct}%`;
      document.getElementById('statSwap').textContent = data.stats.swap_used;
      document.getElementById('statSwapSub').textContent = `Total: ${data.stats.swap_total}`;
      document.getElementById('statFan').textContent = data.stats.fan_rpm;
      document.getElementById('statTime').textContent = `Updated ${data.stats.timestamp}`;
    }

    if (data.last_video_path) {
      lastGeneratedServerPath = data.last_video_path;
    }

    if (data.video_url && data.video_url !== lastVideoUrl) {
      lastVideoUrl = data.video_url;
      const player = document.getElementById('outputVideoPlayer');
      player.src = data.video_url;
      player.style.display = 'block';
    }

    if (data.last_metadata) {
      document.getElementById('metaBox').innerHTML =
        `<strong>Saved File:</strong> <code>${data.last_metadata.output_file}</code><br>` +
        `<strong>Reproducible Seed:</strong> <code>${data.last_metadata.seed}</code> | ` +
        `<strong>Metadata JSON:</strong> <code>${data.last_metadata.metadata_json}</code>`;
    }
  } catch (e) {}
}, 1000);

document.getElementById('identityAnchor').value = IDENTITY_DEFAULTS.anchor;
document.getElementById('lookBlock').value = IDENTITY_DEFAULTS.look;
parseBoldWords();
syncSingleDurationToFrames();
applyIdentityToQueue();
</script>
</body>
</html>
"""

_V2V_OPTIONS_HTML = "\n".join(
    f'<option value="{k}">{v["label"]}</option>' for k, v in V2V_TRANSFORMS.items()
)
_CINEMATIC_TEMPLATE_OPTIONS_HTML = (
    '<option value="">— choose a cinematic template —</option>'
    + "\n".join(
        f'<option value="{k}">{v["label"]}</option>'
        for k, v in CINEMATIC_TEMPLATES.items()
    )
)
HTML_PAGE = (
    HTML_PAGE
    .replace("__SYNONYMS_JSON__", json.dumps(SYNONYMS))
    .replace("__V2V_TRANSFORMS_JSON__", json.dumps(V2V_TRANSFORMS))
    .replace("__V2V_TRANSFORM_OPTIONS__", _V2V_OPTIONS_HTML)
    .replace("__CINEMATIC_TEMPLATES_JSON__", json.dumps(CINEMATIC_TEMPLATES, ensure_ascii=True))
    .replace("__CINEMATIC_TEMPLATE_OPTIONS__", _CINEMATIC_TEMPLATE_OPTIONS_HTML)
    .replace("__IDENTITY_DEFAULTS_JSON__", json.dumps({
        "anchor": IDENTITY_ANCHOR_DEFAULT,
        "look": LOOK_BLOCK_DEFAULT,
        "actions": CLIP_ACTIONS_DEFAULT,
    }, ensure_ascii=False))
)

CURRENT_PROC = None


def run_enhance_worker(prompt: str, mode: str) -> str:
    clean_prompt = strip_bold_markers(prompt)
    cmd = [LTX_BIN, "enhance", "--prompt", clean_prompt, "--mode", mode]
    env = os.environ.copy()
    env["AGX_RELAX_CDM_CTXSTORE_TIMEOUT"] = "1"
    env["LTX2_GEMMA_MAX_LENGTH"] = "256"

    with LOCK:
        STATE["enhancing"] = True
        STATE["logs"] += f"\n[Enhance] Running: {' '.join(cmd)}\n"

    try:
        out = subprocess.check_output(cmd, cwd=WORK_DIR, env=env, stderr=subprocess.STDOUT, text=True)
        lines = [ln.strip() for ln in out.splitlines() if ln.strip() and not ln.startswith("[") and "Fetching" not in ln and "Download" not in ln]
        enhanced_raw = lines[-1] if lines else clean_prompt
        highlighted = highlight_changeable_words(enhanced_raw)
        with LOCK:
            STATE["logs"] += f"[Enhance] Result: {enhanced_raw}\n"
        return highlighted
    except subprocess.CalledProcessError as e:
        with LOCK:
            STATE["logs"] += f"[Enhance Error] {e.output}\n"
        return prompt
    finally:
        with LOCK:
            STATE["enhancing"] = False


def extract_video_keyframes(video_path: str, num_keyframes: int, target_frames: int, temp_files: list) -> list[tuple[str, str]]:
    """Extract evenly spaced PNG frames from a source video for multi-keyframe V2V conditioning."""
    ffmpeg_bin = _find_cli_bin("ffmpeg")
    if not ffmpeg_bin:
        return []
    keyframe_args = []
    indices = [round(i * (target_frames - 1) / max(1, num_keyframes - 1)) for i in range(num_keyframes)]
    for i, frame_idx in enumerate(indices):
        tf = tempfile.NamedTemporaryFile(suffix=f"_kf{i}.png", delete=False)
        tf.close()
        temp_files.append(tf.name)
        cmd = [
            ffmpeg_bin, "-y", "-i", video_path,
            "-vf", f"select='eq(n\\,{frame_idx})'",
            "-vframes", "1", tf.name,
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.exists(tf.name) and os.path.getsize(tf.name) > 0:
            pos_str = "0" if i == 0 else ("last" if i == num_keyframes - 1 else str(frame_idx))
            keyframe_args.append((tf.name, pos_str))
    return keyframe_args


def extract_last_video_frame(video_path: str, temp_files: list) -> str | None:
    """Extract the final frame of an input video to extend it into a new clip."""
    ffmpeg_bin = _find_cli_bin("ffmpeg")
    if not ffmpeg_bin:
        return None
    tf = tempfile.NamedTemporaryFile(suffix="_last.png", delete=False)
    tf.close()
    temp_files.append(tf.name)
    cmd = [ffmpeg_bin, "-y", "-sseof", "-0.1", "-i", video_path, "-update", "1", "-q:v", "2", tf.name]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(tf.name) and os.path.getsize(tf.name) > 0:
        return tf.name
    return None


def embed_mp4_metadata(mp4_path: Path, meta_dict: dict):
    ffmpeg_bin = _find_cli_bin("ffmpeg")
    if not ffmpeg_bin or not mp4_path.exists():
        return
    tmp_mp4 = mp4_path.with_suffix(".meta.mp4")
    meta_str = json.dumps(meta_dict, ensure_ascii=False)
    cmd = [
        ffmpeg_bin, "-y", "-i", str(mp4_path),
        "-c", "copy",
        "-movflags", "use_metadata_tags",
        "-metadata", f"comment={meta_str}",
        "-metadata", f"description={meta_dict.get('prompt', '')}",
        "-metadata", f"seed={meta_dict.get('seed', '')}",
        str(tmp_mp4),
    ]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if res.returncode == 0 and tmp_mp4.exists():
        tmp_mp4.replace(mp4_path)


def execute_single_generation(params: dict, file_prefix: str = "ltx23") -> tuple[bool, str]:
    """Run a single LTX-2.3 MLX generation synchronously; returns (success, output_path)."""
    global CURRENT_PROC
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_file = OUTPUT_DIR / f"{file_prefix}_{timestamp}.mp4"
    meta_file = OUTPUT_DIR / f"{file_prefix}_{timestamp}.json"

    base_prompt = strip_bold_markers(params.get("prompt", ""))
    transform_key = params.get("v2v_transform", "none")
    transform_cfg = V2V_TRANSFORMS.get(transform_key, V2V_TRANSFORMS["none"])

    has_v2v = bool(params.get("v2v_video") or params.get("v2v_server_path"))
    if has_v2v and transform_key != "none":
        clean_prompt = f"{transform_cfg['prompt_prefix']}{base_prompt}{transform_cfg['prompt_suffix']}".strip()
    else:
        clean_prompt = base_prompt

    seed = int(params.get("seed", -1))
    if seed < 0:
        seed = random.randint(0, 2147483647)

    fps = max(12, min(50, int(params.get("fps", 24))))
    if "duration_sec" in params and params["duration_sec"] is not None:
        frames = seconds_to_ltx_frames(float(params["duration_sec"]), fps)
    else:
        raw_f = max(9, min(1001, int(params.get("frames", 49))))
        k = max(1, round((raw_f - 1) / 8))
        frames = 8 * k + 1

    width = max(256, min(1920, (int(params.get("width", 512)) // 64) * 64))
    height = max(256, min(1920, (int(params.get("height", 320)) // 64) * 64))

    temp_files = []
    cmd = [
        LTX_BIN, "generate",
        "--model", MODEL_DIR,
        "--prompt", clean_prompt,
        params.get("pipeline_mode", "--distilled"),
        "-W", str(width),
        "-H", str(height),
        "-f", str(frames),
        "--frame-rate", str(fps),
        "--seed", str(seed),
        "-o", str(out_file),
    ]

    if params.get("low_ram"):
        cmd.append("--low-ram")
    if params.get("tea_cache"):
        cmd.append("--enable-teacache")
    if params.get("no_audio") and NO_AUDIO_CLI_FLAG:
        cmd.append(NO_AUDIO_CLI_FLAG)
    if params.get("neg_prompt", "").strip():
        cmd.extend(["--negative-prompt", params["neg_prompt"].strip()])
    if int(params.get("stage1_steps", 0)) > 0:
        cmd.extend(["--stage1-steps", str(int(params["stage1_steps"]))])
    if int(params.get("stage2_steps", 0)) > 0:
        cmd.extend(["--stage2-steps", str(int(params["stage2_steps"]))])
    if int(params.get("tile_frames", 1)) > 1:
        cmd.extend(["--tile-frames", str(int(params["tile_frames"]))])
    if int(params.get("tile_spatial", 1)) > 1:
        cmd.extend(["--tile-spatial", str(int(params["tile_spatial"]))])

    # Image-to-Video conditioning
    if params.get("start_img"):
        _, encoded = params["start_img"].split(",", 1)
        tf = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tf.write(base64.b64decode(encoded))
        tf.close()
        temp_files.append(tf.name)
        cmd.extend(["--image", tf.name, "0", str(params.get("start_strength", 0.85)), params.get("start_mode", "auto")])

    if params.get("end_img"):
        _, encoded = params["end_img"].split(",", 1)
        tf = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tf.write(base64.b64decode(encoded))
        tf.close()
        temp_files.append(tf.name)
        cmd.extend(["--image", tf.name, "last", str(params.get("end_strength", 0.85)), params.get("end_mode", "guide")])

    # Video-to-Video conditioning
    source_video_path = None
    if params.get("v2v_server_path") and os.path.exists(params["v2v_server_path"]):
        source_video_path = params["v2v_server_path"]
    elif params.get("v2v_video"):
        header, encoded = params["v2v_video"].split(",", 1)
        ext = ".mov" if "quicktime" in header else ".mp4"
        tv = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
        tv.write(base64.b64decode(encoded))
        tv.close()
        temp_files.append(tv.name)
        source_video_path = tv.name

    if source_video_path:
        v2v_strength = str(params.get("v2v_strength", 0.75))
        v2v_mode = params.get("v2v_mode", "auto")

        if v2v_mode == "last_frame_extend":
            last_png = extract_last_video_frame(source_video_path, temp_files)
            if last_png:
                cmd.extend(["--image", last_png, "0", v2v_strength, "auto"])
        elif (v2v_mode == "native_video") or (v2v_mode == "auto" and V2V_CLI_FLAG != "keyframes_fallback"):
            flag = V2V_CLI_FLAG if V2V_CLI_FLAG != "keyframes_fallback" else "--video"
            cmd.extend([flag, source_video_path, v2v_strength])
        else:
            num_kf = 8 if v2v_mode in ("keyframes_8", "auto") else 4
            kfs = extract_video_keyframes(source_video_path, num_kf, frames, temp_files)
            for kf_path, pos_str in kfs:
                cmd.extend(["--image", kf_path, pos_str, v2v_strength, "guide"])

    extra = params.get("extra_flags", "").strip()
    if extra:
        cmd.extend(extra.split())

    env = os.environ.copy()
    if params.get("agx_relax", True):
        env["AGX_RELAX_CDM_CTXSTORE_TIMEOUT"] = "1"
    env["LTX2_GEMMA_MAX_LENGTH"] = str(int(params.get("gemma_max_len", 256)))
    env["LTX2_DIT_EVAL_EVERY"] = "4"
    if params.get("fp16", True):
        env["LTX2_COMPUTE_DTYPE"] = "float16"

    repro_metadata = {
        "created_at": datetime.now().isoformat(),
        "model": MODEL_DIR,
        "output_file": str(out_file),
        "metadata_json": str(meta_file),
        "prompt": clean_prompt,
        "raw_highlighted_prompt": params.get("prompt", ""),
        "negative_prompt": params.get("neg_prompt", ""),
        "seed": seed,
        "pipeline_mode": params.get("pipeline_mode"),
        "width": width,
        "height": height,
        "frames": frames,
        "fps": fps,
        "duration_sec": round(frames / fps, 2),
        "no_audio": bool(params.get("no_audio") and NO_AUDIO_CLI_FLAG),
        "stage1_steps": params.get("stage1_steps"),
        "stage2_steps": params.get("stage2_steps"),
        "tile_frames": params.get("tile_frames"),
        "tile_spatial": params.get("tile_spatial"),
        "low_ram": params.get("low_ram"),
        "fp16": params.get("fp16"),
        "has_start_image": bool(params.get("start_img")),
        "start_strength": params.get("start_strength"),
        "start_mode": params.get("start_mode"),
        "has_end_image": bool(params.get("end_img")),
        "end_strength": params.get("end_strength"),
        "end_mode": params.get("end_mode"),
        "has_v2v_video": has_v2v,
        "v2v_source": source_video_path or "",
        "v2v_transform": transform_key,
        "v2v_strength": params.get("v2v_strength"),
        "v2v_mode": params.get("v2v_mode"),
        "extra_flags": extra,
        "command": " ".join(cmd),
    }

    with LOCK:
        STATE["running"] = True
        STATE["last_seed"] = seed
        STATE["logs"] += f"\n[Seed: {seed} | {width}x{height} | {frames}f @ {fps}fps ({round(frames/fps,2)}s)] Executing:\n{' '.join(cmd)}\n\n"

    success = False
    try:
        CURRENT_PROC = subprocess.Popen(
            cmd,
            cwd=WORK_DIR,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert CURRENT_PROC.stdout is not None
        for line in CURRENT_PROC.stdout:
            with LOCK:
                STATE["logs"] += line
                if len(STATE["logs"]) > 24000:
                    STATE["logs"] = STATE["logs"][-18000:]
        CURRENT_PROC.wait()
        rc = CURRENT_PROC.returncode

        if rc == 0 and out_file.exists():
            meta_file.write_text(json.dumps(repro_metadata, indent=2, ensure_ascii=False), encoding="utf-8")
            embed_mp4_metadata(out_file, repro_metadata)
            with LOCK:
                STATE["logs"] += f"\n[Done] Saved video: {out_file}\n[Done] Saved metadata: {meta_file}\n"
                STATE["video_url"] = f"/outputs/{out_file.name}"
                STATE["last_video_path"] = str(out_file)
                STATE["last_metadata"] = repro_metadata
            success = True
        else:
            with LOCK:
                STATE["logs"] += f"\n[Stopped/Error] Process exited with code {rc}\n"
    finally:
        CURRENT_PROC = None
        with LOCK:
            STATE["running"] = False
        for tf_path in temp_files:
            if os.path.exists(tf_path):
                os.remove(tf_path)

    return success, str(out_file)


def run_single_worker(params: dict):
    with LOCK:
        STATE["logs"] = ""
    execute_single_generation(params, file_prefix="ltx23")


def run_queue_worker(items: list, settings: dict):
    with LOCK:
        STATE["queue_running"] = True
        STATE["queue_stop_requested"] = False
        STATE["queue_items"] = items
        STATE["logs"] = f"[Storyboard Queue] Starting batch of {len(items)} segments...\n"

    prev_output_path = ""
    try:
        for idx, item in enumerate(items):
            with LOCK:
                if STATE["queue_stop_requested"]:
                    STATE["logs"] += "\n[Storyboard Queue] Stopped by user.\n"
                    break

            if item.get("status") == "done" and item.get("output_file") and os.path.exists(item["output_file"]):
                prev_output_path = item["output_file"]
                continue

            dur_sec = float(item.get("duration_sec", 4.0))
            with LOCK:
                STATE["queue_current_idx"] = idx
                STATE["queue_items"][idx]["status"] = "running"
                STATE["logs"] += f"\n=== [Segment {idx + 1}/{len(items)} | Target: {dur_sec}s] ===\n"

            job_params = dict(settings)
            job_params["prompt"] = item.get("prompt", "")
            job_params["duration_sec"] = dur_sec

            # Start Image is Frame 0 of the storyboard: applied to the FIRST segment only.
            # A per-item image (from an imported JSON storyboard) overrides the global one.
            if item.get("start_img"):
                job_params["start_img"] = item["start_img"]
                job_params["start_strength"] = item.get("start_strength", settings.get("start_strength", 0.85))
                job_params["start_mode"] = item.get("start_mode", settings.get("start_mode", "auto"))
            if idx != 0 and not item.get("start_img"):
                for key in ("start_img", "start_strength", "start_mode"):
                    job_params.pop(key, None)

            if item.get("link_prev") and prev_output_path and os.path.exists(prev_output_path):
                job_params["v2v_server_path"] = prev_output_path
                job_params["v2v_mode"] = "last_frame_extend"
                job_params["v2v_strength"] = float(item.get("strength", 0.82))
                # i2v and v2v are mutually exclusive conditioning paths.
                for key in ("start_img", "start_strength", "start_mode"):
                    job_params.pop(key, None)

            if job_params.get("start_img"):
                with LOCK:
                    STATE["logs"] += "  [Start Image] Using uploaded frame as Frame 0 for this segment.\n"

            ok, out_path = execute_single_generation(job_params, file_prefix=f"seg{idx + 1:02d}")
            with LOCK:
                if ok:
                    STATE["queue_items"][idx]["status"] = "done"
                    STATE["queue_items"][idx]["output_file"] = out_path
                    STATE["queue_items"][idx]["video_url"] = f"/outputs/{Path(out_path).name}"
                    STATE["logs"] += f"\n[Storyboard Queue] Segment #{idx + 1} status -> done.\n"
                    prev_output_path = out_path
                else:
                    STATE["queue_items"][idx]["status"] = "error"
                    STATE["logs"] += f"\n[Storyboard Queue] Halted at Segment #{idx + 1}.\n"
                    break
        with LOCK:
            if not STATE["queue_stop_requested"] and all(it.get("status") == "done" for it in STATE["queue_items"]):
                STATE["logs"] += "\n[Storyboard Queue] All segments completed (status: done).\n"
    finally:
        with LOCK:
            for it in STATE["queue_items"]:
                if it.get("status") == "running":
                    it["status"] = "done" if it.get("output_file") and os.path.exists(it["output_file"]) else "pending"
            STATE["queue_running"] = False
            STATE["queue_current_idx"] = -1


def merge_videos_worker(file_paths: list[str]):
    ffmpeg_bin = _find_cli_bin("ffmpeg")
    if not ffmpeg_bin:
        with LOCK:
            STATE["logs"] += "\n[Merge Error] ffmpeg not found in PATH.\n"
        return
    valid_files = [p for p in file_paths if os.path.exists(p)]
    if len(valid_files) < 2:
        return
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    merged_out = OUTPUT_DIR / f"merged_movie_{timestamp}.mp4"
    list_file = tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8")
    try:
        for p in valid_files:
            escaped = p.replace("'", "'\\''")
            list_file.write(f"file '{escaped}'\n")
        list_file.close()
        cmd = [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", list_file.name, "-c", "copy", str(merged_out)]
        with LOCK:
            STATE["logs"] += f"\n[Merge] Combining {len(valid_files)} clips into {merged_out}...\n"
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        with LOCK:
            if res.returncode == 0 and merged_out.exists():
                STATE["logs"] += f"[Merge Done] Full video saved: {merged_out}\n"
                STATE["video_url"] = f"/outputs/{merged_out.name}"
                STATE["last_video_path"] = str(merged_out)
            else:
                STATE["logs"] += f"[Merge Error]\n{res.stdout}\n"
    finally:
        if os.path.exists(list_file.name):
            os.remove(list_file.name)


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, obj: dict, code: int = 200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/":
            raw = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif self.path == "/status":
            stats = get_mac_stats()
            with LOCK:
                payload = {
                    "running": STATE["running"],
                    "queue_running": STATE["queue_running"],
                    "queue_items": STATE["queue_items"],
                    "logs": STATE["logs"],
                    "video_url": STATE["video_url"],
                    "last_video_path": STATE["last_video_path"],
                    "last_seed": STATE["last_seed"],
                    "last_metadata": STATE["last_metadata"],
                    "stats": stats,
                }
            self._send_json(payload)
        elif self.path.startswith("/outputs/"):
            fname = unquote(self.path.split("/outputs/", 1)[1])
            fpath = (OUTPUT_DIR / fname).resolve()
            if fpath.parent == OUTPUT_DIR.resolve() and fpath.exists():
                data = fpath.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_error(404)
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        data = json.loads(body)

        if self.path == "/highlight":
            highlighted = highlight_changeable_words(data.get("prompt", ""))
            self._send_json({"prompt": highlighted})
        elif self.path == "/enhance":
            enhanced = run_enhance_worker(data.get("prompt", ""), data.get("mode", "t2v"))
            self._send_json({"enhanced": enhanced})
        elif self.path == "/generate":
            with LOCK:
                if STATE["running"] or STATE["queue_running"]:
                    self._send_json({"error": "Already running"}, 409)
                    return
            threading.Thread(target=run_single_worker, args=(data,), daemon=True).start()
            self._send_json({"status": "started"})
        elif self.path == "/queue/start":
            with LOCK:
                if STATE["running"] or STATE["queue_running"]:
                    self._send_json({"error": "Already running"}, 409)
                    return
            threading.Thread(
                target=run_queue_worker,
                args=(data.get("items", []), data.get("settings", {})),
                daemon=True,
            ).start()
            self._send_json({"status": "queue_started"})
        elif self.path == "/queue/merge":
            threading.Thread(target=merge_videos_worker, args=(data.get("files", []),), daemon=True).start()
            self._send_json({"status": "merging"})
        elif self.path == "/stop":
            global CURRENT_PROC
            with LOCK:
                STATE["queue_stop_requested"] = True
            if CURRENT_PROC is not None:
                CURRENT_PROC.terminate()
            self._send_json({"status": "stopping"})
        else:
            self.send_error(404)


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), StudioHandler)
    url = f"http://{HOST}:{PORT}"
    print(f"LTX-2.3 MLX Studio running at {url} (V2V: {V2V_CLI_FLAG}, No-Audio: {NO_AUDIO_CLI_FLAG or 'N/A'})")
    print(f"Model: {MODEL_DIR}\nCLI:   {LTX_BIN}\nOutput:{OUTPUT_DIR}")
    if OPEN_BROWSER:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()