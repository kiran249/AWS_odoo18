# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "ImpactPRO Field Length Counter",
    "version": "18.0.0.1",
    "summary": "Live character and word counter widgets for Odoo fields",
    "description": """
ImpactPRO Field Length Counter
=========================================

Provides live character and word counters for Odoo fields.

Features:
---------
* Character counter for Char fields.
* Character and word counter for Text fields.
* Configurable counter limits.
* Visual indication when the configured limit is exceeded.
* Uses the native field size when no custom character limit is provided.
* Purely visual; does not restrict typing or saving.
""",
    "category": "Productivity",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": [
        "web",
    ],
    "data": [],
    "assets": {
        "web.assets_backend": [
            "tbip_web_field_char_counter/static/src/**/*",
        ],
    },
    "images": ["static/description/icon.png"],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}