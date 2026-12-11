{
    "name": "ImpactPRO Budget Strategic Recurrent L2 PDF Report",
    "version": "18.0.0.5",
    "category": "Accounting",
    "summary": "PDF Report for Strategic Recurrent L2 with fold/unfold and Print? selection",
    "description": """
        Generates a QWeb PDF report

          - Print? boolean per line
          - Fold / unfold state captured from live UI via JS patch
          - Landscape A4, company header
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["tbip_budget_control", 'tbip_master_pdf_templates'],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "report/report.xml",
        "report/budget_strategic_recurrent_l2_pdf_report.xml",
        "views/budget_strategic_recurrent_l2_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_strategic_recurrent_l2_pdf_report/static/src/js/recurrent_l2_print_current_view.js",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
