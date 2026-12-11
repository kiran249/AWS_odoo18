{
    'name': ' ImpactPRO Purchase Order Extension',
    'version': '18.0.0.1.43',
    'summary': 'This module manages the customisations for the Purchase Order in the TBIP',
    'description': """ This module manages the customisations for the Purchase Order in the TBIP
    """,
    'category':'Purchase',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'depends': ['purchase','tbip_base','stock', 'tbip_ifmis_procurement'],
    'data': [
            'security/ir.model.access.csv', 
            'data/purchase_order_sequence.xml',
            'views/purchase_order_views.xml',
            'views/stock_picking_views.xml',
            'views/analytic_account_line_views.xml',
            'views/res_config_settings_views.xml',
            'wizard/tolerance_justification_view.xml',
            'wizard/purchase_order_cancellation_wizard_views.xml',
            'wizard/budget_line_selector_views.xml'
        ],
    'assets': {
    'web.assets_backend': [
        'tbip_purchase_extension/static/src/js/analytic_distribution_patch.js',
    ],
    },    
    "images": "tbip_purchase_extension/static/description/icon.png",
    'test': [],
    'demo': [],
    "license": "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': True,
}





