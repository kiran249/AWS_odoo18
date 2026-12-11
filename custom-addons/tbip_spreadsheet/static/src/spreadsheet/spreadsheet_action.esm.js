import {addSpreadsheetActionLazyLoader} from "@spreadsheet/assets_backend/spreadsheet_action_loader";

addSpreadsheetActionLazyLoader("action_spreadsheet_edit");
// Keep the old tag so existing bookmarks / old links still open
addSpreadsheetActionLazyLoader("action_spreadsheet_oca");