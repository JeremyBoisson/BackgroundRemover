# -*- mode: python ; coding: utf-8 -*-
# PyInstaller : fabrique le dossier de l'application (BackgroundRemover.exe + ses bibliothèques).
# Lancé par build.ps1 :  pyinstaller packaging/BackgroundRemover.spec --distpath build/dist --workpath build/work
import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
APP = os.path.join(ROOT, "app")
MODELS = os.path.join(ROOT, "build", "models")      # préparé par build.ps1 (modèles fournis)
VERSION_FILE = os.path.join(ROOT, "build", "file_version_info.txt")

datas = [(os.path.join(APP, "icon.ico"), ".")]
if os.path.isdir(MODELS):
    datas.append((MODELS, "models"))
datas += collect_data_files("imageio_ffmpeg")          # ffmpeg.exe (export WebM / MOV)
binaries = collect_dynamic_libs("onnxruntime")          # moteur d'IA (+ DirectML pour la carte graphique)

a = Analysis(
    [os.path.join(APP, "main.py")],
    pathex=[APP],
    binaries=binaries,
    datas=datas,
    hiddenimports=["gui", "engine", "exporters", "widgets", "theme", "i18n", "dialogs", "updater", "version"],
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "IPython", "pytest", "torch", "torchvision", "tensorflow",
              "sympy", "onnx", "timm",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtQuick",
              "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BackgroundRemover",
    icon=os.path.join(APP, "icon.ico"),
    console=False,
    upx=False,
    version=VERSION_FILE if os.path.isfile(VERSION_FILE) else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="BackgroundRemover", upx=False)
