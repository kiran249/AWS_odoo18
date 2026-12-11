# Copyright 2023 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "ImpactPRO Account Reconcile",
    "summary": """
        Reconcile addons for Odoo CE accounting""",
    "version": "18.0.0.1",
    "license": "AGPL-3",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": [
        "tbip_account_statement_base",
        "tbip_account_reconcile_model",
        "base_sparse_field",
    ],
    "data": [
        "views/res_config_settings.xml",
        "security/ir.model.access.csv",
        "security/security.xml",
        "views/account_account_reconcile.xml",
        "views/account_bank_statement_line.xml",
        "views/account_move_line.xml",
        "views/account_journal.xml",
        "views/account_move.xml",
        "views/account_account.xml",
        "views/account_bank_statement.xml",
    ],
    "demo": ["demo/demo.xml"],
    "post_init_hook": "post_init_hook",
    "assets": {
        "web.assets_backend": [
            "tbip_account_reconcile/static/src/js/widgets/reconcile_data_widget.esm.js",
            "tbip_account_reconcile/static/src/js/widgets/reconcile_chatter_field.esm.js",
            "tbip_account_reconcile/static/src/js/widgets/selection_badge_uncheck.esm.js",
            "tbip_account_reconcile/static/src/js/widgets/reconcile_move_line_widget.esm.js",
            "tbip_account_reconcile/static/src/js/reconcile_move_line/*.esm.js",
            "tbip_account_reconcile/static/src/js/reconcile_form/*.esm.js",
            "tbip_account_reconcile/static/src/js/reconcile/*.esm.js",
            "tbip_account_reconcile/static/src/xml/reconcile.xml",
            "tbip_account_reconcile/static/src/scss/reconcile.scss",
        ],
    },
}
