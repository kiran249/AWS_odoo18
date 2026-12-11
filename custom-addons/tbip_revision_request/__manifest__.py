{
    'name': 'ImpactPRO Revision Request',
    'version': '18.0.0.0.4',
    'summary': 'This module manages internal revision request.',
    'description': """ This module manages internal revision request.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['mail', 'tbip_base_tier_validation'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/sequence.xml',
        'views/tier_definition_view.xml',
        'views/revision_request_view.xml',
        'views/menu.xml',
    ],
    'images': 'tbip_revision_request/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
}
