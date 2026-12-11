{
    'name': 'ImpactPRO Fixed Assets Tier Validation',
    'version': '18.0.0.2',
    'summary': 'Tier validation for IFMIS Fixed Assets (asset.asset)',
    'category': 'Accounting',
    'description': """This module extends the IFMIS Fixed Asset register
    (asset.asset) to support tier-based validation workflows. It inserts a
    Pending Approval step before an asset can be activated, enabling
    multi-level approvals and a full approval-history trail, following the
    same pattern used by tbip_advance_budget_tier_validation.
    """,
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_account_assets',
        'tbip_base',
        'tbip_base_tier_validation',
        'tbip_tier_validation_history',
        'tbip_base_tier_validation_forward',
    ],
    'images': 'tbip_account_assets_tier_validation/static/description/icon.png',
    'data': [
        'views/asset_views.xml',
        'data/tier_definition_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_account_assets_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
