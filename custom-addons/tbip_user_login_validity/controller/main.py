# -*- coding: utf-8 -*-

import werkzeug
from werkzeug.urls import url_quote
from odoo import http, fields
from odoo.http import request
from odoo.addons.web.controllers.home import Home


class CustomHome(Home):

    @http.route()
    def web_login(self, redirect=None, **kw):
        login = kw.get("login")

        user_id = (
            request.env["res.users"]
            .sudo()
            .search([("login", "=", login)], limit=1)
        )

        if not user_id or not user_id.user_login_time_validation:
            return super().web_login(redirect=redirect, **kw)

        # Current UTC datetime (Odoo-safe)
        now = fields.Datetime.now()

        start_dt = user_id.start_datetime
        end_dt = user_id.end_datetime

        if start_dt and end_dt and start_dt <= now <= end_dt:
            return super().web_login(redirect=redirect, **kw)

        error_msg = user_id.login_message or "Login not allowed at this time."
        response = request.render(
            "web.login",
            {
                "error": error_msg,
                "login": login,
                "redirect": redirect,
            },
        )
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'self'"
        return response


class SessionTimeoutController(http.Controller):

    @http.route('/session_timeout', type='json', auth='user')
    def session_timeout(self):
        user = request.env.user
        session_timeout_dt = (
            user.end_datetime if user.user_login_time_validation else False
        )
        return {'session_timeout_datetime': session_timeout_dt}

    @http.route('/fetch_logout_url', type='json', auth='user')
    def fetch_logout_url(self):
        user = request.env.user
        logout_url = "/web/session/logout"
        if user:
            logout_url = '/web/session/logout?redirect=/web/login'
        return logout_url
