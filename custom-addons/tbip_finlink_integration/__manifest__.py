# -*- coding: utf-8 -*-
{
    "name": "FinLink - Integration",
    "version": "18.0.0.5",
    "summary": "FinLink-Integration",
    "description": """ 
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": ['tbip_base','base','tbip_integration','tbip_payment_processing','tbip_auth_jwt'],
    'images': "tbip_finlink_integration/static/description/icon.png",
    "data": [
        'security/ir.model.access.csv',
        'views/payment_order_view.xml',
        'views/integration_configuration_view.xml',
        'views/account_payment_view.xml',
        'data/finlink_sequence.xml',
        'data/bank_statement_cron.xml',
        'data/exchange_rate_cron.xml'
       
    ],
    
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
