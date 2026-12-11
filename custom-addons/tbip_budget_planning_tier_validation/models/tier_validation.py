from odoo import api, models, fields,_
from odoo.exceptions import UserError,ValidationError
from odoo.tools.misc import formatLang
from datetime import datetime,date



class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "budget.planning":
                rec._create_budget_planning_history_entry(pending_reviews,status="approved")

        return res


    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)

        for rec in self:
            if rec._name == "budget.planning":
                rec._create_budget_planning_history_entry(pending_reviews, status="rejected")
        return res

    def _create_budget_planning_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'budget_planning_id': rec.id,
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

    # def _tier_exception_models(self):
    #     res = super()._tier_exception_models()
    #     return res | {'budget.planning'}

    
    def request_validation(self):
        res = super().request_validation()
    
        for rec in self:
            if rec._name != "budget.planning":
                continue
    
            rec.action_check_required_documents()
            rec.validate_documents()
            rec.check_doc_expiry()
            rec.action_validate_totals()
    
            if rec.budget_category == 'general_budget':
                currency = rec.currency_id or rec.company_id.currency_id
                error_messages = []
    
                def check_deficit(balance, threshold, label):
                    balance = balance or 0
    
                    
                    if threshold is not None and balance < -(threshold or 0):
                        return _(
                            "%s → Deficit Threshold: %s | Balance: %s"
                        ) % (
                            label,
                            formatLang(self.env, threshold or 0, currency_obj=currency),
                            formatLang(self.env, balance, currency_obj=currency),
                        )
                    return False
    
                def check_debt(debt, limit, label):
                    debt = debt or 0
    
                    
                    if limit is not None:
                        limit_val = limit or 0  
    
                        if debt > limit_val:
                            return _(
                                "%s → Debt Limit: %s | Debt: %s"
                            ) % (
                                label,
                                formatLang(self.env, limit_val, currency_obj=currency),
                                formatLang(self.env, debt, currency_obj=currency),
                            )
                    return False
                
                
    
                base_year = rec.fiscal_year_id.date_from.year if rec.fiscal_year_id else False

                year_configs = [
                    (str(base_year) if base_year else "FY", rec.balance, rec.deficit_threshold, rec.debt, rec.debt_limit),
                    (str(base_year + 1) if base_year else "FY +1", rec.balance_fy_plus_1, rec.deficit_threshold_1, rec.debt_fy_plus_1, rec.debt_limit_1),
                    (str(base_year + 2) if base_year else "FY +2", rec.balance_fy_plus_2, rec.deficit_threshold_2, rec.debt_fy_plus_2, rec.debt_limit_2),
                ]
                
                error_dict = {}

                for label, balance, deficit_threshold, debt, debt_limit in year_configs:
                
                    messages = []
                
                    deficit_error = check_deficit(balance, deficit_threshold, label)
                    debt_error = check_debt(debt, debt_limit, label)
                
                    if deficit_error:
                        messages.append(
                            _("Deficit Threshold Limit : %s    Balance Total: %s") % (
                                formatLang(self.env, deficit_threshold or 0, currency_obj=currency),
                                formatLang(self.env, balance or 0, currency_obj=currency),
                            )
                        )
                
                    if debt_error:
                        messages.append(
                            _("Debt Limit : %s    Debt Receipt Total : %s") % (
                                formatLang(self.env, debt_limit or 0, currency_obj=currency),
                                formatLang(self.env, debt or 0, currency_obj=currency),
                            )
                        )
                
                    if messages:
                        error_dict[label] = messages
                
                
           
                if error_dict:
                    final_msg = _("Values exceed legally permitted fiscal limits. Please revise to proceed.\n\n")
                
                    for year, msgs in error_dict.items():
                        final_msg += f"{year}\n"
                        for msg in msgs:
                            final_msg += f"{msg}\n"
                        final_msg += "\n"
                
                    raise UserError(final_msg)
    
             
            rec._create_budget_planning_history_entry_request()
    
            if rec.state not in ("pending_approval", "approved"):
                rec.sudo().write({"state": "pending_approval"})
    
        return res
    
    def _create_budget_planning_history_entry_request(self):
        """Create budget planing history entry when a budget is sent for validation."""
        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "budget_planning_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })



    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == "budget.planning":
                rec._create_budget_planning_history_entry_restart()

                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})

        return res


    def _create_budget_planning_history_entry_restart(self):
        """Create budget planning history record when validation is restarted."""
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "budget_planning_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        """Supporting function for forward """

        res = super()._get_history_relation_field(model)
        if model == 'budget.planning':
            return 'budget_planning_id'

        return res
    
    
    def check_doc_expiry(self):
        today = date.today()
        for doc in self.document_record_ids:
            print("Checking document:", doc.document_id.name, "Expiry Date:", doc.expiry_date, "Expires In:", doc.expires_in)
            if doc.file and doc.expiry_track and doc.expiry_date and doc.expires_in:
                days_diff = (doc.expiry_date - today).days
                if days_diff < doc.validity_days:
                    raise ValidationError(
                        f"Document '{doc.document_id.name}' has expired.\n"
                        f"Expiry Date: {doc.expiry_date}, Allowed Expiry Days: {doc.validity_days}. "
                    )
    
    def _check_required_documents(self):
        for rec in self:
            missing_docs = rec.document_record_ids.filtered(
                lambda d: d.required and d.is_active and not d.file
            )
            if missing_docs:
                raise ValidationError(
                    "You must upload all required documents before submission.\n"
                    f"Missing: {', '.join(missing_docs.mapped('document_id.name'))}"
                )


