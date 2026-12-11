# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Print Journal Entries",
    "version": "18.0.1.1.1",
    "summary": "Print journal entries, invoices and bills as PDF with taxes and a tax summary",
    "description": """ Print any journal entry, invoice or bill as a PDF:
    its lines with taxes, debit and credit, and a tax summary.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "account",
    ],
    'images': "tbip_print_journal_entry/static/description/icon.png",
    "data": [
        "report/report_style.xml",
        "report/report.xml",
        "report/report_journal_entries.xml",
    ],
    "pre_init_hook": "pre_init_hook",
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
