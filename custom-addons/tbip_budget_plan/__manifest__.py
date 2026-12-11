{
    "name": "ImpactPRO Budget Plan",
    "version": "18.0.2.2",
    "category": "Accounting",
    "summary": "Budget Plan Management with Dynamic Matrix Grid",
    "description": """
        Budget Plan module for managing multi-year budget plans
        with fiscal year ranges, budget type classification,
        and a dynamic hierarchical budget matrix stored as JSON.
        Supports Excel template download and import.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["account", "tbip_fiscal_year","tbip_budget_control"],
    "data": [
        "data/budget_plan_sequence.xml",
        "security/ir.model.access.csv",
        "wizard/budget_plan_import_wizard_views.xml",
        "views/budget_type_views.xml",
        "views/budget_plan_views.xml",
        "views/menu.xml",
        "data/ir_server_actions.xml"
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_plan/static/src/components/budget_matrix/budget_matrix.js",
            "tbip_budget_plan/static/src/components/budget_matrix/budget_matrix.xml",
            "tbip_budget_plan/static/src/components/budget_matrix/budget_matrix.scss",
        ],
    },
    "images": "tbip_budget_plan/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
