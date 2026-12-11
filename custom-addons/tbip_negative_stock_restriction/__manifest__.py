{
    'name': 'ImpactPRO Negative Stock Restriction',
    'version': '18.0.0.1',
    'category': 'Inventory',
    'summary': 'Disallow negative stock levels by default',
    'description': 'Prevents stock quant quantity from going negative. '
                   'Negative stock can be allowed per product, product category, or location.',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'module_type': 'official',
    'depends': ['stock'],
    'data': [
        'views/product_product_views.xml',
        'views/stock_location_views.xml',
    ],
    'images': 'tbip_negative_stock_restriction/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
