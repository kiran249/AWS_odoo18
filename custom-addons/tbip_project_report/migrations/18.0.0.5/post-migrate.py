import re

from odoo import api, SUPERUSER_ID

# The K / M / B unit is now a note above each table (same as the budget PDF
# reports). The report templates are noupdate, so the old "Units" line is
# removed here from the ones already installed. Templates edited by users
# keep their content; only that exact line is taken out.
TEMPLATES = [
    'pdf_template_project_financial_progress',
    'pdf_template_project_profile_list',
    'pdf_template_project_approval_ageing',
    'pdf_template_project_rollover',
    'pdf_template_project_grant_financed',
    'pdf_template_project_pip_list',
]
UNITS_RE = re.compile(
    r'<p>\s*<b>\s*Units:\s*</b>\s*<br\s*/?>\s*K - Thousand; M - Million; B - Billion\s*</p>', re.I)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    for xmlid in TEMPLATES:
        template = env.ref('tbip_project_report.%s' % xmlid, raise_if_not_found=False)
        if template and template.body_html and UNITS_RE.search(str(template.body_html)):
            template.body_html = UNITS_RE.sub('', str(template.body_html))
