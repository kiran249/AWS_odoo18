from odoo import SUPERUSER_ID


def _add_admin_to_archival_group(env):
    env = env(user=SUPERUSER_ID)

    group = env.ref(
        'tbip_user_tier_validation.group_allow_user_archive',
        raise_if_not_found=False
    )
    if not group:
        return

    admin_user = env['res.users'].browse(2)
    if not admin_user.exists():
        return

    group.write({
        'users': [(4, admin_user.id)]
    })


def post_init_hook(env):
    _add_admin_to_archival_group(env)
