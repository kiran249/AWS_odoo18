from . import models


def pre_init_hook(env):
    """
    Remove stale ir.ui.view records that were created by earlier versions of
    this module (18.0.0.4 / 18.0.0.5 / 18.0.0.6) which inherited the shared
    view_budget_ceiling_tier1_detail_list via xpath.  Those records cause an
    UncaughtPromiseError ("tier1_state field is undefined") because another
    installed module adds tier1_state to that shared view.

    Odoo re-loads ir.ui.view data AFTER __init__, so we delete the stale
    records here, before the new arch is written, to avoid a composed-view
    validation error mid-upgrade.
    """
    stale_xmlids = [
        'tbip_budget_circular_pdf_report.view_tier1_detail_list_print_col',
        'tbip_budget_circular_pdf_report.view_auth_doc_record_list_print_col',
        'tbip_budget_circular_pdf_report.view_budget_circular_document_print_col',
    ]
    for xmlid in stale_xmlids:
        try:
            record = env.ref(xmlid, raise_if_not_found=False)
            if record:
                record.unlink()
        except Exception:
            pass
