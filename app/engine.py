# -*- coding: utf-8 -*-
"""BackgroundRemover - moteur de détourage (sans interface).

Étapes :
  1. masque « brut » : IA (modèles ONNX) ou couleur unie (chroma key)
  2. post-traitement réglable : seuil, douceur, rétrécir/élargir, flou,
     trous, sujet principal, petites taches, anti-halo, retouches au pinceau
"""
import os
import sys
import urllib.request

import numpy as np
import cv2
from PIL import Image, ImageSequence

# ---------------------------------------------------------------------------
# Emplacements
# ---------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
FROZEN = bool(getattr(sys, "frozen", False))     # True dans l'application .exe (PyInstaller)
if FROZEN:
    APP_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
# Données modifiables (modèles téléchargés, images collées, journal) : jamais dans le dossier du programme
DATA_DIR = os.environ.get("BGREMOVER_DATA") or (
    os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "BackgroundRemover") if FROZEN
    else os.path.dirname(APP_DIR))


def models_dir():
    """Dossier où sont enregistrés les modèles téléchargés."""
    d = os.environ.get("BGREMOVER_MODELS") or os.path.join(DATA_DIR, "models")
    os.makedirs(d, exist_ok=True)
    return d


def bundled_models_dir():
    """Modèles fournis avec l'application .exe (lecture seule)."""
    return os.path.join(APP_DIR, "models") if FROZEN else None


def find_model(fname):
    """Chemin d'un modèle : téléchargé, sinon fourni avec l'application ; None s'il n'existe nulle part."""
    for d in (models_dir(), bundled_models_dir()):
        if d:
            p = os.path.join(d, fname)
            if os.path.isfile(p) and os.path.getsize(p) > 1_000_000:
                return p
    return None


def total_ram_gb():
    try:
        if os.name == "nt":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + \
                           [(n, ctypes.c_ulonglong) for n in ("tp", "ap", "tpf", "apf", "tv", "av", "aev")]
            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.tp / 2 ** 30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except Exception:
        return 16.0


def gpu_available():
    try:
        import onnxruntime as ort
        return any(p in ort.get_available_providers() for p in ("DmlExecutionProvider", "CUDAExecutionProvider"))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Modèles IA (fichiers ONNX publiés par le projet open source rembg)
# ---------------------------------------------------------------------------
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/"
_IMAGENET = ((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))

MODELS = {
    "fast": dict(label="Ultra-rapide (U²-Net-p)", file="u2netp.onnx", size=320,
                 mean=_IMAGENET[0], std=_IMAGENET[1], sigmoid=False, mb=5,
                 hint="Très rapide, contours grossiers. Pratique pour les longs GIF."),
    "balanced": dict(label="Équilibré (ISNet)", file="isnet-general-use.onnx", size=1024,
                     mean=(0.5, 0.5, 0.5), std=(1.0, 1.0, 1.0), sigmoid=False, mb=170,
                     hint="Bon compromis vitesse / qualité. Recommandé par défaut."),
    # BEN3 (Prama LLC, licence MIT + licence DINOv3) : remplace BiRefNet lite, dont le fichier ONNX demandait
    # plus de 7 Go de mémoire (le PC se mettait à utiliser le disque à la place : extrêmement lent).
    # BEN3 : ~4 Go, et de meilleurs résultats sur les illustrations.
    "quality": dict(label="Qualité (BEN3)", file="ben3.onnx",
                    size=1024, mean=_IMAGENET[0], std=_IMAGENET[1], sigmoid=False, normalize=False, mb=414,
                    hint="Meilleurs contours et détails. Plus lent (environ 10 à 30 secondes par image "
                         "sans carte graphique) et demande environ 4 Go de mémoire.",
                    ram_gb=4.5, preview="balanced"),
}
# anciens modèles remplacés : supprimés du dossier des modèles téléchargés
OBSOLETE_MODELS = ("BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx",)


def remove_obsolete_models():
    for f in OBSOLETE_MODELS:
        p = os.path.join(models_dir(), f)
        try:
            if os.path.isfile(p):
                os.remove(p)
        except OSError:
            pass
DEFAULT_MODEL = "balanced"


def model_path(key):
    return find_model(MODELS[key]["file"]) or os.path.join(models_dir(), MODELS[key]["file"])


def model_available(key):
    return find_model(MODELS[key]["file"]) is not None


def download_model(key, progress=None, cancelled=None):
    """Télécharge le modèle (fichier .part puis renommé). progress(done, total)."""
    dst = os.path.join(models_dir(), MODELS[key]["file"])
    tmp = dst + ".part"
    req = urllib.request.Request(MODEL_URL + MODELS[key]["file"], headers={"User-Agent": "BackgroundRemover"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancelled and cancelled():
                f.close()
                os.remove(tmp)
                raise InterruptedError("Download cancelled")
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    os.replace(tmp, dst)
    return dst


class Segmenter:
    """Charge les sessions ONNX à la demande (une par modèle) et calcule les masques bruts."""

    def __init__(self):
        self._sessions = {}
        self.use_gpu = False
        self.last_provider = ""

    @property
    def device(self):
        return "gpu" if "Dml" in self.last_provider or "CUDA" in self.last_provider else "cpu"

    def parallel_workers(self, key):
        """Nombre d'images analysées en même temps sur le processeur (~1 Go de mémoire chacune)."""
        if self.use_gpu:
            return 1
        cores = os.cpu_count() or 2
        n = cores if cores <= 4 else cores // 2
        per = MODELS[key].get("ram_gb", 1.5)
        cap = 2 if MODELS[key].get("ram_gb") else 4      # gros modèle : il occupe déjà bien tous les cœurs
        return max(1, min(cap, n, int((total_ram_gb() - 4) // per)))

    def predict_many(self, frames, key, progress=None, stop=None):
        """Analyse une liste d'images (RGB uint8). progress(fait, total) ; stop() -> True pour interrompre.
        Sur le processeur, plusieurs images sont analysées en parallèle (plus rapide qu'une seule à la fois).
        Les images identiques à la précédente (fréquentes dans les GIF) ne sont analysées qu'une fois."""
        same = [False] + [frames[i].shape == frames[i - 1].shape and
                          float(np.abs(frames[i].astype(np.int16) - frames[i - 1].astype(np.int16)).mean()) < 0.5
                          for i in range(1, len(frames))]
        if any(same):
            uniq = [i for i, d in enumerate(same) if not d]
            total = len(frames)
            sub = self.predict_many([frames[i] for i in uniq], key,
                                    (lambda d, t: progress(min(total, round(d * total / t)), total)) if progress else None,
                                    stop)
            if sub is None:
                return None
            out, j = [], -1
            for d in same:
                if not d:
                    j += 1
                out.append(sub[j])
            return out
        n = len(frames)
        workers = min(self.parallel_workers(key), n)
        if workers <= 1:
            out = []
            for i, f in enumerate(frames):
                if stop and stop():
                    return None
                if progress:
                    progress(i, n)
                out.append(self.predict(f, key))
            return out
        import onnxruntime as ort
        import threading
        from concurrent.futures import ThreadPoolExecutor
        pk = (key, workers)
        if getattr(self, "_par_key", None) != pk:
            self._sessions.clear()
            self._par = []
            threads = max(1, (os.cpu_count() or 2) // workers)
            for _ in range(workers):
                so = ort.SessionOptions()
                so.log_severity_level = 3
                so.intra_op_num_threads = threads
                self._par.append(ort.InferenceSession(model_path(key), so, providers=["CPUExecutionProvider"]))
            self._par_key = pk
            self.last_provider = "CPUExecutionProvider"
        results = [None] * n
        lock = threading.Lock()
        state = {"next": 0, "done": 0, "stop": False}

        def run(sess):
            name = sess.get_inputs()[0].name
            while True:
                with lock:
                    if state["stop"] or state["next"] >= n:
                        return
                    i = state["next"]
                    state["next"] += 1
                o = sess.run(None, {name: self._prepare(frames[i], key)})[0]
                results[i] = self._finish(o, frames[i].shape[:2], key)
                with lock:
                    state["done"] += 1
                    d = state["done"]
                if progress:
                    progress(d, n)
                if stop and stop():
                    with lock:
                        state["stop"] = True
                    return

        try:
            with ThreadPoolExecutor(workers) as ex:
                list(ex.map(run, self._par))
        finally:
            # libère la mémoire (~1 Go par analyseur) : les résultats sont gardés, plus besoin du modèle
            self._par, self._par_key = [], None
        return None if state["stop"] else results

    def _session(self, key):
        import onnxruntime as ort
        sk = (key, self.use_gpu)
        if sk in self._sessions:
            return self._sessions[sk]
        self._sessions.clear()  # un seul modèle en mémoire à la fois
        self._par, self._par_key = [], None
        so = ort.SessionOptions()
        so.log_severity_level = 3
        providers = ["CPUExecutionProvider"]
        if self.use_gpu:
            avail = ort.get_available_providers()
            for p in ("DmlExecutionProvider", "CUDAExecutionProvider"):
                if p in avail:
                    providers = [p, "CPUExecutionProvider"]
                    so.enable_mem_pattern = False
                    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                    break
        try:
            s = ort.InferenceSession(model_path(key), sess_options=so, providers=providers)
        except Exception:
            s = ort.InferenceSession(model_path(key), providers=["CPUExecutionProvider"])
        self._sessions[sk] = s
        self.last_provider = s.get_providers()[0]
        return s

    @staticmethod
    def _prepare(rgb, key):
        m = MODELS[key]
        h, w = rgb.shape[:2]
        size = m["size"]
        im = cv2.resize(rgb, (size, size), interpolation=cv2.INTER_AREA if max(h, w) > size else cv2.INTER_CUBIC)
        x = im.astype(np.float32)
        x /= max(float(x.max()), 1e-6)
        x = (x - np.array(m["mean"], np.float32)) / np.array(m["std"], np.float32)
        return np.ascontiguousarray(x.transpose(2, 0, 1)[None])

    def predict(self, rgb, key):
        """rgb : uint8 HxWx3 -> masque float32 HxW dans [0,1]."""
        x = self._prepare(rgb, key)
        sess = self._session(key)
        try:
            out = sess.run(None, {sess.get_inputs()[0].name: x})[0]
        except Exception:
            if not self.use_gpu:
                raise
            # la carte graphique a échoué sur ce modèle : on retombe sur le processeur
            self._sessions.pop((key, True), None)
            self.use_gpu = False
            return self.predict(rgb, key)
        return self._finish(out, rgb.shape[:2], key)

    @staticmethod
    def _finish(out, hw, key):
        m = MODELS[key]
        h, w = hw
        p = out[0, 0].astype(np.float32)
        if m["sigmoid"]:
            p = 1.0 / (1.0 + np.exp(-p))
        if m.get("normalize", True):
            mi, ma = float(p.min()), float(p.max())
            p = (p - mi) / max(ma - mi, 1e-6)
        p = cv2.resize(p, (w, h), interpolation=cv2.INTER_CUBIC)
        return np.clip(p, 0, 1).astype(np.float32)


# ---------------------------------------------------------------------------
# Chargement des fichiers (images fixes et animées)
# ---------------------------------------------------------------------------
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".apng", ".jfif")


class Media:
    """Un fichier ouvert : liste d'images RGBA (uint8) + durées (ms)."""

    def __init__(self, path):
        self.path = path
        self.frames = []
        self.durations = []
        im = Image.open(path)
        n = getattr(im, "n_frames", 1)
        if n > 1:
            for fr in ImageSequence.Iterator(im):
                self.frames.append(np.array(fr.convert("RGBA")))
                self.durations.append(int(fr.info.get("duration", im.info.get("duration", 100)) or 100))
        else:
            from PIL import ImageOps
            im = ImageOps.exif_transpose(im)
            self.frames.append(np.array(im.convert("RGBA")))
            self.durations.append(100)
        self.durations = [d if d >= 20 else 100 for d in self.durations]  # même règle que les navigateurs
        self.loop = im.info.get("loop", 0)
        self.h, self.w = self.frames[0].shape[:2]

    @property
    def animated(self):
        return len(self.frames) > 1

    @property
    def name(self):
        return os.path.basename(self.path)


# ---------------------------------------------------------------------------
# Réglages
# ---------------------------------------------------------------------------
DEFAULTS = dict(
    mode="ai",              # "ai" ou "color"
    model=DEFAULT_MODEL,
    gpu=False,
    key_color=None,         # (r,g,b) ou None = auto (couleur des bords)
    tolerance=12,           # couleur unie : distance de couleur (0-100)
    key_softness=8,         # couleur unie : largeur du fondu (0-100)
    border_only=True,       # couleur unie : n'enlever que le fond relié aux bords
    threshold=50,           # 0-100
    softness=100,           # 1-100 (100 = masque de l'IA intact, petit = bords nets)
    grow=0,                 # px, négatif = rétrécir
    feather=0.0,            # px de flou du bord
    fill_holes=False,
    main_subject=False,
    min_blob=0.0,           # % de l'image : taches plus petites supprimées
    defringe=0,             # 0-100 anti-halo
    temporal=0,             # 0-100 lissage entre les images d'un GIF
    recover=True,           # IA : récupérer les détails dont l'IA doute mais qui se détachent du fond
    fine_edges=0,           # 0-100 affinage des bords fins (cheveux, fourrure, fumée)
)


# ---------------------------------------------------------------------------
# Couleur unie
# ---------------------------------------------------------------------------
def auto_key_color(rgb):
    h, w = rgb.shape[:2]
    b = max(1, int(round(min(h, w) * 0.02)))
    border = np.concatenate([rgb[:b].reshape(-1, 3), rgb[-b:].reshape(-1, 3),
                             rgb[:, :b].reshape(-1, 3), rgb[:, -b:].reshape(-1, 3)])
    return tuple(int(v) for v in np.median(border, axis=0))


def _lab(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)


def color_mask(rgb, s, scale=1.0):
    """Masque brut (1 = sujet) à partir de la distance à la couleur de fond."""
    key = s.get("key_color") or auto_key_color(rgb)
    lab = _lab(rgb)
    k = _lab(np.array([[key]], np.uint8))[0, 0]
    d = np.sqrt(((lab - k) ** 2).sum(-1)) / 2.0           # ~0..100+ (8 bits Lab)
    tol = float(s["tolerance"])
    soft = max(float(s["key_softness"]), 0.5)
    a = np.clip((d - tol) / soft, 0, 1)
    if s.get("border_only", True):
        bg = (a < 0.5).astype(np.uint8)
        n, lab_ids = cv2.connectedComponents(bg, connectivity=4)
        if n > 1:
            edge = np.unique(np.concatenate([lab_ids[0], lab_ids[-1], lab_ids[:, 0], lab_ids[:, -1]]))
            edge = edge[edge != 0]
            touching = np.isin(lab_ids, edge)
            inner_bg = (bg == 1) & ~touching
            a = np.where(inner_bg, 1.0, a)
    return a.astype(np.float32)


# ---------------------------------------------------------------------------
# Post-traitement
# ---------------------------------------------------------------------------
def _kernel(r):
    r = max(1, int(round(r)))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def _components_cleanup(a, s):
    if not (s["fill_holes"] or s["main_subject"] or s["min_blob"] > 0):
        return a
    fg = (a > 0.5).astype(np.uint8)
    if fg.sum() == 0:
        return a
    total = a.shape[0] * a.shape[1]
    if s["main_subject"] or s["min_blob"] > 0:
        n, ids, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
        areas = stats[1:, cv2.CC_STAT_AREA]
        keep = np.zeros(n, bool)
        if s["main_subject"]:
            keep[1 + int(np.argmax(areas))] = True
        else:
            keep[1:] = True
        if s["min_blob"] > 0:
            keep[1:] &= areas >= total * s["min_blob"] / 100.0
        kept = keep[ids].astype(np.uint8)
        # on garde le fondu des bords autour des zones conservées
        zone = cv2.dilate(kept, _kernel(max(2, min(a.shape) / 200)))
        a = a * zone
        fg = kept
    if s["fill_holes"]:
        bg = (1 - fg).astype(np.uint8)
        n, ids = cv2.connectedComponents(bg, connectivity=4)
        edge = np.unique(np.concatenate([ids[0], ids[-1], ids[:, 0], ids[:, -1]]))
        holes = (bg == 1) & ~np.isin(ids, edge)
        a = np.where(holes, 1.0, a)
    return a


def _defringe(rgb, a, strength, scale):
    """Retire la couleur du fond qui « bave » dans les bords semi-transparents."""
    if strength <= 0:
        return rgb
    f = rgb.astype(np.float32)
    wbg = (1.0 - a) ** 2
    sigma = max(3.0, 12.0 * scale)
    num = cv2.GaussianBlur(f * wbg[..., None], (0, 0), sigma)
    den = cv2.GaussianBlur(wbg, (0, 0), sigma)[..., None]
    bgc = num / np.maximum(den, 1e-4)
    aa = np.maximum(a, 0.05)[..., None]
    fg = np.clip((f - (1 - aa) * bgc) / aa, 0, 255)
    edge = ((a > 0.01) & (a < 0.99)).astype(np.float32)
    edge = cv2.GaussianBlur(edge, (0, 0), 1.0)[..., None]
    k = strength / 100.0 * np.clip(edge * 2, 0, 1)
    return (f * (1 - k) + fg * k).astype(np.uint8)


def apply_brush(a, brush):
    if brush is None:
        return a
    if brush.shape != a.shape:
        brush = cv2.resize(brush, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_LINEAR)
    a = np.where(brush > 0, np.maximum(a, brush), a)
    a = np.where(brush < 0, a * (1 + brush), a)
    return a


def estimate_background(rgb, weight, sigma):
    """Couleur du fond estimée en chaque point, à partir des pixels de fond sûrs (weight) : moyenne locale."""
    f = rgb.astype(np.float32)
    num = cv2.GaussianBlur(f * weight[..., None], (0, 0), sigma)
    den = cv2.GaussianBlur(weight, (0, 0), sigma)[..., None]
    return num / np.maximum(den, 1e-4)


def color_matte(rgb, bg, bg_weight):
    """Transparence d'après la différence de couleur avec le fond estimé (0 = comme le fond, 1 = différent)."""
    to_lab = lambda x: cv2.cvtColor(np.clip(x / 255.0, 0, 1).astype(np.float32), cv2.COLOR_RGB2LAB)
    d = np.sqrt(((to_lab(rgb.astype(np.float32)) - to_lab(bg)) ** 2).sum(-1))
    sel = bg_weight > 0.5
    noise = float(np.percentile(d[sel], 90)) if sel.sum() > 50 else 3.0
    lo = noise + 3.0
    return np.clip((d - lo) / 12.0, 0, 1)


def recover_details(raw, rgb, scale=1.0):
    """Récupère les parties dont l'IA doute (ex. une lance fine sur un fond proche) quand leur couleur se
    détache nettement du fond environnant, et seulement si elles touchent le sujet (pas de taches isolées)."""
    bgw = (raw < 0.05).astype(np.float32)
    if bgw.mean() < 0.05:
        return raw
    bg = estimate_background(rgb, bgw, max(6.0, 20.0 * scale))
    boost = color_matte(rgb, bg, bgw) * (raw >= 0.03)
    hard = (boost > 0.5).astype(np.uint8)
    core = cv2.dilate((raw > 0.5).astype(np.uint8), np.ones((5, 5), np.uint8))
    n, lab, _, _ = cv2.connectedComponentsWithStats(hard | core, connectivity=8)
    keep = np.unique(lab[core > 0])
    keep = keep[keep > 0]
    boost = boost * np.isin(lab, keep)
    return np.maximum(raw, boost).astype(np.float32)


def restore_alpha(rgb, soft):
    """Transparence d'un élément remis à la main : opaque au cœur de la sélection, et sur les bords
    d'après la différence avec le fond autour -> pas de bordure de l'ancien fond autour de l'élément."""
    hard = (soft > 0.5).astype(np.uint8)
    if not hard.any():
        return soft
    h, w = hard.shape
    u = max(1, int(round(min(h, w) / 400)))
    near = cv2.dilate(hard, np.ones((4 * u + 1, 4 * u + 1), np.uint8))
    ring = cv2.dilate(hard, np.ones((24 * u + 1, 24 * u + 1), np.uint8))
    bgw = ((ring > 0) & (near == 0)).astype(np.float32)
    bg = estimate_background(rgb, bgw, 8.0 * u)
    cm = color_matte(rgb, bg, bgw)
    core = cv2.erode(hard, np.ones((2 * u + 1, 2 * u + 1), np.uint8)).astype(np.float32)
    return np.maximum(core * soft, cm * near).astype(np.float32)


def _guided_filter_color(I, p, r, eps):
    """Filtre guidé couleur (He et al.) : I float32 HxWx3 dans [0,1], p float32 HxW."""
    k = (2 * r + 1, 2 * r + 1)
    mean = lambda a: cv2.boxFilter(a, -1, k)
    mI = [mean(I[..., c]) for c in range(3)]
    mp = mean(p)
    cov = [mean(I[..., c] * p) - mI[c] * mp for c in range(3)]
    v = {}
    for x in range(3):
        for y in range(x, 3):
            v[x, y] = mean(I[..., x] * I[..., y]) - mI[x] * mI[y] + (eps if x == y else 0)
    rr, rg, rb, gg, gb, bb = v[0, 0], v[0, 1], v[0, 2], v[1, 1], v[1, 2], v[2, 2]
    i00, i01, i02 = gg * bb - gb * gb, gb * rb - rg * bb, rg * gb - gg * rb
    i11, i12, i22 = rr * bb - rb * rb, rb * rg - rr * gb, rr * gg - rg * rg
    det = rr * i00 + rg * i01 + rb * i02
    a0 = (i00 * cov[0] + i01 * cov[1] + i02 * cov[2]) / det
    a1 = (i01 * cov[0] + i11 * cov[1] + i12 * cov[2]) / det
    a2 = (i02 * cov[0] + i12 * cov[1] + i22 * cov[2]) / det
    b = mp - a0 * mI[0] - a1 * mI[1] - a2 * mI[2]
    return mean(a0) * I[..., 0] + mean(a1) * I[..., 1] + mean(a2) * I[..., 2] + mean(b)


def refine_edges(a, rgb, strength, scale=1.0):
    """Affinage des bords fins : le contour suit les détails de l'image (mèches, poils, fumée) grâce à un
    filtre guidé couleur, uniquement dans la bande de transition entre sujet et fond."""
    if strength <= 0:
        return a
    r = max(2, int(round(8 * scale)))
    I = np.ascontiguousarray(rgb).astype(np.float32) / 255.0
    ref = np.clip(_guided_filter_color(I, a.astype(np.float32), r, 1e-4), 0, 1)
    band = ((a > 0.02) & (a < 0.98)).astype(np.uint8)
    band = cv2.dilate(band, np.ones((4 * r + 1, 4 * r + 1), np.uint8)).astype(np.float32)
    band = cv2.GaussianBlur(band, (0, 0), float(r))
    k = (strength / 100.0) * band
    return (a * (1 - k) + ref * k).astype(np.float32)


def process(rgba, raw, s, scale=1.0, brush=None):
    """rgba : image d'origine (HxWx4 uint8), raw : masque brut float HxW.
    scale : rapport taille de travail / taille réelle (aperçu réduit) pour les réglages en pixels.
    Renvoie l'image RGBA détourée (uint8)."""
    rgb = np.ascontiguousarray(rgba[..., :3])
    a = raw.astype(np.float32)
    if s.get("recover") and s.get("mode", "ai") == "ai":
        a = recover_details(a, rgb, scale)

    # seuil + douceur
    t = s["threshold"] / 100.0
    w = max(s["softness"], 1) / 100.0
    lo, hi = t - w / 2, t + w / 2
    a = np.clip((a - lo) / max(hi - lo, 1e-4), 0, 1)

    a = _components_cleanup(a, s)
    a = refine_edges(a, rgb, s.get("fine_edges", 0), scale)

    g = s["grow"] * scale
    if abs(g) >= 0.5:
        a = cv2.dilate(a, _kernel(g)) if g > 0 else cv2.erode(a, _kernel(-g))
    f = s["feather"] * scale
    if f >= 0.3:
        a = cv2.GaussianBlur(a, (0, 0), f)

    a = np.clip(apply_brush(a, brush), 0, 1)
    rgb = _defringe(rgb, a, s["defringe"], scale)

    a = a * (rgba[..., 3].astype(np.float32) / 255.0)  # transparence d'origine conservée
    out = np.dstack([rgb, np.round(a * 255).astype(np.uint8)])
    return out


def raw_mask(seg, rgba, s, scale=1.0):
    rgb = np.ascontiguousarray(rgba[..., :3])
    if s["mode"] == "color":
        return color_mask(rgb, s, scale)
    return seg.predict(rgb, s["model"])


def temporal_smooth(raws, i, strength):
    """Moyenne pondérée avec les images voisines (réduit le scintillement des GIF)."""
    if strength <= 0 or len(raws) < 3:
        return raws[i]
    k = strength / 100.0 * 0.66
    n = len(raws)
    prev, nxt = raws[(i - 1) % n], raws[(i + 1) % n]
    return (1 - k) * raws[i] + k * 0.5 * (prev.astype(np.float32) + nxt.astype(np.float32))


def crop_box(alphas, margin=4):
    """Boîte englobante commune (x0, y0, x1, y1) des zones visibles."""
    box = None
    for a in alphas:
        ys, xs = np.where(a > 5)
        if len(xs) == 0:
            continue
        b = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
        box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    if box is None:
        return None
    h, w = alphas[0].shape
    return (max(0, box[0] - margin), max(0, box[1] - margin), min(w, box[2] + margin), min(h, box[3] + margin))


# ---------------------------------------------------------------------------
# Sélection d'objets (Segment Anything, « SAM ») : un point -> le masque de l'objet sous ce point
# ---------------------------------------------------------------------------
# Deux variantes :
#  - « fast » (par défaut) : MobileSAM, encodeur ~8x plus rapide (~1 s au lieu de ~10 s par image sur un
#    processeur moyen), fourni avec l'application (dossier models du paquet, copié par l'installeur).
#  - « precise » : SAM ViT-B, un peu plus fin sur les petits éléments, téléchargé à la demande (~110 Mo).
SAM_VARIANTS = {
    "fast": dict(files=("mobilesam-encoder.onnx", "mobilesam-decoder-quant.onnx"), mb=31, url=None, gpu=True,
                 sizes=(27_969_721, 4_742_800)),
    "precise": dict(files=("vit_b-encoder-quant.onnx", "vit_b-decoder-quant.onnx"), mb=110, url=MODEL_URL, gpu=False,
                    sizes=(99_827_815, 8_742_591)),
}
sam_variant = "fast"


def sam_files(variant=None):
    return SAM_VARIANTS[variant or sam_variant]["files"]


SAM_FILES = SAM_VARIANTS["precise"]["files"]   # compatibilité
SAM_MB = 110
_SAM_MEAN = np.array([123.675, 116.28, 103.53], np.float32)
_SAM_STD = np.array([58.395, 57.12, 57.375], np.float32)
# Ce décodeur a été exporté pour une image de travail de 1024 x 684 : l'image y est toujours calée
# (sinon les masques sont décalés), puis le résultat est recadré et remis à la taille d'origine.
SAM_H, SAM_W = 684, 1024


def _sam_present(variant):
    return all(find_model(f) for f in sam_files(variant))


def sam_available(variant=None):
    return _sam_present(variant or effective_sam_variant())


def sam_mb(variant=None):
    return SAM_VARIANTS[variant or effective_sam_variant()]["mb"]


def effective_sam_variant():
    """Variante réellement utilisable : la rapide si ses fichiers sont là, sinon la précise (téléchargeable)."""
    if sam_variant == "fast" and not _sam_present("fast"):
        return "precise"
    return sam_variant


def download_sam(progress=None, cancelled=None, variant=None):
    v = SAM_VARIANTS[variant or effective_sam_variant()]
    if v["url"] is None:
        raise RuntimeError("model is bundled with the installer")
    sizes = dict(zip(v["files"], v["sizes"]))
    total = sum(sizes.values())
    base = 0
    for f in v["files"]:
        dst = os.path.join(models_dir(), f)
        if find_model(f):
            base += sizes[f]
            continue
        tmp = dst + ".part"
        req = urllib.request.Request(v["url"] + f, headers={"User-Agent": "BackgroundRemover"})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as fh:
            done = 0
            while True:
                if cancelled and cancelled():
                    fh.close()
                    os.remove(tmp)
                    raise InterruptedError("Download cancelled")
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if progress:
                    progress(base + done, total)
        os.replace(tmp, dst)
        base += sizes[f]


class ObjectSelector:
    """embed() (lent, ~2-15 s) une fois par image, puis mask() (rapide, ~50-100 ms) à chaque point survolé."""

    def __init__(self):
        self._enc = None
        self._dec = None
        self._variant = None
        self.use_gpu = False

    def _check_variant(self):
        v = effective_sam_variant()
        if v != self._variant:
            self._enc = self._dec = None
            self._variant = v
        return v

    @property
    def variant(self):
        return effective_sam_variant()

    def release(self):
        self._enc = self._dec = None

    def _encoder(self):
        import onnxruntime as ort
        v = self._check_variant()
        if self._enc is None:
            path = find_model(sam_files(v)[0])
            so = ort.SessionOptions()
            so.log_severity_level = 3
            # laisser un cœur libre : le reste du PC reste réactif pendant l'analyse
            so.intra_op_num_threads = max(1, (os.cpu_count() or 2) - 1)
            providers = ["CPUExecutionProvider"]
            # le modèle « précis » est quantifié (entiers 8 bits) : la carte graphique le ralentirait
            if self.use_gpu and SAM_VARIANTS[v]["gpu"] and "DmlExecutionProvider" in ort.get_available_providers():
                providers = ["DmlExecutionProvider", "CPUExecutionProvider"]
                so.enable_mem_pattern = False
            try:
                self._enc = ort.InferenceSession(path, so, providers=providers)
            except Exception:
                self._enc = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
        return self._enc

    def _decoder(self):
        import onnxruntime as ort
        v = self._check_variant()
        if self._dec is None:
            so = ort.SessionOptions()
            so.log_severity_level = 3
            self._dec = ort.InferenceSession(find_model(sam_files(v)[1]), so,
                                             providers=["CPUExecutionProvider"])
        return self._dec

    def embed(self, rgb):
        h, w = rgb.shape[:2]
        s = min(SAM_W / w, SAM_H / h)
        nh, nw = max(1, int(round(h * s))), max(1, int(round(w * s)))
        x = np.zeros((1024, 1024, 3), np.float32)
        x[:nh, :nw] = (cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA).astype(np.float32) - _SAM_MEAN) / _SAM_STD
        enc = self._encoder()
        emb = enc.run(None, {"x": np.ascontiguousarray(x.transpose(2, 0, 1)[None])})[0]
        return {"emb": emb, "s": s, "nh": nh, "nw": nw, "h": h, "w": w, "variant": self._variant}

    def logits(self, e, x, y, out_size):
        """Score brut (positif = objet) de l'objet sous le point (x, y), à la taille out_size (h, w)."""
        return self.logits_prompt(e, [(x, y, 1)], None, out_size)

    def logits_prompt(self, e, points, box, out_size):
        """Score brut pour une invite complète : points (x, y, 1 = inclure / 0 = exclure) et rectangle
        (x0, y0, x1, y1), en pixels de l'image encodée."""
        s = e["s"]
        pts, labels = [], []
        for (x, y, l) in points:
            pts.append([x * s, y * s])
            labels.append(1 if l > 0 else 0)
        if box is not None:
            x0, y0, x1, y1 = box
            pts += [[x0 * s, y0 * s], [x1 * s, y1 * s]]
            labels += [2, 3]
        else:
            pts.append([0.0, 0.0])
            labels.append(-1)
        coords = np.array([pts], np.float32)
        labels = np.array([labels], np.float32)
        m = self._decoder().run(None, {
            "image_embeddings": e["emb"], "point_coords": coords, "point_labels": labels,
            "mask_input": np.zeros((1, 1, 256, 256), np.float32), "has_mask_input": np.zeros(1, np.float32),
            "orig_im_size": np.array((SAM_H, SAM_W), np.float32)})[0][0, 0]
        m = np.ascontiguousarray(m[:e["nh"], :e["nw"]])
        oh, ow = out_size
        return cv2.resize(m, (ow, oh), interpolation=cv2.INTER_LINEAR)

    def mask(self, e, x, y, guide_rgb, px=None, py=None):
        """Masque doux (0-1) et propre de l'objet sous un point, à la taille de guide_rgb."""
        return self.mask_prompt(e, [(x, y, 1)], None, guide_rgb)

    def mask_prompt(self, e, points, box, guide_rgb):
        """Masque doux (0-1) et propre pour une invite (points et/ou rectangle), à la taille de guide_rgb."""
        h, w = guide_rgb.shape[:2]
        kx, ky = w / e["w"], h / e["h"]
        seeds = [(x * kx, y * ky) for (x, y, l) in points if l > 0]
        return refine_object_mask(self.logits_prompt(e, points, box, (h, w)), seeds, guide_rgb)


def _guided_filter(guide, src, r, eps):
    """Filtre guidé (He et al.) : lisse le masque en collant aux contours de l'image."""
    mean = lambda a: cv2.boxFilter(a, -1, (2 * r + 1, 2 * r + 1))
    mI, mp = mean(guide), mean(src)
    a = (mean(guide * src) - mI * mp) / (mean(guide * guide) - mI * mI + eps)
    b = mp - a * mI
    return mean(a) * guide + mean(b)


def refine_object_mask(logit, seeds, rgb):
    """Nettoie le masque brut de SAM :
    1. ne garde que le morceau situé sous le curseur (plus de morceaux détachés) ;
    2. bouche les petits trous à l'intérieur ;
    3. lisse le contour en le calant sur les bords de l'image (bords nets mais sans escaliers)."""
    hard = (logit > 0).astype(np.uint8)
    if not hard.any():
        return np.zeros(hard.shape, np.float32)
    h, w = hard.shape
    n, lab, st, _ = cv2.connectedComponentsWithStats(hard, connectivity=8)
    if n > 2:
        areas = st[:, cv2.CC_STAT_AREA]
        keep = set()
        for (px, py) in seeds:
            k = lab[min(h - 1, max(0, int(py))), min(w - 1, max(0, int(px)))]
            if k:
                keep.add(int(k))
        if not keep:   # rectangle seul, ou point juste à côté : les gros morceaux
            big = int(areas[1:].max())
            keep = {i for i in range(1, n) if areas[i] >= big * 0.05}
        hard = np.isin(lab, list(keep)).astype(np.uint8)
    area = int(hard.sum())
    inv = (1 - hard).astype(np.uint8)
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    if n2 > 2:
        border = np.unique(np.concatenate([lab2[0], lab2[-1], lab2[:, 0], lab2[:, -1]]))
        holes = np.zeros(n2, bool)
        holes[1:] = st2[1:, cv2.CC_STAT_AREA] < max(16, area * 0.03)
        holes[border] = False
        hard[holes[lab2]] = 1
    gray = cv2.cvtColor(np.ascontiguousarray(rgb[..., :3]), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    r = max(2, int(round(min(h, w) / 300)))
    soft = _guided_filter(gray, hard.astype(np.float32), r, 2e-3)
    # le filtre ne doit pas faire réapparaître de halo loin de l'objet
    near = cv2.dilate(hard, np.ones((2 * r + 1, 2 * r + 1), np.uint8))
    return (np.clip(soft, 0, 1) * near).astype(np.float32)
