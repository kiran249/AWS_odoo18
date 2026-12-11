{
    "name": "ImpactPRO What-If Scenario & Budget Modeling",
    "summary": "Driver-based what-if budget scenarios, multi-scenario comparison "
    "and sensitivity analysis on data from any Odoo model",
    "version": "18.0.1.0.0",
    "category": "Accounting & Finance",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "installable": True,
    "application": True,
    "depends": [
        "base",
        "mail",
    ],
    "data": [
        "security/whatif_security.xml",
        "security/ir.model.access.csv",
        "views/whatif_source_views.xml",
        "views/whatif_budget_views.xml",
        "views/whatif_scenario_views.xml",
        "views/whatif_sensitivity_views.xml",
        "wizards/whatif_load_wizard_views.xml",
        "views/menu.xml",
    ],

    'images': "tbip_whatif_scenario_budget_modeling/static/description/icon.png",
}
