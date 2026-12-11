from . import models


# Records that were first shipped inside tbip_project_report 18.0.0.6 (some
# servers have them): moved to this module before its data loads, so the
# template and its user edits are kept and nothing is created twice.
MOVED_XMLIDS = (
    'paperformat_project_print',
    'action_report_project_print',
    'report_project_print',
    'view_project_form_print_layout',
    'pdf_template_project_profile',
)


def pre_init_hook(env):
    env.cr.execute("""
        UPDATE ir_model_data SET module = 'tbip_project_pdf_report'
         WHERE module = 'tbip_project_report' AND name IN %s
    """, (MOVED_XMLIDS,))
