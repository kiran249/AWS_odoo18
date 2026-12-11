{
    "name": "ImpactPRO Remove Data Enhance",
    "version": "18.0.0.1",
    "summary": "Configurable data removal for TBIP custom models on top of tbip_data_remove",
    "description": """
        Extends ImpactPRO Remove Data Base (tbip_data_remove) for ImpactPRO:
        Removal Profiles select any model (with an optional domain) to delete,
        ordered by foreign keys and checked for blocking references before
        anything is deleted. Ships TBIP presets (Budget, Payments, Revenue &
        Bills), runs them before the core steps of Remove All, keeps the
        analytic segments and chart of accounts, and logs every run.
    """,
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": [
        "base",
        "tbip_data_remove",
    ],
    "images": "tbip_data_remove_enhancement/static/description/icon.png",
    "data": [
        "security/ir.model.access.csv",
        "data/ir_config_parameter_data.xml",
        "views/remove_data_profile_views.xml",
        "views/remove_data_log_views.xml",
        "views/res_config_settings_views.xml",
        "wizard/add_module_models_views.xml",
        "views/menu.xml",
    ],
    "post_init_hook": "post_init_hook",
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
