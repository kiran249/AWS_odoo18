from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError
from datetime import date
from odoo.tools.safe_eval import safe_eval
import base64


class AuthDocument(models.Model):
    _name = "auth.document"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Authorization Document"

    sequence = fields.Integer(string="Sequence", default=lambda self: self._default_sequence(), tracking=True)
    name = fields.Char(string="Name", required=True, copy=False, tracking=True, translate=True)
    description = fields.Text(string="Description", copy=False, tracking=True, translate=True)
    required = fields.Boolean(string="Required", copy=False, tracking=True)
    is_active = fields.Boolean(string="Active", default=True, copy=False, tracking=True)
    type = fields.Selection([
        ('pdf', "PDF"),
        ('image', "Image (JPEG, PNG, GIF)"),
        ('spreadsheet', "Spreadsheet (XLSX, XLS)"),
    ], string="Type", required=True, default="pdf", copy=False, tracking=True)

    max_file_size_mb = fields.Float(string="Max File Size (MB)", default=5.0,
                                    help="Maximum allowed file size in MB. Set to 0 for no limit.", copy=False,
                                    tracking=True)
    expiry_track = fields.Boolean(string="Track Expiry", store=True, copy=False, tracking=True)
    validity_days = fields.Integer(string="Min.Validity (Days)", store=True,
                                   help="Number of days before expiry to notify.", copy=False, tracking=True)

    model_ids = fields.Many2many(
        "ir.model",
        "auth_document_model_rel",
        "auth_document_id",  # ← column pointing to auth.document (was "document_id" — too generic, caused conflict)
        "ir_model_id",  # ← column pointing to ir.model (was "model_id")
        string="Applies To",
        domain=[("transient", "=", False)],
        help="Models this document template can be used with.", tracking=True
    )
    domain = fields.Char(
        string="Domain",
        help="Set a domain to filter applicable records",
    )
    model_line_ids = fields.One2many(
        "auth.document.line",
        "document_id",
        string="Model Domain Rules",
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            rec._sync_model_lines()
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'model_ids' in vals:
            for rec in self:
                rec._sync_model_lines()
        return res

    def _sync_model_lines(self):
        """Sync model_line_ids with model_ids at DB level."""
        existing = {line.model_id.id: line for line in self.model_line_ids}
        current_model_ids = set(self.model_ids.ids)

        for model_id, line in list(existing.items()):
            if model_id not in current_model_ids:
                line.unlink()

        for model_id in current_model_ids:
            if model_id not in existing:
                self.env['auth.document.line'].create({
                    'document_id': self.id,
                    'model_id': model_id,
                    'definition_domain': '[]',
                })

    @api.model
    def _default_sequence(self):
        max_seq = self.search([], order="sequence desc", limit=1).sequence
        return (max_seq or 0) + 1

    def action_view_document_records(self):
        self.ensure_one()

        return {
            "type": "ir.actions.act_window",
            "name": "Document Records",
            "res_model": "auth.document.record",
            "view_mode": "list,form",
            "domain": [
                ("document_id", "=", self.id),
                ("file", "!=", False),
            ],
            "context": {
                "default_document_id": self.id,
            },
        }


class AuthDocumentModelLine(models.Model):
    _name = "auth.document.line"
    _description = "Auth Document Model Applicability Line"

    document_id = fields.Many2one(
        "auth.document", required=True, ondelete="cascade"
    )
    model_id = fields.Many2one(
        "ir.model", string="Model", required=True,
        ondelete="cascade", domain=[("transient", "=", False)]
    )
    model_name = fields.Char(
        related="model_id.model", store=True, readonly=True
    )
    definition_domain = fields.Char(
        string="Domain", default="[]"
    )

    def action_open_domain_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Edit Domain Rule',
            'res_model': 'auth.document.line',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }


class AuthDocumentRecord(models.Model):
    """
    Stores the actual uploaded file for any record in any model.
    Replaces res.partner.auth.document and works for every model that
    uses AuthDocumentMixin (or has a manual One2many pointing here).
    """
    _name = "auth.document.record"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Document Record"
    _rec_name = "document_id"
    _order = "document_id, id"
    _sql_constraints = [
        (
            'unique_record_document',
            'unique(res_model, res_id, document_id)',
            'This document already exists for this record.'
        )
    ]

    # ── Dynamic reference ──────────────────────────
    res_model = fields.Char(
        string="Related Model", index=True,
        help="Technical model name", required=True, tracking=True
    )
    res_id = fields.Integer(string="Related Record ID", index=True, readonly=True, required=True)

    # ─────────────────────────────────────────────────────────────────────

    document_id = fields.Many2one(
        "auth.document",
        string="Document",
        required=True,
        domain="[('model_ids.model', '=', res_model)]",  # res_model is a field on the same record
        ondelete="cascade", tracking=True
    )

    # ── Denormalised / related fields from template ───────────────────────
    sequence = fields.Integer(
        string="Sequence",
        compute="_compute_sequence",
        store=False,
        readonly=True,
    )
    required = fields.Boolean(string="Required", compute="_compute_document_fields", store=True, readonly=True)
    description = fields.Text(string="Description", compute="_compute_document_fields", store=True, readonly=True)
    is_active = fields.Boolean(string="Is Active", compute="_compute_document_fields", store=True, readonly=True)
    file_type = fields.Selection(
        selection=[
            ('pdf', "PDF"),
            ('image', "Image (JPEG, PNG, GIF)"),
            ('spreadsheet', "Spreadsheet (XLSX, XLS)"),
        ],
        compute="_compute_document_fields",
        store=True,
        readonly=True
    )
    max_file_size_mb = fields.Float(string="Max File Size (MB)", compute="_compute_document_fields", store=True,
                                    readonly=True)
    expiry_track = fields.Boolean(string="Track Expiry", compute="_compute_document_fields", store=True, readonly=True)
    validity_days = fields.Integer(string="Min.Validity Days", compute="_compute_document_fields", store=True,
                                   readonly=True)
    # ─────────────────────────────────────────────────────────────────────

    file = fields.Binary(string="Document File")
    file_name = fields.Char(string="File Name", tracking=True)
    file_size_display = fields.Char(string="File Size", compute="_compute_file_size", store=True)
    expiry_date = fields.Date(string="Expiry Date", tracking=True)
    expires_in = fields.Integer(string="Expires In (Days)", compute="_compute_expires_in", store=True)

    # ── Helpers ──────────────────────────────────────────────────────────
    @api.depends(
        'document_id',
        'document_id.required',
        'document_id.description',
        'document_id.is_active',
        'document_id.type',
        'document_id.max_file_size_mb',
        'document_id.expiry_track',
        'document_id.validity_days',
    )
    def _compute_document_fields(self):
        for rec in self:
            doc = rec.document_id
            if doc:
                rec.required = doc.required
                rec.description = doc.description
                rec.is_active = doc.is_active
                rec.file_type = doc.type
                rec.max_file_size_mb = doc.max_file_size_mb
                rec.expiry_track = doc.expiry_track
                rec.validity_days = doc.validity_days
            else:
                rec.required = False
                rec.description = False
                rec.is_active = False
                rec.file_type = False
                rec.max_file_size_mb = 0.0
                rec.expiry_track = False
                rec.validity_days = 0

    @api.depends('document_id', 'document_id.sequence', 'res_model', 'res_id')
    def _compute_sequence(self):
        # Group records by parent
        grouped_records = {}
        for rec in self:
            key = (rec.res_model, rec.res_id)
            grouped_records.setdefault(key, self.env['auth.document.record'])
            grouped_records[key] |= rec

        for (res_model, res_id), records in grouped_records.items():
            # Load ALL siblings under this parent (saved + currently in memory)
            all_siblings = records
            if res_model and res_id:
                saved_siblings = self.sudo().search([
                    ("res_model", "=", res_model),
                    ("res_id", "=", res_id),
                ])
                all_siblings = saved_siblings | records

            # Sort by template sequence then id
            sorted_docs = all_siblings.sorted(
                key=lambda d: (d.document_id.sequence or 0, d.id or 0)
            )

            # Number them 1, 2, 3... but only assign to records in our recordset
            for index, doc in enumerate(sorted_docs, start=1):
                if doc in records:
                    doc.sequence = index

    def _get_file_size_bytes(self):
        """Calculate actual file size from base64 without fully decoding (memory-safe)."""
        self.ensure_one()
        if not self.file:
            return 0
        b64 = self.file if isinstance(self.file, str) else self.file.decode("ascii")
        return int(len(b64) * 3 / 4) - b64.count("=")

    @api.depends("file")
    def _compute_file_size(self):
        for rec in self:
            if not rec.file:
                rec.file_size_display = False
                continue
            size = rec._get_file_size_bytes()
            if size < 1024:
                rec.file_size_display = f"{size} B"
            elif size < 1024 ** 2:
                rec.file_size_display = f"{size / 1024:.1f} KB"
            else:
                rec.file_size_display = f"{size / 1024 ** 2:.2f} MB"

    @api.depends("expiry_date")
    def _compute_expires_in(self):
        today = fields.Date.today()
        for rec in self:
            rec.expires_in = (rec.expiry_date - today).days if rec.expiry_date else 0

    # ── Constraints ───────────────────────────────────────────────────────

    @api.onchange("file", "file_name", "file_type")
    def _validate_file(self):
        ALLOWED = {
            "pdf": (".pdf",),
            "image": (".png", ".jpg", ".jpeg", ".gif"),
            "spreadsheet": (".xlsx", ".xls"),
        }
        for rec in self:
            if not rec.file:
                continue

            # File-size check
            if rec.max_file_size_mb > 0:
                size_bytes = rec._get_file_size_bytes()
                max_bytes = rec.max_file_size_mb * 1024 * 1024
                if size_bytes > max_bytes:
                    raise ValidationError(
                        "File size (%.2f MB) exceeds the maximum of %.1f MB for '%s'."
                        % (size_bytes / 1024 ** 2, rec.max_file_size_mb, rec.document_id.name)
                    )

            # File-type check
            exts = ALLOWED.get(rec.file_type)
            if exts and (not rec.file_name or not rec.file_name.lower().endswith(exts)):
                raise ValidationError(
                    "Invalid file type for '%s'. Allowed: %s"
                    % (rec.document_id.name, ", ".join(e.upper() for e in exts))
                )

    @api.constrains("expiry_date")
    def _check_expiry_date(self):
        today = fields.Date.today()
        for rec in self:
            if rec.expiry_date and rec.expiry_date < today:
                raise ValidationError(
                    "Expiry date for '%s' cannot be in the past." % rec.document_id.name
                )

    def unlink(self):
        """
        Guard deletion via the mixin helper; each model can override
        `_document_record_deletable_states` to customise allowed states.
        """

        for rec in self:
            related = self.env[rec.res_model].browse(rec.res_id)
            allowed = getattr(related, "_document_record_deletable_states",
                              ["draft", "rejected", "returned"])
            state = getattr(related, "state", None)
            if state and state not in allowed:
                raise UserError(
                    "You cannot delete documents while the record is in '%s' state." % state
                )
        return super().unlink()

    # @api.model_create_multi
    # def create(self, vals_list):
    #     for vals in vals_list:
    #         if vals.get('budget_planning_id') and not vals.get('res_model'):
    #             vals['res_model'] = 'budget.planning'
    #             vals['res_id'] = vals['budget_planning_id']
    #     return super().create(vals_list)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            res_model = vals.get('res_model') or self.env.context.get('default_res_model') or self.env.context.get(
                'model_name')
            res_id = vals.get('res_id') or self.env.context.get('default_res_id')

            vals['res_model'] = res_model
            vals['res_id'] = res_id or False
        return super().create(vals_list)

    @api.onchange("expiry_date")
    def _onchange_expiry_date(self):
        if self.expiry_date and not self.file:
            return {
                'warning': {
                    'title': 'Missing File',
                    'message': 'Please attach a file before setting an expiry date.',
                }
            }

    @api.constrains('file')
    def _check_document_file(self):
        for record in self:
            if record.expiry_date and not record.file:
                raise ValidationError(
                    "Document '%s' has an expiry date but no file attached." % record.document_id.name
                )
    @api.onchange("expiry_date")
    def _onchange_expiry_date(self):
        for doc in self:
            if not doc.expiry_date:
                continue

            if doc.file and doc.expiry_track and doc.expires_in:
                today = date.today()
                days_diff = (doc.expiry_date - today).days

                if days_diff < doc.validity_days:
                    raise ValidationError(
                        f"Document '{doc.document_id.name}' is going to expire "
                        f"in {days_diff} days.\n"
                        f"Expiry Date: {doc.expiry_date}, "
                        f"Allowed Expiry Days: {doc.validity_days}."
                    )
    # @api.constrains('res_model', 'res_id')
    # def _check_reference(self):
    #     for rec in self:
    #         if not rec.res_model or not rec.res_id:
    #             raise ValidationError("Document must be linked to a record.")


class AuthDocumentMixin(models.AbstractModel):
    """
    Add to any model to get automatic document management.
    It will be work like plug and play.

    Usage example. Refer this to implement in future models
    -----
    1). _inherit = ["auth.document.mixin", ...]

    2). Then add document_record_ids in the XML view.

    3). Call the methods given below in request_validation() method of
        respective models.

        methods:
        1. self.validate_documents()
        2. self.action_check_required_documents()
        3. self.check_doc_expiry()

    That's it.

    """

    _name = "auth.document.mixin"
    _description = "Auth Document Mixin"

    # States in which document deletion is allowed (override per model)
    _document_record_deletable_states = ["draft", "rejected", "returned"]

    document_record_ids = fields.One2many(
        "auth.document.record",
        "res_id",
        string="Documents",
        domain=lambda self: [("res_model", "=", self._name)],
    )

    # document_record_ids = fields.One2many(
    #     "auth.document.record",
    #     compute="_compute_document_records",
    #     string="Documents"
    # )
    #
    # def _compute_document_records(self):
    #     for rec in self:
    #         rec.document_record_ids = self.env['auth.document.record'].search([
    #             ('res_model', '=', self._name),
    #             ('res_id', '=', rec.id)
    #         ])

    document_count = fields.Integer(
        string="Documents", compute="_compute_document_count",
    )

    @api.depends("document_record_ids")
    def _compute_document_count(self):
        for rec in self:
            rec.document_count = len(rec.document_record_ids)

    # ── Helpers ──────────────────────────────────────────────────────────

    def _get_required_documents(self):
        return self.env["auth.document"].search([
            ("model_ids.model", "=", self._name),
            ("required", "=", True),
            ("is_active", "=", True),
        ])

    def action_check_required_documents(self):
        """
        Raise UserError if any required documents are missing or have no file.
        Call this from your workflow button (e.g., before confirming a record).
        """
        for rec in self:
            invalid_docs = rec.document_record_ids.filtered(
                lambda d: not d.required and not d.file and d.expiry_date
            )

            if invalid_docs:
                doc_names = ", ".join(invalid_docs.mapped("document_id.name"))
                raise UserError(
                    f"The expiry date is set without a file for the following documents: {doc_names}"
                )
            required = rec._get_required_documents()
            required = required.filtered(lambda t: rec._document_matches_domain(t))
            uploaded = rec.document_record_ids.filtered(
                lambda d: d.document_id in required and d.file
            ).mapped("document_id")
            missing = required - uploaded
            if missing:
                raise UserError(
                    "The following required documents are missing:\n- %s"
                    % "\n- ".join(missing.mapped("name"))
                )

    def check_doc_expiry(self):

        today = date.today()
        for doc in self.document_record_ids:
            if doc.file and not doc.expiry_date:
                raise ValidationError(
                    f"The expiry date is required for the selected document: '{doc.document_id.name}'.")
            if doc.file and doc.expiry_track and doc.expiry_date and doc.expires_in:
                days_diff = (doc.expiry_date - today).days
                if days_diff < doc.validity_days:
                    raise ValidationError(
                        f"Document '{doc.document_id.name}' is going to expired in {days_diff} days.\n"
                        f"Expiry Date: {doc.expiry_date}, Allowed Expiry Days: {doc.validity_days}. "
                    )

    def validate_documents(self):
        """
        Call this from any workflow (submit, approve, etc.)
        """
        for rec in self:
            docs = self.env["auth.document.record"].search([
                ("res_model", "=", rec._name),
                ("res_id", "=", rec.id),
            ])

            docs._validate_file()

    def _document_matches_domain(self, template):
        """
        Returns True if this record satisfies the per-line domain
        defined on auth.document.line for this model.
        """
        self.ensure_one()
        line = template.model_line_ids.filtered(
            lambda l: l.model_name == self._name
        )
        if not line:
            return True  # no line = no restriction

        try:
            domain = safe_eval(line[0].definition_domain or '[]')
        except Exception:
            domain = []

        if not domain:
            return True  # empty [] = apply to all

        matched = self.env[self._name].sudo().search(
            [('id', '=', self.id)] + domain
        )
        return bool(matched)

    def action_populate_document_slots(self):
        for rec in self:
            templates = self.env["auth.document"].search([
                ("model_ids.model", "=", self._name),
                ("is_active", "=", True),
            ])
            existing_ids = rec.document_record_ids.mapped("document_id").ids

            vals = []
            for template in templates:
                if template.id in existing_ids:
                    continue
                if not rec._document_matches_domain(template):  # ← domain check
                    continue
                vals.append({
                    "res_model": self._name,
                    "res_id": rec.id,
                    "document_id": template.id,
                })
            if vals:
                self.env["auth.document.record"].create(vals)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)

        # Populate document slots after record is created
        records.action_populate_document_slots()

        return records

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        templates = self.env["auth.document"].search([
            ("model_ids.model", "=", self._name),
            ("is_active", "=", True),
        ])
        lines = []
        for template in templates:
            line = template.model_line_ids.filtered(
                lambda l: l.model_name == self._name
            )
            domain = []
            if line:
                try:
                    domain = safe_eval(line[0].definition_domain or '[]')
                except Exception:
                    domain = []

            matched = self.search_count(
                domain + [('id', '=', self.env.context.get('id', 0))]
            ) if domain else True

            if matched:
                lines.append((0, 0, {
                    "document_id": template.id,
                    "res_model": self._name,
                }))

        res["document_record_ids"] = lines
        return res

    def unlink(self):
        AuthDocumentRecord = self.env["auth.document.record"]

        for rec in self:
            # Delete related document records
            docs = AuthDocumentRecord.search([
                ("res_model", "=", rec._name),
                ("res_id", "=", rec.id),
            ])
            docs.unlink()

        return super().unlink()

    def _load_default_documents(self):
        AuthDocumentRecord = self.env["auth.document.record"]
        for rec in self.filtered("id"):
            templates = self.env["auth.document"].search([
                ("model_ids.model", "=", rec._name),
                ("is_active", "=", True),
            ])
            existing_docs = AuthDocumentRecord.search([
                ("res_model", "=", rec._name),
                ("res_id", "=", rec.id),
            ]).mapped("document_id").ids

            vals = []
            for template in templates:
                if template.id in existing_docs:
                    continue
                if not rec._document_matches_domain(template):  # ← domain check
                    continue
                vals.append({
                    "res_model": rec._name,
                    "res_id": rec.id,
                    "document_id": template.id,
                })
            if vals:
                AuthDocumentRecord.create(vals)

    def read(self, fields=None, load='_classic_read'):
        self._load_default_documents()
        return super().read(fields=fields, load=load)

    # def write(self, vals):
    #     result = super().write(vals)
    #     self._load_default_documents()
    #     return result

    # def _load_default_documents(self):
    # """
    # Automatically create document slots based on auth.document templates
    # when a new record is created.
    # """
    # AuthDocument = self.env["auth.document"]
    # AuthDocumentRecord = self.env["auth.document.record"]
    #
    # for rec in self:
    #     # Get all active templates for this model
    #     templates = AuthDocument.search([
    #         ("model_ids.model", "=", rec._name),
    #         ("is_active", "=", True),
    #     ])
    #
    #     if not templates:
    #         continue
    #
    #     # Existing documents
    #     existing_docs = rec.document_record_ids.mapped("document_id").ids
    #
    #     # Filter missing ones
    #     new_templates = templates.filtered(lambda t: t.id not in existing_docs)
    #
    #     # Create document slots
    #     vals = [
    #         {
    #             "res_model": rec._name,
    #             "res_id": rec.id,
    #             "document_id": template.id,
    #         }
    #         for template in new_templates
    #     ]
    #
    #
    #     if vals:
    #         AuthDocumentRecord.create(vals)

    # def action_open_documents(self):
    #     """Smart button action to open the document list for this record."""
    #     return {
    #         "type": "ir.actions.act_window",
    #         "name": "Documents",
    #         "res_model": "auth.document.record",
    #         "view_mode": "list,form",
    #         "domain": [("res_model", "=", self._name), ("res_id", "=", self.id)],
    #         "context": {
    #             "default_res_model": self._name,
    #             "default_res_id": self.id,
    #         },
    #     }
