import base64
from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz
from lxml import etree

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import escape_psql

# Mandatory report formats: DD/MM/YYYY, and DD/MM/YYYY HH:MM (24-hour) for
# values that carry a time.
DATE_FORMAT = '%d/%m/%Y'
DATETIME_FORMAT = '%d/%m/%Y %H:%M'

XLSX_MIMETYPE = (
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
)

# Approval history is kept in the common `history.move` model
# (tbip_tier_validation_history) when it is installed. Every business model
# that writes to it adds its own Many2one there. The known links and the
# document types are declared by the bridge modules through the hooks of the
# wizard (_get_known_history_document_fields, _get_document_type_selection,
# _get_model_document_types, _get_reference_labels,
# _get_document_specific_values...).

# Segment filters, in the order shown on the wizard. The labels are the
# defaults of tbip_base (hooks._create_default_analytic_plans); the form shows
# the name of the analytic plan configured on each segment.
SEGMENT_FILTERS = [
    ('segment1', 'Organization'),
    ('segment5', 'Source of Fund'),
    ('segment4', 'Geo-Location'),
    ('segment6', 'Project'),
    ('segment3', 'Program'),
    ('segment2', 'CounterParty'),
]

# Descriptions written on history.move by the request / restart hooks of
# the tier validated models.
REQUEST_DESCRIPTION = 'Requested for Approval'
RESTART_DESCRIPTION = 'Approval Restarted'

DATE_BASIS_SELECTION = [
    ('approval', 'Approval Date'),
    ('committed', 'Committed Date'),
    ('verification', 'Verification Date'),
]

# Row-level approval statuses that are not stored on history.move.status.
REQUESTED = 'requested'
RESTARTED = 'restarted'
EVENT = 'event'
# tier.review statuses of a tier not decided yet (outstanding). 'hold'
# (tier.review) is shown as the same On Hold as 'on_hold' (history.move).
OUTSTANDING_REVIEW_STATUSES = ('waiting', 'pending', 'hold')

EXTRA_APPROVAL_STATUSES = [
    ('waiting', 'Waiting'),
    ('pending', 'Pending Approval'),
    (REQUESTED, 'Submitted for Approval'),
    (RESTARTED, 'Approval Restarted'),
]


class ApprovalHistoryReportWizard(models.TransientModel):
    _name = 'tier.approval.history.wizard'
    _description = 'Approval History Report Wizard'

    # ------------------------------------------------------------------
    # Filters
    # ------------------------------------------------------------------

    date_from = fields.Date(
        string='Start Date',
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1),
    )

    date_to = fields.Date(
        string='End Date',
        required=True,
        default=fields.Date.context_today,
    )

    date_basis = fields.Selection(
        DATE_BASIS_SELECTION,
        string='Filter Date On',
        default='approval',
        required=True,
        help="Approval Date: date/time the approval action was recorded.\n"
        "Committed Date: date/time the document was submitted for approval "
        "(start of the approval cycle, when budget and cash plan are "
        "committed).\n"
        "Verification Date: date/time the final approval completed the "
        "document's approval cycle.",
    )

    company_ids = fields.Many2many(
        'res.company',
        'tier_approval_history_wiz_company_rel',
        'wizard_id',
        'company_id',
        string='Companies',
        default=lambda self: self.env.company,
        domain="[('id', 'in', allowed_company_ids)]",
    )

    document_type = fields.Selection(
        selection='_get_document_type_selection',
        string='Document Type',
    )

    res_model_id = fields.Many2one(
        'ir.model',
        string='Referenced Model',
        domain=lambda self: [('model', 'in', self._get_supported_models())],
        ondelete='cascade',
    )

    definition_id = fields.Many2one(
        'tier.definition',
        string='Tier Definition',
        domain=lambda self: [('model', 'in', self._get_supported_models())],
        context={'active_test': False},
    )

    approval_status = fields.Selection(
        selection='_get_approval_status_selection',
        string='Approval Status',
    )

    user_id = fields.Many2one(
        'res.users',
        string='Approved By / User',
        context={'active_test': False},
    )

    requested_by_id = fields.Many2one(
        'res.users',
        string='Requested By',
        context={'active_test': False},
    )

    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Organization',
    )

    segment5 = fields.Many2one(
        'account.analytic.account',
        string='Source of Fund',
    )

    segment4 = fields.Many2one(
        'account.analytic.account',
        string='Geo-Location',
    )

    segment6 = fields.Many2one(
        'account.analytic.account',
        string='Project',
    )

    segment3 = fields.Many2one(
        'account.analytic.account',
        string='Program',
    )

    segment2 = fields.Many2one(
        'account.analytic.account',
        string='CounterParty',
    )

    document_reference = fields.Char(
        string='Document Number / Reference',
    )

    include_outstanding = fields.Boolean(
        string='Include Outstanding Approvals',
        default=True,
        help="Add the tiers still waiting, pending or on hold. They are "
        "dated by the date the document was submitted for approval.",
    )

    include_workflow_events = fields.Boolean(
        string='Include Submission / Restart Entries',
        default=True,
        help="Show the 'Requested for Approval' and 'Approval Restarted' "
        "entries of the approval history.",
    )

    # ------------------------------------------------------------------
    # Wizard state / output
    # ------------------------------------------------------------------

    state = fields.Selection(
        [('filters', 'Filters'), ('preview', 'Preview')],
        string='Wizard State',
        default='filters',
        required=True,
    )

    preview_html = fields.Html(
        string='Report Preview',
        sanitize=False,
    )

    excel_filename = fields.Char(
        string='Excel File Name',
    )

    # ------------------------------------------------------------------
    # Views
    # ------------------------------------------------------------------

    @api.model
    def get_views(self, views, options=None):
        """Label and scope the segment filters by their analytic plan (same
        rule as the other accounting report wizards): the plan name is the
        label, the user's allowed segment values (child_of) or the plan's
        accounts are selectable, and a segment without a plan is hidden."""
        res = super().get_views(views, options)
        view_meta = res['views'].get('form')

        if not view_meta or not view_meta.get('arch'):
            return res

        arch_str = view_meta['arch']

        try:
            arch = etree.fromstring(
                arch_str if isinstance(arch_str, bytes)
                else arch_str.encode('utf-8')
            )
        except Exception:
            return res

        user = self.env.user
        AnalyticAccount = self.env['account.analytic.account']
        plans = {
            plan.segments: plan
            for plan in self.env['account.analytic.plan'].search([
                ('segments', 'in', [f for f, _label in SEGMENT_FILTERS]),
            ])
        }

        for field_name, _label in SEGMENT_FILTERS:
            plan = plans.get(field_name)

            for node in arch.xpath("//field[@name='%s']" % field_name):
                if not plan:
                    node.set('invisible', '1')
                    continue

                allowed_ids = getattr(
                    user, 'allowed_%s_ids' % field_name, AnalyticAccount
                ).ids

                if allowed_ids:
                    domain = (
                        "[('id','child_of',%s),('block_entries','=',False)]"
                        % allowed_ids
                    )
                else:
                    domain = (
                        "[('plan_id','=',%s),('block_entries','=',False)]"
                        % plan.id
                    )

                node.set('string', plan.name)
                node.set('domain', domain)

        view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res

    # ------------------------------------------------------------------
    # Selection helpers (labels always come from the existing fields)
    # ------------------------------------------------------------------

    def _get_selection_from(self, model_name, field_name):
        if model_name not in self.env:
            return []

        field = self.env[model_name].sudo()._fields.get(field_name)

        if not field or field.type != 'selection':
            return []

        return [
            (key, label)
            for key, label in field._description_selection(self.env)
            if key
        ]

    # ------------------------------------------------------------------
    # Extension hooks (overridden by the bridge modules)
    # ------------------------------------------------------------------

    @api.model
    def _get_known_history_document_fields(self):
        """[(history.move field, document model)] known links. Only the
        fields / models present in the registry are used, so optional
        modules are picked up when installed."""
        return []

    @api.model
    def _get_document_type_selection(self):
        """[(key, label)] of the Document Type filter."""
        return []

    @api.model
    def _get_model_document_types(self):
        """{model: document type key} of models with a single type."""
        return {}

    @api.model
    def _get_document_type_models(self, document_type):
        """Document models that may hold documents of `document_type`."""
        return {
            model for model, doc_type in self._get_model_document_types().items()
            if doc_type == document_type
        }

    @api.model
    def _get_reference_labels(self):
        """{reference key: (sequence, label)} of the cross references shown
        on each document (e.g. payment_order: Payment Order Ref.)."""
        return {}

    def _get_reference_columns(self):
        """[(reference key, label)] ordered by sequence."""
        labels = self._get_reference_labels()
        return [
            (key, labels[key][1])
            for key in sorted(labels, key=lambda k: (labels[k][0], k))
        ]

    def _get_document_domain(self, model_name, Model):
        """Extra domain of the documents of `model_name` for the current
        filters (e.g. move_type for the account.move document types)."""
        return []

    def _get_document_specific_values(self, record, info):
        """Update `info` with the model specific values of `record`.

        The bridge modules handle their own models and call super() for the
        others. Any other tier validated model (partners, users, plans,
        budgets...) uses the usual field names when they exist.
        """
        info.update(self._get_generic_document_values(record))

    # ------------------------------------------------------------------
    # History links
    # ------------------------------------------------------------------

    @api.model
    def _get_history_document_fields(self):
        """[(history.move field, document model)] available in this DB.

        Every tier validated model keeps its approval history in
        history.move through its own Many2one. The link is found, in order:
        1. the model's own `_get_history_relation_field()` (hook of
           tbip_tier_validation_history, overridden per model, e.g.
           payment.order -> payment_order_id),
        2. the known links of the bridge modules
           (_get_known_history_document_fields),
        3. any other Many2one on history.move towards the model.
        Only a model with none of these falls back to tier.review.
        """
        if 'history.move' not in self.env:
            return []

        History = self.env['history.move']
        tier_models = self._get_tier_models()
        res = []
        seen_models = set()

        def add(field_name, model_name):
            field = History._fields.get(field_name) if field_name else None

            if (
                field
                and field.type == 'many2one'
                and field.comodel_name == model_name
                and model_name not in seen_models
            ):
                res.append((field_name, model_name))
                seen_models.add(model_name)

        for model_name in tier_models:
            Model = self.env[model_name]

            if hasattr(Model, '_get_history_relation_field'):
                try:
                    add(Model._get_history_relation_field(model_name),
                        model_name)
                except Exception:
                    # A hook that cannot answer for this model: use the
                    # other ways below.
                    pass

        for field_name, model_name in self._get_known_history_document_fields():
            if model_name in self.env:
                add(field_name, model_name)

        tier_model_set = set(tier_models)

        for field_name, field in History._fields.items():
            if (
                field.type == 'many2one'
                and field.comodel_name in tier_model_set
                and field.comodel_name not in seen_models
            ):
                res.append((field_name, field.comodel_name))
                seen_models.add(field.comodel_name)

        return res

    @api.model
    def _get_tier_models(self):
        """Every model using tier validation in this database: models
        inheriting tier.validation, plus models with a tier definition
        (archived included) or a tier review."""
        model_names = set(
            self.env['tier.validation']._inherit_children
            if 'tier.validation' in self.env else ()
        )

        Definition = self.env['tier.definition'].sudo().with_context(
            active_test=False
        )
        for (model_name,) in Definition._read_group(
            [('model', '!=', False)], ['model'],
        ):
            model_names.add(model_name)

        for (model_name,) in self.env['tier.review'].sudo()._read_group(
            [('model', '!=', False)], ['model'],
        ):
            model_names.add(model_name)

        return sorted(
            model_name for model_name in model_names
            if model_name in self.env
            and not self.env[model_name]._transient
            and not self.env[model_name]._abstract
        )

    @api.model
    def _get_supported_models(self):
        """History linked models first, then every other tier validated
        model (reported from its tier reviews)."""
        models_in_scope = [
            model for _field, model in self._get_history_document_fields()
        ]
        models_in_scope += [
            model for model in self._get_tier_models()
            if model not in models_in_scope
        ]
        return models_in_scope

    def _get_approval_status_sources(self):
        """Every (key, label) of the approval statuses: history.move,
        tier.review and the row-level ones, duplicates included."""
        return (
            list(self._get_selection_from('history.move', 'status'))
            + list(self._get_selection_from('tier.review', 'status'))
            + [(key, _(label)) for key, label in EXTRA_APPROVAL_STATUSES]
        )

    def _get_approval_status_aliases(self):
        """{key: key shown in the filter}. A status found under several
        keys with the same label (e.g. On Hold in history.move and
        tier.review) is offered once in the filter."""
        aliases = {}
        by_label = {}

        for key, label in self._get_approval_status_sources():
            if key in aliases:
                continue

            norm = (label or key).strip().lower()
            aliases[key] = by_label.setdefault(norm, key)

        return aliases

    def _get_approval_status_selection(self):
        aliases = self._get_approval_status_aliases()
        selection = []
        seen = set()

        for key, label in self._get_approval_status_sources():
            if aliases.get(key) == key and key not in seen:
                seen.add(key)
                selection.append((key, label))

        return selection

    def _selection_label(self, record, field_name):
        field = record._fields.get(field_name)
        value = record[field_name] if field else False

        if not field or not value:
            return ''

        if field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value, value)

        return str(value)

    # ------------------------------------------------------------------
    # Date helpers
    # ------------------------------------------------------------------

    def _get_tz(self):
        return pytz.timezone(
            self.env.context.get('tz') or self.env.user.tz or 'UTC'
        )

    def _to_utc(self, day):
        """User-local midnight of `day` as a naive UTC datetime."""
        local = self._get_tz().localize(datetime.combine(day, time.min))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def _to_local(self, value):
        if not value:
            return False

        return pytz.utc.localize(value).astimezone(self._get_tz()).replace(
            tzinfo=None
        )

    def _period_bounds(self):
        """[start, end) of the selected period in naive UTC."""
        return (
            self._to_utc(self.date_from),
            self._to_utc(self.date_to + timedelta(days=1)),
        )

    @api.model
    def format_date(self, value):
        """DD/MM/YYYY, or DD/MM/YYYY HH:MM when the source holds a time
        (datetime fields), so one date column carries both."""
        if not value:
            return ''

        if isinstance(value, datetime):
            return value.strftime(DATETIME_FORMAT)

        return value.strftime(DATE_FORMAT)

    @api.model
    def format_datetime(self, value):
        return value.strftime(DATETIME_FORMAT) if value else ''

    # ------------------------------------------------------------------
    # Scope
    # ------------------------------------------------------------------

    def _get_target_models(self):
        """Document models in scope after the model / type filters."""
        models_in_scope = self._get_supported_models()

        if self.res_model_id:
            models_in_scope = [
                m for m in models_in_scope if m == self.res_model_id.model
            ]

        if self.document_type:
            wanted = self._get_document_type_models(self.document_type)
            models_in_scope = [m for m in models_in_scope if m in wanted]

        if self.definition_id:
            models_in_scope = [
                m for m in models_in_scope if m == self.definition_id.model
            ]

        return models_in_scope

    def _history_field_for(self, model_name):
        for field_name, model in self._get_history_document_fields():
            if model == model_name:
                return field_name

        return False

    def _get_candidate_documents(self, target_models):
        """Documents that may have a row dated inside the period.

        Only the date that drives the filter is used here; the exact row
        dates are computed from the full history afterwards.
        """
        History = (
            self.env['history.move'].sudo()
            if 'history.move' in self.env else None
        )
        Review = self.env['tier.review'].sudo()
        start, end = self._period_bounds()
        candidates = defaultdict(set)

        for model_name in target_models:
            field_name = self._history_field_for(model_name)

            if not field_name:
                candidates[model_name].update(
                    self._get_review_candidates(model_name, start, end)
                )
                continue

            domain = [
                (field_name, '!=', False),
                ('validation_date', '>=', start),
                ('validation_date', '<', end),
            ]

            if self.date_basis == 'committed':
                # A cycle starts with the submission entry.
                domain.append(('status', '=', False))
                domain += self._request_description_domain()
            elif self.date_basis == 'verification':
                domain.append(('status', '=', 'approved'))

            for history in History.search(domain):
                candidates[model_name].add(history[field_name].id)

            if self.include_outstanding and self.date_basis == 'approval':
                reviews = Review.search([
                    ('model', '=', model_name),
                    ('status', 'in', OUTSTANDING_REVIEW_STATUSES),
                    ('create_date', '>=', start),
                    ('create_date', '<', end),
                ])
                candidates[model_name].update(reviews.mapped('res_id'))

        return candidates

    def _get_review_candidates(self, model_name, start, end):
        """Candidates of a model without a history.move link, read from its
        tier reviews (reviews are removed when validation is restarted, so
        only the current approval cycle is available for these models)."""
        Review = self.env['tier.review'].sudo()
        base = [('model', '=', model_name)]

        if self.date_basis == 'committed':
            domain = base + [
                ('create_date', '>=', start),
                ('create_date', '<', end),
            ]
        elif self.date_basis == 'verification':
            domain = base + [
                ('status', '=', 'approved'),
                ('reviewed_date', '>=', start),
                ('reviewed_date', '<', end),
            ]
        else:
            domain = base + [
                ('status', 'in', ('approved', 'rejected')),
                ('reviewed_date', '>=', start),
                ('reviewed_date', '<', end),
            ]
            if self.include_outstanding:
                domain = base + [
                    '|',
                    '&', '&',
                    ('status', 'in', ('approved', 'rejected')),
                    ('reviewed_date', '>=', start),
                    ('reviewed_date', '<', end),
                    '&', '&',
                    ('status', 'in', OUTSTANDING_REVIEW_STATUSES),
                    ('create_date', '>=', start),
                    ('create_date', '<', end),
                ]

        return set(Review.search(domain).mapped('res_id'))

    def _filter_readable(self, model_name, ids):
        """Apply the user's access rules and the document-level filters."""
        if not ids:
            return self.env[model_name]

        Model = self.env[model_name]
        domain = [('id', 'in', list(ids))]

        if 'company_id' in Model._fields and self.company_ids:
            domain += [
                '|',
                ('company_id', '=', False),
                ('company_id', 'in', self.company_ids.ids),
            ]

        for field_name, _label in SEGMENT_FILTERS:
            value = self[field_name]

            if not value:
                continue

            if field_name not in Model._fields:
                return Model

            # child_of: a parent segment (e.g. a Ministry) includes its units.
            domain.append((field_name, 'child_of', value.id))

        if self.document_reference:
            domain += self._get_document_reference_domain(Model)

        domain += self._get_document_domain(model_name, Model)

        # No sudo: record rules and multi-company rules apply.
        return Model.with_context(active_test=False).search(domain)

    def _get_document_reference_domain(self, Model):
        """Document Number filter: the document's own number (`name`), whole
        value, case insensitive. Related numbers (ref, payment_reference)
        and partial matches (BILL/0001 -> BILL/00010) are not included.
        Models without a stored `name` are matched on their display name.
        """
        value = escape_psql(self.document_reference.strip())
        name_field = Model._fields.get('name')

        if name_field and name_field.store:
            return [('name', '=ilike', value)]

        return [('display_name', '=ilike', value)]

    # ------------------------------------------------------------------
    # Document information
    # ------------------------------------------------------------------

    @api.model
    def _doc_name(self, record):
        """Document number; draft documents without one ('/') fall back to
        their display name."""
        if not record:
            return ''

        name = record['name'] if 'name' in record._fields else False

        if name and name != '/':
            return name

        return record.display_name or ''

    @api.model
    def _add_reference(self, info, key, record):
        """Add `record` to the `key` references of a document `info`
        (only for reference keys declared in _get_reference_labels)."""
        refs = info.get('%s_ref' % key)

        if record and isinstance(refs, set):
            refs.add(self._doc_name(record))

    def _get_related_references(self, documents_by_model):
        """Cross references fetched in batch for every document in the
        report: {(model, res_id): {reference key: {document names}}}.
        The bridge modules add their references (see _get_reference_labels).
        """
        return defaultdict(lambda: defaultdict(set))

    def _get_model_labels(self, model_names):
        return {
            model.model: model.name
            for model in self.env['ir.model'].sudo().search([
                ('model', 'in', list(model_names)),
            ])
        }

    def _first_value(self, record, field_names, field_types):
        for field_name in field_names:
            field = record._fields.get(field_name)

            if field and field.type in field_types and record[field_name]:
                return record[field_name]

        return False

    def _get_generic_document_values(self, record):
        values = {}
        reference = self._first_value(
            record, ('ref', 'reference', 'code'), ('char',),
        )
        document_date = self._first_value(
            record,
            ('date', 'invoice_date', 'date_order', 'request_date', 'date_from'),
            ('date', 'datetime'),
        )
        amount = self._first_value(
            record,
            ('amount_total', 'total_amount', 'amount', 'amount_untaxed'),
            ('monetary', 'float'),
        )
        journal = self._first_value(
            record, ('journal_id', 'treasury_bank_id'), ('many2one',),
        )

        if reference:
            values['reference'] = reference

        if document_date:
            # Datetime sources keep their time (shown as DD/MM/YYYY HH:MM).
            values['document_date'] = (
                self._to_local(document_date)
                if isinstance(document_date, datetime) else document_date
            )

        if amount:
            values['amount'] = amount

        if journal:
            values['journal'] = journal.display_name

        return values

    def _get_document_info(self, record, model_label, refs):
        """Document-level values shown on every approval line."""
        doc_type_labels = dict(self._get_document_type_selection())
        reference_columns = self._get_reference_columns()
        related = refs[(record._name, record.id)]
        info = {
            'record': record,
            'model': record._name,
            'model_label': model_label,
            'res_id': record.id,
            'name': record.display_name,
            'reference': '',
            'document_date': False,
            'document_type': self._get_model_document_types().get(
                record._name, ''
            ),
            'partner': '',
            'journal': '',
            'organization': '',
            'company': '',
            'currency': False,
            'amount': 0.0,
            'state': self._selection_label(record, 'state'),
            'payment_state': '',
            'sub_status': '',
            'validation_status_label': self._selection_label(
                record, 'validation_status'
            ),
            'validation_status': record['validation_status']
            if 'validation_status' in record._fields else False,
        }
        # One '<key>_ref' set per reference key, e.g. payment_order_ref.
        for key, _label in reference_columns:
            info['%s_ref' % key] = set(related.get(key, ()))

        if 'company_id' in record._fields and record.company_id:
            info['company'] = record.company_id.name
            info['currency'] = record.company_id.currency_id

        if 'currency_id' in record._fields and record.currency_id:
            info['currency'] = record.currency_id

        if 'sub_status_id' in record._fields and record.sub_status_id:
            info['sub_status'] = record.sub_status_id.display_name

        if 'segment1' in record._fields and record.segment1:
            # Name only, without the [code] prefix of display_name.
            info['organization'] = record.segment1.name or ''

        if 'partner_id' in record._fields and record.partner_id:
            info['partner'] = record.partner_id.display_name

        self._get_document_specific_values(record, info)

        info['document_type_label'] = doc_type_labels.get(
            info['document_type'], model_label
        )

        for key, _label in reference_columns:
            info['%s_ref' % key] = ', '.join(
                sorted(v for v in info['%s_ref' % key] if v)
            )

        info['statuses'] = self._get_document_statuses(record, info)
        info['references'] = [
            (label, info['%s_ref' % key])
            for key, label in reference_columns
            if info['%s_ref' % key]
        ]
        # Business details shown under the document title (HTML, PDF and
        # Excel): no technical model name or record ID, each status on its
        # own with its own label.
        details = [
            (_('Referenced Model'), info['model_label']),
            (_('Document Date'), self.format_date(info['document_date'])),
            (_('Vendor / Partner'), info['partner']),
            (_('Journal'), info['journal']),
            (_('Organization'), info['organization']),
            (_('Company'), info['company']),
        ] + info['statuses'] + info['references']
        info['details'] = [(label, value) for label, value in details if value]

        return info

    def _get_document_statuses(self, record, info):
        """[(label, value)] of the status fields the document's model has,
        each with the field's own label: Status, Payment Status (invoices
        only), Sub Status, Validation Status."""
        statuses = []

        for field_name, value in (
            ('state', info['state']),
            ('payment_state', info['payment_state']),
            ('sub_status_id', info['sub_status']),
            ('validation_status', info['validation_status_label']),
        ):
            field = record._fields.get(field_name)

            if field and value:
                statuses.append((field._description_string(self.env), value))

        return statuses

    # ------------------------------------------------------------------
    # Tier definition resolution
    # ------------------------------------------------------------------

    def _resolve_definitions(self, histories, document_field):
        """history.move keeps the tier definition name only. Map every
        approve/reject entry back to its tier definition: first through the
        tier.review it was recorded from, then by name on the same model."""
        Review = self.env['tier.review'].sudo()
        Definition = self.env['tier.definition'].sudo().with_context(
            active_test=False
        )
        result = {}
        decided = histories.filtered(lambda h: h.status and h.description)

        if not decided:
            return result

        model_name = histories[:1][document_field]._name
        reviews = Review.search([
            ('model', '=', model_name),
            ('res_id', 'in', decided.mapped(document_field).ids),
            ('definition_id', '!=', False),
        ])
        reviews_by_key = defaultdict(list)

        for review in reviews:
            reviews_by_key[(review.res_id, review.definition_id.name)].append(
                review
            )

        definitions_by_name = defaultdict(lambda: Definition)

        for definition in Definition.search([('model', '=', model_name)]):
            definitions_by_name[definition.name] |= definition

        for history in decided:
            candidates = reviews_by_key.get(
                (history[document_field].id, history.description), []
            )
            done_by_id = self._user_id(history.done_by)
            candidates = [
                r for r in candidates
                if not done_by_id or r.done_by.id == done_by_id
            ] or candidates

            if candidates:
                # Closest validation timestamp wins.
                review = min(
                    candidates,
                    key=lambda r: abs(
                        (r.reviewed_date or r.create_date)
                        - (history.validation_date or r.create_date)
                    ),
                )
                result[history.id] = review.definition_id
                continue

            definition = definitions_by_name.get(history.description)

            if definition and len(definition) == 1:
                result[history.id] = definition

        return result

    # ------------------------------------------------------------------
    # Rows
    # ------------------------------------------------------------------

    def _request_descriptions(self):
        return list({REQUEST_DESCRIPTION, _('Requested for Approval')})

    def _restart_descriptions(self):
        return list({RESTART_DESCRIPTION, _('Approval Restarted')})

    def _request_description_domain(self):
        """Submission entries of any model: the standard (and translated)
        text, or any wording with 'request' / 'submit'."""
        return [
            '|', '|',
            ('description', 'in', self._request_descriptions()),
            ('description', 'ilike', 'request'),
            ('description', 'ilike', 'submit'),
        ]

    def _is_request_description(self, description):
        lowered = description.lower()
        return (
            description in self._request_descriptions()
            or 'request' in lowered
            or 'submit' in lowered
        )

    def _is_restart_description(self, description):
        return (
            description in self._restart_descriptions()
            or 'restart' in description.lower()
        )

    @api.model
    def _user_name(self, value):
        """history.move user columns as text (Many2one or plain value)."""
        if isinstance(value, models.BaseModel):
            return value.name or ''

        return str(value) if value else ''

    @api.model
    def _user_id(self, value):
        if isinstance(value, models.BaseModel):
            return value.id

        return False

    def _history_approval_status(self, history, status_labels):
        if history.status:
            return history.status, status_labels.get(
                history.status, str(history.status).replace('_', ' ').title()
            )

        description = (history.description or '').strip()

        if self._is_request_description(description):
            return REQUESTED, status_labels[REQUESTED]

        if self._is_restart_description(description):
            return RESTARTED, status_labels[RESTARTED]

        return EVENT, description

    def _build_document_rows(self, info, histories, definitions, reviews,
                             status_labels):
        """All approval lines of one document, oldest first, with the
        committed / verification dates of their approval cycle."""
        rows = []
        cycle = None
        cycles = []

        for history in histories:
            status, status_label = self._history_approval_status(
                history, status_labels
            )

            if status == REQUESTED or cycle is None:
                cycle = {'committed': None, 'rows': [], 'closed': False}
                cycles.append(cycle)

            if status == REQUESTED:
                cycle['committed'] = history.validation_date

            definition = definitions.get(history.id)
            approval_dt = self._to_local(history.validation_date)
            row = {
                'doc': info,
                'source': 'history',
                'line_sequence': history.sequence,
                'action': history.description or '',
                'definition': definition.name if definition
                else (history.description if history.status else ''),
                'definition_id': definition.id if definition else False,
                'level': definition.sequence if definition else False,
                'status': status,
                'status_label': status_label,
                'requested_by': self._user_name(history.requested_by),
                'requested_by_id': self._user_id(history.requested_by),
                'assigned_to': self._user_name(history.todo_by),
                'done_by': self._user_name(history.done_by),
                'done_by_id': self._user_id(history.done_by),
                'approval_dt': approval_dt,
                'comment': history.comment or '',
                'cycle': cycle,
            }
            cycle['rows'].append(row)
            rows.append(row)

            if status == RESTARTED:
                cycle['closed'] = True
                cycle = None

        # Outstanding tiers belong to the current (last open) cycle.
        if reviews:
            if cycle is None:
                cycle = {'committed': None, 'rows': [], 'closed': False}
                cycles.append(cycle)

            for review in reviews:
                row = {
                    'doc': info,
                    'source': 'review',
                    'line_sequence': False,
                    'action': review.definition_id.name or review.name or '',
                    'definition': review.definition_id.name or '',
                    'definition_id': review.definition_id.id,
                    'level': review.sequence,
                    'status': review.status,
                    'status_label': status_labels.get(review.status, ''),
                    'requested_by': review.requested_by.name or '',
                    'requested_by_id': review.requested_by.id,
                    'assigned_to': review.todo_by or '',
                    'done_by': '',
                    'done_by_id': False,
                    'approval_dt': False,
                    'pending_since': self._to_local(
                        review.assigned_datetime or review.create_date
                    ),
                    'comment': review.comment or '',
                    'cycle': cycle,
                }
                if not cycle['committed']:
                    cycle['committed'] = review.create_date
                cycle['rows'].append(row)
                rows.append(row)

        # Verification: the last approval of the current cycle, once the
        # document is fully validated.
        current = cycles[-1] if cycles else None

        for item in cycles:
            item['verification'] = None

        if (
            current
            and not current['closed']
            and info['validation_status'] == 'validated'
        ):
            approvals = [
                r['approval_dt'] for r in current['rows']
                if r['status'] == 'approved' and r['approval_dt']
            ]
            if approvals:
                current['verification'] = max(approvals)

        for row in rows:
            row['committed_dt'] = self._to_local(row['cycle']['committed'])
            row['verification_dt'] = row['cycle']['verification']
            row.pop('cycle')

        return rows

    def _get_review_model_rows(self, model_name, documents, refs, model_label,
                               status_labels):
        """Rows of a tier validated model that has no history.move link."""
        Review = self.env['tier.review'].sudo()
        statuses = ['approved', 'rejected']

        if self.include_outstanding:
            statuses += list(OUTSTANDING_REVIEW_STATUSES)

        reviews_by_doc = defaultdict(lambda: Review)

        for review in Review.search(
            [
                ('model', '=', model_name),
                ('res_id', 'in', documents.ids),
            ],
            order='sequence asc, id asc',
        ):
            reviews_by_doc[review.res_id] |= review

        rows = []

        for document in documents:
            info = self._get_document_info(document.sudo(), model_label, refs)
            document_rows = self._build_review_rows(
                info, reviews_by_doc[document.id], statuses, status_labels,
            )
            rows += [row for row in document_rows if self._row_matches(row)]

        return rows

    def _build_review_rows(self, info, reviews, statuses, status_labels):
        """Approval lines read from tier.review: one current cycle, opened
        by the request (first review created) and verified by the last
        approval once the document is validated."""
        if not reviews:
            return []

        first = min(reviews, key=lambda r: (r.create_date, r.id))
        committed_dt = self._to_local(first.create_date)
        approvals = [
            r.reviewed_date for r in reviews
            if r.status == 'approved' and r.reviewed_date
        ]
        verification_dt = (
            self._to_local(max(approvals))
            if approvals and info['validation_status'] == 'validated'
            else False
        )
        common = {
            'doc': info,
            'committed_dt': committed_dt,
            'verification_dt': verification_dt,
        }
        rows = [dict(
            common,
            source='review',
            line_sequence=False,
            action=_('Requested for Approval'),
            definition='',
            definition_id=False,
            level=False,
            status=REQUESTED,
            status_label=status_labels[REQUESTED],
            requested_by=first.requested_by.name or '',
            requested_by_id=first.requested_by.id,
            assigned_to='',
            done_by=first.requested_by.name or '',
            done_by_id=first.requested_by.id,
            approval_dt=committed_dt,
            comment='',
        )]

        for review in reviews.filtered(lambda r: r.status in statuses):
            decided = review.status in ('approved', 'rejected')
            row = dict(
                common,
                source='review',
                line_sequence=False,
                action=review.definition_id.name or review.name or '',
                definition=review.definition_id.name or '',
                definition_id=review.definition_id.id,
                level=review.sequence,
                status=review.status,
                status_label=status_labels.get(review.status, review.status),
                requested_by=review.requested_by.name or '',
                requested_by_id=review.requested_by.id,
                assigned_to=review.todo_by or '',
                done_by=review.done_by.name or '' if decided else '',
                done_by_id=review.done_by.id if decided else False,
                approval_dt=self._to_local(review.reviewed_date)
                if decided else False,
                comment=review.comment or '',
            )
            if not decided:
                row['pending_since'] = self._to_local(
                    review.assigned_datetime or review.create_date
                )
            rows.append(row)

        return rows

    def _row_in_period(self, row):
        day_from, day_to = self.date_from, self.date_to

        if self.date_basis == 'approval':
            value = row['approval_dt'] or row.get('pending_since')
        elif self.date_basis == 'committed':
            value = row['committed_dt']
        else:
            value = row['verification_dt']

        return bool(value) and day_from <= value.date() <= day_to

    def _row_matches(self, row):
        if not self.include_workflow_events and row['status'] in (
            REQUESTED, RESTARTED, EVENT,
        ):
            return False

        if self.approval_status:
            aliases = dict(
                self.env.context.get('approval_status_aliases') or ()
            )
            if aliases.get(row['status'], row['status']) != self.approval_status:
                return False

        if self.definition_id and row['definition_id'] != self.definition_id.id:
            return False

        if self.user_id and row['done_by_id'] != self.user_id.id:
            return False

        if (
            self.requested_by_id
            and row['requested_by_id'] != self.requested_by_id.id
        ):
            return False

        if self.document_type and row['doc']['document_type'] != self.document_type:
            return False

        return self._row_in_period(row)

    def _get_rows(self):
        self.ensure_one()

        if self.date_from > self.date_to:
            raise ValidationError(
                _('Start Date cannot be later than End Date.')
            )

        # history.move (tbip_tier_validation_history) is optional: without
        # it every model is reported from its tier reviews.
        History = (
            self.env['history.move'].sudo()
            if 'history.move' in self.env else None
        )
        Review = self.env['tier.review'].sudo()
        # Labels of every status key (aliases included) for the rows.
        status_labels = {}
        for key, label in self._get_approval_status_sources():
            status_labels.setdefault(key, label)
        # Status keys sharing a label (e.g. On Hold) match the same filter.
        self = self.with_context(approval_status_aliases=tuple(
            sorted(self._get_approval_status_aliases().items())
        ))
        target_models = self._get_target_models()
        candidates = self._get_candidate_documents(target_models)

        documents_by_model = {
            model_name: self._filter_readable(model_name, candidates[model_name])
            for model_name in target_models
        }
        refs = self._get_related_references(documents_by_model)
        model_labels = self._get_model_labels(target_models)
        rows = []

        for model_name in target_models:
            documents = documents_by_model[model_name]

            if not documents:
                continue

            field_name = self._history_field_for(model_name)

            if not field_name:
                rows += self._get_review_model_rows(
                    model_name, documents, refs,
                    model_labels.get(model_name, model_name), status_labels,
                )
                continue

            histories = History.search(
                [(field_name, 'in', documents.ids)],
                order='validation_date asc, sequence asc, id asc',
            )
            definitions = self._resolve_definitions(histories, field_name)
            histories_by_doc = defaultdict(lambda: History)

            for history in histories:
                histories_by_doc[history[field_name].id] |= history

            reviews_by_doc = defaultdict(lambda: Review)

            if self.include_outstanding:
                for review in Review.search(
                    [
                        ('model', '=', model_name),
                        ('res_id', 'in', documents.ids),
                        ('status', 'in', OUTSTANDING_REVIEW_STATUSES),
                    ],
                    order='sequence asc, id asc',
                ):
                    reviews_by_doc[review.res_id] |= review

            for document in documents:
                # Access was checked by _filter_readable(); related values
                # (journals, payment orders...) are read without restriction.
                info = self._get_document_info(
                    document.sudo(),
                    model_labels.get(model_name, model_name),
                    refs,
                )
                document_rows = self._build_document_rows(
                    info,
                    histories_by_doc[document.id],
                    definitions,
                    reviews_by_doc[document.id],
                    status_labels,
                )
                rows += [row for row in document_rows if self._row_matches(row)]

        rows.sort(key=lambda r: (
            r['doc']['document_type_label'],
            r['doc']['name'] or '',
            r['doc']['res_id'],
            r['approval_dt'] or r.get('pending_since') or datetime.max,
            r['line_sequence'] or 0,
        ))

        return rows

    def _group_rows(self, rows):
        """Rows grouped by document, keeping the sorted order."""
        groups = []
        index = {}

        for row in rows:
            key = (row['doc']['model'], row['doc']['res_id'])

            if key not in index:
                index[key] = len(groups)
                groups.append({'doc': row['doc'], 'lines': []})

            groups[index[key]]['lines'].append(row)

        return groups

    def _get_currency_totals(self, groups):
        """Each document counted once, per currency."""
        totals = {}

        for group in groups:
            currency = group['doc']['currency']

            if not currency:
                continue

            totals.setdefault(currency.id, {
                'currency': currency,
                'amount': 0.0,
                'count': 0,
            })
            totals[currency.id]['amount'] += group['doc']['amount'] or 0.0
            totals[currency.id]['count'] += 1

        return list(totals.values())

    def _get_status_summary(self, rows):
        counts = defaultdict(int)

        for row in rows:
            counts[row['status_label']] += 1

        return sorted(counts.items())

    def _get_filter_summary(self):
        """[(label, value)] of the filters actually applied."""
        summary = [(
            _('Date Basis'),
            dict(DATE_BASIS_SELECTION).get(self.date_basis),
        )]

        if self.company_ids:
            summary.append((_('Company'), ', '.join(self.company_ids.mapped('name'))))

        selection_filters = [
            ('document_type', _('Document Type')),
            ('approval_status', _('Approval Status')),
        ]

        for field_name, label in selection_filters:
            if self[field_name]:
                summary.append((label, self._selection_label(self, field_name)))

        many2one_filters = [
            ('res_model_id', _('Referenced Model')),
            ('definition_id', _('Tier Definition')),
            ('user_id', _('Approved By / User')),
            ('requested_by_id', _('Requested By')),
        ]

        for field_name, label in many2one_filters:
            if self[field_name]:
                summary.append((label, self[field_name].display_name))

        segment_labels = self._get_segment_labels()

        for field_name, _label in SEGMENT_FILTERS:
            if self[field_name]:
                summary.append((
                    segment_labels[field_name],
                    self[field_name].name,
                ))

        if self.document_reference:
            summary.append((_('Document Reference'), self.document_reference))

        return summary

    def _get_segment_labels(self):
        """Segment filter labels: analytic plan name, else the default."""
        labels = dict(SEGMENT_FILTERS)

        for plan in self.env['account.analytic.plan'].search([
            ('segments', 'in', list(labels)),
        ]):
            labels[plan.segments] = plan.name

        return labels

    def _get_sections(self, groups):
        """Groups split by document type (each model / move type). The
        sequence numbers restart from 1 in every section: documents
        (doc_no) and approval lines (line_no)."""
        sections = []
        current = None

        for group in groups:
            label = group['doc']['document_type_label']

            if current is None or current['label'] != label:
                current = {'label': label, 'groups': [], 'line_count': 0}
                sections.append(current)

            current['groups'].append(group)
            group['doc_no'] = len(current['groups'])

            for row in group['lines']:
                current['line_count'] += 1
                row['line_no'] = current['line_count']

        return sections

    def _get_report_values(self):
        self.ensure_one()

        rows = self._get_rows()
        groups = self._group_rows(rows)
        sections = self._get_sections(groups)
        generated_on = self._to_local(fields.Datetime.now())

        return {
            'wizard': self,
            'rows': rows,
            'groups': groups,
            'sections': sections,
            # Total Amount / Grand Total per currency: hidden in the report.
            # 'currency_totals': self._get_currency_totals(groups),
            'status_summary': self._get_status_summary(rows),
            'filter_summary': self._get_filter_summary(),
            'reference_columns': self._get_reference_columns(),
            'total_documents': len(groups),
            'total_lines': len(rows),
            'total_requested': len([r for r in rows if r['status'] == REQUESTED]),
            'total_approved': len([r for r in rows if r['status'] == 'approved']),
            'total_rejected': len([r for r in rows if r['status'] == 'rejected']),
            'total_outstanding': len([
                r for r in rows if r['status'] in OUTSTANDING_REVIEW_STATUSES
            ]),
            'date_from': self.date_from,
            'date_to': self.date_to,
            'date_basis_label': dict(DATE_BASIS_SELECTION).get(self.date_basis),
            'generated_by': self.env.user.name,
            'generated_on': generated_on,
            'fmt_date': self.format_date,
            'fmt_datetime': self.format_datetime,
            'title': _('Approval History Report'),
        }

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _reopen_action(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Approval History Report'),
            'res_model': self._name,
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
            'context': {'dialog_size': 'extra-large'},
        }

    def _check_rows(self, values):
        if not values['rows']:
            raise UserError(
                _('No approval history found for the selected filters.')
            )

    def action_preview(self):
        self.ensure_one()

        values = self._get_report_values()
        self._check_rows(values)

        self.preview_html = self.env['ir.qweb']._render(
            'tbip_approval_history_report.approval_history_report_preview',
            values,
        )
        self.state = 'preview'

        return self._reopen_action()

    def action_back(self):
        self.ensure_one()

        self.state = 'filters'

        return self._reopen_action()

    def action_print_pdf(self):
        self.ensure_one()

        self._check_rows(self._get_report_values())

        return self.env.ref(
            'tbip_approval_history_report.action_approval_history_report_pdf'
        ).report_action(self)

    def action_export_excel(self):
        self.ensure_one()

        values = self._get_report_values()
        self._check_rows(values)

        content = self.env[
            'approval.history.report.xlsx'
        ].generate_xlsx(values)

        filename = 'Approval_History_Report_%s_to_%s.xlsx' % (
            self.date_from.strftime('%d-%m-%Y'),
            self.date_to.strftime('%d-%m-%Y'),
        )

        # Stored as an attachment with an explicit spreadsheet mimetype, so
        # the browser / OS opens it with the spreadsheet application and not
        # as a zip archive (same pattern as tbip_budget_control exports).
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': base64.b64encode(content),
            'mimetype': XLSX_MIMETYPE,
            'res_model': self._name,
            'res_id': self.id,
        })

        self.write({'excel_filename': filename})

        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }
