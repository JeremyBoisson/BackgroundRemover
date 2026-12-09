# -*- coding: utf-8 -*-
"""BackgroundRemover - fenêtre principale."""
import copy
import json
import os
import queue
import threading
import time
import traceback

import numpy as np
import cv2
from PIL import Image
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QSettings, QSize, QUrl, QRectF, QEvent, QObject
from PySide6.QtGui import (QImage, QPixmap, QPainter, QColor, QIcon, QAction, QKeySequence, QDesktopServices,
                           QActionGroup, QGuiApplication, QFontMetrics)
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton,
                               QListWidget, QListWidgetItem, QScrollArea, QSlider, QFileDialog, QMessageBox,
                               QProgressBar, QColorDialog, QToolButton, QLineEdit, QFrame, QMenu, QListView,
                               QSizePolicy, QAbstractItemView, QInputDialog, QAbstractSpinBox, QComboBox)

import engine as E
import exporters as X
import theme as T
import i18n as I
from i18n import tr
from widgets import (Segmented, ColorButton, Viewer, SliderRow, ToggleRow, HeaderRow, NoWheelCombo, IconButton,
                     EditSlider, JumpSlider)

APP_NAME = "BackgroundRemover"
PREVIEW_MAX = 1100
KINDS = ("still", "anim")
FMTS = {"still": [("png", "PNG"), ("webp", "WebP")],
        "anim": [("gif", "GIF"), ("sprite", "Planche de sprites (PNG)"), ("pngseq", "Suite d'images PNG (dossier)"),
                 ("webp_anim", "WebP animé"), ("apng", "APNG (PNG animé)"),
                 ("webm", "Vidéo WebM (transparente)"), ("mov", "Vidéo MOV ProRes 4444")]}
DEFAULT_PROFILE = "__default__"
S_KEYS = [k for k in E.DEFAULTS if k != "gpu"]
EXPORT_DEFAULTS = dict(fmt=None, gif_level=0, sprite_cols=0, sprite_pad=0, sprite_json=True,
                       use_matte=False, matte_color=(255, 255, 255), alpha_cut=128, dither=False,
                       crop=False, quality=90)
COLOR_KEYS = ("key_color", "matte_color")


def factory(kind):
    s = {k: E.DEFAULTS[k] for k in S_KEYS}
    eo = dict(EXPORT_DEFAULTS, fmt="gif" if kind == "anim" else "png")
    return {"s": s, "eo": eo}


def sanitize(data, kind):
    """Complète / nettoie un jeu de réglages lu sur le disque."""
    out = factory(kind)
    for store in ("s", "eo"):
        for k, v in (data or {}).get(store, {}).items():
            if k in out[store]:
                if k in COLOR_KEYS and v is not None:
                    v = tuple(int(x) for x in v)
                out[store][k] = v
    if out["s"]["model"] not in E.MODELS:
        out["s"]["model"] = E.DEFAULT_MODEL
    if out["eo"]["fmt"] not in [k for k, _ in FMTS[kind]]:
        out["eo"]["fmt"] = FMTS[kind][0][0]
    return out


def to_qimage(arr):
    arr = np.ascontiguousarray(arr)
    h, w = arr.shape[:2]
    fmt = QImage.Format.Format_RGBA8888 if arr.shape[2] == 4 else QImage.Format.Format_RGB888
    return QImage(arr.data, w, h, arr.shape[2] * w, fmt).copy()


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


def collect_files(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                for f in sorted(files):
                    if f.lower().endswith(E.IMAGE_EXTS) and not any(x in f for x in I.ALL_SUFFIXES):
                        out.append(os.path.join(root, f))
        elif p.lower().endswith(E.IMAGE_EXTS):
            out.append(p)
    return out


# ---------------------------------------------------------------------------
class Item:
    def __init__(self, path):
        self.path = path
        self.media = None
        self.prev_frames = None
        self.before_q = None
        self.prev_scale = 1.0
        self.raws = {}
        self.prev_raws = {}
        self.refining = None    # modèle lent en cours d'analyse en arrière-plan (l'aperçu rapide est affiché)
        self.removed = False
        self.brush = None       # retouches appliquées à toutes les images (float32 pleine taille, +1 / -1)
        self.brush_prev = None
        self.fbrush = {}        # retouches propres à une image d'un GIF : image -> carte
        self.fbrush_prev = {}
        self.brush_ver = 0
        self.undo = []          # (couche, copie précédente) ; couche = None (toutes), n° d'image, ou "all"
        self.redo = []
        self.out_dir = None     # dossier d'enregistrement imposé (images collées)
        self.excluded = set()   # images retirées de l'animation enregistrée
        self.speed = 1.0        # vitesse de l'animation enregistrée
        self.after_np = None    # résultat (aperçu) en tableaux RGBA
        self.after = None       # même résultat prêt à afficher (QImage, avec simulation GIF si besoin)
        self.display_key = None
        self.after_hash = None
        self.gen = 0
        self.gen_hash = None
        self.converting = False
        self.jobs = 0
        self.quiet = False
        self.stale = False
        self.list_item = None
        self.thumb = None
        self.animated_hint = False
        self.sam = {}           # image -> analyse « objets » (sélection d'objets)

    @property
    def name(self):
        return os.path.basename(self.path)

    @property
    def kind(self):
        if self.media is not None:
            return "anim" if self.media.animated else "still"
        return "anim" if self.animated_hint else "still"

    def load(self):
        if self.media is None:
            m = E.Media(self.path)
            scale = min(1.0, PREVIEW_MAX / max(m.w, m.h))
            if scale < 1:
                size = (max(1, round(m.w * scale)), max(1, round(m.h * scale)))
                prev = [cv2.resize(f, size, interpolation=cv2.INTER_AREA) for f in m.frames]
            else:
                prev = m.frames
            self.prev_scale, self.prev_frames = scale, prev
            self.media = m
        return self.media

    def ensure_qimages(self):
        if self.before_q is None:
            self.before_q = [to_qimage(f) for f in self.prev_frames]

    def set_raws(self, key, raws):
        ph, pw = self.prev_frames[0].shape[:2]
        if self.prev_scale < 1:
            self.prev_raws[key] = [cv2.resize(r.astype(np.float32), (pw, ph), interpolation=cv2.INTER_AREA)
                                   for r in raws]
        else:
            self.prev_raws[key] = [r.astype(np.float32) for r in raws]
        self.raws[key] = raws

    def get_brush_prev(self):
        if self.brush is None:
            return None
        if self.brush_prev is None:
            ph, pw = self.prev_frames[0].shape[:2]
            self.brush_prev = cv2.resize(self.brush, (pw, ph), interpolation=cv2.INTER_AREA)
        return self.brush_prev

    def _fbrush_prev(self, i):
        if i not in self.fbrush:
            return None
        if i not in self.fbrush_prev:
            ph, pw = self.prev_frames[0].shape[:2]
            self.fbrush_prev[i] = cv2.resize(self.fbrush[i], (pw, ph), interpolation=cv2.INTER_AREA)
        return self.fbrush_prev[i]

    @staticmethod
    def _combine(g, f):
        if f is None:
            return g
        if g is None:
            return f
        return np.where(f != 0, f, g)

    def brush_for(self, i, preview=False):
        """Retouches à appliquer à l'image i (celles de l'image priment sur celles de toutes les images)."""
        if preview:
            return self._combine(self.get_brush_prev(), self._fbrush_prev(i))
        return self._combine(self.brush, self.fbrush.get(i))

    def preview_brushes(self):
        """Copie des retouches à la taille d'aperçu, pour un calcul en arrière-plan."""
        g = self.get_brush_prev()
        return (None if g is None else g.copy(), {i: self._fbrush_prev(i).copy() for i in self.fbrush})

    def has_edits(self, i):
        return i in self.fbrush

    def layer(self, frame):
        """Carte de retouches à modifier : frame = None pour toutes les images, sinon une image précise."""
        m = self.media
        if frame is None:
            if self.brush is None:
                self.brush = np.zeros((m.h, m.w), np.float32)
            return self.brush
        if frame not in self.fbrush:
            self.fbrush[frame] = np.zeros((m.h, m.w), np.float32)
        return self.fbrush[frame]

    def _snapshot(self, frame):
        if frame == "all":
            return (None if self.brush is None else self.brush.copy(), {k: v.copy() for k, v in self.fbrush.items()})
        cur = self.brush if frame is None else self.fbrush.get(frame)
        return None if cur is None else cur.copy()

    def _restore(self, frame, snap):
        if frame == "all":
            self.brush, self.fbrush = snap
        elif frame is None:
            self.brush = snap
        elif snap is None:
            self.fbrush.pop(frame, None)
        else:
            self.fbrush[frame] = snap
        self.touched("all")

    def push_undo(self, frame):
        self.undo = (self.undo + [(frame, self._snapshot(frame))])[-20:]
        self.redo = []

    def touched(self, frame):
        if frame is None:
            self.brush_prev = None
        elif frame == "all":
            self.brush_prev = None
            self.fbrush_prev = {}
        else:
            self.fbrush_prev.pop(frame, None)
        self.brush_ver += 1

    def pop_undo(self):
        if not self.undo:
            return False
        frame, snap = self.undo.pop()
        self.redo = (getattr(self, "redo", []) + [(frame, self._snapshot(frame))])[-20:]
        self._restore(frame, snap)
        return True

    def pop_redo(self):
        if not getattr(self, "redo", None):
            return False
        frame, snap = self.redo.pop()
        self.undo = (self.undo + [(frame, self._snapshot(frame))])[-20:]
        self._restore(frame, snap)
        return True


# ---------------------------------------------------------------------------
def run_analysis(seg, frames, k, gpu, ai_time, say, stop):
    """Analyse des images avec le modèle k et progression estimée.
    Le calcul d'une image ne donne pas d'avancement intermédiaire : on l'estime d'après la durée mesurée les fois
    précédentes (par modèle et par appareil) et on affiche le temps restant ; la barre ne dépasse jamais l'image en
    cours. La première fois : compteur de secondes. say(texte, fraction 0-1 ou -1). Renvoie (raws, clé, s/image)."""
    n = len(frames)
    seg.use_gpu = gpu
    t0 = time.time()
    key_t = f"{k}|{'gpu' if gpu and E.gpu_available() else 'cpu'}"
    per_img = ai_time.get(key_t)
    state = {"done": 0, "stop": False}

    def tick():
        while not state["stop"]:
            el = time.time() - t0
            d = state["done"]
            est = per_img or (el / d if d else None)
            if est:
                total = est * n
                frac = max(min(el / total, (d + 0.97) / n, 0.99), d / n)
                left = max(1, int(round(total - el)))
                txt = tr("Analyse… encore ~{sec} s", sec=left) if left < 120 else \
                    tr("Analyse… encore ~{m} min", m=int(round(left / 60)))
            else:
                frac = -1 if n == 1 else d / n
                txt = tr("Analyse… {sec} s (première fois avec ce modèle : durée inconnue)", sec=int(el))
            if n > 1:
                txt += " · " + tr("image {i} / {n}", i=min(n, d + 1), n=n)
            say(txt, frac, total - el if est else None)
            time.sleep(0.25)

    def prog(d, tot):
        state["done"] = d
    threading.Thread(target=tick, daemon=True).start()
    try:
        raws = seg.predict_many(frames, k, prog, stop)
    finally:
        state["stop"] = True
    if raws is None:
        return None, key_t, None
    spent = (time.time() - t0) / max(1, n)
    ai_time[key_t] = spent if not per_img else 0.6 * per_img + 0.4 * spent
    return [r.astype(np.float16) for r in raws], key_t, spent


class RefineWorker(QThread):
    """Analyse avec un modèle lent (Qualité) en arrière-plan, pendant que l'aperçu rapide est affiché et qu'on
    peut travailler. Son propre analyseur : il ne bloque pas les autres calculs."""
    progress = Signal(object, str, float)
    done = Signal(object, str, float)            # fichier, modèle, secondes par image

    def __init__(self, ai_time):
        super().__init__()
        self.q = queue.Queue()
        self.alive = True
        self.seg = E.Segmenter()
        self.ai_time = ai_time

    def submit(self, item, k, gpu):
        self.q.put((item, k, gpu))

    def stop(self):
        self.alive = False
        self.q.put(None)

    def run(self):
        while True:
            job = self.q.get()
            if job is None or not self.alive:
                return
            item, k, gpu = job
            if item.refining != k or item.removed or k in item.raws:
                continue
            try:
                m = item.load()
                frames = [np.ascontiguousarray(f[..., :3]) for f in m.frames]
                raws, key_t, per = run_analysis(
                    self.seg, frames, k, gpu, self.ai_time,
                    lambda t, f, left: self.progress.emit(item, t, f),
                    lambda: not self.alive or item.refining != k or item.removed)
                if raws is not None and self.alive and item.refining == k:
                    item.set_raws(k, raws)
                    self.done.emit(item, k, per or 0.0)
            except Exception:
                traceback.print_exc()
                if item.refining == k:
                    item.refining = None
                    self.done.emit(item, "", 0.0)
            finally:
                self.seg._sessions.clear()   # libère la mémoire (~4 Go) : les résultats sont gardés


class Worker(QThread):
    progress = Signal(object, str, float)      # item (ou None), texte, fraction (-1 = indéterminé)
    result = Signal(object, int, list)
    job_done = Signal(str, object)
    download_done = Signal(str, bool, str)
    export_done = Signal(list, list)
    failed = Signal(str)
    embed_ready = Signal(object, int)
    embed_started = Signal(object, int)
    sam_download_done = Signal(bool, str)
    ai_time_changed = Signal(str, float)       # modèle|appareil, secondes par image
    refine_request = Signal(object, str, bool)  # fichier, modèle lent, carte graphique

    def __init__(self, selector):
        super().__init__()
        self.ai_time = {}
        self.q = queue.Queue()
        self.seg = E.Segmenter()
        self.selector = selector
        self.cancel = False

    def submit(self, job):
        self.q.put(job)

    def busy_with(self, kind):
        return getattr(self, "current", None) == kind or any(j and j[0] == kind for j in list(self.q.queue))

    def stop(self):
        self.cancel = True
        self.q.put(None)

    def _check(self):
        if self.cancel:
            raise InterruptedError()

    def run(self):
        while True:
            job = self.q.get()
            if job is None:
                return
            self.cancel = False
            self.current = job[0]
            item = job[1] if job[0] in ("convert", "embed") else None
            try:
                getattr(self, "_" + job[0])(*job[1:])
            except InterruptedError:
                pass
            except Exception as e:
                msg = str(e)
                if "alloc" in msg.lower() or "memory" in msg.lower() or isinstance(e, MemoryError):
                    msg = tr("Mémoire insuffisante pour ce modèle. Essayez le modèle « Équilibré ».") + "\n\n" + msg[:300]
                self.failed.emit(msg + "\n\n" + traceback.format_exc()[-1500:])
            finally:
                self.current = None
                self.job_done.emit(job[0], item)

    def _convert(self, item, s, gen, brushes, quiet):
        if item.gen != gen:
            return
        m = item.load()
        n = len(m.frames)
        say = (lambda txt, f: self.progress.emit(item, txt, f)) if not quiet else (lambda txt, f: None)
        if s["mode"] == "ai":
            k = s["model"]
            self._last_key = k
            pv = E.MODELS[k].get("preview")
            if item.refining and item.refining != k:
                item.refining = None          # on a changé de modèle : l'analyse lente en cours n'a plus d'intérêt
            use, request = k, False
            if k not in item.raws and pv and E.model_available(pv) and not s.get("no_preview"):
                # modèle lent : aperçu rapide tout de suite, le modèle lent tourne ensuite en arrière-plan
                use = pv
                if item.refining != k:
                    item.refining = k
                    request = True
            if use not in item.raws:
                if not E.model_available(use):
                    raise RuntimeError(tr("Le modèle de détection n'est pas installé."))
                frames = [np.ascontiguousarray(f[..., :3]) for f in m.frames]
                t0 = time.time()
                pre = tr("Aperçu rapide") + " · " if use != k else ""
                raws, key_t, _ = run_analysis(
                    self.seg, frames, use, s["gpu"], self.ai_time,
                    lambda t, f, left: say(pre + t + " · " + self.device_label(), f * 0.85 if f >= 0 else -1),
                    lambda: self.cancel or item.gen != gen)
                if raws is None:
                    self._check()
                    return
                self.ai_time_changed.emit(key_t, self.ai_time[key_t])
                item.ai_stats = (n, time.time() - t0, self.device_label())
                item.set_raws(use, raws)
            if request:
                self.refine_request.emit(item, k, bool(s["gpu"]))   # après l'aperçu : pas de concurrence
            praws = item.prev_raws[use]
        else:
            praws = []
            for i, pf in enumerate(item.prev_frames):
                self._check()
                if item.gen != gen:
                    return
                say(tr("Détection du fond…"), i / n * 0.5)
                praws.append(E.color_mask(np.ascontiguousarray(pf[..., :3]), s))
        outs = []
        base = 0.85 if s["mode"] == "ai" else 0.5
        for i in range(n):
            self._check()
            if item.gen != gen:
                return
            say(tr("Détourage…") if n == 1 else tr("Détourage… image {i} / {n}", i=i + 1, n=n), base + (1 - base) * i / n)
            outs.append(E.process(item.prev_frames[i], E.temporal_smooth(praws, i, s["temporal"]), s,
                                  item.prev_scale, Item._combine(brushes[0], brushes[1].get(i))))
        self.result.emit(item, gen, outs)

    def device_label(self):
        if self.seg.device == "gpu":
            return tr("carte graphique")
        w = self.seg.parallel_workers(getattr(self, "_last_key", E.DEFAULT_MODEL))
        return tr("processeur") + (f" ×{w}" if w > 1 else "")

    def _embed(self, item, frame, gpu):
        if frame in item.sam:
            self.embed_ready.emit(item, frame)
            return
        if not E.sam_available():
            return
        item.load()
        self.selector.use_gpu = gpu
        self.embed_started.emit(item, frame)
        t0 = time.time()
        e = self.selector.embed(np.ascontiguousarray(item.prev_frames[frame][..., :3]))
        e["time"] = time.time() - t0
        item.sam[frame] = e
        self.embed_ready.emit(item, frame)

    def _download_sam(self):
        try:
            E.download_sam(lambda d, t: self.progress.emit(
                None, tr("Téléchargement du modèle de sélection d'objets… {d} / {t} Mo", d=d // 2 ** 20,
                         t=max(t, 1) // 2 ** 20), d / max(t, 1)), lambda: self.cancel)
            self.progress.emit(None, "", -1)
            self.sam_download_done.emit(True, "")
        except Exception as e:
            self.sam_download_done.emit(False, str(e))

    def _download(self, model):
        try:
            E.download_model(model, lambda d, t: self.progress.emit(
                None, tr("Téléchargement du modèle… {d} / {t} Mo", d=d // 2 ** 20, t=max(t, 1) // 2 ** 20),
                d / max(t, 1)), lambda: self.cancel)
            self.download_done.emit(model, True, "")
        except Exception as e:
            self.download_done.emit(model, False, str(e))

    def _export(self, items, cfg, common):
        """cfg[kind] = (réglages, options d'enregistrement) : chaque fichier utilise ceux de son type."""
        done, errors = [], []
        for k, item in enumerate(items):
            try:
                self._check()
                m = item.load()
                s, eo = cfg["anim" if m.animated else "still"]
                self.seg.use_gpu = common["gpu"]
                n = len(m.frames)
                lab = item.name if len(items) == 1 else f"{k + 1}/{len(items)} · {item.name}"
                tot = 2 * n

                def say(txt, j):
                    self.progress.emit(None, f"{txt} — {lab}", (k + j / tot) / len(items))
                if s["mode"] == "ai":
                    if s["model"] not in item.raws:
                        self.seg.use_gpu = common["gpu"]
                        raws = self.seg.predict_many(
                            [np.ascontiguousarray(f[..., :3]) for f in m.frames], s["model"],
                            lambda d, tot: say(tr("Analyse"), d), lambda: self.cancel)
                        if raws is None:
                            raise InterruptedError()
                        raws = [r.astype(np.float16) for r in raws]
                        item.set_raws(s["model"], raws)
                    raws = item.raws[s["model"]]
                else:
                    raws = [E.color_mask(np.ascontiguousarray(f[..., :3]), s) for f in m.frames]
                keep = [i for i in range(n) if i not in item.excluded] or list(range(n))
                outs = []
                for j, i in enumerate(keep):
                    self._check()
                    say(tr("Détourage"), n + j)
                    outs.append(E.process(m.frames[i], E.temporal_smooth(raws, i, s["temporal"]), s, 1.0, item.brush_for(i)))
                durations = [max(20, int(round(m.durations[i] / item.speed))) for i in keep]
                if eo.get("crop"):
                    box = E.crop_box([o[..., 3] for o in outs])
                    if box:
                        x0, y0, x1, y1 = box
                        outs = [o[y0:y1, x0:x1] for o in outs]
                fmt = eo["fmt"]
                folder = common.get("folder") or item.out_dir or None
                if folder:
                    os.makedirs(folder, exist_ok=True)
                path = X.output_path(m.path, fmt, folder, common["suffix"])
                say(tr("Écriture"), tot)
                opts = dict(eo, matte=tuple(eo["matte_color"]) if eo.get("use_matte") else None)
                X.save(outs, durations, path, fmt, opts, loop=m.loop)
                done.append(path)
            except InterruptedError:
                errors.append(tr("Enregistrement annulé."))
                break
            except Exception as e:
                errors.append(f"{item.name} : {e}")
        self.export_done.emit(done, errors)


class TrackWorker(QThread):
    """Suivi d'éléments dans un GIF, dans un fil à part : il ne fait pas la queue derrière les autres calculs,
    et plusieurs éléments peuvent être suivis à la suite (file d'attente).
    Quand il n'a rien à faire et que « Suivre » est choisi, il analyse à l'avance les images du GIF."""
    progress = Signal(int, int, int)            # n° du suivi, images faites, total
    done = Signal(int, object, list, float, int)  # n° du suivi, fichier, [(image, masque)], cible, images non retrouvées
    warm = Signal(object, int, int)             # fichier, images analysées, total (préparation)

    FLOW_SCORE = 0.75    # ressemblance minimale quand le mouvement indique où est l'élément
    SEARCH_SCORE = 0.85  # ressemblance minimale quand il faut le rechercher dans toute l'image

    def __init__(self, selector=None):
        super().__init__()
        self.q = queue.Queue()
        self.cancelled = set()
        self.alive = True
        self.selector = selector
        self.embed_lock = threading.Lock()
        self.prewarm_item = None

    def submit(self, jid, item, f0, w0, target):
        self.q.put((jid, item, f0, w0, target))

    def prewarm(self, item):
        self.prewarm_item = item
        self.q.put(("warm",))

    def cancel(self, jid):
        self.cancelled.add(jid)

    def stop(self):
        self.alive = False
        self.prewarm_item = None
        self.q.put(None)

    def run(self):
        while True:
            job = self.q.get()
            if job is None or not self.alive:
                return
            if job[0] == "warm":
                self._warm()
                continue
            jid = job[0]
            if jid in self.cancelled:
                continue
            try:
                out, missed = self._track(*job)
            except InterruptedError:
                continue
            except Exception:
                traceback.print_exc()
                out, missed = [], 0
            if jid not in self.cancelled:
                self.done.emit(jid, job[1], out, float(job[4]), missed)
            if self.prewarm_item is not None:
                self.q.put(("warm",))

    # ------------------------------------------------------------------
    def _embedding(self, item, k):
        e = item.sam.get(k)
        if e is None:
            with self.embed_lock:
                e = item.sam.get(k)
                if e is None:
                    e = self.selector.embed(np.ascontiguousarray(item.prev_frames[k][..., :3]))
                    item.sam[k] = e
        return e

    def _warm(self):
        """Analyse à l'avance les images du GIF, une à la fois, en s'arrêtant dès qu'un suivi est demandé."""
        it = self.prewarm_item
        if it is None or self.selector is None or not E.sam_available() or not it.prev_frames:
            return
        n = len(it.prev_frames)
        for k in range(n):
            if not self.alive or self.prewarm_item is not it or not self.q.empty():
                return
            if k not in it.sam:
                self._embedding(it, k)
            self.warm.emit(it, sum(1 for j in range(n) if j in it.sam), n)

    @staticmethod
    def _cells(e, mask):
        gh, gw = int(np.ceil(e["nh"] / 16)), int(np.ceil(e["nw"] / 16))
        m = cv2.resize(mask.astype(np.float32), (gw, gh), interpolation=cv2.INTER_AREA)
        out = np.zeros((64, 64), np.float32)
        out[:gh, :gw] = m
        return out, gh, gw

    @staticmethod
    def _grid(e):
        F = e["emb"][0]
        return F / (np.linalg.norm(F, axis=0, keepdims=True) + 1e-6)

    def _signature(self, e, mask):
        """« Apparence » de l'élément pour l'IA : moyenne de ses caractéristiques sur la zone du masque."""
        F = self._grid(e)
        w, _, _ = self._cells(e, mask)
        if w.sum() < 0.5:
            ys, xs = np.nonzero(mask > 0.5)
            if not len(xs):
                return None
            w = np.zeros((64, 64), np.float32)
            w[min(63, int(ys.mean() * e["s"] / 16)), min(63, int(xs.mean() * e["s"] / 16))] = 1
        v = (F * w).sum((1, 2))
        return v / (np.linalg.norm(v) + 1e-6)

    def _score(self, e, mask, ref):
        sig = self._signature(e, mask)
        return -1.0 if sig is None else float(sig @ ref)

    def _cut_from_guess(self, e, k, frame, guess):
        b = (guess > 0.5).astype(np.uint8)
        ys, xs = np.nonzero(b)
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        mx, my = max(2, int((x1 - x0) * 0.08)), max(2, int((y1 - y0) * 0.08))
        h, wd = b.shape
        box = (max(0, x0 - mx), max(0, y0 - my), min(wd - 1, x1 + mx), min(h - 1, y1 + my))
        dist = cv2.distanceTransform(b, cv2.DIST_L2, 3)
        pts = []
        for _ in range(3):
            yy, xx = np.unravel_index(int(np.argmax(dist)), dist.shape)
            if dist[yy, xx] < 1:
                break
            pts.append((float(xx), float(yy), 1))
            cv2.circle(dist, (int(xx), int(yy)), max(3, int(dist[yy, xx] * 2)), 0, -1)
        cut = self.selector.mask_prompt(e, pts, box, frame)
        c = cut > 0.5
        inter, union = float((c & (b > 0)).sum()), float((c | (b > 0)).sum()) or 1.0
        return cut, inter / union

    def _search(self, e, frame, ref):
        """Recherche l'élément dans toute l'image : point le plus ressemblant (+ point le moins ressemblant à exclure)."""
        F = self._grid(e)
        sim = np.tensordot(ref, F, 1)
        gh, gw = int(np.ceil(e["nh"] / 16)), int(np.ceil(e["nw"] / 16))
        sim[gh:, :] = -2
        sim[:, gw:] = -2
        i, j = np.unravel_index(int(np.argmax(sim)), sim.shape)
        sim2 = np.where(sim < -1.5, 2.0, sim)
        ii, jj = np.unravel_index(int(np.argmin(sim2)), sim.shape)
        s = e["s"]
        pts = [((j * 16 + 8) / s, (i * 16 + 8) / s, 1), ((jj * 16 + 8) / s, (ii * 16 + 8) / s, 0)]
        return self.selector.mask_prompt(e, pts, None, frame)

    def _track(self, jid, item, f0, w0, target):
        """Reporte une retouche de l'image f0 sur toutes les autres images.
        Pour chaque image : si l'élément a été trouvé sur l'image voisine, le mouvement (flux optique) indique
        où il est, et l'IA de sélection le redécoupe ; sinon, il est recherché dans toute l'image d'après son
        apparence. Il n'est retouché que si l'IA est assez sûre que c'est le même élément : les images où il est
        caché ou méconnaissable sont laissées telles quelles (et comptées)."""
        frames = item.prev_frames
        n = len(frames)
        ph, pw = frames[0].shape[:2]
        m = item.media
        w_start = cv2.resize(w0, (pw, ph), interpolation=cv2.INTER_AREA).astype(np.float32)
        area0 = float((w_start > 0.5).sum()) or 1.0
        gray = lambda i: cv2.cvtColor(np.ascontiguousarray(frames[i][..., :3]), cv2.COLOR_RGB2GRAY)
        gy, gx = np.mgrid[0:ph, 0:pw].astype(np.float32)
        dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        ref = self._signature(self._embedding(item, f0), w_start)
        total, done, out, missed = n - 1, 0, [], 0
        for seq in (range(f0 + 1, n), range(f0 - 1, -1, -1)):
            w, g_prev = w_start, gray(f0)
            for k in seq:
                if not self.alive or jid in self.cancelled:
                    raise InterruptedError()
                frame = np.ascontiguousarray(frames[k][..., :3])
                g = gray(k)
                e = self._embedding(item, k)
                found = None
                if w is not None:
                    flow = dis.calc(g, g_prev, None)
                    guess = cv2.remap(w, gx + flow[..., 0], gy + flow[..., 1], cv2.INTER_LINEAR, borderValue=0)
                    if (guess > 0.5).sum() >= area0 * 0.08:
                        cut, iou = self._cut_from_guess(e, k, frame, guess)
                        if iou >= 0.35 and self._score(e, cut > 0.5, ref) >= self.FLOW_SCORE:
                            found = cut
                if found is None and ref is not None:
                    cut = self._search(e, frame, ref)
                    a = float((cut > 0.5).sum())
                    if 0.2 * area0 <= a <= 5 * area0 and self._score(e, cut > 0.5, ref) >= self.SEARCH_SCORE:
                        found = cut
                g_prev = g
                done += 1
                if found is None:
                    w = None
                    missed += 1
                    self.progress.emit(jid, done, total)
                    continue
                w = found.astype(np.float32)
                full = cv2.resize(w, (m.w, m.h), interpolation=cv2.INTER_LINEAR)
                if target > 0:
                    full = E.restore_alpha(np.ascontiguousarray(m.frames[k][..., :3]), full)
                else:
                    rr = max(1, int(round(m.w / pw)))
                    full = cv2.dilate(full, np.ones((2 * rr + 1, 2 * rr + 1), np.uint8))
                out.append((k, full.astype(np.float32)))
                self.progress.emit(jid, done, total)
        return out, missed


class HoverWorker(QThread):
    """Calcule le masque de l'objet survolé en arrière-plan ; seule la dernière demande compte."""
    ready = Signal(int, object)

    def __init__(self, selector):
        super().__init__()
        self.selector = selector
        self.cond = threading.Condition()
        self.req = None
        self.alive = True

    def request(self, rid, e, points, box, guide):
        with self.cond:
            self.req = (rid, e, points, box, guide)
            self.cond.notify()

    def stop(self):
        with self.cond:
            self.alive = False
            self.cond.notify()

    def run(self):
        while True:
            with self.cond:
                while self.req is None and self.alive:
                    self.cond.wait()
                if not self.alive:
                    return
                rid, e, points, box, guide = self.req
                self.req = None
            try:
                self.ready.emit(rid, self.selector.mask_prompt(e, points, box, guide))
            except Exception:
                pass


# ---------------------------------------------------------------------------
def sep():
    f = QFrame()
    f.setObjectName("sep")
    return f


def label(text, name=None, wrap=False):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


class FocusReleaser(QObject):
    """Clic en dehors d'un curseur / champ en cours d'édition : on quitte le mode édition."""

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and ev.key() == Qt.Key.Key_Shift \
                and not ev.isAutoRepeat():
            self.parent().on_shift(ev.type() == QEvent.Type.KeyPress)
        if ev.type() == QEvent.Type.KeyPress and ev.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            main = self.parent()
            fw = QApplication.focusWidget()
            typing = isinstance(fw, (QAbstractSpinBox, QLineEdit, QComboBox, EditSlider)) or \
                (fw is not None and isinstance(fw.parentWidget(), QAbstractSpinBox))
            if not typing and obj is (fw or main) and QApplication.activeWindow() is main:
                main.step_frame(-1 if ev.key() == Qt.Key.Key_Left else 1)
                return True
        if ev.type() == QEvent.Type.MouseButtonPress:
            fw = QApplication.focusWidget()
            w = fw
            while w is not None and not isinstance(w, (EditSlider, QAbstractSpinBox, QComboBox)):
                w = w.parentWidget()
            if w is not None:
                gp = ev.globalPosition().toPoint()
                if not w.rect().contains(w.mapFromGlobal(gp)):
                    popup = isinstance(w, QComboBox) and w.view().isVisible()
                    if not popup:
                        w.clearFocus()
        return False


class MainWindow(QMainWindow):
    est_ready = Signal(int, int)
    upd_ready = Signal(object, str, bool)       # infos de la dernière version (ou None), erreur, recherche demandée
    upd_progress = Signal(int, int)
    upd_downloaded = Signal(str, str)           # chemin de l'installeur, erreur

    def __init__(self, files=()):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.est_rid = 0
        ico = os.path.join(E.APP_DIR, "icon.ico")
        if os.path.isfile(ico):
            self.setWindowIcon(QIcon(ico))
        self.setMinimumSize(980, 640)
        self.resize(1380, 860)
        self.qs = QSettings("OSG", APP_NAME)
        self.theme_mode = self.qs.value("theme", "system")
        self.lang_mode = self.qs.value("language", "system")
        I.set_lang(self.lang_mode)
        self.gpu_detected = E.gpu_available()
        g = self.qs.value("gpu", None)
        self.gpu_on = (g == "true") if g in ("true", "false") else self.gpu_detected
        self.save_folder = self.qs.value("folder", "") or ""
        self.accent = T.system_accent()
        self.kind = "still"
        self._load_profiles()
        self.items = []
        self.cur = None
        self.playing = True
        self.ram_ok = set()
        self.last_dir = None
        self._icons = []
        self._last_pt = None
        self.settings_dlg = None

        self.selector = E.ObjectSelector()
        self.hover = HoverWorker(self.selector)
        self.hover.ready.connect(self.on_hover_ready)
        self.hover.start()
        self.hover_rid = 0
        self.edit_scope = "frame"   # GIF : retouches sur l'image affichée seulement, ou sur toutes
        self.hover_mode = "erase"
        self.obj_mask = None
        self.obj_edge = None
        self.worker = Worker(self.selector)
        self.worker.embed_ready.connect(self.on_embed_ready)
        self.worker.embed_started.connect(self.on_embed_started)
        self.tracker = TrackWorker(self.selector)
        self.tracker.progress.connect(self.on_track_progress)
        self.tracker.done.connect(self.on_track_done)
        self.tracker.warm.connect(self.on_track_warm)
        self.tracker.start()
        self.tracks = {}        # suivis en cours : n° -> dict(item, entry, done, total)
        self.track_seq = 0
        self.sel_points = []    # sélection en cours (Ctrl+clic) : points (x, y, 1/0) en pixels d'aperçu
        self.sel_box = None
        # progression de l'analyse des objets : estimée d'après la durée des analyses précédentes
        try:
            E.sam_variant = self.qs.value("sam_variant", "fast") or "fast"
            if E.sam_variant not in E.SAM_VARIANTS:
                E.sam_variant = "fast"
            self.embed_expected = float(self.qs.value("embed_time_" + E.effective_sam_variant(), 0) or 0)
        except (TypeError, ValueError):
            self.embed_expected = 0.0
        self.embed_running = None      # (item, image, début)
        self.embed_timer = QTimer(self, interval=60, timeout=self.update_embed_progress)
        self.worker.sam_download_done.connect(self.on_sam_download_done)
        self.worker.progress.connect(self.on_progress)
        try:
            self.worker.ai_time = json.loads(self.qs.value("ai_time", "") or "{}")
        except Exception:
            self.worker.ai_time = {}
        self.worker.ai_time_changed.connect(
            lambda k, v: self.qs.setValue("ai_time", json.dumps(self.worker.ai_time)))
        # analyse lente (Qualité) en arrière-plan pendant que l'aperçu rapide est affiché
        self.refiner = RefineWorker(self.worker.ai_time)
        self.worker.refine_request.connect(self.refiner.submit)
        self.refiner.progress.connect(self.on_refine_progress)
        self.refiner.done.connect(self.on_refine_done)
        self.refiner.start()
        self.pending_save = None
        E.remove_obsolete_models()
        self.worker.result.connect(self.on_result)
        self.worker.job_done.connect(self.on_job_done)
        self.worker.download_done.connect(self.on_download_done)
        self.worker.export_done.connect(self.on_export_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

        self.play_timer = QTimer(self, singleShot=True, timeout=self.next_frame)
        self.live_timer = QTimer(self, singleShot=True, interval=25, timeout=self.live_frame)
        self.full_timer = QTimer(self, singleShot=True, interval=220, timeout=self.reprocess_full)
        self.persist_timer = QTimer(self, singleShot=True, interval=600, timeout=self._persist)
        self.est_timer = QTimer(self, singleShot=True, interval=500, timeout=self.run_estimate)
        self.est_ready.connect(self.on_estimate)
        # mises à jour
        self.update_auto = self.qs.value("update_auto", "true") != "false"
        self.update_info = None
        self.update_state = "idle"
        self.upd_ready.connect(self.on_update_checked)
        self.upd_progress.connect(self.on_update_progress)
        self.upd_downloaded.connect(self.on_update_downloaded)

        self._focus_releaser = FocusReleaser(self)
        QApplication.instance().installEventFilter(self._focus_releaser)

        self._build()
        self._load_controls()
        self._shortcuts()
        QTimer.singleShot(3000, self.start_update_check)
        self.apply_theme()
        try:
            QGuiApplication.styleHints().colorSchemeChanged.connect(
                lambda *_: self.apply_theme() if self.theme_mode == "system" else None)
        except Exception:
            pass
        self.setAcceptDrops(True)
        self.refresh_ui()
        if files:
            self.add_files(list(files))

    # ============================================================ profils
    def _load_profiles(self):
        try:
            data = json.loads(self.qs.value("profiles_v1", "") or "{}")
        except Exception:
            data = {}
        self.profiles = {k: {DEFAULT_PROFILE: factory(k)} for k in KINDS}
        self.state = {}
        for kind in KINDS:
            for name, p in data.get("profiles", {}).get(kind, {}).items():
                if name != DEFAULT_PROFILE:
                    self.profiles[kind][name] = sanitize(p, kind)
            st = data.get("state", {}).get(kind, {})
            prof = st.get("profile") if st.get("profile") in self.profiles[kind] else DEFAULT_PROFILE
            work = sanitize(st, kind) if st else copy.deepcopy(self.profiles[kind][prof])
            self.state[kind] = {"profile": prof, "s": work["s"], "eo": work["eo"]}

    def _persist(self):
        data = {"profiles": {k: {n: p for n, p in self.profiles[k].items() if n != DEFAULT_PROFILE} for k in KINDS},
                "state": self.state}
        self.qs.setValue("profiles_v1", json.dumps(data))

    @property
    def s(self):
        return self.state[self.kind]["s"]

    @property
    def eo(self):
        return self.state[self.kind]["eo"]

    def profile_name(self, kind=None):
        return self.state[kind or self.kind]["profile"]

    def profile_values(self, kind=None):
        kind = kind or self.kind
        return self.profiles[kind][self.state[kind]["profile"]]

    def full_s(self, kind=None):
        return dict(self.state[kind or self.kind]["s"], gpu=self.gpu_on)

    def is_modified(self, store, key):
        return self.state[self.kind][store][key] != self.profile_values()[store][key]

    def any_modified(self):
        return any(self.is_modified(st, k) for st in ("s", "eo") for k in self.state[self.kind][st])

    def display_profile(self, name):
        return tr("Par défaut") if name == DEFAULT_PROFILE else name

    def set_kind(self, kind):
        if kind == self.kind:
            return
        self.kind = kind
        self._load_controls()
        self.populate_profiles()
        self.populate_formats()

    # ============================================================ construction
    def ic(self, widget, name, role="text2"):
        self._icons.append((widget, name, role))
        return widget

    def _shortcuts(self):
        for seq, fn in (("Ctrl+Z", self.undo_brush), ("Ctrl+Y", self.redo_brush), ("Ctrl+Shift+Z", self.redo_brush),
                        ("Ctrl+C", self.copy_result), ("Ctrl+V", self.paste),
                        ("Ctrl+O", self.browse), ("Ctrl+S", lambda: self.save(False)),
                        ("Delete", self.remove_current), ("Space", self.toggle_play),
                        ("Ctrl+Return", self.on_convert_clicked), ("Escape", self.on_escape),
                        ("Return", self.on_enter), ("Enter", self.on_enter), ("Shift+Return", self.on_enter)):
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(fn)
            self.addAction(a)

    def _build(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 10, 16, 16)
        outer.setSpacing(12)

        # ---- en-tête
        head = QHBoxLayout()
        head.setSpacing(8)
        self.logo = QLabel()
        if os.path.isfile(os.path.join(E.APP_DIR, "icon.ico")):
            self.logo.setPixmap(QIcon(os.path.join(E.APP_DIR, "icon.ico")).pixmap(24, 24))
        head.addWidget(self.logo)
        head.addWidget(label(APP_NAME, "title"))
        head.addStretch(1)
        self.b_add = self.ic(QPushButton(tr("  Ajouter des fichiers")), "plus", "text")
        self.b_add.clicked.connect(self.browse)
        head.addWidget(self.b_add)
        self.b_update = QPushButton(tr("  Mise à jour"))
        self.b_update.setObjectName("accent")
        self.b_update.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_update.clicked.connect(self.show_update_dialog)
        self.b_update.hide()
        self.ic(self.b_update, "update", "on_accent")
        head.addWidget(self.b_update)
        self.b_settings = QPushButton(tr("  Paramètres"))
        self.b_settings.setToolTip(tr("Thème, langue et performance"))
        self.b_settings.clicked.connect(self.open_settings)
        self.ic(self.b_settings, "gear", "text")
        head.addWidget(self.b_settings)
        outer.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(12)
        outer.addLayout(body, 1)

        # ---- zone d'aperçu
        vcard = QFrame()
        vcard.setObjectName("card")
        vl = QVBoxLayout(vcard)
        vl.setContentsMargins(8, 8, 8, 8)
        vl.setSpacing(6)
        self.viewer = Viewer()
        for k, v in getattr(self, "_view_state", {}).items():
            setattr(self.viewer, k, v)
        self.viewer.browse.connect(self.browse)
        self.viewer.files_dropped.connect(self.add_files)
        self.viewer.stroke.connect(self.on_stroke)
        self.viewer.stroke_end.connect(self.on_stroke_end)
        self.viewer.picked.connect(self.on_pick)
        self.viewer.obj_hover.connect(self.on_obj_hover)
        self.viewer.obj_leave.connect(self.clear_obj_overlay)
        self.viewer.obj_click.connect(self.on_obj_click)
        self.viewer.obj_point.connect(self.on_obj_point)
        self.viewer.obj_box.connect(self.on_obj_box)
        self.viewer.obj_box_hover.connect(self.on_obj_box_hover)
        vl.addWidget(self.viewer, 1)

        self.bottom = QWidget()
        bl = QHBoxLayout(self.bottom)
        bl.setContentsMargins(4, 2, 4, 0)
        bl.setSpacing(8)
        self.b_play = QToolButton()
        self.b_play.setObjectName("icon")
        self.b_play.setIconSize(QSize(18, 18))
        self.b_play.setToolTip(tr("Lecture / pause (Espace)"))
        self.b_play.clicked.connect(self.toggle_play)
        self.frame_slider = JumpSlider(Qt.Orientation.Horizontal)
        self.frame_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.frame_slider.setMinimumWidth(90)
        self.frame_slider.valueChanged.connect(self.set_frame)
        self.frame_slider.sliderPressed.connect(lambda: self.play_timer.stop())
        self.frame_slider.sliderReleased.connect(self.resume_play)
        self.frame_label = label("", "secondary")
        self.frame_label.setMinimumWidth(96)
        self.anim_box = QWidget()
        al = QHBoxLayout(self.anim_box)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(0)
        self.b_prev = IconButton("step_prev", tr("Image précédente (flèche gauche)"), "text", 16)
        self.b_prev.clicked.connect(lambda: self.step_frame(-1))
        self.b_next = IconButton("step_next", tr("Image suivante (flèche droite)"), "text", 16)
        self.b_next.clicked.connect(lambda: self.step_frame(1))
        al.addWidget(self.b_prev)
        al.addWidget(self.b_play)
        al.addWidget(self.b_next)
        al.addSpacing(6)
        al.addWidget(self.frame_slider, 1)
        al.addWidget(self.frame_label)
        bl.addWidget(self.anim_box, 1)
        self.anim_spacer = QWidget()
        self.anim_spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bl.addWidget(self.anim_spacer)
        self.tools_box = QWidget()
        tl = QHBoxLayout(self.tools_box)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(2)
        self.quick = {}
        for key, icon, tip in (
                ("object", "objsel", tr("Sélection d'objets : clic = effacer l'élément, Maj + clic = le remettre")),
                ("keep", "brush", tr("Pinceau Garder")),
                ("erase", "eraser", tr("Pinceau Effacer"))):
            b = QToolButton()
            b.setObjectName("tool")
            b.setCheckable(True)
            b.setIconSize(QSize(18, 18))
            b.setToolTip(tip + tr("  (Échap : désélectionner)"))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.toggled.connect(lambda on, k=key: self.on_tool(k, on))
            self.ic(b, icon, "text")
            tl.addWidget(b)
            self.quick[key] = b
        self.scope_seg = Segmented([tr("Cette image"), tr("Suivre"), tr("Toutes")])
        self.scope_seg.setToolTip(tr("GIF : où s'applique une retouche (sélection d'objets, pinceaux) :\n"
                                     "• Cette image : l'image affichée seulement\n"
                                     "• Suivre : l'élément est retrouvé et retouché sur toutes les autres images, même s'il "
                                     "bouge\n• Toutes : la même zone sur toutes les images"))
        self.scope_seg.set_index({"frame": 0, "track": 1, "all": 2}[self.edit_scope])
        self.scope_seg.changed.connect(self.on_scope)
        tl.addSpacing(4)
        tl.addWidget(self.scope_seg)
        vsep = QFrame()
        vsep.setObjectName("vsep")
        vsep.setFixedSize(1, 22)
        tl.addSpacing(6)
        tl.addWidget(vsep)
        tl.addSpacing(2)
        bl.addWidget(self.tools_box)
        self.view_seg = Segmented([tr("Côte à côte"), tr("Comparateur")], ["side", "split"])
        # icônes seules (la barre du bas est étroite) ; le nom s'affiche au survol
        for b, tip in zip(self.view_seg.buttons, (tr("Côte à côte : avant / après"),
                                                  tr("Comparateur : faites glisser la barre"))):
            b.setText("")
            b.setToolTip(tip)
            b.setMinimumWidth(38)
        self.view_seg.changed.connect(self.set_view_mode)
        bl.addWidget(self.view_seg)
        self.b_bg = QToolButton()
        self.b_bg.setObjectName("icon")
        self.b_bg.setIconSize(QSize(18, 18))
        self.b_bg.setToolTip(tr("Fond de l'aperçu"))
        self.b_bg.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        bgm = QMenu(self.b_bg)
        bgg = QActionGroup(self)
        for key, text in (("checker", "Damier (transparence)"), ("white", "Blanc"), ("black", "Noir"),
                          ("color", "Couleur…")):
            a = QAction(tr(text), self, checkable=True)
            a.setChecked(key == self.viewer.bg)
            a.triggered.connect(lambda _=False, k=key: self.set_bg(k))
            bgg.addAction(a)
            bgm.addAction(a)
        self.b_bg.setMenu(bgm)
        self.ic(self.b_bg, "bg")
        bl.addWidget(self.b_bg)
        b_fit = QToolButton()
        b_fit.setObjectName("icon")
        b_fit.setIconSize(QSize(18, 18))
        b_fit.setToolTip(tr("Ajuster à la fenêtre (double-clic)"))
        b_fit.clicked.connect(self.viewer.fit)
        self.ic(b_fit, "fit")
        bl.addWidget(b_fit)
        vl.addWidget(self.bottom)

        self.strip = QListWidget()
        self.strip.setObjectName("strip")
        self.strip.setViewMode(QListView.ViewMode.IconMode)
        self.strip.setFlow(QListView.Flow.LeftToRight)
        self.strip.setWrapping(False)
        self.strip.setMovement(QListView.Movement.Static)
        self.strip.setIconSize(QSize(60, 60))
        self.strip.setFixedHeight(84)
        self.strip.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.strip.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.strip.currentRowChanged.connect(self.select_row)
        self.strip.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.strip.customContextMenuRequested.connect(self.strip_menu)
        vl.addWidget(self.strip)
        body.addWidget(vcard, 1)

        # ---- panneau de droite
        side = QFrame()
        side.setObjectName("card")
        side.setFixedWidth(372)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 16, 12, 14)
        sl.setSpacing(10)

        fh = QHBoxLayout()
        fv = QVBoxLayout()
        fv.setSpacing(1)
        self.l_name = label(tr("Aucun fichier"), "filename")
        self.l_info = label("", "secondary", wrap=True)
        fv.addWidget(self.l_name)
        fv.addWidget(self.l_info)
        self.b_frames = QPushButton(tr("Gérer les images…"))
        self.b_frames.setObjectName("link")
        self.b_frames.setToolTip(tr("Images de l'animation : retirer des images, garder une plage, vitesse"))
        self.b_frames.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_frames.clicked.connect(self.open_frames)
        fr = QHBoxLayout()
        fr.setContentsMargins(0, 2, 0, 0)
        fr.addWidget(self.b_frames)
        fr.addStretch(1)
        fv.addLayout(fr)
        fh.addLayout(fv, 1)
        self.b_remove = IconButton("close", tr("Retirer ce fichier de la liste"))
        self.b_remove.clicked.connect(self.remove_current)
        fh.addWidget(self.b_remove, 0, Qt.AlignmentFlag.AlignTop)
        sl.addLayout(fh)
        sl.addWidget(sep())

        self.b_convert = QPushButton(tr("Convertir"))
        self.b_convert.setObjectName("convert")
        self.b_convert.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_convert.clicked.connect(self.on_convert_clicked)
        sl.addWidget(self.b_convert)
        self.b_more = QPushButton(tr("Plus d'options"))
        self.b_more.setObjectName("link")
        self.b_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_more.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.b_more.clicked.connect(lambda: self.set_options_open(not self.options_open))
        sl.addWidget(self.b_more, 0, Qt.AlignmentFlag.AlignHCenter)

        self.opt_scroll = QScrollArea()
        self.opt_scroll.setWidgetResizable(True)
        self.opt_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.opt_scroll.setFrameShape(QFrame.Shape.NoFrame)
        opts = QWidget()
        opts.setObjectName("transparent")
        self._build_options(QVBoxLayout(opts))
        self.opt_scroll.setWidget(opts)
        self.opt_scroll.viewport().setAutoFillBackground(False)
        sl.addWidget(self.opt_scroll, 1)
        self.opt_spacer = QWidget()
        self.opt_spacer.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        sl.addWidget(self.opt_spacer, 1)

        # enregistrement
        self.save_box = QFrame()
        self.save_box.setObjectName("subcard")
        sv = QVBoxLayout(self.save_box)
        sv.setContentsMargins(12, 10, 12, 12)
        sv.setSpacing(8)
        sv.addWidget(label(tr("Enregistrer le résultat"), "section"))
        fr = QHBoxLayout()
        fr.addWidget(label(tr("Format"), "secondary"))
        self.fmt = NoWheelCombo()
        self.fmt.currentIndexChanged.connect(self.on_format)
        fr.addWidget(self.fmt, 1)
        sv.addLayout(fr)
        self.comp_box = QWidget()
        cbl = QVBoxLayout(self.comp_box)
        cbl.setContentsMargins(0, 0, 0, 0)
        cbl.setSpacing(4)
        crow = QHBoxLayout()
        crow.addWidget(label(tr("Compression"), "secondary"))
        crow.addStretch(1)
        self.l_estimate = label("", "caption")
        crow.addWidget(self.l_estimate)
        cbl.addLayout(crow)
        self.comp_seg = Segmented([tr("Aucune"), tr("Légère"), tr("Moyenne"), tr("Forte")])
        self.comp_seg.setToolTip(tr("Aucune : 256 couleurs, taille réelle.\nLégère : 128 couleurs.\n"
                                    "Moyenne : 64 couleurs, 85 % de la taille.\nForte : 32 couleurs, 70 % de la taille."))
        self.comp_seg.changed.connect(lambda i: self.on_param("eo", "gif_level", i))
        cbl.addWidget(self.comp_seg)
        sv.addWidget(self.comp_box)
        self.b_save = QPushButton(tr("  Enregistrer"))
        self.b_save.setObjectName("accent")
        self.b_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_save.clicked.connect(lambda: self.save(all_items=False))
        self.ic(self.b_save, "save", "on_accent")
        srow = QHBoxLayout()
        srow.setSpacing(6)
        srow.addWidget(self.b_save, 1)
        self.b_copy = QPushButton(tr(" Copier"))
        self.b_copy.setToolTip(tr("Copier le résultat (Ctrl+C) pour le coller ailleurs, ex. dans Google Slides.\n"
                                  "Pour un GIF, l'image affichée est copiée."))
        self.b_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_copy.clicked.connect(self.copy_result)
        self.ic(self.b_copy, "copy", "text")
        srow.addWidget(self.b_copy)
        sv.addLayout(srow)
        self.b_save_all = QPushButton("")
        self.b_save_all.setObjectName("link")
        self.b_save_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_save_all.clicked.connect(lambda: self.save(all_items=True))
        sv.addWidget(self.b_save_all, 0, Qt.AlignmentFlag.AlignHCenter)
        sl.addWidget(self.save_box)

        # état
        self.status_box = QWidget()
        stl = QVBoxLayout(self.status_box)
        stl.setContentsMargins(0, 0, 0, 0)
        stl.setSpacing(4)
        self.l_status = label("", "secondary", wrap=True)
        self.pbar = QProgressBar()
        self.pbar.setTextVisible(False)
        self.pbar.setRange(0, 1000)
        sr = QHBoxLayout()
        self.b_open = QPushButton(tr("Ouvrir le dossier"))
        self.b_open.setObjectName("link")
        self.b_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_open.clicked.connect(lambda: self.last_dir and QDesktopServices.openUrl(QUrl.fromLocalFile(self.last_dir)))
        self.b_cancel = QPushButton(tr("Annuler"))
        self.b_cancel.setObjectName("link")
        self.b_cancel.clicked.connect(self.cancel_job)
        sr.addWidget(self.b_open)
        sr.addStretch(1)
        sr.addWidget(self.b_cancel)
        stl.addWidget(self.l_status)
        stl.addWidget(self.pbar)
        stl.addLayout(sr)
        sl.addWidget(self.status_box)
        body.addWidget(side)

        self.options_open = self.qs.value("options_open", "false") == "true"
        self.set_options_open(self.options_open)
        mode = self.qs.value("view", "side")
        self.viewer.mode = mode if mode in ("side", "split") else "side"
        self.view_seg.set_index(0 if self.viewer.mode == "side" else 1)
        self.set_status("")

    def _build_options(self, v):
        v.setContentsMargins(0, 4, 4, 4)
        v.setSpacing(2)
        self.rows = {}   # (store, clé) -> ligne de réglage (indicateur « modifié » + restauration)

        def section(title):
            if v.count():
                v.addSpacing(8)
                v.addWidget(sep())
                v.addSpacing(4)
            l = label(title, "section")
            l.setContentsMargins(6, 0, 0, 2)
            v.addWidget(l)

        def slider(store, key, text, lo, hi, decimals=0, suffix="", tip=""):
            r = SliderRow(text, lo, hi, 0, decimals=decimals, suffix=suffix, tip=tip)
            r.changed.connect(lambda x, st=store, k=key, d=decimals: self.on_param(st, k, x if d else int(x)))
            r.reset.connect(lambda st=store, k=key: self.reset_param(st, k))
            self.rows[(store, key)] = r
            return r

        def toggle(store, key, text, tip=""):
            r = ToggleRow(text, tip)
            r.toggled.connect(lambda b, st=store, k=key: self.on_param(st, k, bool(b)))
            r.reset.connect(lambda st=store, k=key: self.reset_param(st, k))
            self.rows[(store, key)] = r
            return r

        # --- profil
        pbox = QFrame()
        pbox.setObjectName("subcard")
        pl = QVBoxLayout(pbox)
        pl.setContentsMargins(10, 8, 10, 10)
        pl.setSpacing(6)
        self.l_profile = label("", "secondary")
        pl.addWidget(self.l_profile)
        self.profile_combo = NoWheelCombo()
        self.profile_combo.activated.connect(self.on_profile_chosen)
        pl.addWidget(self.profile_combo)
        br = QHBoxLayout()
        br.setSpacing(4)
        self.b_restore = QPushButton(tr(" Restaurer"))
        self.b_restore.setToolTip(tr("Remet tous les réglages aux valeurs du profil"))
        self.b_restore.clicked.connect(self.restore_profile)
        self.ic(self.b_restore, "reset", "text")
        self.b_save_prof = QPushButton(tr(" Enregistrer…"))
        self.b_save_prof.setToolTip(tr("Enregistrer les réglages actuels comme profil"))
        self.b_save_prof.clicked.connect(self.save_profile)
        self.ic(self.b_save_prof, "save", "text")
        self.b_del_prof = IconButton("trash", tr("Supprimer ce profil"), "text")
        self.b_del_prof.setFixedSize(32, 32)
        self.b_del_prof.clicked.connect(self.delete_profile)
        for b in (self.b_restore, self.b_save_prof):
            b.setStyleSheet("padding: 5px 8px;")
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setMinimumWidth(60)
            br.addWidget(b, 1)
        br.addWidget(self.b_del_prof)
        pl.addLayout(br)
        v.addWidget(pbox)

        # --- détection
        section(tr("Détection"))
        self.mode_seg = Segmented([tr("Sujet (auto)"), tr("Couleur unie")])
        self.mode_seg.setToolTip(tr("Sujet (auto) : trouve le sujet automatiquement.\n"
                                    "Couleur unie : enlève un fond d'une seule couleur (logos, visuels sur fond blanc...)."))
        self.mode_seg.changed.connect(lambda i: self.on_param("s", "mode", "ai" if i == 0 else "color"))
        mw = QWidget()
        ml = QHBoxLayout(mw)
        ml.setContentsMargins(6, 2, 6, 4)
        ml.addWidget(self.mode_seg)
        v.addWidget(mw)

        self.ai_box = QWidget()
        av = QVBoxLayout(self.ai_box)
        av.setContentsMargins(0, 0, 0, 0)
        av.setSpacing(2)
        hr = HeaderRow(tr("Modèle de détection"))
        hr.reset.connect(lambda: self.reset_param("s", "model"))
        self.rows[("s", "model")] = hr
        av.addWidget(hr)
        self.model = NoWheelCombo()
        for k, m in E.MODELS.items():
            self.model.addItem(tr(m["label"]), k)
        self.model.currentIndexChanged.connect(lambda: self.on_param("s", "model", self.model.currentData()))
        mwrap = QWidget()
        mwl = QVBoxLayout(mwrap)
        mwl.setContentsMargins(6, 0, 6, 0)
        mwl.setSpacing(2)
        mwl.addWidget(self.model)
        self.model_hint = label("", "caption", wrap=True)
        mwl.addWidget(self.model_hint)
        av.addWidget(mwrap)
        v.addWidget(self.ai_box)

        self.color_box = QWidget()
        kv = QVBoxLayout(self.color_box)
        kv.setContentsMargins(0, 0, 0, 0)
        kv.setSpacing(2)
        self.key_auto = ToggleRow(tr("Couleur du fond automatique"),
                                  tr("Activé : la couleur est détectée sur les bords de l'image.\n"
                                     "Désactivé : choisissez-la vous-même (pipette ou nuancier)."))
        self.key_auto.toggled.connect(self.on_key_auto)
        self.key_auto.reset.connect(lambda: self.reset_param("s", "key_color"))
        self.rows[("s", "key_color")] = self.key_auto
        kv.addWidget(self.key_auto)
        self.key_manual = QWidget()
        km = QHBoxLayout(self.key_manual)
        km.setContentsMargins(6, 2, 6, 4)
        km.setSpacing(6)
        km.addWidget(label(tr("Couleur du fond"), "secondary"), 1)
        self.key_btn = ColorButton((255, 255, 255))
        self.key_btn.setToolTip(tr("Choisir la couleur dans le nuancier"))
        self.key_btn.color_changed.connect(lambda c: self.on_param("s", "key_color", tuple(c)))
        km.addWidget(self.key_btn)
        self.b_pick = QPushButton(tr(" Pipette"))
        self.b_pick.setCheckable(True)
        self.b_pick.setToolTip(tr("Visez le fond dans l'aperçu puis cliquez (une loupe montre les pixels)"))
        self.b_pick.toggled.connect(self.on_pick_mode)
        self.ic(self.b_pick, "pipette", "text")
        km.addWidget(self.b_pick)
        kv.addWidget(self.key_manual)
        kv.addWidget(toggle("s", "border_only", tr("Seulement le fond relié aux bords"),
                            tr("Conserve les zones de même couleur à l'intérieur du sujet\n"
                               "(ex. : le blanc d'un logo posé sur fond blanc).")))
        kv.addWidget(slider("s", "tolerance", tr("Tolérance"), 0, 100,
                            tip=tr("Jusqu'à quel point une couleur proche du fond est enlevée")))
        kv.addWidget(slider("s", "key_softness", tr("Fondu de la couleur"), 0, 60,
                            tip=tr("Transition douce entre fond et sujet")))
        v.addWidget(self.color_box)

        section(tr("Contour"))
        self.recover_row = toggle("s", "recover", tr("Récupérer les détails proches du fond"),
                                  tr("Garde les parties dont la détection doute (ex. une arme fine sur un fond de couleur "
                                     "proche)\nquand leur couleur se détache du fond autour et qu'elles touchent le sujet."))
        v.addWidget(self.recover_row)
        v.addWidget(slider("s", "threshold", tr("Seuil de détection"), 0, 100, suffix=" %",
                           tip=tr("Plus haut = enlève davantage (zones incertaines considérées comme fond)")))
        v.addWidget(slider("s", "softness", tr("Douceur des bords"), 1, 100, suffix=" %",
                           tip=tr("100 % = transparence progressive ; bas = bords nets (tout ou rien)")))
        v.addWidget(slider("s", "grow", tr("Rétrécir / élargir"), -30, 30, suffix=" px",
                           tip=tr("Négatif : grignote le contour (enlève un liseré). Positif : élargit le sujet.")))
        v.addWidget(slider("s", "feather", tr("Adoucir le contour"), 0, 20, decimals=1, suffix=" px"))
        v.addWidget(slider("s", "fine_edges", tr("Affiner les bords fins"), 0, 100, suffix=" %",
                           tip=tr("Cheveux, fourrure, fumée, herbe : le contour suit les détails de l'image.\n"
                                  "0 % = désactivé.")))

        section(tr("Nettoyage"))
        v.addWidget(toggle("s", "main_subject", tr("Garder uniquement le sujet principal")))
        v.addWidget(toggle("s", "fill_holes", tr("Boucher les trous dans le sujet")))
        v.addWidget(slider("s", "min_blob", tr("Supprimer les petites taches"), 0, 5, decimals=2, suffix=" %",
                           tip=tr("Enlève les morceaux isolés plus petits que ce % de l'image")))

        section(tr("Couleurs et animation"))
        v.addWidget(slider("s", "defringe", tr("Anti-halo"), 0, 100, suffix=" %",
                           tip=tr("Retire la teinte de l'ancien fond qui reste sur les bords semi-transparents")))
        self.temporal_row = slider("s", "temporal", tr("Lissage entre images (GIF)"), 0, 100, suffix=" %",
                                   tip=tr("Évite que le contour « tremble » d'une image à l'autre"))
        v.addWidget(self.temporal_row)

        section(tr("Retouche"))
        ow = QWidget()
        ol = QVBoxLayout(ow)
        ol.setContentsMargins(6, 0, 6, 2)
        ol.setSpacing(3)
        self.b_obj = QPushButton(tr(" Sélection d'objets"))
        self.b_obj.setCheckable(True)
        self.b_obj.setToolTip(tr("Survolez un élément : il s'illumine en rouge, clic = l'effacer. "
                                 "Maj + clic = le remettre (vert)."))
        self.b_obj.toggled.connect(lambda on: self.on_tool("object", on))
        self.ic(self.b_obj, "objsel", "text")
        ol.addWidget(self.b_obj)
        self.obj_hint = label("", "caption", wrap=True)
        ol.addWidget(self.obj_hint)
        v.addWidget(ow)
        r = QHBoxLayout()
        r.setContentsMargins(6, 0, 6, 0)
        self.b_keep = QPushButton(tr(" Garder"))
        self.b_erase = QPushButton(tr(" Effacer"))
        self.ic(self.b_keep, "brush")
        self.ic(self.b_erase, "eraser")
        for b, name in ((self.b_keep, "keep"), (self.b_erase, "erase")):
            b.setCheckable(True)
            b.toggled.connect(lambda on, n=name: self.on_tool(n, on))
            r.addWidget(b)
        self.b_undo = IconButton("undo", tr("Annuler le dernier coup de pinceau (Ctrl+Z)"))
        self.b_undo.clicked.connect(self.undo_brush)
        self.b_clear = IconButton("trash", tr("Effacer toutes les retouches"))
        self.b_clear.clicked.connect(self.reset_brush)
        r.addWidget(self.b_undo)
        r.addWidget(self.b_clear)
        v.addLayout(r)
        self.brush_size = SliderRow(tr("Taille du pinceau"), 2, 300, 30, suffix=" px")
        self.brush_size.changed.connect(lambda x: (setattr(self.viewer, "brush_px", int(x)), self.viewer.update()))
        self.brush_size.set_value(self.viewer.brush_px)
        v.addWidget(self.brush_size)
        self.brush_hint = label("", "caption", wrap=True)
        self.brush_hint.setContentsMargins(6, 0, 6, 0)
        v.addWidget(self.brush_hint)

        section(tr("Enregistrement"))
        self.gif_box = QWidget()
        gl = QVBoxLayout(self.gif_box)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(2)
        gl.addWidget(toggle("eo", "use_matte", tr("GIF : fondre les bords vers une couleur"),
                            tr("Le GIF ne gère pas la semi-transparence. Indiquez la couleur du fond où il sera posé\n"
                               "(ex. : blanc pour une slide blanche) pour des bords lisses.\n"
                               "Désactivé : bords nets, valables sur tout fond mais un peu crénelés.")))
        self.matte_row = QWidget()
        mr = QHBoxLayout(self.matte_row)
        mr.setContentsMargins(6, 0, 6, 2)
        mr.addWidget(label(tr("Couleur du fond de destination"), "secondary"), 1)
        self.matte_btn = ColorButton((255, 255, 255))
        self.matte_btn.color_changed.connect(lambda c: self.on_param("eo", "matte_color", tuple(c)))
        mr.addWidget(self.matte_btn)
        gl.addWidget(self.matte_row)
        gl.addWidget(slider("eo", "alpha_cut", tr("GIF : seuil de transparence"), 1, 254,
                            tip=tr("Pixels plus transparents que ce seuil = invisibles")))
        gl.addWidget(toggle("eo", "dither", tr("GIF : tramage (dégradés plus doux)")))
        v.addWidget(self.gif_box)
        self.sprite_box = QWidget()
        spl = QVBoxLayout(self.sprite_box)
        spl.setContentsMargins(0, 0, 0, 0)
        spl.setSpacing(2)
        spl.addWidget(slider("eo", "sprite_cols", tr("Planche : colonnes (0 = automatique)"), 0, 64))
        spl.addWidget(slider("eo", "sprite_pad", tr("Planche : espacement"), 0, 64, suffix=" px"))
        spl.addWidget(toggle("eo", "sprite_json", tr("Planche : fichier de description JSON"),
                             tr("Position et durée de chaque image, pour un moteur de jeu ou un outil d'animation.")))
        v.addWidget(self.sprite_box)
        v.addWidget(toggle("eo", "crop", tr("Recadrer autour du sujet")))
        fl = label(tr("Dossier d'enregistrement"), "secondary")
        fl.setContentsMargins(6, 4, 0, 0)
        v.addWidget(fl)
        r = QHBoxLayout()
        r.setContentsMargins(6, 0, 6, 0)
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText(tr("À côté du fichier d'origine"))
        self.folder_edit.setText(self.save_folder)
        self.folder_edit.textChanged.connect(self.on_folder)
        b = IconButton("folder", tr("Choisir un dossier"))
        b.clicked.connect(self.choose_folder)
        r.addWidget(self.folder_edit, 1)
        r.addWidget(b)
        v.addLayout(r)
        v.addStretch(1)

    def _load_controls(self):
        """Affiche les réglages du type courant (images ou GIF) dans les contrôles."""
        s, eo = self.s, self.eo
        for (store, key), row in self.rows.items():
            val = (s if store == "s" else eo)[key]
            if isinstance(row, SliderRow):
                row.set_value(val)
            elif isinstance(row, ToggleRow) and key != "key_color":
                row.set_value(val)
        self.mode_seg.set_index(0 if s["mode"] == "ai" else 1)
        self.model.blockSignals(True)
        self.model.setCurrentIndex(self.model.findData(s["model"]))
        self.model.blockSignals(False)
        self.model_hint.setText(tr(E.MODELS[s["model"]]["hint"]))
        self.key_auto.set_value(s["key_color"] is None)
        if s["key_color"] is not None:
            self.key_btn.set_rgb(s["key_color"])
        self.matte_btn.set_rgb(eo["matte_color"])
        if hasattr(self, "comp_seg"):
            self.comp_seg.set_index(int(eo.get("gif_level", 0)))
        self.update_visibility()
        self.update_modified()

    def update_visibility(self):
        s, eo = self.s, self.eo
        self.ai_box.setVisible(s["mode"] == "ai")
        self.recover_row.setVisible(s["mode"] == "ai")
        self.color_box.setVisible(s["mode"] == "color")
        self.key_manual.setVisible(s["key_color"] is not None)
        self.matte_row.setVisible(bool(eo["use_matte"]))
        anim = self.kind == "anim"
        self.gif_box.setVisible(anim and eo["fmt"] == "gif")
        self.sprite_box.setVisible(anim and eo["fmt"] == "sprite")
        if hasattr(self, "comp_box"):
            self.comp_box.setVisible(anim and eo["fmt"] == "gif")
        self.temporal_row.setVisible(anim)
        self.l_profile.setText(tr("Profil pour les GIF") if anim else tr("Profil pour les images"))

    def update_modified(self):
        for (store, key), row in self.rows.items():
            row.set_modified(self.is_modified(store, key))
        mod = self.any_modified()
        self.b_restore.setEnabled(mod)
        self.b_del_prof.setEnabled(self.profile_name() != DEFAULT_PROFILE)
        self.populate_profiles()

    def populate_profiles(self):
        names = [DEFAULT_PROFILE] + sorted(n for n in self.profiles[self.kind] if n != DEFAULT_PROFILE)
        cur = self.profile_name()
        mod = self.any_modified()
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for n in names:
            text = self.display_profile(n)
            if n == cur and mod:
                text += tr(" (modifié)")
            self.profile_combo.addItem(text, n)
        self.profile_combo.setCurrentIndex(names.index(cur))
        self.profile_combo.blockSignals(False)

    # ============================================================ réglages
    def on_param(self, store, key, value):
        d = self.s if store == "s" else self.eo
        if d.get(key) == value:
            return
        d[key] = value
        if key == "model":
            self.model_hint.setText(tr(E.MODELS[value]["hint"]))
        self.update_visibility()
        self.update_modified()
        self.persist_timer.start()
        if store == "s":
            self.sync_result_state(changed=True)
        else:
            if key == "fmt":
                self.populate_formats()
            self.refresh_after_display()
            self.schedule_estimate()

    def reset_param(self, store, key):
        val = copy.deepcopy(self.profile_values()[store][key])
        (self.s if store == "s" else self.eo)[key] = val
        self._load_controls()
        self.persist_timer.start()
        if store == "s":
            self.sync_result_state(changed=True)
        else:
            self.populate_formats()
            self.refresh_after_display()

    def _apply_profile_values(self):
        vals = copy.deepcopy(self.profile_values())
        self.state[self.kind]["s"] = vals["s"]
        self.state[self.kind]["eo"] = vals["eo"]
        self._load_controls()
        self.populate_formats()
        self.persist_timer.start()
        self.sync_result_state(changed=True)
        self.refresh_after_display()

    def restore_profile(self):
        self._apply_profile_values()

    def on_profile_chosen(self, idx):
        name = self.profile_combo.itemData(idx)
        if name == self.profile_name():
            return
        if self.any_modified():
            r = QMessageBox.question(self, APP_NAME, tr("Les réglages modifiés non enregistrés seront perdus.\n\nContinuer ?"))
            if r != QMessageBox.StandardButton.Yes:
                self.populate_profiles()
                return
        self.state[self.kind]["profile"] = name
        self._apply_profile_values()

    def save_profile(self):
        cur = self.profile_name()
        kind_txt = tr("GIF animés") if self.kind == "anim" else tr("images fixes")
        name, ok = QInputDialog.getText(self, tr("Enregistrer le profil"),
                                        tr("Nom du profil (réglages pour les {kind}) :", kind=kind_txt),
                                        text="" if cur == DEFAULT_PROFILE else cur)
        name = (name or "").strip()
        if not ok or not name:
            return
        if name == DEFAULT_PROFILE or name.lower() in (tr("Par défaut").lower(), "par défaut", "default"):
            QMessageBox.warning(self, APP_NAME, tr("Le profil par défaut ne peut pas être remplacé. Choisissez un autre nom."))
            return
        if name in self.profiles[self.kind] and name != cur:
            r = QMessageBox.question(self, APP_NAME, tr("Le profil « {name} » existe déjà. Le remplacer ?", name=name))
            if r != QMessageBox.StandardButton.Yes:
                return
        self.profiles[self.kind][name] = copy.deepcopy({"s": self.s, "eo": self.eo})
        self.state[self.kind]["profile"] = name
        self._persist()
        self.update_modified()
        self.set_status(tr("Profil « {name} » enregistré.", name=name))

    def delete_profile(self):
        cur = self.profile_name()
        if cur == DEFAULT_PROFILE:
            return
        r = QMessageBox.question(self, APP_NAME, tr("Supprimer le profil « {name} » ?\n\nCette action est définitive.",
                                                    name=cur))
        if r != QMessageBox.StandardButton.Yes:
            return
        del self.profiles[self.kind][cur]
        self.state[self.kind]["profile"] = DEFAULT_PROFILE
        self._apply_profile_values()
        self._persist()
        self.set_status(tr("Profil « {name} » supprimé.", name=cur))

    def on_key_auto(self, on):
        if on:
            self.b_pick.setChecked(False)
            self.on_param("s", "key_color", None)
            return
        col = self.key_btn.rgb
        it = self.cur
        if it is not None and it.media is not None:
            f = it.media.frames[min(self.viewer.frame, len(it.media.frames) - 1)]
            col = E.auto_key_color(np.ascontiguousarray(f[..., :3]))
        col = tuple(col or (255, 255, 255))
        self.key_btn.set_rgb(col)
        self.on_param("s", "key_color", col)

    def on_folder(self, t):
        self.save_folder = t.strip()
        self.qs.setValue("folder", self.save_folder)

    def set_sam_variant(self, key):
        if E.sam_variant == key:
            return
        E.sam_variant = key
        self.qs.setValue("sam_variant", key)
        # les analyses déjà faites dépendent du modèle : on les oublie
        for it in self.items:
            it.sam = {}
        self.clear_selection()
        self.embed_expected = float(self.qs.value("embed_time_" + E.effective_sam_variant(), 0) or 0)
        if self.viewer.tool == "object":
            self.start_object_tool()

    def set_gpu(self, on):
        self.gpu_on = bool(on)
        self.qs.setValue("gpu", "true" if on else "false")

    def choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr("Dossier d'enregistrement"), self.folder_edit.text() or "")
        if d:
            self.folder_edit.setText(os.path.normpath(d))

    def set_options_open(self, on):
        self.options_open = on
        self.opt_scroll.setVisible(on)
        self.opt_spacer.setVisible(not on)
        self.b_more.setText(tr("Moins d'options") if on else tr("Plus d'options"))
        if T.current:
            self.b_more.setIcon(T.icon("chevron_up" if on else "chevron_down", T.current.accent_text))
        self.qs.setValue("options_open", "true" if on else "false")
        if not on and self.viewer.tool == "pick":
            self.on_tool("pick", False)

    # ============================================================ paramètres
    # ================================================ images de l'animation
    def open_frames(self):
        it = self.cur
        if it is None or it.media is None or not it.media.animated:
            return
        from dialogs import FramesDialog
        d = FramesDialog(self, it)
        if d.exec():
            ex = d.excluded()
            if len(ex) >= len(it.prev_frames):
                QMessageBox.warning(self, APP_NAME, tr("Gardez au moins une image."))
                return
            it.excluded = ex
            it.speed = d.speed.value()
            self.update_frame_label()
            self.refresh_ui()
            self.schedule_estimate()
            n = len(it.prev_frames)
            self.set_status(tr("{k} / {n} images gardées, vitesse ×{v}.", k=n - len(ex), n=n, v=I.decimal(it.speed, 2)))

    # ================================================ taille estimée du GIF
    def schedule_estimate(self):
        if hasattr(self, "est_timer"):
            self.est_timer.start()

    def run_estimate(self):
        it = self.cur
        if it is None or it.media is None or not it.media.animated or it.after_np is None or self.eo["fmt"] != "gif":
            self.l_estimate.setText("")
            return
        keep = [i for i in range(len(it.after_np)) if i not in it.excluded] or list(range(len(it.after_np)))
        frames = [it.after_np[i] for i in keep]
        if self.eo.get("crop"):
            box = E.crop_box([f[..., 3] for f in frames])
            if box:
                frames = [f[box[1]:box[3], box[0]:box[2]] for f in frames]
        durs = [max(20, int(round(it.media.durations[i] / it.speed))) for i in keep]
        opts = dict(self.eo, matte=tuple(self.eo["matte_color"]) if self.eo.get("use_matte") else None)
        self.est_rid += 1
        rid, ratio = self.est_rid, (1.0 / it.prev_scale) ** 2
        self.l_estimate.setText(tr("calcul de la taille…"))

        def job():
            try:
                size = X.estimate_gif_size(frames, durs, opts, ratio)
            except Exception:
                size = -1
            self.est_ready.emit(rid, size)
        threading.Thread(target=job, daemon=True).start()

    def on_estimate(self, rid, size):
        if rid != self.est_rid:
            return
        it = self.cur
        if size < 0 or it is None:
            self.l_estimate.setText("")
            return
        try:
            orig = os.path.getsize(it.path)
        except OSError:
            orig = 0
        txt = "≈ " + I.human_size(size)
        if orig:
            txt += " · " + tr("origine {size}", size=I.human_size(orig))
        self.l_estimate.setText(txt)

    # ================================================ mises à jour
    def start_update_check(self):
        """Au démarrage : affiche une mise à jour déjà trouvée, et vérifie au plus une fois par 20 h."""
        import updater as U
        if not U.configured():
            return
        try:
            cached = json.loads(self.qs.value("update_cache", "") or "null")
        except Exception:
            cached = None
        if cached and U.is_newer(cached.get("version", "")):
            self._set_update_available(cached)
        last = float(self.qs.value("update_last", 0) or 0)
        if self.update_auto and time.time() - last > 20 * 3600:
            self.check_updates(manual=False)

    def set_update_auto(self, on):
        self.update_auto = bool(on)
        self.qs.setValue("update_auto", "true" if on else "false")

    def check_updates(self, manual=False):
        import updater as U
        if not U.configured() or self.update_state == "checking":
            return
        self.update_state = "checking"
        self._settings_update_status()

        def job():
            try:
                info, err = U.check(), ""
            except Exception as e:
                info, err = None, str(e)
            self.upd_ready.emit(info, err, manual)
        threading.Thread(target=job, daemon=True).start()

    def update_status_text(self):
        import updater as U
        st = self.update_state
        if st == "checking":
            return tr("Recherche en cours…")
        if st == "available" and self.update_info:
            return tr("Version {v} disponible.", v=self.update_info["version"])
        if st == "uptodate":
            return tr("Vous avez la dernière version.")
        if st == "error":
            return tr("Impossible de joindre le serveur des mises à jour (connexion internet ?).")
        last = float(self.qs.value("update_last", 0) or 0)
        return tr("Dernière recherche : {d}", d=time.strftime("%d/%m/%Y %H:%M", time.localtime(last))) if last else ""

    def _settings_update_status(self):
        d = getattr(self, "settings_dlg", None)
        if d is not None:
            d.set_update_status(self.update_status_text())

    def _set_update_available(self, info):
        import updater as U
        self.update_info = info
        self.update_state = "available"
        skipped = self.qs.value("update_skip", "") == info["version"]
        self.b_update.setText("  " + tr("Version {v} disponible", v=info["version"]))
        self.b_update.setToolTip(tr("Une nouvelle version de BackgroundRemover est disponible. Cliquez pour l'installer."))
        self.b_update.setVisible(not skipped and U.is_newer(info["version"]))

    def on_update_checked(self, info, err, manual):
        import updater as U
        if err:
            self.update_state = "error"
            self._settings_update_status()
            if manual:
                QMessageBox.warning(self, APP_NAME, tr("Impossible de rechercher les mises à jour :\n{err}", err=err))
            return
        self.qs.setValue("update_last", time.time())
        if info and info.get("version") and U.is_newer(info["version"]):
            self.qs.setValue("update_cache", json.dumps(info))
            self._set_update_available(info)
            self._settings_update_status()
            if manual:
                self.qs.setValue("update_skip", "")
                self.b_update.show()
                self.show_update_dialog()
        else:
            self.update_state = "uptodate"
            self.update_info = None
            self.qs.setValue("update_cache", "")
            self.b_update.hide()
            self._settings_update_status()

    def show_update_dialog(self):
        import updater as U
        info = self.update_info
        if not info:
            return
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(tr("Une nouvelle version de BackgroundRemover est disponible : {new}\n(version installée : {cur})",
                       new=info["version"], cur=U.__version__))
        notes = info.get("notes") or ""
        if notes:
            box.setInformativeText(tr("Nouveautés :") + "\n" + (notes[:700] + ("…" if len(notes) > 700 else "")))
        if info.get("asset_url"):
            b_inst = box.addButton(tr("Installer maintenant"), QMessageBox.ButtonRole.AcceptRole)
        else:
            b_inst = box.addButton(tr("Ouvrir la page de téléchargement"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("Plus tard"), QMessageBox.ButtonRole.RejectRole)
        b_skip = box.addButton(tr("Ignorer cette version"), QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(b_inst)
        T.apply_titlebar(box, T.current)
        box.exec()
        clicked = box.clickedButton()
        if clicked is b_skip:
            self.qs.setValue("update_skip", info["version"])
            self.b_update.hide()
        elif clicked is b_inst:
            if info.get("asset_url"):
                self.install_update()
            else:
                from PySide6.QtGui import QDesktopServices
                from PySide6.QtCore import QUrl
                QDesktopServices.openUrl(QUrl(info.get("page") or U.releases_page()))

    def install_update(self):
        import updater as U
        from PySide6.QtWidgets import QProgressDialog
        info = self.update_info
        self.upd_cancel = False
        dlg = QProgressDialog(tr("Téléchargement de la version {v}…", v=info["version"]), tr("Annuler"), 0, 1000, self)
        dlg.setWindowTitle(APP_NAME)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.canceled.connect(lambda: setattr(self, "upd_cancel", True))
        self.upd_dlg = dlg
        dlg.show()

        def job():
            try:
                path = U.download(info, lambda d, t: self.upd_progress.emit(d, t), lambda: self.upd_cancel)
                self.upd_downloaded.emit(path, "")
            except InterruptedError:
                self.upd_downloaded.emit("", "")
            except Exception as e:
                self.upd_downloaded.emit("", str(e))
        threading.Thread(target=job, daemon=True).start()

    def on_update_progress(self, d, t):
        dlg = getattr(self, "upd_dlg", None)
        if dlg is not None and t:
            dlg.setValue(int(d / t * 1000))
            dlg.setLabelText(tr("Téléchargement de la mise à jour… {d} / {t} Mo", d=d // 2 ** 20, t=t // 2 ** 20))

    def on_update_downloaded(self, path, err):
        import updater as U
        dlg = getattr(self, "upd_dlg", None)
        if dlg is not None:
            dlg.close()
            self.upd_dlg = None
        if err:
            QMessageBox.warning(self, APP_NAME, tr("Le téléchargement de la mise à jour a échoué :\n{err}", err=err))
            return
        if not path:
            return
        r = QMessageBox.question(self, APP_NAME, tr("La mise à jour est prête. BackgroundRemover va se fermer pendant "
                                                    "l'installation (environ une minute), puis se rouvrir.\n\n"
                                                    "Installer maintenant ?"))
        if r != QMessageBox.StandardButton.Yes:
            return
        try:
            U.launch_installer(path)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, tr("Impossible de lancer l'installation :\n{err}", err=e))
            return
        self._persist()
        self.qs.sync()
        os._exit(0)

    def open_settings(self):
        from dialogs import SettingsDialog
        self.settings_dlg = SettingsDialog(self)
        self.settings_dlg.exec()
        self.settings_dlg = None

    def apply_titlebar_to(self, w):
        T.apply_titlebar(w, T.current)

    def set_language(self, mode):
        if mode not in ("system", "en", "fr"):
            return
        self.lang_mode = mode
        self.qs.setValue("language", mode)
        old = I.LANG
        I.set_lang(mode)
        if I.LANG != old:
            self.retranslate()

    def retranslate(self):
        """Reconstruit l'interface dans la nouvelle langue en conservant fichiers, résultats et réglages."""
        cur = self.cur
        frame = self.viewer.frame
        v = self.viewer
        self._view_state = dict(mode=v.mode, bg=v.bg, bg_color=v.bg_color, split=v.split, brush_px=v.brush_px)
        self.play_timer.stop()
        self.live_timer.stop()
        self._icons = []
        self.cur = None
        self._build()
        self._load_controls()
        self.view_seg.set_index(0 if self.viewer.mode == "side" else 1)
        self.strip.blockSignals(True)
        for it in self.items:
            li = QListWidgetItem(QIcon(self.badge(it.thumb) if it.after is not None else it.thumb), "")
            li.setToolTip(it.path)
            li.setSizeHint(QSize(72, 72))
            it.list_item = li
            self.strip.addItem(li)
        self.strip.blockSignals(False)
        self.apply_theme()
        if cur is not None and cur in self.items:
            self.strip.setCurrentRow(self.items.index(cur))
            if self.cur is not cur:
                self.select_row(self.items.index(cur))
            if cur.media and cur.media.animated:
                self.frame_slider.setValue(min(frame, len(cur.media.frames) - 1))
            if cur.converting and not cur.quiet:
                self.viewer.busy = (tr("Préparation…"), -1)
            self.sync_result_state()
        self.refresh_ui()

    def set_theme(self, mode):
        if mode not in ("system", "light", "dark"):
            return
        self.theme_mode = mode
        self.qs.setValue("theme", mode)
        self.apply_theme()

    def apply_theme(self):
        dark = T.system_is_dark() if self.theme_mode == "system" else self.theme_mode == "dark"
        T.current = T.Theme(dark, self.accent)
        app = QApplication.instance()
        app.setPalette(T.palette(T.current))
        app.setStyleSheet(T.stylesheet(T.current))
        self.refresh_icons()
        T.apply_titlebar(self, T.current)
        if self.settings_dlg is not None:
            T.apply_titlebar(self.settings_dlg, T.current)
            self.settings_dlg.refresh_icons()
        self.viewer.update()

    def refresh_icons(self):
        t = T.current
        for w, name, role in self._icons:
            w.setIcon(T.icon(name, getattr(t, role)))
        self.b_play.setIcon(T.icon("pause" if self.playing else "play", t.text))
        self.b_more.setIcon(T.icon("chevron_up" if self.options_open else "chevron_down", t.accent_text))
        self.view_seg.refresh_icons()

    def showEvent(self, ev):
        super().showEvent(ev)
        T.apply_titlebar(self, T.current)

    # ============================================================ fichiers
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        self.add_files([u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()])

    def browse(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, tr("Ajouter des images ou des GIF"), self.qs.value("last_dir", ""),
            tr("Images et GIF") + " (" + " ".join("*" + e for e in E.IMAGE_EXTS) + ")")
        if files:
            self.qs.setValue("last_dir", os.path.dirname(files[0]))
            self.add_files(files)

    def add_files(self, paths):
        files = collect_files(paths)
        known = {it.path for it in self.items}
        first, bad = None, []
        for f in files:
            if f in known:
                continue
            try:
                with Image.open(f) as im:
                    anim = getattr(im, "n_frames", 1) > 1
                    im.seek(0)
                    th = im.convert("RGBA")
                    th.thumbnail((120, 120))
            except Exception:
                bad.append(os.path.basename(f))
                continue
            it = Item(f)
            it.animated_hint = anim
            it.thumb = QPixmap.fromImage(to_qimage(np.array(th)))
            li = QListWidgetItem(QIcon(it.thumb), "")
            li.setToolTip(f)
            li.setSizeHint(QSize(72, 72))
            it.list_item = li
            self.items.append(it)
            self.strip.addItem(li)
            if first is None:
                first = len(self.items) - 1
        if bad:
            QMessageBox.warning(self, APP_NAME, tr("Impossible d'ouvrir :") + "\n" + "\n".join(bad[:15]))
        if first is not None:
            self.strip.setCurrentRow(first)
        elif paths and not files:
            self.set_status(tr("Aucune image reconnue dans ce qui a été déposé."))
        self.refresh_ui()

    def strip_menu(self, pos):
        li = self.strip.itemAt(pos)
        if not li:
            return
        m = QMenu(self)
        a = m.addAction(tr("Retirer de la liste"))
        if m.exec(self.strip.mapToGlobal(pos)) == a:
            self.strip.setCurrentItem(li)
            self.remove_current()

    def remove_current(self):
        if self.cur is None:
            return
        row = self.items.index(self.cur)
        self.cur.gen += 1
        self.cur.removed = True
        self.cur.refining = None
        self.viewer.refine_info = None
        del self.items[row]
        self.cur = None
        self.strip.blockSignals(True)
        self.strip.takeItem(row)
        self.strip.blockSignals(False)
        if self.items:
            r = min(row, len(self.items) - 1)
            self.strip.setCurrentRow(r)
            self.select_row(r)
        else:
            self.play_timer.stop()
            self.viewer.set_media(None)
            self.viewer.busy = None
            self.viewer.notice = ""
        self.refresh_ui()

    def select_row(self, row):
        if row < 0 or row >= len(self.items):
            return
        it = self.items[row]
        try:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            it.load()
            it.ensure_qimages()
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, tr("Impossible d'ouvrir {name} :\n{err}", name=it.name, err=e))
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.cur = it
        self.clear_obj_overlay()
        self.update_track_info()
        self.tracker.prewarm_item = None
        self.viewer.refine_info = None
        self.set_kind(it.kind)
        self.viewer.set_media(it.before_q)
        self.viewer.max_fit = max(2.0, 1.0 / it.prev_scale)
        self.refresh_after_display(force=False)
        n = len(it.prev_frames)
        self.frame_slider.blockSignals(True)
        self.frame_slider.setRange(0, n - 1)
        self.frame_slider.setValue(0)
        self.frame_slider.blockSignals(False)
        self.playing = n > 1
        self.play_timer.stop()
        if n > 1:
            self.play_timer.start(it.media.durations[0])
        self.populate_formats()
        self.schedule_estimate()
        if self.viewer.tool == "object":
            if it.media.animated and self.playing:
                self.toggle_play()
            self.request_embed()
        self.sync_result_state()
        self.refresh_ui()

    # ============================================ affichage du résultat
    def display_opts(self, it):
        """Options de simulation GIF si le résultat sera enregistré en GIF, sinon None."""
        if it is None or it.media is None or not it.media.animated:
            return None
        eo = self.state["anim"]["eo"]
        if eo["fmt"] != "gif":
            return None
        return {"matte": tuple(eo["matte_color"]) if eo["use_matte"] else None, "alpha_cut": int(eo["alpha_cut"])}

    def _to_display(self, arr, opts):
        return to_qimage(X.gif_simulate(arr, opts) if opts else arr)

    def refresh_after_display(self, force=False):
        it = self.cur
        if it is None:
            return
        opts = self.display_opts(it)
        key = json.dumps(opts, sort_keys=True)
        if it.after_np is not None and (force or key != it.display_key or it.after is None):
            it.after = [self._to_display(a, opts) for a in it.after_np]
            it.display_key = key
        self.viewer.after_label = tr("Après · rendu GIF") if opts else None
        self.viewer.set_after(it.after)

    # ========================================================== conversion
    def settings_hash(self, it):
        return json.dumps(self.state[it.kind]["s"], sort_keys=True) + f"|{it.brush_ver}"

    def can_live(self, it):
        s = self.state[it.kind]["s"]
        if it.prev_frames is None:
            return False
        if s["mode"] == "color" or s["model"] in it.raws:
            return True
        # modèle lent en cours en arrière-plan : on retouche l'aperçu rapide en direct
        return it.refining == s["model"] and E.MODELS[s["model"]].get("preview") in it.raws

    def ensure_model(self):
        k = self.s["model"]
        need = E.MODELS[k].get("ram_gb")
        if need and k not in self.ram_ok and total_ram_gb() < need:
            r = QMessageBox.question(
                self, APP_NAME,
                tr("Le modèle « {label} » demande beaucoup de mémoire (environ {need} Go conseillés) et cet ordinateur a {ram} Go "
                   "de RAM.\n\nSans carte graphique compatible, l'analyse risque d'échouer ou de ralentir l'ordinateur.\n\n"
                   "L'utiliser quand même ?", label=tr(E.MODELS[k]["label"]), need=need, ram=f"{total_ram_gb():.0f}"))
            if r != QMessageBox.StandardButton.Yes:
                return False
            self.ram_ok.add(k)
        if E.model_available(k):
            return True
        info = E.MODELS[k]
        r = QMessageBox.question(self, APP_NAME, tr("Le modèle « {label} » doit être téléchargé une seule fois (environ "
                                                    "{mb} Mo).\n\nLe télécharger maintenant ?",
                                                    label=tr(info["label"]), mb=info["mb"]))
        if r != QMessageBox.StandardButton.Yes:
            return False
        self.worker.submit(("download", k))
        return True

    def on_convert_clicked(self):
        it = self.cur
        if it is None:
            self.browse()
            return
        if it.converting and not it.quiet:
            self.cancel_job()
            return
        if self.s["mode"] == "ai" and self.s["model"] not in it.raws and not self.ensure_model():
            return
        self.start_convert(it, quiet=False)

    def start_convert(self, it, quiet):
        it.gen += 1
        it.gen_hash = self.settings_hash(it)
        it.converting = True
        it.jobs += 1
        it.quiet = quiet
        if not quiet and it is self.cur:
            self.viewer.busy = (tr("Préparation…"), -1)
        self.worker.submit(("convert", it, self.full_s(it.kind), it.gen, it.preview_brushes(), quiet))
        self.refresh_ui()

    def on_progress(self, item, text, frac):
        if item is None:
            self.set_status(text, frac)
            c = self.cur
            if c is not None and c.converting and not c.quiet and \
                    text.startswith(tr("Téléchargement du modèle… {d} / {t} Mo").split("…")[0]):
                self.viewer.busy = (text, frac)
                self.viewer.update()
            return
        if item is self.cur and item.converting and not item.quiet:
            self.viewer.busy = (text, frac)
            self.viewer.update()
            self.b_convert.setText(tr("Annuler  ({p} %)", p=int(frac * 100)) if frac >= 0 else tr("Annuler"))

    def on_result(self, item, gen, outs):
        if gen != item.gen:
            return
        first = item.after_np is None
        item.after_np = outs
        item.after_hash = item.gen_hash
        item.stale = False
        item.after = None
        if item.list_item is not None:
            item.list_item.setIcon(QIcon(self.badge(item.thumb)))
        if item is self.cur:
            self.viewer.busy = None
            self.refresh_after_display(force=True)
            if first and not item.quiet:
                self.set_status("")
            st = getattr(item, "ai_stats", None)
            if item.refining and not item.quiet:
                self.set_status(tr("Aperçu rapide affiché : vous pouvez déjà travailler. La qualité supérieure le "
                                   "remplacera automatiquement."))
            elif st and not item.quiet and st[0] > 1:
                msg = tr("{n} images analysées en {t} s ({dev}).", n=st[0], t=I.decimal(st[1]), dev=st[2])
                if self.gpu_detected and not self.gpu_on:
                    msg += " " + tr("Astuce : activez la carte graphique (Paramètres > Performance) pour aller plus vite.")
                self.set_status(msg)
            item.ai_stats = None
        self.sync_result_state()
        self.refresh_ui()
        if item is self.cur:
            self.schedule_estimate()

    def on_job_done(self, kind, item):
        if kind == "convert" and item is not None:
            item.jobs = max(0, item.jobs - 1)
            if item.jobs == 0:
                item.converting = False
            if item is self.cur:
                self.viewer.busy = None
                self.viewer.update()
            self.refresh_ui()
        elif kind == "export":
            self.pbar.setVisible(False)
            self.b_cancel.setVisible(False)
            self.refresh_ui()

    def cancel_job(self):
        self.worker.cancel = True
        if self.cur:
            self.cur.gen += 1
            self.cur.converting = False
            self.cur.refining = None
            self.viewer.refine_info = None
        self.viewer.busy = None
        self.viewer.update()
        self.set_status(tr("Annulé."))
        self.refresh_ui()

    # ------------------------------------------------ qualité supérieure en arrière-plan
    def on_refine_progress(self, item, text, frac):
        if item is not self.cur or item.refining is None:
            return
        head = tr("Analyse…")
        if text.startswith(head):
            text = text[len(head):].strip()
        self.viewer.refine_info = (tr("Qualité supérieure en cours") + " · " + text,
                                   frac if frac >= 0 else -1)
        self.viewer.update()

    def on_refine_done(self, item, k, per):
        self.qs.setValue("ai_time", json.dumps(self.worker.ai_time))
        if item is self.cur:
            self.viewer.refine_info = None
            self.viewer.update()
        if not k:
            item.refining = None
            if item is self.cur:
                self.set_status(tr("L'analyse en qualité supérieure a échoué : l'aperçu rapide est conservé."))
            return
        item.refining = None
        s = self.state[item.kind]["s"]
        if s["mode"] == "ai" and s["model"] == k and not item.removed:
            self.start_convert(item, quiet=True)
            if item is self.cur:
                self.set_status(tr("Qualité supérieure appliquée."))
        if self.pending_save is not None:
            all_items = self.pending_save
            if not any(i.refining for i in self.items):
                self.pending_save = None
                self.save(all_items)      # passe après la mise à jour (même file de calcul)

    def on_download_done(self, model, ok, err):
        self.set_status(tr("Modèle installé.") if ok else "")
        if not ok:
            if self.cur:
                self.cur.gen += 1
                self.cur.converting = False
            self.viewer.busy = None
            QMessageBox.warning(self, APP_NAME, tr("Le téléchargement du modèle a échoué :\n{err}\n\nVérifiez la "
                                                   "connexion internet (accès à github.com).", err=err))
            self.refresh_ui()

    def on_failed(self, msg):
        self.viewer.busy = None
        self.viewer.update()
        self.set_status("")
        box = QMessageBox(QMessageBox.Icon.Warning, APP_NAME, msg.split("\n\n")[0], parent=self)
        if "\n\n" in msg:
            box.setDetailedText(msg)
        box.exec()

    def badge(self, pm):
        out = QPixmap(pm)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = 13
        x, y = out.width() - 2 * r - 3, out.height() - 2 * r - 3
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.current.success if not T.current.dark else QColor("#3FA13A"))
        p.drawEllipse(x, y, 2 * r, 2 * r)
        T.draw_icon(p, "check", QRectF(x + 3, y + 3, 2 * r - 6, 2 * r - 6), QColor(255, 255, 255))
        p.end()
        return out

    def sync_result_state(self, changed=False):
        """Le résultat affiché correspond-il encore aux réglages ? Mise à jour en direct si possible."""
        it = self.cur
        if it is None or it.after_np is None:
            self.viewer.notice = ""
            self.refresh_ui()
            return
        h = self.settings_hash(it)
        if h == it.after_hash and not (it.converting and changed):
            it.stale = False
            self.viewer.notice = ""
        elif self.can_live(it):
            it.stale = False
            self.viewer.notice = ""
            it.gen += 1
            it.gen_hash = h
            self.live_timer.start()
            if len(it.prev_frames) > 1:
                self.full_timer.start()
        else:
            it.stale = True
            self.viewer.notice = tr("Réglages modifiés : cliquez sur Convertir pour les appliquer")
        self.viewer.update()
        self.refresh_ui()

    def _preview_raw(self, it, i):
        s = self.s
        if s["mode"] == "ai":
            k = s["model"] if s["model"] in it.prev_raws else E.MODELS[s["model"]].get("preview", s["model"])
            return E.temporal_smooth(it.prev_raws[k], i, s["temporal"])
        n = len(it.prev_frames)
        if s["temporal"] > 0 and n >= 3:
            rr = [None] * n
            for j in ((i - 1) % n, i, (i + 1) % n):
                rr[j] = E.color_mask(np.ascontiguousarray(it.prev_frames[j][..., :3]), s)
            return E.temporal_smooth(rr, i, s["temporal"])
        return E.color_mask(np.ascontiguousarray(it.prev_frames[i][..., :3]), s)

    def live_frame(self):
        """Recalcule tout de suite l'image affichée (les autres images d'un GIF suivent en arrière-plan)."""
        it = self.cur
        if it is None or it.after_np is None or not self.can_live(it):
            return
        i = min(self.viewer.frame, len(it.prev_frames) - 1)
        try:
            out = E.process(it.prev_frames[i], self._preview_raw(it, i), self.s, it.prev_scale, it.brush_for(i, True))
        except Exception as e:
            self.set_status(tr("Erreur d'aperçu : {err}", err=e))
            return
        it.after_np = list(it.after_np)
        it.after_np[i] = out
        if it.after is None:
            self.refresh_after_display(force=True)
        else:
            it.after = list(it.after)
            it.after[i] = self._to_display(out, self.display_opts(it))
            self.viewer.set_after(it.after)
        if len(it.prev_frames) == 1:
            it.after_hash = it.gen_hash

    def reprocess_full(self):
        it = self.cur
        if it is None or it.after_np is None or not self.can_live(it):
            return
        if it.after_hash == self.settings_hash(it):
            return
        self.start_convert(it, quiet=True)

    # ============================================================ affichage
    def set_view_mode(self, i):
        self.viewer.mode = "side" if i == 0 else "split"
        self.qs.setValue("view", self.viewer.mode)
        self.viewer.update()

    def set_bg(self, key):
        if key == "color":
            c = QColorDialog.getColor(self.viewer.bg_color, self, tr("Couleur du fond d'aperçu"))
            if c.isValid():
                self.viewer.bg_color = c
        self.viewer.bg = key
        self.viewer.update()

    def refresh_ui(self):
        it = self.cur
        has = it is not None
        if has and it.media:
            m = it.media
            fm = QFontMetrics(self.l_name.font())
            self.l_name.setText(fm.elidedText(it.name, Qt.TextElideMode.ElideMiddle, 270))
            self.l_name.setToolTip(it.path)
            ext = os.path.splitext(it.path)[1][1:].upper()
            try:
                size = I.human_size(os.path.getsize(it.path))
            except OSError:
                size = ""
            if m.animated:
                dur = sum(m.durations) / 1000
                info = tr("{ext} animé · {n} images · {dur} s", ext=ext, n=len(m.frames), dur=I.decimal(dur)) + \
                       f"\n{m.w} × {m.h} px · {size}"
                if it.excluded or it.speed != 1.0:
                    kept = [i for i in range(len(m.frames)) if i not in it.excluded]
                    d2 = sum(max(20, round(m.durations[i] / it.speed)) for i in kept) / 1000
                    info += "\n" + tr("Enregistré : {k} images · {d} s", k=len(kept), d=I.decimal(d2))
            else:
                info = f"{ext} · {m.w} × {m.h} px · {size}"
            if len(self.items) > 1:
                info += "\n" + tr("Fichier {i} sur {n}", i=self.items.index(it) + 1, n=len(self.items))
            self.l_info.setText(info)
        else:
            self.l_name.setText(tr("Aucun fichier"))
            self.l_info.setText(tr("Glissez une image ou un GIF dans la zone d'aperçu, ou utilisez « Ajouter des fichiers »."))
        self.b_remove.setVisible(has)
        self.b_frames.setVisible(bool(has and it.media and it.media.animated))
        fresh = has and it.after_np is not None and not it.stale and not it.converting
        busy = has and it.converting and not it.quiet
        self.b_convert.setEnabled(has)
        if busy:
            if not self.b_convert.text().startswith(tr("Annuler")):
                self.b_convert.setText(tr("Annuler"))
        elif has and it.stale:
            self.b_convert.setText(tr("Convertir avec les nouveaux réglages"))
        else:
            self.b_convert.setText(tr("Convertir"))
        want = "convert" if not fresh else "convert2"
        if self.b_convert.objectName() != want:
            self.b_convert.setObjectName(want)
            self.b_convert.setStyleSheet(
                "" if want == "convert" else
                "QPushButton#convert2 { font-size: 12.5pt; font-weight: 600; border-radius: 6px; padding: 10px;"
                " min-height: 26px; }")
            self.b_convert.style().unpolish(self.b_convert)
            self.b_convert.style().polish(self.b_convert)
        self.save_box.setVisible(has and it.after_np is not None)
        self.b_save_all.setVisible(len(self.items) > 1)
        self.b_save_all.setText(tr("Tout enregistrer ({n} fichiers)", n=len(self.items)))
        anim = has and it.media is not None and it.media.animated
        self.anim_box.setVisible(anim)
        self.anim_spacer.setVisible(not anim)
        self.view_seg.setVisible(has and it.after_np is not None)
        self.bottom.setVisible(has)
        self.strip.setVisible(len(self.items) > 1)
        if T.current:
            self.b_play.setIcon(T.icon("pause" if self.playing else "play", T.current.text))
        self.update_frame_label()
        can_brush = has and it.after_np is not None
        for b in (self.b_keep, self.b_erase, self.b_obj, *self.quick.values()):
            b.setEnabled(can_brush)
        if not can_brush and self.viewer.tool in ("keep", "erase", "object"):
            self.on_tool(self.viewer.tool, False)
        self.tools_box.setVisible(has and it.after_np is not None)
        self.scope_seg.setVisible(anim)
        self.obj_hint.setText(
            tr("Survolez un élément : il s'illumine en rouge, clic = l'effacer. Maj + clic = le remettre (vert).")
            + (tr(" GIF : choisissez en bas « Cette image » ou « Toutes » ; flèches gauche / droite pour changer d'image.")
               if anim else "") if can_brush else tr("Disponible après la conversion."))
        self.brush_hint.setText(
            tr("Pinceau : peignez sur la vue « Après ». Maj + molette : taille. Échap : désélectionner.")
            + (tr(" GIF : choisissez en bas « Cette image » ou « Toutes » ; flèches gauche / droite pour changer d'image.") if anim else "")
            if can_brush else tr("Disponible après la conversion."))

    def populate_formats(self):
        opts = FMTS[self.kind]
        labels = [tr(l) for _, l in opts]
        if [self.fmt.itemText(i) for i in range(self.fmt.count())] != labels:
            self.fmt.blockSignals(True)
            self.fmt.clear()
            for (k, _), l in zip(opts, labels):
                self.fmt.addItem(l, k)
            self.fmt.blockSignals(False)
        self.fmt.blockSignals(True)
        self.fmt.setCurrentIndex(max(0, self.fmt.findData(self.eo["fmt"])))
        self.fmt.blockSignals(False)

    def on_format(self):
        self.on_param("eo", "fmt", self.fmt.currentData())

    def set_status(self, text, frac=None):
        self.l_status.setText(text)
        self.l_status.setVisible(bool(text))
        self.pbar.setVisible(frac is not None and frac >= 0)
        if frac is not None and frac >= 0:
            self.pbar.setValue(int(frac * 1000))
        self.b_cancel.setVisible(frac is not None)
        self.b_open.setVisible(False)
        self.status_box.setVisible(bool(text))

    # ============================================================ lecture
    def update_frame_label(self):
        it = self.cur
        if it and it.media and it.media.animated:
            txt = f"{self.viewer.frame + 1} / {len(it.media.frames)}"
            if it.has_edits(self.viewer.frame):
                txt += "  ✎"
            if self.viewer.frame in it.excluded:
                txt += "  " + tr("(retirée)")
            self.frame_label.setText(txt)
            n_ed = len(it.fbrush)
            self.frame_label.setToolTip(tr("✎ = image retouchée. {n} image(s) retouchée(s) individuellement.", n=n_ed)
                                        if n_ed else "")

    def step_frame(self, d):
        it = self.cur
        if not it or not it.media or not it.media.animated:
            return
        if self.playing:
            self.toggle_play()
        n = len(it.media.frames)
        self.frame_slider.setValue((self.viewer.frame + d) % n)

    def set_frame(self, i):
        self.viewer.set_frame(i)
        self.update_frame_label()
        if self.viewer.tool == "object":
            self.clear_selection()
            self.clear_obj_overlay()
            self.request_embed()
        it = self.cur
        if it and it.after_np is not None and not it.stale and it.after_hash != self.settings_hash(it) \
                and self.can_live(it):
            self.live_timer.start()

    def toggle_play(self):
        it = self.cur
        if not it or not it.media or not it.media.animated:
            return
        self.playing = not self.playing
        if self.playing:
            self.resume_play()
        else:
            self.play_timer.stop()
        self.b_play.setIcon(T.icon("pause" if self.playing else "play", T.current.text))

    def resume_play(self):
        it = self.cur
        if self.playing and it and it.media and it.media.animated:
            self.play_timer.start(it.media.durations[self.viewer.frame])

    def next_frame(self):
        it = self.cur
        if not self.playing or not it or not it.media or not it.media.animated:
            return
        n = len(it.media.frames)
        nxt = (self.viewer.frame + 1) % n
        for _ in range(n):
            if nxt not in it.excluded:
                break
            nxt = (nxt + 1) % n
        self.frame_slider.setValue(nxt)
        self.play_timer.start(max(20, int(it.media.durations[self.viewer.frame] / it.speed)))

    # ============================================================ pinceau
    def tool_buttons(self):
        return {"keep": self.b_keep, "erase": self.b_erase, "object": self.b_obj, "pick": self.b_pick}

    def sync_tool_buttons(self):
        for group in (self.tool_buttons(), self.quick):
            for k, b in group.items():
                b.blockSignals(True)
                b.setChecked(self.viewer.tool == k)
                b.blockSignals(False)

    def on_tool(self, name, on):
        if on:
            self.viewer.tool = name
            self.clear_obj_overlay()
            self.sync_tool_buttons()
            if name == "object":
                self.start_object_tool()
        elif self.viewer.tool == name:
            self.viewer.tool = None
            self.clear_obj_overlay()
            self.sync_tool_buttons()
            if name == "object":
                self.stop_embed_progress()
                self.clear_selection()
        self.maybe_prewarm()
        self.viewer.update()

    def on_escape(self):
        """Échap : quitte le mode édition d'un réglage et désélectionne l'outil actif."""
        fw = QApplication.focusWidget()
        if fw is not None and fw is not self:
            fw.clearFocus()
        if self.sel_points or self.sel_box is not None:
            self.clear_selection()
            self.clear_obj_overlay()
            self.set_status("")
            return
        if self.viewer.tool:
            self.on_tool(self.viewer.tool, False)

    def on_shift(self, pressed):
        """Maj enfoncée : la surbrillance passe au vert (remettre) ; relâchée : rouge (effacer)."""
        if self.viewer.tool == "object":
            self.hover_mode = "restore" if pressed else "erase"
            self._render_overlay()

    # ------------------------------------------------ sélection d'objets
    def start_object_tool(self):
        it = self.cur
        if it is None or it.after_np is None:
            self.on_tool("object", False)
            return
        if not E.sam_available():
            r = QMessageBox.question(self, APP_NAME, tr(
                "La sélection d'objets utilise un modèle à télécharger une seule fois (environ {mb} Mo).\n\n"
                "Le télécharger maintenant ?", mb=E.sam_mb()))
            if r != QMessageBox.StandardButton.Yes:
                self.on_tool("object", False)
                return
            self.worker.submit(("download_sam",))
        if it.media.animated and self.playing:
            self.toggle_play()
        self.request_embed()

    def request_embed(self):
        it = self.cur
        if it is None or self.viewer.tool != "object":
            return
        f = min(self.viewer.frame, len(it.prev_frames) - 1)
        if f in it.sam:
            return
        self.viewer.notice = tr("Analyse des objets de l'image…")
        self.viewer.notice_progress = -1
        self.embed_timer.start()
        self.update_embed_progress()
        r = self.embed_running
        if not (r and r[0] is it and r[1] == f):
            self.worker.submit(("embed", it, f, self.gpu_on))

    def on_embed_started(self, item, frame):
        self.embed_running = (item, frame, time.time())
        self.update_embed_progress()

    def update_embed_progress(self):
        """Barre de l'analyse en cours de l'image affichée (estimation, plafonnée à 95 % avant la fin)."""
        it = self.cur
        if it is None or self.viewer.tool != "object" or self.viewer.notice_progress is None:
            self.embed_timer.stop()
            return
        f = min(self.viewer.frame, len(it.prev_frames) - 1)
        r = self.embed_running
        anim = it.media is not None and it.media.animated
        where = (" " + tr("— image {i} / {n}", i=f + 1, n=len(it.prev_frames))) if anim else ""
        if r and r[0] is it and r[1] == f and self.embed_expected > 0:
            frac = min(0.95, (time.time() - r[2]) / self.embed_expected)
            left = max(0, self.embed_expected - (time.time() - r[2]))
            self.viewer.notice_progress = frac
            self.viewer.notice = tr("Analyse des objets de l'image… {p} %", p=int(frac * 100)) + where + \
                (" · " + tr("encore ~{sec} s", sec=int(round(left))) if left >= 1 else "")
        elif r and r[0] is it and r[1] == f:
            self.viewer.notice_progress = -1
            self.viewer.notice = tr("Analyse des objets de l'image… (première fois : durée inconnue)") + where
        elif r and r[0] is it and self.embed_expected > 0:
            # une autre image (préparée à l'avance) est en cours : on attend sa fin, puis celle-ci
            el = time.time() - r[2]
            frac = min(0.95, el / (2 * self.embed_expected))
            left = max(0, 2 * self.embed_expected - el)
            self.viewer.notice_progress = frac
            self.viewer.notice = tr("Analyse des objets : image {k} en cours, puis image {i}… {p} %",
                                    k=r[1] + 1, i=f + 1, p=int(frac * 100)) + \
                (" · " + tr("encore ~{sec} s", sec=int(round(left))) if left >= 1 else "")
        else:
            self.viewer.notice_progress = -1
            self.viewer.notice = tr("Analyse des objets de l'image… en attente") + where
        self.viewer.update()

    def on_embed_ready(self, item, frame):
        e = item.sam.get(frame)
        r = self.embed_running
        if r and r[0] is item and r[1] == frame:
            self.embed_running = None
            if e and e.get("time"):
                d = e["time"]
                self.embed_expected = d if self.embed_expected <= 0 else 0.6 * self.embed_expected + 0.4 * d
                self.qs.setValue("embed_time_" + E.effective_sam_variant(), self.embed_expected)
        cur_f = min(self.viewer.frame, len(item.prev_frames) - 1) if item.prev_frames else -1
        if item is self.cur and frame == cur_f and self.viewer.notice_progress is not None:
            self.viewer.notice_progress = None
            self.embed_timer.stop()
        if item is self.cur and self.viewer.tool == "object" and item.media is not None and item.media.animated:
            nxt = (frame + 1) % len(item.prev_frames)
            if nxt not in item.sam and abs(frame - self.viewer.frame) <= 1 and self.edit_scope != "track":
                self.worker.submit(("embed", item, nxt, self.gpu_on))
        if item is self.cur:
            self.maybe_prewarm()
        if item is self.cur and self.viewer.tool == "object" and frame == self.viewer.frame:
            anim = item.media is not None and item.media.animated
            if anim and self.edit_scope == "track":
                self._flash_notice(tr("Suivre : cliquez un élément pour l'effacer sur toute l'animation "
                                      "(Maj + clic pour le remettre). Vous pouvez en enchaîner plusieurs."), 6000)
            else:
                self._flash_notice(tr("Survolez un élément : clic pour l'effacer, Maj + clic pour le remettre"))

    def on_sam_download_done(self, ok, err):
        self.set_status(tr("Modèle de sélection d'objets installé.") if ok else "")
        if not ok:
            self.on_tool("object", False)
            self.viewer.notice = ""
            QMessageBox.warning(self, APP_NAME, tr("Le téléchargement du modèle a échoué :\n{err}\n\nVérifiez la "
                                                   "connexion internet (accès à github.com).", err=err))

    def _flash_notice(self, text, ms=4500):
        self.viewer.notice_progress = None
        self.viewer.notice = text
        self.viewer.update()

        def clear():
            if self.viewer.notice == text:
                self.viewer.notice = ""
                self.viewer.update()
        QTimer.singleShot(ms, clear)

    def on_obj_hover(self, x, y, mode):
        it = self.cur
        if it is None:
            return
        e = it.sam.get(min(self.viewer.frame, len(it.prev_frames) - 1))
        if e is None:
            return
        if mode != self.hover_mode:
            self.hover_mode = mode
            self._render_overlay()
        if self.sel_points or self.sel_box is not None:
            return   # une sélection est en cours : on garde son aperçu
        self.request_prompt([(x, y, 1)], None)

    def request_prompt(self, points, box):
        it = self.cur
        if it is None:
            return
        f = min(self.viewer.frame, len(it.prev_frames) - 1)
        e = it.sam.get(f)
        if e is None:
            return
        self.hover_rid += 1
        self.hover.request(self.hover_rid, e, list(points), box, it.prev_frames[f])

    def on_obj_point(self, x, y, label):
        """Ctrl+clic (inclure) / Ctrl+clic droit (exclure) : construit une sélection sans l'appliquer."""
        self.sel_points.append((x, y, label))
        self._show_selection()

    def on_obj_box_hover(self, x0, y0, x1, y1):
        self.request_prompt(self.sel_points, (x0, y0, x1, y1))

    def on_obj_box(self, x0, y0, x1, y1, mode, add):
        if add:
            self.sel_box = (x0, y0, x1, y1)
            self._show_selection()
        else:
            self.apply_selection(self.sel_points, (x0, y0, x1, y1), mode)

    def _show_selection(self):
        self.viewer.sel_markers = list(self.sel_points)
        self.viewer.sel_box = self.sel_box
        self.request_prompt(self.sel_points, self.sel_box)
        self.set_status(tr("Sélection en cours : Entrée ou clic pour effacer, Maj + Entrée pour remettre, "
                           "Échap pour abandonner."))

    def clear_selection(self):
        self.sel_points = []
        self.sel_box = None
        self.viewer.sel_markers = []
        self.viewer.sel_box = None
        self.viewer.update()

    def on_enter(self):
        if self._typing_widget() is not None:
            return
        if self.viewer.tool == "object" and (self.sel_points or self.sel_box is not None):
            mods = QGuiApplication.keyboardModifiers()
            self.apply_selection(self.sel_points, self.sel_box,
                                 "restore" if mods & Qt.KeyboardModifier.ShiftModifier else "erase")

    def on_hover_ready(self, rid, mask):
        if rid != self.hover_rid or self.viewer.tool != "object":
            return
        if not (mask > 0.5).any():
            self.obj_mask = None
            self.viewer.obj_overlay = None
            self.viewer.update()
            return
        self.obj_mask = mask
        self.obj_edge = cv2.morphologyEx((mask > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT,
                                         np.ones((3, 3), np.uint8)) > 0
        self._render_overlay()

    def _render_overlay(self):
        """Rouge = sera effacé au clic ; vert (Maj) = sera remis."""
        if self.obj_mask is None:
            return
        col = (40, 190, 90) if self.hover_mode == "restore" else (235, 64, 52)
        h, w = self.obj_mask.shape
        ov = np.zeros((h, w, 4), np.uint8)
        ov[..., :3] = col
        ov[..., 3] = (self.obj_mask * 100).astype(np.uint8)
        ov[self.obj_edge, 3] = 255
        self.viewer.obj_overlay = to_qimage(ov)
        self.viewer.update()

    def stop_embed_progress(self):
        if self.viewer.notice_progress is not None:
            self.viewer.notice_progress = None
            self.viewer.notice = ""
        self.embed_timer.stop()
        self.viewer.update()

    def clear_obj_overlay_and_selection(self):
        self.clear_selection()
        self.clear_obj_overlay()

    def clear_obj_overlay(self):
        self.hover_rid += 1
        self.obj_mask = None
        self.viewer.obj_overlay = None
        self.viewer.update()

    def on_obj_click(self, x, y, mode):
        if self.sel_points or self.sel_box is not None:
            self.apply_selection(self.sel_points, self.sel_box, mode)
        else:
            self.apply_selection([(x, y, 1)], None, mode)

    def apply_selection(self, points, box, mode):
        it = self.cur
        if it is None or it.after_np is None:
            return
        f = min(self.viewer.frame, len(it.prev_frames) - 1)
        e = it.sam.get(f)
        if e is None:
            return
        side = "after" if mode == "erase" else "before"
        m = it.media
        # masque recalculé en pleine résolution : contour précis et doux
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            soft = self.selector.mask_prompt(e, list(points), box, m.frames[f])
        finally:
            QApplication.restoreOverrideCursor()
        self.clear_selection()
        if not (soft > 0.5).any():
            return
        if side == "after":
            # effacer : léger élargissement pour ne pas laisser de liseré de l'élément
            r = max(1, int(round(1.0 / it.prev_scale)))
            soft = cv2.dilate(soft, np.ones((2 * r + 1, 2 * r + 1), np.uint8))
        else:
            # remettre : transparence des bords d'après la différence avec le fond -> pas de bordure
            soft = E.restore_alpha(np.ascontiguousarray(m.frames[f][..., :3]), soft)
        target = -1.0 if side == "after" else 1.0
        layer = self.edit_layer(it)
        tracking = self.edit_scope == "track" and layer is not None
        it.push_undo("all" if tracking else layer)
        lm = it.layer(layer)
        lm[:] = lm * (1 - soft) + target * soft
        it.touched(layer)
        self.clear_obj_overlay()
        if tracking:
            self.start_track(it, layer, soft, target)
            self.set_status(tr("Élément effacé sur cette image ; suivi sur les autres images en cours.")
                            if side == "after" else
                            tr("Élément remis sur cette image ; suivi sur les autres images en cours."))
        else:
            self.set_status(tr("Élément effacé (Ctrl+Z pour annuler).") if side == "after"
                            else tr("Élément remis (Ctrl+Z pour annuler)."))
        self.update_frame_label()
        self.sync_result_state(changed=True)

    def on_stroke(self, x, y, r, start):
        it = self.cur
        if it is None or it.after_np is None:
            return
        sc = 1.0 / it.prev_scale
        if start:
            self._stroke_layer = self.edit_layer(it)
            self._stroke_track = self.edit_scope == "track" and self._stroke_layer is not None
            if self._stroke_track:
                it.push_undo("all")
                before = it.fbrush.get(self._stroke_layer)
                self._stroke_before = None if before is None else before.copy()
            else:
                it.push_undo(self._stroke_layer)
            self._last_pt = None
        layer = getattr(self, "_stroke_layer", None)
        lm = it.layer(layer)
        val = 1.0 if self.viewer.tool == "keep" else -1.0
        rr = max(1, int(round(r * sc)))
        pt = (int(round(x * sc)), int(round(y * sc)))
        if self._last_pt is not None:
            cv2.line(lm, self._last_pt, pt, val, thickness=2 * rr, lineType=cv2.LINE_AA)
        cv2.circle(lm, pt, rr, val, -1, lineType=cv2.LINE_AA)
        self._last_pt = pt
        it.touched(layer)
        self.sync_result_state(changed=True)

    def on_stroke_end(self):
        self._last_pt = None
        self.update_frame_label()
        it = self.cur
        if it is not None and getattr(self, "_stroke_track", False):
            f = self._stroke_layer
            after = it.fbrush.get(f)
            if after is not None:
                before = self._stroke_before if self._stroke_before is not None else np.zeros_like(after)
                w = np.clip(np.abs(after - before), 0, 1).astype(np.float32)
                if (w > 0.5).any():
                    self.start_track(it, f, w, 1.0 if self.viewer.tool == "keep" else -1.0)
        self._stroke_track = False

    # ------------------------------------------------ suivi d'un élément
    def on_scope(self, i):
        self.edit_scope = ("frame", "track", "all")[i]
        self.maybe_prewarm()
        it = self.cur
        if it is None or it.media is None or not it.media.animated:
            return
        msg = {"frame": tr("Cette image : les retouches ne s'appliquent qu'à l'image affichée."),
               "track": tr("Suivre : effacez ou remettez un élément sur cette image, il sera retrouvé et retouché "
                           "automatiquement sur toutes les autres images. Vous pouvez enchaîner plusieurs éléments "
                           "sans attendre."),
               "all": tr("Toutes : la même zone est retouchée sur toutes les images (pour un élément immobile).")}
        self._flash_notice(msg[self.edit_scope], 7000)

    def start_track(self, it, f, w, target):
        if len(it.prev_frames) < 2 or not it.undo:
            return
        self.track_seq += 1
        jid = self.track_seq
        self.tracks[jid] = dict(item=it, entry=it.undo[-1], done=0, total=len(it.prev_frames) - 1, frame=f)
        self.tracker.submit(jid, it, f, w.copy(), target)
        self.update_track_info()

    def maybe_prewarm(self):
        """Mode « Suivre » + sélection d'objets sur un GIF : analyse les images à l'avance, en arrière-plan."""
        it = self.cur
        if (it is not None and it.media is not None and it.media.animated and self.edit_scope == "track"
                and self.viewer.tool == "object" and E.sam_available() and E.effective_sam_variant() == "fast"):
            # d'abord l'image affichée (analysée par l'autre fil) : on ne se gêne pas
            f = min(self.viewer.frame, len(it.prev_frames) - 1)
            if f in it.sam and self.tracker.prewarm_item is not it:
                self.tracker.prewarm(it)
        else:
            self.tracker.prewarm_item = None
            if not self.tracks:
                self.viewer.track_info = None

    def on_track_warm(self, item, k, n):
        if item is self.cur and not self.tracks:
            self.viewer.track_info = None if k >= n else \
                (tr("Préparation du suivi : analyse des images {k} / {n}", k=k, n=n), k / n)
            self.viewer.update()

    def on_track_progress(self, jid, done, total):
        t = self.tracks.get(jid)
        if t:
            t["done"], t["total"] = done, total
            self.update_track_info()

    def update_track_info(self):
        it = self.cur
        mine = [t for t in self.tracks.values() if t["item"] is it]
        if not mine:
            self.viewer.track_info = None
        else:
            done = sum(t["done"] for t in mine)
            total = sum(t["total"] for t in mine) or 1
            n = len(mine)
            txt = (tr("Suivi de l'élément sur les autres images… {p} %", p=int(done / total * 100)) if n == 1 else
                   tr("Suivi de {n} éléments sur les autres images… {p} %", n=n, p=int(done / total * 100)))
            self.viewer.track_info = (txt + " · " + tr("vous pouvez continuer"), done / total)
        self.viewer.update()

    @staticmethod
    def _frame_list(frames):
        """[3, 4, 5, 9] -> « 4 à 6, 10 » (numéros affichés, à partir de 1)."""
        parts, i = [], 0
        while i < len(frames):
            j = i
            while j + 1 < len(frames) and frames[j + 1] == frames[j] + 1:
                j += 1
            parts.append(str(frames[i] + 1) if i == j else tr("{a} à {b}", a=frames[i] + 1, b=frames[j] + 1))
            i = j + 1
        return ", ".join(parts)

    def cancel_dropped_tracks(self, item):
        """Suivis dont la retouche d'origine a été annulée (Ctrl+Z) : inutile de continuer."""
        for jid, t in list(self.tracks.items()):
            if t["item"] is item and not any(e is t["entry"] for e in item.undo):
                self.tracker.cancel(jid)
                del self.tracks[jid]
        self.update_track_info()

    def on_track_done(self, jid, item, results, target, missed=0):
        t = self.tracks.pop(jid, None)
        self.update_track_info()
        if t is None:
            return
        entry = t["entry"]
        idx = next((i for i, e in enumerate(item.undo) if e is entry), None)
        if idx is None:
            return  # la retouche d'origine a été annulée entre-temps
        res = dict(results)

        def blend(a, w):
            return a * (1 - w) + target * w

        # les étapes d'annulation enregistrées après celle-ci doivent garder le résultat du suivi
        later = item.undo[idx + 1:] + item.redo
        for frame, snap in later:
            if frame == "all":
                fb = snap[1]
                for k, w in res.items():
                    fb[k] = blend(fb[k] if k in fb else np.zeros_like(w), w)
        for lst in (item.undo, item.redo):
            for i, (frame, snap) in enumerate(lst):
                if (lst is item.undo and i <= idx) or not (isinstance(frame, int) and frame in res):
                    continue
                w = res[frame]
                lst[i] = (frame, blend(snap if snap is not None else np.zeros_like(w), w))
        for k, w in res.items():
            lm = item.layer(k)
            lm[:] = blend(lm, w)
            item.touched(k)
        if item is self.cur:
            n = len(item.prev_frames)
            if results and missed:
                miss = sorted(set(range(n)) - {k for k, _ in results} - {t["frame"]})
                self.set_status(tr("Élément retrouvé et retouché sur {k} / {n} autres images. Non retrouvé (caché ou "
                                   "trop différent) sur : {lst}. Retouchez ces images en mode « Cette image » si besoin.",
                                   k=len(results), n=n - 1, lst=self._frame_list(miss)))
            elif results:
                self.set_status(tr("Élément retrouvé et retouché sur toutes les autres images ({n}). Ctrl+Z pour annuler.",
                                   n=n - 1))
            else:
                self.set_status(tr("Suivi : l'élément n'a été retrouvé sur aucune autre image (seule celle-ci est "
                                   "retouchée)."))
            self.update_frame_label()
            self.sync_result_state(changed=True)

    # ============================================================ presse-papiers
    def _typing_widget(self):
        fw = QApplication.focusWidget()
        if isinstance(fw, QLineEdit):
            return fw
        if fw is not None and isinstance(fw.parentWidget(), QAbstractSpinBox):
            return fw
        return None

    def render_full(self, it, i):
        """Résultat en pleine résolution d'une image (pour copier)."""
        m = it.media
        s = self.state[it.kind]["s"]
        if s["mode"] == "ai":
            raws = it.raws.get(s["model"])
            if raws is None:
                return None
            raw = E.temporal_smooth(raws, i, s["temporal"])
        else:
            n = len(m.frames)
            rr = [None] * n
            for j in {(i - 1) % n, i, (i + 1) % n}:
                rr[j] = E.color_mask(np.ascontiguousarray(m.frames[j][..., :3]), s)
            raw = E.temporal_smooth(rr, i, s["temporal"]) if n >= 3 else rr[i]
        return E.process(m.frames[i], raw, s, 1.0, it.brush_for(i))

    def copy_result(self):
        tw = self._typing_widget()
        if tw is not None:
            (tw.copy() if hasattr(tw, "copy") else None)
            return
        it = self.cur
        if it is None or it.after_np is None:
            self.set_status(tr("Convertissez d'abord l'image pour pouvoir copier le résultat."))
            return
        i = min(self.viewer.frame, len(it.media.frames) - 1)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            out = self.render_full(it, i)
        finally:
            QApplication.restoreOverrideCursor()
        if out is None:
            self.set_status(tr("Convertissez d'abord l'image pour pouvoir copier le résultat."))
            return
        if self.eo.get("crop"):
            box = E.crop_box([out[..., 3]])
            if box:
                out = out[box[1]:box[3], box[0]:box[2]]
        qimg = to_qimage(out)
        from PySide6.QtCore import QMimeData, QBuffer, QByteArray, QIODevice
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        qimg.save(buf, "PNG")
        png = QByteArray(buf.data())
        md = QMimeData()
        md.setImageData(qimg)
        md.setData("image/png", png)
        md.setData('application/x-qt-windows-mime;value="PNG"', png)  # format lu par Chrome / Slides (transparence)
        QApplication.clipboard().setMimeData(md)
        self.set_status(tr("Résultat copié : collez-le avec Ctrl+V (transparence conservée).") if not it.media.animated
                        else tr("Image {i} copiée : collez-la avec Ctrl+V (transparence conservée).", i=i + 1))

    def paste(self):
        tw = self._typing_widget()
        if tw is not None:
            (tw.paste() if hasattr(tw, "paste") else None)
            return
        md = QApplication.clipboard().mimeData()
        if md is None:
            return
        if md.hasUrls():
            files = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
            if files:
                self.add_files(files)
                return
        img = None
        for key in ("image/png", 'application/x-qt-windows-mime;value="PNG"'):
            if md.hasFormat(key):
                q = QImage()
                if q.loadFromData(md.data(key), "PNG"):
                    img = q
                    break
        if img is None and md.hasImage():
            img = QImage(md.imageData())
        if img is None or img.isNull():
            self.set_status(tr("Le presse-papiers ne contient pas d'image."))
            return
        from PySide6.QtCore import QStandardPaths
        tmp = os.path.join(E.DATA_DIR, "pasted")
        os.makedirs(tmp, exist_ok=True)
        name = time.strftime("image_collee_%Y%m%d_%H%M%S.png" if I.LANG == "fr" else "pasted_%Y%m%d_%H%M%S.png")
        path = os.path.join(tmp, name)
        img.save(path, "PNG")
        out = os.path.join(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation),
                           "BackgroundRemover")
        self.add_files([path])
        for it in self.items:
            if it.path == path:
                it.out_dir = out
        self.set_status(tr("Image collée. Elle sera enregistrée dans {d}.", d=out))

    def edit_layer(self, it):
        """Couche modifiée : l'image affichée d'un GIF (mode « Cette image »), sinon toutes les images."""
        if it.media is not None and it.media.animated and self.edit_scope in ("frame", "track"):
            return min(self.viewer.frame, len(it.media.frames) - 1)
        return None

    def undo_brush(self):
        it = self.cur
        if it and it.pop_undo():
            self.cancel_dropped_tracks(it)
            self.sync_result_state(changed=True)
            self.update_frame_label()

    def redo_brush(self):
        it = self.cur
        if it and it.pop_redo():
            self.sync_result_state(changed=True)
            self.update_frame_label()

    def reset_brush(self):
        it = self.cur
        if it and (it.brush is not None or it.fbrush):
            it.push_undo("all")
            it.brush = None
            it.fbrush = {}
            it.touched("all")
            self.sync_result_state(changed=True)
            self.update_frame_label()

    def on_pick_mode(self, on):
        self.on_tool("pick", on)

    def on_pick(self, x, y):
        it = self.cur
        if it is None:
            return
        sc = 1.0 / it.prev_scale
        X0, Y0 = int(x * sc), int(y * sc)
        m = it.media
        if not (0 <= X0 < m.w and 0 <= Y0 < m.h):
            return
        f = m.frames[min(self.viewer.frame, len(m.frames) - 1)]
        patch = f[max(0, Y0 - 1):Y0 + 2, max(0, X0 - 1):X0 + 2, :3].reshape(-1, 3)
        col = tuple(int(v) for v in np.median(patch, axis=0))
        self.b_pick.setChecked(False)
        self.key_btn.set_rgb(col)
        if self.s["mode"] != "color":
            self.s["mode"] = "color"
            self.mode_seg.set_index(1)
        self.key_auto.set_value(False)
        self.on_param("s", "key_color", col)

    # ======================================================= enregistrement
    def save(self, all_items=False):
        if not self.items or self.cur is None:
            return
        items = list(self.items) if all_items else [self.cur]
        preview_only = set()
        if any(i.refining for i in items):
            box = QMessageBox(self)
            box.setWindowTitle(APP_NAME)
            box.setIcon(QMessageBox.Icon.Question)
            box.setText(tr("L'analyse en qualité supérieure n'est pas terminée."))
            box.setInformativeText(tr("Attendre : l'enregistrement se fera tout seul dès qu'elle est finie.\n"
                                      "Enregistrer l'aperçu : enregistre tout de suite le résultat rapide affiché."))
            b_wait = box.addButton(tr("Attendre"), QMessageBox.ButtonRole.AcceptRole)
            b_prev = box.addButton(tr("Enregistrer l'aperçu"), QMessageBox.ButtonRole.ActionRole)
            box.addButton(tr("Annuler"), QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(b_wait)
            box.exec()
            if box.clickedButton() is b_wait:
                self.pending_save = all_items
                self.set_status(tr("Enregistrement dès que la qualité supérieure est prête…"))
                return
            if box.clickedButton() is not b_prev:
                return
            preview_only = {i.kind for i in items if i.refining}
        for kind in {i.kind for i in items}:
            s = self.state[kind]["s"]
            if s["mode"] == "ai" and any(s["model"] not in i.raws for i in items if i.kind == kind):
                if not E.model_available(s["model"]):
                    saved = self.kind
                    self.kind = kind
                    ok = self.ensure_model()
                    self.kind = saved
                    if not ok:
                        return
        cfg = {k: (dict(self.state[k]["s"], gpu=self.gpu_on), dict(self.state[k]["eo"])) for k in KINDS}
        for k in preview_only:
            pv = E.MODELS[cfg[k][0]["model"]].get("preview")
            if pv:
                cfg[k][0]["model"] = pv
        common = {"gpu": self.gpu_on, "folder": self.save_folder, "suffix": I.suffix()}
        self.set_status(tr("Enregistrement…"), 0)
        self.worker.submit(("export", items, cfg, common))

    def on_export_done(self, done, errors):
        if done:
            self.last_dir = os.path.dirname(done[-1])
            names = ", ".join(os.path.basename(p) for p in done[:2]) + ("…" if len(done) > 2 else "")
            self.set_status(tr("✓ Enregistré : {names}", names=names) if len(done) == 1
                            else tr("✓ {n} fichiers enregistrés", n=len(done)))
            self.l_status.setObjectName("success")
            self.l_status.style().unpolish(self.l_status)
            self.l_status.style().polish(self.l_status)
            self.l_status.setToolTip("\n".join(done))
            self.b_open.setVisible(True)
            QTimer.singleShot(8000, self._reset_status_style)
        else:
            self.set_status("")
        if errors:
            QMessageBox.warning(self, APP_NAME, "\n".join(errors[:20]))

    def _reset_status_style(self):
        self.l_status.setObjectName("secondary")
        self.l_status.style().unpolish(self.l_status)
        self.l_status.style().polish(self.l_status)

    # ============================================================ fermeture
    def closeEvent(self, ev):
        if self.worker.busy_with("export"):
            r = QMessageBox.question(self, APP_NAME, tr("Un enregistrement est en cours. Quitter quand même ?"))
            if r != QMessageBox.StandardButton.Yes:
                ev.ignore()
                return
        self._persist()
        self.qs.sync()
        QApplication.instance().removeEventFilter(self._focus_releaser)
        self.worker.stop()
        self.hover.stop()
        if hasattr(self, "tracker"):
            self.tracker.stop()
        if hasattr(self, "refiner"):
            self.refiner.stop()
        self.hide()
        super().closeEvent(ev)
        # Les calculs d'IA en cours (analyse, suivi) ne peuvent pas être interrompus proprement :
        # on termine le processus tout de suite, pour qu'il ne continue pas à tourner caché.
        QApplication.instance().processEvents()
        os._exit(0)


def run(argv):
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    T.current = T.Theme(T.system_is_dark(), T.system_accent())
    _lower_priority()
    w = MainWindow([a for a in argv[1:] if os.path.exists(a)])
    w.show()
    code = app.exec()
    os._exit(code)


def _lower_priority():
    """Priorité « inférieure à la normale » : pendant une analyse, le reste du PC garde la main."""
    if os.name != "nt":
        return
    try:
        import ctypes
        BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),
                                                BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass
