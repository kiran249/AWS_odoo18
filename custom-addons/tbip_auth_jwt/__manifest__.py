# Copyright 2021 ACSONE SA/NV
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

{
    "name": "ImpactPro Auth JWT",
    "summary": """
        JWT bearer token authentication.""",
    "description": """ This module manages the jwt authentication for the odoo api integration
    """,
    "version": "18.0.0.1",
    "license": "LGPL-3",
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    "depends": [],
    "external_dependencies": {"python": ["pyjwt", "cryptography"]},
    "data": [
            "security/ir.model.access.csv",
            "views/auth_jwt_validator_views.xml"],

    "images": "tbip_auth_jwt/static/description/icon.png",
    "demo": [],
    "installable": True,
    "application": False,
    "auto_install": False,
}
