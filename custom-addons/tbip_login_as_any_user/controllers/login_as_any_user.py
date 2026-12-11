from odoo import http
from odoo.http import request


class UserSwitch(http.Controller):
    """This is a controller to switch user and switch back to the previous user
        user_switch:
            tells whether the switch user wizard has to be opened
        switch_admin:
            function to switch back to the user the session came from
    """

    @http.route('/switch/user', type='json', auth='user')
    def user_switch(self):
        """
            Summary:
                function to know whether the wizard has to be opened. The
                wizard is available to every user, only a session that was
                created by the wizard itself is sent back to the user it came
                from instead.
            Return:
                True when the switch user wizard has to be opened
        """
        return not request.env['user.selection']._get_switch_back_uid()

    @http.route('/switch/admin', type='json', auth='user')
    def switch_admin(self):
        """
            Summary:
                function to move back to the user the session was switched
                from. The switch only happens when the running session was
                really created by the switch user wizard, so a leftover
                session value can no longer be used to gain administrator
                rights.
            Return:
                the home page to be loaded
                """
        session = request.session
        selection = request.env['user.selection']
        previous_uid = selection._get_switch_back_uid()
        if not previous_uid:
            return True
        previous_login = request.env['res.users'].sudo().browse(
            previous_uid).login
        selection._clear_switch_markers()
        session.authenticate_without_password(request.env.cr.dbname,
                                              previous_login, request.env)
        return {
            'type': 'ir.actions.act_url',
            'url': '/',
            'target': 'self'
        }