# Copyright 2019 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models, modules
from odoo.tools.safe_eval import safe_eval, time as safe_time


class Users(models.Model):
    _inherit = "res.users"

    user_review_ids = fields.Many2many(string="Reviews", comodel_name="tier.review")
    sub_status_id = fields.Many2one('sub.status', string="Sub Status", default=lambda self: self._default_sub_status())

    @api.model
    def _default_sub_status(self):
        return self.env['sub.status'].search([('status_type', '=', 'new')], limit=1)

    @api.model
    def review_user_count(self):
        user_reviews = []
        user = self.env.user
        domain = [
            ("status", "=", "pending"),
            ("can_review", "=", True),
            ("id", "in", user.user_review_ids.ids),
        ]
        review_groups = self.env["tier.review"]._read_group(
            domain=domain,
            groupby=["model"],
            aggregates=["id:recordset"],
        )
        eval_context = {
            "uid": self.env.uid,
            "user": user,
            "time": safe_time,
            "context_today": fields.Date.context_today,
        }

        for model, tier_review in review_groups:
            Model = self.env[model]
            if not (tier_review and hasattr(Model, "can_review")):
                continue

            records_domain = [
                ("id", "in", tier_review.mapped("res_id")),
                ("validation_status", "!=", "rejected"),
                ("can_review", "=", True),
            ]
            records = (
                Model.with_user(user)
                .with_context(active_test=False)
                .search(records_domain)
            )
            if Model._state_field in Model._fields:
                records = records.filtered(
                    lambda x: x[x._state_field] != x._cancel_state
                )
            if not records:
                continue

            active_field = "active" in Model._fields
            icon = modules.module.get_module_icon(Model._original_module)

            actions = self.env["ir.actions.act_window"].sudo().search([
                ("res_model", "=", model),
            ])

            matched_any = False
            remaining_ids = set(records.ids)

            for action in actions:
                try:
                    action_domain = safe_eval(action.domain or "[]", eval_context)
                except Exception:
                    action_domain = []

                if not action_domain:
                    continue

                filtered = Model.with_user(user).with_context(active_test=False).search(
                    [("id", "in", list(remaining_ids))] + action_domain
                )
                if not filtered:
                    continue

                matched_any = True
                remaining_ids -= set(filtered.ids)
                user_reviews.append({
                    "id": filtered[0].id,
                    "name": action.name,
                    "model": model,
                    "action_id": action.id,
                    "active_field": active_field,
                    "icon": icon,
                    "type": "tier_review",
                    "pending_count": len(filtered),
                })

            if not matched_any:
                user_reviews.append({
                    "id": records[0].id,
                    "name": Model._description,
                    "model": model,
                    "active_field": active_field,
                    "icon": icon,
                    "type": "tier_review",
                    "pending_count": len(records),
                })
            elif remaining_ids:
                leftover = Model.browse(list(remaining_ids))
                user_reviews.append({
                    "id": leftover[0].id,
                    "name": Model._description,
                    "model": model,
                    "active_field": active_field,
                    "icon": icon,
                    "type": "tier_review",
                    "pending_count": len(leftover),
                })
        # return list(user_reviews.values())
        return user_reviews
    

    @api.model
    def get_review_action(self, action_id, active_field=False):
        action = self.env["ir.actions.act_window"].sudo().browse(action_id)
        if not action.exists():
            return False
        action_dict = action.sudo().read()[0]
        eval_context = {
            "uid": self.env.uid,
            "user": self.env.user,
            "time": safe_time,
            "context_today": fields.Date.context_today,
        }
        base_domain = safe_eval(action_dict.get("domain") or "[]", eval_context)
        extra = [("can_review", "=", True)]
        if active_field:
            extra.append(("active", "in", [True, False]))
        action_dict["domain"] = base_domain + extra
        views = action_dict.get("views") or []
        others = [v for v in views if v[1] != "kanban"]
        action_dict["views"] = [(False, "kanban")] + others
        action_dict["view_mode"] = ",".join(v[1] for v in action_dict["views"])
        action_dict["view_id"] = False
        return action_dict
