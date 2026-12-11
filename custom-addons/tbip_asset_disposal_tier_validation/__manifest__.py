{
    'name': 'ImpactPRO Asset Disposal Tier Validation',
    'version': '18.0.0.2',
    'summary': 'Tier validation for IFMIS Asset Disposals',
    'description': '''This module extends the IFMIS Asset Disposal
    functionality to support tier-based validation workflows. It enables
    multi-level approvals, maker-checker control, and structured review
    processes for asset disposal records within IFMIS.
    ''',
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_account_asset_disposal',
        'tbip_base_tier_validation',
        'tbip_tier_validation_history',
        'tbip_base_tier_validation_forward',
    ],
    'data': [
        'views/asset_dispose_views.xml',
        'data/tier_definition_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_asset_disposal_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
