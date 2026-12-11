# hooks.py
from odoo import SUPERUSER_ID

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
    payment_order_model = IrModel.search([('model', '=', 'payment.order')], limit=1)

    if not user_model or not partner_model or not project_model or not payment_order_model:
        return

    statuses = [
        ('New',         'new'),
        ('Edit',        'edit'),
        ('Active',      'active'),
        ('Inactive',    'inactive'),
        ('Suspended',   'suspended'),
        ('Blacklisted', 'blacklisted'),
    ]

    for name, status_type in statuses:
        status = SubStatus.search([('status_type', '=', status_type)], limit=1)
        if status:
            if payment_order_model.id not in status.model_ids.ids:
                status.write({'model_ids': [(4, payment_order_model.id, 0)]})
            continue
        SubStatus.create({
            'name': name,
            'status_type': status_type,
            'model_ids': [(6, 0, [user_model.id, partner_model.id, project_model.id, payment_order_model.id])],
        })
