# -*- coding: utf-8 -*-

{
    'name': 'User Login Time Limit',
    'summary': 'Control user login access for a specific time period with custom expiry messages.',
    'description': """
        User Login Time Limit allows administrators to define a specific login time period for users.
    
        Using this module, you can:
        • Grant login access to users for a limited time duration  
        • Automatically block login once the validity period expires  
        • Display a custom message when users try to log in after expiry  
        • Manage temporary or contract-based user access easily  
        
        This is ideal for:
        • Temporary employees  
        • Contract users  
        • Trial access  
        • Security and compliance control  
    
    """,
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'category': 'Security',
    'version': '18.0.0.1',
    'depends': ['base', 'web'],
    'data': [
        'views/res_users_views.xml',
    ],

    'assets': {
        'web.assets_backend': [
            'tbip_user_login_validity/static/src/js/user_timeout.js',
        ],
    },
    'license': 'LGPL-3',
    "images": "/tbip_user_login_validity/static/description/icon.png",
    'installable': True,
    'application': False,
    'auto_install': False,
}
