from odoo import fields, models,api,_
from odoo.exceptions import UserError,ValidationError
from lxml import etree
import json
import copy

class AccountMove(models.Model):
    _inherit = "account.move"

    inter_government_transfer = fields.Boolean(
        string="Inter Government Transfer",
        default=False,
    )

    journal_id = fields.Many2one(
        'account.journal',
        required=False,
    )

    segment1_from = fields.Many2one('account.analytic.account')
    segment1_to = fields.Many2one('account.analytic.account')

    segment2_from = fields.Many2one('account.analytic.account')
    segment2_to = fields.Many2one('account.analytic.account')

    segment3_from = fields.Many2one('account.analytic.account')
    segment3_to = fields.Many2one('account.analytic.account')

    segment4_from = fields.Many2one('account.analytic.account')
    segment4_to = fields.Many2one('account.analytic.account')

    segment5_from = fields.Many2one('account.analytic.account')
    segment5_to = fields.Many2one('account.analytic.account')

    segment6_from = fields.Many2one('account.analytic.account')
    segment6_to = fields.Many2one('account.analytic.account')

    segment7_from = fields.Many2one('account.analytic.account')
    segment7_to = fields.Many2one('account.analytic.account')

    segment8_from = fields.Many2one('account.analytic.account')
    segment8_to = fields.Many2one('account.analytic.account')

    segment9_from = fields.Many2one('account.analytic.account')
    segment9_to = fields.Many2one('account.analytic.account')

    segment10_from = fields.Many2one('account.analytic.account')
    segment10_to = fields.Many2one('account.analytic.account')

    from_journal = fields.Many2one(
        'account.journal',
        string='Pay from',
    )

    to_journal = fields.Many2one(
        'account.journal',
        string='Pay to',
    )

    from_account_number = fields.Char(
        string="From Account Number",
        related="from_journal.bank_account_id.acc_number",
        store=True,
        readonly=True,
    )

    to_account_number = fields.Char(
        string="To Account Number",
        related="to_journal.bank_account_id.acc_number",
        store=True,
        readonly=True,
    )

    available_payment_amount = fields.Monetary(
        string="Available Cash Limit Balance",
        compute="_compute_available_payment_amount",
        currency_field="company_currency_id",
        store=False,
    )

    @api.depends(
        'segment1_from',
        'date',
        'inter_government_transfer',
        'company_id.enable_cash_plan_control',
    )
    def _compute_available_payment_amount(self):
        for move in self:
            move.available_payment_amount = 0.0

            if (
                not move.inter_government_transfer
                or not move.company_id.enable_cash_plan_control
                or not move.segment1_from
                or not move.date
            ):
                
                continue

            release_line = self.env['cash.release.t2.line'].search([
                ('segment1', '=', move.segment1_from.id),
                ('release_id.state', '=', 'approved'),
                ('release_id.date_from', '<=', move.date),
                ('release_id.date_to', '>=', move.date),
            ], limit=1)

            if release_line:
                move.available_payment_amount = (
                    release_line.available_payment_amount
                )

    @api.constrains(
        'segment1_from',
        'segment1_to',
        'segment2_from',
        'segment2_to',
        'segment3_from',
        'segment3_to',
        'segment4_from',
        'segment4_to',
        'segment5_from',
        'segment5_to',
        'segment6_from',
        'segment6_to',
        'segment7_from',
        'segment7_to',
        'segment8_from',
        'segment8_to',
        'segment9_from',
        'segment9_to',
        'segment10_from',
        'segment10_to',
    )
    def _check_from_to_segments(self):
        for record in self:
            for index in range(1, 11):
                from_segment = record[
                    f'segment{index}_from'
                ]
                to_segment = record[
                    f'segment{index}_to'
                ]

                if (
                    from_segment
                    and to_segment
                    and from_segment == to_segment
                ):
                    raise ValidationError(
                        _(
                            "Segment %s From and Segment %s To "
                            "cannot have the same value."
                        )
                        % (index, index)
                    )

    
    def _check_inter_government_transfer_cash_limit(self):
        """Validate Cash Release Plan before posting an Inter-Government Transfer."""

        for move in self:
            if not move.company_id.enable_cash_plan_control:
                continue

            if not move.inter_government_transfer:
                continue

            if not move.date:
                raise UserError(_(
                    "Date is required for Inter-Government Transfer."
                ))

            if not move.segment1_from:
                raise UserError(_(
                    "Organization (Segment 1 From) is required."
                ))

            transfer_date = move.date

            release_lines = self.env['cash.release.t2.line'].search([
                ('segment1', '=', move.segment1_from.id),
                ('release_id.state', '=', 'approved'),
                ('release_id.company_id', '=', move.company_id.id),
                ('release_id.date_from', '<=', transfer_date),
                ('release_id.date_to', '>=', transfer_date),
            ])

            if not release_lines:
                raise UserError(_(
                    "Cannot post Inter-Government Transfer! "
                    "No approved Cash Release found for organization '%s' on %s."
                ) % (
                    move.segment1_from.name,
                    transfer_date,
                ))

            transfer_amount = abs(move.amount or move.amount_total_signed or move.amount_total)
            if move.currency_id and move.company_currency_id and move.currency_id != move.company_currency_id:
                transfer_amount = move.currency_id._convert(
                    transfer_amount, move.company_currency_id, move.company_id, transfer_date
                )

            available = sum(release_lines.mapped('available_payment_amount'))
            if move.state == 'posted':
                # Already counted in Utilized; do not charge it twice.
                available += transfer_amount

            if transfer_amount > available:
                period = release_lines[:1].release_id
                raise UserError(_(
                    "Cannot post Inter-Government Transfer! "
                    "The transfer amount (%s) exceeds the available "
                    "Cash Limit Balance (%s) for the period %s to %s."
                ) % (
                    transfer_amount,
                    available,
                    period.date_from,
                    period.date_to,
                ))

    def _send_inter_government_transfer_cash_limit_reminder(self):
        """Persist an IGT cash-limit reminder independently of the main transaction."""

        for move in self:
            if not move.inter_government_transfer:
                continue

            if not move.company_id.enable_cash_plan_control:
                continue

            if not move.segment1_from or not move.date:
                continue

            # Find the applicable approved Cash Release Plan.
            release_lines = self.env['cash.release.t2.line'].search([
                ('segment1', '=', move.segment1_from.id),
                ('release_id.state', '=', 'approved'),
                ('release_id.company_id', '=', move.company_id.id),
                ('release_id.date_from', '<=', move.date),
                ('release_id.date_to', '>=', move.date),
            ])

            transfer_amount = abs(move.amount or move.amount_total_signed or move.amount_total)
            if move.currency_id and move.company_currency_id and move.currency_id != move.company_currency_id:
                transfer_amount = move.currency_id._convert(
                    transfer_amount, move.company_currency_id, move.company_id, move.date or fields.Date.context_today(move)
                )

            available = (
                sum(release_lines.mapped('available_payment_amount'))
                if release_lines
                else 0.0
            )

            # No reminder is required if sufficient balance exists.
            if release_lines and transfer_amount <= available:
                continue

            creator_id = move.create_uid.id
            move_id = move.id
            company_id = move.company_id.id
            move_name = move.display_name
            organization_name = move.segment1_from.display_name
            transfer_date = move.date

            if not creator_id:
                continue

            # Prepare the message before opening the independent transaction.
            if not release_lines:
                message = _(
                    "Your Inter-Government Transfer '%s' cannot proceed "
                    "because no approved Cash Release Plan was found for "
                    "organization '%s' on %s.\n\n"
                    "Transfer Amount: %.2f\n"
                    "Available Cash Release Balance: 0.00\n\n"
                    "Please review the Cash Release Plan."
                ) % (
                    move_name,
                    organization_name,
                    fields.Date.to_string(transfer_date),
                    transfer_amount,
                )
            else:
                message = _(
                    "Your Inter-Government Transfer '%s' has insufficient "
                    "Cash Release Balance for organization '%s'.\n\n"
                    "Transfer Amount: %.2f\n"
                    "Available Cash Release Balance: %.2f\n"
                    "Shortfall: %.2f\n\n"
                    "Please review the Cash Release Plan before proceeding."
                ) % (
                    move_name,
                    organization_name,
                    transfer_amount,
                    available,
                    transfer_amount - available,
                )

            # Use a separate database transaction.
            # This transaction is independent of the request transaction.
            with self.env.registry.cursor() as cr:
                try:
                    env = api.Environment(
                        cr,
                        self.env.uid,
                        {
                            'allowed_company_ids': [company_id],
                        },
                    )

                    Activity = env['mail.activity'].sudo()

                    activity_type = env.ref(
                        'mail.mail_activity_data_todo',
                        raise_if_not_found=False,
                    )

                    if not activity_type:
                        continue

                    # Prevent duplicate reminders.
                    existing_activity = Activity.search([
                        ('res_model', '=', 'account.move'),
                        ('res_id', '=', move_id),
                        ('user_id', '=', creator_id),
                        ('activity_type_id', '=', activity_type.id),
                        (
                            'summary', '=',
                            'Inter-Government Transfer Cash Limit Reminder',
                        ),
                    ], limit=1)

                    if existing_activity:
                        continue

                    model_id = env['ir.model']._get('account.move').id

                    Activity.create({
                        'activity_type_id': activity_type.id,
                        'summary': (
                            'Inter-Government Transfer Cash Limit Reminder'
                        ),
                        'note': message,
                        'res_model_id': model_id,
                        'res_id': move_id,
                        'user_id': creator_id,
                        'date_deadline': fields.Date.today(),
                    })

                    # Post the chatter message in the same independent transaction.
                    move_record = env['account.move'].sudo().browse(move_id)

                    if move_record.exists():
                        creator = env['res.users'].sudo().browse(creator_id)

                        if creator.partner_id:
                            move_record.message_post(
                                body=message,
                                partner_ids=[creator.partner_id.id],
                                message_type='notification',
                                subtype_xmlid='mail.mt_note',
                            )

                    # Commit only the independent notification transaction.
                    cr.commit()

                except Exception:
                    cr.rollback()
                    raise

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids

        AnalyticPlan = self.env["account.analytic.plan"]
        AnalyticAccount = self.env["account.analytic.account"]

        # ---------------------------------------------------------
        # SEGMENT NAMES
        # ---------------------------------------------------------
        segment_fields = {
            f"segment{i}" for i in range(1, 11)
        }

        # ---------------------------------------------------------
        # FIND PLAN FOR EACH SEGMENT
        # ---------------------------------------------------------
        plans_by_segment = {}

        for i in range(1, 11):
            segment_name = f"segment{i}"

            plan = AnalyticPlan.search(
                [("segments", "=", segment_name)],
                limit=1
            )

            if plan:
                plans_by_segment[segment_name] = plan

        # ---------------------------------------------------------
        # PROCESS FORM / LIST
        # ---------------------------------------------------------
        for view_type in ["form", "list"]:

            view_meta = res["views"].get(view_type)

            if not view_meta:
                continue

            arch_str = view_meta.get("arch")

            if not arch_str:
                continue

            try:
                arch = etree.fromstring(
                    arch_str
                    if isinstance(arch_str, bytes)
                    else arch_str.encode("utf-8")
                )
            except Exception:
                continue

            # =====================================================
            # NORMAL SEGMENTS
            # segment1 ... segment10
            # =====================================================
            for node in arch.xpath("//field"):

                field_name = node.get("name")

                if field_name not in segment_fields:
                    continue

                plan = plans_by_segment.get(field_name)

                # -------------------------------------------------
                # PLAN NOT AVAILABLE / NOT ALLOWED
                # -------------------------------------------------
                if not plan or plan not in company_allowed_plans:

                    node.set("invisible", "True")
                    node.set("column_invisible", "True")

                    # Remove modifiers that may contain old
                    # visibility information.
                    try:
                        modifiers = json.loads(
                            node.get("modifiers") or "{}"
                        )
                    except Exception:
                        modifiers = {}

                    modifiers["invisible"] = True
                    modifiers["column_invisible"] = True

                    node.set(
                        "modifiers",
                        json.dumps(modifiers)
                    )

                    continue

                # -------------------------------------------------
                # PLAN IS ALLOWED
                #
                # IMPORTANT:
                # NORMAL SEGMENTS ARE INVISIBLE ONLY FOR CONTRA.
                # -------------------------------------------------
                # node.set(
                #     "invisible",
                #     "inter_government_transfer == True"
                # )

                # Do not keep an old permanent invisible modifier.
                try:
                    modifiers = json.loads(
                        node.get("modifiers") or "{}"
                    )
                except Exception:
                    modifiers = {}

                modifiers.pop("invisible", None)
                modifiers.pop("column_invisible", None)

                if modifiers:
                    node.set(
                        "modifiers",
                        json.dumps(modifiers)
                    )
                else:
                    node.attrib.pop("modifiers", None)

                # -------------------------------------------------
                # DYNAMIC LABEL
                # -------------------------------------------------
                node.set(
                    "string",
                    plan.name or field_name.capitalize()
                )

                # -------------------------------------------------
                # DYNAMIC DOMAIN
                # -------------------------------------------------
                if view_type == "form":

                    allowed_field = f"allowed_{field_name}_ids"

                    allowed_values = getattr(
                        user,
                        allowed_field,
                        AnalyticAccount
                    )

                    allowed_ids = allowed_values.ids

                    if allowed_ids:
                        domain = (
                            "[('id','child_of',%s),"
                            "('block_entries','=',False)]"
                            % allowed_ids
                        )
                    else:
                        domain = (
                            "[('plan_id','=',%s),"
                            "('block_entries','=',False)]"
                            % plan.id
                        )

                    node.set("domain", domain)

            # =====================================================
            # FROM / TO SEGMENTS
            # =====================================================
            if view_type == "form":

                for i in range(1, 11):

                    segment_name = f"segment{i}"

                    plan = plans_by_segment.get(segment_name)

                    if not plan:
                        continue

                    label = plan.name or f"Segment {i}"

                    # -------------------------------------------------
                    # SAME ALLOWED ACCOUNTS AS NORMAL SEGMENT
                    # -------------------------------------------------
                    allowed_field = f"allowed_{segment_name}_ids"

                    allowed_values = getattr(
                        user,
                        allowed_field,
                        AnalyticAccount
                    )

                    allowed_ids = allowed_values.ids

                    if allowed_ids:
                        domain = (
                            "[('id','child_of',%s),"
                            "('block_entries','=',False)]"
                            % allowed_ids
                        )
                    else:
                        domain = (
                            "[('plan_id','=',%s),"
                            "('block_entries','=',False)]"
                            % plan.id
                        )

                    # =================================================
                    # FROM FIELD
                    # =================================================
                    from_field = f"{segment_name}_from"

                    for node in arch.xpath(
                        f"//field[@name='{from_field}']"
                    ):

                        node.set("string", label)
                        node.set("domain", domain)

                        # ---------------------------------------------
                        # FROM MUST NOT BE HIDDEN FOR CONTRA
                        # ---------------------------------------------
                        node.set("invisible", "False")
                        node.set("column_invisible", "False")

                        try:
                            modifiers = json.loads(
                                node.get("modifiers") or "{}"
                            )
                        except Exception:
                            modifiers = {}

                        modifiers.pop("invisible", None)
                        modifiers.pop("column_invisible", None)

                        if modifiers:
                            node.set(
                                "modifiers",
                                json.dumps(modifiers)
                            )
                        else:
                            node.attrib.pop("modifiers", None)

                    # =================================================
                    # TO FIELD
                    # =================================================
                    to_field = f"{segment_name}_to"

                    for node in arch.xpath(
                        f"//field[@name='{to_field}']"
                    ):

                        node.set("string", label)
                        node.set("domain", domain)

                        # ---------------------------------------------
                        # TO MUST NOT BE HIDDEN FOR CONTRA
                        # ---------------------------------------------
                        node.set("invisible", "False")
                        node.set("column_invisible", "False")

                        try:
                            modifiers = json.loads(
                                node.get("modifiers") or "{}"
                            )
                        except Exception:
                            modifiers = {}

                        modifiers.pop("invisible", None)
                        modifiers.pop("column_invisible", None)

                        if modifiers:
                            node.set(
                                "modifiers",
                                json.dumps(modifiers)
                            )
                        else:
                            node.attrib.pop("modifiers", None)

            # ---------------------------------------------------------
            # SAVE ARCH
            # ---------------------------------------------------------
            view_meta["arch"] = etree.tostring(
                arch,
                encoding="unicode"
            )

        return res
    

    # def action_post(self):
    #     res = super().action_post()

    #     if self.env.context.get("skip_inter_government_transfer"):
    #         return res

    #     for move in self:
    #         if move.inter_government_transfer:
    #             move._create_inter_government_transfer_entries()

    #     return res


    # def _create_inter_government_transfer_entries(self):
    #     self.ensure_one()

    #     amount = self.amount

    #     if not self.from_journal:
    #         raise ValidationError(
    #             _("Please select From Journal.")
    #         )

    #     if not self.to_journal:
    #         raise ValidationError(
    #             _("Please select To Journal.")
    #         )

    #     if not self.from_journal.default_account_id:
    #         raise ValidationError(
    #             _(
    #                 "Please configure a default account for journal %s."
    #             ) % self.from_journal.display_name
    #         )

    #     if not self.to_journal.default_account_id:
    #         raise ValidationError(
    #             _(
    #                 "Please configure a default account for journal %s."
    #             ) % self.to_journal.display_name
    #         )

    #     if self.from_journal == self.to_journal:
    #         raise ValidationError(
    #             _("From Journal and To Journal cannot be the same.")
    #         )

    #     analytic_distribution = {}

    #     for line in self.line_ids:
    #         if line.analytic_distribution:
    #             analytic_distribution = dict(
    #                 line.analytic_distribution
    #             )
    #             break

    #     if not analytic_distribution:
    #         raise ValidationError(
    #             _(
    #                 "Please provide an analytic distribution "
    #                 "on the transfer entry."
    #             )
    #         )

    #     from_move = self.env["account.move"].create({
    #         "journal_id": self.from_journal.id,
    #         "date": self.date,
    #         "ref": f"Inter Government Transfer - {self.name}",
    #         "line_ids": [
    #             (
    #                 0,
    #                 0,
    #                 {
    #                     "account_id": (
    #                         self.from_journal.default_account_id.id
    #                     ),
    #                     "name": self.ref or self.name,
    #                     "debit": 0.0,
    #                     "credit": amount,
    #                 },
    #             ),
    #             (
    #                 0,
    #                 0,
    #                 {
    #                     "account_id": (
    #                         self.to_journal.default_account_id.id
    #                     ),
    #                     "name": self.ref or self.name,
    #                     "debit": amount,
    #                     "credit": 0.0,
    #                 },
    #             ),
    #         ],
    #     })

    #     from_move.line_ids.write({
    #         "analytic_distribution": dict(
    #             analytic_distribution
    #         ),
    #     })

    #     from_move.with_context(
    #         skip_inter_government_transfer=True
    #     ).action_post()

    #     to_move = self.env["account.move"].create({
    #         "journal_id": self.to_journal.id,
    #         "date": self.date,
    #         "ref": f"Inter Government Transfer - {self.name}",
    #         "line_ids": [
    #             (
    #                 0,
    #                 0,
    #                 {
    #                     "account_id": (
    #                         self.from_journal.default_account_id.id
    #                     ),
    #                     "name": self.ref or self.name,
    #                     "debit": amount,
    #                     "credit": 0.0,
    #                 },
    #             ),
    #             (
    #                 0,
    #                 0,
    #                 {
    #                     "account_id": (
    #                         self.to_journal.default_account_id.id
    #                     ),
    #                     "name": self.ref or self.name,
    #                     "debit": 0.0,
    #                     "credit": amount,
    #                 },
    #             ),
    #         ],
    #     })

    #     to_move.line_ids.write({
    #         "analytic_distribution": dict(
    #             analytic_distribution
    #         ),
    #     })

    #     to_move.with_context(
    #         skip_inter_government_transfer=True
    #     ).action_post()

    def action_post(self):
        if self.env.context.get("skip_inter_government_transfer"):
            return super().action_post()

        normal_moves = self.filtered(
            lambda move: not move.inter_government_transfer
        )
        inter_gov_moves = self.filtered(
            lambda move: move.inter_government_transfer
        )

        if normal_moves:
            super(AccountMove, normal_moves).action_post()

        for move in inter_gov_moves:
            intermediate_account = self.env["account.account"].search(
                [
                    ("is_inter_government_transfer_account", "=", True),
                ],
                limit=1,
            )

            move._create_inter_government_transfer_entries(
                intermediate_account=intermediate_account
            )


            move.state = "posted"
            if move.name == "/":
                move.name = self.env["ir.sequence"].next_by_code(
                    "account.move.inter.government.transfer"
                )

        return True


    def _create_inter_government_transfer_entries(
        self, intermediate_account=False
    ):
        self.ensure_one()

        amount = self.amount

        if not self.from_journal:
            raise ValidationError(_("Please select From Journal."))

        if not self.to_journal:
            raise ValidationError(_("Please select To Journal."))

        if not self.from_journal.default_account_id:
            raise ValidationError(
                _("Please configure a default account for journal %s.")
                % self.from_journal.display_name
            )

        if not self.to_journal.default_account_id:
            raise ValidationError(
                _("Please configure a default account for journal %s.")
                % self.to_journal.display_name
            )

        if self.from_journal == self.to_journal:
            raise ValidationError(
                _("From Journal and To Journal cannot be the same.")
            )

        analytic_distribution = {}

        for line in self.line_ids:
            if line.analytic_distribution:
                analytic_distribution = dict(
                    line.analytic_distribution
                )
                break

        if not analytic_distribution:
            raise ValidationError(
                _("Please provide an analytic distribution on the transfer entry.")
            )

        if intermediate_account:
            from_move_vals = {
                "journal_id": self.from_journal.id,
                "date": self.date,
                "ref": f"Inter Government Transfer - {self.name}",

                "segment1_from": (
                    self.segment1_from.id
                    if self.segment1_from
                    else False
                ),
                "segment2_from": (
                    self.segment2_from.id
                    if self.segment2_from
                    else False
                ),
                "segment3_from": (
                    self.segment3_from.id
                    if self.segment3_from
                    else False
                ),
                "segment4_from": (
                    self.segment4_from.id
                    if self.segment4_from
                    else False
                ),
                "segment5_from": (
                    self.segment5_from.id
                    if self.segment5_from
                    else False
                ),
                "segment6_from": (
                    self.segment6_from.id
                    if self.segment6_from
                    else False
                ),
                "segment7_from": (
                    self.segment7_from.id
                    if self.segment7_from
                    else False
                ),
                "segment8_from": (
                    self.segment8_from.id
                    if self.segment8_from
                    else False
                ),
                "segment9_from": (
                    self.segment9_from.id
                    if self.segment9_from
                    else False
                ),
                "segment10_from": (
                    self.segment10_from.id
                    if self.segment10_from
                    else False
                ),
                "segment1_to": (
                    self.segment1_to.id
                    if self.segment1_to
                    else False
                ),
                "segment2_to": (
                    self.segment2_to.id
                    if self.segment2_to
                    else False
                ),
                "segment3_to": (
                    self.segment3_to.id
                    if self.segment3_to
                    else False
                ),
                "segment4_to": (
                    self.segment4_to.id
                    if self.segment4_to
                    else False
                ),
                "segment5_to": (
                    self.segment5_to.id
                    if self.segment5_to
                    else False
                ),
                "segment6_to": (
                    self.segment6_to.id
                    if self.segment6_to
                    else False
                ),
                "segment7_to": (
                    self.segment7_to.id
                    if self.segment7_to
                    else False
                ),
                "segment8_to": (
                    self.segment8_to.id
                    if self.segment8_to
                    else False
                ),
                "segment9_to": (
                    self.segment9_to.id
                    if self.segment9_to
                    else False
                ),
                "segment10_to": (
                    self.segment10_to.id
                    if self.segment10_to
                    else False
                ),

                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "account_id": intermediate_account.id,
                            "name": self.ref or self.name,
                            "debit": amount,
                            "credit": 0.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "account_id": (
                                self.from_journal.default_account_id.id
                            ),
                            "name": self.ref or self.name,
                            "debit": 0.0,
                            "credit": amount,
                        },
                    ),
                ],
            }

            from_move = self.env["account.move"].create(
                from_move_vals
            )

            from_move.line_ids.write({
                "analytic_distribution": dict(
                    analytic_distribution
                ),
            })

            from_move.with_context(
                skip_inter_government_transfer=True
            ).action_post()

            to_move_vals = {
                "journal_id": self.to_journal.id,
                "date": self.date,
                "ref": f"Inter Government Transfer - {self.name}",
                "segment1_from": (
                    self.segment1_from.id
                    if self.segment1_from
                    else False
                ),
                "segment2_from": (
                    self.segment2_from.id
                    if self.segment2_from
                    else False
                ),
                "segment3_from": (
                    self.segment3_from.id
                    if self.segment3_from
                    else False
                ),
                "segment4_from": (
                    self.segment4_from.id
                    if self.segment4_from
                    else False
                ),
                "segment5_from": (
                    self.segment5_from.id
                    if self.segment5_from
                    else False
                ),
                "segment6_from": (
                    self.segment6_from.id
                    if self.segment6_from
                    else False
                ),
                "segment7_from": (
                    self.segment7_from.id
                    if self.segment7_from
                    else False
                ),
                "segment8_from": (
                    self.segment8_from.id
                    if self.segment8_from
                    else False
                ),
                "segment9_from": (
                    self.segment9_from.id
                    if self.segment9_from
                    else False
                ),
                "segment10_from": (
                    self.segment10_from.id
                    if self.segment10_from
                    else False
                ),

                "segment1_to": (
                    self.segment1_to.id
                    if self.segment1_to
                    else False
                ),
                "segment2_to": (
                    self.segment2_to.id
                    if self.segment2_to
                    else False
                ),
                "segment3_to": (
                    self.segment3_to.id
                    if self.segment3_to
                    else False
                ),
                "segment4_to": (
                    self.segment4_to.id
                    if self.segment4_to
                    else False
                ),
                "segment5_to": (
                    self.segment5_to.id
                    if self.segment5_to
                    else False
                ),
                "segment6_to": (
                    self.segment6_to.id
                    if self.segment6_to
                    else False
                ),
                "segment7_to": (
                    self.segment7_to.id
                    if self.segment7_to
                    else False
                ),
                "segment8_to": (
                    self.segment8_to.id
                    if self.segment8_to
                    else False
                ),
                "segment9_to": (
                    self.segment9_to.id
                    if self.segment9_to
                    else False
                ),
                "segment10_to": (
                    self.segment10_to.id
                    if self.segment10_to
                    else False
                ),

                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "account_id": (
                                self.to_journal.default_account_id.id
                            ),
                            "name": self.ref or self.name,
                            "debit": amount,
                            "credit": 0.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "account_id": intermediate_account.id,
                            "name": self.ref or self.name,
                            "debit": 0.0,
                            "credit": amount,
                        },
                    ),
                ],
            }

            to_move = self.env["account.move"].create(
                to_move_vals
            )

            to_move.line_ids.write({
                "analytic_distribution": dict(
                    analytic_distribution
                ),
            })

            to_move.with_context(
                skip_inter_government_transfer=True
            ).action_post()

        else:
            transfer_vals = {
                "journal_id": self.from_journal.id,
                "date": self.date,
                "ref": f"Inter Government Transfer - {self.name}",

                "segment1_from": (
                    self.segment1_from.id
                    if self.segment1_from
                    else False
                ),
                "segment2_from": (
                    self.segment2_from.id
                    if self.segment2_from
                    else False
                ),
                "segment3_from": (
                    self.segment3_from.id
                    if self.segment3_from
                    else False
                ),
                "segment4_from": (
                    self.segment4_from.id
                    if self.segment4_from
                    else False
                ),
                "segment5_from": (
                    self.segment5_from.id
                    if self.segment5_from
                    else False
                ),
                "segment6_from": (
                    self.segment6_from.id
                    if self.segment6_from
                    else False
                ),
                "segment7_from": (
                    self.segment7_from.id
                    if self.segment7_from
                    else False
                ),
                "segment8_from": (
                    self.segment8_from.id
                    if self.segment8_from
                    else False
                ),
                "segment9_from": (
                    self.segment9_from.id
                    if self.segment9_from
                    else False
                ),
                "segment10_from": (
                    self.segment10_from.id
                    if self.segment10_from
                    else False
                ),

                "segment1_to": (
                    self.segment1_to.id
                    if self.segment1_to
                    else False
                ),
                "segment2_to": (
                    self.segment2_to.id
                    if self.segment2_to
                    else False
                ),
                "segment3_to": (
                    self.segment3_to.id
                    if self.segment3_to
                    else False
                ),
                "segment4_to": (
                    self.segment4_to.id
                    if self.segment4_to
                    else False
                ),
                "segment5_to": (
                    self.segment5_to.id
                    if self.segment5_to
                    else False
                ),
                "segment6_to": (
                    self.segment6_to.id
                    if self.segment6_to
                    else False
                ),
                "segment7_to": (
                    self.segment7_to.id
                    if self.segment7_to
                    else False
                ),
                "segment8_to": (
                    self.segment8_to.id
                    if self.segment8_to
                    else False
                ),
                "segment9_to": (
                    self.segment9_to.id
                    if self.segment9_to
                    else False
                ),
                "segment10_to": (
                    self.segment10_to.id
                    if self.segment10_to
                    else False
                ),

                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "account_id": (
                                self.from_journal.default_account_id.id
                            ),
                            "name": self.ref or self.name,
                            "debit": 0.0,
                            "credit": amount,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "account_id": (
                                self.to_journal.default_account_id.id
                            ),
                            "name": self.ref or self.name,
                            "debit": amount,
                            "credit": 0.0,
                        },
                    ),
                ],
            }

            transfer_move = self.env["account.move"].create(
                transfer_vals
            )

            transfer_move.line_ids.write({
                "analytic_distribution": dict(
                    analytic_distribution
                ),
            })

            transfer_move.with_context(
                skip_inter_government_transfer=True
            ).action_post()
   
    @api.onchange(
        'amount',
        'from_journal',
        'to_journal',
        'journal_payment_type',
    )
    def onchange_amount(self):
        for rec in self:

           
            if rec.inter_government_transfer:

                if not rec.amount:
                    rec.line_ids = [(5, 0, 0)]
                    continue

               
                if not rec.from_journal:
                    raise UserError(
                        _("Please select Pay From Journal.")
                    )

               
                if not rec.to_journal:
                    raise UserError(
                        _("Please select Pay To Journal.")
                    )

               
                if rec.from_journal == rec.to_journal:
                    raise UserError(
                        _(
                            "Pay From Journal and Pay To Journal "
                            "cannot be the same."
                        )
                    )

               
                from_account = rec.from_journal.default_account_id

                if not from_account:
                    raise UserError(
                        _(
                            "No Default Account is configured for "
                            "Pay From Journal '%s'."
                        )
                        % rec.from_journal.display_name
                    )

               
                to_account = rec.to_journal.default_account_id

                if not to_account:
                    raise UserError(
                        _(
                            "No Default Account is configured for "
                            "Pay To Journal '%s'."
                        )
                        % rec.to_journal.display_name
                    )

               
                intermediate_account = self.env[
                    'account.account'
                ].with_company(
                    self.env.company
                ).search(
                    [
                        (
                            'is_inter_government_transfer_account',
                            '=',
                            True,
                        ),
                        (
                            'deprecated',
                            '=',
                            False,
                        ),
                    ],
                    limit=1,
                )

               
                old_auto_lines = rec.line_ids.filtered(
                    lambda line: line.auto_created
                )

                if old_auto_lines:
                    old_auto_lines.move_id = False

               
                partner_id = rec.commercial_partner_id.id
                currency_id = (
                    rec.currency_id.id
                    or rec.company_currency_id.id
                )
                name = rec.ref or ''

               
                line_list = [
                    (
                        0,
                        0,
                        {
                            'auto_created': True,
                            'partner_id': partner_id,
                            'currency_id': currency_id,
                            'name': name,
                            'account_id': from_account.id,
                            'amount_currency': -rec.amount,
                            'secondary_line': False,
                        }
                    ),
                ]

               
                if intermediate_account:

                    line_list.append(
                        (
                            0,
                            0,
                            {
                                'auto_created': True,
                                'partner_id': partner_id,
                                'currency_id': currency_id,
                                'name': name,
                                'account_id': intermediate_account.id,
                                'amount_currency': rec.amount,
                                'secondary_line': False,
                            }
                        )
                    )

                    
                    line_list.append(
                        (
                            0,
                            0,
                            {
                                'auto_created': True,
                                'partner_id': partner_id,
                                'currency_id': currency_id,
                                'name': name,
                                'account_id': intermediate_account.id,
                                'amount_currency': -rec.amount,
                                'secondary_line': False,
                            }
                        )
                    )

               
                line_list.append(
                    (
                        0,
                        0,
                        {
                            'auto_created': True,
                            'partner_id': partner_id,
                            'currency_id': currency_id,
                            'name': name,
                            'account_id': to_account.id,
                            'amount_currency': rec.amount,
                            'secondary_line': False,
                        }
                    )
                )

               
                rec.line_ids = [(5, 0, 0)] + line_list

               
                for line in rec.line_ids:
                    line._onchange_amount_currency()

                continue

           
            super(AccountMove, rec).onchange_amount()




class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    @api.depends(
        'move_id.inter_government_transfer',
        'move_id.segment1_from',
        'move_id.segment2_from',
        'move_id.segment3_from',
        'move_id.segment4_from',
        'move_id.segment5_from',
        'move_id.segment6_from',
        'move_id.segment7_from',
        'move_id.segment8_from',
        'move_id.segment9_from',
        'move_id.segment10_from',
    )
    def _compute_analytic_distribution(self):
        # Let Odoo handle normal account move lines
        normal_lines = self.filtered(
            lambda line: not line.move_id.inter_government_transfer
        )

        if normal_lines:
            super(AccountMoveLine, normal_lines)._compute_analytic_distribution()

        # Custom logic only for Inter-Government Transfer
        for line in self.filtered(
            lambda line: line.move_id.inter_government_transfer
        ):
            ids = []

            for i in range(1, 11):
                segment = getattr(
                    line.move_id,
                    f"segment{i}_from",
                    False
                )

                if segment:
                    ids.append(str(segment.id))

            key = ",".join(ids)

            line.analytic_distribution = {
                key: 100
            } if key else {}