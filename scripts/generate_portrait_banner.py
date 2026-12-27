#!/usr/bin/env python3
"""Generate assets/portrait-banner.gif — animated GitHub profile banner.

Pillow only. Reads assets/me.jpg, writes assets/portrait-banner.gif
(900x340, loops forever, target < 5 MB).

Run:  python scripts/generate_portrait_banner.py
      python scripts/generate_portrait_banner.py --preview <dir>
"""

import math
import os
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

# ---------------------------------------------------------------- config ----
W, H = 900, 340
BG = (20, 15, 38)           # #140F26
VIOLET = (139, 92, 246)     # #8B5CF6
LAVENDER = (216, 180, 254)  # #D8B4FE
WHITE = (255, 255, 255)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "me.jpg")
OUT = os.path.join(ROOT, "assets", "portrait-banner.gif")

CROP = (163, 24, 643, 504)  # face-centred square inside the photo's ring
PORTRAIT_D = 300            # portrait circle diameter
PORTRAIT_C = (170, 170)     # circle centre on the banner
DITHER_GRID = 150           # Floyd-Steinberg resolution, upscaled NEAREST x2

WINDOW_R = 68               # soft circle revealing the real photo colours
DRIFT_AX, DRIFT_AY = 58, 24 # elliptical drift, one cycle per loop
WINDOW_BASE = (171, 176)    # sits over the face

FRAME_MS = 80               # 12.5 fps
LOOP_S = 6.4                # 80 frames; drift period == loop period
TYPE_TITLE = (0.0, 0.8)     # "Ankit Jha" types first
TYPE_SUB = (0.8, 2.4)       # then the role line
FADE = (5.5, 6.3)           # text fades out before the loop restarts

TITLE = "Ankit Jha"
SUBTITLE = "Frontend Developer \u00b7 React \u00b7 MERN"

TEXT_X = 382
MAX_TEXT_R = 880
BAR_X = (354, 359)

FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_SEMI = r"C:\Windows\Fonts\seguisb.ttf"


# ------------------------------------------------------------- dithering ----
def _lum(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def fs_dither(gray, dark, light):
    """Two-ink Floyd-Steinberg: shadows -> dark, highlights -> light.

    Inputs are clamped to the two inks' luminance range first — without
    that, very dark regions leak unbounded negative error into the face
    and flatten it to a solid ink. Threshold sits at 40% so skin (the
    photo's midtones) dithers between the inks.
    """
    w, h = gray.size
    lo, hi = _lum(dark), _lum(light)
    lo_i, hi_i = int(round(lo)), int(round(hi))
    src = [min(hi_i, max(lo_i, v)) for v in gray.tobytes()]
    thr = lo + 0.40 * (hi - lo)
    out = Image.new("RGB", (w, h))
    dst = out.load()
    err = [0.0] * (w * h)
    for y in range(h):
        for x in range(w):
            i = y * w + x
            old = src[i] + err[i]
            new = dark if old < thr else light
            dst[x, y] = new
            e = old - _lum(new)
            if x + 1 < w:
                err[i + 1] += e * 7 / 16
            if y + 1 < h:
                if x > 0:
                    err[i + w - 1] += e * 3 / 16
                err[i + w] += e * 5 / 16
                if x + 1 < w:
                    err[i + w + 1] += e * 1 / 16
    return out


def circle_mask(size, blur):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).ellipse((1, 1, size - 2, size - 2), fill=255)
    return m.filter(ImageFilter.GaussianBlur(blur))


def soft_layer(size, draw_fn, color, blur):
    """RGBA layer with solid `color` and a blurred-shape alpha channel.

    Blurring a transparent RGBA layer directly would drag black RGB into
    the alpha tail and darken whatever sits underneath.
    """
    mask = Image.new("L", size, 0)
    draw_fn(ImageDraw.Draw(mask))
    layer = Image.new("RGBA", size, color + (255,))
    layer.putalpha(mask.filter(ImageFilter.GaussianBlur(blur)))
    return layer


# ------------------------------------------------------------ static parts ---
def build_layers():
    photo = Image.open(SRC).convert("RGB").crop(CROP)
    photo = photo.resize((PORTRAIT_D, PORTRAIT_D), Image.Resampling.LANCZOS)
    photo = ImageEnhance.Color(photo).enhance(1.15)

    gray = photo.convert("L").filter(ImageFilter.UnsharpMask(2, 60, 3))
    small = gray.resize((DITHER_GRID, DITHER_GRID), Image.Resampling.BOX)
    dithered = fs_dither(small, VIOLET, LAVENDER).resize(
        (PORTRAIT_D, PORTRAIT_D), Image.Resampling.NEAREST)

    base = Image.new("RGBA", (W, H), BG + (255,))
    glow = soft_layer((W, H),
                      lambda d: d.ellipse((430, 10, 890, 330), fill=26),
                      VIOLET, 46)
    base = Image.alpha_composite(base, glow)

    origin = (PORTRAIT_C[0] - PORTRAIT_D // 2, PORTRAIT_C[1] - PORTRAIT_D // 2)
    base.paste(dithered, origin, circle_mask(PORTRAIT_D, 6))
    return base, photo, origin


# --------------------------------------------------------------- text -------
def build_text_layout():
    scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    title_f = ImageFont.truetype(FONT_BOLD, 64)
    sub_f = ImageFont.truetype(FONT_SEMI, 30)
    while True:
        w = scratch.textbbox((0, 0), SUBTITLE, font=sub_f, anchor="lt")[2]
        if TEXT_X + w <= MAX_TEXT_R or sub_f.size <= 24:
            break
        sub_f = ImageFont.truetype(FONT_SEMI, sub_f.size - 2)

    tb = scratch.textbbox((0, 0), TITLE, font=title_f, anchor="lt")
    sb = scratch.textbbox((0, 0), SUBTITLE, font=sub_f, anchor="lt")
    title_h, sub_h = tb[3] - tb[1], sb[3] - sb[1]
    gap = 22
    top = H // 2 - (title_h + gap + sub_h) // 2
    return {
        "title_f": title_f, "sub_f": sub_f,
        "title_y": top, "sub_y": top + title_h + gap,
        "title_h": title_h, "sub_h": sub_h,
    }


def text_layer(layout, n_title, n_sub, cursor_kind, show_cursor, alpha):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle((BAR_X[0], layout["title_y"] + 8, BAR_X[1],
                         layout["sub_y"] + layout["sub_h"] + 4),
                        radius=2, fill=VIOLET + (255,))
    if n_title:
        t = TITLE[:n_title]
        d.text((TEXT_X, layout["title_y"]), t, font=layout["title_f"],
               fill=WHITE + (255,), anchor="lt")
        if show_cursor and cursor_kind == "title":
            x = TEXT_X + d.textbbox((0, 0), t, font=layout["title_f"],
                                    anchor="lt")[2] + 4
            d.rectangle((x, layout["title_y"] + 10, x + 14,
                         layout["title_y"] + 58), fill=VIOLET + (255,))
    if n_sub:
        s = SUBTITLE[:n_sub]
        d.text((TEXT_X, layout["sub_y"]), s, font=layout["sub_f"],
               fill=LAVENDER + (255,), anchor="lt")
        if show_cursor and cursor_kind == "sub":
            x = TEXT_X + d.textbbox((0, 0), s, font=layout["sub_f"],
                                    anchor="lt")[2] + 4
            d.rectangle((x, layout["sub_y"] + 5, x + 11,
                         layout["sub_y"] + 29), fill=VIOLET + (255,))
    if alpha < 1.0:
        lay.putalpha(lay.getchannel("A").point(lambda v: int(v * alpha)))
    return lay


# --------------------------------------------------------------- frames -----
def typing_state(t):
    """Return (n_title, n_sub, cursor_kind, show_cursor, alpha)."""
    if t < TYPE_TITLE[1]:
        n1 = math.ceil(len(TITLE) * t / TYPE_TITLE[1]) if t > 0 else 0
        return n1, 0, "title", t > 0, 1.0
    if t < TYPE_SUB[1]:
        p = (t - TYPE_SUB[0]) / (TYPE_SUB[1] - TYPE_SUB[0])
        return len(TITLE), max(1, math.ceil(len(SUBTITLE) * p)), "sub", True, 1.0
    alpha = 1.0
    if t >= FADE[0]:
        alpha = max(0.0, 1.0 - (t - FADE[0]) / (FADE[1] - FADE[0]))
    if t < FADE[0]:
        show = ((t - TYPE_SUB[1]) % 0.8) < 0.45   # blink while holding
    else:
        show = alpha > 0                          # cursor fades out with text
    return len(TITLE), len(SUBTITLE), "sub", show, alpha


def frame_at(base, photo, origin, layout, t):
    fr = base.copy()
    ang = 2 * math.pi * t / LOOP_S
    cx = WINDOW_BASE[0] + DRIFT_AX * math.sin(ang)
    cy = WINDOW_BASE[1] + DRIFT_AY * math.sin(ang + math.pi / 2)

    # violet halo around the window
    ph = 2 * (WINDOW_R + 72)
    hr = WINDOW_R + 22
    halo = soft_layer((ph, ph),
                      lambda d: d.ellipse((ph // 2 - hr, ph // 2 - hr,
                                           ph // 2 + hr, ph // 2 + hr),
                                          fill=95),
                      VIOLET, 16)
    fr.alpha_composite(halo, (int(cx - ph // 2), int(cy - ph // 2)))

    # real photo colours inside the soft circle
    wr = WINDOW_R
    win = photo.crop((int(cx - origin[0] - wr), int(cy - origin[1] - wr),
                      int(cx - origin[0] + wr), int(cy - origin[1] + wr)))
    fr.paste(win, (int(cx - wr), int(cy - wr)), circle_mask(wr * 2, 10))

    # soft lavender ring so the circle stays legible over any photo content
    rs = wr * 2 + 12
    ring = soft_layer((rs, rs),
                      lambda d: d.ellipse((6, 6, rs - 7, rs - 7),
                                          outline=110, width=2),
                      LAVENDER, 1.2)
    fr.alpha_composite(ring, (int(cx - rs // 2), int(cy - rs // 2)))

    n1, n2, kind, show, alpha = typing_state(t)
    if alpha > 0 and n1:
        fr.alpha_composite(text_layer(layout, n1, n2, kind, show, alpha))
    return fr.convert("RGB")


# ----------------------------------------------------------------- main -----
def quantize_frames(frames):
    """One shared 256-colour palette for all frames.

    Brand inks take the first four slots, then every 5-5-5 colour bucket is
    collapsed onto its first entry: Pillow's palette matcher may return any
    entry of the correct bucket rather than the exact nearest one, so making
    each bucket internally identical guarantees the exact brand colours
    survive. (Also keeps the pure-Pillow dependency.)
    """
    qw, qh = W // 4, H // 4
    montage = Image.new("RGB", (qw * 3, qh))
    for i, f in enumerate((frames[5], frames[35], frames[70])):
        montage.paste(f.resize((qw, qh), Image.Resampling.BOX), (i * qw, 0))
    cut = montage.quantize(colors=252).getpalette() or []
    brand = [v for color in (BG, VIOLET, LAVENDER, WHITE) for v in color]
    plist = (brand + cut[:252 * 3] + [0] * 768)[:768]

    seen = {}
    for i in range(256):
        entry = plist[i * 3:i * 3 + 3]
        key = (entry[0] >> 3, entry[1] >> 3, entry[2] >> 3)
        if key in seen:
            plist[i * 3:i * 3 + 3] = seen[key]
        else:
            seen[key] = entry

    pal = Image.new("P", (1, 1))
    pal.putpalette(plist)
    return [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]


def main():
    preview_dir = None
    if "--preview" in sys.argv:
        preview_dir = sys.argv[sys.argv.index("--preview") + 1]
        os.makedirs(preview_dir, exist_ok=True)
    if not os.path.exists(SRC):
        sys.exit("missing %s" % SRC)

    base, photo, origin = build_layers()
    layout = build_text_layout()

    n = int(round(LOOP_S * 1000 / FRAME_MS))
    frames = [frame_at(base, photo, origin, layout, i * FRAME_MS / 1000.0)
              for i in range(n)]

    pq = quantize_frames(frames)
    pq[0].save(OUT, save_all=True, append_images=pq[1:], duration=FRAME_MS,
               loop=0, optimize=True, disposal=2)

    size = os.path.getsize(OUT)
    print("wrote %s  %dx%d  %d frames  %.2f MB"
          % (OUT, W, H, n, size / 1e6))
    if size > 5_000_000:
        print("WARNING: over the 5 MB budget")

    if preview_dir:
        times = (0.5, 1.6, 3.0, 6.0)
        for t in times:
            frame_at(base, photo, origin, layout, t).save(
                os.path.join(preview_dir, "preview-t%.1f.png" % t))
        sheet = Image.new("RGB", (W, (H + 10) * len(times)), BG)
        for i, t in enumerate(times):
            sheet.paste(frame_at(base, photo, origin, layout, t),
                        (0, i * (H + 10)))
        sheet.save(os.path.join(preview_dir, "contact-sheet.png"))
        print("previews in %s" % preview_dir)


if __name__ == "__main__":
    main()
