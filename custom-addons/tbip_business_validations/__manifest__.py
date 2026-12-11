# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Business Validations",
    "summary": "Configurable business validation rules engine for Odoo",
    "description": """
        Business Validation Engine
        ===========================
        
        This module allows you to configure business validation rules without coding:
        
        * Create validation rules for any model
        * Define trigger conditions using Python expressions
        * Specify when validations should run (create/update/delete)
        * Set validity periods for time-based rules
        * Group validations for better organization
        * Trigger on specific field changes
        
    """,
    "version": "18.0.0.3",
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": ["base", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "data/server_actions.xml",
        "views/business_validation_views.xml",
    ],
    "application": False,
    "installable": True,
    "license": "OPL-1",
    "auto_install": False,
    "images": [
        "tbip_business_validations/static/description/icon.png",
    ],
}
