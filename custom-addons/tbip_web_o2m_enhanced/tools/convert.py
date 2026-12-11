"""Build the standalone tbip_web_o2m_enhanced sources from the original
web_o2m_enhanced module (LGPL-3, by Meisanqo): its widget classes become mixins
that can wrap any X2ManyField / ListRenderer subclass (custom widgets
included), and every module-specific name is moved to tbip_web_o2m_enhanced.

usage: python3 -I convert.py <web_o2m_enhanced dir> <tbip_web_o2m_enhanced dir>
"""
import pathlib
import sys

vendor = pathlib.Path(sys.argv[1])
src = vendor / "static/src/fields"
module = pathlib.Path(sys.argv[2])
out = module / "static/src"
out.mkdir(parents=True, exist_ok=True)


def rename_all(text, old, new, label):
    if old not in text:
        sys.exit(f"anchor '{label}' not found")
    return text.replace(old, new)


def sub(text, old, new, label):
    count = text.count(old)
    if count != 1:
        sys.exit(f"anchor '{label}' found {count} times (expected 1)")
    return text.replace(old, new)


# ---------------------------------------------------------------- JS
js = (src / "o2m_enhanced_field.js").read_text()

js = sub(js, '''import { registry } from "@web/core/registry";
''', '''// Based on web_o2m_enhanced by Meisanqo (LGPL-3), converted by
// tools/convert.py: the widget classes are now mixins
// (enhanceListRenderer / enhanceX2ManyField) so they can extend any x2many
// widget, custom ones included. See auto_enhance.js.
import { registry } from "@web/core/registry";
import { CheckBox } from "@web/core/checkbox/checkbox";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
''', "imports")

# Field types enhanced automatically (explicit widget="one2many_enhanced"
# always works, many2many included).
js = sub(js, '''const CLOSE_ANIMATION_MS = 180;''', '''const CLOSE_ANIMATION_MS = 180;
// Field types that get the toolbar automatically. Add "many2many" to also
// cover many2many fields rendered as a list.
export const O2M_AUTO_FIELD_TYPES = ["one2many"];

function withO2mFilterProp(props) {
    if (Array.isArray(props)) {
        return props.includes("o2mFilter?") ? props : [...props, "o2mFilter?"];
    }
    if (props && typeof props === "object") {
        return { ...props, o2mFilter: { type: Object, optional: true } };
    }
    return props; // no props validation on the base class
}''', "constants")

# --- ListRenderer -> mixin
js = sub(js, '''export class EnhancedListRenderer extends ListRenderer {
    static template = "web_o2m_enhanced.EnhancedListRenderer";
    static rowsTemplate = "web_o2m_enhanced.EnhancedListRenderer.Rows";
    static recordRowTemplate = "web_o2m_enhanced.EnhancedListRenderer.RecordRow";
    static props = [...ListRenderer.props, "o2mFilter?"];
''', '''const enhancedRenderers = new WeakMap();

/**
 * Returns `Base` (ListRenderer or any subclass of it) extended with the
 * enhanced-table features. The templates are inherited in extension mode, so
 * the base class keeps its own (possibly custom) templates.
 */
export function enhanceListRenderer(Base) {
    if (Base.o2mEnhancedRenderer) {
        return Base;
    }
    if (!enhancedRenderers.has(Base)) {
        enhancedRenderers.set(Base, makeEnhancedListRenderer(Base));
    }
    return enhancedRenderers.get(Base);
}

const makeEnhancedListRenderer = (Base) => class EnhancedListRenderer extends Base {
    static o2mEnhancedRenderer = true;
    static components = { ...Base.components, CheckBox, Dropdown, DropdownItem };
    static props = withO2mFilterProp(Base.props);
''', "renderer header")

js = sub(js, '''    /** The records displayed by the Rows template (filtered/tree + client-side paged). */''', '''    /**
     * The `list` the Rows template iterates: the same list, with `records`
     * replaced by the filtered/tree/paged records. Done with a t-set instead
     * of rewriting the template's t-foreach, so that other templates that
     * inherit web.ListRenderer.Rows (e.g. project) keep matching it.
     */
    o2mRowsList(list) {
        if (!this.props.o2mFilter || list !== this.props.list || list.isGrouped) {
            return list;
        }
        const records = this.filteredRecords;
        if (records === list.records) {
            return list;
        }
        return Object.create(list, { records: { value: records } });
    }

    /** The records displayed by the Rows template (filtered/tree + client-side paged). */''', "rows list")

js = sub(js, '''            await this.props.o2mFilter?.importFile(file);
        }
    }

    onFilterKeydown(ev) {
        if (ev.key === "Escape") {
            ev.stopPropagation();
            this.onToggleFilter();
        }
    }
}
''', '''            await this.props.o2mFilter?.importFile(file);
        }
    }

    onFilterKeydown(ev) {
        if (ev.key === "Escape") {
            ev.stopPropagation();
            this.onToggleFilter();
        }
    }
};

export const EnhancedListRenderer = enhanceListRenderer(ListRenderer);
''', "renderer end")

# --- X2ManyField -> mixin
js = sub(js, '''export class EnhancedOne2ManyField extends X2ManyField {
    static template = "web_o2m_enhanced.EnhancedOne2ManyField";
    static components = {
        ...X2ManyField.components,
        ListRenderer: EnhancedListRenderer,
    };
''', '''const enhancedFields = new WeakMap();

/**
 * Returns `Base` (X2ManyField or any subclass of it, e.g. a custom x2many
 * widget) extended with the enhanced-table features. The base class keeps its
 * template and its own ListRenderer, which is enhanced the same way.
 */
export function enhanceX2ManyField(Base, { explicit = false } = {}) {
    if (explicit) {
        return makeEnhancedX2ManyField(Base, true);
    }
    if (Base.o2mEnhanced) {
        return Base;
    }
    if (!enhancedFields.has(Base)) {
        enhancedFields.set(Base, makeEnhancedX2ManyField(Base, false));
    }
    return enhancedFields.get(Base);
}

const makeEnhancedX2ManyField = (Base, explicit) => class EnhancedOne2ManyField extends Base {
    static o2mEnhanced = true;
    // widget="one2many_enhanced": always on (one2many and many2many).
    static o2mExplicit = explicit;
    static components = {
        ...Base.components,
        ListRenderer: enhanceListRenderer(Base.components?.ListRenderer || ListRenderer),
    };
''', "field header")

js = sub(js, '''    /** Per-view widget options, from the field tag's options="{...}" dict. */''', '''    /**
     * Whether the toolbar is active on this field. Auto-enhanced widgets only
     * enable it on list-mode fields of the configured types; any field can
     * opt out with options="{'o2m_enhanced': False}".
     */
    get o2mEnabled() {
        if (this.props.viewMode !== "list") {
            return false;
        }
        if (this.constructor.o2mExplicit) {
            return true;
        }
        if (this.o2mOptions.o2m_enhanced === false) {
            return false;
        }
        const field = this.props.record.fields[this.props.name];
        return O2M_AUTO_FIELD_TYPES.includes(field?.type);
    }

    /** Per-view widget options, from the field tag's options="{...}" dict. */''', "enabled getter")

js = sub(js, '''            if (
                this.o2mOptions.default_open &&''', '''            if (
                this.o2mEnabled &&
                this.o2mOptions.default_open &&''', "default_open")

js = sub(js, '''    get canCreate() {
        return (''', '''    get canCreate() {
        // Keep a custom widget's own definition when it has one.
        const own = super.canCreate;
        if (own !== undefined) {
            return own;
        }
        return (''', "canCreate")

js = sub(js, '''        const props = super.rendererProps;
''', '''        const props = super.rendererProps;
        if (!this.o2mEnabled) {
            return props;
        }
''', "rendererProps")

js = sub(js, '''registry.category("fields").add("one2many_enhanced", {''', '''export const EnhancedOne2ManyField = enhanceX2ManyField(X2ManyField, { explicit: true });

registry.category("fields").add("one2many_enhanced", {''', "registration")

# --- Spreadsheet / bulk-edit columns: each field once, visible ones only.
# A list may declare the same field twice (e.g. sale.order.line's
# is_downpayment, from inherited views), which crashed the bulk edit dialog
# with "duplicate key in t-foreach". Hidden technical columns
# (column_invisible) are left out too, as they are not shown in the list.
js = sub(js, """import { getFormattedValue } from "@web/views/utils";
""", """import { getFormattedValue } from "@web/views/utils";
import { evaluateBooleanExpr } from "@web/core/py_js/py";
""", "py import")
js = sub(js, """    /** Columns worth putting in a spreadsheet (everything but the drag handle). */
    get o2mSpreadsheetColumns() {
        return this.o2mFilterColumns.filter((c) => c.widget !== "handle");
    }""", """    /**
     * Columns worth putting in a spreadsheet or the bulk edit dialog: the
     * field columns shown in the list (no drag handle, no column_invisible
     * ones), each field once -- a list may declare the same field twice.
     */
    get o2mSpreadsheetColumns() {
        const seen = new Set();
        const evalContext = this.list.evalContext;
        return this.o2mFilterColumns.filter((c) => {
            if (c.widget === "handle" || seen.has(c.name)) {
                return false;
            }
            if (c.column_invisible && evaluateBooleanExpr(c.column_invisible, evalContext)) {
                return false;
            }
            seen.add(c.name);
            return true;
        });
    }""", "spreadsheet columns")

# --- Group restriction: the toolbar is only for users in
# tbip_web_o2m_enhanced.group_o2m_enhanced_user (flag set by ir_http.py).
# This also covers explicit widget="one2many_enhanced" fields.
js = sub(js, """import { user } from "@web/core/user";
""", """import { user } from "@web/core/user";
import { session } from "@web/session";
""", "session import")
js = sub(js, """    get o2mEnabled() {
        if (this.props.viewMode !== "list") {""", """    get o2mEnabled() {
        if (!session.o2m_enhanced_allowed) {
            return false;
        }
        if (this.props.viewMode !== "list") {""", "group gate")

# --- Export only the selected lines when some are selected.
js = sub(js, """        const filterActive = this.o2mFilterState.active;
        await this._o2mLoadAllRows();
        try {
            const records =
                filterActive && this.o2mNeedleEntries.length
                    ? this.o2mFilteredRecords
                    : list.records;""", """        const filterActive = this.o2mFilterState.active;
        // With lines selected, export just those (in list order).
        const selected = list.records.filter((record) => record.selected);
        if (!selected.length) {
            await this._o2mLoadAllRows();
        }
        try {
            const records = selected.length
                ? selected
                : filterActive && this.o2mNeedleEntries.length
                ? this.o2mFilteredRecords
                : list.records;""", "export selected")
js = sub(js, """            if (list.count > list.records.length) {
                this.o2mNotification.add(
                    _t("Only the first %s records were exported.", FULL_LOAD_LIMIT),""", """            if (!selected.length && list.count > list.records.length) {
                this.o2mNotification.add(
                    _t("Only the first %s records were exported.", FULL_LOAD_LIMIT),""", "export warning")

# --- Delete the selected lines (toolbar button). Goes through the renderer's
# own onDeleteRecord -- the row trash icon's handler -- so custom widgets keep
# their delete logic (e.g. sale combo lines), and skips lines whose trash
# icon the widget hides (e.g. sale combo item lines).
js = sub(js, """import { evaluateBooleanExpr } from "@web/core/py_js/py";
""", """import { evaluateBooleanExpr } from "@web/core/py_js/py";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
""", "confirm import")
js = sub(js, """        this.datetimePickerService = useService("datetime_picker");
""", """        this.datetimePickerService = useService("datetime_picker");
        this.o2mDialogService = useService("dialog");
        this.o2mNotificationService = useService("notification");
""", "renderer services")
js = sub(js, """    onO2mDuplicateSelected() {
        this.props.o2mFilter?.duplicateSelected();
    }
""", """    onO2mDuplicateSelected() {
        this.props.o2mFilter?.duplicateSelected();
    }

    /** Lines can be removed here (same rule as the row trash icon). */
    get o2mCanDelete() {
        return (
            Boolean(this.activeActions?.onDelete) &&
            !this.props.readonly &&
            !this.o2mOptions.disable_delete
        );
    }

    /** False when the widget hides this row's trash icon. */
    _o2mRowDeletable(record) {
        const row = this.tableRef.el?.querySelector(`tr.o_data_row[data-id="${record.id}"]`);
        const cell = row?.querySelector("td.o_list_record_remove");
        return !cell || !cell.classList.contains("d-none");
    }

    /**
     * Delete `records` through the rows' own onDeleteRecord, without the
     * per-line confirmation some widgets show there: the user already
     * confirmed once for all lines. While the loop runs, any dialog opened
     * with a `confirm` callback (ConfirmationDialog and alike) is confirmed
     * right away instead of being shown.
     */
    async _o2mDeleteWithoutConfirmation(records) {
        const dialog = this.env.services.dialog;
        const originalAdd = dialog.add;
        const pending = [];
        dialog.add = (Component, props = {}, options) => {
            if (typeof props.confirm === "function") {
                pending.push(Promise.resolve(props.confirm()));
                return () => {};
            }
            return originalAdd.call(dialog, Component, props, options);
        };
        try {
            for (const record of records) {
                await this.onDeleteRecord(record);
            }
            await Promise.all(pending);
        } finally {
            dialog.add = originalAdd;
        }
    }

    onO2mDeleteSelected() {
        const selected = this.o2mSelectedRecords;
        const deletable = selected.filter((record) => this._o2mRowDeletable(record));
        const skipped = selected.length - deletable.length;
        if (!deletable.length) {
            this.o2mNotificationService.add(_t("None of the selected lines can be deleted."), {
                type: "warning",
            });
            return;
        }
        let body = _t("Delete %s selected line(s)?", deletable.length);
        if (skipped) {
            body += " " + _t("%s line(s) cannot be deleted on their own and are skipped.", skipped);
        }
        body += " " + _t("The lines are removed when you save the record.");
        this.o2mDialogService.add(ConfirmationDialog, {
            title: _t("Delete lines"),
            body,
            confirmLabel: _t("Delete"),
            confirm: () => this._o2mDeleteWithoutConfirmation(deletable),
            cancel: () => {},
        });
    }
""", "delete selected")

# --- Remove the persistent column widths feature: it replaces the list's
# column-resize handler (this.columnWidths), which breaks other modules that
# customise column resizing. Odoo's own resizing is left untouched.
def cut(text, start, end, label):
    i = text.find(start)
    j = text.find(end, i)
    if i < 0 or j < 0 or text.count(start) != 1:
        sys.exit(f"anchor '{label}' not found")
    return text[:i] + text[j + len(end):]

js = cut(js, "\n        // --- Persistent column widths ---",
         "        onWillUnmount(() => widthObserver.disconnect());\n", "widths setup")
js = sub(js, "            this._removeResizeCapture?.();\n        });", "        });", "widths destroy")
js = cut(js, "    /** Stable per-column keys for the saved widths",
         "        this.columnWidths.resetWidths();\n        this.render();\n    }\n\n", "widths renderer methods")
js = cut(js, "            loadWidths: () => this.o2mLoadColumnWidths(),\n",
         "            hasStoredWidths: () => Boolean(this.o2mLoadColumnWidths()),\n", "widths bag")
js = cut(js, "    /** Column widths are stored per user, parent model and o2m field. */\n",
         "        browser.localStorage.removeItem(this._o2mWidthsStorageKey);\n    }\n\n", "widths field methods")
for word in ("columnWidths", "Widths", "widthObserver"):
    if word in js:
        sys.exit(f"column widths code left over: {word}")

js = rename_all(js, '"web_o2m_enhanced.', '"tbip_web_o2m_enhanced.', "js template names")
js = rename_all(js, '"/web_o2m_enhanced/', '"/tbip_web_o2m_enhanced/', "js routes")
(out / "o2m_enhanced_field.js").write_text(js)

# ---------------------------------------------------------------- XML
xml = (src / "o2m_enhanced_field.xml").read_text()

xml = sub(xml, '''<t t-name="web_o2m_enhanced.EnhancedOne2ManyField" t-inherit="web.X2ManyField" t-inherit-mode="primary">''',
          '''<t t-inherit="web.X2ManyField" t-inherit-mode="extension">''', "xml field")
xml = sub(xml, '''<t t-name="web_o2m_enhanced.EnhancedListRenderer" t-inherit="web.ListRenderer" t-inherit-mode="primary">''',
          '''<t t-inherit="web.ListRenderer" t-inherit-mode="extension">''', "xml renderer")
xml = sub(xml, '''<t t-name="web_o2m_enhanced.EnhancedListRenderer.RecordRow" t-inherit="web.ListRenderer.RecordRow" t-inherit-mode="primary">''',
          '''<t t-inherit="web.ListRenderer.RecordRow" t-inherit-mode="extension">''', "xml recordrow")
xml = sub(xml, '''<div t-if="o2mTreeActive and column_index === 0" class="o_o2m_tree_cell_flex">''',
          '''<div t-if="props.o2mFilter and o2mTreeActive and column_index === 0" class="o_o2m_tree_cell_flex">''', "xml tree gate")
xml = sub(xml, '''    <t t-name="web_o2m_enhanced.EnhancedListRenderer.Rows" t-inherit="web.ListRenderer.Rows" t-inherit-mode="primary">
        <xpath expr="//t[@t-foreach='list.records']" position="after">
            <tr t-if="hasActiveFilter and !this.filteredRecords.length" class="o_o2m_filter_no_results">
                <td t-att-colspan="nbCols" class="text-muted fst-italic p-2">
                    No matching records
                </td>
            </tr>
        </xpath>
        <xpath expr="//t[@t-foreach='list.records']" position="attributes">
            <attribute name="t-foreach">this.filteredRecords</attribute>
        </xpath>
    </t>''', '''    <t t-inherit="web.ListRenderer.Rows" t-inherit-mode="extension">
        <!-- The t-foreach on list.records is left untouched (other templates
             xpath on it): `list` is swapped for its filtered view instead. -->
        <xpath expr="//t[@t-foreach='list.records']" position="before">
            <t t-set="list" t-value="props.o2mFilter ? this.o2mRowsList(list) : list"/>
        </xpath>
        <xpath expr="//t[@t-foreach='list.records']" position="after">
            <tr t-if="props.o2mFilter and hasActiveFilter and !list.records.length" class="o_o2m_filter_no_results">
                <td t-att-colspan="nbCols" class="text-muted fst-italic p-2">
                    No matching records
                </td>
            </tr>
        </xpath>
    </t>''', "xml rows")

xml = sub(xml, """                    <i class="fa fa-clone"/>
                </button>
""", """                    <i class="fa fa-clone"/>
                </button>
                <button
                    t-if="o2mSelectedRecords.length and o2mCanDelete"
                    type="button"
                    class="o_o2m_filter_toggle_btn o_o2m_delete_btn btn btn-sm"
                    aria-label="Delete selected lines"
                    title="Delete selected lines"
                    t-on-click="onO2mDeleteSelected"
                >
                    <i class="fa fa-trash"/>
                </button>
""", "xml delete button")
xml = cut(xml, '''                <button
                    t-if="props.o2mFilter.hasStoredWidths()"''', '''<i class="fa fa-arrows-h"/>
                </button>
''', "widths reset button")
xml = rename_all(xml, 't-name="web_o2m_enhanced.', 't-name="tbip_web_o2m_enhanced.', "xml template names")
(out / "o2m_enhanced_field.xml").write_text(xml)

# ---------------------------------------------------------------- styles
scss = (src / "o2m_enhanced_field.scss").read_text()
scss += """
// The toolbar is rendered inside .o_list_renderer, which is the list's
// horizontal scroll container: pin it to the visible area so it stays in the
// top-right corner while the columns scroll left/right.
.o_list_renderer > .o_o2m_filter_toggle {
    position: sticky;
    inset-inline-start: 0;
    z-index: 2;
}
"""
(out / "o2m_enhanced_field.scss").write_text(scss)

# ---------------------------------------------------------------- controller
ctrl = (vendor / "controllers/main.py").read_text()
ctrl = rename_all(ctrl, "'/web_o2m_enhanced/", "'/tbip_web_o2m_enhanced/", "routes")
# Group restriction on the server routes too.
ctrl = sub(ctrl, "from odoo.http import content_disposition, request\n",
           "from odoo.exceptions import AccessError\nfrom odoo.http import content_disposition, request\n", "ctrl import")
ctrl = sub(ctrl, "class O2mEnhancedController(http.Controller):\n", """class O2mEnhancedController(http.Controller):

    def _check_o2m_enhanced_access(self):
        if not request.env.user.has_group('tbip_web_o2m_enhanced.group_o2m_enhanced_user'):
            raise AccessError(request.env._("You are not allowed to use the enhanced table tools."))
""", "ctrl check method")
ctrl = sub(ctrl, "        payload = json.loads(data)\n",
           "        self._check_o2m_enhanced_access()\n        payload = json.loads(data)\n", "ctrl export check")
ctrl = sub(ctrl, "        data = base64.b64decode(content)\n",
           "        self._check_o2m_enhanced_access()\n        data = base64.b64decode(content)\n", "ctrl parse check")
(module / "controllers").mkdir(exist_ok=True)
(module / "controllers/main.py").write_text(
    "# Based on web_o2m_enhanced by Meisanqo (LGPL-3).\n" + ctrl)
(module / "controllers/__init__.py").write_text("from . import main\n")
print("converted OK")