# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Base Tier Validation",
    "version": "18.0.3.0.12",
    "summary": "Implement a validation process based on tiers.",
    "description": """ Implement a validation process based on tiers.
    """,
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": ["mail","tbip_base","contacts"],
    "data": [
        "data/cron_data.xml",
        "data/mail_data.xml",
        "data/tier_definition_data.xml",
        "security/ir.model.access.csv",
        "security/tier_validation_security.xml",
        # "views/res_config_settings_views.xml",
        "views/res_partner_view.xml",
        "views/tier_definition_view.xml",
        "views/tier_review_view.xml",
        "views/tier_validation_exception_view.xml",
        "views/tier_definition_tags.xml",
        "wizard/comment_wizard_view.xml",
        "templates/tier_validation_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_base_tier_validation/static/src/components/**/*",
            "tbip_base_tier_validation/static/src/js/**/*",
            'tbip_base_tier_validation/static/src/js/tier_label.js',
            
        ],
    },
    'post_init_hook': 'post_init_hook',
    'images': "tbip_base_tier_validation/static/description/icon.png",
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
