{
    'name': 'ImpactPRO Revision Request Tier Validation',
    'version': '18.0.0.0.5',
    'summary': 'Tier validation for IFMIS Revision Request',
    'description': """ This module extends the IFMIS Revision Request functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for revision request records within IFMIS.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_revision_request',
        'tbip_revision',
        'tbip_base_tier_validation',
        'tbip_tier_validation_history',
        'tbip_base_tier_validation_forward',
        'tbip_base_tier_validation_return',
        'tbip_base_tier_validation_hold',

    ],
    'images': 'tbip_revision_request_tier_validation/static/description/icon.png',
    'data': [
        'security/ir.model.access.csv',
        'wizard/revision_request_approve_wizard_view.xml',
        'views/revision_request_views.xml',
        'views/tier_validation_label_inherit.xml',
        'data/tier_definition_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_revision_request_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
