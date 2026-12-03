import logging
import json
import datetime

from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

class ActivityStage(models.Model):
    _name = 'todo.mail.activity.stage'
    _description = 'activity stage'
    _order = 'sequence asc'

    name = fields.Char('Name')
    sequence = fields.Integer('Sequence Number')

class ActivityTodo(models.Model):
    _name = 'todo.activity'
    _description = 'my todo task'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'read_state desc,create_date desc,date_deadline asc'
    _rec_name = 'title_display'

    title = fields.Char(required=True)
    summary = fields.Char()
    description = fields.Char()
    title_display = fields.Char(compute='_compute_title_display', store=True)
    sequence = fields.Integer('Sequence')
    stage_id = fields.Many2one('todo.mail.activity.stage')
    color = fields.Integer(string='Color Index')
    view_id = fields.Integer('view_id')
    send_user_id = fields.Many2one('res.users', default=lambda self: self.env.user)
    read_state = fields.Selection([("unread", "unread"), ("read", "read")],  default='unread')
    todo_state = fields.Selection([('todo', 'todo'), ('complete', 'complete')],  default='todo', copy=False)
    menu_id = fields.Many2one('ir.ui.menu', string='menu_id')
    context = fields.Char()
    image = fields.Image(related='menu_id.web_icon_data', string='icon')
    user_ids = fields.Many2many('res.users')
    executor = fields.Many2one('res.users', string='Executor', copy=False)
    date_deadline = fields.Datetime(string='deadline')
    is_complete = fields.Boolean(default=False)
    res_model = fields.Char(index=True, related='res_model_id.model', store=True)
    res_model_id = fields.Many2one('ir.model', 'Model')
    res_id = fields.Many2oneReference(index=True, required=True, model_field='res_model')
    source = fields.Char()
    background_color = fields.Char(compute='_compute_background_color')
    real_model = fields.Char()
    real_id = fields.Integer()
    active = fields.Boolean('Active', default=True)
    note_type = fields.Selection([('one', 'Review comments'), ('many', 'Countersign opinion'), ('add', 'Additional comments')], default='one')
    trans_id = fields.Integer()
    node_id = fields.Integer()
    notes = fields.Text(copy=False)

    def write(self, values):
        res = super(ActivityTodo, self).write(values)
        return res

    @api.model_create_multi
    def create(self, vals):
        result = super(ActivityTodo, self).create(vals)
        if not result.title_display:
            self._compute_title_display()
        return result

    @api.depends('read_state')
    def _compute_background_color(self):
        for record in self:
            if record.read_state == 'read':
                record.background_color = '0'
            else:
                record.background_color = ''

    @api.depends('title', 'summary', 'description')
    def _compute_title_display(self):
        for record in self:
            displays = []
            if record.summary:
                displays.append(record.summary)
            if record.description:
                displays.insert(0, record.description)
            elif record.title:
                displays.insert(0, record.title)
            record.title_display = '-'.join(displays)

    #@api.model
    #def read_group(self, domain, fields, groupby, offset=0, limit=None, orderby=False, lazy=True):
    #    groups = []
    #    stages = self.env['todo.mail.activity.stage']
    #    stages = stages.search([])
    #    if stages:
    #        for stage in stages:
    #            stageid = stage.id
    #            domains = [("stage_id", "=", stageid)] + domain
    #            stagename = stage.name
    #            stage_id_count = self.search_count(domains)
    #            group = {
    #                '__domain': domains,
    #                'stage_id': (stageid, stagename),
    #                'stage_id_count': stage_id_count,
    #                'color': False,
    #            }
    #            groups.append(group)
    #    return groups

    def btn_view_detail(self):
        self.ensure_one()
        action = {
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": self.real_model,
            "res_id": self.real_id,
            "view_id": self.view_id,
        }
        
        if self.env.user in self.user_ids:
            self.read_state = 'read'

        if self.context:
            context = json.loads(self.context)
            context.update({'workflow_todo_id': self.id})
            context.update({'active_model': self.real_model})
            context.update({'active_id': self.real_id})
            context.update({'trans_id': self.trans_id})
            context.pop('lang')
            if self.real_model != self.res_model:
                context.pop('x_workflow_vstate')
            action.update({'context': context})
        return action

    def btn_complete(self):
        self.todo_state = 'complete'
        action = self.env.ref('just_todo.action_hn_todo_activity_todo').read()[0]
        action.update({'target': 'main'})
        return action

    def compute_coordination_source(self, res_modelId, resId):
        res_model_id = self.env['ir.model'].sudo().browse(res_modelId)
        res_model = res_model_id.model
        Source = self.env[res_model]
        source_id = Source.browse(resId)
        try:
            source = source_id.name
        except:
            source = ''
        return source

    # Use the new interface to initiate todo (recommended)
    # Duplicate todos will not be created
    def add_todo(self,
                 record_id,
                 date_deadline,
                 user_ids,
                 title,
                 summary,
                 view_id,
                 stage,
                 menu_id,
                 real_model,
                 real_id,
                 context=False,
                 note_type='one',
                 trans_id=False,
                 node_id=False,
                 ):
        '''
        param:
            res_modelId: Target model id,
            resId: Target record id,
            date_deadline: Deadline date,
            userIds: Assign to users [id],
            title: Opportunity name,
            summary: Task description,
            viewId: Target view id,
            stageId: Target stage id
                {
                    'stage_coordination': 'Coordination',
                    'stage_contract': 'Contract',
                    'stage_cost': 'Cost Accrual',
                    'stage_deliver_purchase': 'Delivery and Purchase',
                    'stage_contract_decompose': 'Contract Execution'
                    'stage_bill': 'Invoicing',
                    'stage_pay_back': 'Payment Collection'
                },
            menuId: Target menu id for icon,
            description: For coordination use,
            real_model: Real source model name (self._name), different from res_modelId for model id to enter through execution,
            real_id: Real source model id (self.id), different from resId for model id to enter through execution,
        '''
        IrModel = self.env['ir.model'].sudo()
        res_model_id = IrModel.search([('model', '=', record_id._name)], limit=1)
        self._cron_check_timeouts()
        if not res_model_id:
            raise UserError(f'The corresponding module {record_id._name} is not found')
        if 'just_todo.' not in stage:
            stage = f'just_todo.{stage}'
        stage_id = self.env.ref(stage, False)
        if not stage_id:
            raise UserError(f'Stage parameter error, corresponding stage type {stage} not found')
        #view_id = self.env.ref(view, False)
        #if not view_id:
        #    raise UserError('View parameter error, view {view_id} not found')
        #if not menu_id:
        #    raise UserError('Menu parameter error, menu {menu_id} not found')
        if context:
            context = json.dumps(context)

        # record_ids = self.search([('res_id', '=', record_id.id), ('res_model_id', '=', res_model_id.id),
        #                           ('user_id', 'in', user_id), ('real_model', '=', real_model),
        #                           ('real_id', '=', real_id), ('todo_state', '=', 'todo')])
        # if record_ids:
        #     _logger.warn('Cannot create duplicate tasks')
        #     return

        source = self.env[real_model].browse(real_id)
        if note_type == 'one':
            for uid in user_ids:
                self.create({
                'res_model_id': res_model_id.id,
                'res_id': record_id.id,
                'date_deadline': date_deadline,
                'user_ids': [(6,0,[uid])],
                'title': title,
                'summary': summary,
                'view_id': view_id and view_id.id or False,
                'stage_id': stage_id.id,
                'menu_id': menu_id and menu_id.id or False,
                'source': source.name,
                'real_model': real_model,
                'real_id': real_id,
                'context': context,
                'note_type': note_type,
                'trans_id': trans_id,
                'node_id': node_id,
            })
        elif note_type == "many":
            self.create({
                'res_model_id': res_model_id.id,
                'res_id': record_id.id,
                'date_deadline': date_deadline,
                'user_ids': [(6,0,user_ids)],
                'title': title,
                'summary': summary,
                'view_id': view_id and view_id.id or False,
                'stage_id': stage_id.id,
                'menu_id': menu_id and menu_id.id or False,
                'source': source.name,
                'real_model': real_model,
                'real_id': real_id,
                'context': context,
                'note_type': note_type,
                'trans_id': trans_id,
                'node_id': node_id,
            })

    def done(self, record_id=False, notes='', agree=False):
        '''
        Completion
        :params record_id Associated task object
        :params user_id Todo user
        :source_id Source object, used to distinguish from other related content
        '''
        self.ensure_one()
        self.with_context({}).write({'todo_state': 'complete', 'executor': self.env.user.id, 'notes': notes, 'is_complete':agree})

        odoobot_id = self.env['ir.model.data'].sudo()._xmlid_to_res_id("base.partner_root")
        trans = self.env['workflow.trans'].browse(self.trans_id)
        
        if trans.node_to.event_need and trans.node_to.event_users:
           users = trans.node_to.event_users
           notification_ids = [(0, 0, {'res_partner_id': user.partner_id.id, 'notification_type': 'inbox'}) for user in users]
           self.executor.partner_id.message_post(
                body='[ %s ] %s ( %s ) -> %s' % (self.source,  trans.name, notes, trans.node_to.name),
                message_type='notification', 
                subtype_id=self.env['ir.model.data'].sudo()._xmlid_to_res_id('mail.mt_comment'),
                author_id=self.executor.partner_id.id,
                notification_ids=notification_ids,
                auto_delete=False,
            )

    def finish_todo(self, res_model, resId, userId=None, title=None, description=None, real_model=None, real_id=None):
        '''
        param:
            res_model: Model name (str), e.g. 'crm.lead',
            res_id: Record id passed when creating,
            Tip: Either userId and title need to be specified
            userId: Executor id,
            title: Not required, use title to distinguish when multiple todo information cannot be distinguished in one model, title is the part before the dash in the displayed title
        '''

        domain = [('res_model', '=', res_model), ('res_id', '=', resId)]
        if userId:
            domain += [('user_id', '=', userId)]
        elif description:
            domain += [('description', '=', description)]
        elif title:
            domain += [('title', '=', title)]
        else:
            raise UserError('The executor and title need to specify either one')

        if real_id and real_model:
            domain = [('real_model', '=', real_model), ('real_id', '=', real_id)]

        todo_ids = self.search(domain)
        for todo_id in todo_ids:
            todo_id.todo_state = 'complete'

    def btn_feedback(self):
        self.ensure_one()
        view_id = self.env.ref('just_todo.hn_todo_activity_form')
        return {
            'name': _('Discuss'),
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'view_type': 'form',
            'view_mode': 'form',
            'target': 'current',
            'view_id': view_id.id,
            'res_id': self.id,
        }