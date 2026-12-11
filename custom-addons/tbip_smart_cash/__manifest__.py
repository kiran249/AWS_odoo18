{
    'name': 'ImpactPRO Smart Cash Management',
    'version': '18.0.0.0.10',
    'summary': 'Smart Cash card-based imprest payment process for IFMIS',
    'description': """
      Implements the IFMIS Smart Cash Payment Process using native Odoo 18
      accounting objects.
      """,
    'category': 'Accounting/Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'account','tbip_base','tbip_bill_management','tbip_ifmis_procurement'
    ],
    'data': [
   
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'reports/report.xml',
        'reports/bank_advice_template.xml',
        'reports/report_smart_cash_confirmation_document.xml',
        'views/res_config_settings_views.xml',
        'views/product_template_views.xml',
        'views/account_move_views.xml',
        'views/account_journal_views.xml',
        'views/smart_cash_request_views.xml',
        'views/menus.xml',
    ],
    'images': 'tbip_smart_cash/static/description/icon.png',
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
