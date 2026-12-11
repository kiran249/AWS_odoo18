import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Create and populate account_move_line.tbip_project_id before the ORM
    loads the field.

    billed_amount, payments_made and payments_pending become stored in this
    release, which requires a real relation from the project to its bill lines.
    Adding that stored computed column the ordinary way would make Odoo compute
    it in Python for every row of account_move_line - hours on a live ledger.
    Creating the column here first means the ORM finds it already present and
    skips the mass recompute; the SQL below mirrors _compute_tbip_project_id.

    A distribution key may be several comma-separated analytic ids ("5,7"), so
    the key is split before matching.
    """
    cr.execute("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'account_move_line' AND column_name = 'tbip_project_id'
    """)
    if cr.fetchone():
        _logger.info("tbip_project: account_move_line.tbip_project_id already present")
        return

    cr.execute("""
        ALTER TABLE account_move_line
        ADD COLUMN tbip_project_id INTEGER
        REFERENCES project_project(id) ON DELETE SET NULL
    """)
    cr.execute("""
        UPDATE account_move_line aml
        SET tbip_project_id = p.id
        FROM project_project p
        WHERE p.account_id IS NOT NULL
          AND aml.analytic_distribution IS NOT NULL
          AND EXISTS (
              SELECT 1
              FROM jsonb_object_keys(aml.analytic_distribution) AS k
              WHERE p.account_id::text = ANY(string_to_array(k, ','))
          )
    """)
    linked = cr.rowcount
    cr.execute("""
        CREATE INDEX IF NOT EXISTS account_move_line_tbip_project_id_index
        ON account_move_line (tbip_project_id)
        WHERE tbip_project_id IS NOT NULL
    """)
    _logger.info("tbip_project: linked %s move line(s) to a project", linked)
