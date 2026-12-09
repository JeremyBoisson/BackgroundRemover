# -*- coding: utf-8 -*-
"""BackgroundRemover - écriture des fichiers détourés."""
import os
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, PngImagePlugin

# clé -> (libellé, extension, animé ?)
FORMATS = {
    "auto": ("Automatique (PNG pour les images, GIF pour les animations)", None, None),
    "png": ("PNG", ".png", False),
    "webp": ("WebP (sans perte)", ".webp", False),
    "gif": ("GIF transparent", ".gif", True),
    "webp_anim": ("WebP animé (transparence douce)", ".webp", True),
    "apng": ("APNG / PNG animé (transparence douce)", ".png", True),
    "webm": ("Vidéo WebM avec transparence (VP9)", ".webm", True),
    "mov": ("Vidéo MOV avec transparence (ProRes 4444)", ".mov", True),
    "sprite": ("Planche de sprites (PNG)", ".png", True),
    "pngseq": ("Suite d'images PNG (dossier)", "", True),
}

# Compression GIF : niveau -> (nombre de couleurs, échelle)
GIF_LEVELS = {0: (256, 1.0), 1: (128, 1.0), 2: (64, 0.85), 3: (32, 0.7)}


def resolve_format(fmt, animated):
    if fmt == "auto":
        return "gif" if animated else "png"
    if not animated and FORMATS[fmt][2]:
        # format d'animation demandé pour une image fixe
        return {"gif": "gif", "webp_anim": "webp", "apng": "png"}.get(fmt, "png")
    return fmt


def output_path(src, fmt, folder=None, suffix="_sans_fond"):
    base = os.path.splitext(os.path.basename(src))[0] + suffix
    if fmt == "sprite":
        base += "_sprites"
    d = folder or os.path.dirname(src)
    p = os.path.join(d, base + FORMATS[fmt][1])
    i = 2
    while os.path.exists(p):
        p = os.path.join(d, f"{base} ({i}){FORMATS[fmt][1]}")
        i += 1
    return p


# ---------------------------------------------------------------------------
def save(frames, durations, path, fmt, opts=None, loop=0):
    """frames : liste RGBA uint8. opts : matte (r,g,b)|None, alpha_cut (0-255), dither, quality."""
    opts = opts or {}
    if fmt == "png":
        Image.fromarray(frames[0], "RGBA").save(path, optimize=True)
    elif fmt == "webp":
        Image.fromarray(frames[0], "RGBA").save(path, lossless=True, quality=90, method=5, exact=False)
    elif fmt == "gif":
        save_gif(frames, durations, path, opts, loop)
    elif fmt == "webp_anim":
        ims = [Image.fromarray(f, "RGBA") for f in frames]
        lossless = opts.get("quality", 90) >= 100
        ims[0].save(path, save_all=True, append_images=ims[1:], duration=durations, loop=loop,
                    lossless=lossless, quality=opts.get("quality", 90), method=4,
                    background=(0, 0, 0, 0), allow_mixed=False)
    elif fmt == "apng":
        ims = [Image.fromarray(f, "RGBA") for f in frames]
        ims[0].save(path, save_all=True, append_images=ims[1:], duration=durations, loop=loop,
                    default_image=False, disposal=PngImagePlugin.Disposal.OP_BACKGROUND,
                    blend=PngImagePlugin.Blend.OP_SOURCE, optimize=False)
    elif fmt in ("webm", "mov"):
        save_video(frames, durations, path, fmt)
    elif fmt == "sprite":
        save_sprite_sheet(frames, durations, path, opts)
    elif fmt == "pngseq":
        os.makedirs(path, exist_ok=True)
        digits = max(3, len(str(len(frames))))
        stem = os.path.basename(path)
        for i, f in enumerate(frames):
            Image.fromarray(f, "RGBA").save(os.path.join(path, f"{stem}_{i:0{digits}d}.png"), optimize=True)
    else:
        raise ValueError(fmt)
    return path


def save_gif(frames, durations, path, opts, loop=0):
    """Le GIF n'a que deux niveaux de transparence (visible / invisible).
    - matte = None : les bords semi-transparents sont coupés au seuil alpha_cut.
    - matte = couleur : les bords sont fondus vers cette couleur (celle du fond sur
      lequel le GIF sera posé) -> contours lisses, sans crénelage, sur ce fond-là."""
    matte = opts.get("matte")
    cut = int(opts.get("alpha_cut", 128))
    dither = Image.Dither.FLOYDSTEINBERG if opts.get("dither") else Image.Dither.NONE
    ncolors, scale = GIF_LEVELS.get(int(opts.get("gif_level", 0)), GIF_LEVELS[0])
    if scale < 1.0:
        import cv2
        h, w = frames[0].shape[:2]
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        frames = [cv2.resize(f, size, interpolation=cv2.INTER_AREA) for f in frames]

    rgbs, masks = [], []
    for f in frames:
        a = f[..., 3:4].astype(np.float32) / 255.0
        rgb = f[..., :3].astype(np.float32)
        if matte is not None:
            m = np.array(matte, np.float32)
            rgb = rgb * a + m * (1 - a)
        rgbs.append(np.clip(rgb + 0.5, 0, 255).astype(np.uint8))
        masks.append(f[..., 3] >= cut)

    # palette commune à toutes les images (évite le scintillement des couleurs)
    sample = []
    for rgb, m in zip(rgbs, masks):
        px = rgb[m]
        if len(px):
            step = max(1, len(px) // 40000)
            sample.append(px[::step])
    sample = np.concatenate(sample) if sample else np.zeros((1, 3), np.uint8)
    side = int(np.ceil(np.sqrt(len(sample))))
    pad = np.zeros((side * side, 3), np.uint8)
    pad[:len(sample)] = sample
    pad[len(sample):] = sample[0]
    pal_img = Image.fromarray(pad.reshape(side, side, 3), "RGB").quantize(colors=min(255, ncolors - 1),
                                                                         method=Image.Quantize.MEDIANCUT)
    pal = pal_img.getpalette()[:255 * 3]
    pal += [0] * (255 * 3 - len(pal))
    tcol = list(matte) if matte is not None else [0, 0, 0]
    full_pal = pal + tcol
    pal_img.putpalette(full_pal)

    out = []
    for rgb, m in zip(rgbs, masks):
        q = Image.fromarray(rgb, "RGB").quantize(palette=pal_img, dither=dither)
        idx = np.array(q)
        idx[idx == 255] = 254  # l'index 255 est réservé à la transparence
        idx[~m] = 255
        p = Image.fromarray(idx, "P")
        p.putpalette(full_pal)
        p.info["transparency"] = 255
        out.append(p)
    out[0].save(path, format="GIF", save_all=True, append_images=out[1:], duration=durations, loop=loop,
                disposal=2, transparency=255, optimize=False, background=255)


def save_sprite_sheet(frames, durations, path, opts):
    """Planche de sprites : toutes les images en grille dans un PNG transparent (+ description JSON en option)."""
    import json
    import math
    n = len(frames)
    h, w = frames[0].shape[:2]
    cols = int(opts.get("sprite_cols", 0)) or int(math.ceil(math.sqrt(n)))
    cols = max(1, min(cols, n))
    rows = int(math.ceil(n / cols))
    pad = int(opts.get("sprite_pad", 0))
    sheet = np.zeros((rows * h + (rows - 1) * pad, cols * w + (cols - 1) * pad, 4), np.uint8)
    meta = []
    for i, f in enumerate(frames):
        r, c = divmod(i, cols)
        x, y = c * (w + pad), r * (h + pad)
        sheet[y:y + h, x:x + w] = f
        meta.append({"index": i, "x": x, "y": y, "w": w, "h": h, "duration": int(durations[i])})
    Image.fromarray(sheet, "RGBA").save(path, optimize=True)
    if opts.get("sprite_json", True):
        with open(os.path.splitext(path)[0] + ".json", "w", encoding="utf-8") as fh:
            json.dump({"image": os.path.basename(path), "frame_width": w, "frame_height": h, "columns": cols,
                       "rows": rows, "padding": pad, "frames": meta}, fh, indent=2)


def estimate_gif_size(frames, durations, opts, pixel_ratio=1.0):
    """Taille approximative du GIF (octets) : encodage des images d'aperçu, extrapolé à la taille réelle."""
    import io
    buf = io.BytesIO()
    save_gif(frames, durations, buf, opts)
    return int(buf.tell() * pixel_ratio ** 0.85)   # les petites images se compressent un peu moins bien


def gif_simulate(rgba, opts):
    """Rendu exact d'un GIF (hors réduction de la palette) : visible / invisible au seuil, bords
    éventuellement fondus vers la couleur de fond choisie. Sert à l'aperçu pour qu'il corresponde à l'export."""
    matte = opts.get("matte")
    cut = int(opts.get("alpha_cut", 128))
    a = rgba[..., 3:4].astype(np.float32) / 255.0
    rgb = rgba[..., :3].astype(np.float32)
    if matte is not None:
        rgb = rgb * a + np.array(matte, np.float32) * (1 - a)
    out = np.empty_like(rgba)
    out[..., :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = np.where(rgba[..., 3] >= cut, 255, 0).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------
def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    for p in (shutil.which("ffmpeg"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "VideoConverter", "bin", "ffmpeg.exe")):
        if p and os.path.isfile(p):
            return p
    from i18n import tr
    raise RuntimeError(tr("ffmpeg est introuvable (nécessaire pour l'export vidéo)."))


def save_video(frames, durations, path, fmt):
    ff = ffmpeg_exe()
    tmp = tempfile.mkdtemp(prefix="bgremover_")
    try:
        lines = []
        for i, f in enumerate(frames):
            p = os.path.join(tmp, f"f{i:05d}.png")
            Image.fromarray(f, "RGBA").save(p, compress_level=1)
            lines.append(f"file 'f{i:05d}.png'\nduration {durations[i] / 1000:.3f}")
        lines.append(f"file 'f{len(frames) - 1:05d}.png'")
        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        vf = "format=rgba,pad=ceil(iw/2)*2:ceil(ih/2)*2:color=0x00000000"
        if fmt == "webm":
            codec = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "28",
                     "-auto-alt-ref", "0", "-row-mt", "1"]
        else:
            codec = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
                     "-alpha_bits", "16", "-vendor", "apl0"]
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
               "-vf", vf, "-fps_mode", "vfr"] + codec + [path]
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        r = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags)
        if r.returncode != 0:
            from i18n import tr
            raise RuntimeError(tr("Erreur ffmpeg : ") + (r.stderr or "").strip()[-800:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
