from odoo import models
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval


class IrRule(models.Model):
    """Extend ir.rule to apply role-based UI restrictions."""
    _inherit = "ir.rule"

    def _compute_domain(self, model_name, mode="read"):
        """
        Override _compute_domain to include role-based domain restrictions.
        """
        user = self.env.user
        user_roles = user.access_role_id.role_management_id
        role_domains = []
        for role in user_roles:
            for access in role.domain_ids:
                if access.domain_model_name == model_name and access.name:
                    role_domains.append(safe_eval(access.name))
        base_domain = super()._compute_domain(model_name, mode=mode)
        if role_domains:
            role_domain_combined = expression.OR(role_domains)
            return expression.AND([base_domain,
                                   role_domain_combined]) if base_domain else role_domain_combined
        return base_domain
