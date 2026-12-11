# -*- coding: utf-8 -*-
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError
from odoo.tools.safe_eval import safe_eval
from datetime import date, datetime
import logging
from dateutil import parser as date_parser

_logger = logging.getLogger(__name__)


class BusinessValidation(models.Model):
    _name = "business.validation"
    _description = "Business Validation"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _rec_name = "t_name"

    t_name = fields.Char(required=True, tracking=True, string="Name", translate=True)
    t_code = fields.Char(string="Code", tracking=True,)
    t_model_id = fields.Many2one("ir.model", string="Model", required=True, ondelete="cascade")
    t_model_name = fields.Char(related="t_model_id.model", string="Model Name", store=True)
    t_group_id = fields.Many2one('business.validation.group', string="Group")

    t_on_create = fields.Boolean(string="Create", tracking=True)
    t_on_update = fields.Boolean(string="Update", tracking=True)
    t_on_delete = fields.Boolean(string="Delete", tracking=True)
    t_active = fields.Boolean(string="Active", default=True, tracking=True)

    t_valid_from = fields.Date(string="Valid From")
    t_valid_to = fields.Date(string="Valid To")

    t_domain = fields.Text(string="Apply To Records (Domain)")

    # Validation Type Selection
    t_validation_type = fields.Selection([
        ('unique', 'Unique Value Check'),
        ('required', 'Required Field Check'),
        ('comparison', 'Field Comparison'),
        ('date_range', 'Date Range Check'),
        ('pattern', 'Pattern/Format Check'),
        ('custom', 'Custom Python Expression'),
    ], string="Validation Type", required=True, default='unique')

    # Unique Value Check
    t_unique_field_ids = fields.Many2many(
        "ir.model.fields",
        "business_validation_unique_field_rel",
        "validation_id",
        "field_id",
        string="Fields to Check for Uniqueness",
        domain="[('model_id', '=', t_model_id), ('store', '=', True)]"
    )
    t_unique_scope = fields.Selection([
        ('global', 'Global (All Records)'),
        ('domain', 'Within Domain'),
    ], string="Uniqueness Scope", default='global')

    # Required Field Check
    t_required_field_ids = fields.Many2many(
        "ir.model.fields",
        "business_validation_required_field_rel",
        "validation_id",
        "field_id",
        string="Required Fields",
        domain="[('model_id', '=', t_model_id)]"
    )

    # Field Comparison
    t_comparison_field1_id = fields.Many2one(
        "ir.model.fields",
        string="First Field",
        domain="[('model_id', '=', t_model_id), ('store', '=', True)]"
    )
    t_comparison_operator = fields.Selection([
        ('=', 'Equal to'),
        ('!=', 'Not equal to'),
        ('>', 'Greater than'),
        ('>=', 'Greater than or equal'),
        ('<', 'Less than'),
        ('<=', 'Less than or equal'),
    ], string="Operator", default='>')
    t_comparison_field2_id = fields.Many2one(
        "ir.model.fields",
        string="Second Field",
        domain="[('model_id', '=', t_model_id), ('store', '=', True)]"
    )
    t_comparison_value = fields.Char(string="Or Compare to Value")

    # Date Range Check
    t_date_field_id = fields.Many2one(
        "ir.model.fields",
        string="Date Field",
        domain="[('model_id', '=', t_model_id), ('ttype', 'in', ['date', 'datetime'])]"
    )
    t_date_check_type = fields.Selection([
        ('past', 'Must be in the past'),
        ('future', 'Must be in the future'),
        ('range', 'Must be within date range'),
    ], string="Date Check Type")
    t_date_from = fields.Date(string="From Date")
    t_date_to = fields.Date(string="To Date")

    # Pattern Check
    t_pattern_field_id = fields.Many2one(
        "ir.model.fields",
        string="Field to Validate",
        domain="[('model_id', '=', t_model_id), ('ttype', 'in', ['char', 'text'])]"
    )
    t_pattern_type = fields.Selection([
        ('email', 'Email Format'),
        ('phone', 'Phone Number'),
        ('url', 'URL Format'),
        ('regex', 'Custom Regular Expression'),
        ('length', 'Length Check'),
    ], string="Pattern Type")
    t_pattern_regex = fields.Char(string="Regular Expression")
    t_length_min = fields.Integer(string="Minimum Length")
    t_length_max = fields.Integer(string="Maximum Length")

    # Custom Python Expression
    t_trigger_condition = fields.Text(
        string="Custom Python Expression",
        help="Return True to FAIL validation. Available: record, vals, env, datetime, date"
    )

    # Trigger fields
    t_trigger_field_ids = fields.Many2many(
        "ir.model.fields",
        "business_validation_trigger_field_rel",
        "validation_id",
        "field_id",
        string="Trigger Fields",
        domain="[('model_id', '=', t_model_id)]"
    )

    t_message = fields.Text(string="Error Message", required=True,translate=True)
    t_raise_exception = fields.Boolean(string="Block Operation", default=True)

    def _is_validation_active(self):
        """Check if validation is active and within valid date range"""
        self.ensure_one()
        if not self.t_active:
            return False
        
        today = date.today()
        if self.t_valid_from and today < self.t_valid_from:
            return False
        if self.t_valid_to and today > self.t_valid_to:
            return False
        
        return True

    def _check_domain(self, records):
        """Filter records that match the domain"""
        if not self.t_domain:
            return records
        
        try:
            domain = safe_eval(self.t_domain or "[]")
            return records.filtered_domain(domain)
        except Exception as e:
            _logger.error(f'Error evaluating domain for validation {self.t_code}: {str(e)}')
            return self.env[self.t_model_name]

    def _get_field_value(self, record, field_name, vals=None):
        """Get field value - from vals if available, otherwise from record"""

        print("_get_field_valuevals------------------------", vals)
        if vals and field_name in vals:
            return vals[field_name]
        return record[field_name] if record else None

    def _get_record_id(self, record):
        """Get real record ID"""
        if not record or not hasattr(record, 'id'):
            return None
        if isinstance(record.id, int):
            return record.id
        if hasattr(record.id, 'origin') and isinstance(record.id.origin, int):
            return record.id.origin
        return None

    def _validate_unique(self, record, vals=None):
        """Check uniqueness"""
        if not self.t_unique_field_ids:
            return (False, None)
        
        domain = []
        for field in self.t_unique_field_ids:
            field_value = self._get_field_value(record, field.name, vals)
            
            if not field_value:
                return (False, None)
            
            domain.append((field.name, '=', field_value))
        
        if not domain:
            return (False, None)
        
        record_id = self._get_record_id(record)
        if record_id:
            domain.append(('id', '!=', record_id))
        
        if self.t_unique_scope == 'domain' and self.t_domain:
            try:
                scope_domain = safe_eval(self.t_domain or "[]")
                domain.extend(scope_domain)
            except:
                pass
        
        duplicate = self.env[self.t_model_name].sudo().search(domain, limit=1)
        
        if duplicate:
            return (True, duplicate)
        return (False, None)

    def _validate_required(self, record, vals=None):
        """Check required fields"""
        if not self.t_required_field_ids:
            return (False, [])
        
        missing_fields = []
        for field in self.t_required_field_ids:
            field_value = self._get_field_value(record, field.name, vals)
            if not field_value:
                missing_fields.append(field.field_description or field.name)
        
        if missing_fields:
            return (True, missing_fields)
        return (False, [])

    def _validate_comparison(self, record, vals=None):
        """Check field comparison"""
        if not self.t_comparison_field1_id:
            return (False, None)
        
        field1_value = self._get_field_value(record, self.t_comparison_field1_id.name, vals)
        
        if self.t_comparison_field2_id:
            field2_value = self._get_field_value(record, self.t_comparison_field2_id.name, vals)
        elif self.t_comparison_value:
            field2_value = self._convert_value(self.t_comparison_value, self.t_comparison_field1_id.ttype)
        else:
            return (False, None)
        
        operator = self.t_comparison_operator or '='
        try:
            if operator == '=' and not (field1_value == field2_value):
                return (True, None)
            elif operator == '!=' and not (field1_value != field2_value):
                return (True, None)
            elif operator == '>' and not (field1_value > field2_value):
                return (True, None)
            elif operator == '>=' and not (field1_value >= field2_value):
                return (True, None)
            elif operator == '<' and not (field1_value < field2_value):
                return (True, None)
            elif operator == '<=' and not (field1_value <= field2_value):
                return (True, None)
        except:
            return (False, None)
        
        return (False, None)

    # def _validate_date_range(self, record, vals=None):
    #     """Check date range"""
    #     if not self.t_date_field_id:
    #         return (False, None)
        
    #     date_value = self._get_field_value(record, self.t_date_field_id.name, vals)
    #     if not date_value:
    #         return (False, None)
        
    #     if isinstance(date_value, datetime):
    #         date_value = date_value.date()
        
    #     today = date.today()
        
    #     if self.t_date_check_type == 'past' and date_value >= today:
    #         return (True, None)
    #     elif self.t_date_check_type == 'future' and date_value <= today:
    #         return (True, None)
    #     elif self.t_date_check_type == 'range':
    #         if self.t_date_from and date_value < self.t_date_from:
    #             return (True, None)
    #         if self.t_date_to and date_value > self.t_date_to:
    #             return (True, None)
        
    #     return (False, None)

    def _validate_date_range(self, record, vals=None):
        """Check date range"""
        if not self.t_date_field_id:
            return (False, None)

        date_value = self._get_field_value(record, self.t_date_field_id.name, vals)
        if not date_value:
            return (False, None)

        # Normalize to date
        if isinstance(date_value, datetime):
            date_value = date_value.date()
        elif isinstance(date_value, str):
            try:
                date_value = fields.Date.from_string(date_value)
            except Exception:
                try:
                    date_value = datetime.fromisoformat(date_value).date()
                except Exception:
                    return (False, None)

        # safety: if still not date, bail out
        if not isinstance(date_value, date):
            return (False, None)

        t_from = self.t_date_from
        t_to = self.t_date_to
        if isinstance(t_from, datetime):
            t_from = t_from.date()
        if isinstance(t_to, datetime):
            t_to = t_to.date()

        today = date.today()

        if self.t_date_check_type == 'past':
            if date_value > today:
                return (True, None)

        elif self.t_date_check_type == 'future':
            if date_value < today:
                return (True, None)

        elif self.t_date_check_type == 'range':
            if t_from and date_value < t_from:
                return (True, None)
            if t_to and date_value > t_to:
                return (True, None)

        return (False, None)

    def _validate_pattern(self, record, vals=None):
        """Check pattern"""
        if not self.t_pattern_field_id:
            return (False, None)
        
        field_value = self._get_field_value(record, self.t_pattern_field_id.name, vals)
        if not field_value:
            return (False, None)
        
        import re
        
        if self.t_pattern_type == 'email':
            pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
            if not re.match(pattern, field_value):
                return (True, None)
        elif self.t_pattern_type == 'phone':
            cleaned = re.sub(r'[\s\-\(\)]', '', field_value)
            pattern = r'^\+?[0-9]{10,15}$'
            if not re.match(pattern, cleaned):
                return (True, None)
        elif self.t_pattern_type == 'url':
            pattern = r'^https?://[^\s]+$'
            if not re.match(pattern, field_value):
                return (True, None)
        elif self.t_pattern_type == 'regex' and self.t_pattern_regex:
            try:
                if not re.match(self.t_pattern_regex, field_value):
                    return (True, None)
            except:
                return (False, None)
        elif self.t_pattern_type == 'length':
            length = len(field_value)
            if self.t_length_min and length < self.t_length_min:
                return (True, None)
            if self.t_length_max and length > self.t_length_max:
                return (True, None)
        
        return (False, None)

    def _validate_custom(self, record, vals=None):
        """Evaluate custom expression"""
        if not self.t_trigger_condition:
            return (False, None)
        
        try:
            from odoo.tools import safe_eval as se_module
            
            eval_context = {
                'record': record,
                'vals': vals or {},
                'env': self.env,
                'datetime': se_module.datetime,
                'date': date,
                'uid': self.env.uid,
                'user': self.env.user,
            }
            
            result = safe_eval(self.t_trigger_condition, eval_context)
            return (bool(result), None)
        except Exception as e:
            _logger.error(f'Custom expression error in {self.t_code}: {str(e)}')
            return (False, None)

    def _convert_value(self, value, field_type):
        """Convert string to appropriate type"""
        try:
            if field_type in ['integer', 'float', 'monetary']:
                return float(value)
            elif field_type == 'boolean':
                return value.lower() in ['true', '1', 'yes']
            elif field_type == 'date':
                return datetime.strptime(value, '%Y-%m-%d').date()
            elif field_type == 'datetime':
                return datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
        except:
            pass
        return value

    def _evaluate_validation(self, record, vals=None):
        """Main validation - returns (is_failed, details)"""
        if self.t_validation_type == 'unique':
            return self._validate_unique(record, vals)
        elif self.t_validation_type == 'required':
            is_failed, missing = self._validate_required(record, vals)
            return (is_failed, {'missing_fields': missing} if is_failed else None)
        elif self.t_validation_type == 'comparison':
            return self._validate_comparison(record, vals)
        elif self.t_validation_type == 'date_range':
            return self._validate_date_range(record, vals)
        elif self.t_validation_type == 'pattern':
            return self._validate_pattern(record, vals)
        elif self.t_validation_type == 'custom':
            return self._validate_custom(record, vals)
        
        return (False, None)

    def _format_error_message(self, record, details):
        """Format error message"""
        message = self.t_message or "Validation failed"
        
        if self.t_validation_type == 'unique' and details and hasattr(details, 'display_name'):
            message += f"\n\nDuplicate found: {details.display_name} (ID: {details.id})"
        
        if self.t_code:
            message = f"[{self.t_code}] {message}"
        
        return message

    def check_validation(self, records, operation='write', vals=None):
        """Execute validation - called from base model"""
        self.ensure_one()
        
        if not self._is_validation_active():
            return
        
        # Check operation type
        if operation == 'create' and not self.t_on_create:
            return
        elif operation == 'write' and not self.t_on_update:
            return
        elif operation == 'unlink' and not self.t_on_delete:
            return
        
        # Filter by domain
        filtered_records = self._check_domain(records)
        if not filtered_records:
            return
        
        # Check each record
        failed_records = []
        for record in filtered_records:
            is_failed, details = self._evaluate_validation(record, vals)
            if is_failed:
                failed_records.append((record, details))
        
        # Raise error if failed
        if failed_records:
            first_record, first_details = failed_records[0]
            message = self._format_error_message(first_record, first_details)
            
            if self.t_raise_exception:
                raise ValidationError(message)
            else:
                _logger.warning(f'Validation warning: {message}')

    # @api.model
    # def get_validations_for_model(self, model_name, operation='write'):
    #     """Get active validations for model"""
    #     domain = [
    #         ('t_model_name', '=', model_name),
    #         ('t_active', '=', True),
    #     ]
        
    #     if operation == 'create':
    #         domain.append(('t_on_create', '=', True))
    #     elif operation == 'write':
    #         domain.append(('t_on_update', '=', True))
    #     elif operation == 'unlink':
    #         domain.append(('t_on_delete', '=', True))
        
    #     print("self----------------------",self.t_name)
    #     print("domain --------------------",domain)
    #     return self.search(domain)

    @api.model
    def get_validations_for_model(self, model_name, operation='write'):
        model = self.env['ir.model']._get(model_name)
        if not model:
            return self.env['business.validation']

        domain = [
            ('t_model_id', '=', model.id),
            ('t_active', '=', True),
        ]

        if operation == 'create':
            domain.append(('t_on_create', '=', True))
        elif operation == 'write':
            domain.append(('t_on_update', '=', True))
        elif operation == 'unlink':
            domain.append(('t_on_delete', '=', True))

        return self.search(domain)

class BusinessValidationGroup(models.Model):
    _name = 'business.validation.group'
    _description = 'Business Validation Group'

    name = fields.Char(string='Name')
