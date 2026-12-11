from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Link the existing Cash LAK variants (the Default Cash Item) to the new
    Currency Denomination Master in the company currency. No stock is moved:
    the same products keep their quantities and history."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    tmpl_id = int(env['ir.config_parameter'].sudo().get_param(
        'tbip_cash_denomination.cash_product_tmpl_id', 0))
    template = env['product.template'].browse(tmpl_id).exists()
    if not template:
        return
    Denomination = env['cash.currency.denomination'].with_context(active_test=False)
    for company in env['res.company'].search([]):
        currency = company.currency_id
        for variant in template.with_context(active_test=False).product_variant_ids:
            if variant.cash_denomination_id or variant.denomination_value <= 0:
                continue
            if Denomination.search_count([
                    ('currency_id', '=', currency.id),
                    ('value', '=', variant.denomination_value)]):
                continue
            Denomination.create({
                'currency_id': currency.id,
                'value': variant.denomination_value,
                'product_id': variant.id,
                'active': variant.active,
            })