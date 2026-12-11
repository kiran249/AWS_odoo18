from odoo import models

# Original menus that are now shown under
# Accounting > Bank Reconciliation (see views/reconciliation_menus.xml).
HIDDEN_MENU_XMLIDS = [
    # Accounting > Configuration > Accounting > Statement Sheet Mappings
    "tbip_account_statement_import_sheet_file.menu_statement_import_sheet_mapping",
    # Accounting > Configuration > Banks > Reconciliation Models
    "account.action_account_reconcile_model_menu",
]


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        res = super()._load_menus_blacklist()
        for xmlid in HIDDEN_MENU_XMLIDS:
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if menu:
                res.append(menu.id)
        return res
