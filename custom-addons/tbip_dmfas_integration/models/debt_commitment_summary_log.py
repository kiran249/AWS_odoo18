from odoo import models, fields, api, _


class DebtCommitmentSummaryLog(models.Model):
    _name = "debt.commitment.summary.log"
    _description = "Debt Commitment Summary Log"
    _order = "change_date desc, id desc"

    res_model = fields.Char(string="Model",required=True,index=True,readonly=True,)
    
    res_id = fields.Integer(string="Record ID",required=True,index=True,readonly=True,)

    user_id = fields.Many2one("res.users",string="Changed By",required=True,readonly=True,default=lambda self: self.env.user,)

    change_date = fields.Datetime(string="Date & Time",required=True,readonly=True,default=fields.Datetime.now,)

    change_type = fields.Selection(
        [
            ("create", "Created"),
            ("update", "Updated"),
            ("state", "Status Changed"),
            ("delete", "Deleted"),],
            string="Change Type",required=True,readonly=True,)

    field_name = fields.Char(string="Technical Field",readonly=True,)

    field_label = fields.Char(string="Field",readonly=True,)

    old_value = fields.Text(string="Old Value",readonly=True,)

    new_value = fields.Text(string="New Value",readonly=True,)

    summary = fields.Char(string="Summary",readonly=True,)




class DebtCommitmentSummaryMixin(models.AbstractModel):
    _name = "debt.commitment.summary.mixin"
    _description = "Debt Commitment Summary Mixin"

    # ---------------------------------------------------------
    # Fields which should NOT be tracked
    # ---------------------------------------------------------

    def _summary_log_excluded_fields(self):
        return {
            "id",
            "create_uid",
            "create_date",
            "write_uid",
            "write_date",
            "__last_update",
        }

    # ---------------------------------------------------------
    # Get readable value of a field
    # ---------------------------------------------------------

    def _summary_log_get_value(self, field_name):
        self.ensure_one()

        field = self._fields.get(field_name)

        if not field:
            return ""

        value = self[field_name]

        if value is False or value is None:
            return ""

        # -----------------------------------------------------
        # Many2one
        # -----------------------------------------------------

        if field.type == "many2one":
            return value.display_name if value else ""

        # -----------------------------------------------------
        # Many2many / One2many
        # -----------------------------------------------------

        if field.type in ("many2many", "one2many"):
            return ", ".join(value.mapped("display_name"))

        # -----------------------------------------------------
        # Selection
        # -----------------------------------------------------

        if field.type == "selection":

            selection = field.selection

            if callable(selection):
                selection = selection(self.env)

            selection_dict = dict(selection or [])

            return selection_dict.get(value, str(value))

        # -----------------------------------------------------
        # Boolean
        # -----------------------------------------------------

        if field.type == "boolean":
            return _("Yes") if value else _("No")

        # -----------------------------------------------------
        # Date
        # -----------------------------------------------------

        if field.type == "date":
            return str(value)

        # -----------------------------------------------------
        # Datetime
        # -----------------------------------------------------

        if field.type == "datetime":
            return str(value)

        # -----------------------------------------------------
        # Other fields
        # -----------------------------------------------------

        return str(value)

    # ---------------------------------------------------------
    # Create one summary log
    # ---------------------------------------------------------

    def _create_summary_log(
        self,
        change_type,
        field_name=False,
        old_value=False,
        new_value=False,):
        
        self.ensure_one()

        field = self._fields.get(field_name) if field_name else False

        field_label = field.string if field else False

        if change_type == "create":

            summary = _("Record created")

        elif change_type == "delete":

            summary = _("Record deleted")

        elif change_type == "state":

            summary = _(
                "%s changed from '%s' to '%s'"
            ) % (
                field_label or "Status",
                old_value or "",
                new_value or "",
            )

        else:

            summary = _(
                "%s changed from '%s' to '%s'"
            ) % (
                field_label or field_name or "",
                old_value or "",
                new_value or "",
            )

        self.env["debt.commitment.summary.log"].sudo().create({
            "res_model": self._name,
            "res_id": self.id,
            "user_id": self.env.user.id,
            "change_date": fields.Datetime.now(),
            "change_type": change_type,
            "field_name": field_name,
            "field_label": field_label,
            "old_value": old_value,
            "new_value": new_value,
            "summary": summary,
        })

    # ---------------------------------------------------------
    # CREATE
    # ---------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):

        records = super().create(vals_list)

        for record in records:

            record._create_summary_log(
                change_type="create"
            )

        return records

    # ---------------------------------------------------------
    # WRITE
    # ---------------------------------------------------------

    def write(self, vals):

        excluded_fields = self._summary_log_excluded_fields()

        # -----------------------------------------------------
        # Capture old values BEFORE write
        # -----------------------------------------------------

        old_values = {}

        for record in self:

            old_values[record.id] = {}

            for field_name in vals:

                if field_name in excluded_fields:
                    continue

                if field_name not in record._fields:
                    continue

                old_values[record.id][field_name] = (
                    record._summary_log_get_value(field_name)
                )

        # -----------------------------------------------------
        # Actual write
        # -----------------------------------------------------

        result = super().write(vals)

        # -----------------------------------------------------
        # Compare OLD vs NEW values
        # -----------------------------------------------------

        for record in self:

            record_old_values = old_values.get(record.id, {})

            for field_name, old_value in record_old_values.items():

                new_value = record._summary_log_get_value(field_name)

                # Nothing actually changed
                if old_value == new_value:
                    continue

                change_type = (
                    "state"
                    if field_name == "state"
                    else "update"
                )

                record._create_summary_log(
                    change_type=change_type,
                    field_name=field_name,
                    old_value=old_value,
                    new_value=new_value,
                )

        return result

    # ---------------------------------------------------------
    # DELETE
    # ---------------------------------------------------------

    def unlink(self):

        for record in self:

            record._create_summary_log(
                change_type="delete"
            )

        return super().unlink()