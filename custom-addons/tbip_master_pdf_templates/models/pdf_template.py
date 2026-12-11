from odoo import models, fields, api


class PdfTemplate(models.Model):
    """Reusable master PDF template, one (or more) per target model.

    Instead of authoring the HTML body with dynamic placeholders on every
    individual record, a template is authored once here and selected on the
    record via the m2o added by ``pdf.template.mixin``. The stored ``body_html``
    carries the same placeholder syntax the report modules already understand
    ({{object.field}}, <t t-out="object.field"></t>, <t t-field="object.field"/>
    and any annex placeholders like {{object.orderlines_content}}).
    """

    _name = 'pdf.template'
    _description = 'PDF Report Template'
    _order = 'model_id, sequence, name'

    name = fields.Char(string='Template Name', required=True, translate=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)

    model_id = fields.Many2one(
        'ir.model', string='Applies To', required=True, ondelete='cascade',
        help='The model whose records this template can be applied to. The '
             'template selector on that model lists only templates for it.')
    model_name = fields.Char(
        string='Model Name', related='model_id.model', store=True, index=True,
        help='Technical name of the target model (e.g. sale.order). Used to '
             'match templates to the record being printed.')

    body_html = fields.Html(
        string='Template Body', sanitize=False, translate=True,
        help='Author the PDF layout here using placeholders like '
             '{{object.field_name}}, <t t-out="object.field_name"></t>, '
             'or <t t-field="object.field_name"/>. Report-specific annex '
             'placeholders (e.g. {{object.orderlines_content}}) are resolved '
             'by the report module that consumes this template.')

    note = fields.Text(
        string='Internal Note',
        help='Optional description of when to use this template. Not printed.')

    _sql_constraints = [
        ('name_model_uniq', 'unique(name, model_id)',
         'A template with this name already exists for this model.'),
    ]

    @api.depends('name', 'model_id')
    def _compute_display_name(self):
        for rec in self:
            if rec.model_id:
                rec.display_name = '%s (%s)' % (
                    rec.name or '', rec.model_id.model)
            else:
                rec.display_name = rec.name or ''
