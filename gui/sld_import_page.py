"""
SLD files page — upload styles straight from .sld files (no QGIS layer
needed) to a GeoServer workspace, or as global styles, and optionally assign
them to layers of any workspace.
"""

import os
import re
from html import escape as _esc

from qgis.PyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QTableWidget,
    QTableWidgetItem, QHeaderView, QPushButton, QCheckBox, QLabel, QTextEdit,
    QFrame, QComboBox, QRadioButton, QButtonGroup, QFileDialog,
    QAbstractItemView, QSizePolicy
)
from qgis.PyQt.QtCore import Qt, QSize, QThread, QSettings, pyqtSignal
from qgis.PyQt.QtGui import QFont

from core.sld_exporter import SLDExporter, log_message
from .icons import themed_icon

_SETTINGS = "StyleReloader/sld_import"
NO_LAYER = "— don't assign —"

COL_FILE, COL_STYLE, COL_LAYER = 0, 1, 2


def style_name_from_file(path):
    """File name -> valid GeoServer style name (letters, digits, _ - .)."""
    base = os.path.splitext(os.path.basename(path))[0].strip()
    base = re.sub(r"\s+", "_", base)
    base = re.sub(r"[^A-Za-z0-9_.\-]", "", base)
    return base or "style"


def read_sld(path):
    """Return the SLD text, or raise ValueError with a readable reason."""
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if "StyledLayerDescriptor" not in text:
        raise ValueError("not an SLD file (no <StyledLayerDescriptor>)")
    return text


class _UploadWorker(QThread):
    """Upload + assign off the GUI thread."""
    row_done = pyqtSignal(str, str, str)   # status, label, message
    done = pyqtSignal(dict)

    def __init__(self, api, jobs, style_ws, overwrite, layer_ws, as_default):
        super().__init__()
        self._api = api
        self._jobs = jobs
        self._style_ws = style_ws          # None = global
        self._overwrite = overwrite
        self._layer_ws = layer_ws          # None = don't assign
        self._as_default = as_default

    def run(self):
        summary = {"ok": 0, "skipped": 0, "errors": 0}
        target = f"{self._style_ws}:" if self._style_ws else "global:"
        for job in self._jobs:
            label = f"{os.path.basename(job['path'])} → {target}{job['style']}"
            try:
                sld = read_sld(job["path"])
                _, content_type = SLDExporter.detect_sld_version(sld)
                ok, action, resp = self._api.upload_style_to(
                    self._style_ws, job["style"], sld, content_type,
                    overwrite=self._overwrite)
                if not ok:
                    text = (getattr(resp, "text", "") or "").strip()[:300]
                    code = getattr(resp, "status_code", "?")
                    msg = f"upload failed: HTTP {code}" + (f" — {text}" if text else "")
                    log_message(f"{label}: {msg}")
                    self.row_done.emit("error", label, msg)
                    summary["errors"] += 1
                    continue

                msg = action
                status = "skipped" if action.startswith("skipped") else "success"
                if self._layer_ws and job.get("layer"):
                    a_ok, a_msg = self._api.assign_style_to(
                        self._layer_ws, job["layer"], self._style_ws, job["style"],
                        as_default=self._as_default)
                    msg += f"; {self._layer_ws}:{job['layer']} — {a_msg}"
                    if not a_ok:
                        status = "error"
                        log_message(f"{label}: assign failed — {a_msg}")
                self.row_done.emit(status, label, msg)
                summary["errors" if status == "error" else
                        "skipped" if status == "skipped" else "ok"] += 1
            except Exception as e:
                log_message(f"{label}: {e}")
                self.row_done.emit("error", label, str(e))
                summary["errors"] += 1
        self.done.emit(summary)


class SldImportPage(QWidget):
    """Bulk-upload .sld files and assign them to layers of any workspace."""

    def __init__(self, api=None):
        super().__init__()
        self.api = api
        self._worker = None
        self._layers_cache = {}   # {workspace: [layer names]}
        self._setup_ui()
        self._setup_connections()

    # ------------------------------------------------------------------ UI
    def _card(self, title):
        card = QFrame()
        card.setObjectName("card")
        card.setFrameShape(QFrame.StyledPanel)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)
        lbl = QLabel(title)
        lbl.setProperty("role", "section")
        lay.addWidget(lbl)
        return card, lay

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        title = QLabel("SLD files")
        title.setProperty("role", "title")
        layout.addWidget(title)
        subtitle = QLabel(
            "Upload styles straight from .sld files — no QGIS layer needed — to the "
            "workspace selected above, and optionally assign them to layers of any "
            "workspace.")
        subtitle.setProperty("role", "subtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        # ── Files card ───────────────────────────────────
        files_card, files_layout = self._card("Files")
        self.tbl = QTableWidget(0, 3)
        self.tbl.setHorizontalHeaderLabels(["File", "Style name", "Assign to layer"])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setEditTriggers(QAbstractItemView.DoubleClicked
                                 | QAbstractItemView.EditKeyPressed
                                 | QAbstractItemView.SelectedClicked)
        hdr = self.tbl.horizontalHeader()
        hdr.setSectionResizeMode(COL_FILE, QHeaderView.Stretch)
        hdr.setSectionResizeMode(COL_STYLE, QHeaderView.Interactive)
        hdr.setSectionResizeMode(COL_LAYER, QHeaderView.Interactive)
        self.tbl.setColumnWidth(COL_STYLE, 180)
        self.tbl.setColumnWidth(COL_LAYER, 200)
        self.tbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.tbl.setMinimumHeight(150)
        files_layout.addWidget(self.tbl)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_add_files = QPushButton("  Add files…")
        self.btn_add_files.setIcon(themed_icon("ic_add.svg"))
        self.btn_add_files.setIconSize(QSize(16, 16))
        self.btn_add_folder = QPushButton("Add folder…")
        self.btn_remove = QPushButton("  Remove")
        self.btn_remove.setIcon(themed_icon("ic_delete.svg"))
        self.btn_remove.setIconSize(QSize(16, 16))
        self.btn_remove.setProperty("danger", "true")
        self.btn_select_all = QPushButton("Select all")
        self.btn_deselect_all = QPushButton("Deselect all")
        for b in (self.btn_add_files, self.btn_add_folder, self.btn_remove):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(self.btn_select_all)
        row.addWidget(self.btn_deselect_all)
        files_layout.addLayout(row)
        layout.addWidget(files_card, stretch=1)

        # ── Options card ─────────────────────────────────
        opt_card, opt_layout = self._card("Options")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.lbl_target = QLabel("Styles go to workspace: —")
        grid.addWidget(self.lbl_target, 0, 0, 1, 3)
        flags = QHBoxLayout()
        self.chk_global = QCheckBox("Upload as global styles")
        self.chk_global.setToolTip(
            "Global styles have no workspace and can be used by layers of every "
            "workspace. Use them for styles shared across workspaces.")
        self.chk_overwrite = QCheckBox("Overwrite existing styles")
        self.chk_overwrite.setChecked(True)
        flags.addWidget(self.chk_global)
        flags.addSpacing(16)
        flags.addWidget(self.chk_overwrite)
        flags.addStretch()
        grid.addLayout(flags, 1, 0, 1, 3)

        self.chk_assign = QCheckBox("Assign to layers of workspace:")
        grid.addWidget(self.chk_assign, 2, 0)
        self.cmb_layer_ws = QComboBox()
        self.cmb_layer_ws.setMinimumWidth(180)
        grid.addWidget(self.cmb_layer_ws, 2, 1)
        grid.setColumnStretch(2, 1)

        self.rb_default = QRadioButton("as default style")
        self.rb_alternative = QRadioButton("as alternative style")
        self.rb_default.setChecked(True)
        self._as_group = QButtonGroup(self)
        self._as_group.addButton(self.rb_default)
        self._as_group.addButton(self.rb_alternative)
        as_row = QHBoxLayout()
        as_row.addSpacing(24)
        as_row.addWidget(self.rb_default)
        as_row.addWidget(self.rb_alternative)
        as_row.addStretch()
        grid.addLayout(as_row, 3, 0, 1, 3)
        self.chk_assign.setToolTip(
            "Layers named like the style are matched automatically; change the "
            "'Assign to layer' column to pick another.\nGeoServer may refuse a "
            "workspace style on a layer of another workspace — use global styles "
            "for styles shared across workspaces.")
        opt_layout.addLayout(grid)

        self.btn_upload = QPushButton("  Upload SLD files")
        self.btn_upload.setProperty("primary", "true")
        self.btn_upload.setMinimumHeight(38)
        self.btn_upload.setIcon(themed_icon("ic_reload.svg", "#ffffff"))
        self.btn_upload.setIconSize(QSize(16, 16))
        opt_layout.addWidget(self.btn_upload)
        layout.addWidget(opt_card)

        # ── Log card ─────────────────────────────────────
        log_card, log_layout = self._card("Log")
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumHeight(100)
        self.txt_log.setFont(QFont("Consolas, Courier New", 9))
        log_layout.addWidget(self.txt_log)
        layout.addWidget(log_card)

        self._update_assign_state()

    def _setup_connections(self):
        self.btn_add_files.clicked.connect(self._add_files)
        self.btn_add_folder.clicked.connect(self._add_folder)
        self.btn_remove.clicked.connect(self._remove_selected)
        self.btn_select_all.clicked.connect(lambda: self._set_all(Qt.Checked))
        self.btn_deselect_all.clicked.connect(lambda: self._set_all(Qt.Unchecked))
        self.btn_upload.clicked.connect(self._on_upload)
        self.chk_assign.toggled.connect(self._update_assign_state)
        self.chk_global.toggled.connect(self._update_target_label)
        self.cmb_layer_ws.currentTextChanged.connect(self._on_layer_ws_changed)
        self.tbl.itemChanged.connect(self._on_item_changed)

    # ------------------------------------------------------------- api
    def set_api(self, api):
        """Called by the main panel when the connection/workspace changes."""
        if api is not self.api:
            self._layers_cache = {}
        self.api = api
        self._update_target_label()
        current = self.cmb_layer_ws.currentText()
        self.cmb_layer_ws.blockSignals(True)
        self.cmb_layer_ws.clear()
        try:
            workspaces = api.get_workspaces() if api else []
        except Exception:
            workspaces = []
        self.cmb_layer_ws.addItems(workspaces)
        idx = self.cmb_layer_ws.findText(current)
        if idx < 0 and api is not None:
            idx = self.cmb_layer_ws.findText(api.workspace or "")
        self.cmb_layer_ws.setCurrentIndex(max(0, idx))
        self.cmb_layer_ws.blockSignals(False)
        self._refresh_layer_combos()

    def _style_workspace(self):
        if self.chk_global.isChecked():
            return None
        return self.api.workspace if self.api else None

    def _update_target_label(self, *_):
        if self.chk_global.isChecked():
            self.lbl_target.setText("Styles go to: <b>global styles</b> (no workspace)")
        else:
            ws = self.api.workspace if self.api and self.api.workspace else "—"
            self.lbl_target.setText(f"Styles go to workspace: <b>{_esc(ws)}</b>")

    # ------------------------------------------------------------ files
    def _last_dir(self):
        return QSettings().value(f"{_SETTINGS}/last_dir", "") or ""

    def _remember_dir(self, path):
        QSettings().setValue(f"{_SETTINGS}/last_dir", path)

    def _add_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Add SLD files", self._last_dir(), "SLD styles (*.sld);;All files (*)")
        if files:
            self._remember_dir(os.path.dirname(files[0]))
            self._add_paths(files)

    def _add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Add every .sld in a folder",
                                                  self._last_dir())
        if not folder:
            return
        self._remember_dir(folder)
        paths = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
                 if f.lower().endswith(".sld")]
        if not paths:
            self._log_warning(f"No .sld files in {folder}")
            return
        self._add_paths(paths)

    def _existing_paths(self):
        return {self.tbl.item(r, COL_FILE).data(Qt.UserRole)
                for r in range(self.tbl.rowCount())}

    def _add_paths(self, paths):
        existing = self._existing_paths()
        self.tbl.blockSignals(True)
        for path in paths:
            if path in existing:
                continue
            row = self.tbl.rowCount()
            self.tbl.insertRow(row)
            f_item = QTableWidgetItem(os.path.basename(path))
            f_item.setData(Qt.UserRole, path)
            f_item.setToolTip(path)
            f_item.setFlags((f_item.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsEditable)
            f_item.setCheckState(Qt.Checked)
            self.tbl.setItem(row, COL_FILE, f_item)
            s_item = QTableWidgetItem(style_name_from_file(path))
            s_item.setToolTip("Double-click to rename the style")
            self.tbl.setItem(row, COL_STYLE, s_item)
            combo = QComboBox()
            self.tbl.setCellWidget(row, COL_LAYER, combo)
        self.tbl.blockSignals(False)
        self._refresh_layer_combos()

    def _remove_selected(self):
        rows = sorted({i.row() for i in self.tbl.selectedIndexes()}, reverse=True)
        for r in rows:
            self.tbl.removeRow(r)

    def _set_all(self, state):
        self.tbl.blockSignals(True)
        for r in range(self.tbl.rowCount()):
            self.tbl.item(r, COL_FILE).setCheckState(state)
        self.tbl.blockSignals(False)

    def _on_item_changed(self, item):
        if item.column() == COL_STYLE:
            clean = style_name_from_file(item.text() + ".sld")
            if clean != item.text():
                self.tbl.blockSignals(True)
                item.setText(clean)
                self.tbl.blockSignals(False)
            self._auto_match_row(item.row(), only_if_unset=True)

    # ----------------------------------------------------------- layers
    def _update_assign_state(self, *_):
        on = self.chk_assign.isChecked()
        for w in (self.cmb_layer_ws, self.rb_default, self.rb_alternative):
            w.setEnabled(on)
        self.tbl.setColumnHidden(COL_LAYER, not on)
        if on:
            self._refresh_layer_combos()

    def _on_layer_ws_changed(self, _ws):
        self._refresh_layer_combos(reset=True)

    def _layers_of(self, ws):
        if not ws or not self.api:
            return []
        if ws not in self._layers_cache:
            try:
                self._layers_cache[ws] = self.api.get_layers_of(ws)
            except Exception as e:
                self._log_error(f"Could not list layers of {ws}: {e}")
                self._layers_cache[ws] = []
        return self._layers_cache[ws]

    def _refresh_layer_combos(self, reset=False):
        if not self.chk_assign.isChecked():
            return
        layers = self._layers_of(self.cmb_layer_ws.currentText())
        for r in range(self.tbl.rowCount()):
            combo = self.tbl.cellWidget(r, COL_LAYER)
            if combo is None:
                continue
            keep = None if reset else combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(NO_LAYER)
            combo.addItems(layers)
            combo.blockSignals(False)
            if keep and keep != NO_LAYER and combo.findText(keep) >= 0:
                combo.setCurrentIndex(combo.findText(keep))
            else:
                self._auto_match_row(r)

    def _auto_match_row(self, row, only_if_unset=False):
        combo = self.tbl.cellWidget(row, COL_LAYER)
        s_item = self.tbl.item(row, COL_STYLE)
        if combo is None or s_item is None:
            return
        if only_if_unset and combo.currentText() != NO_LAYER:
            return
        idx = combo.findText(s_item.text())
        combo.setCurrentIndex(idx if idx >= 0 else 0)

    # ----------------------------------------------------------- upload
    def _on_upload(self):
        self.txt_log.clear()
        if self.api is None:
            self._log_error("Not connected. Pick a connection in the header.")
            return
        style_ws = self._style_workspace()
        if style_ws is None and not self.chk_global.isChecked():
            self._log_error("Pick a target workspace in the header.")
            return
        assign = self.chk_assign.isChecked()
        layer_ws = self.cmb_layer_ws.currentText() if assign else None

        jobs, names = [], set()
        for r in range(self.tbl.rowCount()):
            f_item = self.tbl.item(r, COL_FILE)
            if f_item.checkState() != Qt.Checked:
                continue
            style = self.tbl.item(r, COL_STYLE).text().strip()
            if not style:
                self._log_error(f"{f_item.text()}: empty style name")
                return
            if style in names:
                self._log_error(f"Two files would create the same style '{style}'")
                return
            names.add(style)
            layer = None
            if assign:
                combo = self.tbl.cellWidget(r, COL_LAYER)
                if combo is not None and combo.currentText() != NO_LAYER:
                    layer = combo.currentText()
            jobs.append({"path": f_item.data(Qt.UserRole), "style": style, "layer": layer})

        if not jobs:
            self._log_warning("No files checked.")
            return

        self.btn_upload.setEnabled(False)
        self._log_info(f"Uploading {len(jobs)} style(s)…")
        self._worker = _UploadWorker(self.api, jobs, style_ws,
                                     self.chk_overwrite.isChecked(), layer_ws,
                                     self.rb_default.isChecked())
        self._worker.row_done.connect(self._on_row_done)
        self._worker.done.connect(self._on_done)
        self._worker.start()

    def _on_row_done(self, status, label, message):
        text = f"{label}: {message}"
        if status == "success":
            self._log_success(text)
        elif status == "skipped":
            self._log_warning(text)
        else:
            self._log_error(text)

    def _on_done(self, summary):
        self.btn_upload.setEnabled(True)
        self._log_info(
            f"─── {summary['ok']} uploaded, {summary['skipped']} skipped, "
            f"{summary['errors']} errors ───")
        self._worker = None

    # -------------------------------------------------------------- log
    def _log_success(self, message):
        self.txt_log.append(f'<span style="color: #10b981;">✓ {_esc(str(message))}</span>')

    def _log_error(self, message):
        self.txt_log.append(f'<span style="color: #ef4444;">✗ {_esc(str(message))}</span>')

    def _log_warning(self, message):
        self.txt_log.append(f'<span style="color: #f59e0b;">⚠ {_esc(str(message))}</span>')

    def _log_info(self, message):
        self.txt_log.append(f'<span style="color: #64748b;">{_esc(str(message))}</span>')
