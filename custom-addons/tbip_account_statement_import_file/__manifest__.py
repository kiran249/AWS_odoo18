# Copyright 2004-2020 Odoo S.A.
# Copyright 2020 Akretion France (http://www.akretion.com/)
# @author: Alexis de Lattre <alexis.delattre@akretion.com>
# Licence LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

{
    "name": "ImpactPRO Import Statement Files",
    "category": "Accounting",
    "version": "18.0.0.1",
    "license": "LGPL-3",
    "depends": ["tbip_account_statement_import_base"],
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "data": [
        "security/ir.model.access.csv",
        "wizard/account_statement_import_view.xml",
        "views/account_journal.xml",
    ],
    "demo": [
        "demo/partner_bank.xml",
    ],
    "installable": True,
}
