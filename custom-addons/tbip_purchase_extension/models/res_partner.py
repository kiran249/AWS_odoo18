# -*- coding: utf-8 -*-
from odoo import api, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _eligible_vendor_domain(self):
        """SCM.P03.5 — only Approved vendors with an Active sub-status are
        selectable as Purchase Order / Contract vendors.

        Applied as a runtime search filter (not a static view domain) so it
        cannot be defeated by stale view arch or view-inheritance ordering.
        Guarded so it degrades gracefully if the tier-validation fields are
        not present in a given install.
        """
        # Only actual vendors (excludes internal users / employee contacts,
        # which have supplier_rank = 0).
        domain = [("supplier_rank", ">", 0)]
        if "state" in self._fields:
            domain.append(("state", "=", "approved"))
        if "sub_status_id" in self._fields:
            domain.append(("sub_status_id.status_type", "=", "active"))
        return domain

    @api.model
    def name_search(self, name="", args=None, operator="ilike", limit=100):
        # Constrain only the Vendor picker (supplier mode) on purchase orders /
        # contracts. Deliberately NOT a _search override: res.users delegates to
        # res.partner, so a global _search hook re-enters during context_get and
        # causes infinite recursion.
        if self.env.context.get("res_partner_search_mode") == "supplier":
            args = (args or []) + self._eligible_vendor_domain()
        return super().name_search(
            name=name, args=args, operator=operator, limit=limit
        )
