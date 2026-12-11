{
    "name": "ImpactPRO Base Tier Validation Return",
    "summary": "Return option for base tiers",
    "version": "18.0.2.0.11",
    "category": "Tools",
    'author': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "depends": ["tbip_base_tier_validation"],
    "data": [
        "security/ir.model.access.csv",
        "data/mail_data.xml",
        "views/tier_definition_view.xml",
        "wizard/return_wizard_view.xml",
        "templates/tier_validation_templates.xml",
    ],
    'images': "tbip_base_tier_validation_return/static/description/icon.png",
    "development_status": "Alpha",
    "maintainers": [""],
    "application": False,
    "installable": True,
    "assets": {
        "web.assets_backend": [
            "tbip_base_tier_validation_return/static/src/xml/tier_review_template.xml",
        ],
    },
    # "uninstall_hook": "uninstall_hook",
}
