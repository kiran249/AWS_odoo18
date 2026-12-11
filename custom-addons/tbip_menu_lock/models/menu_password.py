# -*- coding: utf-8 -*-
from odoo import fields, models


class MenuPassword(models.Model):
    """Inverse model for one to many field of the model res users"""
    _name = 'menu.password'
    _description = 'Menus and Corresponding Locks for multiple password lock ' \
                   'conditions'

    menus_id = fields.Many2one('ir.ui.menu', string="Menus",
                               help='Select the menus to lock',
                               domain="[('parent_id','=',False)]")
    password = fields.Char(string='Login Password',
                           help='Lock Password')
    password_id = fields.Many2one('res.users', string='Password',
                                  help='Inverse field to res user model')
