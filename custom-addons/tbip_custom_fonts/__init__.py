from . import models
from . import controllers


def uninstall_hook(env):
    """Delete config parameters owned by this module so a later reinstall
    starts from a clean slate.

    Without this, `tbip_custom_fonts.backend_font_id` would survive the
    uninstall as a plain key/value row in ir_config_parameter. On a fresh
    reinstall PostgreSQL resets the `tbip_custom_font` sequence to 1, the
    data XML re-creates records starting at ID 1, and the stale parameter
    value would coincidentally point at one of them - auto-applying a
    font the user never selected.
    """
    env['ir.config_parameter'].sudo().search([
        ('key', '=like', 'tbip_custom_fonts.%'),
    ]).unlink()
