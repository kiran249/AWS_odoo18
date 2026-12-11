{
    "name": "ImpactPRO Base Tier Validation Hold",
    "summary": "Hold/Unhold option for base tiers",
    "version": "18.0.0.0.3",
    "category": "Tools",
    'author': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "depends": ["tbip_base_tier_validation","tbip_tier_validation_history"],
    "data": [
        "security/ir.model.access.csv",
        "data/mail_data.xml",
        "views/tier_definition_view.xml",
        "views/tier_review_templates.xml",
        "wizard/hold_wizard_view.xml",
        "wizard/unhold_wizard_view.xml",
        "templates/tier_validation_templates.xml",
    ],
    'assets': {
    'web.assets_backend': [
        "tbip_base_tier_validation_hold/static/src/components/**/*",
        ],
    },
    'images': "tbip_base_tier_validation_return/static/description/icon.png",
    "development_status": "Beta",
    "maintainers": [""],
    "application": False,
    "installable": True,
    "assets": {
        "web.assets_backend": [
            "tbip_base_tier_validation_return/static/src/xml/tier_review_template.xml",
        ],
    },
}
