import traceback

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


def _dbg(msg):
    # TEMP debug output for the salary commitment cron - remove when done.
    print('[SALARY-CRON] %s' % msg, flush=True)


class BudgetDistributionT1(models.Model):
    _inherit = 'budget.distribution.t1'

    def write(self, vals):
        res = super().write(vals)
        if vals.get('state') == 'approved':
            self.filtered(lambda r: r.state == 'approved')._auto_create_salary_commitment_plans()
        return res
    
    @api.model
    def _cron_auto_create_salary_commitment_plans(self):
        """Scheduled Action target. Sweeps all approved T1 distributions
        and ensures every org with Salary & Allowance expenditure lines
        has a fully-approved salary other.commitment. Safe to run
        repeatedly - _auto_create_salary_commitment_plans() is idempotent."""
        _dbg('cron started (user=%s, company=%s, allowed companies=%s)' % (
            self.env.user.login, self.env.company.name, self.env.companies.mapped('name')))
        # Only the active revision of each distribution: older revisions
        # stay approved but are no longer used (Fetch from Budget skips them).
        distributions = self.search([('state', '=', 'approved'), ('x_active', '=', True)])
        _dbg('approved T1 distributions found: %s -> %s' % (
            len(distributions),
            [(d.id, d.display_name, d.fiscal_year_id.name, d.segment1.display_name,
              d.company_id.name) for d in distributions]))
        distributions._auto_create_salary_commitment_plans()
        _dbg('cron finished')
    
    def _get_salary_org_line_groups(self):
        self.ensure_one()
        lines_sudo = self.expenditure_line_ids.sudo()
        salary_lines_sudo = lines_sudo.filtered(
            lambda l: l.segment1 and l.account_id
            and l.account_id._is_salary_allowance_account()
        )
        _dbg('distribution %s (%s): expenditure lines=%s, with org+account=%s, '
             'salary & allowance lines=%s' % (
                 self.id, self.display_name, len(lines_sudo),
                 len(lines_sudo.filtered(lambda l: l.segment1 and l.account_id)),
                 len(salary_lines_sudo)))
        if lines_sudo and not salary_lines_sudo:
            # Show why: the flags the salary test looks at, per account.
            for acc in lines_sudo.mapped('account_id')[:20]:
                _dbg('   account %s | sub-group %s (is_salary_allowance=%s) | '
                     'group %s (is_salary_allowance=%s)' % (
                         acc.display_name,
                         acc.account_chapter_id.display_name,
                         acc.account_chapter_id.is_salary_allowance,
                         acc.chapter_group_id.display_name,
                         acc.chapter_group_id.is_salary_allowance))
        # map back to real (non-sudo) recordset for downstream use
        salary_lines = self.expenditure_line_ids.browse(salary_lines_sudo.ids)

        groups = {}
        for line in salary_lines:
            groups.setdefault(line.segment1, self.env[line._name])
            groups[line.segment1] |= line
        return groups

    def _get_other_org_line_groups(self):
        """{organisation: distribution lines} of the accounts flagged Other
        Expenditure (account, Sub Group or Group; see
        account.account._is_other_expenditure_account)."""
        self.ensure_one()
        lines_sudo = self.expenditure_line_ids.sudo().filtered(
            lambda l: l.segment1 and l.account_id
            and l.account_id.with_context(show_parent_account=True)._is_other_expenditure_account()
        )
        _dbg('distribution %s (%s): other expenditure lines=%s' % (
            self.id, self.display_name, len(lines_sudo)))
        lines = self.expenditure_line_ids.browse(lines_sudo.ids)
        groups = {}
        for line in lines:
            groups.setdefault(line.segment1, self.env[line._name])
            groups[line.segment1] |= line
        return groups

    def _auto_create_salary_commitment_plans(self):
        """For every org (segment1) with Salary & Allowance expenditure
        lines in this approved distribution, auto-create, fetch,
        distribute, and fully approve an other.commitment
        (commitment_type='salary') end to end - no manual steps. Likewise an
        Other Expenditure plan (commitment_type='other', auto_created) for
        the accounts flagged Other Expenditure.

        Idempotent: skips any org/tier/FY combination that already has a
        plan, so re-running (e.g. from a cron sweep) never duplicates.
        """
        # Distribution lines can carry parent ("view") accounts, which are only
        # readable with show_parent_account - without it the sweep stops with
        # an access error on account.account.
        self = self.with_context(show_parent_account=True)
        # Made for the distribution's year even before that year is opened.
        Plan = self.env['other.commitment'].with_context(skip_fiscal_year_open_check=True)

        for rec in self:
            # One distribution failing must not undo the others.
            try:
                with self.env.cr.savepoint():
                    rec._auto_create_salary_commitment_plans_one(Plan)
            except Exception as e:
                _dbg('distribution %s (%s) FAILED (%s): %s\n%s' % (
                    rec.id, rec.display_name, type(e).__name__, e, traceback.format_exc()))
                continue

    # Commitment types created automatically from an approved distribution:
    # (commitment_type, method giving {organisation: lines}, label).
    _AUTO_COMMITMENT_TYPES = (
        ('salary', '_get_salary_org_line_groups', 'Salary & Allowance'),
        ('other', '_get_other_org_line_groups', 'Other Expenditure'),
    )

    def _auto_create_salary_commitment_plans_one(self, Plan):
        """_auto_create_salary_commitment_plans for one distribution: a
        Salary & Allowance plan and an Other Expenditure plan per
        organisation, each created, fetched, distributed equally and
        approved by the system."""
        for rec in self:
            for ctype, groups_method, label in self._AUTO_COMMITMENT_TYPES:
                groups = getattr(rec, groups_method)()
                if not groups:
                    _dbg('distribution %s: no %s lines -> skipped' % (rec.id, label))
                    continue
                _dbg('distribution %s: organisations with %s lines: %s' % (
                    rec.id, label, [(org.display_name, len(lines)) for org, lines in groups.items()]))
                for org in groups:
                    rec._auto_create_commitment_plan(Plan, ctype, org)
                rec._update_dropped_salary_commitments(Plan, groups, ctype)

    def _auto_create_commitment_plan(self, Plan, ctype, org):
        """Create (or update, for a revision) the system plan of ``ctype``
        for organisation ``org``."""
        self.ensure_one()
        rec = self
        tier = 'tier1' if org.id == rec.segment1.id else 'tier2'
        domain = [
            ('fiscal_year_id', '=', rec.fiscal_year_id.id),
            ('segment1', '=', org.id),
            ('tier', '=', tier),
            ('commitment_type', '=', ctype),
            ('company_id', '=', rec.company_id.id),
        ]
        if ctype == 'other':
            # Users' own Other Expenditure plans (by Group / Account) are separate.
            domain.append(('auto_created', '=', True))
        existing = Plan.search(domain, limit=1)
        if existing:
            rec._update_salary_commitment_for_revision(existing)
            return

        plan = Plan.create({
            'fiscal_year_id': rec.fiscal_year_id.id,
            'company_id': rec.company_id.id,
            'segment1': org.id,
            'tier': tier,
            'commitment_type': ctype,
            'auto_created': True,
        })
        _dbg('  %s / %s: created %s plan %s (id %s), planning method=%s' % (
            org.display_name, tier, ctype, plan.name, plan.id, plan.planning_method))

        try:
            plan.fetch_from_budget()
            _dbg('    fetch_from_budget -> %s line(s)' % len(plan.line_ids))
            if not plan.line_ids:
                _dbg('    no lines fetched -> plan left in draft')
                return
            # Always divided equally, whatever the organisation's planning method.
            plan.with_context(force_equal_distribution=True).distribute_data()
            _dbg('    distribute_data done, total=%s' % sum(plan.line_ids.mapped('total_months')))
            # Approved directly: the tier review is for plans a user
            # submits, and the system user is not a reviewer.
            plan._approve_system_generated(_(
                "Created and approved by the system from the approved "
                "Budget Distribution %s.") % rec.display_name)
            _dbg('    approved, state=%s, encumbrances=%s' % (
                plan.state,
                self.env['account.analytic.line'].search_count([
                    ('salary_encumbrance_source_line_id', 'in', plan.line_ids.ids)])))
        except (UserError, ValidationError) as e:
            _dbg('    STOPPED (%s): %s' % (type(e).__name__, e))
            # Don't let one org's failure abort the whole sweep - log to
            # chatter and leave that plan in draft for manual follow-up.
            plan.message_post(body=_(
                "Automatic commitment creation stopped: %s") % str(e))
        except Exception as e:
            # Anything else rolls the whole cron back: show it first.
            _dbg('    CRASHED (%s): %s\n%s' % (type(e).__name__, e, traceback.format_exc()))
            raise

    def _is_revised_from(self, commitment):
        """Whether ``commitment`` was made from an earlier (archived) revision
        of this distribution - same fiscal year and ministry."""
        self.ensure_one()
        # Read archived revisions too; a revision archives with the native
        # ``active`` when the model has one, else ``x_active`` (tbip_revision).
        source = commitment.with_context(active_test=False).source_distribution_id
        active_field = 'active' if 'active' in source._fields else 'x_active'
        return (bool(source) and source != self and not source[active_field]
                and source.fiscal_year_id == self.fiscal_year_id
                and source.segment1 == self.segment1)

    def _update_salary_commitment_for_revision(self, plan, dropped=False):
        """Bring an existing salary commitment in line with this revised
        distribution: approved -> closed periods kept, open periods redone;
        draft -> fetched, distributed and approved as on creation;
        pending approval -> left for the reviewer (noted on it)."""
        self.ensure_one()
        if not self._is_revised_from(plan):
            _dbg('  %s: plan %s (%s) already follows %s -> skipped' % (
                plan.segment1.display_name, plan.name, plan.state,
                plan.source_distribution_id.display_name))
            return
        try:
            with self.env.cr.savepoint():
                if plan.state == 'approved':
                    plan._apply_distribution_revision(self, dropped=dropped)
                    _dbg('  %s: revision applied to %s' % (plan.segment1.display_name, plan.name))
                elif plan.state == 'draft' and not dropped:
                    plan.with_context(salary_revision_update=True).fetch_from_budget()
                    plan.with_context(force_equal_distribution=True).distribute_data()
                    plan._approve_system_generated(_(
                        "Updated and approved by the system from the revised "
                        "Budget Distribution %s.") % self.display_name)
                    _dbg('  %s: draft %s refreshed and approved' % (
                        plan.segment1.display_name, plan.name))
                else:
                    plan.message_post(body=_(
                        "Budget Distribution %(dist)s was revised, but this plan is "
                        "%(state)s: the revision was not applied to it.") % {
                        'dist': self.display_name,
                        'state': dict(plan._fields['state'].selection).get(plan.state)})
                    _dbg('  %s: %s is %s -> revision not applied' % (
                        plan.segment1.display_name, plan.name, plan.state))
        except (UserError, ValidationError) as e:
            _dbg('  %s: revision of %s STOPPED: %s' % (plan.segment1.display_name, plan.name, e))
            plan.message_post(body=_(
                "Applying the revised Budget Distribution %(dist)s stopped: %(err)s") % {
                'dist': self.display_name, 'err': str(e)})

    def _update_dropped_salary_commitments(self, Plan, groups, ctype='salary'):
        """System commitments (``ctype``) of organisations this revision no
        longer has: their open periods are set to 0 (closed periods kept)."""
        self.ensure_one()
        domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', self.company_id.id),
            ('commitment_type', '=', ctype),
            ('state', '=', 'approved'),
            ('segment1', 'not in', [org.id for org in groups]),
        ]
        if ctype == 'other':
            domain.append(('auto_created', '=', True))
        orphans = Plan.search(domain).filtered(self._is_revised_from)
        for plan in orphans:
            self._update_salary_commitment_for_revision(plan, dropped=True)
