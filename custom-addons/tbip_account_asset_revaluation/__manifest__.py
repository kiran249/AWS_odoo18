{
    'name': 'ImpactPRO Asset Revaluation',
    'version': '18.0.0.3',
    'category': 'Accounting/Accounting',
    'summary': 'Asset revaluation as an approvable transaction',
    'description': '''
        Asset Revaluation process for ImpactPRO IFMIS.

        Replaces the inline Revalue wizard with a proper transactional
        model (asset.revalue): create a revaluation record against a
        registry asset, route it through approval, and on approval apply
        the revaluation to the asset (carrying value + schedule rebuild,
        no journal in cash-basis). Each asset shows its approved
        revaluations via a smart button.

        Tier-based approval is provided by the separate add-on module
        tbip_asset_revaluation_tier_validation.
    ''',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_account_assets',
        'tbip_base',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/sequences.xml',
        'views/asset_revalue_views.xml',
        'views/asset_views.xml',
        'data/menus.xml',
    ],
    'images': 'tbip_account_asset_revaluation/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
