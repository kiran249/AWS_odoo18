from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree


class AssetAsset(models.Model):
    _name = "asset.asset"
    _inherit = ["asset.asset", "tier.validation", "auth.document.mixin"]
    _state_from = ["draft", "pending_approval", "approved"]

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False

    move_history_ids = fields.One2many('history.move', 'asset_id', string="History")
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")

    def _compute_tier_labels(self):
        user = self.env.user

        for record in self:
            reviews = record.review_ids.filtered(lambda r: r.reviewer_id == user)
            tier_def = reviews[:1].definition_id or record.review_ids[:1].definition_id

            if tier_def:
                record.validate_label = tier_def.validate_button_label or "Validate"
                record.reject_label = tier_def.reject_button_label or "Reject"
                record.forward_label = tier_def.forward_button_label or "Forward"
                record.return_label = tier_def.return_button_label or "Return"
            else:
                record.validate_label = "Validate"
                record.reject_label = "Reject"
                record.forward_label = "Forward"
                record.return_label = "Return"

    def _segments_match(self, tier):
        """Override to ignore segments for budgets."""
        return True

    def action_approve(self):
        for rec in self:
            # On tier approval, take the asset live: build the depreciation
            # schedule and activate it (posts the acquisition entry and
            # creates elapsed depreciation drafts). Activation moves the
            # asset to 'running'. The tier review history is stored on the
            # review records, so ending on 'running' does not lose the
            # approval trail.
            if rec.state in ('draft', 'pending_approval'):
                if not rec.is_under_construction:
                    # compute_schedule/activate require draft; the tier flow
                    # may have moved state to pending_approval, so normalise.
                    if rec.state != 'draft':
                        rec.sudo().write({'state': 'draft'})
                    if not rec.depreciation_line_ids:
                        rec.action_compute_schedule()
                    rec.action_activate()
                else:
                    # Under-construction assets are not activated here; they
                    # are capitalised separately. Just mark approved.
                    rec.sudo().write({'state': 'approved'})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['approved', 'pending_approval']:
                raise UserError(_("Only Asset in 'Approved' or 'Pending Approval' state can be reset to draft."))
            rec.sudo().write({'state': 'draft'})
        return True
    

    # Field groups per detail_type, used by action_validate_details.
    _DETAIL_FIELDS = {
        'building': [
            'building_description', 'building_address',
            'building_size', 'building_number_of_floors',
        ],
        'equipment': [
            'equipment_description', 'equipment_make', 'equipment_model',
        ],
        'vehicle': [
            'vehicle_category', 'vehicle_make', 'vehicle_model',
            'vehicle_plate_number',
        ],
        'computer': [
            'computer_description', 'computer_make', 'computer_model',
            'computer_ownership_details',
        ],
        'land': [
            'land_value', 'land_address', 'land_use_description',
        ],
        'heritage': [
            'heritage_description', 'heritage_location',
            'heritage_condition', 'heritage_custodian_department',
            'heritage_legal_basis',
        ],
        'software_license': [
            'software_license_name', 'software_license_vendor',
            'software_license_version', 'software_license_seats',
            'software_license_key_reference',
            'software_license_expiry_date',
            'software_license_acquisition_cost',
        ],
        'spectrum_right': [
            'spectrum_band', 'spectrum_frequency_range',
            'spectrum_license_number', 'spectrum_issuing_authority',
            'spectrum_license_period', 'spectrum_assigned_cost',
        ],
    }

    def action_validate_details(self):
        for rec in self:
            detail_fields = rec._DETAIL_FIELDS.get(rec.detail_type or '', [])
            missing = [
                rec._fields[f].string
                for f in detail_fields
                if rec[f] in (False, None, '')
            ]
            if missing:
                raise UserError(_(
                    'Please complete the Category Details before submitting: %s'
                ) % ', '.join(missing))
        return True








