

{
    "name": "ImpactPRO User Delegation Tier Validation",
    "summary": "Extends user delegation to support a tier "
    "validation (approval) process.",
    "version": "18.0.0.1",
    "category": "Contacts",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": [
        "tbip_user_delegation",
        "tbip_base",
        "tbip_base_tier_validation",
        "tbip_base_tier_validation_server_action",
        "tbip_tier_validation_history",
    ],
    "images": "tbip_user_delegation/static/description/icon.png",
    "data": [
        "views/user_delegation_views.xml",
    ],
}
