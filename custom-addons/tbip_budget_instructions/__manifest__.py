{
    'name': 'ImpactPRO Budget Instructions',
    'version': '18.0.0.7',
    'summary': 'Captures Instructions against the approved budget.',
    'description': """
""",
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_base',
        'tbip_budget_distribution',
        'mail',
    ],
    'images': "tbip_budget_instructions/static/description/icon.png",
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'data/budget_instructions_sequence.xml',
        'data/budget_instructions_mail_subtype.xml',
        'views/budget_instructions_view.xml',
        'wizard/budget_instructions_reason_wizard_view.xml',
    ],

    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
