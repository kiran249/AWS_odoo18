{
    'name': 'ImpactPRO Cheque Design & Printing',
    'version': '18.0.0.4',
    'summary': 'Design cheque layouts on bank journals and print cheques from payments.',
    'description': """
Cheque design and printing for tbip_cheque_management
=====================================================
* Cheque Design tab on bank / cash journals: cheque image, font size and
  drag & drop field positions, with a live preview.
* Journal <-> chequebook mapping through the journal's Cheque Bank Account.
* "Advance Print Cheque" on payments: prints the payment's cheque leaf with
  the design of the payment journal.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'LGPL-3',
    'depends': ['web', 'account', 'tbip_cheque_management', 'tbip_payment_processing'],
    'data': [
        'security/ir.model.access.csv',
        'report/cheque_templates.xml',
        'report/cheque_report.xml',
        'views/bank_cheque_views.xml',
        'views/cheque_configure_template.xml',
        'views/account_journal_views.xml',
        'views/account_payment_views.xml',
        'views/payment_order_views.xml',
        'wizard/cheque_print_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_dynamic_bank_cheque_print/static/src/js/cheque_configure.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
