# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Project Tier Validation",
    "version": "18.0.0.24",
    "summary": "Tier validation for IFMIS projects",
    "description": """ This module extends the IFMIS Projects
    functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for project records within IFMIS.
    """,
    "category": "Services/Project",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_project",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward"
    ],
    'images': "tbip_project_tier_validation/static/description/icon.png",
    "data": [
        "views/project_project_views.xml",
    ],
    'assets': {
            'web.assets_backend': [
                'tbip_project_tier_validation/static/src/js/tier_patch.js',
            ],
        },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}