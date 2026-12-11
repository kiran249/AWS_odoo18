{
    'name': 'ImpactPRO Revision',
    'version': '18.0.0.0.5',
    'summary': 'Dynamically enables revision feature on any model via configuration.',
    'description': """
    Enables Create Revision and Restore workflows on any Odoo model via configurating in revison config.
    Archives the current record, creates a working copy, and tracks the full revision
    family with access control, audit trail — no per-model code required.
    """,
    'category': 'Tools',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'base',
        'mail',                            
        'tbip_base_tier_validation',     
        'tbip_tier_validation_history', 
    ],
    'data': [
        # 'security/revision_security.xml',
        'security/ir.model.access.csv',
        'wizard/revision_create_wizard_view.xml',
        'wizard/revision_restore_wizard_view.xml',
        'views/revision_config_view.xml',
        'views/revision_menu.xml',

        # 'data/revision_config_data.xml'
    ],
    'images': "tbip_budget_plan_tier_validation/static/description/icon.png",

    'license': 'LGPL-3',
    'application': True,
    'installable': True,
}
