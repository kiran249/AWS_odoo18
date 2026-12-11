from odoo import api, models, fields


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(
            lambda r: r.status == "pending"
        )

        res = super()._validate_tier(reviews)

        for rec in self:
            if rec._name == "smart.cash.request":
                rec._create_smart_cash_request_history_entry(
                    pending_reviews,
                    status="approved"
                )

                if rec.state == "approved":
                    rec._generate_bank_advice()
                    rec._generate_bank_advice_pdf()

        return res


    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(
            lambda r: r.status == "pending"
        )

        res = super()._rejected_tier(reviews)

        for rec in self:
            if rec._name == "smart.cash.request":
                rec._create_smart_cash_request_history_entry(
                    pending_reviews,
                    status="rejected"
                )

        return res


    def request_validation(self):
        res = super().request_validation()

        for rec in self:
            if rec._name == "smart.cash.request":

                rec._create_smart_cash_request_history_entry_request()

                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({
                        "state": "pending_approval"
                    })

        return res


    def restart_validation(self):
        res = super().restart_validation()

        for rec in self:
            if rec._name == "smart.cash.request":

                rec._create_smart_cash_request_history_entry_restart()

                if rec.state != "draft":
                    rec.sudo().write({
                        "state": "draft"
                    })

        return res


    def _get_history_relation_field(self, model):
        res = super()._get_history_relation_field(model)

        if model == "smart.cash.request":
            return "smart_cash_request_id"

        return res



    def _create_smart_cash_request_history_entry(self, reviews, status):

        for rec in self:

            existing_sequences = rec.move_history_ids.mapped(
                "sequence"
            )

            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:

                rec.move_history_ids.create({
                    "smart_cash_request_id": rec.id,
                    "sequence": next_sequence,
                    "requested_by": review.requested_by.id,
                    "description": review.definition_id.name,
                    "status": status,
                    "todo_by": review.reviewer_id.id,
                    "done_by": self.env.user.id,
                    "validation_date": fields.Datetime.now(),
                    "comment": review.comment or "",
                })

                next_sequence += 1



    def _create_smart_cash_request_history_entry_request(self):

        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped(
            "sequence"
        )

        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "smart_cash_request_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })



    def _create_smart_cash_request_history_entry_restart(self):

        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped(
            "sequence"
        )

        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "smart_cash_request_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })