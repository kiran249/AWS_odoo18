# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Integration",
    "version": "18.0.0.10",
    "summary": "ImpactPRO Integration",
    "description": """ 
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": ['account','tbip_auth_jwt','tbip_base','base'],
    "external_dependencies": {"python": ["pyjwt"]},
    'images': "tbip_integration/static/description/icon.png",
    "data": [
        'security/ir.model.access.csv',
        'data/sequence.xml',
        'views/ifmis_api_client_view.xml',
        'views/res_config_settings_view.xml',
        'views/audit_log_view.xml',
        'views/integration_configuration_view.xml',
        'views/menus_view.xml',
    ],
    
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}
