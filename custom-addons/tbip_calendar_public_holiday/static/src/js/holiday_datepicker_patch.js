/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { DateTimePicker } from "@web/core/datetime/datetime_picker";
import { rpc } from "@web/core/network/rpc";

// ISO date -> holiday name(s)
const holidayMap = new Map();
let loaded = false;
let loadingPromise = null;

async function ensureHolidaysLoaded() {
    if (loaded) {
        return;
    }
    if (!loadingPromise) {
        const currentYear = new Date().getFullYear();
        loadingPromise = rpc("/web/dataset/call_kw", {
            model: "calendar.public.holiday",
            method: "get_holiday_dates_with_names",
            args: [currentYear - 2, currentYear + 5],
            kwargs: {},
        }).then((holidays) => {
            for (const [iso, name] of Object.entries(holidays)) {
                holidayMap.set(iso, name);
            }
            loaded = true;
        }).catch(() => {
            // Fail silently: no highlighting/tooltip, but no functional break
            loaded = true;
        });
    }
    return loadingPromise;
}

// Kick off loading as soon as this module is evaluated (webclient boot)
ensureHolidaysLoaded();

patch(DateTimePicker.defaultProps, {
    dayCellClass: (day) => {
        return holidayMap.has(day.toISODate()) ? "o_public_holiday" : "";
    },
});

patch(DateTimePicker.prototype, {
    // Used by the template extension below to fill the cell's title tooltip.
    getHolidayTitle(itemInfo) {
        return holidayMap.get(itemInfo.id) || false;
    },
});