from odoo import models, api
import logging

_logger = logging.getLogger(__name__)
from odoo.exceptions import ValidationError


class BaseModelExtension(models.AbstractModel):
    """Extend all models with validation support"""
    _inherit = 'base'

    @api.model_create_multi
    def create(self, vals_list):
        """Override create"""
        # IMPORTANT: Skip validation check during validation model operations
        if self._name == 'business.validation' or self._context.get('skip_business_validation'):
            return super(BaseModelExtension, self).create(vals_list)

        # Suppress UPDATE validations during the create flow.
        # Odoo frequently fires write() calls as part of create() (e.g. for
        # mail.thread tracking, stored related/computed fields, inverse FKs on
        # one2many lines, _inherits parent writes, etc.). Those writes are not
        # user-driven updates and must not trigger update-only business rules.
        # Create validations are still executed below.
        self_in_create = self.with_context(_skip_update_validation_in_create=True)

        # Create records first (post-create writes inside super() will see the flag)
        records = super(BaseModelExtension, self_in_create).create(vals_list)

        # Get validations
        validations = self.env['business.validation'].sudo().with_context(skip_business_validation=True).get_validations_for_model(self._name, 'create')

        if validations:
            # Get all fields from vals_list
            all_fields = set()
            for vals in vals_list:
                all_fields.update(vals.keys())

            # Filter by trigger fields
            for validation in validations:
                if validation.t_trigger_field_ids:
                    trigger_names = set(validation.t_trigger_field_ids.mapped('name'))
                    if not (all_fields & trigger_names):
                        continue

                # Check validation
                try:
                    # For create, pass the first vals dict
                    validation.sudo().with_context(skip_business_validation=True).check_validation(
                        records, 'create', vals_list[0] if vals_list else None
                    )
                except ValidationError:
                    # Delete created records on validation failure
                    records.sudo().with_context(skip_business_validation=True).unlink()
                    raise

        return records

    def write(self, vals):
        """Override write"""
        # IMPORTANT: Skip validation check during validation model operations
        if self._name == 'business.validation' or self._context.get('skip_business_validation'):
            return super(BaseModelExtension, self).write(vals)

        # If this write is being fired as part of a create() flow (post-create
        # bookkeeping writes by the ORM), skip UPDATE validations. The user did
        # not perform an update -- Odoo did, internally -- and update-only rules
        # must not fire here. The actual write must still happen so the ORM
        # remains consistent.
        if self._context.get('_skip_update_validation_in_create'):
            return super(BaseModelExtension, self).write(vals)

        # Get validations
        validations = self.env['business.validation'].sudo().with_context(skip_business_validation=True).get_validations_for_model(self._name, 'write')

        if validations:
            field_names = set(vals.keys())

            # Check each validation
            for validation in validations:
                if validation.t_trigger_field_ids:
                    trigger_names = set(validation.t_trigger_field_ids.mapped('name'))
                    if not (field_names & trigger_names):
                        continue

                # Run validation BEFORE write
                validation.sudo().with_context(skip_business_validation=True).check_validation(
                    self, 'write', vals
                )

        # Perform the actual write
        return super(BaseModelExtension, self).write(vals)

    def unlink(self):
        """Override unlink"""
        # IMPORTANT: Skip validation check during validation model operations
        if self._name == 'business.validation' or self._context.get('skip_business_validation'):
            return super(BaseModelExtension, self).unlink()

        # Get validations
        validations = self.env['business.validation'].sudo().with_context(skip_business_validation=True).get_validations_for_model(self._name, 'unlink')

        if validations:
            for validation in validations:
                validation.sudo().with_context(skip_business_validation=True).check_validation(
                    self, 'unlink'
                )

        return super(BaseModelExtension, self).unlink()
