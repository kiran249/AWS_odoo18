# -*- coding: utf-8 -*-
{
    'name': 'ImpactPRO Commitment & Obligation Lifecycle',
    'version': '18.0.0.0.14',
    'summary': 'Commitment and obligation position of an organisation and segment combination, from raised to settled.',
    'description': """
Commitment & Obligation Lifecycle dashboard.

For a fiscal year, Parent Organization, Organization, segment combination
and account, shows:

- the lifecycle: Commitment Raised, Commitment Utilized, Obligation Raised
  and Obligation Settled, each opening its movements;
- Commitment and Obligation summaries, Balance (Open) and the Budget
  Balance of the combination;
- Organization Summary (as a tree), Recent Movements, Commitments by Source
  of Fund and Outstanding in Future Years;
- movement pop-ups with search and Group by;
- Snapshot (before / after comparison) and saved Favourites.

Only segments the user may access are shown.
""",
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'depends': [
        'web',
        'account',
        'purchase',
        'tbip_base',
        'tbip_fiscal_year',
        'tbip_budget_control',
        'tbip_purchase_extension',
        'tbip_accounting_method',
        'tbip_commitment_management',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/dashboard_action.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_lifecycle_dashboard/static/src/xml/lifecycle_dashboard.xml',
            'tbip_lifecycle_dashboard/static/src/scss/lifecycle_dashboard.scss',
            'tbip_lifecycle_dashboard/static/src/js/lifecycle_dashboard.js',
        ],
    },
    'images': "tbip_lifecycle_dashboard/static/description/icon.png",
    "license": "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': True,
}
