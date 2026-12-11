import base64
from odoo import SUPERUSER_ID
from odoo.modules.module import get_module_resource
from odoo.tools.misc import file_path




def _set_company_assets(env):
    env = env(user=SUPERUSER_ID)

    company = env['res.company'].browse(env.company.id)
    if not company.exists():
        return

    
    logo_path = file_path('tbip_base/static/img/company.png')
    if not logo_path:
        return

    with open(logo_path, 'rb') as f:
        logo_base64 = base64.b64encode(f.read())

    company.write({
        'logo': logo_base64,
        'appbar_image': logo_base64,
    })

    
    favicon_path = file_path('tbip_base/static/description/icon.png')
    if favicon_path and hasattr(company, 'favicon'):
        with open(favicon_path, 'rb') as f:
            company.favicon = base64.b64encode(f.read())



# def _cleanup_unused_accounts(env):
#     env.cr.execute("""
#         DELETE FROM account_account a
#         WHERE NOT EXISTS (
#             SELECT 1 FROM account_journal j
#                 WHERE j.suspense_account_id = a.id
#                    OR j.default_account_id = a.id
#         )
#         AND NOT EXISTS (
#             SELECT 1 FROM account_payment_method_line p
#                 WHERE p.payment_account_id = a.id
#         )
#         AND NOT EXISTS (
#             SELECT 1 FROM account_tax_repartition_line t
#                 WHERE t.account_id = a.id
#         )
#         AND NOT EXISTS (
#             SELECT 1 FROM account_fiscal_position_account f
#                 WHERE f.account_src_id = a.id
#                    OR f.account_dest_id = a.id
#         )
#         AND NOT EXISTS (
#             SELECT 1 FROM account_move_line aml
#                 WHERE aml.account_id = a.id
#         );
#     """)



def _add_all_users_to_analytic_group(env):
    env = env(user=SUPERUSER_ID)

    group = env.ref(
        'analytic.group_analytic_accounting',
        raise_if_not_found=False
    )
    if not group:
        return

    users = env['res.users'].search([])
    group.write({
        'users': [(4, user.id) for user in users]
    })
    
    
def _create_default_sub_statuses(env):
    env = env(user=SUPERUSER_ID)

    SubStatus = env['sub.status']
    IrModel = env['ir.model']

    user_model = IrModel.search([('model', '=', 'res.users')], limit=1)
    partner_model = IrModel.search([('model', '=', 'res.partner')], limit=1)

    if not user_model or not partner_model:
        return

    statuses = [
        ('New', 'new'),
        ('Edit', 'edit'),
        ('Active', 'active'),
        ('Inactive', 'inactive'),
        ('Suspended', 'suspended'),
        ('Blacklisted', 'blacklisted'),
    ]

    for name, status_type in statuses:
        status = SubStatus.search(
            [('status_type', '=', status_type)],
            limit=1
        )
        if status:
            continue

        SubStatus.create({
            'name': name,
            'status_type': status_type,
            'model_ids': [
                (6, 0, [user_model.id, partner_model.id])
            ],
        })
        
        


def _install_country_l10n_modules(env):
    env = env(user=SUPERUSER_ID)

    company = env.company
    country = company.country_id
    if not country or not country.code:
        return

    module_name = f"l10n_{country.code.lower()}"

    Module = env['ir.module.module']
    module = Module.search([
        ('name', '=', module_name),
        ('state', 'not in', ('installed', 'to install', 'to upgrade'))
    ], limit=1)

    if module:
        module.button_install()

        
        
        
def _create_default_analytic_plans(env):
    env = env(user=SUPERUSER_ID)

    AnalyticPlan = env['account.analytic.plan']
    Company = env['res.company']

    plans = [
        ('Organization', 'segment1'),
        ('CounterParty', 'segment2'),
        ('Program', 'segment3'),
        ('Geo-Location', 'segment4'),
        ('Source of Fund', 'segment5'),
        ('Project', 'segment6'),
        ('COFOG', 'segment7'),
        ('Sector', 'segment8'),
    ]

    for name, segment in plans:
        plan = AnalyticPlan.search([
            ('name', '=', name)
        ], limit=1)

        if plan:
            if plan.segments != segment:
                plan.write({'segments': segment})
        else:
            AnalyticPlan.create({
                'name': name,
                'segments': segment,
            })
            
    
    company = Company.browse(1)
    if company.exists():
        first_four_plans = AnalyticPlan.search([
            ('segments', 'in', ['segment1', 'segment2', 'segment3', 'segment4'])
        ])

        company.write({
            'allowed_analytic_plan_ids': [(6, 0, first_four_plans.ids)]
        })
        
        
# def _create_system_defined_accounts(env):
#     env = env(user=SUPERUSER_ID)
#
#     Account = env['account.account']
#     company = env.company
#
#     accounts_data = [
#         ('9000000', 'Interim Expense (Sys. Defined)', 'expense'),
#         ('9000001', 'Interim Income (Sys. Defined)', 'income'),
#         ('9000002', 'Interim Payable (Sys. Defined)', 'liability_payable'),
#         ('9000003', 'Interim Receivable (Sys. Defined)', 'asset_receivable'),
#         ('9000004', 'Interim Tax Payable (Sys. Defined)', 'liability_current'),
#         ('9000005', 'Interim Tax Receivable (Sys. Defined)', 'asset_current'),
#         ('9000006', 'Interim PAYE Tax Receivable', 'asset_receivable'),
#     ]
#
#     for code, name, account_type in accounts_data:
#         existing = Account.search([
#             ('code', '=', code),
#         ], limit=1)
#
#         if existing:
#             continue
#
#         Account.create({
#             'name': name,
#             'code': code,
#             'account_type': account_type,
#             'system_defined': True,
#
#         })







def post_init_hook(env):
    """
    Single hook registered in manifest.
    Orchestrates all post-init tasks.
    """
    _set_company_assets(env)
    # _cleanup_unused_accounts(env)
    # _create_system_defined_accounts(env)
    _create_default_analytic_plans(env)
    _add_all_users_to_analytic_group(env)
    _create_default_sub_statuses(env)
    _install_country_l10n_modules(env)
   
    
    
    
            
            
            
            
            