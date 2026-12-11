from odoo import _, api, fields, models, SUPERUSER_ID
from odoo.exceptions import AccessError
from odoo.http import request

from odoo.addons.tbip_login_as_any_user.models.res_config_settings import (
    PARAM_EXCLUDED_GROUPS,
    PARAM_EXCLUDED_USERS,
    param_to_ids,
)


class UserSelection(models.Model):
    """
        class for a wizard for users selection
        _get_excluded_user_ids:
            users excluded through the Switch User Settings configuration
        _get_excluded_group_ids:
            groups excluded through the Switch User Settings configuration
        _get_exclusion_domain:
            domain part hiding the configured users and groups
        _get_user_domain:
            domain of the selectable users
        _onchange_user_id:
            function to get corresponding user group
        _check_not_excluded:
            server side guard against switching to an excluded user
        _check_switch_allowed:
            server side guard mirroring the dropdown domain
        _get_switch_back_uid:
            uid the running session may be restored to
        _clear_switch_markers:
            drop the session markers left by a switch
        action_switch:
            function for switching the user
    """
    _name = 'user.selection'
    _description = 'User Selection'

    @api.model
    def _get_excluded_user_ids(self):
        """
            Summary:
                read the users excluded from the Switch User dropdown from the
                Switch User Settings configuration
            Return:
                list of user ids to hide
        """
        icp = self.env['ir.config_parameter'].sudo()
        return param_to_ids(icp.get_param(PARAM_EXCLUDED_USERS))

    @api.model
    def _get_excluded_group_ids(self):
        """
            Summary:
                read the groups excluded from the Switch User dropdown from
                the Switch User Settings configuration
            Return:
                list of group ids whose members have to be hidden
        """
        icp = self.env['ir.config_parameter'].sudo()
        return param_to_ids(icp.get_param(PARAM_EXCLUDED_GROUPS))

    @api.model
    def _get_exclusion_domain(self):
        """
            Summary:
                domain part built from the Switch User Settings configuration.
                Both leaves are combined with an implicit AND, so a user that
                is excluded directly and through a group stays hidden. Odoo
                writes implied groups into res_groups_users_rel, therefore a
                user holding an excluded group indirectly is hidden as well.
            Return:
                the exclusion domain, empty when nothing is configured
        """
        domain = []
        excluded_user_ids = self._get_excluded_user_ids()
        if excluded_user_ids:
            domain.append(('id', 'not in', excluded_user_ids))
        excluded_group_ids = self._get_excluded_group_ids()
        if excluded_group_ids:
            domain.append(('groups_id', 'not in', excluded_group_ids))
        return domain

    @api.model
    def _get_user_domain(self):
        """
            Summary:
                domain of the user selection field. Every user is selectable
                except the current one, the superuser for a non administrator,
                and whatever is excluded through Switch User Settings. Group
                membership is no longer used to hide users, hiding an
                administrator is done by listing the Settings / Administration
                group in Excluded Groups.
            Return:
                the domain to apply on the user_id field
        """
        domain = [('id', '!=', self.env.user.id)]
        if not self.env.user._is_admin():
            domain.append(('id', '!=', SUPERUSER_ID))
        return domain + self._get_exclusion_domain()

    user_id = fields.Many2one('res.users', string="User",
                              required=True,
                              help="Select the user here",
                              domain=lambda self: self._get_user_domain())
    access_ids = fields.One2many('res.groups',
                                 'user_id',
                                 help="User groups for the selection",
                                 string="Group", readonly=True)

    @api.onchange('user_id')
    def _onchange_user_id(self):
        """
            Summary:
                change function to get users access group
        """
        self.access_ids = self.user_id.groups_id

    def _check_not_excluded(self):
        """
            Summary:
                server side counterpart of the dropdown exclusions, so that an
                excluded user cannot be reached through a crafted RPC call
                that skips the dropdown. This only reads the Switch User
                Settings configuration, the existing restrictions are left
                untouched.
            Raise:
                AccessError when the selected user is excluded
        """
        self.ensure_one()
        if not self.user_id:
            return
        users = self.env['res.users'].sudo().with_context(active_test=False)
        excluded = users.search_count(
            [('id', '=', self.user_id.id)] + self._get_exclusion_domain()) == 0
        if excluded:
            raise AccessError(_(
                "This user is excluded from the Switch User feature by the "
                "Switch User Settings configuration."))

    def _check_switch_allowed(self):
        """
            Summary:
                server side guard, run before the session is switched. It
                mirrors _get_user_domain so that a crafted RPC call or a
                tampered request cannot reach a user that the dropdown does
                not offer: the Switch User Settings exclusions always apply,
                and a non administrator can never reach the superuser.
            Raise:
                AccessError when the restriction applies
        """
        self.ensure_one()
        self._check_not_excluded()
        if self.env.user._is_admin():
            return
        if self.user_id.id == SUPERUSER_ID:
            raise AccessError(_(
                "You are not allowed to log in as the superuser."))

    @api.model
    def _get_switch_back_uid(self):
        """
            Summary:
                return the uid the running session is allowed to be restored
                to. Only a session that was really created by action_switch
                may be restored, which is checked by comparing the logged in
                uid with the user the session was switched into. This keeps a
                leftover session value from being replayed to gain
                administrator rights, while still letting an administrator who
                switched into another account come back.
            Return:
                the uid to switch back to, or False when not allowed
        """
        session = request.session
        previous_uid = session.get('previous_user')
        switched_to_uid = session.get('switched_to_user')
        if not previous_uid or not switched_to_uid:
            return False
        if session.get('uid') != switched_to_uid:
            # stale markers, this session was not created by action_switch
            return False
        previous_user = self.env['res.users'].sudo().browse(
            previous_uid).exists()
        if not previous_user or not previous_user.active:
            return False
        return previous_uid

    @api.model
    def _clear_switch_markers(self):
        """
            Summary:
                drop the switch markers so that they cannot be replayed
        """
        session = request.session
        session.pop('previous_user', None)
        session.pop('switched_to_user', None)

    def action_switch(self):
        """
        Summary:
            function for switching the user
        Return:
            Main login page after logged in
        """
        self.ensure_one()
        self._check_switch_allowed()
        session = request.session
        session.update({
            'previous_user': self.env.user.id,
            'switched_to_user': self.user_id.id,
        })
        session.authenticate_without_password(self.env.cr.dbname,
                                              self.user_id.login, self.env)
        return {
            'type': 'ir.actions.act_url',
            'url': '/',
            'target': 'self'
        }