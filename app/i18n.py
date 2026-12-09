# -*- coding: utf-8 -*-
"""BackgroundRemover - traductions (français / anglais).

Le texte source est en français ; tr() renvoie la version anglaise si la langue active est l'anglais.
Les paramètres s'écrivent {nom} et se passent en arguments nommés : tr("Fichier {i} sur {n}", i=1, n=3).
"""
import sys

LANG = "fr"
LANGS = {"fr": "Français", "en": "English"}


def system_lang():
    try:
        if sys.platform == "win32":
            import ctypes
            lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "fr" if (lid & 0x3FF) == 0x0C else "en"
    except Exception:
        pass
    try:
        from PySide6.QtCore import QLocale
        langs = QLocale.system().uiLanguages()
        if langs and langs[0].lower().startswith("fr"):
            return "fr"
    except Exception:
        pass
    return "en"


def resolve(mode):
    return system_lang() if mode not in LANGS else mode


def set_lang(mode):
    global LANG
    LANG = resolve(mode)
    return LANG


def tr(s, **kw):
    t = s if LANG == "fr" else EN.get(s, s)
    return t.format(**kw) if kw else t


def decimal(v, digits=1):
    s = f"{v:.{digits}f}"
    return s.replace(".", ",") if LANG == "fr" else s


def human_size(n):
    units = ("o", "Ko", "Mo", "Go") if LANG == "fr" else ("B", "KB", "MB", "GB")
    for u in units:
        if n < 1024 or u == units[-1]:
            return f"{n:.0f} {u}" if u in units[:2] else f"{decimal(n)} {u}"
        n /= 1024


def suffix():
    return "_sans_fond" if LANG == "fr" else "_nobg"


ALL_SUFFIXES = ("_sans_fond", "_nobg")


EN = {
    # --- général / en-tête
    "  Ajouter des fichiers": "  Add files",
    "Paramètres": "Settings",
    "Thème": "Theme",
    "Langue": "Language",
    "Comme Windows": "Same as Windows",
    "Clair": "Light",
    "Sombre": "Dark",
    "Apparence et langue": "Appearance and language",
    # --- aperçu
    "Avant": "Before",
    "Après": "After",
    "Glissez une image ou un GIF ici": "Drop an image or GIF here",
    "ou cliquez pour parcourir vos fichiers": "or click to browse your files",
    "PNG · JPG · WebP · GIF · BMP · TIFF — plusieurs fichiers ou dossiers acceptés":
        "PNG · JPG · WebP · GIF · BMP · TIFF — multiple files or folders accepted",
    "Lecture / pause (Espace)": "Play / pause (Space)",
    "Côte à côte": "Side by side",
    "Comparateur": "Compare",
    "Côte à côte : avant / après.  Comparateur : faites glisser la barre.":
        "Side by side: before / after.  Compare: drag the bar.",
    "Fond de l'aperçu": "Preview background",
    "Damier (transparence)": "Checkerboard (transparency)",
    "Blanc": "White",
    "Noir": "Black",
    "Couleur…": "Color…",
    "Couleur du fond d'aperçu": "Preview background color",
    "Ajuster à la fenêtre (double-clic)": "Fit to window (double-click)",
    "Retirer de la liste": "Remove from list",
    "Réglages modifiés : cliquez sur Convertir pour les appliquer": "Settings changed: click Convert to apply them",
    # --- panneau
    "Aucun fichier": "No file",
    "Glissez une image ou un GIF dans la zone d'aperçu, ou utilisez « Ajouter des fichiers ».":
        "Drop an image or GIF in the preview area, or use “Add files”.",
    "Retirer ce fichier de la liste": "Remove this file from the list",
    "{ext} animé · {n} images · {dur} s": "Animated {ext} · {n} frames · {dur} s",
    "Fichier {i} sur {n}": "File {i} of {n}",
    "Convertir": "Convert",
    "Convertir avec les nouveaux réglages": "Convert with the new settings",
    "Annuler": "Cancel",
    "Annuler  ({p} %)": "Cancel  ({p} %)",
    "Plus d'options": "More options",
    "Moins d'options": "Fewer options",
    "Enregistrer le résultat": "Save the result",
    "Format": "Format",
    "  Enregistrer": "  Save",
    "Tout enregistrer ({n} fichiers)": "Save all ({n} files)",
    "Ouvrir le dossier": "Open folder",
    "WebP animé": "Animated WebP",
    "APNG (PNG animé)": "APNG (animated PNG)",
    "Vidéo WebM (transparente)": "WebM video (transparent)",
    "Vidéo MOV ProRes 4444": "MOV ProRes 4444 video",
    # --- options
    "Détection": "Detection",
    "IA (sujet)": "AI (subject)",
    "Couleur unie": "Solid color",
    "IA : trouve le sujet automatiquement.\nCouleur unie : enlève un fond d'une seule couleur (logos, visuels sur fond blanc...).":
        "AI: finds the subject automatically.\nSolid color: removes a single-color background (logos, visuals on white...).",
    "Modèle IA": "AI model",
    "Utiliser la carte graphique": "Use the graphics card",
    "Accélère l'IA (DirectML). En cas de souci, le processeur prend le relais.":
        "Speeds up the AI (DirectML). If anything goes wrong, the processor takes over.",
    "Couleur du fond": "Background color",
    "Pipette : cliquez ensuite sur le fond dans l'aperçu": "Eyedropper: then click the background in the preview",
    "Auto": "Auto",
    "auto": "auto",
    "Couleur détectée automatiquement sur les bords de l'image": "Color detected automatically on the image edges",
    "Tolérance": "Tolerance",
    "Jusqu'à quel point une couleur proche du fond est enlevée": "How close to the background a color must be to be removed",
    "Fondu de la couleur": "Color blend",
    "Transition douce entre fond et sujet": "Smooth transition between background and subject",
    "Seulement le fond relié aux bords": "Only the background touching the edges",
    "Conserve les zones de même couleur à l'intérieur du sujet\n(ex. : le blanc d'un logo posé sur fond blanc).":
        "Keeps areas of the same color inside the subject\n(e.g. the white of a logo on a white background).",
    "Contour": "Edges",
    "Seuil de détection": "Detection threshold",
    "Plus haut = enlève davantage (zones incertaines considérées comme fond)":
        "Higher = removes more (uncertain areas treated as background)",
    "Douceur des bords": "Edge softness",
    "100 % = transparence progressive ; bas = bords nets (tout ou rien)":
        "100 % = gradual transparency; low = hard edges (all or nothing)",
    "Rétrécir / élargir": "Shrink / expand",
    "Négatif : grignote le contour (enlève un liseré). Positif : élargit le sujet.":
        "Negative: trims the outline (removes a fringe). Positive: expands the subject.",
    "Adoucir le contour": "Feather edges",
    "Nettoyage": "Cleanup",
    "Garder uniquement le sujet principal": "Keep only the main subject",
    "Boucher les trous dans le sujet": "Fill holes in the subject",
    "Supprimer les petites taches": "Remove small specks",
    "Enlève les morceaux isolés plus petits que ce % de l'image":
        "Removes isolated bits smaller than this % of the image",
    "Couleurs et animation": "Colors and animation",
    "Anti-halo": "Defringe",
    "Retire la teinte de l'ancien fond qui reste sur les bords semi-transparents":
        "Removes the old background's tint left on semi-transparent edges",
    "Lissage entre images (GIF)": "Smoothing between frames (GIF)",
    "Évite que le contour « tremble » d'une image à l'autre": "Keeps the outline from flickering between frames",
    "Retouche au pinceau": "Brush touch-up",
    " Garder": " Keep",
    " Effacer": " Erase",
    "Annuler le dernier coup de pinceau (Ctrl+Z)": "Undo the last brush stroke (Ctrl+Z)",
    "Effacer toutes les retouches": "Clear all touch-ups",
    "Taille du pinceau": "Brush size",
    "Peignez sur la vue « Après ». Maj + molette : taille du pinceau.":
        "Paint on the “After” view. Shift + wheel: brush size.",
    " Pour un GIF, la retouche s'applique à toutes les images.": " For a GIF, touch-ups apply to every frame.",
    "Disponible après la conversion.": "Available after conversion.",
    "Enregistrement": "Saving",
    "GIF : fondre les bords vers": "GIF: blend edges into",
    "Le GIF ne gère pas la semi-transparence. Indiquez la couleur du fond où il sera posé\n"
    "(ex. : blanc pour une slide blanche) pour des bords lisses.\n"
    "Désactivé : bords nets, valables sur tout fond mais un peu crénelés.":
        "GIF has no semi-transparency. Pick the color of the background it will sit on\n"
        "(e.g. white for a white slide) to get smooth edges.\n"
        "Off: hard edges that work on any background but look slightly jagged.",
    "GIF : seuil de transparence": "GIF: transparency threshold",
    "Pixels plus transparents que ce seuil = invisibles": "Pixels more transparent than this become invisible",
    "GIF : tramage (dégradés plus doux)": "GIF: dithering (smoother gradients)",
    "Recadrer autour du sujet": "Crop to the subject",
    "Dossier d'enregistrement": "Save folder",
    "À côté du fichier d'origine": "Next to the original file",
    "Choisir un dossier": "Choose a folder",
    "Réinitialiser les réglages": "Reset settings",
    "Choisir une couleur": "Choose a color",
    # --- fichiers et messages
    "Ajouter des images ou des GIF": "Add images or GIFs",
    "Images et GIF": "Images and GIFs",
    "Impossible d'ouvrir :": "Could not open:",
    "Impossible d'ouvrir {name} :\n{err}": "Could not open {name}:\n{err}",
    "Aucune image reconnue dans ce qui a été déposé.": "No supported image in what was dropped.",
    "Le modèle « {label} » demande beaucoup de mémoire (environ {need} Go conseillés) et cet ordinateur a {ram} Go "
    "de RAM.\n\nSans carte graphique compatible, l'analyse risque d'échouer ou de ralentir l'ordinateur.\n\n"
    "L'utiliser quand même ?":
        "The “{label}” model needs a lot of memory (about {need} GB recommended) and this computer has {ram} GB "
        "of RAM.\n\nWithout a compatible graphics card, the analysis may fail or slow the computer down.\n\n"
        "Use it anyway?",
    "Le modèle IA « {label} » doit être téléchargé une seule fois (environ {mb} Mo).\n\nLe télécharger maintenant ?":
        "The “{label}” AI model needs to be downloaded once (about {mb} MB).\n\nDownload it now?",
    "Préparation…": "Preparing…",
    "Annulé.": "Cancelled.",
    "Modèle IA installé.": "AI model installed.",
    "Le téléchargement du modèle a échoué :\n{err}\n\nVérifiez la connexion internet (accès à github.com).":
        "The model download failed:\n{err}\n\nCheck your internet connection (access to github.com).",
    "Erreur d'aperçu : {err}": "Preview error: {err}",
    "Enregistrement…": "Saving…",
    "✓ Enregistré : {names}": "✓ Saved: {names}",
    "✓ {n} fichiers enregistrés": "✓ {n} files saved",
    "Enregistrement annulé.": "Save cancelled.",
    "Mémoire insuffisante pour ce modèle. Essayez le modèle « Équilibré ».":
        "Not enough memory for this model. Try the “Balanced” model.",
    "Le modèle IA n'est pas installé.": "The AI model is not installed.",
    "Analyse IA…": "AI analysis…",
    "Analyse IA… image {i} / {n}": "AI analysis… frame {i} / {n}",
    "Analyse IA": "AI analysis",
    "Détection du fond…": "Detecting the background…",
    "Détourage…": "Removing the background…",
    "Détourage… image {i} / {n}": "Removing the background… frame {i} / {n}",
    "Détourage": "Removing the background",
    "Écriture": "Writing",
    "Téléchargement du modèle IA… {d} / {t} Mo": "Downloading the AI model… {d} / {t} MB",
    "Téléchargement annulé": "Download cancelled",
    "ffmpeg est introuvable (nécessaire pour l'export vidéo).": "ffmpeg not found (needed for video export).",
    "Erreur ffmpeg : ": "ffmpeg error: ",
    "Une erreur inattendue s'est produite :\n{err}\n\nDétails enregistrés dans :\n{log}":
        "An unexpected error occurred:\n{err}\n\nDetails saved to:\n{log}",
    # --- modèles
    "Ultra-rapide (U²-Net-p)": "Ultra-fast (U²-Net-p)",
    "Très rapide, contours grossiers. Pratique pour les longs GIF.": "Very fast, rough edges. Handy for long GIFs.",
    "Équilibré (ISNet)": "Balanced (ISNet)",
    "Bon compromis vitesse / qualité. Recommandé par défaut.": "Good speed / quality balance. Recommended default.",
    "Qualité (BiRefNet lite)": "Quality (BiRefNet lite)",
    "Meilleurs détails (cheveux, objets fins). Plus lent, et demande beaucoup de mémoire (environ 10 Go de RAM "
    "sans carte graphique).":
        "Finest details (hair, thin objects). Slower, and needs a lot of memory (about 10 GB of RAM without a "
        "graphics card).",
    # --- v4 : paramètres, profils, couleur unie
    "  Paramètres": "  Settings",
    "Thème, langue et performance": "Theme, language and performance",
    "Apparence": "Appearance",
    "Performance": "Performance",
    "Fermer": "Close",
    "Choisissez l'apparence de l'application.": "Choose how the app looks.",
    "Langue de l'application. Par défaut, celle de Windows.": "App language. By default, the same as Windows.",
    "Réglages propres à cet ordinateur (non enregistrés dans les profils).":
        "Settings for this computer only (not stored in profiles).",
    "Revenir à la valeur du profil": "Back to the profile value",
    " Restaurer": " Restore",
    "Remet tous les réglages aux valeurs du profil": "Puts every setting back to the profile values",
    " Enregistrer…": " Save…",
    "Enregistrer les réglages actuels comme profil": "Save the current settings as a profile",
    " Supprimer": " Delete",
    "Supprimer ce profil": "Delete this profile",
    "Profil pour les GIF": "Profile for GIFs",
    "Profil pour les images": "Profile for images",
    " (modifié)": " (modified)",
    "Par défaut": "Default",
    "Les réglages modifiés non enregistrés seront perdus.\n\nContinuer ?":
        "Unsaved setting changes will be lost.\n\nContinue?",
    "GIF animés": "animated GIFs",
    "images fixes": "still images",
    "Enregistrer le profil": "Save profile",
    "Nom du profil (réglages pour les {kind}) :": "Profile name (settings for {kind}):",
    "Le profil par défaut ne peut pas être remplacé. Choisissez un autre nom.":
        "The default profile can't be replaced. Choose another name.",
    "Le profil « {name} » existe déjà. Le remplacer ?": "The “{name}” profile already exists. Replace it?",
    "Profil « {name} » enregistré.": "“{name}” profile saved.",
    "Supprimer le profil « {name} » ?\n\nCette action est définitive.":
        "Delete the “{name}” profile?\n\nThis can't be undone.",
    "Profil « {name} » supprimé.": "“{name}” profile deleted.",
    "Couleur du fond automatique": "Automatic background color",
    "Activé : la couleur est détectée sur les bords de l'image.\nDésactivé : choisissez-la vous-même (pipette ou nuancier).":
        "On: the color is detected on the image edges.\nOff: pick it yourself (eyedropper or color picker).",
    "Choisir la couleur dans le nuancier": "Pick the color from the color picker",
    " Pipette": " Eyedropper",
    "Visez le fond dans l'aperçu puis cliquez (une loupe montre les pixels)":
        "Aim at the background in the preview, then click (a magnifier shows the pixels)",
    "GIF : fondre les bords vers une couleur": "GIF: blend edges into a color",
    "Couleur du fond de destination": "Color of the destination background",
    "Après · rendu GIF": "After · GIF output",
    # --- v5 : sélection d'objets
    "Retouche": "Touch-up",
    " Sélection d'objets": " Object selection",
    "Survolez un élément : il s'illumine. Clic dans « Après » = l'effacer, clic dans « Avant » = le remettre.":
        "Hover over an element: it lights up. Click in “After” to erase it, click in “Before” to bring it back.",
    " Pour un GIF, l'élément est repéré sur l'image affichée et la zone est appliquée à toutes les images.":
        " For a GIF, the element is detected on the frame shown and that area applies to every frame.",
    "La sélection d'objets utilise un modèle IA à télécharger une seule fois (environ {mb} Mo).\n\nLe télécharger maintenant ?":
        "Object selection uses an AI model that needs to be downloaded once (about {mb} MB).\n\nDownload it now?",
    "Analyse des objets de l'image… (quelques secondes)": "Analyzing the objects in the image… (a few seconds)",
    "Survolez un élément : clic dans « Après » pour l'effacer, dans « Avant » pour le remettre":
        "Hover over an element: click in “After” to erase it, in “Before” to bring it back",
    "Modèle de sélection d'objets installé.": "Object selection model installed.",
    "Téléchargement du modèle de sélection d'objets… {d} / {t} Mo": "Downloading the object selection model… {d} / {t} MB",
    "Élément effacé (Ctrl+Z pour annuler).": "Element erased (Ctrl+Z to undo).",
    "Élément remis (Ctrl+Z pour annuler).": "Element brought back (Ctrl+Z to undo).",
    "Pinceau : peignez sur la vue « Après ». Maj + molette : taille. Échap : désélectionner.":
        "Brush: paint on the “After” view. Shift + wheel: size. Esc: deselect.",
    # --- v6 : outils rapides, Maj pour remettre
    "Sélection d'objets : clic = effacer l'élément, Maj + clic = le remettre":
        "Object selection: click = erase the element, Shift + click = bring it back",
    "Pinceau Garder": "Keep brush",
    "Pinceau Effacer": "Erase brush",
    "  (Échap : désélectionner)": "  (Esc: deselect)",
    "Survolez un élément : il s'illumine en rouge, clic = l'effacer. Maj + clic = le remettre (vert).":
        "Hover over an element: it lights up in red, click = erase it. Shift + click = bring it back (green).",
    "Survolez un élément : clic pour l'effacer, Maj + clic pour le remettre":
        "Hover over an element: click to erase it, Shift + click to bring it back",
    # --- v7 : retouches par image
    "Image précédente (flèche gauche)": "Previous frame (left arrow)",
    "Image suivante (flèche droite)": "Next frame (right arrow)",
    "Cette image": "This frame",
    "Toutes": "All",
    "GIF : les retouches (sélection d'objets, pinceaux) s'appliquent à l'image affichée seulement, ou à toutes les images":
        "GIF: touch-ups (object selection, brushes) apply to the frame shown only, or to every frame",
    "✎ = image retouchée. {n} image(s) retouchée(s) individuellement.": "✎ = touched-up frame. {n} frame(s) touched up individually.",
    " GIF : choisissez en bas « Cette image » ou « Toutes » ; flèches gauche / droite pour changer d'image.":
        " GIF: choose “This frame” or “All” at the bottom; left / right arrows to change frame.",
    # --- v8 : vitesse, récupération des détails
    "carte graphique": "graphics card",
    "processeur": "processor",
    "{n} images analysées en {t} s ({dev}).": "{n} frames analyzed in {t} s ({dev}).",
    "Astuce : activez la carte graphique (Paramètres > Performance) pour aller plus vite.":
        "Tip: turn on the graphics card (Settings > Performance) to go faster.",
    "Récupérer les détails proches du fond": "Recover details close to the background",
    "Garde les parties dont l'IA doute (ex. une arme fine sur un fond de couleur proche)\nquand leur couleur se détache du fond autour et qu'elles touchent le sujet.":
        "Keeps parts the AI is unsure about (e.g. a thin weapon on a similar-colored background)\nwhen their color stands out from the surrounding background and they touch the subject.",
    "Carte graphique compatible détectée.": "Compatible graphics card detected.",
    "Aucune carte graphique compatible détectée : l'analyse utilise le processeur.":
        "No compatible graphics card detected: the analysis uses the processor.",
    "Sans carte graphique, plusieurs images d'un GIF sont analysées en même temps (jusqu'à {w} sur ce PC, {c} cœurs).":
        "Without a graphics card, several frames of a GIF are analyzed at the same time (up to {w} on this PC, {c} cores).",
    # --- v9 : progression de l'analyse des objets
    "Analyse des objets de l'image…": "Analyzing the objects in the image…",
    "Analyse des objets de l'image… {p} %": "Analyzing the objects in the image… {p} %",
    "— image {i} / {n}": "— frame {i} / {n}",
    "encore ~{sec} s": "about {sec} s left",
    "Analyse des objets de l'image… (première fois : durée inconnue)":
        "Analyzing the objects in the image… (first time: duration unknown)",
    "Analyse des objets de l'image… en attente": "Analyzing the objects in the image… waiting",
    "Analyse des objets : image {k} en cours, puis image {i}… {p} %":
        "Analyzing objects: frame {k} in progress, then frame {i}… {p} %",
    # --- v10 : copier-coller, rétablir
    "ou cliquez pour parcourir vos fichiers — ou collez une image (Ctrl+V)":
        "or click to browse your files — or paste an image (Ctrl+V)",
    " Copier": " Copy",
    "Copier le résultat (Ctrl+C) pour le coller ailleurs, ex. dans Google Slides.\nPour un GIF, l'image affichée est copiée.":
        "Copy the result (Ctrl+C) to paste it elsewhere, e.g. in Google Slides.\nFor a GIF, the frame shown is copied.",
    "Convertissez d'abord l'image pour pouvoir copier le résultat.": "Convert the image first to copy the result.",
    "Résultat copié : collez-le avec Ctrl+V (transparence conservée).":
        "Result copied: paste it with Ctrl+V (transparency kept).",
    "Image {i} copiée : collez-la avec Ctrl+V (transparence conservée).":
        "Frame {i} copied: paste it with Ctrl+V (transparency kept).",
    "Le presse-papiers ne contient pas d'image.": "The clipboard doesn't contain an image.",
    "Image collée. Elle sera enregistrée dans {d}.": "Image pasted. It will be saved in {d}.",
    "Affiner les bords fins": "Refine fine edges",
    "Cheveux, fourrure, fumée, herbe : le contour suit les détails de l'image.\n0 % = désactivé.":
        "Hair, fur, smoke, grass: the outline follows the details of the image.\n0 % = off.",
    # --- v10 : sélection précise, suivi
    "Suivre": "Track",
    "GIF : où s'applique une retouche (sélection d'objets, pinceaux) :\n• Cette image : l'image affichée seulement\n• Suivre : l'élément est retrouvé et retouché sur toutes les autres images, même s'il bouge\n• Toutes : la même zone sur toutes les images":
        "GIF: where a touch-up (object selection, brushes) applies:\n• This frame: the frame shown only\n• Track: the element is found and touched up on every other frame, even if it moves\n• All: the same area on every frame",
    "Sélection en cours : Entrée ou clic pour effacer, Maj + Entrée pour remettre, Échap pour abandonner.":
        "Selection in progress: Enter or click to erase, Shift + Enter to bring back, Esc to cancel.",
    "Suivi de l'élément… image {i} / {n}": "Tracking the element… frame {i} / {n}",
    "Suivi abandonné : les retouches ont changé entre-temps.": "Tracking cancelled: the touch-ups changed in the meantime.",
    "Élément suivi sur {n} image(s) suivante(s) (Ctrl+Z pour tout annuler).":
        "Element tracked on {n} following frame(s) (Ctrl+Z undoes it all).",
    "Suivi : l'élément n'a pas été retrouvé sur l'image suivante.": "Tracking: the element wasn't found on the next frame.",
    # --- v10 : images, planche, compression
    "Planche de sprites (PNG)": "Sprite sheet (PNG)",
    "Suite d'images PNG (dossier)": "PNG sequence (folder)",
    "Images de l'animation : retirer des images, garder une plage, vitesse":
        "Animation frames: remove frames, keep a range, speed",
    "Images de l'animation": "Animation frames",
    "Décochez les images à retirer de l'animation enregistrée. Le fichier d'origine n'est pas modifié.":
        "Uncheck the frames to remove from the saved animation. The original file isn't changed.",
    "Tout garder": "Keep all",
    "Tout retirer": "Remove all",
    "Inverser": "Invert",
    "Garder 1 image sur 2": "Keep every other frame",
    "Garder seulement les images": "Keep only frames",
    "à": "to",
    "Appliquer la plage": "Apply range",
    "Vitesse": "Speed",
    "Valider": "OK",
    "{k} / {n} images gardées · durée {d} s": "{k} / {n} frames kept · duration {d} s",
    "Gardez au moins une image.": "Keep at least one frame.",
    "{k} / {n} images gardées, vitesse ×{v}.": "{k} / {n} frames kept, speed ×{v}.",
    "(retirée)": "(removed)",
    "Planche : colonnes (0 = automatique)": "Sheet: columns (0 = automatic)",
    "Planche : espacement": "Sheet: spacing",
    "Planche : fichier de description JSON": "Sheet: JSON description file",
    "Position et durée de chaque image, pour un moteur de jeu ou un outil d'animation.":
        "Position and duration of each frame, for a game engine or an animation tool.",
    "Compression": "Compression",
    "Aucune": "None",
    "Légère": "Light",
    "Moyenne": "Medium",
    "Forte": "Strong",
    "Aucune : 256 couleurs, taille réelle.\nLégère : 128 couleurs.\nMoyenne : 64 couleurs, 85 % de la taille.\nForte : 32 couleurs, 70 % de la taille.":
        "None: 256 colors, full size.\nLight: 128 colors.\nMedium: 64 colors, 85 % of the size.\nStrong: 32 colors, 70 % of the size.",
    "calcul de la taille…": "estimating size…",
    "origine {size}": "original {size}",
    "Gérer les images…": "Manage frames…",
    "Enregistré : {k} images · {d} s": "Saved: {k} frames · {d} s",
    "Cliquez sur une image pour la retirer de l'animation enregistrée (ou la remettre). Le fichier d'origine n'est pas modifié.":
        "Click a frame to remove it from the saved animation (or bring it back). The original file isn't changed.",
    "retirée": "removed",
    # --- v11 : vitesse, suivi, fermeture
    "Sélection d'objets": "Object selection",
    "Rapide (recommandé)": "Fast (recommended)",
    "Analyse d'une image en 1 à 2 secondes environ.": "Analyzes a picture in about 1 to 2 seconds.",
    "Non installé : relancez Installer.bat pour l'ajouter.": "Not installed: run Installer.bat again to add it.",
    "Précise": "Precise",
    "Plus fine sur les petits détails, mais 5 à 10 fois plus lente.": "Finer on small details, but 5 to 10 times slower.",
    "Un enregistrement est en cours. Quitter quand même ?": "A file is being saved. Quit anyway?",
    "Cette image : les retouches ne s'appliquent qu'à l'image affichée.":
        "This frame: touch-ups only apply to the frame shown.",
    "Suivre : effacez ou remettez un élément sur cette image, il sera retrouvé et retouché automatiquement sur toutes les autres images. Vous pouvez enchaîner plusieurs éléments sans attendre.":
        "Track: erase or bring back an element on this frame, it is found and touched up automatically on every other frame. You can do several elements in a row without waiting.",
    "Toutes : la même zone est retouchée sur toutes les images (pour un élément immobile).":
        "All: the same area is touched up on every frame (for an element that doesn't move).",
    "Suivi de l'élément sur les autres images… {p} %": "Tracking the element on the other frames… {p} %",
    "Suivi de {n} éléments sur les autres images… {p} %": "Tracking {n} elements on the other frames… {p} %",
    "vous pouvez continuer": "you can keep going",
    "Élément suivi sur {k} / {n} autres images (Ctrl+Z pour annuler l'élément).":
        "Element tracked on {k} / {n} other frames (Ctrl+Z to undo the element).",
    "Suivi : l'élément n'a pas été retrouvé sur les autres images.":
        "Track: the element wasn't found on the other frames.",
    "Suivre : cliquez un élément pour l'effacer sur toute l'animation (Maj + clic pour le remettre). Vous pouvez en enchaîner plusieurs.":
        "Track: click an element to erase it on the whole animation (Shift + click to bring it back). You can do several in a row.",
    "Élément effacé sur cette image ; suivi sur les autres images en cours.":
        "Element erased on this frame; tracking it on the other frames.",
    "Élément remis sur cette image ; suivi sur les autres images en cours.":
        "Element brought back on this frame; tracking it on the other frames.",
    "Élément retrouvé et retouché sur {k} / {n} autres images. Non retrouvé (caché ou trop différent) sur : {lst}. Retouchez ces images en mode « Cette image » si besoin.":
        "Element found and touched up on {k} / {n} other frames. Not found (hidden or too different) on: {lst}. Touch up those frames in \"This frame\" mode if needed.",
    "Élément retrouvé et retouché sur toutes les autres images ({n}). Ctrl+Z pour annuler.":
        "Element found and touched up on every other frame ({n}). Ctrl+Z to undo.",
    "Suivi : l'élément n'a été retrouvé sur aucune autre image (seule celle-ci est retouchée).":
        "Track: the element wasn't found on any other frame (only this one is touched up).",
    "{a} à {b}": "{a} to {b}",
    "Préparation du suivi : analyse des images {k} / {n}": "Preparing tracking: analyzing frames {k} / {n}",
    "Côte à côte : avant / après": "Side by side: before / after",
    "Comparateur : faites glisser la barre": "Compare: drag the bar",
    # --- v12 : application, mises à jour
    "À propos": "About",
    "BackgroundRemover enlève le fond des images et des GIF, entièrement sur cet ordinateur.":
        "BackgroundRemover removes the background from images and GIFs, entirely on this computer.",
    "Version {v}": "Version {v}",
    "Rechercher les mises à jour au démarrage": "Check for updates at startup",
    "Une fois par jour au plus. Seule la liste des versions publiées est lue : aucune image ni information n'est envoyée.":
        "At most once a day. Only the list of published versions is read: no image or information is sent.",
    "Rechercher maintenant": "Check now",
    "Voir toutes les versions et leurs nouveautés": "See every version and what's new",
    "Version de développement : la recherche de mises à jour n'est active que dans l'application installée avec BackgroundRemover-Setup.exe.":
        "Development version: update checks only work in the app installed with BackgroundRemover-Setup.exe.",
    "  Mise à jour": "  Update",
    "Recherche en cours…": "Checking…",
    "Version {v} disponible.": "Version {v} available.",
    "Vous avez la dernière version.": "You have the latest version.",
    "Impossible de joindre le serveur des mises à jour (connexion internet ?).":
        "Can't reach the update server (internet connection?).",
    "Dernière recherche : {d}": "Last check: {d}",
    "Version {v} disponible": "Version {v} available",
    "Une nouvelle version de BackgroundRemover est disponible. Cliquez pour l'installer.":
        "A new version of BackgroundRemover is available. Click to install it.",
    "Impossible de rechercher les mises à jour :\n{err}": "Couldn't check for updates:\n{err}",
    "Une nouvelle version de BackgroundRemover est disponible : {new}\n(version installée : {cur})":
        "A new version of BackgroundRemover is available: {new}\n(installed version: {cur})",
    "Nouveautés :": "What's new:",
    "Installer maintenant": "Install now",
    "Ouvrir la page de téléchargement": "Open the download page",
    "Plus tard": "Later",
    "Ignorer cette version": "Skip this version",
    "Téléchargement de la version {v}…": "Downloading version {v}…",
    "Téléchargement de la mise à jour… {d} / {t} Mo": "Downloading the update… {d} / {t} MB",
    "Le téléchargement de la mise à jour a échoué :\n{err}": "The update download failed:\n{err}",
    "La mise à jour est prête. BackgroundRemover va se fermer pendant l'installation (environ une minute), puis se rouvrir.\n\nInstaller maintenant ?":
        "The update is ready. BackgroundRemover will close during the installation (about a minute), then reopen.\n\nInstall now?",
    "Impossible de lancer l'installation :\n{err}": "Couldn't start the installation:\n{err}",
    # --- v13 : textes sans « IA »
    'Sujet (auto)': 'Subject (auto)',
    "Sujet (auto) : trouve le sujet automatiquement.\nCouleur unie : enlève un fond d'une seule couleur (logos, visuels sur fond blanc...).": 'Subject (auto): finds the subject automatically.\nSolid color: removes a single-color background (logos, visuals on white...).',
    'Modèle de détection': 'Detection model',
    "Accélère l'analyse des images (DirectML). En cas de souci, le processeur prend le relais.": 'Speeds up image analysis (DirectML). If anything goes wrong, the processor takes over.',
    'Le modèle « {label} » doit être téléchargé une seule fois (environ {mb} Mo).\n\nLe télécharger maintenant ?': 'The “{label}” model needs to be downloaded once (about {mb} MB).\n\nDownload it now?',
    'Modèle installé.': 'Model installed.',
    "Le modèle de détection n'est pas installé.": "The detection model isn't installed.",
    'Analyse': 'Analysis',
    'Téléchargement du modèle… {d} / {t} Mo': 'Downloading the model… {d} / {t} MB',
    "La sélection d'objets utilise un modèle à télécharger une seule fois (environ {mb} Mo).\n\nLe télécharger maintenant ?": 'Object selection uses a model that needs to be downloaded once (about {mb} MB).\n\nDownload it now?',
    "Garde les parties dont la détection doute (ex. une arme fine sur un fond de couleur proche)\nquand leur couleur se détache du fond autour et qu'elles touchent le sujet.": 'Keeps parts the detection is unsure about (e.g. a thin weapon on a similar-colored background)\nwhen their color stands out from the surrounding background and they touch the subject.',
    "image {i} / {n}": "frame {i} / {n}",
    "Analyse… encore ~{m} min": "Analyzing… about {m} min left",
    "Analyse… encore ~{sec} s": "Analyzing… about {sec} s left",
    "Analyse… {sec} s (première fois avec ce modèle : durée inconnue)":
        "Analyzing… {sec} s (first time with this model: duration unknown)",
    "Qualité (BEN3)": "Quality (BEN3)",
    "Meilleurs contours et détails. Plus lent (environ 10 à 30 secondes par image sans carte graphique) et demande environ 4 Go de mémoire.":
        "Best edges and details. Slower (about 10 to 30 seconds per picture without a graphics card) and needs about 4 GB of memory.",
    # --- v14 : aperçu rapide + qualité en arrière-plan
    "Aperçu rapide": "Quick preview",
    "Aperçu rapide affiché · qualité supérieure en cours": "Quick preview shown · higher quality in progress",
    "L'analyse en qualité supérieure a échoué : l'aperçu rapide est conservé.":
        "The higher-quality analysis failed: the quick preview is kept.",
    "Qualité supérieure appliquée.": "Higher quality applied.",
    "L'analyse en qualité supérieure n'est pas terminée.": "The higher-quality analysis isn't finished.",
    "Attendre : l'enregistrement se fera tout seul dès qu'elle est finie.\nEnregistrer l'aperçu : enregistre tout de suite le résultat rapide affiché.":
        "Wait: the file will be saved automatically as soon as it's done.\nSave the preview: saves the quick result shown right now.",
    "Attendre": "Wait",
    "Enregistrer l'aperçu": "Save the preview",
    "Enregistrement dès que la qualité supérieure est prête…": "Saving as soon as the higher quality is ready…",
    "Aperçu rapide affiché : vous pouvez déjà travailler. La qualité supérieure le remplacera automatiquement.":
        "Quick preview shown: you can already work. The higher quality will replace it automatically.",
    "Analyse…": "Analyzing…",
    "Qualité supérieure en cours": "Higher quality in progress",
}
