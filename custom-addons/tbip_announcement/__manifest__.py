# Copyright 2022 Tecnativa - David Vidal
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "ImpactPro Announcement",
    "version": "18.0.0.7",
    "summary": "Notify internal users about relevant organization stuff",
    "license": "AGPL-3",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "category": "Server UX",
    "depends": ["mail"],
    "data": [
        "security/announcement_security.xml",
        "security/ir.model.access.csv",
        "views/announcement_views.xml",
        "views/announcement_tag_views.xml",
        "wizards/read_announcement_wizard.xml",
    ],
    "demo": [
        "demo/announcement_tag_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_announcement/static/src/js/announcement_dialog/**/*",
            "tbip_announcement/static/src/js/announcement_menu/**/*",
            "tbip_announcement/static/src/js/announcement_service/**/*",
        ],
    },
}
