{
    'name': 'ImpactPRO Approval History Report',
    'version': '18.0.0.2',
    'summary': 'Approval History Report of tier validated documents.',
    'description': """
        Approval History Report (HTML preview, PDF and Excel) of every tier
        validated model.
    """,
    'category': 'Tools',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_base_tier_validation',
    ],
    'data': [
        'security/ir.model.access.csv',
        'wizard/approval_history_report_wizard_views.xml',
        'report/approval_history_report_templates.xml',
    ],
    'assets': {},
    'images': "tbip_approval_history_report/static/description/icon.png",
    'demo': [],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
