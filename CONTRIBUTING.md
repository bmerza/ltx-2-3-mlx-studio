# Contributing

Thanks for taking the time to improve LTX-2.3 MLX Studio.

## Ground rules

- Keep the project **single-file** (`web_3.py`) and **dependency-free** (Python standard library only). This is a deliberate design choice.
- Do not commit model weights, generated videos, API tokens or personal media.
- Keep the UI self-contained; no external fonts, CDNs or scripts.

## Development

```bash
git clone https://github.com/bmerza/ltx-2-3-mlx-studio.git
cd ltx-2-3-mlx-studio
python3 -m py_compile web_3.py
python3 web_3.py
```

Because the HTML is generated at import time, restart the process and hard-reload the page (`Cmd+Shift+R`) after changing `HTML_PAGE`.

Useful checks before opening a PR:

```bash
# Python syntax
python3 -m py_compile web_3.py

# Extract and syntax-check the embedded JavaScript (requires Node)
python3 - <<'PY'
from pathlib import Path
src = Path('web_3.py').read_text()
html = src.split('HTML_PAGE = """', 1)[1].split('"""', 1)[0]
script = html.split('<script>', 1)[1].split('</script>', 1)[0]
for token, repl in [
    ('__SYNONYMS_JSON__', '{}'),
    ('__V2V_TRANSFORMS_JSON__', '{}'),
    ('__IDENTITY_DEFAULTS_JSON__', '{"anchor":"a","look":"l","actions":[]}'),
]:
    script = script.replace(token, repl)
Path('/tmp/studio_check.js').write_text(script)
PY
node --check /tmp/studio_check.js
```

## Pull requests

- Describe the problem and the approach; include before/after screenshots for UI changes.
- Keep changes focused; avoid unrelated reformatting.
- Note any CLI/model-version assumptions (the wrapper auto-detects some flags, but behavior can change between releases).

## Reporting bugs

Include:

- macOS version and Apple Silicon chip / RAM
- `ltx-2-mlx` and model version
- the prompt and the settings used
- the relevant excerpt from **Live Execution Logs**
- whether the issue happens on a single clip or in the storyboard queue

## License

By contributing you agree that your contributions are licensed under the GNU General Public License v3.0 (see `LICENSE`).
