# Copyright 2020 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "ImpactPRO Base Tier Validation Forward",
    "summary": "Forward option for base tiers",
    "version": "18.0.2.0.3",
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "depends": ["tbip_base_tier_validation","tbip_tier_validation_history"],
    "data": [
        "security/ir.model.access.csv",
        "data/mail_data.xml",
        "views/tier_definition_view.xml",
        "wizard/forward_wizard_view.xml",
        "templates/tier_validation_templates.xml",
    ],
    
    "application": False,
    "installable": True,
    "assets": {
        "web.assets_backend": [
            "tbip_base_tier_validation_forward/static/src/xml/tier_review_template.xml",
        ],
    },
    "images": "tbip_base_tier_validation_forward/static/description/icon.png",
    # "uninstall_hook": "uninstall_hook",
}
