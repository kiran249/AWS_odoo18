import logging

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # ------------------------------------------------------------------
    # Flow selector
    #
    #   True  (WIP)      -> asset created on first payment, cost
    #                       mirrors payments_made until closure.
    #                       Closure FREEZES the tracking (no further
    #                       syncs) but does not create anything new.
    #
    #   False (default)  -> payments are ignored entirely. Asset is
    #                       created ONCE when sub-status transitions
    #                       to closed with the project approved.
    # ------------------------------------------------------------------
    is_wip = fields.Boolean(
        string='WIP (Work In Progress)',
        default=False,
        copy=False,
        tracking=True,
        help='Enable to track this project\'s payments and mirror them '
             'onto a generated asset until the sub-status closes. '
             'Disable (default) for a single-shot creation at closure.',
    )

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------
    closure_asset_category_id = fields.Many2one(
        'asset.category',
        string='Asset Category (Registry)',
        copy=False,
        help='Asset category used by the auto-creation flows. '
             'Required for capital projects; missing at the trigger '
             'moment posts a chatter warning and no asset is created.',
    )

    # ------------------------------------------------------------------
    # Provenance / idempotency
    # ------------------------------------------------------------------
    generated_asset_id = fields.Many2one(
        'asset.asset',
        string='Generated Asset',
        readonly=True,
        copy=False,
    )
    generated_asset_count = fields.Integer(
        compute='_compute_generated_asset_count',
        string='Generated Asset',
    )
    # ------------------------------------------------------------------
    # Maintenance / repair link. Populated by _link_to_parent_project_
    # asset when this project's project_category_id.type is
    # 'maintenance' or 'repair'. The linked asset itself is NOT
    # modified - this is a display-only relation surfaced through
    # a smart button.
    # ------------------------------------------------------------------
    has_parent_asset = fields.Boolean(
        string="Has Parent Asset",
        help="Tick when this project continues an existing asset rather "
             "than an existing project. Parent Asset then becomes "
             "available, and the automatic link that walks the Parent "
             "Project chain is switched off so the choice made here is "
             "kept.")
    linked_asset_id = fields.Many2one(
        'asset.asset',
        string='Parent Asset',
        copy=False,
        domain="[('state', 'not in', ('draft', 'disposed'))]",
        help='The asset this project continues. Selected directly when '
             'Has Parent Asset is ticked - an asset can be built up by '
             'several projects, so the parent project does not reliably '
             'identify it. Left unticked, maintenance / repair projects '
             'still fall back to the old behaviour: populated at closure '
             'by walking the old_project_id chain until an ancestor with '
             'a generated asset is found.',
    )
    linked_asset_count = fields.Integer(
        compute='_compute_linked_asset_count',
        string='Linked Asset',
    )
    asset_cost_tracking_frozen = fields.Boolean(
        string='Asset Cost Tracking Frozen',
        default=False,
        readonly=True,
        copy=False,
        help='Set automatically for WIP projects when the sub-status '
             'transitions to closed. Once True, future payments do '
             'NOT update the generated asset\'s acquisition cost. '
             'Manual edits to the asset itself are unaffected.',
    )

    generated_product_id = fields.Many2one(
        'product.product',
        string='Asset Product',
        readonly=True,
        copy=False,
        help='Product auto-created for the asset generated from this project.',
    )

    funding_partner_id = fields.Many2one(
        'res.partner',
        string='Funding Agency',
        tracking=True,
    )
 

    no_funding_agency = fields.Boolean(
        related='funding_agency_id.no_funding_agency',
    )

    @api.onchange('funding_agency_id')
    def _onchange_funding_agency_no_partner(self):
        if self.funding_agency_id.no_funding_agency:
            self.funding_partner_id = False

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._clear_blocked_funding_partner()
        return records

    def _clear_blocked_funding_partner(self):
        for rec in self:
            if rec.funding_partner_id and rec.funding_agency_id.no_funding_agency:
                rec.funding_partner_id = False

    # Categories that must continue an existing asset: Has Parent Asset
    # must be ticked and Parent Asset selected before approval is requested.
    _PARENT_ASSET_REQUIRED_TYPES = ('maintenance', 'extension', 'expansion')

    def _check_parent_asset_required(self):
        for project in self:
            cat_type = project.project_category_id.type
            if cat_type in self._PARENT_ASSET_REQUIRED_TYPES \
                    and not project.has_parent_asset:
                raise UserError(_(
                    "Has Parent Asset must be must be mandatory for the Maintenance, Extension, and Expansion project categories. "
                ))
            if cat_type != 'new' and project.has_parent_asset \
                    and not project.linked_asset_id:
                raise UserError(_("Parent Asset is required."))

    def request_validation(self):
        """Request Approval button: check the parent asset first."""
        self._check_parent_asset_required()
        return super().request_validation()

    @api.onchange('old_project_id')
    def _onchange_old_project_id_parent_asset(self):
        if self.linked_asset_id.source_project_id != self.old_project_id:
            self.linked_asset_id = False

    def _get_parent_project_asset(self):
        self.ensure_one()
        Asset = self.env['asset.asset']
        if 'old_project_id' not in self._fields:
            return Asset
        parent = self.old_project_id
        visited = {self.id}
        while parent and parent.id not in visited:
            visited.add(parent.id)
            if parent.generated_asset_id:
                return parent.generated_asset_id
            parent = parent.old_project_id
        return Asset

    def _create_asset_product(self, cost):
        """Create one product for the asset generated from this project:
        inventory tracking OFF (not storable), is_asset checked, and
        standard_price (cost) = the project's payments made. Idempotent."""
        self.ensure_one()
        if self.generated_product_id:
            return self.generated_product_id
        Product = self.env['product.template'].sudo()
        vals = {
            'name': self.project_title or self.name or _('Asset from Project'),
            'type': 'consu',        # not storable -> inventory tracking off
            'is_storable': False,   # Odoo 18: explicit no-inventory
            'standard_price': cost,
        }
        if 'is_asset' in Product._fields:
            vals['is_asset'] = True
        if 'company_id' in Product._fields:
            vals['company_id'] = (
                self.company_id.id if self.company_id else self.env.company.id
            )
        template = Product.create(vals)
        return template.product_variant_id

    @api.depends('generated_asset_id')
    def _compute_generated_asset_count(self):
        for project in self:
            project.generated_asset_count = 1 if project.generated_asset_id else 0

    @api.depends('linked_asset_id')
    def _compute_linked_asset_count(self):
        for project in self:
            project.linked_asset_count = 1 if project.linked_asset_id else 0

    # ------------------------------------------------------------------
    # Unified write() override with heavy diagnostic logging.
    #
    # The logging block is deliberately verbose - it dumps every
    # value the guards care about so a single log line tells you
    # exactly why a branch did or did not fire. Trim once the
    # non-WIP path is confirmed working in your environment.
    # ------------------------------------------------------------------
    def write(self, vals):
        # Snapshot old payments_made for WIP projects so we can detect
        # a real change (not just a same-value write). Non-WIP
        # projects don't need this - they ignore payments entirely.
        old_payments = {
            project.id: project.payments_made or 0.0
            for project in self
            if project.is_wip
        }
        res = super().write(vals)
        for project in self:
            # Category-based short-circuit. Maintenance / repair
            # projects NEVER create their own asset; they attach
            # to a parent project's asset via old_project_id.
            # Applies regardless of the WIP flag.
            category_type = (
                project.project_category_id.type
                if project.project_category_id else False
            )
            if category_type in ('maintenance', 'repair'):
                # Never create - only link. Two triggers:
                #  (a) Initial link at closure (first time all conditions
                #      align and no link yet exists).
                #  (b) Re-link when old_project_id changes on a project
                #      that ALREADY has a link - the officer swapped the
                #      parent, so the link must follow.
                at_closure = (
                        project.state == 'approved'
                        and project.status_type == 'closed'
                )
                parent_changed = (
                        'old_project_id' in vals
                        and project.linked_asset_id
                )
                should_link = (
                        (at_closure
                         and not project.linked_asset_id
                         and not project.generated_asset_id)
                        or parent_changed
                ) and not project.has_parent_asset
                if should_link:
                    project._link_to_parent_project_asset()
                continue

            if project.is_wip:
                # WIP mode
                if not project.asset_cost_tracking_frozen:
                    # (a) mirror payments onto the asset - only when
                    # the value actually changed
                    new_payments = project.payments_made or 0.0
                    if new_payments != old_payments.get(project.id, 0.0):
                        project._sync_asset_from_payments()
                    # (b) freeze on closure once an asset exists
                    if (
                            project.generated_asset_id
                            and project.status_type == 'closed'
                    ):
                        project._freeze_asset_cost_tracking(
                            reason=_(
                                'sub-status transitioned to closed'
                            ),
                        )
            else:
                # Non-WIP: single-shot creation when eligibility
                # becomes true.
                triggering = ('state' in vals) or ('status_type' in vals)
                if (
                        triggering
                        and project.state == 'approved'
                        and project.status_type == 'closed'
                        and not project.generated_asset_id
                ):
                    project._create_asset_on_closure()
        return res
    # ------------------------------------------------------------------
    # Guards - mode-exclusive by construction so only one path
    # fires per (project, transition).
    # ------------------------------------------------------------------
    def _should_sync_asset_from_payments(self):
        self.ensure_one()
        if not self.is_wip:
            return False
        if self.asset_cost_tracking_frozen:
            return False
        return True

    def _should_freeze_wip_on_closure(self):
        self.ensure_one()
        if not self.is_wip:
            return False
        if not self.generated_asset_id:
            return False
        if self.asset_cost_tracking_frozen:
            return False
        if self.status_type != 'closed':
            return False
        return True

    def _should_create_asset_on_closure(self):
        """Non-WIP only. Fires on the first sub-status write that
        hits a closed status while the project is Approved and no
        asset has been created yet.
        """
        self.ensure_one()
        if self.is_wip:
            return False
        if self.generated_asset_id:
            return False
        if self.state != 'approved':
            return False
        if self.status_type != 'closed':
            return False
        return True

    # ------------------------------------------------------------------
    # WIP path
    # ------------------------------------------------------------------
    def _sync_asset_from_payments(self):
        """WIP payment-driven sync. Creates the asset on the first
        non-zero payment and mirrors its cost to payments_made on
        every subsequent one. Continues until closure sets
        asset_cost_tracking_frozen, at which point the guard blocks
        further runs.
        """
        self.ensure_one()
        _logger.info(
            "[ASSET-SYNC] project=%s payments_made=%s "
            "generated_asset=%s frozen=%s",
            self.id, self.payments_made,
            self.generated_asset_id.id,
            self.asset_cost_tracking_frozen,
        )
        Asset = self.env['asset.asset']
        new_payments = self.payments_made or 0.0

        # Nothing to do when there is no asset yet and no money in
        # play (avoids creating zero-value records).
        if new_payments <= 0 and not self.generated_asset_id:
            return Asset

        # Soft prereq check.
        if not self.closure_asset_category_id:
            self.message_post(body=_(
                'Asset was NOT synced from payments_made - Asset '
                'Category (Registry) is missing on the project. '
                'Set it and use the manual "Sync Asset from '
                'Payments" button to retry.'
            ))
            return Asset

        if self.generated_asset_id:
            return self._sync_asset_cost(new_payments)
        return self._create_asset_from_payments(new_payments)

    def _sync_asset_cost(self, new_cost):
        """Overwrite acquisition_cost to match the current
        payments_made. Absolute (not delta), so any prior manual
        edit gets re-anchored on the next payment.
        """
        self.ensure_one()
        asset = self.generated_asset_id
        old_cost = asset.acquisition_cost or 0.0
        if old_cost == new_cost:
            return asset
        asset.sudo().write({'acquisition_cost': new_cost})

        note = _(
            'Asset %(name)s cost synced to match project '
            'payments_made. Previous: %(old)s, new: '
            '%(new)s.',
            name=asset.display_name,
            old=old_cost,
            new=new_cost,
        )
        self.message_post(body=note)
        asset.message_post(body=note)
        return asset

    def _create_asset_from_payments(self, cost):
        """First-payment creation for WIP mode. Marked
        is_under_construction so downstream reporting can
        separate CWIP from in-service assets.
        """
        self.ensure_one()
        Asset = self.env['asset.asset']
        vals = self._prepare_asset_vals(cost, mark_under_construction=True)
        asset = Asset.sudo().create(vals)
        product = self._create_asset_product(cost)
        self.generated_product_id = product.id
        asset.sudo().write({'product_id': product.id})
        self.generated_asset_id = asset.id
        # Reset frozen flag - a fresh asset starts a fresh
        # lifecycle. Handles the "delete asset and re-create"
        # edge case where the flag was left True from a previous
        # WIP cycle.
        self.asset_cost_tracking_frozen = False

        self.message_post(body=_(
            'Asset registry record %(name)s created from '
            'first payment (cost captured: %(cost)s, marked '
            'under construction).',
            name=asset.display_name,
            cost=cost,
        ))
        return asset

    def _freeze_asset_cost_tracking(self, reason=''):
        """Flip the frozen flag; the sync guard bails on it after
        this. Called from write() when a WIP project's sub-status
        transitions to closed. Only chatter side-effects - the
        asset itself is not modified.
        """
        self.ensure_one()
        if self.asset_cost_tracking_frozen:
            return
        self.asset_cost_tracking_frozen = True
        self.message_post(body=_(
            'Asset cost tracking FROZEN for this project '
            '(reason: %(reason)s). Future payments will '
            'not update the asset\'s acquisition cost '
            'automatically.',
            reason=reason,
        ))
        if self.generated_asset_id:
            self.generated_asset_id.message_post(body=_(
                'Cost tracking from source project '
                '%(project)s has been frozen (reason: '
                '%(reason)s). This asset\'s acquisition '
                'cost will no longer be updated from subsequent '
                'project payments.',
                project=self.display_name,
                reason=reason,
            ))

    # ------------------------------------------------------------------
    # Non-WIP path (closure-triggered creation)
    # ------------------------------------------------------------------
    def _create_asset_on_closure(self):
        self.ensure_one()
        Asset = self.env['asset.asset']

        # Cost snapshot at closure: prefer payments_made. Fall back
        # to cost_estimate_total for projects closed without any
        # payments tracked.
        cost = self.payments_made or 0.0
        category_type = (
            self.project_category_id.type
            if self.project_category_id else False
        )
        is_extension_or_expansion = category_type in ('extension', 'expansion')
        missing = []
        if not self.closure_asset_category_id:
            missing.append(_('Asset Category (Registry)'))
        if missing:
            self.message_post(body=_(
                'Asset was NOT created on project closure - '
                'missing on the project: %s. Set them and use '
                'the manual "Create Asset on Closure" button '
                'to retry.'
            ) % ', '.join(missing))
            return Asset

        vals = self._prepare_asset_vals(cost, mark_under_construction=False)

        asset = Asset.sudo().create(vals)
        # Set the guard field FIRST so the re-entrant write() sees the asset
        # already exists and does not recurse into _create_asset_on_closure.
        self.generated_asset_id = asset.id
        product = self._create_asset_product(cost)
        self.write({
            'generated_product_id': product.id,
        })
        asset.sudo().write({'product_id': product.id})

        self.asset_cost_tracking_frozen = False

        self.message_post(body=_(
            'Asset registry record %(name)s created on '
            'project closure (category: %(category)s, '
            'cost: %(cost)s).',
            name=asset.display_name,
            category=self.closure_asset_category_id.display_name,
            cost=cost,
        ))
        _logger.info(
            "[ASSET-CLOSURE] created asset=%s from project=%s "
            "cost=%s",
            asset.id, self.id, cost,
        )
        return asset

    # ------------------------------------------------------------------
    # Shared value preparation - defensive writes only.
    # ------------------------------------------------------------------
    def _prepare_asset_vals(self, cost, mark_under_construction=False):
        self.ensure_one()
        Asset = self.env['asset.asset']
        asset_fields = Asset._fields

        asset_name = (
            self.project_title or self.name or _('Asset from Project')
        )
        today = fields.Date.context_today(self)

        vals = {
            'name': asset_name,
            'category_id': self.closure_asset_category_id.id,
            'acquisition_cost': cost,
        }
        if 'acquisition_date' in asset_fields:
            vals['acquisition_date'] = today
        if 'in_service_date' in asset_fields:
            vals['in_service_date'] = today
        if 'company_id' in asset_fields:
            vals['company_id'] = (
                self.company_id.id
                if self.company_id else self.env.company.id
            )

        for i in range(1, 11):
            fname = 'segment%d' % i
            if fname in asset_fields and fname in self._fields:
                src = getattr(self, fname, False)
                if src:
                    vals[fname] = src.id
        if (
            'segment1' in asset_fields
            and not vals.get('segment1')
            and self.department_id
        ):
            vals['segment1'] = self.department_id.id
        for geo_field in ('province_id', 'district_id',
                          'sub_district_id', 'village_id'):
            if geo_field in asset_fields and geo_field in self._fields:
                src = getattr(self, geo_field, False)
                if src:
                    vals[geo_field] = src.id
        if 'source_project_id' in asset_fields:
            vals['source_project_id'] = self.id

        if mark_under_construction and 'is_under_construction' in asset_fields:
            vals['is_under_construction'] = True

        if 'source' in asset_fields:
            vals['source'] = 'project'

        return vals

    # ------------------------------------------------------------------
    # Manual retry buttons
    # ------------------------------------------------------------------
    def action_sync_asset_from_payments_now(self):
        self.ensure_one()
        if not self.is_wip:
            raise UserError(_(
                'This action is only for WIP projects. Use '
                '"Create Asset on Closure" instead.'
            ))
        if self.asset_cost_tracking_frozen:
            raise UserError(_(
                'Cost tracking has been frozen for this project. '
                'No further sync is possible.'
            ))
        self._sync_asset_from_payments()
        return True

    def action_create_asset_from_closure_now(self):
        self.ensure_one()
        if self.is_wip:
            raise UserError(_(
                'This action is only for non-WIP projects. Use '
                '"Sync Asset from Payments" instead.'
            ))
        if self.generated_asset_id:
            raise UserError(_(
                'An asset has already been created for this '
                'project: %s',
                self.generated_asset_id.display_name,
            ))
        if self.state != 'approved':
            raise UserError(_(
                'The project must be Approved before an asset can '
                'be created.'
            ))
        if self.status_type != 'closed':
            raise UserError(_(
                'The project sub-status must be a Closed status '
                'before an asset can be created.'
            ))
        return self._create_asset_on_closure()

    # ------------------------------------------------------------------
    # Smart-button target
    # ------------------------------------------------------------------
    def action_view_generated_asset(self):
        self.ensure_one()
        if not self.generated_asset_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': _('Generated Asset'),
            'res_model': 'asset.asset',
            'view_mode': 'form',
            'res_id': self.generated_asset_id.id,
            'target': 'current',
        }

    # ------------------------------------------------------------------
    # Maintenance / repair path - links to an ancestor project's
    # asset without touching the asset itself.
    # ------------------------------------------------------------------
    def _link_to_parent_project_asset(self):
        self.ensure_one()
        # The officer picked the asset by hand; deriving it from the
        # parent chain would overwrite - or, with no ancestor asset,
        # silently clear - that choice.
        if self.has_parent_asset:
            return
        parent = self.old_project_id if 'old_project_id' in self._fields else False
        visited = set()
        while parent and parent.id not in visited:
            visited.add(parent.id)
            if parent.generated_asset_id:
                new_asset = parent.generated_asset_id
                # Skip the write if the link already points there
                # (avoids noisy chatter on every unrelated save).
                if self.linked_asset_id == new_asset:
                    return
                old_asset = self.linked_asset_id
                self.linked_asset_id = new_asset.id
                body = (
                    _('Linked to asset %(asset)s from parent '
                      'project %(project)s (category type: '
                      '%(cat_type)s). No new asset was '
                      'created; the parent asset is unchanged.',
                      asset=new_asset.display_name,
                      project=parent.display_name,
                      cat_type=(
                          self.project_category_id.type
                          if self.project_category_id else _('unknown')
                      ))
                    if not old_asset else
                    _('Linked asset updated: %(old)s -> '
                      '%(new)s (parent project now: '
                      '%(project)s). No new asset was created.',
                      old=old_asset.display_name,
                      new=new_asset.display_name,
                      project=parent.display_name)
                )
                self.message_post(body=body)
                return
            parent = (
                parent.old_project_id
                if 'old_project_id' in parent._fields else False
            )

        # No ancestor with an asset. If we HAD a link before, clear
        # it - staying pointed at the old parent's asset would be
        # misleading now that the chain leads elsewhere.
        if self.linked_asset_id:
            old_asset = self.linked_asset_id
            self.linked_asset_id = False
            self.message_post(body=_(
                'Linked asset %(old)s has been cleared - the '
                'new parent project chain does not lead to any '
                'existing asset. Set old_project_id to a project '
                'whose asset should carry this maintenance record.',
                old=old_asset.display_name,
            ))
        else:
            self.message_post(body=_(
                'This project is categorised as maintenance/repair '
                'but no ancestor project (via old_project_id) has a '
                'generated asset to link to. Set old_project_id to '
                'a project whose asset should carry this '
                'maintenance record.'
            ))

    def action_view_linked_asset(self):
        self.ensure_one()
        if not self.linked_asset_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': _('Linked Asset'),
            'res_model': 'asset.asset',
            'view_mode': 'form',
            'res_id': self.linked_asset_id.id,
            'target': 'current',
        }

    def _validate_ifmis_project(self):
        super()._validate_ifmis_project()
        self.ensure_one()
        errors = []

        if not self.closure_asset_category_id:
            errors.append(_("• Asset Category is required."))

        if errors:
            raise UserError(
                _("Please fix the following issues before submitting for approval:\n\n%s") %
                "\n".join(errors)
            )

class ProjectFundingRatio(models.Model):
    _inherit = 'project.funding.ratio'
    _description = 'Project Funding Ratio'

    funding_partner_id = fields.Many2one( 'res.partner', string='Funding Agency')
    no_funding_agency = fields.Boolean(
        related='funding_agency_id.no_funding_agency',
    )

    @api.onchange('funding_agency_id')
    def _onchange_funding_agency_no_partner(self):
        if self.funding_agency_id.no_funding_agency:
            self.funding_partner_id = False