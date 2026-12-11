# Copyright 2026 TechnoBrain Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from lxml import etree

from odoo import api, models

WIDGET = "spreadsheet_record_button"


class Base(models.AbstractModel):
    _inherit = "base"

    @api.model
    def _get_view(self, view_id=None, view_type="form", **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if (
            view_type == "form"
            and not self._transient
            and not self._abstract
            and arch.tag == "form"
            and self.env["spreadsheet.record.config"]._get_config(self._name)
        ):
            self._spreadsheet_record_inject_button(arch)
        return arch, view

    @api.model
    def _spreadsheet_record_inject_button(self, arch):
        """Add the 'Spreadsheets' smart button to the main button box of a form.

        Nodes inside <field> (embedded x2many sub-views) are ignored.
        A button box is created when the form has none.
        """
        if arch.xpath(f"//widget[@name='{WIDGET}']"):
            return
        button = etree.Element(
            "widget", name=WIDGET, groups="tbip_spreadsheet.group_user"
        )
        boxes = arch.xpath("//div[@name='button_box'][not(ancestor::field)]")
        if boxes:
            boxes[0].insert(0, button)
            return
        box = etree.Element("div", name="button_box", **{"class": "oe_button_box"})
        box.append(button)
        sheets = arch.xpath("//sheet[not(ancestor::field)]")
        if sheets:
            sheets[0].insert(0, box)
            return
        # Form without <sheet>: put the box right after the <header>, if any
        headers = arch.xpath("./header")
        index = arch.index(headers[0]) + 1 if headers else 0
        arch.insert(index, box)