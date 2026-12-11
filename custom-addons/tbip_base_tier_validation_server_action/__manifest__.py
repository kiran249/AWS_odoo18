# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Base Tier Validation - Server Action",
    "version": "18.0.1.0.1",
    "summary": "Call server actions when a tier is validated",
    "description": """ Adds an option to trigger server actions
    automatically when a tier validation is completed.
    """,
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_base_tier_validation",
    ],
    "data": [
        "data/cron_data.xml",
        "views/tier_definition_view.xml",
    ],
    'images': "tbip_base_tier_validation_server_action/static/description/icon.png",
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
