
{
    "name": "ImpactPRO Currency Old Rate Notify",
    "version": "18.0.1.0.0",
    "category": "Accounting",
    "license": "AGPL-3",
    "summary": "Notify accounting managers when currency rates are too old",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": ["account", "tbip_web_notify"],
    "data": [
        "data/ir_config_parameter.xml",
        "data/ir_cron.xml",
        "wizards/res_config_settings.xml",
    ],
    'images': "tbip_currency_old_rate_notify/static/description/icon.png",
}
