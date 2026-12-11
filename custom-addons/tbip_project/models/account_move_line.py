from odoo import api, fields, models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    tbip_project_id = fields.Many2one(
        'project.project',
        string='Capital Project',
        compute='_compute_tbip_project_id',
        store=True,
        index='btree_not_null',
        compute_sudo=True,
        help="Project whose analytic account appears in this line's analytic "
             "distribution. Stored so the project can hold a real One2many to "
             "its bill lines, which is what lets billed and paid amounts be "
             "stored and stay current.",
    )

    @api.depends('analytic_distribution')
    def _compute_tbip_project_id(self):
        """Resolve the project from the line's analytic distribution.

        The link between a project and its bills is an analytic distribution
        key, not a relational field, so without this column the ORM has no
        dependency edge to invalidate on and any stored total on the project
        would freeze at its first value.

        Distribution keys may be comma-separated ids ("5,7") when several plans
        share a percentage, so every id in every key is considered.
        """
        Project = self.env['project.project'].sudo()
        account_ids = set()
        for line in self:
            for key in (line.analytic_distribution or {}):
                for part in str(key).split(','):
                    if part.isdigit():
                        account_ids.add(int(part))

        mapping = {}
        if account_ids:
            projects = Project.search([('account_id', 'in', list(account_ids))])
            mapping = {p.account_id.id: p.id for p in projects}

        for line in self:
            found = False
            for key in (line.analytic_distribution or {}):
                for part in str(key).split(','):
                    if part.isdigit() and int(part) in mapping:
                        line.tbip_project_id = mapping[int(part)]
                        found = True
                        break
                if found:
                    break
            if not found:
                line.tbip_project_id = False
