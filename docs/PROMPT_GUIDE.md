# Prompt guide: consistent characters across a storyboard

The storyboard queue is built around a simple idea: **keep the identity fixed, vary only action and camera**. The UI enforces this structure for every clip:

```text
[IDENTITY ANCHOR — FIX]:
<identical in every clip — characters, wardrobe, props, art style>

[ACTION & CAMERA — VARIABIL PER CLIP]:
<what happens in this clip and how the camera moves>

[LIGHTING & LOOK — CONSISTENT]:
<identical in every clip — light, atmosphere, render style>
```

`web_3.py` ships with an editable default (a mother and her little girl riding a horse in a park). Change the anchor and look in section **1b** to match your own reference image, then edit only the per-clip action text.

> **Start from a template.** The **🎬 Cinematic Template** menu in section 2 loads one of ten ready-made multi-shot sequences (Three-Act, Hero's Journey, Product Commercial, Documentary, Music Video, Horror, Travel, Action Chase, Romance, Nature Epic). Each loads with the anchor and look already composed and every clip after the first linked to the previous clip's last frame, so you only need to adjust the action text.

## Writing the identity anchor

Include, in this order:

1. **Medium & style** — e.g. `3D animated feature film, Pixar-inspired, stylized 3D CGI proportions`.
2. **Every recurring character** — age, hair colour and style, skin tone, wardrobe with colours, expression.
3. **Props / animals** — coat colour, markings, tack, scale.
4. **Consistency clause** — e.g. `identical character models, faces, hairstyles and outfits across all shots`.

Keep it a single dense sentence or two. The exact same string is prepended to every clip.

## Writing per-clip action & camera

- One clear action per clip (walk, turn, wave, dismount…).
- Name the shot: `medium-wide tracking shot`, `slow push-in`, `gentle arc`, `tilt-up`.
- Keep segments **3–6 s**; longer clips drift more.
- For continuations, enable **Extend from Clip #N last frame** and use strength `0.78–0.85`.

## Example: mother and daughter on a horse

**Identity anchor**

```text
3D animated feature film character design, a loving mother in her early 30s with shoulder-length wavy chestnut hair, warm fair skin, wearing a soft sage-green knit cardigan over a cream top and light-blue jeans, gently smiling; her cheerful 5-year-old daughter with blonde hair in two small braids, wearing a coral coat and tiny brown boots, sitting upright in the saddle; a gentle chestnut horse with a white blaze on its face and white socks, simple brown leather saddle and reins, standing on a sun-dappled park path; stylized 3D CGI proportions, Pixar-inspired character design, clean detailed textures, identical character models, faces, hairstyles and outfits across all shots,
```

**Look**

```text
warm golden hour sunlight filtering through park trees, soft global illumination, gentle rim light on the mother's hair, the girl's braids and the horse's mane, shallow depth of field, cinematic 3D animation render.
```

**Clip 1 — establish (3.5 s)**

```text
She walks slowly along the sunlit park path beside the horse, one hand resting gently on the saddle, while the little girl waves happily at the camera from the saddle and the horse takes calm, unhurried steps; medium-wide tracking shot, gentle slow camera push-in, both faces clearly visible.
```

**Clip 2 — interaction (4.5 s)**

```text
The girl leans forward and pats the horse's neck, laughing, while the mother looks up at her tenderly and steadies the saddle; the horse lowers its head slightly; smooth slight arc movement of the camera around the trio, shallow depth of field.
```

**Clip 3 — payoff (4.0 s)**

```text
They stop under a large park tree; the mother reaches up and helps the girl slide down from the saddle, both smiling as the girl raises her arms; gentle camera tilt-up revealing golden light through the leaves, soft bokeh.
```

## Practical tips

- Use the **same seed** for all clips when consistency matters; note it from the metadata panel after Clip #1.
- Resolution: `640×384` or `768×448` while iterating; re-run key clips at `1024×576`+ with tiling for the final.
- If the character drifts: lower V2V strength (`0.78–0.80`) or shorten clips.
- If motion is too static: raise V2V strength (`0.85`) or make the action more explicit.
- Enhance each **action** with Gemma, not the whole prompt — the anchor stays untouched.
