/* Copyright 2024 Tecnativa - Carlos Roca
 * License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl). */
import {ConfirmationDialog} from "@web/core/confirmation_dialog/confirmation_dialog";
import {xml} from "@odoo/owl";

export class AnnouncementDialog extends ConfirmationDialog {}

AnnouncementDialog.template = xml`
    <Dialog title="props.title" size="'lg'">
        <div t-out="props.body" style="font-size: inherit;"/>
        <t t-set-slot="footer">
            <button class="btn btn-primary" t-on-click="() => this._confirm()" t-esc="props.confirmLabel"/>
        </t>
    </Dialog>
`;