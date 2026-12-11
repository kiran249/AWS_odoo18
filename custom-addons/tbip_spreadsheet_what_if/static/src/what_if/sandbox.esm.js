/* Copyright 2026 TechnoBrain Group
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
/**
 * What-if computations never touch the live (collaborative) model while
 * iterating. They run on a private, non-collaborative copy ("sandbox") so that:
 *   - hundreds of trial values do not become hundreds of revisions sent over the bus,
 *   - the undo history stays clean,
 *   - other users never see intermediate values.
 * Only the final result is written back to the live model, as ONE revision.
 *
 * Odoo data formulas (ODOO.*, PIVOT.*) are asynchronous server lookups. In the
 * sandbox they are frozen to their current evaluated values, so they behave as
 * constants during the analysis.
 */
import * as spreadsheet from "@odoo/o-spreadsheet";
import {_t} from "@web/core/l10n/translation";

const {Model, helpers} = spreadsheet;
const {toCartesian, toXC, isNumber, formatValue} = helpers;

const ODOO_DATA_FORMULA = /\b(ODOO\.|PIVOT\b|PIVOT\.)/i;

export class WhatIfError extends Error {}

/** Resolve "B4" / "Sheet2!B4" to a single-cell position. */
export function resolveCell(model, ref) {
    const range = resolveRange(model, ref);
    const {zone} = range;
    if (zone.left !== zone.right || zone.top !== zone.bottom) {
        throw new WhatIfError(_t("%s must be a single cell.", ref));
    }
    return {sheetId: range.sheetId, col: zone.left, row: zone.top};
}

/** Resolve a reference to {sheetId, zone}. */
export function resolveRange(model, ref) {
    if (!ref) {
        throw new WhatIfError(_t("A cell reference is missing."));
    }
    const sheetId = model.getters.getActiveSheetId();
    const range = model.getters.getRangeFromSheetXC(sheetId, ref);
    if (!range || range.invalidXc || range.invalidSheetName) {
        throw new WhatIfError(_t("Invalid reference: %s", ref));
    }
    return {sheetId: range.sheetId, zone: range.zone};
}

export function cellLabel(model, position) {
    const name = model.getters.getSheetName(position.sheetId);
    const xc = toXC(position.col, position.row);
    return position.sheetId === model.getters.getActiveSheetId() ? xc : `${name}!${xc}`;
}

/** Value -> cell content string (locale independent). */
export function toContent(value) {
    if (value === null || value === undefined) {
        return "";
    }
    if (typeof value === "boolean") {
        return value ? "TRUE" : "FALSE";
    }
    return String(value);
}

/**
 * Text typed by the user in the spreadsheet locale (e.g. "1 234,5") ->
 * canonical cell content ("1234.5"). Non-numbers are returned unchanged.
 */
export function canonicalizeValue(model, text) {
    const value = String(text ?? "").trim();
    const locale = model.getters.getLocale();
    if (!isNumber(value, locale)) {
        return value;
    }
    let canonical = value;
    if (locale.thousandsSeparator) {
        canonical = canonical.split(locale.thousandsSeparator).join("");
    }
    if (locale.decimalSeparator !== ".") {
        canonical = canonical.replace(locale.decimalSeparator, ".");
    }
    return canonical;
}

/** Evaluated value -> text in the spreadsheet locale, for display / editing. */
export function displayValue(model, value) {
    if (value === null || value === undefined) {
        return "";
    }
    if (typeof value === "number") {
        const locale = model.getters.getLocale();
        const text = formatValue(value, {locale, format: "0.##########"});
        // "260." -> "260"
        return text.endsWith(locale.decimalSeparator) ? text.slice(0, -1) : text;
    }
    return toContent(value);
}

export function getValue(model, position) {
    return model.getters.getEvaluatedCell(position).value;
}

export function isFormulaCell(model, position) {
    const cell = model.getters.getCell(position);
    return Boolean(cell && cell.isFormula);
}

/**
 * Build an isolated copy of the live model with Odoo data formulas frozen.
 */
export function createSandbox(liveModel) {
    const data = liveModel.exportData();
    for (const sheet of data.sheets) {
        sheet.figures = [];
        const cells = sheet.cells || {};
        for (const [xc, raw] of Object.entries(cells)) {
            const content = typeof raw === "string" ? raw : raw && raw.content;
            if (!content || !content.startsWith("=") || !ODOO_DATA_FORMULA.test(content)) {
                continue;
            }
            const {col, row} = toCartesian(xc);
            const position = {sheetId: sheet.id, col, row};
            // A spilling formula (e.g. PIVOT) fills a whole zone: freeze it all.
            let zone = null;
            try {
                zone = liveModel.getters.getSpreadZone(position, {ignoreSpillError: true});
            } catch {
                zone = null;
            }
            zone = zone || {left: col, right: col, top: row, bottom: row};
            for (let r = zone.top; r <= zone.bottom; r++) {
                for (let c = zone.left; c <= zone.right; c++) {
                    const frozen = toContent(
                        getValue(liveModel, {sheetId: sheet.id, col: c, row: r})
                    );
                    const key = toXC(c, r);
                    if (typeof cells[key] === "object" && cells[key] !== null) {
                        cells[key].content = frozen;
                    } else {
                        cells[key] = typeof raw === "string" ? frozen : {content: frozen};
                    }
                }
            }
        }
    }
    // Odoo data sources are not needed (their formulas are frozen).
    data.pivots = {};
    data.lists = {};
    data.globalFilters = [];
    delete data.chartOdooMenusReferences;
    return new Model(data, {custom: liveModel.config.custom || {}});
}

function setInput(sandbox, position, value) {
    sandbox.dispatch("UPDATE_CELL", {...position, content: toContent(value)});
}

/**
 * Goal Seek: find x such that target(x) = goal.
 * Secant method first (fast, like Excel), then bracket + bisection fallback.
 */
export function goalSeek(liveModel, {target, changing, goal, maxIterations = 200}) {
    if (!isFormulaCell(liveModel, target)) {
        throw new WhatIfError(_t("The 'Set cell' must contain a formula."));
    }
    if (isFormulaCell(liveModel, changing)) {
        throw new WhatIfError(_t("The 'By changing cell' must contain a value, not a formula."));
    }
    const sandbox = createSandbox(liveModel);
    const tolerance = Math.max(1e-9, Math.abs(goal) * 1e-12, 1e-7);
    let iterations = 0;
    const f = (x) => {
        iterations++;
        setInput(sandbox, changing, x);
        const v = getValue(sandbox, target);
        return typeof v === "number" && Number.isFinite(v) ? v - goal : NaN;
    };
    const start = getValue(liveModel, changing);
    let x0 = typeof start === "number" ? start : 0;
    let f0 = f(x0);
    if (Number.isNaN(f0)) {
        throw new WhatIfError(_t("The 'Set cell' does not evaluate to a number."));
    }
    const done = (x, fx, converged) => ({
        converged,
        value: x,
        achieved: fx + goal,
        iterations,
    });
    if (Math.abs(f0) <= tolerance) {
        return done(x0, f0, true);
    }
    // Dependency check: does the target move at all?
    let x1 = x0 === 0 ? 1 : x0 * 1.01;
    let f1 = f(x1);
    if (!Number.isNaN(f1) && f1 === f0) {
        const x2 = x0 === 0 ? -1 : x0 * -10;
        const f2 = f(x2);
        if (f2 === f0) {
            throw new WhatIfError(
                _t("The 'Set cell' does not depend on the 'By changing cell'.")
            );
        }
        [x1, f1] = [x2, f2];
    }
    // 1. Secant iterations
    for (let i = 0; i < maxIterations / 2 && !Number.isNaN(f1); i++) {
        if (Math.abs(f1) <= tolerance) {
            return done(x1, f1, true);
        }
        const denom = f1 - f0;
        if (denom === 0) {
            break;
        }
        const x2 = x1 - (f1 * (x1 - x0)) / denom;
        if (!Number.isFinite(x2)) {
            break;
        }
        [x0, f0] = [x1, f1];
        x1 = x2;
        f1 = f(x1);
    }
    // 2. Bracket search around the starting value, then bisection
    const base = typeof start === "number" ? start : 0;
    const fBase = f(base);
    let lo = null;
    let hi = null;
    let step = Math.max(Math.abs(base) * 0.1, 1);
    for (let i = 0; i < 60 && lo === null; i++, step *= 2) {
        for (const candidate of [base + step, base - step]) {
            const fc = f(candidate);
            if (!Number.isNaN(fc) && Math.sign(fc) !== Math.sign(fBase)) {
                [lo, hi] = candidate > base ? [base, candidate] : [candidate, base];
                break;
            }
        }
    }
    if (lo === null) {
        const best = Math.abs(f1) < Math.abs(fBase) ? [x1, f1] : [base, fBase];
        return done(best[0], best[1], false);
    }
    let fLo = f(lo);
    let mid = lo;
    let fMid = fLo;
    for (let i = 0; i < maxIterations; i++) {
        mid = (lo + hi) / 2;
        fMid = f(mid);
        if (Number.isNaN(fMid) || Math.abs(fMid) <= tolerance || hi - lo < 1e-12) {
            break;
        }
        if (Math.sign(fMid) === Math.sign(fLo)) {
            [lo, fLo] = [mid, fMid];
        } else {
            hi = mid;
        }
    }
    return done(mid, fMid, Math.abs(fMid) <= tolerance);
}

/**
 * Evaluate result cells for each set of input values.
 * @param {Array<Array<{position, value}>>} inputSets
 * @param {Array<position>} resultCells
 * @returns {Array<Array<any>>} one row of results per input set
 */
export function evaluateScenarios(liveModel, inputSets, resultCells) {
    const sandbox = createSandbox(liveModel);
    const original = new Map();
    const results = [];
    for (const inputs of inputSets) {
        for (const {position} of inputs) {
            const key = JSON.stringify(position);
            if (!original.has(key)) {
                const cell = sandbox.getters.getCell(position);
                original.set(key, {position, content: (cell && cell.content) || ""});
            }
        }
        for (const {position, value} of inputs) {
            setInput(sandbox, position, value);
        }
        results.push(resultCells.map((pos) => getValue(sandbox, pos)));
        // Reset so that each set starts from the original workbook
        for (const {position, content} of original.values()) {
            sandbox.dispatch("UPDATE_CELL", {...position, content});
        }
    }
    return results;
}

/**
 * Excel-style Data Table (static snapshot).
 * Layout of `zone` (same as Excel):
 *  - column input only: formulas on the first row (from 2nd col), inputs in the first column
 *  - row input only:    formulas in the first column (from 2nd row), inputs on the first row
 *  - both:              one formula in the top-left cell, row inputs on the first row,
 *                       column inputs in the first column
 * @returns {Array<{col,row,content}>} cells to write (sheet = table sheet)
 */
export function computeDataTable(liveModel, {sheetId, zone, rowInput, colInput}) {
    if (!rowInput && !colInput) {
        throw new WhatIfError(_t("Provide a row input cell, a column input cell, or both."));
    }
    if (zone.right - zone.left < 1 || zone.bottom - zone.top < 1) {
        throw new WhatIfError(_t("The table range needs at least 2 rows and 2 columns."));
    }
    const at = (col, row) => ({sheetId, col, row});
    const out = [];
    const inputSets = [];
    const resultCells = [];
    const targets = []; // where each result goes: [setIndex][resultIndex] -> {col,row}

    if (rowInput && colInput) {
        resultCells.push(at(zone.left, zone.top));
        for (let r = zone.top + 1; r <= zone.bottom; r++) {
            for (let c = zone.left + 1; c <= zone.right; c++) {
                inputSets.push([
                    {position: rowInput, value: getValue(liveModel, at(c, zone.top))},
                    {position: colInput, value: getValue(liveModel, at(zone.left, r))},
                ]);
                targets.push([{col: c, row: r}]);
            }
        }
    } else if (colInput) {
        for (let c = zone.left + 1; c <= zone.right; c++) {
            resultCells.push(at(c, zone.top));
        }
        for (let r = zone.top + 1; r <= zone.bottom; r++) {
            inputSets.push([{position: colInput, value: getValue(liveModel, at(zone.left, r))}]);
            targets.push(resultCells.map((p) => ({col: p.col, row: r})));
        }
    } else {
        for (let r = zone.top + 1; r <= zone.bottom; r++) {
            resultCells.push(at(zone.left, r));
        }
        for (let c = zone.left + 1; c <= zone.right; c++) {
            inputSets.push([{position: rowInput, value: getValue(liveModel, at(c, zone.top))}]);
            targets.push(resultCells.map((p) => ({col: c, row: p.row})));
        }
    }
    for (const p of resultCells) {
        if (!isFormulaCell(liveModel, p)) {
            throw new WhatIfError(
                _t("%s must contain a formula to tabulate.", cellLabel(liveModel, p))
            );
        }
    }
    const results = evaluateScenarios(liveModel, inputSets, resultCells);
    results.forEach((row, i) =>
        row.forEach((value, j) =>
            out.push({sheetId, ...targets[i][j], content: toContent(value)})
        )
    );
    return out;
}