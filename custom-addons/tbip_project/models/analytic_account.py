from odoo import models, fields, api


class AnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    parent_id = fields.Many2one(
        'account.analytic.account',
        string='Parent Location',
        ondelete='restrict',
    )
    child_ids = fields.One2many(
        'account.analytic.account',
        'parent_id',
        string='Child Locations',
    )

    @api.depends_context('geo_leaf_name')
    def _compute_display_name(self):
        """Show "[code] own level" instead of the full stored path when the
        'geo_leaf_name' flag is set.

        Geo-Location analytic accounts keep the whole hierarchy inside `name`
        ("Luangprabang Province / Luangprabang District / Sang Ca Rok
        Sub-District"), which is unreadable in the location pickers and
        impossible to fit in four table columns. With the flag the same record
        reads "[06010300] Sang Ca Rok Sub-District"; the field above it (or the
        parent column beside it) already supplies the context.

        `depends_context` is required: without it the ORM caches display_name
        per record regardless of context, so whichever read landed first in the
        transaction would win for every later read of the same record.
        """
        if not self.env.context.get('geo_leaf_name'):
            return super()._compute_display_name()
        for account in self:
            leaf = (account.name or '').rsplit('/', 1)[-1].strip()
            account.display_name = f'[{account.code}] {leaf}' if account.code else leaf
