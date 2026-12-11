# Copyright 2016 Tecnativa - Jairo Llopis
# Copyright 2017 Tecnativa - Pedro M. Baeza
# Copyright 2019 ForgeFlow S.L. - Lois Rilo <lois.rilo@forgeflow.com>
# 2020 NextERP Romania
# Copyright 2021 Tecnativa - João Marques
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "ImpactPRO Mail Debrand",
    "summary": """Remove Odoo branding in sent emails
                Removes anchor <a href odoo.com togheder with it's parent
                ( for powerd by) form all the templates
                removes any 'odoo' that are in tempalte texts > 20characters
                Removes the 'Unfollow' link/span added by Odoo notification emails
                """,
    "description": """Remove Odoo branding in sent emails
                    Removes anchor <a href odoo.com togheder with it's parent
                    ( for powerd by) form all the templates
                    removes any 'odoo' that are in tempalte texts > 20characters
                    Removes the 'Unfollow' link/span added by Odoo notification emails
                    """,
    "version": "18.0.1.0.1",
    "category": "Social Network",
    "website": "https://www.technobraingroup.com",
    "data": ["views/res_config_settings_views.xml"],
    "author": 'Techno Brain Group',
    "license": "AGPL-3",
    "depends": ["mail",'tbip_base'],
    'installable': True,
    'auto-install': False,
    'application': False,
}