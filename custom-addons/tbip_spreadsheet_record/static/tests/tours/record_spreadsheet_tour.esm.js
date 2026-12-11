/* Copyright 2026 TechnoBrain Group
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("tbip_spreadsheet_record_tour", {
    steps: () => [
        {
            content: "Smart button shows no spreadsheet yet",
            trigger: ".o_form_view .o_spreadsheet_record_button .o_stat_value:contains(0)",
            run: "click",
        },
        {
            content: "The spreadsheet editor opens",
            trigger: ".o-spreadsheet .o-grid",
        },
        {
            content: "Back to the document",
            trigger: ".o_breadcrumb .breadcrumb-item a:contains(Provincial Treasury)",
            run: "click",
        },
        {
            content: "Smart button now counts one spreadsheet",
            trigger: ".o_form_view .o_spreadsheet_record_button .o_stat_value:contains(1)",
            run: "click",
        },
        {
            content: "Smart button now counts one spreadsheet",
            trigger: ".o_form_view .o_spreadsheet_record_button .o_stat_value:contains(1)",
            run: "click",
        },
        {
            content: "The existing spreadsheet opens directly",
            trigger: ".o-spreadsheet .o-grid",
        },
    ],
});