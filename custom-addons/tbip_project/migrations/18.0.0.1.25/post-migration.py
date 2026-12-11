import logging

_logger = logging.getLogger(__name__)

# Columns left behind when the Asset Details fields were commented out along
# with the tbip_account_asset_management dependency.
_ORPHANED_COLUMNS = [
    'asset_category_id',
    'asset_sub_category_id',
    'asset_id',
    'is_asset_maintenance',
]


def migrate(cr, version):
    """Drop the orphaned Asset Details columns from project_project.

    Commenting the fields out leaves the columns in place, and three of them
    carry foreign keys into account_asset_group / account_asset. Those keys
    would block uninstalling tbip_account_asset_management even though nothing
    in tbip_project references it any more, so the columns are dropped here.

    Data loss is intended and limited to the three asset references plus the
    derived is_asset_maintenance flag. Restoring the feature means restoring
    the fields, the view block and the depends entry - the columns are then
    recreated empty by the ORM.
    """
    for column in _ORPHANED_COLUMNS:
        cr.execute("""
            SELECT 1 FROM information_schema.columns
            WHERE table_name = 'project_project' AND column_name = %s
        """, (column,))
        if not cr.fetchone():
            continue
        cr.execute(
            'ALTER TABLE project_project DROP COLUMN IF EXISTS "%s" CASCADE'
            % column
        )
        _logger.info("tbip_project: dropped orphaned column project_project.%s",
                     column)

    # Leave no stale field definitions behind for the dropped columns.
    cr.execute("""
        DELETE FROM ir_model_fields
        WHERE model = 'project.project' AND name IN %s
    """, (tuple(_ORPHANED_COLUMNS),))
    if cr.rowcount:
        _logger.info("tbip_project: removed %s stale ir.model.fields entr(ies)",
                     cr.rowcount)
