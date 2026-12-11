{
    "name": "ImpactPRO Fiscal year closing",
    "summary": "Generic fiscal year closing wizard",
    "version": "18.0.1.0.3",
    "category": "Accounting & Finance",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "installable": True,
    "depends": [
        "account","tbip_fiscal_year","tbip_base"
    ],
    "data": [
        "security/account_fiscalyear_closing_security.xml",
        "security/ir.model.access.csv",
        "views/account_fiscalyear_closing_views.xml",
        "views/account_fiscalyear_closing_template_views.xml",
        "views/account_move_views.xml",
        "wizards/account_fiscal_year_closing_unbalanced_move_views.xml",
        "views/draft_review_views.xml",
        "views/menu.xml",
    ],

    'images': "tbip_account_fiscal_year_closing/static/description/icon.png",
}
