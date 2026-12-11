{
    'name': 'ImpactPRO Commitment Management',
    'version': '18.0.0.9',
    'summary': 'Commitment Management for POs, Vendor Bills nd Contracts.',
    'description': """
        This module manages Commitments for POs, Vendor Bills nd Contracts.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['account', 'tbip_fiscal_year', 'tbip_base', 'tbip_budget_control', 'tbip_dmfas_integration', 'tbip_bill_management', 'tbip_purchase_extension', 'tbip_cash_management'],
    'data': [
                'security/ir.model.access.csv',
                'data/commitment_sequence.xml',
                'views/commitment_entry_views.xml',
                'views/menu.xml',
    ],

    'images': 'tbip_commitment_management/static/description/icon.png',
    'demo': [],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
