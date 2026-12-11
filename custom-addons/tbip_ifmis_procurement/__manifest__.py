{
    'name': 'ImpactPRO Procurement Management',
    'version': '18.0.0.0.95',
    'summary': 'Manage annual procurement plans and purchase requisitions within IFMIS.',
    'description': """
        This module streamlines the procurement process for various departments within IFMIS. 
        It enables departments to submit their annual procurement plans for goods, works, and services, 
        and facilitates the management of purchase requisitions through a structured approval workflow, 
        ensuring compliance with budget availability.
    """,
    'category': 'Purchase',
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    'license': 'LGPL-3',
    'depends': ['tbip_base','analytic','purchase','hr','purchase_requisition','tbip_fiscal_year','tbip_budget_control','tbip_budget_tier_validation'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/procurement_sequence.xml',
        'data/planning_calendar_cron.xml',
        'views/res_config_settings_view.xml',
        'wizards/cancel_reason_wiz_views.xml',
        'wizards/carry_forward_wizard_views.xml',
        # 'wizards/consolidated_line_return_wizard_views.xml',
        # 'wizards/pp_cancel_reason.xml',
        'views/purchase_requisition_views.xml',
        'views/purchase_requisition_line_view.xml',
        'views/product_categ_view.xml',
        'views/sub_status_views.xml',
        'views/procurement_plan_view.xml',
        'views/procurement_plan_line.xml',
        'views/procurement_plan_consolidated.xml',
        
        'views/purchase_agreement_view.xml',
        'views/account_analytic_account.xml',
        'views/planning_calendar_view.xml',
        'views/procurement_methods_view.xml',
        'views/procurement_tier_one_consolidated.xml',
        # 'views/purchase_order_views.xml',
        'views/menu_views.xml',
        

    ],
    'assets': {
        'web.assets_backend': [
            'tbip_ifmis_procurement/static/src/css/unit_status_list.css',
            'tbip_ifmis_procurement/static/src/css/plan_lines.css',
            'tbip_ifmis_procurement/static/src/unit_board/unit_submission_board.js',
            'tbip_ifmis_procurement/static/src/unit_board/unit_submission_board.xml',
            'tbip_ifmis_procurement/static/src/unit_board/unit_submission_board.scss',
        ],
    },
    'images': ['tbip_ifmis_procurement/static/description/icon.png'],

    'application': True,
    'installable': True,
}
