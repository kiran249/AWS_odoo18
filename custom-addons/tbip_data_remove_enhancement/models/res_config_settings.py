import logging

from odoo import _, models
from odoo.tools import SQL

_logger = logging.getLogger(__name__)

PARAM_PROTECTED_MODELS = "tbip_data_remove_enhancement.protected_models"
PARAM_SKIP_STEPS = "tbip_data_remove_enhancement.remove_all_skip_steps"

#tbip_data_remove still lists models renamed since Odoo 16.
LEGACY_MODEL_NAMES = {
    "stock.production.lot": "stock.lot",
}

# Core steps of Remove All, in thetbip_data_remove order. The key is what
# PARAM_SKIP_STEPS refers to; each step calls the om method _remove_<key>.
REMOVE_ALL_STEPS = [
    "account",
    "quality",
    "website",
    "quality_setting",
    "inventory",
    "purchase",
    "mrp",
    "sales",
    "project",
    "pos",
    "expense",
    "account_chart",
    "message",
]


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    def _tbip_param_list(self, key):
        value = self.env["ir.config_parameter"].sudo().get_param(key) or ""
        return {item.strip() for item in value.split(",") if item.strip()}

    def _remove_data(self, o, s=[]):  # noqa: B006 - same signature astbip_data_remove
        """Same astbip_data_remove, but an error no longer aborts the rest.

        The base method kept the cursor in an aborted transaction after the
        first failing DELETE, so every later table and sequence silently
        failed too. Each table now runs in its own savepoint, errors and row
        counts are collected in the ``tbip_remove_stats`` context entry, the
        models listed in the protected-models parameter are kept, and legacy
        model names are mapped to their Odoo 18 names.
        """
        if not self.env.user.has_group("base.group_system"):
            return False
        cr = self.env.cr
        stats = self.env.context.get("tbip_remove_stats")
        protected = self._tbip_param_list(PARAM_PROTECTED_MODELS)
        self.env.flush_all()
        for name in dict.fromkeys(LEGACY_MODEL_NAMES.get(name, name) for name in o):
            if name in protected:
                _logger.info("remove data: %s kept (protected)", name)
                continue
            if name not in self.env:
                continue
            model = self.env[name]
            if model._abstract or model._transient or not model._auto:
                continue
            try:
                with cr.savepoint():
                    cr.execute(SQL("DELETE FROM %s", SQL.identifier(model._table)))
                    count = cr.rowcount
                cr.commit()
                if stats is not None:
                    stats["rows"].append((name, count))
            except Exception as error:  # noqa: BLE001 - reported, the next tables still run
                _logger.warning("remove data error: %s,%s", name, error)
                if stats is not None:
                    stats["errors"].append("%s: %s" % (name, error))
        self.env.invalidate_all()
        for prefix in s:
            domain = ["|", ("code", "=ilike", prefix + "%"), ("prefix", "=ilike", prefix + "%")]
            try:
                with cr.savepoint():
                    sequences = self.env["ir.sequence"].sudo().search(domain)
                    if sequences:
                        sequences.write({"number_next": 1})
            except Exception as error:  # noqa: BLE001
                _logger.warning("reset sequence data error: %s,%s", prefix, error)
                if stats is not None:
                    stats["errors"].append(_("sequence %(prefix)s: %(error)s", prefix=prefix, error=error))
        return True

    def _remove_all(self):
        """TBIP profiles first, then the core steps, then orphan links.

        The TBIP transaction tables hold RESTRICT keys on
        account.analytic.account and account.account, so they must be gone
        before the core Account step. Core steps listed in the skip parameter
        (by default the chart of accounts and projects) are left out.
        """
        if not self.env.user.has_group("base.group_system"):
            return False
        stats = self.env.context.get("tbip_remove_stats")
        if stats is None:
            stats = self.env["tbip.remove.data.log"]._tbip_new_stats()
            self = self.with_context(tbip_remove_stats=stats)
        Profile = self.env["tbip.remove.data.profile"]
        for profile in Profile.search([("include_in_remove_all", "=", True)]):
            profile._tbip_execute(stats)
        skipped = self._tbip_param_list(PARAM_SKIP_STEPS)
        for step in REMOVE_ALL_STEPS:
            if step in skipped:
                _logger.info("remove data: core step %s skipped", step)
                continue
            getattr(self, "_remove_%s" % step)()
        Profile._tbip_clean_orphans(stats)
        return True

    def _tbip_report(self, method_name, title):
        """Run antbip_data_remove button, then log and notify the outcome."""
        Log = self.env["tbip.remove.data.log"]
        stats = Log._tbip_new_stats()
        this = self.with_context(tbip_remove_stats=stats)
        getattr(super(ResConfigSettings, this), method_name)()
        return Log._tbip_log_and_notify(title, stats)

    #tbip_data_remove buttons, now reported and logged

    def action_remove_all(self):
        return self._tbip_report("action_remove_all", _("Remove All Transactions"))

    def action_remove_sales(self):
        return self._tbip_report("action_remove_sales", _("Remove Sales"))

    def action_remove_pos(self):
        return self._tbip_report("action_remove_pos", _("Remove POS"))

    def action_remove_purchase(self):
        return self._tbip_report("action_remove_purchase", _("Remove Purchase"))

    def action_remove_expense(self):
        return self._tbip_report("action_remove_expense", _("Remove Expense"))

    def action_remove_mrp(self):
        return self._tbip_report("action_remove_mrp", _("Remove Manufacturing"))

    def action_remove_mrp_bom(self):
        return self._tbip_report("action_remove_mrp_bom", _("Remove BOM"))

    def action_remove_inventory(self):
        return self._tbip_report("action_remove_inventory", _("Remove Inventory"))

    def action_remove_account(self):
        return self._tbip_report("action_remove_account", _("Remove Accounting Entries"))

    def action_remove_account_chart(self):
        return self._tbip_report("action_remove_account_chart", _("Remove Account Chart"))

    def action_remove_project(self):
        return self._tbip_report("action_remove_project", _("Remove Projects"))

    def action_remove_quality(self):
        return self._tbip_report("action_remove_quality", _("Remove Quality"))

    def action_remove_quality_setting(self):
        return self._tbip_report("action_remove_quality_setting", _("Remove Quality Settings"))

    def action_remove_website(self):
        return self._tbip_report("action_remove_website", _("Remove Website"))

    def action_remove_product(self):
        return self._tbip_report("action_remove_product", _("Remove Products"))

    def action_remove_product_attribute(self):
        return self._tbip_report("action_remove_product_attribute", _("Remove Product Attributes"))

    def action_remove_message(self):
        return self._tbip_report("action_remove_message", _("Remove Messages"))

    # TBIP buttons

    def action_tbip_open_profiles(self):
        return self.env["ir.actions.act_window"]._for_xml_id("tbip_data_remove_enhancement.action_tbip_remove_data_profile")

    def action_tbip_open_logs(self):
        return self.env["ir.actions.act_window"]._for_xml_id("tbip_data_remove_enhancement.action_tbip_remove_data_log")

    def action_tbip_load_presets(self):
        return self.env["tbip.remove.data.profile"].action_load_presets()

    def action_tbip_run_profiles(self):
        """Run only the profiles flagged for Remove All, without the core steps."""
        Log = self.env["tbip.remove.data.log"]
        stats = Log._tbip_new_stats()
        for profile in self.env["tbip.remove.data.profile"].search([("include_in_remove_all", "=", True)]):
            profile._tbip_execute(stats)
        return Log._tbip_log_and_notify(_("Remove Custom Module Transactions"), stats)

    def action_tbip_clean_orphans(self):
        Log = self.env["tbip.remove.data.log"]
        stats = Log._tbip_new_stats()
        self.env["tbip.remove.data.profile"]._tbip_clean_orphans(stats)
        return Log._tbip_log_and_notify(_("Clean Orphan Links"), stats)
