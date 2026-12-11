
{
    "name": "ImpactPRO Account Move Tier Validation",
    "summary": "Extends the functionality of Account Moves to "
    "support a tier validation process.",
    "version": "18.0.1.0.32",
    "category": "Accounts",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["account","tbip_base_tier_validation","tbip_tier_validation_history","tbip_cash_management", "tbip_bill_processing", "tbip_budget_distribution","tbip_inter_government_transfer",],
    "data": ["views/account_move_view.xml"],
    "images": "tbip_account_move_tier_validation/static/description/icon.png",
    "license": "AGPL-3",
    "auto_install": False,
}
