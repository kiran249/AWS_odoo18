
{
    "name": "ImpactPRO Account Usability",
    "version": "18.0.0.1",
    "category": "Accounting",
    "license": "LGPL-3",
    "summary": "Adds missing menu entries for Account module and"
    " adds the option to enable Saxon Accounting",
    "author": "Techno Brain Group",
    "maintainer": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": ["tbip_base", "account"],
    "data": [
        "data/ir_module_category.xml",
        "security/res_groups.xml",
        "views/menu.xml",
        "views/res_config_settings_views.xml",
        "views/view_account_bank_statement.xml",
        "views/view_account_group.xml",
        "views/view_account_tag.xml",
        "views/view_account_move_line.xml",
    ],
    "images": "tbip_account_usability/static/description/icon.png",
    "demo": ["demo/res_groups.xml"],
    "installable": True,
    "auto_install": False,
    "application": False
}