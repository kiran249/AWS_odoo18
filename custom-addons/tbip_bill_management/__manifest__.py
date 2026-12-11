{
    'name': ' ImpactPRO Bill Management',
    'version': '18.0.0.45',
    'summary': 'This module manages the bill for salary,pension,off budget,continfent.',
    'description': """This module manages the bill for salary,pension,off budget,continfent.
    """,
    'category':'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'depends': ['account','project','tbip_base','tbip_advance_bill_creation','tbip_project','tbip_budget_distribution','tbip_cash_management','tbip_payment_allocation','tbip_investment_registration'],
    'data': [
            "security/ir.model.access.csv",
            "data/product_data.xml",         
            "data/sequence.xml",   
            "views/hr_employee_views.xml",
            "views/product_template_view.xml",
            "views/project_project_views.xml",
            "views/requisition_category_views.xml",
            "views/organization_account_mapping_views.xml",
            "views/government_guarantee_views.xml",
            "views/account_account_views.xml",
            "views/account_journal_views.xml",
            "views/account_move.xml",
            "wizard/bill_budget_line_selector_views.xml",
        ],
    'assets': {
        'web.assets_backend': [
            'tbip_bill_management/static/src/scss/bill_budget_line_selector.scss',
        ],
    },

    'images': "tbip_bill_management/static/description/icon.png",
    'test': [],
    'demo': [],
    'license': "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': True,
}





