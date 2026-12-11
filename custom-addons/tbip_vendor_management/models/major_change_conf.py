from odoo import api, fields, models, Command, _
from odoo.exceptions import ValidationError
import logging
_logger = logging.getLogger(__name__)



class MajorChangeConfiguration(models.Model):
    _name = "major.change.configuration"
    _description = "Major Change Configuration"
    _rec_name = "model_id"

    model_id = fields.Many2one(
        "ir.model",
        string="Model",
        required=True,
        ondelete="cascade",
    )

    major_field_ids = fields.Many2many(
        "ir.model.fields",
        "major_change_config_field_rel",
        "config_id",
        "field_id",
        string="Major Change Fields",
        domain="[('model_id', '=', model_id), ('store', '=', True)]",
    )

    line_ids = fields.One2many(
        "major.change.configuration.line",
        "configuration_id",
        string="Related Field Configuration",
    )

    _sql_constraints = [
        (
            "model_unique",
            "unique(model_id)",
            "Only one major change configuration is allowed per model.",
        ),
    ]

    # ---------------------------------------------------------
    # Automatically create/remove One2many configuration lines
    # ---------------------------------------------------------

    @api.onchange("major_field_ids")
    def _onchange_major_field_ids(self):
        selected = self.major_field_ids.filtered(lambda f: f.ttype == "one2many")

        # keep the lines (and the user's related field choices) of fields still selected
        lines = self.line_ids.filtered(lambda l: l.field_id in selected)

        # add one new line for each newly selected One2many field
        Line = self.env["major.change.configuration.line"]
        for field in selected - lines.field_id:
            lines |= Line.new({"field_id": field.id})

        self.line_ids = lines

    def _sync_related_field_lines(self):
        Line = self.env["major.change.configuration.line"]

        for rec in self:
            selected_fields = rec.major_field_ids.filtered(
                lambda field: field.ttype == "one2many"
            )

            selected_ids = set(selected_fields.ids)

            # Delete lines whose One2many fields were removed.
            obsolete_lines = rec.line_ids.filtered(
                lambda line: line.field_id.id not in selected_ids
            )
            obsolete_lines.unlink()

            existing_ids = set(rec.line_ids.mapped("field_id").ids)

            # Create missing lines.
            for field in selected_fields:
                if field.id not in existing_ids:
                    Line.create({
                        "configuration_id": rec.id,
                        "field_id": field.id,
                    })

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_related_field_lines()
        return records

    def write(self, vals):
        res = super().write(vals)

        if "major_field_ids" in vals:
            self._sync_related_field_lines()

        return res

    # ---------------------------------------------------------
    # Validations
    # ---------------------------------------------------------

    @api.constrains("major_field_ids", "model_id")
    def _check_major_fields(self):
        for rec in self:
            invalid_fields = rec.major_field_ids.filtered(
                lambda field: field.model_id != rec.model_id
            )

            if invalid_fields:
                raise ValidationError(
                    _("Selected fields must belong to the configured model.")
                )

    @api.constrains("line_ids", "major_field_ids")
    def _check_related_field_configuration(self):
        for rec in self:
            for line in rec.line_ids:
                if line.field_id not in rec.major_field_ids:
                    raise ValidationError(
                        _("Related field configuration must belong to a selected major field.")
                    )

                if line.field_id.ttype != "one2many":
                    raise ValidationError(
                        _("Related field configuration is allowed only for One2many fields.")
                    )


class MajorChangeConfigurationLine(models.Model):
    _name = "major.change.configuration.line"
    _description = "Major Change Configuration Line"

    configuration_id = fields.Many2one(
        "major.change.configuration",
        string="Configuration",
        required=True,
        ondelete="cascade",
    )

    field_id = fields.Many2one(
        "ir.model.fields",
        string="One2many Field",
        required=True,
        ondelete="cascade",
        domain=[
            ("model_id.model", "=", "res.partner"),
            ("ttype", "=", "one2many"),
        ],
    )

    related_field_ids = fields.Many2many(
        "ir.model.fields",
        "major_change_related_field_rel",
        "line_id",
        "field_id",
        string="Related Fields",
        domain="[('model_id.model', '=', field_id.relation), ('store', '=', True)]",
    )

    related_field_domain = fields.Binary(
        compute="_compute_related_field_domain",
    )

    @api.depends("field_id")
    def _compute_related_field_domain(self):
        for rec in self:
            if rec.field_id and rec.field_id.relation:
                rec.related_field_domain = [
                    ("model_id.model", "=", rec.field_id.relation),
                    ("store", "=", True),
                ]
            else:
                rec.related_field_domain = [
                    ("id", "=", False),
                ]

    @api.constrains("field_id", "related_field_ids")
    def _check_related_fields(self):
        for rec in self:
            if not rec.field_id:
                raise ValidationError(
                    _("One2many Field is required.")
                )

            invalid_fields = rec.related_field_ids.filtered(
                lambda field: field.model_id.model != rec.field_id.relation
            )

            if invalid_fields:
                raise ValidationError(
                    _("Related fields must belong to the One2many relation model.")
                )