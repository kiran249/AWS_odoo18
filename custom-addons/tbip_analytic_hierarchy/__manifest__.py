{
    'name': 'ImpactPRO Analytic Hierarchy',
    'version': '18.0.0.6',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'category': 'Accounting/Analytic',
    'summary': 'Hierarchy (org chart) view for Analytic Accounts',
    'description': """
ImpactPRO Analytic Hierarchy
============================
Adds a hierarchical org-chart style view to Analytic Accounts, allowing users
to visualize the parent-child structure of analytic accounts in an interactive
tree. Hierarchy nodes display the analytic account name, code, and support
color-coding for quick visual grouping and also added org view and hover effect for analytic hierarchy.

Features
--------
* Dedicated Hierarchy view for ``account.analytic.account``
* Color picker support on analytic account records
* Hover and color effect on anaytic hierarchy chart
* Hierarchy and org added to the standard Analytic Accounts view switcher
  (alongside List, Kanban, and Form)
    """,
    'depends': [
        'web','analytic',
    ],
    'data': [
        'views/account_analytic_account_views.xml',
	    'views/ir_module_module_views.xml',
        'views/ir_ui_menu_views.xml',
        'views/account_analytic_account_org_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_analytic_hierarchy/static/src/analytic_org_chart_hover.scss',
	        'tbip_analytic_hierarchy/static/src/highcharts_loader.js',
            'tbip_analytic_hierarchy/static/src/org_view.scss',
            'tbip_analytic_hierarchy/static/src/org_renderer.xml',
            'tbip_analytic_hierarchy/static/src/org_controller.xml',
            'tbip_analytic_hierarchy/static/src/org_arch_parser.js',
            'tbip_analytic_hierarchy/static/src/org_model.js',
            'tbip_analytic_hierarchy/static/src/org_renderer.js',
            'tbip_analytic_hierarchy/static/src/org_controller.js',
            'tbip_analytic_hierarchy/static/src/org_view.js',
        ],
    },
    'images': '/tbip_analytic_hierarchy/static/description/icon.png',
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
