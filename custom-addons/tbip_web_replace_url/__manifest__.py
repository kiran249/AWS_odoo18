{
    "name": "ImpactPRO Url odoo Replace",
    'version': '18.0.1.0.0',
    "author": "Techno Brain Group",
    "summary": "ImpactPRO URL Replace  link",
    "website": "https://www.technobraingroup.com",
    "description":"Odoo18 Replace odoo in hyperlink",
    "category": "Extra Tools",
    "license": "LGPL-3",
    "depends": ["web",'base'],
    "application": False,
    "installable": True,
    "data": [
          'data/data.xml',
          'views/ir_config_parameter_views.xml'
      ],
    "assets": {
        "web.assets_backend": [
            "tbip_web_replace_url/static/src/**/*",
        ],
    },
    'images': "tbip_web_replace_url/static/description/icon.png",
    "installable": True,
    'uninstall_hook': '_uninstall_cleanup',
}
