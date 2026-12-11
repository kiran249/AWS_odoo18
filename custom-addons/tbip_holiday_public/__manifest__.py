# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Public Holidays",
    "version": "18.0.0.1",
    "summary": "Manage public holidays and exclude them from leave requests",
    "description": """ This module makes public holidays available to the
    leave management flow. Public holidays defined per country and state are
    taken into account when computing leave durations, employee availability
    and working schedules, and each leave type can be configured to exclude
    public holidays from the requested days.
    """,
    "category": "Human Resources",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "hr_holidays",
        "tbip_calendar_public_holiday",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/hr_leave_type.xml",
        "views/menu.xml",
    ],
    "images": "tbip_account_base/static/description/icon.png",
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
