import logging

_logger = logging.getLogger(__name__)

# Maps xml_id → (table, lookup_column, lookup_value)
# These are the records from project_master_data.xml that have unique
# constraints on `code`. If they exist in the DB without ir.model.data
# entries (e.g. from a failed previous install), Odoo tries to INSERT them
# again on upgrade and hits the unique constraint.
# Registering them here lets noupdate="1" skip them cleanly.
_ORPHAN_REGISTRY = [
    # project.category
    ('project_category_new',            'project_category',    'project.category',    'code', '1'),
    ('project_category_maintenance',    'project_category',    'project.category',    'code', '2'),
    ('project_category_extension',      'project_category',    'project.category',    'code', '3'),
    ('project_category_expansion',      'project_category',    'project.category',    'code', '4'),
    # project.nature
    ('project_nature_capital',          'project_nature',      'project.nature',      'code', '5'),
    ('project_nature_non_capital',      'project_nature',      'project.nature',      'code', '6'),
    ('project_nature_hybrid',           'project_nature',      'project.nature',      'code', '7'),
    ('project_nature_other',            'project_nature',      'project.nature',      'code', '8'),
    # project.sub.type
    ('project_sub_roads',               'project_sub_type',    'project.sub.type',    'code', '55'),
    ('project_sub_bridges',             'project_sub_type',    'project.sub.type',    'code', '66'),
    ('project_sub_irrigation_system',   'project_sub_type',    'project.sub.type',    'code', '77'),
    ('project_sub_energy_distribution', 'project_sub_type',    'project.sub.type',    'code', '88'),
    # project.type.output
    ('project_output_infrastructure',   'project_type_output', 'project.type.output', 'code', '99'),
    ('project_output_goods_supply',     'project_type_output', 'project.type.output', 'code', '60'),
    ('project_output_other',            'project_type_output', 'project.type.output', 'code', '70'),
]


def migrate(cr, version):
    """
    Register any orphaned master-data records in ir_model_data so that
    the noupdate="1" flag in project_master_data.xml skips them on upgrade.
    Runs before data files are loaded — guaranteed by Odoo's migration order.
    """
    for xml_id, table, model, col, val in _ORPHAN_REGISTRY:
        # Skip if already tracked
        cr.execute(
            "SELECT id FROM ir_model_data WHERE module = 'tbip_project' AND name = %s",
            (xml_id,),
        )
        if cr.fetchone():
            continue

        # Find the record in the DB
        cr.execute(
            f"SELECT id FROM {table} WHERE {col} = %s LIMIT 1",  # noqa: S608
            (val,),
        )
        row = cr.fetchone()
        if not row:
            continue

        cr.execute(
            """
            INSERT INTO ir_model_data
                (name, module, model, res_id, noupdate, create_uid, write_uid, create_date, write_date)
            VALUES (%s, 'tbip_project', %s, %s, TRUE, 1, 1, NOW(), NOW())
            ON CONFLICT DO NOTHING
            """,
            (xml_id, model, row[0]),
        )
        _logger.info("tbip_project migration: registered orphaned %s (code=%s) as %s", model, val, xml_id)
