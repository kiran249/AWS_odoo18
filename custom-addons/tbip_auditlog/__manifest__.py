# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Audit Log",
    "version": "18.0.0.1",
    "summary": "Track changes done to any model, log access (login) attempts, "
    "and access (read) to any model",
    "description": """ This module logs changes (create/write/unlink) done on
    selected models and rules, and logs HTTP requests and sessions
    (login attempts, access). Audit log rules can be configured per
    model to choose which operations to log.
    """,
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "base",
    ],
    "data": [
        "security/res_groups.xml",
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/auditlog_view.xml",
        "views/http_session_view.xml",
        "views/http_request_view.xml",
    ],
    'images': 'tbip_auditlog/static/description/icon.png',
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}
