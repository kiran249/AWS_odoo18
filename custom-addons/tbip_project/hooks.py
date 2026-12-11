# hooks.py
from odoo import SUPERUSER_ID

# Records from project_master_data.xml that have unique constraints on 'code'.
# On upgrade, if they exist in the DB without ir.model.data entries, Odoo will
# try to INSERT them again and hit the unique constraint. The pre_migrate_hook
# registers any such orphaned records so noupdate="1" can skip them.
_MASTER_DATA_REGISTRY = {
    'project.category': [
        ('project_category_new',           [('code', '=', '1')]),
        ('project_category_extension',     [('code', '=', '2')]),
        ('project_category_expansion',     [('code', '=', '3')]),
        ('project_category_maintenance',   [('code', '=', '4')]),
        ('project_category_ongoing',       [('code', '=', '5')]),
    ],
    'project.nature': [
        ('project_nature_capital',         [('code', '=', '1')]),
        ('project_nature_non_capital',     [('code', '=', '2')]),
        ('project_nature_hybrid',          [('code', '=', '3')]),
        ('project_nature_other',           [('code', '=', '4')]),
    ],
    'project.sub.type': [
        ('project_sub_roads',              [('code', '=', '55')]),
        ('project_sub_bridges',            [('code', '=', '66')]),
        ('project_sub_irrigation_system',  [('code', '=', '77')]),
        ('project_sub_energy_distribution',[('code', '=', '88')]),
    ],
    'project.type.output': [
        ('project_output_infrastructure',  [('code', '=', '01')]),
        ('project_output_goods_supply',    [('code', '=', '06')]),
        ('project_output_other',           [('code', '=', '70')]),
    ],
}


def _register_orphaned_master_data(env):
    """
    Create ir.model.data entries for any master-data records that exist in the
    DB but were never tracked (e.g. from a failed previous install). Once they
    have entries with noupdate=True the XML data loader will skip them on upgrade.
    """
    env = env(user=SUPERUSER_ID)
    IMD = env['ir.model.data']

    for model_name, entries in _MASTER_DATA_REGISTRY.items():
        if model_name not in env:
            continue
        Model = env[model_name]
        for xml_id, domain in entries:
            # Already tracked — nothing to do
            if IMD.search([('module', '=', 'tbip_project'), ('name', '=', xml_id)], limit=1):
                continue
            record = Model.search(domain, limit=1)
            if record:
                IMD.create({
                    'module': 'tbip_project',
                    'name': xml_id,
                    'model': model_name,
                    'res_id': record.id,
                    'noupdate': True,
                })


def _pre_migrate_hook(env, version):
    """Called before data files load on upgrade — register orphaned records."""
    _register_orphaned_master_data(env)


def _create_default_sub_statuses(env):
    """Called on post_init_hook (fresh install)"""
    _setup_sub_statuses(env)


def _create_default_sub_statuses_migrate(env, version):
    """Called on post_migrate_hook (upgrade)"""
    _setup_sub_statuses(env)


def _setup_sub_statuses(env):
    env = env(user=SUPERUSER_ID)
    SubStatus = env['sub.status']
    IrModel = env['ir.model']

    user_model    = IrModel.search([('model', '=', 'res.users')],       limit=1)
    partner_model = IrModel.search([('model', '=', 'res.partner')],     limit=1)
    project_model = IrModel.search([('model', '=', 'project.project')], limit=1)

    if not user_model or not partner_model or not project_model:
        return

    statuses = [
        ('New',         'new'),
        ('Edit',        'edit'),
        ('Active',      'active'),
        ('Inactive',    'inactive'),
        ('Suspended',   'suspended'),
        ('Blacklisted', 'blacklisted'),
    ]

    # Offered on projects only — users and partners are not closed.
    project_only_statuses = [
        ('Closed', 'closed'),
    ]

    for name, status_type in statuses:
        status = SubStatus.search([('status_type', '=', status_type)], limit=1)
        if status:
            if project_model.id not in status.model_ids.ids:
                status.write({'model_ids': [(4, project_model.id, 0)]})
            continue
        SubStatus.create({
            'name': name,
            'status_type': status_type,
            'model_ids': [(6, 0, [user_model.id, partner_model.id, project_model.id])],
        })

    for name, status_type in project_only_statuses:
        status = SubStatus.search([('status_type', '=', status_type)], limit=1)
        if status:
            if project_model.id not in status.model_ids.ids:
                status.write({'model_ids': [(4, project_model.id, 0)]})
            continue
        SubStatus.create({
            'name': name,
            'status_type': status_type,
            'model_ids': [(6, 0, [project_model.id])],
        })
