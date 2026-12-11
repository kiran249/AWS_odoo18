/** @odoo-module **/

/*
 * dynamic_list_view (hardened)
 * ----------------------------
 * Drag-and-drop column reordering for Odoo 18 top-level list views.
 *
 * Scope (production-hardened):
 *   - Applies ONLY to top-level list views (i.e. a tree view opened from
 *     a menu or window action).
 *   - SKIPS One2many embedded lists inside form views.
 *   - SKIPS grouped list views (group rows would scramble).
 *   - SKIPS editable lists (insertion/deletion handles confuse the
 *     name->cell mapping).
 *
 * Strategy:
 *   - Let Odoo render the list normally.
 *   - After each render (useEffect), re-apply any saved column order by
 *     physically moving <th>/<td>/<tfoot td> nodes within the rendered
 *     table.
 *   - On drag-drop, perform the same physical reorder and save the new
 *     column-name order to localStorage.
 *
 * Failure isolation:
 *   - Every effect body and every event handler is wrapped in try/catch.
 *     A thrown exception logs to console.error and continues; nothing
 *     reaches the OWL lifecycle.
 *
 * Kill switch:
 *   - Setting `dynamic_list_view:disabled` to "1" in browser localStorage
 *     disables the module without requiring uninstall.
 *
 * Storage format:
 *   - Key:   "dynamic_list_view:<model>.<viewId>"
 *   - Value: JSON object { v: 1, order: ["field_a", "field_b", ...] }
 *   - Legacy plain-array values from earlier dev builds are still read
 *     for backward compatibility.
 *
 * Module-interaction notes (for QA):
 *   - tbip_multi_column: not used inside top-level list views per
 *     project decision (only used in O2M widgets), and this module
 *     skips O2M lists entirely, so no interaction.
 *   - tbip_one2many_grouped: O2M only; skipped by scope check.
 *   - tbip_list_colorizer: applies DOM classes after render. Two
 *     useEffect callbacks run in registration order; no order conflict
 *     since colorizer operates on classes, not cell positions.
 *   - tbip_monetary_formatter: operates on cell content, not order.
 *     No interaction.
 *   - tbip_one2many_searchable: O2M only; skipped by scope check.
 */

import { ListRenderer } from "@web/views/list/list_renderer";
import { patch } from "@web/core/utils/patch";
import { useEffect } from "@odoo/owl";

const STORAGE_PREFIX = "dynamic_list_view:";
const KILL_SWITCH_KEY = "dynamic_list_view:disabled";
const STORAGE_VERSION = 1;

// CSS selector matching reorderable column headers in standard list views.
const HEADER_SELECTOR =
    "thead th:not(.o_list_record_selector)" +
    ":not(.o_list_actions_header)" +
    ":not(.o_list_controller)" +
    ":not(.o_handle_cell)";

/* ------------------------------------------------------------------ */
/*  Kill switch                                                        */
/* ------------------------------------------------------------------ */

function _isDisabled() {
    try {
        return window.localStorage.getItem(KILL_SWITCH_KEY) === "1";
    } catch (e) {
        return false;
    }
}

/* ------------------------------------------------------------------ */
/*  Scope check                                                        */
/* ------------------------------------------------------------------ */

/**
 * Decide whether to enable drag-reorder for this renderer instance.
 * Returns true only for top-level list views with a flat, non-editable,
 * non-grouped structure.
 */
function _isEligible(renderer) {
    try {
        const list = renderer.props?.list;
        if (!list) {
            return false;
        }
        // Skip One2many / x2many embedded lists.
        if (list.isX2Many) {
            return false;
        }
        // Skip grouped lists (group rows would scramble).
        if (list.isGrouped) {
            return false;
        }
        // Skip editable lists. The arch info usually exposes an `editable`
        // string ("top" or "bottom") when the list is editable.
        const editable = renderer.props?.archInfo?.editable;
        if (editable) {
            return false;
        }
        // Confirm the view type is "list" when available.
        const viewType =
            renderer.env?.config?.viewType ||
            renderer.env?.config?.actionType;
        if (viewType && viewType !== "list") {
            return false;
        }
        return true;
    } catch (e) {
        return false;
    }
}

/* ------------------------------------------------------------------ */
/*  Persistence                                                        */
/* ------------------------------------------------------------------ */

function _storageKey(renderer) {
    const model =
        renderer.props?.list?.resModel ||
        renderer.props?.resModel ||
        "unknown";
    const viewId =
        renderer.env?.config?.viewId ||
        renderer.props?.list?.config?.viewId ||
        "0";
    return `${STORAGE_PREFIX}${model}.${viewId}`;
}

function _loadOrder(key) {
    try {
        const raw = window.localStorage.getItem(key);
        if (!raw) {
            return null;
        }
        const parsed = JSON.parse(raw);
        // New format: { v: 1, order: [...] }
        if (
            parsed &&
            typeof parsed === "object" &&
            Array.isArray(parsed.order)
        ) {
            return parsed.order;
        }
        // Legacy format: plain array.
        if (Array.isArray(parsed)) {
            return parsed;
        }
        return null;
    } catch (e) {
        return null;
    }
}

function _saveOrder(key, names) {
    try {
        const payload = { v: STORAGE_VERSION, order: names };
        window.localStorage.setItem(key, JSON.stringify(payload));
    } catch (e) {
        // ignore quota/private-mode errors
    }
}

/* ------------------------------------------------------------------ */
/*  DOM helpers                                                        */
/* ------------------------------------------------------------------ */

/**
 * Detect whether the rendered table contains group rows. We do this
 * defensively even after the isGrouped scope check, because some
 * renderers expose grouping state late.
 */
function _hasGroupRows(table) {
    return !!table.querySelector("tbody tr.o_group_header");
}

/**
 * Current column-name order from the rendered header.
 */
function _currentOrder(table) {
    const ths = table.querySelectorAll(HEADER_SELECTOR);
    return Array.from(ths)
        .map((th) => th.getAttribute("data-name"))
        .filter((n) => !!n);
}

/**
 * Reorder a row's named cells to follow `targetOrder` (an array of
 * column name strings), while preserving the position of UNNAMED cells.
 *
 * Unnamed cells include:
 *   - record selector checkbox (<th class="o_list_record_selector">)
 *   - optional-columns toggle (<th> containing .o_optional_columns_dropdown)
 *   - handle/sequence drag column (<th class="o_handle_cell">)
 *   - controller column (<th class="o_list_controller">)
 *
 * Strategy: identify the "named region" — the contiguous run of cells
 * between the first named cell and the last named cell (inclusive). All
 * named cells get pulled out of the row, then re-inserted in target
 * order at the position where the named region started. Unnamed cells
 * outside the named region (e.g. record selector at the start, optional-
 * columns toggle at the end) stay anchored where they were.
 *
 * Unnamed cells that happen to sit BETWEEN named cells in the original
 * row are preserved by inserting them inline between the appropriate
 * named cells in their original relative positions.
 */
function _reorderRow(row, targetOrder, attrName) {
    if (!row) {
        return;
    }
    const children = Array.from(row.children);
    if (!children.length) {
        return;
    }

    // Find first and last named cell positions, and collect named cells.
    const namedCells = new Map();
    let firstNamedIdx = -1;
    let lastNamedIdx = -1;
    children.forEach((cell, idx) => {
        const name = cell.getAttribute(attrName);
        if (name) {
            namedCells.set(name, cell);
            if (firstNamedIdx === -1) {
                firstNamedIdx = idx;
            }
            lastNamedIdx = idx;
        }
    });
    if (firstNamedIdx === -1) {
        // No named cells in this row (e.g. group header); leave alone.
        return;
    }

    // Capture unnamed cells that sit between firstNamedIdx and
    // lastNamedIdx — these are "inline" unnamed cells (rare in standard
    // list views, but possible with custom widgets). We will reinsert
    // them at the same relative offset within the named region.
    const inlineUnnamed = [];
    for (let i = firstNamedIdx; i <= lastNamedIdx; i++) {
        const cell = children[i];
        if (!cell.getAttribute(attrName)) {
            inlineUnnamed.push({
                cell,
                offset: i - firstNamedIdx,
            });
        }
    }

    // The anchor is the cell originally at firstNamedIdx; we will
    // re-insert reordered cells starting at that DOM position. We use
    // the cell that *follows* the named region as our insertBefore
    // reference, so that named cells get placed exactly back into the
    // same slot the row originally occupied.
    const afterRegion = children[lastNamedIdx + 1] || null;

    // Detach all cells in the named region (named + inline-unnamed).
    for (let i = firstNamedIdx; i <= lastNamedIdx; i++) {
        const cell = children[i];
        if (cell.parentNode === row) {
            row.removeChild(cell);
        }
    }

    // Build the new sequence: named cells in target order. Inline-unnamed
    // cells are skipped here; we'll splice them back in after at their
    // original relative offsets.
    const reordered = [];
    targetOrder.forEach((name) => {
        const cell = namedCells.get(name);
        if (cell) {
            reordered.push(cell);
        }
    });
    // Append any named cells that were in the original row but not
    // mentioned in targetOrder (defensive — shouldn't normally happen
    // since _applyOrderToTable only runs after reconciliation).
    namedCells.forEach((cell, name) => {
        if (!targetOrder.includes(name)) {
            reordered.push(cell);
        }
    });

    // Splice inline-unnamed cells back in at their original offsets.
    inlineUnnamed.forEach(({ cell, offset }) => {
        const insertPos = Math.min(offset, reordered.length);
        reordered.splice(insertPos, 0, cell);
    });

    // Re-insert into the row before the cell that originally followed
    // the named region. If there was nothing after, append to the end —
    // which is correct because there were no trailing unnamed cells to
    // displace.
    reordered.forEach((cell) => {
        row.insertBefore(cell, afterRegion);
    });
}

/**
 * Apply a saved order to the full table (header + body + footer).
 */
function _applyOrderToTable(table, order) {
    if (!table || !order || !order.length) {
        return;
    }
    table.querySelectorAll("thead tr").forEach((row) =>
        _reorderRow(row, order, "data-name")
    );
    table.querySelectorAll("tbody tr").forEach((row) =>
        _reorderRow(row, order, "name")
    );
    table.querySelectorAll("tfoot tr").forEach((row) =>
        _reorderRow(row, order, "name")
    );
}

/**
 * Reconcile a saved order against the current rendered columns:
 *   - Drop saved entries that no longer exist as columns.
 *   - Append currently-rendered columns that aren't in the saved order
 *     (e.g. user just enabled an optional column).
 * Returns the reconciled order, or null if nothing to apply.
 */
function _reconcileOrder(saved, current) {
    if (!saved || !current) {
        return null;
    }
    const currentSet = new Set(current);
    const savedSet = new Set(saved);
    const filtered = saved.filter((n) => currentSet.has(n));
    const appended = current.filter((n) => !savedSet.has(n));
    const result = filtered.concat(appended);
    if (!result.length) {
        return null;
    }
    // Skip work when reconciled order equals current (nothing to do).
    if (
        result.length === current.length &&
        result.every((n, i) => n === current[i])
    ) {
        return null;
    }
    return result;
}

/* ------------------------------------------------------------------ */
/*  Drag clone                                                         */
/* ------------------------------------------------------------------ */

function _buildDragClone(table, columnName) {
    const wrapper = document.createElement("div");
    wrapper.className = "drag-column-clone";

    const cloneTable = document.createElement("table");
    cloneTable.className = "o_list_table table table-sm";

    const escapedName = (window.CSS && window.CSS.escape)
        ? window.CSS.escape(columnName)
        : columnName;

    const th = table.querySelector(`thead th[data-name="${escapedName}"]`);
    if (th) {
        const thead = document.createElement("thead");
        const tr = document.createElement("tr");
        tr.appendChild(th.cloneNode(true));
        thead.appendChild(tr);
        cloneTable.appendChild(thead);
    }

    const tbody = document.createElement("tbody");
    const tds = table.querySelectorAll(
        `tbody tr td[name="${escapedName}"]`
    );
    const cap = Math.min(tds.length, 12);
    for (let i = 0; i < cap; i++) {
        const tr = document.createElement("tr");
        tr.appendChild(tds[i].cloneNode(true));
        tbody.appendChild(tr);
    }
    cloneTable.appendChild(tbody);
    wrapper.appendChild(cloneTable);

    if (th) {
        const width = th.getBoundingClientRect().width;
        wrapper.style.width = `${width}px`;
    }
    return wrapper;
}

/* ------------------------------------------------------------------ */
/*  Patch                                                              */
/* ------------------------------------------------------------------ */

patch(ListRenderer.prototype, {
    setup() {
        super.setup();
        this._drag = null;
        this._eligible = null;

        useEffect(() => {
            // Top-level guard: kill switch.
            if (_isDisabled()) {
                return;
            }

            // Scope check, evaluated lazily on first effect run.
            if (this._eligible === null) {
                this._eligible = _isEligible(this);
            }
            if (!this._eligible) {
                return;
            }

            try {
                const root = this.rootRef?.el;
                if (!root) {
                    return;
                }
                const table = root.querySelector("table.o_list_table");
                if (!table) {
                    return;
                }
                // Re-check grouping at DOM level; if grouped, bail.
                if (_hasGroupRows(table)) {
                    return;
                }

                // 1. Re-apply saved order.
                try {
                    const saved = _loadOrder(_storageKey(this));
                    if (saved && saved.length) {
                        const current = _currentOrder(table);
                        const reconciled = _reconcileOrder(saved, current);
                        if (reconciled) {
                            _applyOrderToTable(table, reconciled);
                            // Persist the reconciled set so subsequent
                            // renders skip the diff work above.
                            if (
                                reconciled.length !== saved.length ||
                                !reconciled.every((n, i) => n === saved[i])
                            ) {
                                _saveOrder(_storageKey(this), reconciled);
                            }
                        }
                    }
                } catch (e) {
                    console.error(
                        "[dynamic_list_view] reapply failed:",
                        e
                    );
                }

                // 2. Attach pointerdown listeners.
                const ths = table.querySelectorAll(HEADER_SELECTOR);
                const handlers = [];
                ths.forEach((th) => {
                    if (!th.getAttribute("data-name")) {
                        return;
                    }
                    th.classList.add("draggable-th");
                    const onDown = (ev) => {
                        try {
                            this._onHeaderPointerDown(ev, th, table);
                        } catch (e) {
                            console.error(
                                "[dynamic_list_view] pointerdown failed:",
                                e
                            );
                        }
                    };
                    th.addEventListener("pointerdown", onDown);
                    handlers.push([th, onDown]);
                });

                // Inject (or refresh) the reset-columns button if there's
                // a saved order for this view.
                try {
                    this._ensureResetButton(root, table);
                } catch (e) {
                    console.error(
                        "[dynamic_list_view] reset button injection failed:",
                        e
                    );
                }

                return () => {
                    handlers.forEach(([el, h]) => {
                        try {
                            el.removeEventListener("pointerdown", h);
                            el.classList.remove("draggable-th");
                        } catch (e) {
                            // detached node; ignore
                        }
                    });
                    // Also remove any reset button we added.
                    try {
                        this._removeResetButton(root);
                    } catch (e) {
                        // ignore
                    }
                };
            } catch (e) {
                console.error("[dynamic_list_view] effect failed:", e);
            }
        });
    },

    /**
     * Inject (or remove) a "Reset column order" button into the list
     * view's control panel buttons area, next to "New". Shown only when
     * a saved order exists for the current view; hidden otherwise so it
     * never clutters the UI for users who haven't reordered anything.
     *
     * Anchor strategy: walk up from the renderer's root to find the view
     * controller, then locate `.o_cp_buttons` (the control panel buttons
     * container). Falls back gracefully if the structure is unexpected.
     */
    _ensureResetButton(root, table) {
        // Remove any stale button from a previous render first.
        this._removeResetButton(root);

        const hasSavedOrder = !!_loadOrder(_storageKey(this));
        if (!hasSavedOrder) {
            return;
        }

        // Walk up from the renderer's root to the surrounding view
        // controller to find the control-panel buttons container.
        const controller =
            root.closest(".o_view_controller") ||
            root.closest(".o_action_manager") ||
            document.body;
        const cpButtons = controller.querySelector(".o_cp_buttons");
        if (!cpButtons) {
            // No control panel buttons container — skip silently rather
            // than fall back inside the table (which was the v18.0.0.0.3
            // bug we are fixing).
            return;
        }

        // Tag the cp_buttons container with the view's storage key so
        // we can find and remove our button cleanly even if the renderer
        // is destroyed before the controller.
        const ownerKey = _storageKey(this);

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary reset-column-order-btn";
        btn.setAttribute("title", "Reset column order to default");
        btn.setAttribute("data-owner-key", ownerKey);
        btn.innerHTML =
            '<i class="fa fa-undo me-1"></i><span>Reset columns</span>';
        btn.addEventListener("click", (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            try {
                this._resetColumnOrder();
            } catch (e) {
                console.error(
                    "[dynamic_list_view] reset failed:",
                    e
                );
            }
        });

        cpButtons.appendChild(btn);
    },

    /**
     * Remove the reset button if currently injected. Idempotent.
     * Searches the entire document since the button lives outside the
     * renderer's own DOM root (it's in the control panel).
     */
    _removeResetButton(root) {
        // Match buttons by the storage-key data attribute when possible
        // so that if multiple list views are mounted somehow (e.g. an
        // unusual layout), we only clean up our own.
        let ownerKey;
        try {
            ownerKey = _storageKey(this);
        } catch (e) {
            ownerKey = null;
        }
        const selector = ownerKey
            ? `.reset-column-order-btn[data-owner-key="${ownerKey.replace(/"/g, '\\"')}"]`
            : ".reset-column-order-btn";
        const existing = document.querySelectorAll(selector);
        existing.forEach((el) => {
            try {
                el.parentNode && el.parentNode.removeChild(el);
            } catch (e) {
                // ignore
            }
        });
    },

    /**
     * Clear saved column order for this view and restore default order.
     * Triggers a re-render by calling the renderer's render method when
     * available; otherwise falls back to manually re-applying default
     * order via DOM (the visible header data-name list reflects what
     * archInfo wants, but the DOM has been mutated — so we reload the
     * page as a last-resort fallback).
     */
    _resetColumnOrder() {
        try {
            window.localStorage.removeItem(_storageKey(this));
        } catch (e) {
            // ignore
        }
        // Force a re-render so the table re-applies default archInfo
        // order. The simplest reliable way is to reload the current
        // view via the action service when available, but for a
        // pure-DOM module we just trigger a render() on the component.
        try {
            if (typeof this.render === "function") {
                this.render(true);
                return;
            }
        } catch (e) {
            // fall through
        }
        // Fallback: reload the page. Heavy-handed but guaranteed.
        try {
            window.location.reload();
        } catch (e) {
            // ignore
        }
    },

    /* -------- drag start -------- */

    _onHeaderPointerDown(ev, th, table) {
        if (ev.button !== 0) {
            return;
        }
        if (
            ev.target.closest(
                ".o_resize, .o_optional_columns_dropdown, input, button, a"
            )
        ) {
            return;
        }
        const columnName = th.getAttribute("data-name");
        if (!columnName) {
            return;
        }

        this._drag = {
            table,
            sourceTh: th,
            columnName,
            startX: ev.clientX,
            startY: ev.clientY,
            started: false,
            clone: null,
            indicator: null,
            currentTargetTh: null,
            insertBefore: true,
        };

        const onMove = (e) => {
            try {
                this._onPointerMove(e);
            } catch (err) {
                console.error("[dynamic_list_view] pointermove failed:", err);
                this._cleanupDrag();
            }
        };
        const onUp = (e) => {
            try {
                this._onPointerUp(e);
            } catch (err) {
                console.error("[dynamic_list_view] pointerup failed:", err);
            } finally {
                document.removeEventListener("pointermove", onMove);
                document.removeEventListener("pointerup", onUp);
                this._cleanupDrag();
            }
        };
        document.addEventListener("pointermove", onMove);
        document.addEventListener("pointerup", onUp);
    },

    /* -------- drag move -------- */

    _onPointerMove(ev) {
        const drag = this._drag;
        if (!drag) {
            return;
        }
        const dx = ev.clientX - drag.startX;
        const dy = ev.clientY - drag.startY;

        if (!drag.started) {
            if (Math.abs(dx) < 5 && Math.abs(dy) < 5) {
                return;
            }
            drag.started = true;
            drag.sourceTh.classList.add("dragging-source");

            drag.clone = _buildDragClone(drag.table, drag.columnName);
            document.body.appendChild(drag.clone);

            drag.indicator = document.createElement("div");
            drag.indicator.className = "drop-indicator";
            document.body.appendChild(drag.indicator);
        }

        if (drag.clone) {
            drag.clone.style.left = `${ev.clientX + 12}px`;
            drag.clone.style.top = `${ev.clientY + 12}px`;
        }

        const ths = Array.from(drag.table.querySelectorAll(HEADER_SELECTOR));
        let targetTh = null;
        let insertBefore = true;
        for (const candidate of ths) {
            const rect = candidate.getBoundingClientRect();
            if (ev.clientX >= rect.left && ev.clientX <= rect.right) {
                targetTh = candidate;
                insertBefore = ev.clientX < rect.left + rect.width / 2;
                break;
            }
        }

        drag.currentTargetTh = targetTh;
        drag.insertBefore = insertBefore;

        if (targetTh && targetTh !== drag.sourceTh) {
            const rect = targetTh.getBoundingClientRect();
            const tableRect = drag.table.getBoundingClientRect();
            drag.indicator.style.display = "block";
            drag.indicator.style.left = `${insertBefore ? rect.left : rect.right}px`;
            drag.indicator.style.top = `${tableRect.top}px`;
            drag.indicator.style.height = `${tableRect.height}px`;
        } else {
            drag.indicator.style.display = "none";
        }
    },

    /* -------- drag end -------- */

    _onPointerUp(ev) {
        const drag = this._drag;
        if (!drag) {
            return;
        }
        if (
            !drag.started ||
            !drag.currentTargetTh ||
            drag.currentTargetTh === drag.sourceTh
        ) {
            return;
        }

        const sourceName = drag.columnName;
        const targetName = drag.currentTargetTh.getAttribute("data-name");
        if (!targetName || sourceName === targetName) {
            return;
        }

        const order = _currentOrder(drag.table);
        const srcIdx = order.indexOf(sourceName);
        if (srcIdx < 0) {
            return;
        }
        order.splice(srcIdx, 1);
        const tgtIdx = order.indexOf(targetName);
        if (tgtIdx < 0) {
            return;
        }
        const insertAt = drag.insertBefore ? tgtIdx : tgtIdx + 1;
        order.splice(insertAt, 0, sourceName);

        _applyOrderToTable(drag.table, order);
        _saveOrder(_storageKey(this), order);
    },

    /**
     * Always-safe cleanup of drag state and DOM overlays. Called from
     * pointerup, error paths, and cancellation.
     */
    _cleanupDrag() {
        const drag = this._drag;
        this._drag = null;
        if (!drag) {
            return;
        }
        try {
            drag.sourceTh.classList.remove("dragging-source");
        } catch (e) {
            // ignore
        }
        if (drag.clone && drag.clone.parentNode) {
            try {
                drag.clone.parentNode.removeChild(drag.clone);
            } catch (e) {
                // ignore
            }
        }
        if (drag.indicator && drag.indicator.parentNode) {
            try {
                drag.indicator.parentNode.removeChild(drag.indicator);
            } catch (e) {
                // ignore
            }
        }
    },
});
