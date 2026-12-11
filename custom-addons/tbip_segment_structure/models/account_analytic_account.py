from lxml import etree
from odoo import api, fields, models
from .account_analytic_plan import SEGMENT_FIELD_PREFIX, segment_field_name

PARENT_FIELD = "parent_id"
SECTOR_MODEL = "organization.sector"


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    segment_code_line_ids = fields.One2many(
        "analytic.account.segment.line", "account_id",
        string="Segment Level Structure", readonly=True, copy=False,
    )

    def _get_segment_levels(self):
        """Levels of the account's plan; falls back to the root plan for sub-plans."""
        self.ensure_one()
        plan = self.plan_id
        if not plan:
            return self.env["segment.level.struct"]
        levels = plan.segment_level_struct_ids
        if not levels and plan.root_id and plan.root_id != plan:
            levels = plan.root_id.segment_level_struct_ids
        return levels.sorted(lambda l: (l.sequence, l.id))

    def _segment_field_names(self):
        return [f for f in self._fields if f.startswith(SEGMENT_FIELD_PREFIX)]

    @staticmethod
    def _cut_code(code, levels):
        pos, rows = 0, []
        for index, level in enumerate(levels):
            part = code[pos:pos + level.digits]
            pos += level.digits
            rows.append((index, level, part, pos))
        return rows

    # def _segment_organization_names(self, levels_cache):
    #     org_plans = [
    #         pid for pid, levels in levels_cache.items()
    #         if pid and any(levels.mapped("is_organization"))
    #     ]
    #     if not org_plans:
    #         return {}
    #     domain = [("plan_id", "in", org_plans), ("code", "!=", False)]
    #     if PARENT_FIELD in self._fields:
    #         domain.append((PARENT_FIELD, "=", False))
    #     roots = self.sudo().with_context(active_test=False).search(domain, order="id")
    #     result = {}
    #     for root in roots:
    #         plan_id = root.plan_id.id
    #         for index, level, part, _end in self._cut_code(
    #             (root.code or "").strip(), levels_cache[plan_id]
    #         ):
    #             if level.is_organization and part.strip("0"):
    #                 result.setdefault((plan_id, index, part), root.name)
    #     return result

    # def _split_segment_code(self):
    #     accounts = self.sudo().exists()
    #     if not accounts:
    #         return True
    #     Line = self.env["analytic.account.segment.line"].sudo()
    #     seg_fields = self._segment_field_names()

    #     # 1) Split every code
    #     splits = {}            # account.id -> [(index, level, part)]
    #     levels_cache = {}
    #     for account in accounts:
    #         plan = account.plan_id
    #         if plan.id not in levels_cache:
    #             levels_cache[plan.id] = account._get_segment_levels() if plan else Line.browse()
    #         code = (account.code or "").strip()
    #         splits[account.id] = [
    #             (index, level, part)
    #             for index, level, part, _end in self._cut_code(code, levels_cache[plan.id])
    #         ]

    #     # 2) One search: organization names from top-level accounts
    #     org_names = self._segment_organization_names(levels_cache)

    #     # 3) One delete + one create for the lines
    #     Line.search([("account_id", "in", accounts.ids)]).unlink()
    #     line_vals = []
    #     field_values = {f: {} for f in seg_fields}   # field -> {value: [account ids]}
    #     for account in accounts:
    #         plan_id = account.plan_id.id
    #         filled = set()
    #         for index, level, part in splits[account.id]:
    #             code_name = False
    #             if level.is_organization and part.strip("0"):
    #                 code_name = org_names.get((plan_id, index, part), False)
    #             line_vals.append({
    #                 "account_id": account.id,
    #                 "sequence": level.sequence,
    #                 "name": level.name,
    #                 "digits": level.digits,
    #                 "code": part,
    #                 "code_name": code_name,
    #                 "level_id": level.id,
    #             })
    #             fname = segment_field_name(level.name)
    #             if fname in field_values:
    #                 value = code_name or part or False
    #                 field_values[fname].setdefault(value, []).append(account.id)
    #                 filled.add(fname)
    #         # clear level fields this account doesn't have
    #         for fname in seg_fields:
    #             if fname not in filled:
    #                 field_values[fname].setdefault(False, []).append(account.id)
    #     if line_vals:
    #         Line.create(line_vals)

    #     # 4) Level fields: one write per (field, value)
    #     #    super().write avoids re-triggering the split in our write()
    #     for fname, by_value in field_values.items():
    #         for value, ids in by_value.items():
    #             super(AccountAnalyticAccount, self.sudo().browse(ids)).write({fname: value})
    #     return True

    def _segment_sector_names(self):
        if SECTOR_MODEL not in self.env:
            return {}
        sectors = self.env[SECTOR_MODEL].sudo().with_context(active_test=False).search(
            [("code", "!=", False)], order="id"
        )
        result = {}
        for sector in sectors:
            code = str(sector.code).strip()
            result.setdefault(code, sector.name)
            result.setdefault(code.lstrip("0") or "0", sector.name)
        return result

    def _split_segment_code(self):
        accounts = self.sudo().exists()
        if not accounts:
            return True
        Line = self.env["analytic.account.segment.line"].sudo()
        seg_fields = self._segment_field_names()

        
        splits = {}            
        levels_cache = {}
        for account in accounts:
            plan = account.plan_id
            if plan.id not in levels_cache:
                levels_cache[plan.id] = account._get_segment_levels() if plan else Line.browse()
            code = (account.code or "").strip()
            splits[account.id] = [
                (index, level, part)
                for index, level, part, _end in self._cut_code(code, levels_cache[plan.id])
            ]

        
        sector_names = self._segment_sector_names()

        
        Line.search([("account_id", "in", accounts.ids)]).unlink()
        line_vals = []
        field_values = {f: {} for f in seg_fields}   
        for account in accounts:
            filled = set()
            for index, level, part in splits[account.id]:
                code_name = False
                if level.is_organization and part.strip("0"):
                    code_name = (
                        sector_names.get(part)
                        or sector_names.get(part.lstrip("0"))
                        or False
                    )
                line_vals.append({
                    "account_id": account.id,
                    "sequence": level.sequence,
                    "name": level.name,
                    "digits": level.digits,
                    "code": part,
                    "code_name": code_name,
                    "level_id": level.id,
                })
                fname = segment_field_name(level.name)
                if fname in field_values:
                    value = code_name or part or False
                    field_values[fname].setdefault(value, []).append(account.id)
                    filled.add(fname)
            # clear level fields this account doesn't have
            for fname in seg_fields:
                if fname not in filled:
                    field_values[fname].setdefault(False, []).append(account.id)
        if line_vals:
            Line.create(line_vals)

        
        for fname, by_value in field_values.items():
            for value, ids in by_value.items():
                super(AccountAnalyticAccount, self.sudo().browse(ids)).write({fname: value})
        return True

    def action_split_segment_code(self):
        return self._split_segment_code()

    @api.model_create_multi
    def create(self, vals_list):
        accounts = super().create(vals_list)
        accounts._split_segment_code()
        return accounts

    def write(self, vals):
        res = super().write(vals)
        if "code" in vals or "plan_id" in vals:
            self._split_segment_code()
        return res

    # @api.model
    # def _get_view(self, view_id=None, view_type="form", **options):
    #     """Add one Group By entry per level field (x_seg_*) to ANY search view."""
    #     arch, view = super()._get_view(view_id, view_type, **options)
    #     if view_type != "search":
    #         return arch, view
        
    #     in_use = self.env["account.analytic.plan"]._segment_field_names_in_use()
    #     seg_fields = [f for f in self._segment_field_names() if f in in_use]
    #     if not seg_fields:
    #         return arch, view
    #     groups = arch.xpath("//group[@name='segment_group_by']")
    #     if groups:
    #         group = groups[0]
    #     else:
    #         group = etree.SubElement(arch, "group", {
    #             "name": "segment_group_by", "expand": "0", "string": "Segments",
    #         })
    #     for fname in seg_fields:
    #         if arch.xpath("//filter[@name='group_%s']" % fname):
    #             continue
    #         etree.SubElement(group, "filter", {
    #             "name": "group_%s" % fname,
    #             "string": self._fields[fname].string,
    #             "context": "{'group_by': '%s'}" % fname,
    #         })
    #     return arch, view
    

    @api.model
    def _get_view(self, view_id=None, view_type="form", **options):
        """Add one Filter entry per level field (x_seg_*) to ANY search view.
        "Province" = accounts that have a province
        (field set and not "No Province").
        """
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type != "search":
            return arch, view

        in_use = self.env["account.analytic.plan"]._segment_field_names_in_use()
        seg_fields = [f for f in self._segment_field_names() if f in in_use]
        if not seg_fields:
            return arch, view

        groups = arch.xpath("//group[@name='segment_filters']")
        if groups:
            group = groups[0]
        else:
            etree.SubElement(arch, "separator")
            group = etree.SubElement(arch, "group", {
                "name": "segment_filters", "string": "Segments",
            })

        for fname in seg_fields:
            if arch.xpath("//filter[@name='filter_%s']" % fname):
                continue
            label = self._fields[fname].string
            domain = [(fname, "!=", False), (fname, "!=", "No %s" % label)]
            etree.SubElement(group, "filter", {
                "name": "filter_%s" % fname,
                "string": label,
                "domain": repr(domain),
            })
        return arch, view


class AnalyticAccountSegmentLine(models.Model):
    _name = "analytic.account.segment.line"
    _description = "Analytic Account Segment Code Split"
    _order = "account_id, sequence, id"
 
    account_id = fields.Many2one(
        "account.analytic.account", string="Analytic Account",
        required=True, ondelete="cascade", index=True,
    )
    sequence = fields.Integer(string="Sno")
    name = fields.Char(string="Name")
    digits = fields.Integer(string="Digits for Split")
    code = fields.Char(string="Code")
    code_name = fields.Char(string="Code Name")
    level_id = fields.Many2one(
        "segment.level.struct", string="Plan Level", ondelete="set null",
    )
 