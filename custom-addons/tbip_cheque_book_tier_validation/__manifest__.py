# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Cheque Book Tier Validation",
    "version": "18.0.0.2",
    "summary": "Tier validation for Cheque Books",
    "description": """ This module extends the IFMIS Cheque Books
    functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_cheque_management",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward"
    ],
    'images': "tbip_cheque_book_tier_validation/static/description/icon.png",
    "data": [
       "views/cheque_book_views.xml",
       "data/tier_definition_data.xml",
    ],
    
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
