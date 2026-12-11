{
    "name": "ImpactPRO Project Reports",
    "version": "18.0.0.5",
    "category": "Project",
    "summary": "Project reports (PDF / XLSX) for IFMIS projects",
    "description": """
        Reports on IFMIS projects under Project > Reporting, each with a
        preview before printing, PDF and XLSX:
        - Project Financial Progress: planned vs actual per project for a fiscal year.
        - Project Profile List: projects filtered on their profile details.
        - Outstanding Approvals Ageing: pending approvals and how long they wait.
        - Rollover Projects Details: progress so far and likely by year-end.
        - Grant-Financed Programs and Projects: central to local grants.
        - Public Investment Programs and Projects: general, 1st category, priority.
        The PDF body comes from the master PDF Templates
        (ImpactPRO Configuration > PDF Templates).
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["tbip_project", "tbip_master_pdf_templates"],
    "data": [
        "security/ir.model.access.csv",
        "report/project_financial_progress_report_templates.xml",
        "report/project_profile_list_report_templates.xml",
        "report/project_approval_ageing_report_templates.xml",
        "report/project_rollover_report_templates.xml",
        "report/project_grant_financed_report_templates.xml",
        "report/project_pip_list_report_templates.xml",
        "wizard/project_financial_progress_report_wizard_views.xml",
        "wizard/project_profile_list_report_wizard_views.xml",
        "wizard/project_approval_ageing_report_wizard_views.xml",
        "wizard/project_rollover_report_wizard_views.xml",
        "wizard/project_grant_financed_report_wizard_views.xml",
        "wizard/project_pip_list_report_wizard_views.xml",
        "data/project_report_pdf_templates.xml",
        "data/project_profile_list_pdf_template.xml",
        "data/project_approval_ageing_pdf_template.xml",
        "data/project_rollover_pdf_template.xml",
        "data/project_grant_financed_pdf_template.xml",
        "data/project_pip_list_pdf_template.xml",
        "views/menu_views.xml",
    ],
    "images": ["static/description/icon.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
