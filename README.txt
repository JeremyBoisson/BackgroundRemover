BackgroundRemover - remove the background from images and GIFs (100% local, no limits)
=======================================================================================

INSTALL
  Run BackgroundRemover-Setup-<version>.exe (download it from the "Releases"
  page of the project on GitHub). No administrator rights needed: it installs
  for the current Windows user, with a Start menu shortcut (and a Desktop
  shortcut if you tick it). Nothing is downloaded during the installation:
  everything, the default detection models included, is in the Setup file.
  Windows may show "Windows protected your PC" the first time (the installer
  isn't signed with a paid certificate): click "More info", then "Run anyway".
  To remove it: Windows Settings > Apps > Installed apps > BackgroundRemover >
  Uninstall.
  If an older version was installed with Installer.bat, the Setup replaces it
  (the models already downloaded are kept).
  The full list of what gets installed, and why, is at the end of this file.

UPDATES
  At startup (at most once a day), the app checks the project's GitHub page
  for a newer version. If there is one, a "Version x.y.z available" button
  appears at the top right: click it to see what's new, then "Install now".
  The new Setup is downloaded, the app closes, installs the update (about a
  minute) and reopens. "Skip this version" hides that version.
  Settings > About: version number, "Check now", and an option to turn the
  automatic check off. Only the public list of versions is read: no image or
  information about you is sent.

  For the maintainers: publishing a version is explained in PUBLISHING.md.

USE
  1. Drop an image or a GIF (or several, or a whole folder) into the window.
  2. Click "Convert": the original and the result are shown.
     At the bottom: "Side by side" or "Compare" (drag the bar).
     GIFs play automatically, before and after (Space = pause).
  3. Click "Save": a "name_nobg" file is created next to the original
     ("name_sans_fond" when the app is in French), or in the folder you chose.
     The original is never modified.
     "Copy" (next to Save, or Ctrl+C) puts the result in the clipboard, with
     its transparency, to paste it into PowerPoint, Google Slides, Word...
  Ctrl+V pastes an image from the clipboard (e.g. a screenshot) as a new file;
  it is saved in Pictures\BackgroundRemover.
  "More options" (under Convert) opens every setting. Once an image is
  converted, the preview updates live when you change them.

TOUCH-UP (once the image is converted)
  The touch-up tools are in the bottom bar, left of "Side by side / Compare"
  (and also in "More options" > Touch-up):
  - Object selection (dashed-square icon): hover over an element of the
    picture, it lights up in red (like Photoshop's object selection). Click
    to erase it, in either view. Hold Shift: the highlight turns green, and
    clicking brings the element back (e.g. a piece removed by mistake).
    When an element is brought back, its edges are computed from how much
    they differ from the background around them, so no border of the old
    background comes back with it.
    The selection keeps only the piece under the cursor, fills small holes
    and follows the edges of the image, so the result has clean, smooth edges.
    More precise selection:
      - drag a rectangle around the element, then release;
      - Ctrl + click adds a point to include, Ctrl + right-click a point to
        exclude (green + / red - marks); the highlight updates live. Press
        Enter (or click) to erase, Shift + Enter to bring back, Esc to cancel.
    Each new image is analyzed once (about 1 to 2 seconds, with a progress
    bar), then hovering is instant. A slower "Precise" model can be chosen in
    Settings > Performance (downloaded on first use, about 110 MB).
  - Keep brush / Erase brush: paint by hand on the "After" view
    (Shift + mouse wheel changes the brush size).
  - Ctrl+Z undoes the last touch-up, Ctrl+Y redoes it. Esc deselects the
    current tool.

  GIFs: where a touch-up applies is chosen in the bottom bar:
  - This frame (default): only the frame shown.
  - Track: erase (or bring back) an element on the frame shown, and it is
    found and touched up automatically on every other frame, even if it
    moves. You don't have to wait: click several elements in a row; a small
    card at the top of the view shows the progress, and you can keep working.
    When you pick Track, the frames are analyzed in advance (a card shows
    "Preparing tracking"), so the tracking itself is quick.
    The element is only touched up where the app is sure it is the same
    element. Frames where it is hidden or looks too different (e.g. a very
    fast move or a turn) are left as they are, and the status line lists
    them: fix those in "This frame" mode. One Ctrl+Z undoes the element on
    every frame.
  - All: the same area on every frame (for something that doesn't move).
  Step through the frames with the
  arrows next to Play, or with the left / right arrow keys; the next frame
  is analyzed in advance. A pencil mark (✎) next to the frame number shows
  that this frame has its own touch-ups.

SETTINGS (gear button, top right)
  Appearance : Light, Dark or Same as Windows (default).
  Language   : Same as Windows (default), English or Français.
  Performance: use the graphics card for the analysis (if anything goes wrong, the
               processor takes over automatically).
               Object selection: Fast (default, about 1-2 s per picture) or
               Precise (slightly finer on small details, 5 to 10 times
               slower).
  While it analyzes, the app runs at a lower priority than your other
  programs, so the computer stays responsive. Closing the window stops
  everything immediately.

PROFILES
  "More options" starts with a profile list. Images and GIFs have separate
  profiles: the list shows the ones for the type of the current file.
  - A changed setting is highlighted, with a small reset arrow next to it that
    puts it back to the profile value.
  - Restore : puts every setting back to the profile values.
  - Save... : saves the current settings as a profile (type a name).
  - Bin icon: deletes the profile (after confirmation). The Default profile
    can't be deleted.

SLIDERS
  Use the small up/down arrows next to a value to change it step by step.
  The mouse wheel scrolls the options; to move a slider with the wheel, click
  it first (it gets highlighted), then click elsewhere or press Esc when done.

DETECTION
  - Subject (auto): finds the subject automatically (people, objects, animals...).
      Ultra-fast : very fast, rough edges (long GIFs).
      Balanced   : recommended.
      Quality    : best edges and details (BEN3). Slower: about 10 to 30 s
                   per picture without a graphics card; about 4 GB of memory.
                   To avoid waiting, a quick preview (Balanced) is shown
                   within seconds, and the Quality result replaces it by
                   itself when ready (a small card at the top shows the time
                   left). You can keep working meanwhile: settings, touch-ups.
                   Saving before it's done asks whether to wait (the file is
                   then saved automatically) or to save the preview.
    Extra models are downloaded once, when you first pick them.
  - Solid color: for logos / visuals on a white or colored background.
    "Automatic background color" is on by default (color read from the edges).
    Turn it off to choose the color yourself: color picker, or the eyedropper
    (a magnifier shows the pixels under the cursor before you click).

SPEED
  Each image (or each frame of a GIF) is analyzed once, when you click
  Convert; changing settings afterwards is instant. Frames identical to the
  previous one (common in GIFs) are only analyzed once. While it runs, a bar
  shows the progress and the estimated time left (based on the previous
  analyses with the same model; the very first time, a seconds counter).
  - With a compatible graphics card (most recent PCs), the analysis runs on
    it: Settings > Performance (turned on automatically when one is found).
  - Without one, several frames of a GIF are analyzed at the same time on the
    processor (up to 4, depending on the number of cores and the memory).
  At the end of a GIF conversion, the status line shows how long the analysis
  took and what was used.

FRAMES (GIFs)
  "Manage frames..." (under the file name) shows every frame. Click a frame
  to remove it from the saved animation (click again to bring it back), keep
  only a range, keep every other frame, or change the speed. The original
  file is not modified; the playback skips the removed frames.

USEFUL SETTINGS
  Recover details close to the background (on by default): keeps parts the
  detection is unsure about, e.g. a thin weapon on a background of similar color,
  when their color stands out from the background around them and they
  touch the subject.
  Detection threshold     : higher = removes more.
  Edge softness           : 100% = gradual edges; low = hard edges.
  Shrink / expand         : negative to remove a fringe around the subject.
  Defringe                : removes the old background's tint from the edges.
  Smoothing between frames: stops a GIF's outline from flickering.
  Refine fine edges       : follows hair, fur and thin details more closely
                            (uses the colors of the picture at the edges).
  Keep / Erase brush to fix things by hand (Ctrl+Z to undo).

FORMATS
  PNG, WebP (images) - GIF, animated WebP, APNG (animations)
  WebM VP9 and MOV ProRes 4444 with transparency (video editing).
  Sprite sheet (PNG): every frame in a grid in one transparent PNG, with a
  JSON file giving each frame's position and duration (game engines,
  animation tools). Columns and spacing are in "More options" > Saving.
  PNG sequence: one transparent PNG per frame, in a folder.
  GIF compression (above Save): None / Light / Medium / Strong reduces the
  number of colors and, for Medium and Strong, the size of the picture. The
  estimated file size is shown next to it.
  GIF has no semi-transparency (each pixel is visible or invisible). When the
  format is GIF, the "After" view shows exactly what the GIF will look like
  ("After · GIF output"). Optionally, "GIF: blend edges into a color" smooths
  the edges for one known background color (e.g. white for a white slide).
  For perfect soft edges, use animated WebP or APNG instead.

If something goes wrong, details are in %LOCALAPPDATA%\BackgroundRemover\errors.log

WHAT GETS INSTALLED, AND WHY
  Everything is installed for the current Windows user only: no administrator
  rights, no service, nothing starting with Windows, no change to the PATH,
  and no other program is modified. Internet is only used for the optional
  extra models (github.com) and the update check (api.github.com). Your
  images never leave your computer. Uninstalling removes all of it.

  In %LOCALAPPDATA%\Programs\BackgroundRemover  (the program, about 650 MB)

  BackgroundRemover.exe
    The program. It is written in Python; the .exe contains Python 3.12 and
    starts the app. Built with PyInstaller (open source).
  unins000.exe, unins000.dat
    The uninstaller (made by Inno Setup, open source).
  _internal\  (the libraries the program needs, all open source)
    - Python 3.12 runtime + Microsoft Visual C++ runtime files.
    - PySide6 / Qt 6: draws the window, buttons, sliders, preview, dialogs.
    - numpy: fast calculations on images (each image is a table of pixels).
    - Pillow: opens and saves PNG, JPG, WebP, GIF, APNG, BMP, TIFF, including
      every frame of an animation.
    - OpenCV (headless): image processing: resizing, edges, solid-color
      detection, specks and holes, brushes, motion tracking.
    - onnxruntime-directml: runs the detection models, on the processor and, through
      Microsoft DirectML, on any recent graphics card.
    - imageio-ffmpeg: contains ffmpeg.exe, only used to export WebM and MOV
      videos with transparency.
  _internal\models\  (detection models shipped with the program)
    - isnet-general-use.onnx (170 MB): "Balanced" background removal (default),
      from the open-source rembg project.
    - mobilesam-encoder.onnx (27 MB) + mobilesam-decoder-quant.onnx (5 MB):
      MobileSAM (a light version of Meta's "Segment Anything", Apache 2.0
      license, see MobileSAM-LICENSE.txt), used by Object selection and Track.

  In %LOCALAPPDATA%\BackgroundRemover  (your data)

  models\  (only if you use them; downloaded the first time you pick them)
    - u2netp.onnx (4 MB): "Ultra-fast" model.
    - ben3.onnx (414 MB): "Quality" model, BEN3 by Prama LLC (MIT license; its
      weights include Meta's DINOv3 encoder, under the DINOv3 license), from
      the rembg project.
    - vit_b-encoder-quant.onnx (95 MB) + vit_b-decoder-quant.onnx (8 MB):
      "Segment Anything", only for the "Precise" object selection.
  pasted\
    Images pasted with Ctrl+V (before they are saved).
  errors.log
    Only created if an unexpected error happens, to help find the cause.

  Outside those folders

  - Shortcuts: "BackgroundRemover" in the Start menu (and on the Desktop if
    ticked during the installation).
  - The "Installed apps" entry (Windows registry, HKEY_CURRENT_USER), so it
    can be uninstalled like any program.
  - Settings: Windows registry, HKEY_CURRENT_USER\Software\OSG\BackgroundRemover
    (theme, language, profiles, last folders, update check).
  - Temporary files in %TEMP%: the frames written during a video export
    (deleted right after), a downloaded update Setup, and a few tiny icon
    images in %TEMP%\bgremover_theme used by the interface.

  Total: about 650 MB, plus the optional models you choose to download.
