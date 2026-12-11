{
    'name': 'ImpactPRO Stock Analysis By Location Reports',
    'version': '18.0.0.3',
    'summary': 'Stock position of each product in each internal location.',
    'description': """
        Shows the stock position (on hand, incoming, outgoing and forecast
        quantities) of products and product variants per internal location,
        with pivot/list analysis and PDF and XLSX reports.
    """,
    'category': 'Inventory',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['base', 'stock', 'product', 'tbip_account_assets'],
    'data': [
        'security/ir.model.access.csv',
        'views/stock_location_product_views.xml',
        'views/stock_location_product_variant_views.xml',
        'views/product_template_views.xml',
        'reports/stock_location_report.xml',
        'reports/stock_location_report_templates.xml',
        'wizards/stock_location_report_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_stock_analysis_by_location_report/static/src/js/stock_location_xlsx_handler.js',
        ],
    },
    'images': 'tbip_stock_analysis_by_location_report/static/description/icon.png',
    'demo': [],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
