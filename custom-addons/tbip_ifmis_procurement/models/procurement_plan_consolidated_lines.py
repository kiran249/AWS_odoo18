from odoo import models, fields, api, _
from odoo.exceptions import UserError
from lxml import etree
from markupsafe import Markup
import json

class ProcurementPlanConsolidatedLines(models.Model):
    _name = "procurement.plan.consolidated.lines"
    _description = "Procurement Plan Consolidated Lines"
    
    
    
    
    sequence=fields.Integer(string="Sequence")
    plan_id=fields.Many2one('procurement.plan',string="Procurement Plan", ondelete='cascade')
    segment1 = fields.Many2one('account.analytic.account')
    fiscal_year_id=fields.Many2one('account.fiscal.year',string="Fiscal Year")
    category = fields.Selection(
        selection=[
            ('consu', 'Goods'),
            ('service', 'Service'),
            ('works', 'Works'),
        ],
        string="Procurement Category"
    )
    categ_id = fields.Many2one("product.category",string="Procurement Sub-Category")
    description = fields.Text(string="Description")
    currency_id = fields.Many2one("res.currency", string="Currency",default=lambda self: self.env.company.currency_id.id)
    estimated_amounts = fields.Monetary(string="Estimated Amount", currency_field='currency_id')
    procurement_plan_consolidated_id = fields.Many2one(
        'procurement.plan.consolidated',
        string='Consolidated Plan',
        ondelete='cascade',   # ← deletes lines automatically when parent is deleted
    )
    plan_line_id=fields.Many2one('procurement.plan.line',string="Line ID")
    state=fields.Selection(related="plan_id.state",store=True)
    sub_status=fields.Many2one(related="plan_id.sub_status_id",store=True)
    consolidated_line_id=fields.Char(string="Consolidated Item Line ID",copy=False)


    was_returned = fields.Boolean(
        string='Was Previously Returned',
        default=False,
    )
    is_updated = fields.Boolean(
        string='Recently Updated',
        default=False,
    )

    state = fields.Selection(
        related='plan_id.state',
        string='Status',
        store=True,
    )
    

    rejection_reason = fields.Text(string='Return Reason')
    reviewed_by = fields.Many2one('res.users', string='Reviewed By', readonly=True)
    reviewed_date = fields.Datetime(string='Reviewed On', readonly=True)

    @api.depends('state')
    def _compute_check_consolidated_state(self):
        consolidated_plans = self.mapped('procurement_plan_consolidated_id')
        for consolidated in consolidated_plans:
            lines = consolidated.consolidated_line_ids
            states = lines.mapped('plan_id.state')

            if not states:
                continue

            if all(s == 'approved' for s in states):
                consolidated.write({'state': 'approved'})
            elif any(s == 'pending_approval' for s in states):
                consolidated.write({'state': 'in_review'})
            else:
                consolidated.write({'state': 'in_review'})


    def _generate_consolidated_line_id(self):
        for rec in self:
            if rec.procurement_plan_consolidated_id and rec.sequence:
                rec.consolidated_line_id = f"{rec.procurement_plan_consolidated_id.name} - {rec.sequence}"
        return True

    # def action_approve_line(self):
    #     self.ensure_one()
    #     self.write({
    #         'state': 'approved',
    #         'reviewed_by': self.env.user.id,
    #         'reviewed_date': fields.Datetime.now(),
    #     })
    #     self._generate_consolidated_line_id()
    #     self.plan_id.write({'state':'approved'})
    #     self.procurement_plan_consolidated_id._check_all_lines_approved()

    # def action_return_line(self):
    #     self.ensure_one()
    #     # Open a wizard to capture return reason
    #     return {
    #         'type': 'ir.actions.act_window',
    #         'res_model': 'consolidated.line.return.wizard',
    #         'view_mode': 'form',
    #         'target': 'new',
    #         'context': {'default_line_id': self.id},
    #     }
    
    def action_review_plan(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Procurement Plan',
            'res_model': 'procurement.plan',
            'res_id': self.plan_id.id,  # ← opens the specific plan linked to this line
            'view_mode': 'form',
            'views': [(self.env.ref('tbip_ifmis_procurement.view_procurement_plan_form').id, 'form')],
            'target': 'new',  # ← opens in a dialog/popup
        }
    
    
    def action_view_lines(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Plan Lines',
            'res_model': 'procurement.plan.line',
            'view_mode': 'list,form',
            'views': [
                (self.env.ref('tbip_ifmis_procurement.view_procurement_plan_line_list_in_consolidated_view').id, 'list'),
                (False, 'form'),  # False = use default form view
                ],
            'domain': [('plan_id', '=', self.plan_id.id)],
            'target': 'new',
        }

    
    def _notify_return(self):
        self.ensure_one()  # ← ensures self is a single record, not a list
        plan = self.plan_id
        procurement_plan_consolidated = self.procurement_plan_consolidated_id
        target_user = plan.create_uid
        target_partner = target_user.partner_id
        partner_id = plan.create_uid.partner_id  # now returns a single record

        plan.message_subscribe(partner_ids=[partner_id.id])

        # plan.message_post(
        #     body=Markup(
        #         "The procurement plan <b>%s</b> was returned from consolidated review.<br/>"
        #         "<b>Reason:</b> %s"
        #     ) % (plan.name, self.rejection_reason),
        #     partner_ids=[partner_id.id],
        #     message_type='comment',
        #     subtype_xmlid='mail.mt_comment',
        #     author_id=self.env.user.partner_id.id,
        # )


        # plan.activity_schedule(
        #     'mail.mail_activity_data_todo',
        #     summary=_('Plan Returned for Correction'),
        #     note=Markup("<b>Reason:</b> %s") % self.rejection_reason,
        #     user_id=plan.create_uid.id,
        # )

        # channel = self.env['mail.channel'].search([
        #     ('channel_type', '=', 'chat'),
        #     ('channel_partner_ids', 'in', plan.create_uid.partner_id.id)
        # ], limit=1)

        # channel.message_post(
        #     body=_("Procurement plan %s was returned.") % plan.name,
        #     message_type='comment',
        # )

        # Create the message
        message = self.env['mail.message'].sudo().create({
            'message_type': 'comment',
            'subtype_id': self.env.ref('mail.mt_comment').id,
            'body': Markup(
                "The procurement plan <b>%s</b> was returned from consolidated review.<br/>"
                "<b>Reason:</b> %s"
            ) % (plan.name, self.rejection_reason),
            'res_id': plan.id,
            'model': plan._name,
            'author_id': self.env.user.partner_id.id,
            'partner_ids': [(4, target_partner.id)],
        })

        self.env['mail.notification'].sudo().create({
        'mail_message_id': message.id,
        'res_partner_id': target_partner.id,
        'notification_type': 'inbox',
        'notification_status': 'ready',})

        procurement_plan_consolidated.write({'state': 'in_review'})
        plan.write({'state': 'pending_approval'})
    
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        form_meta = res['views'].get('form')
        if not form_meta:
            return res

        arch_str = form_meta.get('arch')
        if not arch_str:
            return res

        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res

        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids

        for node in arch.xpath("//field[@name='segment1']"):

            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', 'segment1')],
                limit=1
            )
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")

                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}

                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or "Segment")

            allowed_values = getattr(
                user,
                'allowed_segment1_ids',
                self.env['account.analytic.account']
            )
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set(
                    "domain",
                    f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]"
                )
            else:
                node.set(
                    "domain",
                    f"[('plan_id','=',{plan.id}),('block_entries','=',False)]"
                )

        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res
    
    
    def action_open_plan_line(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'procurement.plan.line',
            'res_id': self.plan_line_id.id,
            'view_mode': 'form',
            'target': 'current',
        }
    
    def unlink(self):
        # Capture parent consolidated plans before deletion
        consolidated_plans = self.mapped('procurement_plan_consolidated_id')
        res = super().unlink()
        # Recompute state on parents after deletion
        for consolidated in consolidated_plans:
            consolidated._check_all_lines_approved()
        return res



class ConsolidatedLineReturnWizard(models.TransientModel):
    _name = 'consolidated.line.return.wizard'

    line_id = fields.Many2one('procurement.plan.consolidated.lines')
    reason = fields.Text(string='Reason for Return', required=True)
    plan_id = fields.Many2one(
        related='line_id.plan_id',
        string='Procurement Plan',
        readonly=True,
    )

    # def action_confirm_return(self):
    #     self.ensure_one()
    #     self.line_id.write({
    #         'state': 'returned',
    #         'was_returned': True,  # ← set flag here
    #         'rejection_reason': self.reason,
    #         'reviewed_by': self.env.user.id,
    #         'reviewed_date': fields.Datetime.now(),
    #     })
    #     # Notify the originating department/user
    #     self.line_id._notify_return()
    
    