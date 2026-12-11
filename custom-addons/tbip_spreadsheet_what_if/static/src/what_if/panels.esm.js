/* Copyright 2026 TechnoBrain Group
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
import * as spreadsheet from "@odoo/o-spreadsheet";
import {Component, useState} from "@odoo/owl";
import {_t} from "@web/core/l10n/translation";
import {
    WhatIfError,
    canonicalizeValue,
    cellLabel,
    computeDataTable,
    displayValue,
    evaluateScenarios,
    getValue,
    goalSeek,
    isFormulaCell,
    resolveCell,
    resolveRange,
    toContent,
} from "./sandbox.esm";

const {sidePanelRegistry, topbarMenuRegistry} = spreadsheet.registries;
const {SelectionInput} = spreadsheet.components;
const {UuidGenerator, toXC} = spreadsheet.helpers;
const uuid = new UuidGenerator();

function currentXc(env) {
    const zone = env.model.getters.getSelectedZone();
    return toXC(zone.left, zone.top);
}

function zoneToXc(zone) {
    const start = toXC(zone.left, zone.top);
    const end = toXC(zone.right, zone.bottom);
    return start === end ? start : `${start}:${end}`;
}

function uniqueSheetName(env, base) {
    const names = env.model.getters
        .getSheetIds()
        .map((id) => env.model.getters.getSheetName(id));
    let name = base;
    let i = 2;
    while (names.includes(name)) {
        name = `${base} ${i++}`;
    }
    return name;
}

class WhatIfBase extends Component {
    static components = {SelectionInput};
    static props = ["*"];

    run(fn) {
        this.state.error = "";
        try {
            fn();
        } catch (e) {
            if (e instanceof WhatIfError) {
                this.state.error = e.message;
            } else {
                throw e;
            }
        }
    }
}

/* ============================== Goal Seek ============================== */
export class GoalSeekPanel extends WhatIfBase {
    static template = "tbip_spreadsheet_what_if.GoalSeekPanel";

    setup() {
        this.state = useState({
            target: currentXc(this.env),
            goal: "",
            changing: "",
            error: "",
            result: null,
        });
    }

    solve() {
        this.run(() => {
            const model = this.env.model;
            const goal = Number(this.state.goal);
            if (this.state.goal === "" || Number.isNaN(goal)) {
                throw new WhatIfError(_t("'To value' must be a number."));
            }
            const target = resolveCell(model, this.state.target);
            const changing = resolveCell(model, this.state.changing);
            const res = goalSeek(model, {target, changing, goal});
            this.state.result = {
                ...res,
                changing,
                label: cellLabel(model, changing),
                display: displayValue(model, res.value),
                achievedDisplay: displayValue(model, res.achieved),
            };
        });
    }

    accept() {
        const {changing, value} = this.state.result;
        this.env.model.dispatch("WHATIF_APPLY_VALUES", {
            cells: [{...changing, content: toContent(value)}],
        });
        this.state.result = null;
    }

    discard() {
        this.state.result = null;
    }
}

/* ========================== Scenario Manager =========================== */
export class ScenarioManagerPanel extends WhatIfBase {
    static template = "tbip_spreadsheet_what_if.ScenarioManagerPanel";

    setup() {
        this.state = useState({
            mode: "list", // "list" | "edit"
            editingId: null,
            name: "",
            comment: "",
            changingRanges: [currentXc(this.env)],
            cells: [], // [{sheetId,col,row,label,value}]
            resultRanges: [""],
            error: "",
        });
    }

    get scenarios() {
        return this.env.model.getters.getWhatIfScenarios();
    }

    // ---- edit form ----
    newScenario() {
        Object.assign(this.state, {
            mode: "edit",
            editingId: null,
            name: "",
            comment: "",
            changingRanges: [currentXc(this.env)],
            cells: [],
            error: "",
        });
        this.loadCells();
    }

    editScenario(scenario) {
        Object.assign(this.state, {
            mode: "edit",
            editingId: scenario.id,
            name: scenario.name,
            comment: scenario.comment,
            changingRanges: scenario.cells.map((c) => c.xc),
            cells: scenario.cells.map((c) => ({
                sheetId: c.sheetId,
                col: c.col,
                row: c.row,
                label: c.xc,
                value: displayValue(
                    this.env.model,
                    c.value !== "" && Number.isFinite(Number(c.value)) ? Number(c.value) : c.value
                ),
            })),
            error: "",
        });
    }

    onChangingRanges(ranges) {
        this.state.changingRanges = ranges;
    }

    loadCells() {
        this.run(() => {
            const model = this.env.model;
            const previous = new Map(
                this.state.cells.map((c) => [`${c.sheetId}|${c.col}|${c.row}`, c.value])
            );
            const cells = [];
            for (const ref of this.state.changingRanges.filter(Boolean)) {
                const {sheetId, zone} = resolveRange(model, ref);
                for (let row = zone.top; row <= zone.bottom; row++) {
                    for (let col = zone.left; col <= zone.right; col++) {
                        const position = {sheetId, col, row};
                        if (isFormulaCell(model, position)) {
                            throw new WhatIfError(
                                _t(
                                    "Changing cells must hold values, %s holds a formula.",
                                    cellLabel(model, position)
                                )
                            );
                        }
                        const key = `${sheetId}|${col}|${row}`;
                        cells.push({
                            ...position,
                            label: cellLabel(model, position),
                            value: previous.has(key)
                                ? previous.get(key)
                                : displayValue(model, getValue(model, position)),
                        });
                    }
                }
            }
            if (cells.length > 32) {
                throw new WhatIfError(_t("A scenario can have at most 32 changing cells."));
            }
            this.state.cells = cells;
        });
    }

    save() {
        this.run(() => {
            if (!this.state.name.trim()) {
                throw new WhatIfError(_t("Give the scenario a name."));
            }
            if (!this.state.cells.length) {
                throw new WhatIfError(_t("Select at least one changing cell."));
            }
            const scenario = {
                id: this.state.editingId || uuid.uuidv4(),
                name: this.state.name.trim(),
                comment: this.state.comment,
                cells: this.state.cells.map(({sheetId, col, row, value}) => ({
                    sheetId,
                    xc: toXC(col, row),
                    value: canonicalizeValue(this.env.model, value),
                })),
            };
            const type = this.state.editingId
                ? "UPDATE_WHATIF_SCENARIO"
                : "ADD_WHATIF_SCENARIO";
            this.env.model.dispatch(type, {scenario});
            this.state.mode = "list";
        });
    }

    cancel() {
        this.state.mode = "list";
        this.state.error = "";
    }

    // ---- list actions ----
    show(scenario) {
        this.env.model.dispatch("WHATIF_APPLY_VALUES", {
            cells: scenario.cells.map(({sheetId, col, row, value}) => ({
                sheetId,
                col,
                row,
                content: value,
            })),
        });
    }

    remove(scenario) {
        this.env.model.dispatch("REMOVE_WHATIF_SCENARIO", {id: scenario.id});
    }

    onResultRanges(ranges) {
        this.state.resultRanges = ranges;
    }

    summary() {
        this.run(() => {
            const model = this.env.model;
            const scenarios = this.scenarios;
            if (!scenarios.length) {
                throw new WhatIfError(_t("There are no scenarios yet."));
            }
            const results = [];
            for (const ref of this.state.resultRanges.filter(Boolean)) {
                const {sheetId, zone} = resolveRange(model, ref);
                for (let row = zone.top; row <= zone.bottom; row++) {
                    for (let col = zone.left; col <= zone.right; col++) {
                        results.push({sheetId, col, row});
                    }
                }
            }
            // Union of all changing cells across scenarios
            const changing = [];
            const seen = new Set();
            for (const s of scenarios) {
                for (const c of s.cells) {
                    const key = `${c.sheetId}|${c.col}|${c.row}`;
                    if (!seen.has(key)) {
                        seen.add(key);
                        changing.push({sheetId: c.sheetId, col: c.col, row: c.row});
                    }
                }
            }
            const inputSets = scenarios.map((s) =>
                s.cells.map((c) => ({
                    position: {sheetId: c.sheetId, col: c.col, row: c.row},
                    value: c.value,
                }))
            );
            const watched = [...changing, ...results];
            const computed = evaluateScenarios(model, inputSets, watched);
            const current = watched.map((p) => getValue(model, p));

            const sheetId = uuid.uuidv4();
            const cells = [];
            const put = (col, row, content, bold = false) =>
                cells.push({
                    sheetId,
                    col,
                    row,
                    content: toContent(content),
                    style: bold ? {bold: true} : undefined,
                });
            put(0, 0, _t("Scenario Summary"), true);
            put(0, 2, _t("Cell"), true);
            put(1, 2, _t("Current Values"), true);
            scenarios.forEach((s, i) => put(2 + i, 2, s.name, true));
            let row = 3;
            put(0, row++, _t("Changing Cells:"), true);
            watched.forEach((p, idx) => {
                if (idx === changing.length) {
                    put(0, row++, _t("Result Cells:"), true);
                }
                const name = model.getters.getSheetName(p.sheetId);
                put(0, row, `${name}!${toXC(p.col, p.row)}`);
                put(1, row, current[idx]);
                computed.forEach((values, i) => put(2 + i, row, values[idx]));
                row++;
            });
            row++;
            put(0, row, _t("Values are a snapshot taken when the report was created."));
            model.dispatch("WHATIF_APPLY_VALUES", {
                newSheet: {sheetId, name: uniqueSheetName(this.env, _t("Scenario Summary"))},
                cells,
            });
            model.dispatch("ACTIVATE_SHEET", {
                sheetIdFrom: model.getters.getActiveSheetId(),
                sheetIdTo: sheetId,
            });
        });
    }
}

/* ============================== Data Table ============================= */
export class DataTablePanel extends WhatIfBase {
    static template = "tbip_spreadsheet_what_if.DataTablePanel";

    setup() {
        const zone = this.env.model.getters.getSelectedZone();
        this.state = useState({
            table: zoneToXc(zone),
            rowInput: "",
            colInput: "",
            error: "",
            done: "",
        });
    }

    compute() {
        this.state.done = "";
        this.run(() => {
            const model = this.env.model;
            const {sheetId, zone} = resolveRange(model, this.state.table);
            const rowInput = this.state.rowInput ? resolveCell(model, this.state.rowInput) : null;
            const colInput = this.state.colInput ? resolveCell(model, this.state.colInput) : null;
            const cells = computeDataTable(model, {sheetId, zone, rowInput, colInput});
            model.dispatch("WHATIF_APPLY_VALUES", {cells});
            this.state.done = _t("%s cells computed.", cells.length);
        });
    }
}

/* ================================ Menus ================================ */
sidePanelRegistry.add("WhatIfGoalSeek", {title: _t("Goal Seek"), Body: GoalSeekPanel});
sidePanelRegistry.add("WhatIfScenarios", {
    title: _t("Scenario Manager"),
    Body: ScenarioManagerPanel,
});
sidePanelRegistry.add("WhatIfDataTable", {title: _t("Data Table"), Body: DataTablePanel});

topbarMenuRegistry.addChild("what_if", ["data"], {
    name: _t("What-If Analysis"),
    sequence: 1000,
    separator: true,
    isVisible: (env) => !env.model.getters.isReadonly(),
});
topbarMenuRegistry.addChild("what_if_goal_seek", ["data", "what_if"], {
    name: _t("Goal Seek…"),
    sequence: 10,
    execute: (env) => env.openSidePanel("WhatIfGoalSeek", {}),
});
topbarMenuRegistry.addChild("what_if_scenarios", ["data", "what_if"], {
    name: _t("Scenario Manager…"),
    sequence: 20,
    execute: (env) => env.openSidePanel("WhatIfScenarios", {}),
});
topbarMenuRegistry.addChild("what_if_data_table", ["data", "what_if"], {
    name: _t("Data Table…"),
    sequence: 30,
    execute: (env) => env.openSidePanel("WhatIfDataTable", {}),
});