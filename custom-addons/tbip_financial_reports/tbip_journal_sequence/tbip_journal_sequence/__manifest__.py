# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Journal Sequence",
    "version": "18.0.0.0.5",
    "summary": "Journal Sequence management for Odoo 18",
    "description": """ This module provides journal-wise sequence
    management for accounting entries in Odoo 18.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": [
        "account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/account_data.xml",
        "views/account_journal.xml",
        "views/account_move.xml",
    ],
    'images': "tbip_journal_sequence/static/description/icon.png",
    "license": "OPL-1",
    "installable": True,
    "auto_install": False,
    "application": False,
}
