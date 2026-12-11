Adds a **Spreadsheets** smart button to the form view of any model enabled in
*Settings > Spreadsheet*, to create and open OCA spreadsheets linked to each document.

* Enable/disable globally and pick the models in Settings; no view XML per model.
* Optional template per model, plus default editor and reader groups
  (*Templates and sharing*).
* Linked spreadsheets show their document and a button back to it.
* Includes two fixes for spreadsheet_oca 18.0, to remove once fixed upstream:
  * `static/src/spreadsheet/legacy_dropdown_fix.xml`: collapsed breadcrumbs and the
    small-screen view switcher used the Odoo 17 Dropdown API (OwlError in debug mode).
  * `static/src/spreadsheet/renderer_session_fix.esm.js`: an editor destroyed without
    leaving its collaborative session raised "Component is destroyed" and kept
    receiving bus messages.
