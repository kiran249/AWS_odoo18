{
    'name': 'ImpactPRO Access Budget',
    'version': '18.0.0.1',
    'summary': 'Manages Budget user roles and permissions',
    'description': """
    This module manages user access for the Budget department within IFMIS.

    It supports role assignment across different budget divisions, allowing
    administrators to control user responsibilities and access according to
    their organizational position.
        
    """,
    'category': 'Security',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'LGPL-3',
    'depends': ['base'],
    'data': [
        'security/security.xml',     
    ],
    
    'images': 'tbip_access_budget/static/description/icon.png',
    'application': True,
    'installable': True,
}
