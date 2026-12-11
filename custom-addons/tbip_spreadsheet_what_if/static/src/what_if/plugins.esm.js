/* Copyright 2026 TechnoBrain Group
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
import * as spreadsheet from "@odoo/o-spreadsheet";

const {CorePlugin, UIPlugin, coreTypes, registries, helpers} = spreadsheet;
const {corePluginRegistry, featurePluginRegistry, inverseCommandRegistry} = registries;
const {toXC} = helpers;

/* ------------------------------------------------------------------ *
 * Core plugin: scenarios are part of the document (saved, shared,
 * undoable, and their cell references follow row/column insertions).
 * ------------------------------------------------------------------ */
coreTypes.add("ADD_WHATIF_SCENARIO");
coreTypes.add("UPDATE_WHATIF_SCENARIO");
coreTypes.add("REMOVE_WHATIF_SCENARIO");

inverseCommandRegistry
    .add("ADD_WHATIF_SCENARIO", (cmd) => [
        {type: "REMOVE_WHATIF_SCENARIO", id: cmd.scenario.id},
    ])
    // Same convention as o-spreadsheet for update/remove commands (identity)
    .add("UPDATE_WHATIF_SCENARIO", (cmd) => [cmd])
    .add("REMOVE_WHATIF_SCENARIO", (cmd) => [cmd]);

export class WhatIfScenarioPlugin extends CorePlugin {
    static getters = ["getWhatIfScenarios", "getWhatIfScenario"];

    constructor(config) {
        super(config);
        /** @type {Object<string, {id, name, comment, cells: Array<{range, value}>}>} */
        this.scenarios = {};
        this.order = [];
    }

    allowDispatch(cmd) {
        switch (cmd.type) {
            case "ADD_WHATIF_SCENARIO":
                if (!cmd.scenario.id || this.scenarios[cmd.scenario.id]) {
                    return "InvalidScenario";
                }
                return "Success";
            case "UPDATE_WHATIF_SCENARIO":
            case "REMOVE_WHATIF_SCENARIO": {
                const id = cmd.scenario ? cmd.scenario.id : cmd.id;
                return this.scenarios[id] ? "Success" : "InvalidScenario";
            }
        }
        return "Success";
    }

    handle(cmd) {
        switch (cmd.type) {
            case "ADD_WHATIF_SCENARIO":
                this.history.update("scenarios", cmd.scenario.id, this._build(cmd.scenario));
                this.history.update("order", [...this.order, cmd.scenario.id]);
                break;
            case "UPDATE_WHATIF_SCENARIO":
                this.history.update("scenarios", cmd.scenario.id, this._build(cmd.scenario));
                break;
            case "REMOVE_WHATIF_SCENARIO":
                this.history.update("scenarios", cmd.id, undefined);
                this.history.update(
                    "order",
                    this.order.filter((id) => id !== cmd.id)
                );
                break;
        }
    }

    adaptRanges(applyChange, sheetId) {
        for (const id of this.order) {
            const scenario = this.scenarios[id];
            const cells = [];
            let changed = false;
            for (const cell of scenario.cells) {
                if (sheetId && cell.range.sheetId !== sheetId) {
                    cells.push(cell);
                    continue;
                }
                const change = applyChange(cell.range);
                if (change.changeType === "REMOVE") {
                    changed = true;
                } else if (change.changeType !== "NONE") {
                    changed = true;
                    cells.push({...cell, range: change.range});
                } else {
                    cells.push(cell);
                }
            }
            if (changed) {
                this.history.update("scenarios", id, {...scenario, cells});
            }
        }
    }

    // ---- getters -------------------------------------------------------
    getWhatIfScenarios() {
        return this.order.map((id) => this.getWhatIfScenario(id));
    }

    getWhatIfScenario(id) {
        const s = this.scenarios[id];
        if (!s) {
            return undefined;
        }
        return {
            id: s.id,
            name: s.name,
            comment: s.comment || "",
            cells: s.cells.map(({range, value}) => ({
                sheetId: range.sheetId,
                col: range.zone.left,
                row: range.zone.top,
                xc: this.getters.getRangeString(range, undefined),
                value,
            })),
        };
    }

    // ---- import / export ----------------------------------------------
    _build(scenario) {
        return {
            id: scenario.id,
            name: scenario.name,
            comment: scenario.comment || "",
            cells: (scenario.cells || [])
                .map(({sheetId, xc, col, row, value}) => {
                    const ref = xc || toXC(col, row);
                    const range = this.getters.getRangeFromSheetXC(sheetId, ref);
                    return range && !range.invalidXc ? {range, value: String(value)} : null;
                })
                .filter(Boolean),
        };
    }

    import(data) {
        for (const scenario of data.whatIfScenarios || []) {
            this.scenarios[scenario.id] = this._build(scenario);
            this.order.push(scenario.id);
        }
    }

    export(data) {
        data.whatIfScenarios = this.order.map((id) => {
            const s = this.scenarios[id];
            return {
                id: s.id,
                name: s.name,
                comment: s.comment,
                cells: s.cells.map(({range, value}) => ({
                    sheetId: range.sheetId,
                    xc: toXC(range.zone.left, range.zone.top),
                    value,
                })),
            };
        });
    }
}

corePluginRegistry.add("whatIfScenarioPlugin", WhatIfScenarioPlugin);

/* ------------------------------------------------------------------ *
 * UI plugin: writes a batch of computed values as ONE revision
 * (one undo step, one collaborative message).
 * ------------------------------------------------------------------ */
export class WhatIfApplyPlugin extends UIPlugin {
    handle(cmd) {
        if (cmd.type !== "WHATIF_APPLY_VALUES") {
            return;
        }
        if (cmd.newSheet) {
            this.dispatch("CREATE_SHEET", {
                sheetId: cmd.newSheet.sheetId,
                name: cmd.newSheet.name,
                position: this.getters.getSheetIds().length,
            });
        }
        for (const {sheetId, col, row, content, style} of cmd.cells) {
            const payload = {sheetId, col, row, content};
            if (style) {
                payload.style = style;
            }
            this.dispatch("UPDATE_CELL", payload);
        }
    }
}

featurePluginRegistry.add("whatIfApplyPlugin", WhatIfApplyPlugin);