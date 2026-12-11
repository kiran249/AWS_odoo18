from odoo import api, models, fields,_

class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _create_emp_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'employee_id': rec.id,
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

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "hr.employee":
                rec._create_employee_history_entry(pending_reviews, status="approved")

        return res

    
    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(
            lambda review: review.status == "pending"
        )
        res = super()._rejected_tier(reviews)

        for rec in self:
            if rec._name == "hr.employee":
                rec._create_employee_history_entry(
                    pending_reviews, status="rejected"
                )

        return res


    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)

        for rec in self:
            if rec._name == "hr.employee":
                rec._create_employee_history_entry(pending_reviews, status="rejected")
        return res
    
    def _create_employee_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'employee_id': rec.id,  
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
                
    def _create_emp_history_entry_request(self):
        """Create employee history entry when an employee is sent for validation."""
        self.ensure_one()
    
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
    
        self.move_history_ids.create({
            "employee_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def request_validation(self):
        res = super().request_validation()
        for rec in self:
            if rec._name == "hr.employee":
                rec._create_emp_history_entry_request()

                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})

        return res

    # def _get_linked_reviews_emp(self):
    #     self.ensure_one()
    #     return self.env['tier.review'].search([
    #         ('model', '=', 'hr.employee'),
    #         ('res_id', '=', self.id),
    #     ])
        
        
    def _create_emp_history_entry_restart(self):
        """Create employee history record when validation is restarted."""
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "employee_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    # def restart_validation(self):
    #     res = super().restart_validation()
    #     for rec in self:
    #         if rec._name == "hr.employee":
    #             rec._create_emp_history_entry_restart()

    #             if rec.state != "new":
    #                 rec.sudo().write({"state": "new"})

    #     return res

   
    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name != "hr.employee":
                continue
            rec._create_emp_history_entry_restart()
            vals = {"state": "new"}
            edit_status = self._get_employee_sub_status("edit")
            if edit_status:
                vals["sub_status_id"] = edit_status.id
            rec.sudo().write(vals)
        return res

    

    # def _create_forward_history_entry_employee(self, reviews):
    #     ForwardWizard = self.env['tier.validation.forward.wizard']
    #     for rec in self:
    #         existing_sequences = rec.move_history_ids.mapped("sequence")
    #         next_sequence = max(existing_sequences or [0]) + 1
    #
    #
    #         forward_wizard = ForwardWizard.search(
    #             [('res_id', '=', rec.id), ('res_model', '=', rec._name)],
    #             order='id desc',
    #             limit=1
    #         )
    #
    #         forward_user = forward_wizard.forward_reviewer_id.id if forward_wizard else False
    #         # forward_comment = forward_wizard.forward_description or ''
    #         status = ('escalated' if self.env.context.get('is_escalation') else 'forwarded')
    #
    #         for review in reviews:
    #             rec.move_history_ids.create({
    #                 'employee_id': rec.id,
    #                 'sequence': next_sequence,
    #                 'requested_by': review.requested_by.id,
    #                 'description': review.definition_id.name,
    #                 'status': status,
    #                 'todo_by': forward_user,  
    #                 'done_by': rec.env.user.id,
    #                 'validation_date': fields.Datetime.now(),
    #                 'comment': review.comment,
    #             })
    #             next_sequence += 1
    #
    # def _forward_tier(self, reviews):
    #     to_be_forwarded = reviews.filtered(lambda r: r.status == 'pending'
    #                                                  and self.env.user in r.reviewer_ids
    #                                        )
    #     res = super()._forward_tier(reviews)
    #     for rec in self:
    #         if rec._name == "hr.employee" and to_be_forwarded:
    #             rec._create_forward_history_entry_budget(to_be_forwarded)
    #
    #     return res