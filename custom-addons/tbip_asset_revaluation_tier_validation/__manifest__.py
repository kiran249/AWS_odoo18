{
    'name': 'ImpactPRO Asset Revaluation Tier Validation',
    'version': '18.0.0.3',
    'summary': 'Tier validation for IFMIS Asset Revaluations',
    'description': '''This module extends the IFMIS Asset Revaluation
    functionality to support tier-based validation workflows. It enables
    multi-level approvals, maker-checker control, and structured review
    processes for asset revaluation records within IFMIS.
    ''',
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_account_asset_revaluation',
        'tbip_base_tier_validation',
        'tbip_tier_validation_history',
        'tbip_base_tier_validation_forward',
    ],
    'data': [
        'views/asset_revalue_views.xml',
        'data/tier_definition_data.xml',
    ],
    'images': 'tbip_asset_revaluation_tier_validation/static/description/icon.png',

    'assets': {
        'web.assets_backend': [
            'tbip_asset_revaluation_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
