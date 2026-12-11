

{
    "name": "ImpactPRO Bank Reconciliation Report",
    "version": "18.0.0.5",
    "license": "AGPL-3",
    "author": "Custom",
    "summary": "Two-sided bank reconciliation with 5 sections report"
    "in XLSX and PDF",
    "category": "Accounting/Accounting",
    "depends": ["account", "tbip_account_reconcile", "tbip_account_statement_import_sheet_file"],
    "data": [
        "security/ir.model.access.csv",
        "data/rerun_server_action.xml",
        "data/review_sequence.xml",
        "views/reconciled_ribbon_views.xml",
        "report/report_pdf.xml",
        "report/report_pdf_template.xml",
        "wizard/bank_reconciliation_report_wizard_view.xml",
        "views/bank_reconciliation_review_views.xml",
        "views/account_move_views.xml",
        "views/account_journal_dashboard_views.xml",
        "views/reconciliation_menus.xml"
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_account_bank_reconciliation_report/static/src/js/reconcile_balance_patch.esm.js",
            "tbip_account_bank_reconciliation_report/static/src/xml/reconcile_balance.xml",
        ],
    },
    "installable": True,
    "application": False,
}
