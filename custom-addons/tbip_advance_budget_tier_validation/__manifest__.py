{
    'name': 'ImpactPRO Budget Distribution Tier Validation',
    'version': '18.0.0.0.5',
    'summary': 'Tier validation for IFMIS Advance Budget',
    'description': """This module extends the IFMIS Advance Budget functionality
    to support tier-based validation workflows. It enables multi-level approvals,
    controlled validations, and structured review processes for advance budget
    records within IFMIS.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_budget_distribution',
        'tbip_base_tier_validation',
        'tbip_tier_validation_history',
        'tbip_base_tier_validation_forward',
    ],
    'images': 'tbip_advance_budget_tier_validation/static/description/icon.png',
    'data': [
        'views/advance_budget_views.xml',
        'data/tier_definition_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_advance_budget_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
