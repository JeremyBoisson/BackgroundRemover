# -*- coding: utf-8 -*-
"""BackgroundRemover - point d'entrée."""
import os
import sys
import traceback

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

LOG = os.path.join(os.environ.get("LOCALAPPDATA", os.path.dirname(APP_DIR)), "BackgroundRemover", "errors.log")


def _excepthook(t, v, tb):
    txt = "".join(traceback.format_exception(t, v, tb))
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(txt + "\n")
    except Exception:
        pass
    try:
        from PySide6.QtWidgets import QMessageBox
        from i18n import tr
        box = QMessageBox(QMessageBox.Icon.Critical, "BackgroundRemover",
                          tr("Une erreur inattendue s'est produite :\n{err}\n\nDétails enregistrés dans :\n{log}",
                             err=v, log=LOG))
        box.setDetailedText(txt)
        box.exec()
    except Exception:
        pass


def _selftest():
    """Vérification après fabrication (build.ps1) : bibliothèques, modèles fournis, fenêtre principale."""
    log = os.path.join(os.environ.get("LOCALAPPDATA", APP_DIR), "BackgroundRemover", "selftest.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    lines = []
    try:
        import PySide6.QtWidgets  # noqa: F401  (d'abord : DLL Visual C++)
        import numpy as np
        import onnxruntime as ort
        import imageio_ffmpeg
        from PySide6.QtWidgets import QApplication
        import engine as E
        lines.append("providers: " + ", ".join(ort.get_available_providers()))
        lines.append("ffmpeg: " + imageio_ffmpeg.get_ffmpeg_exe())
        for f in E.sam_files("fast") + (E.MODELS["balanced"]["file"],):
            p = E.find_model(f)
            lines.append(f"model {f}: {p}")
            if not p:
                raise RuntimeError("missing bundled model " + f)
        sel = E.ObjectSelector()
        e = sel.embed(np.zeros((64, 96, 3), np.uint8))
        lines.append("sam embed: %s" % (e["emb"].shape,))
        app = QApplication([sys.argv[0], "-platform", "offscreen"])
        import gui
        import theme as T
        T.current = T.Theme(False, T.system_accent())
        w = gui.MainWindow([])
        lines.append("window: ok")
        code = 0
    except Exception:
        lines.append(traceback.format_exc())
        code = 1
    with open(log, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os._exit(code)


def main():
    # application .exe « fenêtrée » : pas de console, donc pas de sortie standard
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    if os.environ.get("BGREMOVER_SELFTEST"):
        _selftest()
    sys.excepthook = _excepthook
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OSG.BackgroundRemover")
        except Exception:
            pass
    # PySide6 d'abord : ses DLL Visual C++ servent aussi à onnxruntime
    import PySide6.QtWidgets  # noqa: F401
    import gui
    sys.exit(gui.run(sys.argv))


if __name__ == "__main__":
    main()
