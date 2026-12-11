# Copyright 2016-2020 Akretion France (<https://www.akretion.com>)
# @author: Alexis de Lattre <alexis.delattre@akretion.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

{
    "name": "ImpactPRO Account Payment Mode",
    "version": "18.0.0.1",
    "license": "AGPL-3",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "category": "Banking addons",
    "depends": ["account"],
    "data": [
        "security/account_payment_mode.xml",
        "security/ir.model.access.csv",
        "views/account_payment_method.xml",
        "views/account_payment_mode.xml",
        "views/account_journal.xml",
    ],
    "demo": ["demo/payment_demo.xml"],
    "installable": True,
}
