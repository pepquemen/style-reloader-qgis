<p align="center">
  <img src="assets/icons/reload.png" width="110" alt="Style Reloader for GeoServer logo"/>
</p>

<h1 align="center">Style Reloader for GeoServer</h1>

<p align="center">
  A QGIS plugin to manage, sync and publish layer styles between QGIS and GeoServer over the REST API.
</p>

<p align="center">
  <img alt="QGIS" src="https://img.shields.io/badge/QGIS-3.16%2B-589632?logo=qgis&logoColor=white">
  <img alt="GeoServer" src="https://img.shields.io/badge/GeoServer-REST%20API-2E5B8B">
  <img alt="Python" src="https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/License-GPL%20v3-blue">
</p>

---

## Overview

**Style Reloader** turns GeoServer into an organization-wide style repository that you manage
directly from QGIS. Connect to a GeoServer instance, pick a workspace, and browse, download,
apply, or publish SLD styles without leaving the map canvas.

It is built for teams that keep their cartography in GeoServer and want a fast, repeatable way
to push QGIS symbology to the server and pull server styles back into a project.

## Features

- **Connection manager** — save multiple GeoServer connections. Credentials are stored
  **encrypted** in the QGIS Authentication Manager, never in plain text.
- **Workspace selector** — switch the active workspace at runtime and work against its styles.
- **Browse styles** — list every style in a workspace, preview its SLD and its rendered legend.
- **Vector and raster layers** — publish the symbology of vector layers and of raster layers
  (single band pseudocolor, single band gray and paletted renderers).
- **Apply to layers** — apply a GeoServer style to a layer in your current project
  (vector layers; for rasters it depends on QGIS's limited SLD reader).
- **Download SLD** — save any server style to disk as an `.sld` file.
- **Publish / reload** — export QGIS layer symbology to SLD and push it to GeoServer in bulk,
  optionally assigning the uploaded style to the matching layer.
- **SLD files** — bulk-upload styles straight from `.sld` files (or a whole folder), with no
  QGIS layer needed, to the active workspace or as global styles; optionally assign them to
  layers of **any** workspace, as default or alternative style. Layers named like the style
  are matched automatically.
- **Assign styles in bulk** — styles of any workspace (or global styles) on the left,
  published layers of any workspace on the right with their current default style: apply
  one style to many layers at once, or *Match by name* to give each layer the style of its
  same name — as default or alternative style.
- **Right-click reload** — reload the style of a single layer straight from the layer tree.
- **Clear error reporting** — when QGIS can't export a style to SLD (e.g. an unsupported
  label or symbol setting) the log shows QGIS's own reason, also written to
  *View ▸ Panels ▸ Log Messages ▸ Style Reloader*; failed uploads show GeoServer's response.
- **Non-blocking UI** — legend previews and publishing run in background threads, so QGIS
  stays responsive even against slow servers or large workspaces.

## Requirements

- QGIS **3.16** or newer
- Network access to a GeoServer instance with REST enabled
- A GeoServer account with permission to read (and, for publishing, write) styles

## Installation

**From the official QGIS plugin repository (recommended)**

The plugin is published in the official QGIS plugin repository, so QGIS keeps it updated:

1. In QGIS open *Plugins ▸ Manage and Install Plugins… ▸ All*.
2. Search for **Style Reloader for GeoServer**.
3. Click *Install Plugin*.

**From a ZIP** (development versions)

1. Download this repository as a ZIP.
2. In QGIS open *Plugins ▸ Manage and Install Plugins… ▸ Install from ZIP*.
3. Select the ZIP and click *Install Plugin*.

> Don't install the same plugin both ways: QGIS would load two copies. Uninstall the
> official version from the Plugin Manager before using a ZIP or a git clone.

**Manual / git clone** (for development)

Copy (or `git clone`) the plugin folder into your QGIS profile plugins directory and enable it from the
Plugin Manager:

| OS | Path |
|----|------|
| Windows | `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\style_reloader` |
| Linux | `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/style_reloader` |
| macOS | `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/style_reloader` |

## Usage

1. Open the plugin from its toolbar button.
2. In **Connections**, add a GeoServer connection (URL, user, password) and test it.
   The first time, QGIS asks you to set a master password to unlock the encrypted
   credential store.
3. Pick a **connection** and a **workspace** from the header.
4. Use **Styles** to browse server styles, preview their SLD and legend, download them,
   or apply them to your project layers.
5. Use **Publication** to select project layers (vector or raster) and push their styles
   to GeoServer, with the option to assign each style to its layer. If a layer fails, the
   log line explains why.
6. Use **SLD files** to upload `.sld` files directly: add files or a folder, adjust the style
   names, choose whether to overwrite existing styles, and optionally pick the workspace whose
   layers should receive them. GeoServer may refuse a workspace style on a layer of another
   workspace — upload them as **global styles** when they are shared across workspaces.
7. Use **Assign** to apply existing GeoServer styles to published layers in bulk: choose the
   styles' workspace and the layers' workspace, check the layers, then *Apply «style»* or
   *Match by name*.

> **Tip:** always connect over **HTTPS**. Over plain HTTP the credentials travel using
> HTTP Basic Auth and can be intercepted; the plugin will warn you before saving an
> insecure connection.

## Project structure

```
style_reloader/
├── core/            # GeoServer REST client, SLD export, sync logic, credentials
├── gui/             # Panels, dialogs, icons and theming
├── assets/icons/    # Plugin and UI icons
├── metadata.txt     # QGIS plugin metadata
└── style_reloader.py
```

## Security

Connection credentials are stored through the **QGIS Authentication Manager**
(`QgsAuthManager`), which keeps them encrypted in the QGIS auth database behind a master
password. The plugin only persists a reference (`authcfg`) in QGIS settings — never the
password itself. Legacy connections saved in plain text by earlier versions are migrated
automatically on first run and their plain-text values removed.

## Authors

Josep Quevedo & Pau Morell — *Natural Hazards and Emergencies Observatory, Balearic Islands.*

## License

Released under the **GNU General Public License v3.0**. See [LICENSE](LICENSE) for details.
