
{
    "name": "ImpactPRO Account Journal Tier Validation",
    "summary": "Extends the functionality of Journals to "
    "support a tier validation process.",
    "version": "18.0.1.0.0",
    "category": "Account",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    
    "depends": ["tbip_base","tbip_base_tier_validation","tbip_tier_validation_history"],
    'images': "tbip_account_journal_tier_validation/static/description/icon.png",
    "data": [
        "views/account_journal_views.xml"
        ],

    'assets': {
        'web.assets_backend': [
            'tbip_account_journal_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
