# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Cash Release Plan Tier Validation",
    "version": "18.0.0.6",
    "summary": "Tier validation for IFMIS cash plans",
    "description": """ This module extends the IFMIS Cash Plan
    management functionality to support tier-based
    validation workflows. It enables structured
    multi-level approvals, controlled validations,
    and audit-ready review processes for cash plans
    within the IFMIS ecosystem.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_cash_release_plan",
        "tbip_base_tier_validation","tbip_tier_validation_history"
    ],
    'images': "tbip_cash_release_plan/static/description/icon.png",
    "data": [
        "views/cash_plan_views.xml",
    ],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
