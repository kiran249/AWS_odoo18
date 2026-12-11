# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "ImpactPRO Vendor Management",
    "version": "18.0.0.12",
    "sequence": 102,
    "summary": "This module manages and validate vendor management flow",
    "description": "This module enables the feature for vendor management",
    "category": "Purchase",
    "author": "Techno Brain Group",
    "company": "Techno Brain Shared Services Private Limited",
    "maintainer": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": [
        "tbip_base",
        "tbip_ifmis_procurement",
        "tbip_web_field_char_counter"
    ],
    "data": [
        "data/ir_sequence_data.xml",
        "security/ir.model.access.csv",
        "views/bank_acc_special_char_views.xml",
        "views/major_change_configuration_views.xml",
        "views/res_partner_bank_views.xml",
        "views/res_partner_views.xml",
        "views/beneficiary_type_views.xml"
    ],
    "images": ["static/description/icon.png"],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
}