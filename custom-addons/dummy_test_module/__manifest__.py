{
    'name': 'Dummy Test Module',
    'version': '18.0.7.0.7',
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
