# Copyright 2023 Akretion France (http://www.akretion.com/)
# @author: Alexis de Lattre <alexis.delattre@akretion.com>
# Licence LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

{
    "name": "impactPRO Bank Statement Base",
    "version": "18.0.0.1",
    "category": "Accounting",
    "license": "LGPL-3",
    "summary": "Base module for Bank Statements",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": ["account"],
    "data": [
        "views/account_bank_statement_line.xml",
        "views/account_bank_statement.xml",  # Keep order
    ],
    "installable": True,
}
