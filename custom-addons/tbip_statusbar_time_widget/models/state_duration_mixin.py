# -*- coding: utf-8 -*-
from odoo import api, fields, models
from datetime import datetime


class StatusbarTimeMixin(models.AbstractModel):
    _name = 'statusbar.time.mixin'
    _description = 'Statusbar Time Mixin - auto duration tracking for any selection state field'

    state_date = fields.Datetime(
        string='State Since',
        readonly=True,
        copy=False,
    )
    duration_in_state = fields.Char(
        string='Time in State',
        compute='_compute_duration_in_state',
    )

    def _compute_duration_in_state(self):
        now = datetime.now()
        for record in self:
            if not record.state_date:
                record.duration_in_state = ''
                continue
            delta = now - record.state_date
            days = delta.days
            if days > 0:
                record.duration_in_state = f"{days}d"
            else:
                record.duration_in_state = "0d"

    def _update_state_date(self, vals):
        """Call this from write/create when state changes."""
        if 'state' in vals:
            vals['state_date'] = fields.Datetime.now()
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('state') and not vals.get('state_date'):
                vals['state_date'] = fields.Datetime.now()
        return super().create(vals_list)

    def write(self, vals):
        if 'state' in vals:
            vals['state_date'] = fields.Datetime.now()
        return super().write(vals)