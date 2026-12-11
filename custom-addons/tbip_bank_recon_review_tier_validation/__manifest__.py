

{
    "name": "ImpactPRO Bank Reconciliation Review Tier Validation",
    "summary": "Extends bank reconciliation reviews to support a tier "
    "validation (approval) process.",
    "version": "18.0.0.2",
    "category": "Accounting/Accounting",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": [
        "tbip_account_bank_reconciliation_report",
        "tbip_base",
        "tbip_base_tier_validation",
        "tbip_base_tier_validation_server_action",
        "tbip_tier_validation_history",
    ],
    "images": "tbip_bank_recon_review_tier_validation/static/description/icon.png",
    "data": [
        "data/tier_definition_data.xml",
        "views/bank_reconciliation_review_views.xml",
    ],
}
