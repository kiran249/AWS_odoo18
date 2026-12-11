{
    'name': 'ImpactPRO Asset Acquisition Tier Validation',
    'version': '18.0.0.3',
    'summary': 'Tier validation for IFMIS Asset Acquisition Requests',
    'description': '''This module extends the IFMIS Asset Acquisition
    functionality to support tier-based validation workflows. It enables
    multi-level approvals, maker-checker control, and structured review
    processes for asset acquisition requests within IFMIS.
    ''',
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_account_asset_acquisition',
        'tbip_base_tier_validation',
        'tbip_tier_validation_history',
        'tbip_base_tier_validation_forward',
    ],
    'images': 'tbip_asset_acquisition_tier_validation/static/description/icon.png',
    'data': [
        'views/asset_acquisition_request_views.xml',
        'data/tier_definition_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_asset_acquisition_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
