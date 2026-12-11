import json
import logging

_logger = logging.getLogger(__name__)


def _ids_by_type(cr, table):
    cr.execute('SELECT type, id FROM %s ORDER BY id' % table)
    found = {}
    for typ, rec_id in cr.fetchall():
        found.setdefault(typ, rec_id)
    return found


def _set(cr, table, rec_id, code, name=None, typ=None):
    sets, params = ['code = %s'], [code]
    if name:
        sets.append('name = %s::jsonb')
        params.append(json.dumps({'en_US': name}))
    if typ:
        sets.append('type = %s')
        params.append(typ)
    params.append(rec_id)
    cr.execute('UPDATE %s SET %s WHERE id = %%s' % (table, ', '.join(sets)), params)


def _register_xmlid(cr, name, model, res_id):
    cr.execute("""
        SELECT 1 FROM ir_model_data WHERE module = 'tbip_project' AND name = %s
    """, (name,))
    if not cr.fetchone():
        cr.execute("""
            INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
            VALUES ('tbip_project', %s, %s, %s, true)
        """, (name, model, res_id))


def _repoint(cr, table, old_id, new_id):
    """Point every reference to project_category old_id at new_id."""
    cr.execute("""
        SELECT kcu.table_name, kcu.column_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
        JOIN information_schema.constraint_column_usage ccu
          ON tc.constraint_name = ccu.constraint_name
        WHERE tc.constraint_type = 'FOREIGN KEY' AND ccu.table_name = %s
    """, (table,))
    for ref_table, ref_column in cr.fetchall():
        cr.execute('UPDATE "%s" SET "%s" = %%s WHERE "%s" = %%s'
                   % (ref_table, ref_column, ref_column), (new_id, old_id))


def migrate(cr, version):
    """Project segment codes per the Project Planning document (Aug-2026).

    Category (Level 1): 1 New Asset / Scheme, 2 Extension, 3 Expansion,
    4 Repair / Maintenance (one category), 5 Ongoing / Migrated.
    Nature (Level 2): 1 Capital, 2 Non-Capital, 3 Hybrid, 4 Other.
    Type of Project (Level 3): Infrastructure 01, Goods & Supplies 06; the
    other types come in from the data file.

    Runs before the data file loads so its new records (Ongoing / Migrated
    code 5, the new types) do not collide with the old codes. Project codes
    already generated keep the old digits.
    """
    cat = _ids_by_type(cr, 'project_category')
    if cat:
        maint, repair = cat.get('maintenance'), cat.get('repair')
        if maint and repair:
            # One Repair / Maintenance category: move Repair's projects onto it.
            _repoint(cr, 'project_category', repair, maint)
        # Free the codes first (code is unique, one character).
        for temp, typ in zip('abcde', ('new', 'extension', 'expansion', 'maintenance', 'repair')):
            if cat.get(typ):
                cr.execute('UPDATE project_category SET code = %s WHERE id = %s',
                           (temp, cat[typ]))
        if cat.get('new'):
            _set(cr, 'project_category', cat['new'], '1', 'New Asset / Scheme')
        if cat.get('extension'):
            _set(cr, 'project_category', cat['extension'], '2')
        if cat.get('expansion'):
            _set(cr, 'project_category', cat['expansion'], '3')
        if maint:
            _set(cr, 'project_category', maint, '4', 'Repair / Maintenance')
        elif repair:
            _set(cr, 'project_category', repair, '4', 'Repair / Maintenance', 'maintenance')
            repair = False
        if repair and not cat.get('ongoing'):
            # The emptied Repair record becomes Ongoing / Migrated.
            _set(cr, 'project_category', repair, '5', 'Ongoing / Migrated', 'ongoing')
            _register_xmlid(cr, 'project_category_ongoing', 'project.category', repair)
        elif repair:
            cr.execute('UPDATE project_category SET active = false, code = %s WHERE id = %s',
                       ('9', repair))

    nat = _ids_by_type(cr, 'project_nature')
    for typ, code in (('capital', 'a'), ('non_capital', 'b'), ('hybrid', 'c'), ('other', 'd')):
        if nat.get(typ):
            cr.execute('UPDATE project_nature SET code = %s WHERE id = %s', (code, nat[typ]))
    for typ, code in (('capital', '1'), ('non_capital', '2'), ('hybrid', '3'), ('other', '4')):
        if nat.get(typ):
            cr.execute('UPDATE project_nature SET code = %s WHERE id = %s', (code, nat[typ]))

    out = _ids_by_type(cr, 'project_type_output')
    if out.get('infrastructure'):
        _set(cr, 'project_type_output', out['infrastructure'], '01')
    if out.get('goods_supply'):
        _set(cr, 'project_type_output', out['goods_supply'], '06', 'Goods & Supplies')

    _logger.info("tbip_project: project segment codes renumbered (category, nature, type).")
