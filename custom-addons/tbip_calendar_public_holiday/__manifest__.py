# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Calendar Public Holiday",
    "version": "18.0.0.3",
    "summary": "Manage public holidays per country, state and year",
    "description": """ This module adds a public holiday calendar where
    holidays can be defined per year, per country and optionally restricted to
    specific states. Each holiday line can be published as a calendar event,
    and a wizard is available to generate the next year's holidays from an
    existing year.
    """,
    "category": "HR/Calendar",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "calendar",
    ],
    "data": [
        "data/data.xml",
        "security/ir.model.access.csv",
        "views/calendar_public_holiday_view.xml",
        "wizards/calendar_public_holiday_next_year_wizard.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_calendar_public_holiday/static/src/js/holiday_datepicker_patch.js',
            'tbip_calendar_public_holiday/static/src/xml/holiday_datepicker.xml',
            'tbip_calendar_public_holiday/static/src/css/holiday_datepicker.scss',
        ],
    },
    "images": "tbip_account_base/static/description/icon.png",
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
