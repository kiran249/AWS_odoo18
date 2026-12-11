from odoo import api, models, fields, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import formatLang
from datetime import datetime, date


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "stock.picking":
                rec._create_stock_picking_history_entry(pending_reviews, status="approved")
        return res

    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
        for rec in self:
            if rec._name == "stock.picking":
                rec._create_stock_picking_history_entry(pending_reviews, status="rejected")
        return res

    def _create_stock_picking_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'stock_picking_id': rec.id,
                    'sequence': next_sequence,
                    'requested_by': review.requested_by.id,
                    'description': review.definition_id.name,
                    'status': status,
                    'todo_by': review.reviewer_id.id,
                    'done_by': rec.env.user.id,
                    'validation_date': fields.Datetime.now(),
                    'comment': review.comment or '',
                })
                next_sequence += 1

    #def _tier_exception_models(self):
    #    res = super()._tier_exception_models()
    #    return res | {'stock.picking'}

    def request_validation(self):
        res = super().request_validation()

        for rec in self:
            if rec._name != "stock.picking":
                continue
            rec._check_pending_stock()    
            rec.action_check_required_documents()
            rec.validate_documents()
            rec.check_doc_expiry()
            rec._create_stock_picking_history_entry_request()

        return res

    def _create_stock_picking_history_entry_request(self):
        """Create history entry when a picking is sent for validation."""
        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "stock_picking_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == "stock.picking":
                rec._create_stock_picking_history_entry_restart()
                # For INTERNAL transfers: roll moves back to Draft so the
                # computed state returns to 'draft' (not 'assigned').
                # For RECEIPTS: do NOT reset moves — the receipt was already
                # in 'assigned'/Ready before approval was requested and should
                # return to that state after restart so the user can re-request.
                if (rec.is_internal_transfer
                        and rec.state not in ('done', 'cancel')):
                    rec._reset_moves_to_draft()
        return res

    def _create_stock_picking_history_entry_restart(self):
        """Create history record when validation is restarted."""
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "stock_picking_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        """Supporting function for forward"""
        res = super()._get_history_relation_field(model)
        if model == 'stock.picking':
            return 'stock_picking_id'
        return res
