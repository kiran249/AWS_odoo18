{
    'name': 'ImpactPRO Budget Distribution',
    'version': '18.0.2.9',
    'summary': 'This module manages the customisations for the Budget Distribution Module.',
    'description': """This module manages the customisations for the Budget Distribution Module.
Adds the Distribution menu under Budget, with an Advance Budget submenu and its
underlying advance.budget model with segmented planning lines.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['tbip_base', 'tbip_budget_control', 'account', 'analytic','tbip_fiscal_year','tbip_web_m2o_preview','mail'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'views/account_fiscal_year_view.xml',
        'views/advance_budget_views.xml',
        'views/budget_distribution_t1_views.xml',
        'views/account_account_views.xml',
        'views/approved_budget_views.xml',
        'views/account_analytic_line.xml',
        'views/analytic_plan_view.xml',
        'wizard/approved_budget_summary_import_wizard_view.xml',
        'wizard/approved_budget_line_reason_wizard.xml',
        'wizard/budget_allocation_mass_update_wizard_view.xml',
        'views/budget_allocation_parameters_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_distribution/static/src/js/advance_budget_labels.js',
            'tbip_budget_distribution/static/src/css/advance_budget.css',
        ],
    },
    'images': 'tbip_budget_distribution/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
