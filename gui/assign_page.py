"""
Assign page — bulk-assign GeoServer styles to published GeoServer layers.

Left:  styles of a chosen workspace (or global styles).
Right: published layers of a chosen workspace, with their current default
       style, checkable.

Two actions:
  * Apply the selected style to every checked layer.
  * Match by name: give each checked layer the style with its same name.
"""

from html import escape as _esc

from qgis.PyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QTextEdit, QFrame, QComboBox, QLineEdit,
    QRadioButton, QButtonGroup, QSizePolicy, QMessageBox
)
from qgis.PyQt.QtCore import Qt, QSize, QThread, pyqtSignal
from qgis.PyQt.QtGui import QFont

from core.sld_exporter import log_message
from .icons import themed_icon

GLOBAL = "(global styles)"


class _ListWorker(QThread):
    """Fetch styles or layers (+ their default style) off the GUI thread."""
    ready = pyqtSignal(str, int, object)   # kind, request id, payload

    def __init__(self, api, kind, workspace, req_id):
        super().__init__()
        self._api, self._kind, self._ws, self._req = api, kind, workspace, req_id

    def run(self):
        try:
            if self._kind == "styles":
                payload = self._api.get_styles_of(self._ws)
            else:
                payload = []
                for name in self._api.get_layers_of(self._ws):
                    try:
                        current = self._api.get_layer_default_style(self._ws, name)
                    except Exception:
                        current = None
                    payload.append((name, current))
        except Exception as e:
            payload = e
        self.ready.emit(self._kind, self._req, payload)


class _AssignWorker(QThread):
    row_done = pyqtSignal(bool, str)
    done = pyqtSignal(int, int)

    def __init__(self, api, pairs, layer_ws, style_ws, as_default):
        super().__init__()
        self._api, self._pairs = api, pairs
        self._layer_ws, self._style_ws, self._as_default = layer_ws, style_ws, as_default

    def run(self):
        ok_n = err_n = 0
        for layer, style in self._pairs:
            label = (f"{self._layer_ws}:{layer} ← "
                     f"{(self._style_ws + ':') if self._style_ws else ''}{style}")
            try:
                ok, msg = self._api.assign_style_to(
                    self._layer_ws, layer, self._style_ws, style,
                    as_default=self._as_default)
            except Exception as e:
                ok, msg = False, str(e)
            if not ok:
                log_message(f"{label}: {msg}")
            ok_n += ok
            err_n += not ok
            self.row_done.emit(ok, f"{label}: {msg}")
        self.done.emit(ok_n, err_n)


class AssignPage(QWidget):
    def __init__(self, api=None):
        super().__init__()
        self.api = api
        self._req = {"styles": 0, "layers": 0}
        self._workers = set()
        self._styles = []
        self._worker = None
        self._setup_ui()
        self._setup_connections()

    def _track(self, w):
        self._workers.add(w)
        w.finished.connect(lambda: self._workers.discard(w))

    # ------------------------------------------------------------------ UI
    def _column(self, title):
        col = QVBoxLayout()
        col.setSpacing(6)
        lbl = QLabel(title)
        lbl.setProperty("role", "section")
        col.addWidget(lbl)
        return col

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        title = QLabel("Assign styles")
        title.setProperty("role", "title")
        layout.addWidget(title)
        subtitle = QLabel(
            "Pick a style on the left and the published layers on the right to "
            "assign it to — or match every checked layer with the style of its "
            "same name.")
        subtitle.setProperty("role", "subtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("card")
        card.setFrameShape(QFrame.StyledPanel)
        top = QHBoxLayout(card)
        top.setContentsMargins(12, 12, 12, 12)
        top.setSpacing(12)

        # Left: styles
        left = self._column("Styles")
        self.cmb_style_ws = QComboBox()
        left.addWidget(self.cmb_style_ws)
        self.txt_style_filter = QLineEdit()
        self.txt_style_filter.setPlaceholderText("Filter styles…")
        self.txt_style_filter.setClearButtonEnabled(True)
        left.addWidget(self.txt_style_filter)
        self.lst_styles = QListWidget()
        self.lst_styles.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        left.addWidget(self.lst_styles)
        self.lbl_styles_count = QLabel("")
        self.lbl_styles_count.setProperty("role", "subtitle")
        left.addWidget(self.lbl_styles_count)
        top.addLayout(left, stretch=1)

        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setFrameShadow(QFrame.Plain)
        sep.setProperty("role", "separator")
        top.addWidget(sep)

        # Right: layers
        right = self._column("Published layers")
        self.cmb_layer_ws = QComboBox()
        right.addWidget(self.cmb_layer_ws)
        self.txt_layer_filter = QLineEdit()
        self.txt_layer_filter.setPlaceholderText("Filter layers…")
        self.txt_layer_filter.setClearButtonEnabled(True)
        right.addWidget(self.txt_layer_filter)
        self.lst_layers = QListWidget()
        self.lst_layers.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right.addWidget(self.lst_layers)
        sel_row = QHBoxLayout()
        self.btn_select_all = QPushButton("Select all")
        self.btn_deselect_all = QPushButton("Deselect all")
        self.btn_refresh = QPushButton()
        self.btn_refresh.setIcon(themed_icon("ic_reload.svg"))
        self.btn_refresh.setIconSize(QSize(16, 16))
        self.btn_refresh.setToolTip("Reload styles and layers")
        sel_row.addWidget(self.btn_select_all)
        sel_row.addWidget(self.btn_deselect_all)
        sel_row.addStretch()
        sel_row.addWidget(self.btn_refresh)
        right.addLayout(sel_row)
        top.addLayout(right, stretch=1)
        layout.addWidget(card, stretch=1)

        # Actions
        act = QFrame()
        act.setObjectName("card")
        act.setFrameShape(QFrame.StyledPanel)
        al = QVBoxLayout(act)
        al.setContentsMargins(12, 12, 12, 12)
        al.setSpacing(8)
        as_row = QHBoxLayout()
        self.rb_default = QRadioButton("As default style")
        self.rb_alternative = QRadioButton("As alternative style")
        self.rb_default.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.rb_default)
        grp.addButton(self.rb_alternative)
        as_row.addWidget(self.rb_default)
        as_row.addWidget(self.rb_alternative)
        as_row.addStretch()
        al.addLayout(as_row)
        btn_row = QHBoxLayout()
        self.btn_match = QPushButton("  Match by name")
        self.btn_match.setToolTip(
            "Give each checked layer the style with exactly its same name "
            "(layers without one are skipped)")
        self.btn_apply = QPushButton("  Apply selected style to checked layers")
        self.btn_apply.setProperty("primary", "true")
        self.btn_apply.setMinimumHeight(38)
        self.btn_apply.setIcon(themed_icon("ic_apply.svg", "#ffffff"))
        self.btn_apply.setIconSize(QSize(16, 16))
        btn_row.addWidget(self.btn_match)
        btn_row.addWidget(self.btn_apply, stretch=1)
        al.addLayout(btn_row)
        layout.addWidget(act)

        # Log
        log = QFrame()
        log.setObjectName("card")
        log.setFrameShape(QFrame.StyledPanel)
        ll = QVBoxLayout(log)
        ll.setContentsMargins(12, 12, 12, 12)
        lbl = QLabel("Log")
        lbl.setProperty("role", "section")
        ll.addWidget(lbl)
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumHeight(100)
        self.txt_log.setFont(QFont("Consolas, Courier New", 9))
        ll.addWidget(self.txt_log)
        layout.addWidget(log)

    def _setup_connections(self):
        self.cmb_style_ws.currentTextChanged.connect(lambda _: self._load("styles"))
        self.cmb_layer_ws.currentTextChanged.connect(lambda _: self._load("layers"))
        self.txt_style_filter.textChanged.connect(self._render_styles)
        self.txt_layer_filter.textChanged.connect(self._apply_layer_filter)
        self.btn_select_all.clicked.connect(lambda: self._set_checked(Qt.Checked))
        self.btn_deselect_all.clicked.connect(lambda: self._set_checked(Qt.Unchecked))
        self.btn_refresh.clicked.connect(self._reload_all)
        self.lst_styles.currentItemChanged.connect(self._update_apply_label)
        self.lst_layers.itemChanged.connect(self._update_apply_label)
        self.btn_apply.clicked.connect(self._apply_selected)
        self.btn_match.clicked.connect(self._match_by_name)

    # ------------------------------------------------------------- api
    def set_api(self, api):
        self.api = api
        try:
            workspaces = api.get_workspaces() if api else []
        except Exception:
            workspaces = []
        for combo, extra in ((self.cmb_style_ws, [GLOBAL]), (self.cmb_layer_ws, [])):
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(workspaces + extra)
            idx = combo.findText(current)
            if idx < 0 and api is not None:
                idx = combo.findText(api.workspace or "")
            combo.setCurrentIndex(max(0, idx))
            combo.blockSignals(False)
        self._reload_all()

    def _style_ws(self):
        ws = self.cmb_style_ws.currentText()
        return None if ws == GLOBAL else ws

    def _reload_all(self):
        self._load("styles")
        self._load("layers")

    def _load(self, kind):
        if self.api is None:
            return
        ws = self._style_ws() if kind == "styles" else self.cmb_layer_ws.currentText()
        if kind == "layers" and not ws:
            return
        self._req[kind] += 1
        target = self.lst_styles if kind == "styles" else self.lst_layers
        target.clear()
        target.addItem("Loading…")
        w = _ListWorker(self.api, kind, ws, self._req[kind])
        w.ready.connect(self._on_list_ready)
        self._track(w)
        w.start()

    def _on_list_ready(self, kind, req_id, payload):
        if req_id != self._req[kind]:
            return   # a newer request for this list is on its way
        if isinstance(payload, Exception):
            self._log_error(f"Could not load {kind}: {payload}")
            payload = []
        if kind == "styles":
            self._styles = list(payload)
            self._render_styles()
        else:
            self._render_layers(payload)
        self._update_apply_label()

    # ---------------------------------------------------------- render
    def _render_styles(self, *_):
        current = self.lst_styles.currentItem().text() if self.lst_styles.currentItem() else None
        f = self.txt_style_filter.text().strip().lower()
        self.lst_styles.clear()
        for name in self._styles:
            if not f or f in name.lower():
                self.lst_styles.addItem(name)
        if current:
            items = self.lst_styles.findItems(current, Qt.MatchExactly)
            if items:
                self.lst_styles.setCurrentItem(items[0])
        self.lbl_styles_count.setText(f"{len(self._styles)} styles")

    def _render_layers(self, layers):
        checked = {self.lst_layers.item(i).data(Qt.UserRole)
                   for i in range(self.lst_layers.count())
                   if self.lst_layers.item(i).data(Qt.UserRole)
                   and self.lst_layers.item(i).checkState() == Qt.Checked}
        self.lst_layers.blockSignals(True)
        self.lst_layers.clear()
        for name, current in layers:
            item = QListWidgetItem(f"{name}    ·  {current}" if current else name)
            item.setData(Qt.UserRole, name)
            item.setToolTip(f"Default style: {current or '—'}")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if name in checked else Qt.Unchecked)
            self.lst_layers.addItem(item)
        self.lst_layers.blockSignals(False)
        self._apply_layer_filter()

    def _apply_layer_filter(self, *_):
        f = self.txt_layer_filter.text().strip().lower()
        for i in range(self.lst_layers.count()):
            it = self.lst_layers.item(i)
            it.setHidden(bool(f) and f not in it.text().lower())

    def _set_checked(self, state):
        self.lst_layers.blockSignals(True)
        for i in range(self.lst_layers.count()):
            it = self.lst_layers.item(i)
            if it.data(Qt.UserRole) and not it.isHidden():
                it.setCheckState(state)
        self.lst_layers.blockSignals(False)
        self._update_apply_label()

    def _checked_layers(self):
        return [self.lst_layers.item(i).data(Qt.UserRole)
                for i in range(self.lst_layers.count())
                if self.lst_layers.item(i).data(Qt.UserRole)
                and self.lst_layers.item(i).checkState() == Qt.Checked]

    def _update_apply_label(self, *_):
        n = len(self._checked_layers())
        style = self.lst_styles.currentItem().text() if self.lst_styles.currentItem() else None
        if style and style != "Loading…":
            self.btn_apply.setText(f"  Apply «{style}» to {n} layer(s)")
        else:
            self.btn_apply.setText("  Apply selected style to checked layers")
        self.btn_apply.setEnabled(bool(style) and style != "Loading…" and n > 0)
        self.btn_match.setEnabled(n > 0 and bool(self._styles))

    # ---------------------------------------------------------- actions
    def _apply_selected(self):
        item = self.lst_styles.currentItem()
        layers = self._checked_layers()
        if not item or not layers:
            return
        self._run([(layer, item.text()) for layer in layers])

    def _match_by_name(self):
        styles = set(self._styles)
        layers = self._checked_layers()
        pairs = [(l, l) for l in layers if l in styles]
        missing = [l for l in layers if l not in styles]
        self.txt_log.clear()
        for l in missing:
            self._log_warning(f"{l}: no style named '{l}' — skipped")
        if not pairs:
            self._log_warning("No checked layer has a style with its same name.")
            return
        self._run(pairs, clear=False)

    def _run(self, pairs, clear=True):
        if self._worker is not None:
            return
        layer_ws = self.cmb_layer_ws.currentText()
        style_ws = self._style_ws()
        if self.rb_default.isChecked():
            r = QMessageBox.question(
                self, "Assign styles",
                f"Set the default style of {len(pairs)} layer(s) in '{layer_ws}'?")
            if r != QMessageBox.Yes:
                return
        if clear:
            self.txt_log.clear()
        self._log_info(f"Assigning {len(pairs)} style(s)…")
        self.btn_apply.setEnabled(False)
        self.btn_match.setEnabled(False)
        self._worker = _AssignWorker(self.api, pairs, layer_ws, style_ws,
                                     self.rb_default.isChecked())
        self._worker.row_done.connect(
            lambda ok, msg: self._log_success(msg) if ok else self._log_error(msg))
        self._worker.done.connect(self._on_done)
        self._worker.start()

    def _on_done(self, ok_n, err_n):
        self._worker = None
        self._log_info(f"─── {ok_n} assigned, {err_n} errors ───")
        if err_n and self._style_ws():
            self._log_info("If GeoServer refused a style from another workspace, "
                           "upload it as a global style (SLD files page).")
        self._load("layers")   # show the new default styles

    # -------------------------------------------------------------- log
    def _log_success(self, m):
        self.txt_log.append(f'<span style="color: #10b981;">✓ {_esc(str(m))}</span>')

    def _log_error(self, m):
        self.txt_log.append(f'<span style="color: #ef4444;">✗ {_esc(str(m))}</span>')

    def _log_warning(self, m):
        self.txt_log.append(f'<span style="color: #f59e0b;">⚠ {_esc(str(m))}</span>')

    def _log_info(self, m):
        self.txt_log.append(f'<span style="color: #64748b;">{_esc(str(m))}</span>')
