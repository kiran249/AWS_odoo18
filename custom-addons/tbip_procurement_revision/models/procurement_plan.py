from odoo import fields, models, _
from odoo.exceptions import UserError


class ProcurementPlan(models.Model):
    _name = "procurement.plan"
    _inherit = ["procurement.plan", "base.revision"]

    current_revision_id = fields.Many2one(
        comodel_name="procurement.plan",
    )
    old_revision_ids = fields.One2many(
        comodel_name="procurement.plan",
    )
    # NB: has_old_revisions, revision_count and _prepare_revision_data
    # (active=False + current_revision_id) come from base.revision.

    def action_restore_procurement_plan(self):
        """Open the restore wizard for an archived (old) revision."""
        self.ensure_one()
        if self.active:
            raise UserError(_(
                "This record is already active. Restore is only for archived records."
            ))
        return {
            "type": "ir.actions.act_window",
            "name": _("Restore Procurement Plan"),
            "res_model": "procurement.plan.restore.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_plan_id": self.id},
        }

    def _get_new_rev_data(self, new_rev_number):
        # Ensure a base reference exists (procurement plans created before the
        # revision module may have no unrevisioned_name → names like 'False-R1').
        self.ensure_one()
        base_name = self.unrevisioned_name or self.name
        return {
            "revision_number": new_rev_number,
            "unrevisioned_name": base_name,
            "name": "%s-R%d" % (base_name, new_rev_number),
            "old_revision_ids": [(4, self.id, False)],
        }

    def create_revision(self):
        self.ensure_one()
        # Backfill the base reference so revisions are named from the plan name.
        if not self.unrevisioned_name:
            self.unrevisioned_name = self.name
        if self.state == 'approved' and self.fiscal_year.is_budget_approved:
            lines = self.line_ids
            # Use the SAME approved budget shown on the line (Approved Budget /
            # available_budget_amount), fetched with the correct per-combination
            # match, instead of re-querying the distribution with a looser match
            # (which returned 0 and falsely blocked the revision). Refresh first
            # so the ceiling check reflects the current approved budget.
            if hasattr(lines, '_fetch_available_budget'):
                lines._fetch_available_budget()
            for line in lines:
                approved = getattr(line, 'available_budget_amount', 0.0) or 0.0
                if approved and line.estimated_amounts > approved:
                    raise UserError(_(
                        "Budget ceiling exceeded for line '%s'.\n"
                        "Estimated amount: %s  |  Approved budget: %s\n"
                        "Please adjust the line amounts before creating a revision."
                    ) % (
                        line.product_id.name or line.description or _('Line'),
                        line.estimated_amounts,
                        approved,
                    ))
        return self.copy_revision_with_context()

    def action_view_revisions(self):
        self.ensure_one()
        result = self.env["ir.actions.act_window"]._for_xml_id(
            "tbip_ifmis_procurement.action_procurement_plan_depart"
        )
        # Filter via a server-side domain (not search_default_*): the procurement
        # plan search view is defined in tbip_ifmis_procurement and does not
        # declare current_revision_id, so a search default on it makes the search
        # arch parser raise "Unknown field current_revision_id".
        result["domain"] = [("current_revision_id", "=", self.id)]
        result["context"] = {
            "active_test": 0,
            "default_current_revision_id": self.id,
        }
        return result

    def copy_revision_with_context(self):
        self.ensure_one()
        # Base the next revision number on the HIGHEST already used across the
        # whole lineage (active + archived), not just self.revision_number + 1.
        # Otherwise, after restoring the original, a new revision would reuse an
        # existing number (e.g. -R1) and hit "Reference and revision must be
        # unique".
        base_name = self.unrevisioned_name or self.name
        lineage = self.env['procurement.plan'].with_context(
            active_test=False).search([
                '|',
                ('unrevisioned_name', '=', base_name),
                ('name', '=', base_name),
            ])
        max_rev = max(lineage.mapped('revision_number') or [self.revision_number])
        new_rev_number = max_rev + 1
        vals = self._get_new_rev_data(new_rev_number)

        DistT1Line = self.env['budget.distribution.t1.line']

        line_vals = []
        for line in self.line_ids:
            approved_budget_amount = line.approved_budget_amount
            if line.budget_code_id and self.fiscal_year:
                dist_line = DistT1Line.search([
                    ('distribution_id.fiscal_year_id', '=', self.fiscal_year.id),
                    ('distribution_id.state', '=', 'approved'),
                    ('account_id', '=', line.budget_code_id.id),
                    #('segment1', '=', self.segment1.id or False),
                    # ('segment2', '=', line.segment2.id or False),
                    # ('segment3', '=', line.segment3.id or False),
                    # ('segment4', '=', line.segment4.id or False),
                    # ('segment5', '=', line.segment5.id or False),
                    # ('segment6', '=', line.segment6.id or False),
                    # ('segment7', '=', line.segment7.id or False),
                    # ('segment8', '=', line.segment8.id or False),
                    # ('segment9', '=', line.segment9.id or False),
                    # ('segment10', '=', line.segment10.id or False),
                ], limit=1)
                if dist_line:
                    approved_budget_amount = dist_line.approved_budget

            detail_vals = []
            for detail in line.product_detail_ids:
                segment_vals = []
                for seg in detail.segment_detail_ids:
                    segment_vals.append((0, 0, {
                        'segment1': seg.segment1.id,
                        'segment2': seg.segment2.id,
                        'segment3': seg.segment3.id,
                        'segment4': seg.segment4.id,
                        'segment5': seg.segment5.id,
                        'segment6': seg.segment6.id,
                        'segment7': seg.segment7.id,
                        'segment8': seg.segment8.id,
                        'segment9': seg.segment9.id,
                        'segment10': seg.segment10.id,
                        'date_from': seg.date_from,
                        'date_to': seg.date_to,
                        'budget_code_id': seg.budget_code_id.id,
                        'approved_budget_amount': seg.approved_budget_amount,
                        'lots': seg.lots,
                        'est_unit_price': seg.est_unit_price,
                        'currency_id': seg.currency_id.id,
                    }))
                detail_vals.append((0, 0, {
                    'product_id': detail.product_id.id,
                    'procurement_method': detail.procurement_method.id,
                    'objective': detail.objective,
                    'estimated_amount': detail.estimated_amount,
                    'currency_id': detail.currency_id.id,
                    # L2 segments are now independent (selectable/overridable),
                    # so carry them into the revision copy.
                    'segment1': detail.segment1.id,
                    'segment2': detail.segment2.id,
                    'segment3': detail.segment3.id,
                    'segment4': detail.segment4.id,
                    'segment5': detail.segment5.id,
                    'segment6': detail.segment6.id,
                    'segment7': detail.segment7.id,
                    'segment8': detail.segment8.id,
                    'segment9': detail.segment9.id,
                    'segment10': detail.segment10.id,
                    'budget_code_id': detail.budget_code_id.id,
                    'segment_detail_ids': segment_vals,
                }))
            approved_vals = []
            for approved in line.product_approved_ids:
                approved_segment_vals = []
                for seg in approved.product_segments_ids:
                    approved_segment_vals.append((0, 0, {
                        'date_from': seg.date_from,
                        'date_to': seg.date_to,
                        'budget_code_id': seg.budget_code_id.id,
                        'approved_budget_amount': seg.approved_budget_amount,
                        'lots': seg.lots,
                        'est_unit_price': seg.est_unit_price,
                        'currency_id': seg.currency_id.id,
                    }))
                approved_vals.append((0, 0, {
                    'sequence': approved.sequence,
                    'product_id': approved.product_id.id,
                    'procurement_method': approved.procurement_method.id,
                    'objective': approved.objective,
                    'estimated_amount': approved.estimated_amount,
                    'currency_id': approved.currency_id.id,
                    'product_segments_ids': approved_segment_vals,
                }))
            line_vals.append((0, 0, {
                'sequence': line.sequence,
                'category': line.category,
                'categ_id': line.categ_id.id,
                'product_id': line.product_id.id,
                'description': line.description,
                'uom_id': line.uom_id.id,
                'qty': line.qty,
                'currency_id': line.currency_id.id,
                'price_unit': line.price_unit,
                'mon1': line.mon1, 'mon2': line.mon2, 'mon3': line.mon3,
                'mon4': line.mon4, 'mon5': line.mon5, 'mon6': line.mon6,
                'mon7': line.mon7, 'mon8': line.mon8, 'mon9': line.mon9,
                'mon10': line.mon10, 'mon11': line.mon11, 'mon12': line.mon12,
                'coa_segment': line.coa_segment,
                'required_by': line.required_by,
                'responsible_id': line.responsible_id.id,
                'segment1': line.segment1.id,
                'segment2': line.segment2.id,
                'segment3': line.segment3.id,
                'segment4': line.segment4.id,
                'segment5': line.segment5.id,
                'segment6': line.segment6.id,
                'segment7': line.segment7.id,
                'segment8': line.segment8.id,
                'segment9': line.segment9.id,
                'segment10': line.segment10.id,
                'product_detail_ids': detail_vals,
                'product_approved_ids': approved_vals,
                'approved_budget_amount': approved_budget_amount,
                'estimated_amounts': line.estimated_amounts,
                'budget_code_id': line.budget_code_id.id if line.budget_code_id else False,
                'is_carried_over': True,
            }))

        vals['line_ids'] = line_vals
        vals['state'] = 'draft'
        vals['fiscal_year'] = self.fiscal_year.id
        vals['department_id'] = self.department_id.id
        vals['segment1'] = self.segment1.id
        vals['budget_approved'] = self.fiscal_year.is_budget_approved
        vals['ordinator_id'] = self.ordinator_id.id
        vals['planning_calendar_id'] = self.planning_calendar_id.id
        vals['hod_id'] = self.hod_id.id if self.hod_id else False
        vals['currency_id'] = self.currency_id.id

        new_revision = self.env['procurement.plan'].create(vals)

        self.old_revision_ids.write({'current_revision_id': new_revision.id})
        # Archive the superseded revision and mark it Cancelled (it has been
        # replaced by the new revision), with the Cancel sub-status so it reads
        # clearly as cancelled. Restore brings it back through approval.
        rev_data = self._prepare_revision_data(new_revision)
        rev_data['state'] = 'cancel'
        cancel_sub = self.env['sub.status'].search([
            ('status_type', '=', 'cancel'),
            ('model_ids.model', '=', 'procurement.plan'),
        ], limit=1)
        if cancel_sub:
            rev_data['sub_status_id'] = cancel_sub.id
        self.write(rev_data)
        return new_revision
    
    def action_approve(self):
        to_revise = self.filtered(
            lambda r: r.sub_status_id and r.sub_status_id.status_type == 'cancel'
        )
        result = super().action_approve()
        for rec in to_revise:
            rec.sudo().create_revision()
        return result

