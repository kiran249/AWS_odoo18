# -*- coding: utf-8 -*-
{
    'name': 'ImpactPRO Payment Request',
    'version': '18.0.0.0.3',
    'summary': 'This module Extends the functionality of Payments based on the  posted bills in the system in a new screen.',
    'description': """Process done after Post approval/posting of bills after treasury processing""",
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['base','account','tbip_bill_processing'],
    'data': [
        # 'security/ir.model.access.csv',
        'views/views.xml',
        'views/templates.xml',
        'views/payment_request_views.xml',
    ],
   
    'images': 'tbip_payment_request/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}

