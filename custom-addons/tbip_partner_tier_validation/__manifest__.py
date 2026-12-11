# Copyright 2019 Open Source Integrators
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "ImpactPRO Partner Tier Validation",
    "summary": "Support a tier validation process for Contacts",
    "version": "18.0.0.0.18",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "category": "Contact",
    "license": "AGPL-3",
    "installable": True,
    "depends": ["contacts","tbip_base_tier_validation","tbip_base","tbip_tier_validation_history"],
    "images": "tbip_partner_tier_validation/static/description/icon.png",
    "data": [
        "data/tier_definition.xml",
        "views/res_partner_view.xml",
        "views/res_company_views.xml"
    ],
    
}
