# Copyright 2025 Techno Brain Group
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "ImpactPRO Budget Plan Revision",
    "version": "18.0.0.6",
    "summary": "Revision management for Budget Plans",
    "description": """
        This module extends the Budget Plan module to support
        revision workflows. It allows users to archive an approved
        budget plan and create a new revision copy with all data
        including the budget matrix preserved.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": [
        "tbip_base_tier_validation",
        "tbip_budget_plan",
        "tbip_base_revision",
        "tbip_budget_plan_tier_validation",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/budget_plan_revision_wizard_view.xml",
        "wizard/budget_plan_restore_wizard_view.xml",
        "views/budget_plan_views.xml",
    ],
    "images": "tbip_budget_plan_revision/static/description/icon.png",
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
