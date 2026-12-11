from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.home import Home
from odoo.addons.auth_totp.controllers.home import Home as TotpHome

def get_login_style():
    ICP = request.env['ir.config_parameter'].sudo()

    orientation = ICP.get_param('tbip_web_login_styles.orientation', 'middle')
    bg_type = ICP.get_param('tbip_web_login_styles.background')
    color = ICP.get_param('tbip_web_login_styles.color')
    url = ICP.get_param('tbip_web_login_styles.url')
    image = ICP.get_param('tbip_web_login_styles.image')
    page_title = ICP.get_param('tbip_web_login_styles.page_title')

    if orientation not in ['left', 'right', 'middle']:
        orientation = 'middle'

    if bg_type == 'color' and color:
        bg_style = f"background-color:{color};"

    elif bg_type == 'url' and url:
        bg_style = (
            f"background-image:url('{url}');"
            "background-size:cover;background-position:center;"
        )

    elif bg_type == 'image' and image:
        bg_style = (
            f"background-image:url('data:image/png;base64,{image}');"
            "background-size:cover;background-position:center;"
        )
    else:
        bg_style = ""

    return {
        'orientation': orientation,
        'bg_style': bg_style,
        'page_title': page_title or '',
    }


# 🔹 LOGIN CONTROLLER
class CustomLogin(Home):

    @http.route('/web/login', type='http', auth='public', website=True)
    def web_login(self, redirect=None, **kw):
        response = super().web_login(redirect=redirect, **kw)

        if hasattr(response, 'qcontext'):
            response.qcontext.update(get_login_style())

        return response


class CustomTotp(TotpHome):

    @http.route('/web/login/totp', type='http', auth='public', website=True)
    def web_totp(self, redirect=None, **kwargs):

        response = super().web_totp(redirect=redirect, **kwargs)

        if hasattr(response, 'qcontext'):
            response.qcontext.update(get_login_style())

        return response