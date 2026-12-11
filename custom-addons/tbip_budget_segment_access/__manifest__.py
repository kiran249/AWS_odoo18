{
    'name': 'ImpactPRO Budget Segment Access',
    'version': '18.0.0.1',
    'summary': 'Row-level access rules based on allowed Segment 1 per user.',
    'description': """This module manages the row-level access rules based on allowed Segment 1 per user.
Restricts users with allowed_segment1_ids to only see records whose segment1 is within
their allowed organisation hierarchy across all budget transactional models.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_base',
        'tbip_budget_control',
        'tbip_budget_distribution',
        'tbip_budget_allocation',
        'tbip_budget_funds',
        'tbip_budget_contingency',
        'tbip_budget_surrender',
        'tbip_budget_adjustments',
    ],
    'data': [
        'security/segment_access_rules.xml',
    ],
    'images': 'tbip_budget_segment_access/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}