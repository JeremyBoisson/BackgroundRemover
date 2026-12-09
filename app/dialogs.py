# -*- coding: utf-8 -*-
"""BackgroundRemover - fenêtre Paramètres (thème, langue, performance)."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem, QStackedWidget,
                               QWidget, QLabel, QPushButton, QButtonGroup, QFrame, QListView, QSpinBox,
                               QDoubleSpinBox, QAbstractItemView)

import theme as T
import i18n as I
from i18n import tr
from widgets import ThemeTile, RadioRow, ToggleRow

PAGES = (("palette", "Apparence"), ("globe", "Langue"), ("bolt", "Performance"), ("info", "À propos"))


class SettingsDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setModal(True)
        self.setMinimumSize(700, 440)
        self.setObjectName("settingsdlg")
        self._root = None
        self.page = 0
        self.rebuild()

    # ------------------------------------------------------------------
    def rebuild(self):
        """(Re)construit le contenu, p. ex. après un changement de langue."""
        self.setWindowTitle(tr("Paramètres"))
        if self._root is not None:
            self._root.deleteLater()
            self.layout().removeWidget(self._root)
        else:
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
        self._root = QWidget()
        self._root.setObjectName("root")
        self.layout().addWidget(self._root)
        lay = QHBoxLayout(self._root)
        lay.setContentsMargins(12, 12, 16, 12)
        lay.setSpacing(12)

        left = QVBoxLayout()
        left.setSpacing(8)
        title = QLabel(tr("Paramètres"))
        title.setObjectName("title")
        left.addWidget(title)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setFixedWidth(190)
        for icon, text in PAGES:
            it = QListWidgetItem(T.icon(icon, T.current.text), "  " + tr(text))
            it.setSizeHint(QSize(180, 38))
            self.nav.addItem(it)
        left.addWidget(self.nav, 1)
        lay.addLayout(left)

        right = QVBoxLayout()
        self.stack = QStackedWidget()
        self.stack.addWidget(self._page_appearance())
        self.stack.addWidget(self._page_language())
        self.stack.addWidget(self._page_performance())
        self.stack.addWidget(self._page_about())
        right.addWidget(self.stack, 1)
        foot = QHBoxLayout()
        foot.addStretch(1)
        b = QPushButton(tr("Fermer"))
        b.setMinimumWidth(110)
        b.clicked.connect(self.accept)
        foot.addWidget(b)
        right.addLayout(foot)
        lay.addLayout(right, 1)

        self.nav.currentRowChanged.connect(self._goto)
        self.nav.setCurrentRow(self.page)

    def _goto(self, i):
        self.page = max(0, i)
        self.stack.setCurrentIndex(self.page)

    def _page(self, title, subtitle):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(8, 4, 0, 0)
        v.setSpacing(6)
        t = QLabel(title)
        t.setObjectName("pagetitle")
        v.addWidget(t)
        s = QLabel(subtitle)
        s.setObjectName("secondary")
        s.setWordWrap(True)
        v.addWidget(s)
        v.addSpacing(12)
        return w, v

    def _page_appearance(self):
        w, v = self._page(tr("Thème"), tr("Choisissez l'apparence de l'application."))
        row = QHBoxLayout()
        row.setSpacing(12)
        grp = QButtonGroup(w)
        for kind, text in (("light", tr("Clair")), ("dark", tr("Sombre")), ("system", tr("Comme Windows"))):
            tile = ThemeTile(kind, text)
            tile.setChecked(self.main.theme_mode == kind)
            tile.clicked.connect(lambda _=False, k=kind: self.main.set_theme(k))
            grp.addButton(tile)
            row.addWidget(tile)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)
        return w

    def _page_language(self):
        sysname = I.LANGS[I.system_lang()]
        w, v = self._page(tr("Langue"), tr("Langue de l'application. Par défaut, celle de Windows."))
        grp = QButtonGroup(w)
        for key, text, sub in (("system", tr("Comme Windows"), sysname), ("en", "English", ""),
                               ("fr", "Français", "")):
            r = RadioRow(text, sub)
            r.setChecked(self.main.lang_mode == key)
            r.clicked.connect(lambda _=False, k=key: self._set_lang(k))
            grp.addButton(r)
            v.addWidget(r)
        v.addStretch(1)
        return w

    def _set_lang(self, key):
        old = I.LANG
        self.main.set_language(key)
        if I.LANG != old:
            self.rebuild()
            self.main.apply_titlebar_to(self)

    def _page_performance(self):
        w, v = self._page(tr("Performance"), tr("Réglages propres à cet ordinateur (non enregistrés dans les profils)."))
        card = QFrame()
        card.setObjectName("subcard")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(8, 8, 8, 8)
        self.gpu_row = ToggleRow(tr("Utiliser la carte graphique"),
                                 tr("Accélère l'IA (DirectML). En cas de souci, le processeur prend le relais."))
        self.gpu_row.set_value(self.main.gpu_on)
        self.gpu_row.toggled.connect(self.main.set_gpu)
        cv.addWidget(self.gpu_row)
        import engine as E
        cores = __import__("os").cpu_count() or 2
        state = tr("Carte graphique compatible détectée.") if self.main.gpu_detected else \
            tr("Aucune carte graphique compatible détectée : l'analyse utilise le processeur.")
        cap = QLabel(state + "\n" + tr("Sans carte graphique, plusieurs images d'un GIF sont analysées en même temps "
                                        "(jusqu'à {w} sur ce PC, {c} cœurs).",
                                        w=E.Segmenter().parallel_workers(E.DEFAULT_MODEL), c=cores))
        cap.setObjectName("caption")
        cap.setWordWrap(True)
        cap.setContentsMargins(6, 0, 6, 0)
        cv.addWidget(cap)
        v.addWidget(card)

        h = QLabel(tr("Sélection d'objets"))
        h.setObjectName("section")
        v.addSpacing(8)
        v.addWidget(h)
        grp = QButtonGroup(w)
        fast_ok = E._sam_present("fast")
        for key, text, sub in (
                ("fast", tr("Rapide (recommandé)"),
                 tr("Analyse d'une image en 1 à 2 secondes environ.") if fast_ok else
                 tr("Non installé : relancez Installer.bat pour l'ajouter.")),
                ("precise", tr("Précise"),
                 tr("Plus fine sur les petits détails, mais 5 à 10 fois plus lente."))):
            r = RadioRow(text, sub)
            r.setChecked(E.effective_sam_variant() == key)
            r.setEnabled(key != "fast" or fast_ok)
            r.clicked.connect(lambda _=False, k=key: self.main.set_sam_variant(k))
            grp.addButton(r)
            v.addWidget(r)
        v.addStretch(1)
        return w

    def _page_about(self):
        import updater as U
        w, v = self._page(tr("À propos"), tr("BackgroundRemover enlève le fond des images et des GIF, entièrement "
                                             "sur cet ordinateur."))
        ver = QLabel(tr("Version {v}", v=U.__version__))
        ver.setObjectName("section")
        v.addWidget(ver)
        card = QFrame()
        card.setObjectName("subcard")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(8, 8, 8, 8)
        if U.configured():
            self.upd_row = ToggleRow(tr("Rechercher les mises à jour au démarrage"),
                                     tr("Une fois par jour au plus. Seule la liste des versions publiées est lue : "
                                        "aucune image ni information n'est envoyée."))
            self.upd_row.set_value(self.main.update_auto)
            self.upd_row.toggled.connect(self.main.set_update_auto)
            cv.addWidget(self.upd_row)
            r = QHBoxLayout()
            r.setContentsMargins(6, 4, 6, 2)
            b = QPushButton(tr("Rechercher maintenant"))
            b.clicked.connect(lambda: self.main.check_updates(manual=True))
            r.addWidget(b)
            self.upd_status = QLabel(self.main.update_status_text())
            self.upd_status.setObjectName("secondary")
            self.upd_status.setWordWrap(True)
            r.addWidget(self.upd_status, 1)
            cv.addLayout(r)
            link = QLabel(f'<a href="{U.releases_page()}">{tr("Voir toutes les versions et leurs nouveautés")}</a>')
            link.setOpenExternalLinks(True)
            link.setContentsMargins(6, 4, 6, 0)
            cv.addWidget(link)
        else:
            lab = QLabel(tr("Version de développement : la recherche de mises à jour n'est active que dans "
                            "l'application installée avec BackgroundRemover-Setup.exe."))
            lab.setObjectName("secondary")
            lab.setWordWrap(True)
            cv.addWidget(lab)
        v.addWidget(card)
        v.addStretch(1)
        return w

    def set_update_status(self, text):
        if getattr(self, "upd_status", None) is not None:
            try:
                self.upd_status.setText(text)
            except RuntimeError:
                pass

    def refresh_icons(self):
        for i, (icon, _) in enumerate(PAGES):
            self.nav.item(i).setIcon(T.icon(icon, T.current.text))

    def showEvent(self, e):
        super().showEvent(e)
        self.main.apply_titlebar_to(self)


class FramesDialog(QDialog):
    """Gestion des images d'une animation : images gardées / retirées, plage, vitesse.
    Rien n'est supprimé du fichier d'origine : seul l'enregistrement est concerné."""

    def __init__(self, main, item):
        super().__init__(main)
        self.main, self.item = main, item
        self.setWindowTitle(tr("Images de l'animation"))
        self.setModal(True)
        self.resize(820, 600)
        n = len(item.prev_frames)
        root = QWidget()
        root.setObjectName("root")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        t = QLabel(tr("Images de l'animation"))
        t.setObjectName("title")
        v.addWidget(t)
        c = QLabel(tr("Cliquez sur une image pour la retirer de l'animation enregistrée (ou la remettre). "
                      "Le fichier d'origine n'est pas modifié."))
        c.setObjectName("secondary")
        c.setWordWrap(True)
        v.addWidget(c)

        self.grid = QListWidget()
        self.grid.setObjectName("strip")
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.setIconSize(QSize(112, 80))
        self.grid.setGridSize(QSize(132, 118))
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.ex = set(item.excluded)
        self.thumbs = []
        for i in range(n):
            pm = QPixmap.fromImage(item.before_q[i]).scaled(112, 80, Qt.AspectRatioMode.KeepAspectRatio,
                                                            Qt.TransformationMode.SmoothTransformation)
            self.thumbs.append(pm)
            self.grid.addItem(QListWidgetItem(""))
        self.grid.setCursor(Qt.CursorShape.PointingHandCursor)
        self.grid.itemClicked.connect(self._toggle)
        v.addWidget(self.grid, 1)

        r = QHBoxLayout()
        for text, fn in ((tr("Tout garder"), lambda: self._set_all(True)), (tr("Tout retirer"), lambda: self._set_all(False)),
                         (tr("Inverser"), self._invert), (tr("Garder 1 image sur 2"), self._every_other)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r.addWidget(b)
        r.addStretch(1)
        v.addLayout(r)

        r = QHBoxLayout()
        r.addWidget(QLabel(tr("Garder seulement les images")))
        self.r0 = QSpinBox()
        self.r0.setRange(1, n)
        self.r0.setValue(1)
        self.r1 = QSpinBox()
        self.r1.setRange(1, n)
        self.r1.setValue(n)
        r.addWidget(self.r0)
        r.addWidget(QLabel(tr("à")))
        r.addWidget(self.r1)
        b = QPushButton(tr("Appliquer la plage"))
        b.clicked.connect(self._range)
        r.addWidget(b)
        r.addSpacing(24)
        r.addWidget(QLabel(tr("Vitesse")))
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.25, 4.0)
        self.speed.setSingleStep(0.25)
        self.speed.setDecimals(2)
        self.speed.setSuffix(" ×")
        self.speed.setValue(item.speed)
        self.speed.valueChanged.connect(self.update_info)
        r.addWidget(self.speed)
        r.addStretch(1)
        v.addLayout(r)

        foot = QHBoxLayout()
        self.info = QLabel("")
        self.info.setObjectName("secondary")
        foot.addWidget(self.info, 1)
        b_cancel = QPushButton(tr("Annuler"))
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton(tr("Valider"))
        b_ok.setObjectName("accent")
        b_ok.clicked.connect(self.accept)
        foot.addWidget(b_cancel)
        foot.addWidget(b_ok)
        v.addLayout(foot)
        self.grid.setIconSize(QSize(116, 84))
        self._render()

    def _items(self):
        return [self.grid.item(i) for i in range(self.grid.count())]

    def _render(self):
        from PySide6.QtGui import QPainter, QPen, QColor
        acc = T.current.accent
        for i, li in enumerate(self._items()):
            src = self.thumbs[i]
            pm = QPixmap(116, 84)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            x, y = (116 - src.width()) // 2, (84 - src.height()) // 2
            gone = i in self.ex
            p.setOpacity(0.22 if gone else 1.0)
            p.drawPixmap(x, y, src)
            p.setOpacity(1.0)
            if gone:
                pen = QPen(QColor(196, 43, 28), 3)
                p.setPen(pen)
                p.drawLine(x + 30, y + 14, x + src.width() - 30, y + src.height() - 14)
                p.drawLine(x + src.width() - 30, y + 14, x + 30, y + src.height() - 14)
            else:
                p.setPen(QPen(acc, 2))
                p.drawRoundedRect(x - 1, y - 1, src.width() + 2, src.height() + 2, 3, 3)
            p.end()
            li.setIcon(QIcon(pm))
            ms = self.item.media.durations[i]
            li.setText(f"{i + 1} · " + (tr("retirée") if gone else f"{ms} ms"))
        self.update_info()

    def _toggle(self, li):
        i = self.grid.row(li)
        self.ex.symmetric_difference_update({i})
        self._render()

    def _set_all(self, on):
        self.ex = set() if on else set(range(self.grid.count()))
        self._render()

    def _invert(self):
        self.ex = set(range(self.grid.count())) - self.ex
        self._render()

    def _every_other(self):
        self.ex = {i for i in range(self.grid.count()) if i % 2}
        self._render()

    def _range(self):
        a, b = sorted((self.r0.value() - 1, self.r1.value() - 1))
        self.ex = {i for i in range(self.grid.count()) if not a <= i <= b}
        self._render()

    def excluded(self):
        return set(self.ex)

    def update_info(self, *_):
        ex = self.excluded()
        n = len(self._items())
        kept = [i for i in range(n) if i not in ex]
        dur = sum(max(20, round(self.item.media.durations[i] / self.speed.value())) for i in kept) / 1000
        self.info.setText(tr("{k} / {n} images gardées · durée {d} s", k=len(kept), n=n, d=I.decimal(dur)))

    def showEvent(self, e):
        super().showEvent(e)
        self.main.apply_titlebar_to(self)
