# -*- coding: utf-8 -*-
"""BackgroundRemover - recherche et installation des mises à jour (versions publiées sur GitHub).

L'application lit la dernière version publiée (« release ») du dépôt GitHub du projet :
    https://api.github.com/repos/<propriétaire>/<dépôt>/releases/latest
Si elle est plus récente que la version installée, elle propose de télécharger l'installeur
(fichier ...Setup...exe joint à la version) et de le lancer. Aucune donnée n'est envoyée :
c'est une simple lecture d'une page publique.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

try:
    from version import __version__, REPO
except Exception:  # pragma: no cover
    __version__, REPO = "0.0.0-dev", ""

UA = {"User-Agent": "BackgroundRemover-updater", "Accept": "application/vnd.github+json"}


def configured():
    return bool(REPO)


def parse(v):
    """« v1.2.10 » -> (1, 2, 10). Les suffixes (-dev, -beta...) comptent comme plus anciens."""
    v = (v or "").strip().lstrip("vV")
    m = re.match(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?(.*)$", v)
    if not m:
        return (0, 0, 0, 0)
    return (int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0), 0 if m.group(4) else 1)


def is_newer(remote, local=None):
    return parse(remote) > parse(local if local is not None else __version__)


def releases_page():
    return f"https://github.com/{REPO}/releases/latest" if REPO else ""


def check(timeout=10):
    """Dernière version publiée : dict(version, notes, page, asset_url, asset_name, size) ; None si rien d'exploitable.
    Lève une exception en cas de problème réseau (à afficher seulement si la recherche a été demandée)."""
    if not REPO:
        return None
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest", headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    asset = None
    for a in data.get("assets", []):
        name = a.get("name", "")
        if name.lower().endswith(".exe") and "setup" in name.lower():
            asset = a
            break
    if asset is None:
        # version publiée mais installeur pas encore fabriqué (GitHub le joint quelques minutes après) : on attend
        return None
    return {
        "version": (data.get("tag_name") or "").lstrip("vV"),
        "notes": (data.get("body") or "").strip(),
        "page": data.get("html_url") or releases_page(),
        "asset_url": asset and asset.get("browser_download_url"),
        "asset_name": asset and asset.get("name"),
        "size": asset and int(asset.get("size") or 0),
    }


def download(info, progress=None, cancelled=None):
    """Télécharge l'installeur dans le dossier temporaire ; renvoie son chemin."""
    dst = os.path.join(tempfile.gettempdir(), info["asset_name"] or "BackgroundRemover-Setup.exe")
    tmp = dst + ".part"
    req = urllib.request.Request(info["asset_url"], headers={"User-Agent": UA["User-Agent"]})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or info.get("size") or 0)
        done = 0
        while True:
            if cancelled and cancelled():
                f.close()
                os.remove(tmp)
                raise InterruptedError("cancelled")
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    os.replace(tmp, dst)
    return dst


def launch_installer(path):
    """Lance l'installeur en mode « silencieux » (une simple barre de progression) ; il relance l'application
    à la fin. L'appelant doit quitter l'application juste après."""
    args = [path, "/SILENT", "/SP-", "/NOCANCEL", "/CLOSEAPPLICATIONS"]
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(args, close_fds=True, creationflags=flags)
