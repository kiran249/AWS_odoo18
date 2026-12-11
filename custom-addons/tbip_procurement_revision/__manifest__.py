# Copyright 2013 Agile Business Group sagl (<http://www.agilebg.com>)
# Copyright 2016 Serpent Consulting Services Pvt. Ltd.
# Copyright 2018 Dreambits Technologies Pvt. Ltd. (<http://dreambits.in>)
# Copyright 2020 Ecosoft Co., Ltd. (<http://ecosoft.co.th>)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "ImpactPRO Procurement Revision",
    "version": "18.0.0.8",
    "sequence": 100,
    "summary": "This module enables the feature for procurement plan revision",
    "description": "This module enables the feature for procurement plan revision.",
    "category": "Purchase",
    "author": "Techno Brain Group",
    "company": "Techno Brain Shared Services Private Limited",
    "maintainer": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": [
        "tbip_base_revision",
        "tbip_ifmis_procurement",
    ],
    "data": [
        # "data/action_cancel_procurement_plan.xml",
        "security/ir.model.access.csv",
        "view/procurement_plan.xml",
        "wizard/procurement_plan_restore_wizard_view.xml",
    ],
    "images": ["static/description/icon.png"],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}