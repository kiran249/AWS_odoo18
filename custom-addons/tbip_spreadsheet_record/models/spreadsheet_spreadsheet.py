# Copyright 2026 TechnoBrain Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class SpreadsheetSpreadsheet(models.Model):
    _inherit = "spreadsheet.spreadsheet"

    res_model = fields.Char(
        "Linked Model", index=True, readonly=True, copy=False
    )
    res_id = fields.Many2oneReference(
        "Linked Record ID",
        model_field="res_model",
        index=True,
        readonly=True,
        copy=False,
    )
    res_model_name = fields.Char(
        "Linked Document Type", compute="_compute_res_record"
    )
    res_name = fields.Char("Linked Record", compute="_compute_res_record")

    @api.depends("res_model", "res_id")
    def _compute_res_record(self):
        IrModel = self.env["ir.model"]
        for sheet in self:
            sheet.res_model_name = False
            sheet.res_name = False
            if not sheet.res_model or sheet.res_model not in self.env:
                continue
            sheet.res_model_name = IrModel._get(sheet.res_model).name
            record = self.env[sheet.res_model].browse(sheet.res_id).exists()
            if not record:
                sheet.res_name = _("(deleted record)")
                continue
            try:
                record.check_access("read")
                sheet.res_name = record.display_name
            except AccessError:
                sheet.res_name = _("(no access)")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @api.model
    def _get_linked_record(self, res_model, res_id):
        """Return the record behind a smart button after checking that the
        feature is enabled for its model and that the user may read it."""
        config = self.env["spreadsheet.record.config"]._get_config(res_model)
        if not config:
            raise UserError(_("Spreadsheets are not enabled for this document type."))
        record = self.env[res_model].browse(int(res_id)).exists()
        if not record:
            raise UserError(_("The document no longer exists."))
        record.check_access("read")
        return record, config

    @api.model
    def _record_domain(self, res_model, res_id):
        return [("res_model", "=", res_model), ("res_id", "=", int(res_id))]

    @api.model
    def _prepare_record_spreadsheet_vals(self, record, config):
        vals = {
            "name": _(
                "%(document)s - %(type)s",
                document=record.display_name,
                type=self.env["ir.model"]._get(record._name).name,
            ),
            "res_model": record._name,
            "res_id": record.id,
            "owner_id": self.env.user.id,
        }
        company = record["company_id"] if "company_id" in record._fields else False
        if company and company._name == "res.company":
            vals["company_id"] = company.id
        if config.contributor_group_ids:
            vals["contributor_group_ids"] = [(6, 0, config.contributor_group_ids.ids)]
        if config.reader_group_ids:
            vals["reader_group_ids"] = [(6, 0, config.reader_group_ids.ids)]
        return vals

    @api.model
    def _create_record_spreadsheet(self, record, config):
        vals = self._prepare_record_spreadsheet_vals(record, config)
        template = config.template_id.sudo()
        if template:
            vals["spreadsheet_binary_data"] = template.spreadsheet_binary_data
        sheet = self.create(vals)
        if template:
            # Revisions not yet snapshotted are part of the template content
            Revision = self.env["spreadsheet.oca.revision"].sudo()
            revisions = Revision.search(
                [("model", "=", template._name), ("res_id", "=", template.id)],
                order="id",
            )
            if revisions:
                Revision.create(
                    [
                        {
                            "model": sheet._name,
                            "res_id": sheet.id,
                            "type": rev.type,
                            "client_id": rev.client_id,
                            "server_revision_id": rev.server_revision_id,
                            "next_revision_id": rev.next_revision_id,
                            "commands": rev.commands,
                        }
                        for rev in revisions
                    ]
                )
                sheet.invalidate_recordset(["spreadsheet_revision_ids"])
        return sheet

    # ------------------------------------------------------------------
    # Smart button entry points (called from the web client)
    # ------------------------------------------------------------------
    @api.model
    def get_record_spreadsheet_info(self, res_model, res_id):
        record, _config = self._get_linked_record(res_model, res_id)
        return {
            "count": self.search_count(self._record_domain(record._name, record.id)),
        }

    @api.model
    def action_open_record_spreadsheets(self, res_model, res_id):
        record, config = self._get_linked_record(res_model, res_id)
        domain = self._record_domain(record._name, record.id)
        sheets = self.search(domain, order="write_date desc")
        # No spreadsheet yet: create one and open the editor
        if not sheets:
            return self._create_record_spreadsheet(record, config).open_spreadsheet()
        # One spreadsheet: open it directly in the editor
        if len(sheets) == 1:
            return sheets.open_spreadsheet()
        # Several: let the user pick (or create another)
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "tbip_spreadsheet_record.spreadsheet_record_linked_action"
        )
        action["name"] = _("Spreadsheets: %s", record.display_name)
        action["domain"] = domain
        action["context"] = {
            "default_res_model": record._name,
            "default_res_id": record.id,
            "spreadsheet_record_link": True,
        }
        return action
    
    # @api.model
#     def action_open_record_spreadsheets(self, res_model, res_id):
#         record, config = self._get_linked_record(res_model, res_id)
#         domain = self._record_domain(record._name, record.id)
#         if not self.search_count(domain):
#             return self._create_record_spreadsheet(record, config).open_spreadsheet()
#         action = self.env["ir.actions.act_window"]._for_xml_id(
#             "tbip_spreadsheet_record.spreadsheet_record_linked_action"
#         )
#         action["name"] = _("Spreadsheets: %s", record.display_name)
#         action["domain"] = domain
#         action["context"] = {
#             "default_res_model": record._name,
#             "default_res_id": record.id,
#             "spreadsheet_record_link": True,
#         }
#         return action

    def action_new_record_spreadsheet(self):
        """'New Spreadsheet' header button of the linked-spreadsheets list.

        Called on the (possibly empty) selection; the document comes from the
        action context set by action_open_record_spreadsheets."""
        ctx = self.env.context
        record, config = self._get_linked_record(
            ctx.get("default_res_model"), ctx.get("default_res_id")
        )
        return (
            self.browse()._create_record_spreadsheet(record, config).open_spreadsheet()
        )

    def action_open_linked_record(self):
        self.ensure_one()
        record = self.env[self.res_model].browse(self.res_id).exists()
        if not record:
            raise UserError(_("The linked document no longer exists."))
        record.check_access("read")
        return {
            "type": "ir.actions.act_window",
            "res_model": record._name,
            "res_id": record.id,
            "views": [(False, "form")],
            "target": "current",
        }