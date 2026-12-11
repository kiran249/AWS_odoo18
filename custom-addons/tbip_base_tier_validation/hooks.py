from odoo import SUPERUSER_ID


def _add_admin_to_restart_approval_group(env):
    env = env(user=SUPERUSER_ID)

    #group = env.ref(
    #    'tbip_base_tier_validation.group_allow_request_restart_approval',
    #    raise_if_not_found=False
    #)
    request_group = env.ref(
        'tbip_base_tier_validation.group_allow_request_approval',
        raise_if_not_found=False
    )
    restart_group = env.ref(
        'tbip_base_tier_validation.group_allow_restart_approval',
        raise_if_not_found=False
    )

    #if not request_group or not restart_group:
    #    return
    #if not group:
    #    return

    admin_user = env['res.users'].browse(2)
    if not admin_user.exists():
        return

    #group.write({
    #    'users': [(4, admin_user.id)]
    #})
    request_group.write({
        'users': [(4, admin_user.id)]
    })
    restart_group.write({
        'users': [(4, admin_user.id)]
    })


def post_init_hook(env):
    _add_admin_to_restart_approval_group(env)
