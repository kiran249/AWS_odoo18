{
    'name': ' ImpactPRO Cash Release Plan',
    'version': '18.0.0.1.2',
    'summary': 'This module manages the customisations for the Cash Plan in the TBIP',
    'description': """ This module manages the customisations for the Cash Plan in the TBIP
    """,
    'category':'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'depends': ['account','tbip_budget_control','tbip_base'],
    'data': [
            'security/ir.model.access.csv',
            'data/cash_plan_sequence.xml',
            'views/cash_plan.xml',
            'views/res_company.xml',
            'views/account_payment_views.xml'
            
            
        ],
    'images': "tbip_cash_release_plan/static/description/icon.png",
    'test': [],
    'demo': [],
    'license': "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': True,
}





