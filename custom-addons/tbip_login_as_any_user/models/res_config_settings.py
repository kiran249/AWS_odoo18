from odoo import fields, models

# ir.config_parameter keys holding the Switch User exclusion configuration.
# They are the single source of truth, shared by the settings screen (writer)
# and by the user.selection wizard (reader).
PARAM_EXCLUDED_USERS = 'tbip_login_as_any_user.excluded_user_ids'
PARAM_EXCLUDED_GROUPS = 'tbip_login_as_any_user.excluded_group_ids'


def param_to_ids(value):
    """
        Summary:
            turn a stored ir.config_parameter value into a list of ids. The
            value is a comma separated list of ids, anything that is not a
            plain number is dropped so that a hand edited parameter can never
            break the Switch User dropdown.
        Return:
            list of ids
    """
    ids = []
    for chunk in (value or '').split(','):
        chunk = chunk.strip()
        if chunk.isdigit():
            ids.append(int(chunk))
    return ids


def ids_to_param(ids):
    """
        Summary:
            turn a list of ids into the value stored in ir.config_parameter
        Return:
            comma separated string of ids, or False when there is nothing to
            store so that the parameter is removed instead of holding an
            empty string
    """
    return ','.join(str(res_id) for res_id in ids) or False


class ResConfigSettings(models.TransientModel):
    """
        class adding the Switch User exclusion configuration to the settings
        get_values:
            read the exclusions back from ir.config_parameter
        set_values:
            store the exclusions into ir.config_parameter
    """
    _inherit = 'res.config.settings'

    switch_user_excluded_user_ids = fields.Many2many(
        'res.users',
        'tbip_switch_user_excluded_users_rel', 'config_id', 'user_id',
        string="Excluded Users",
        help="These users never appear in the Switch User dropdown, even for "
             "members of the Settings / Administration group.")
    switch_user_excluded_group_ids = fields.Many2many(
        'res.groups',
        'tbip_switch_user_excluded_groups_rel', 'config_id', 'group_id',
        string="Excluded Groups",
        help="A user belonging to any of these groups never appears in the "
             "Switch User dropdown.")

    def get_values(self):
        """
            Summary:
                load the stored exclusions into the settings form. Ids of
                records that no longer exist are dropped so that a deleted
                user or group cannot block the settings screen.
            Return:
                the settings values
        """
        res = super().get_values()
        icp = self.env['ir.config_parameter'].sudo()
        users = self.env['res.users'].browse(
            param_to_ids(icp.get_param(PARAM_EXCLUDED_USERS))).exists()
        groups = self.env['res.groups'].browse(
            param_to_ids(icp.get_param(PARAM_EXCLUDED_GROUPS))).exists()
        res.update({
            'switch_user_excluded_user_ids': [(6, 0, users.ids)],
            'switch_user_excluded_group_ids': [(6, 0, groups.ids)],
        })
        return res

    def set_values(self):
        """
            Summary:
                store the exclusions as ir.config_parameter, which keeps the
                configuration global for the database
        """
        super().set_values()
        icp = self.env['ir.config_parameter'].sudo()
        icp.set_param(PARAM_EXCLUDED_USERS,
                      ids_to_param(self.switch_user_excluded_user_ids.ids))
        icp.set_param(PARAM_EXCLUDED_GROUPS,
                      ids_to_param(self.switch_user_excluded_group_ids.ids))