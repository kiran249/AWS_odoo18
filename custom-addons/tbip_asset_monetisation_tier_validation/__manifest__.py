{
    'name': 'ImpactPRO Asset Monetisation Tier Validation',
    'version': '18.0.0.1',
    'summary': 'Segment-based tier validation for asset sale/rental orders',
    'description': '''Adds tier-based approval to asset monetisation
    (sale/rental) orders built on sale.order. Segment-driven multi-level
    review with maker-checker control; the order can only be confirmed once
    the tier review is approved.''',
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_asset_monetisation_sale',
        'tbip_base_tier_validation',
        'tbip_tier_validation_history',
        'tbip_base_tier_validation_forward',
    ],
    'data': [
        'views/sale_order_views.xml',
        'data/tier_definition_data.xml',
    ],

    'images': 'tbip_asset_monetisation_tier_validation/static/description/icon.png',

    'assets': {
        'web.assets_backend': [
            'tbip_asset_monetisation_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
