{
    "name": "ImpactPRO Account Fiscal Year Closing Range",
    "summary": "Allow mapping account ranges in fiscal year closing",
    "version": "18.0.1.0.1",
    "category": "Accounting & Finance",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "installable": True,
    "depends": [
        "tbip_account_fiscal_year_closing",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/account_fiscalyear_closing_views.xml",
        "views/account_fiscalyear_closing_template_views.xml",
        "wizards/mapping_range_wizard.xml",
    ],
    'images': "tbip_account_fiscal_year_closing_range/static/description/icon.png",
}
