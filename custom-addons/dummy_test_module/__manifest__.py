{
    'name': 'Dummy Test Module',
    'version': '18.0.2.0.10',
    'summary': 'A simple module for testing Odoo installation',
    'category': 'Tools',
    'author': 'Test',
    'license': 'LGPL-3',
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'views/dummy_test_views.xml',
    ],
    'installable': True,
    'application': True,
}
