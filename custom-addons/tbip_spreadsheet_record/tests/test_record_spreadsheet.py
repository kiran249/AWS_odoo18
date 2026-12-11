# Copyright 2026 TechnoBrain Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import HttpCase, TransactionCase

WIDGET = "//widget[@name='spreadsheet_record_button']"


@tagged("post_install", "-at_install")
class TestRecordSpreadsheet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner_model = cls.env["ir.model"]._get("res.partner")
        cls.country_model = cls.env["ir.model"]._get("res.country")
        cls.user = new_test_user(
            cls.env,
            login="sheet_user",
            groups="base.group_user,base.group_partner_manager,"
            "tbip_spreadsheet.group_user",
        )
        cls.partner = cls.env["res.partner"].create({"name": "Ministry of Finance"})
        # Start from a known state, whatever the database configuration is
        cls.env["ir.config_parameter"].set_param("tbip_spreadsheet_record.enabled", "")
        cls.env["spreadsheet.record.config"].with_context(
            active_test=False
        ).search([]).unlink()

    def _enable(self, *models):
        settings = self.env["res.config.settings"].create(
            {
                "spreadsheet_record_enabled": bool(models),
                "spreadsheet_record_model_ids": [(6, 0, [m.id for m in models])],
            }
        )
        settings.execute()

    def _form_arch(self, model):
        view = self.env[model].with_user(self.user).get_views([(False, "form")])
        return etree.fromstring(view["views"]["form"]["arch"])

    def test_settings_and_view_injection(self):
        self.assertFalse(self._form_arch("res.partner").xpath(WIDGET))
        self._enable(self.partner_model)
        arch = self._form_arch("res.partner")
        widgets = arch.xpath(WIDGET)
        self.assertEqual(len(widgets), 1)
        # Injected in the existing main button box, not in a sub-view
        box = widgets[0].getparent()
        self.assertEqual(box.get("name"), "button_box")
        self.assertFalse(box.xpath("ancestor::field"))
        # Settings round-trip
        settings = self.env["res.config.settings"].create({})
        self.assertTrue(settings.spreadsheet_record_enabled)
        self.assertEqual(settings.spreadsheet_record_model_ids, self.partner_model)
        # Disabling the feature removes the button (view cache cleared)
        self._enable()
        self.assertFalse(self._form_arch("res.partner").xpath(WIDGET))

    def test_button_hidden_without_spreadsheet_group(self):
        self._enable(self.partner_model)
        other = new_test_user(self.env, login="no_sheet", groups="base.group_user")
        view = self.env["res.partner"].with_user(other).get_views([(False, "form")])
        arch = etree.fromstring(view["views"]["form"]["arch"])
        self.assertFalse(arch.xpath(WIDGET))

    def test_button_box_created_when_missing(self):
        self._enable(self.country_model)
        arch = self._form_arch("res.country")
        widgets = arch.xpath(WIDGET)
        self.assertEqual(len(widgets), 1)
        self.assertEqual(widgets[0].getparent().get("name"), "button_box")

    def test_unselected_model_is_archived_and_restored(self):
        self._enable(self.partner_model)
        config = self.env["spreadsheet.record.config"].search(
            [("model", "=", "res.partner")]
        )
        template = self.env["spreadsheet.spreadsheet"].create({"name": "Tpl"})
        config.template_id = template
        self._enable(self.country_model)
        self.assertFalse(config.active)
        self._enable(self.partner_model, self.country_model)
        self.assertTrue(config.active)
        self.assertEqual(config.template_id, template)

    def test_create_open_and_count(self):
        self._enable(self.partner_model)
        Sheet = self.env["spreadsheet.spreadsheet"].with_user(self.user)
        info = Sheet.get_record_spreadsheet_info("res.partner", self.partner.id)
        self.assertEqual(info["count"], 0)
        action = Sheet.action_open_record_spreadsheets("res.partner", self.partner.id)
        self.assertEqual(action["tag"], "action_spreadsheet_edit")
        sheet = Sheet.browse(action["params"]["spreadsheet_id"])
        self.assertEqual((sheet.res_model, sheet.res_id), ("res.partner", self.partner.id))
        self.assertEqual(sheet.owner_id, self.user)
        self.assertIn("Ministry of Finance", sheet.name)
        self.assertEqual(sheet.res_name, self.partner.display_name)
        # Second click: the only linked sheet opens directly
        action = Sheet.action_open_record_spreadsheets("res.partner", self.partner.id)
        self.assertEqual(action["tag"], "action_spreadsheet_edit")
        self.assertEqual(action["params"]["spreadsheet_id"], sheet.id)
        # A second sheet: the smart button now lists them
        new = Sheet.with_context(
            default_res_model="res.partner", default_res_id=self.partner.id
        ).action_new_record_spreadsheet()
        self.assertEqual(new["tag"], "action_spreadsheet_edit")
        self.assertEqual(
            Sheet.get_record_spreadsheet_info("res.partner", self.partner.id)["count"], 2
        )
        action = Sheet.action_open_record_spreadsheets("res.partner", self.partner.id)
        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(Sheet.search_count(action["domain"]), 2)
        # Link back to the document
        back = sheet.action_open_linked_record()
        self.assertEqual((back["res_model"], back["res_id"]), ("res.partner", self.partner.id))

    def test_template_and_groups(self):
        self._enable(self.partner_model)
        template = self.env["spreadsheet.spreadsheet"].create(
            {"name": "Budget template", "spreadsheet_raw": {"sheets": [{"id": "s"}]}}
        )
        self.env["spreadsheet.oca.revision"].create(
            {
                "model": template._name,
                "res_id": template.id,
                "type": "REMOTE_REVISION",
                "commands": "[]",
            }
        )
        group = self.env.ref("base.group_user")
        config = self.env["spreadsheet.record.config"].search(
            [("model", "=", "res.partner")]
        )
        config.write(
            {"template_id": template.id, "reader_group_ids": [(6, 0, group.ids)]}
        )
        Sheet = self.env["spreadsheet.spreadsheet"].with_user(self.user)
        action = Sheet.action_open_record_spreadsheets("res.partner", self.partner.id)
        sheet = Sheet.browse(action["params"]["spreadsheet_id"]).sudo()
        self.assertEqual(sheet.spreadsheet_raw, {"sheets": [{"id": "s"}]})
        self.assertEqual(len(sheet.spreadsheet_revision_ids), 1)
        self.assertEqual(sheet.reader_group_ids, group)
        # The template keeps its own revision
        self.assertEqual(
            self.env["spreadsheet.oca.revision"].search_count(
                [("model", "=", template._name), ("res_id", "=", template.id)]
            ),
            1,
        )

    def test_guards(self):
        Sheet = self.env["spreadsheet.spreadsheet"].with_user(self.user)
        with self.assertRaises(UserError):  # not enabled
            Sheet.action_open_record_spreadsheets("res.partner", self.partner.id)
        self._enable(self.partner_model)
        with self.assertRaises(UserError):  # missing record
            Sheet.action_open_record_spreadsheets("res.partner", 10**9)
        restricted = new_test_user(
            self.env, login="portalish", groups="base.group_portal"
        )
        with self.assertRaises(AccessError):
            self.env["spreadsheet.spreadsheet"].with_user(
                restricted
            ).action_open_record_spreadsheets("res.partner", self.partner.id)


@tagged("post_install", "-at_install")
class TestRecordSpreadsheetUi(HttpCase):
    def test_tour(self):
        settings = self.env["res.config.settings"].create(
            {
                "spreadsheet_record_enabled": True,
                "spreadsheet_record_model_ids": [
                    (6, 0, self.env["ir.model"]._get("res.partner").ids)
                ],
            }
        )
        settings.execute()
        partner = self.env["res.partner"].create({"name": "Provincial Treasury"})
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{partner.id}",
            "tbip_spreadsheet_record_tour",
            login="admin",
        )
        sheets = self.env["spreadsheet.spreadsheet"].search(
            [("res_model", "=", "res.partner"), ("res_id", "=", partner.id)]
        )
        self.assertEqual(len(sheets), 1)