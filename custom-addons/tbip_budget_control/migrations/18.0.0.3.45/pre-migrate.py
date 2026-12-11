# -*- coding: utf-8 -*-
"""Rename strategic.capital.exp.ceiling -> strategic.expenditure.ceiling.

Runs before the new schema loads, so the renamed tables/columns are in place
when the ORM initialises the generic model. Existing capital-expenditure
records, their lines, approval history links and the running sequence are all
preserved.
"""


OLD_MODULE = "tbip_budget_strategic_capital_expenditure_tier_validation"
NEW_MODULE = "tbip_budget_strategic_expenditure_tier_validation"


def _rename_tier_validation_module(cr):
    """Rename the dependent tier-validation module in place.

    tbip_budget_control always loads before its dependant, so doing this here
    means the renamed module is found on the next update instead of Odoo
    treating it as uninstalled (which would orphan its data) and the old name
    as a missing module.
    """
    # Only act if the old module row exists and the new one does not yet.
    cr.execute(
        "SELECT 1 FROM ir_module_module WHERE name = %s", (OLD_MODULE,))
    if not cr.fetchone():
        return
    cr.execute(
        "SELECT 1 FROM ir_module_module WHERE name = %s", (NEW_MODULE,))
    if cr.fetchone():
        return
    cr.execute(
        "UPDATE ir_module_module SET name = %s WHERE name = %s",
        (NEW_MODULE, OLD_MODULE))
    cr.execute(
        "UPDATE ir_model_data SET module = %s WHERE module = %s",
        (NEW_MODULE, OLD_MODULE))
    # Dependencies declared BY other modules on the old name (none expected,
    # but keep it safe).
    cr.execute(
        "UPDATE ir_module_module_dependency SET name = %s WHERE name = %s",
        (NEW_MODULE, OLD_MODULE))


def migrate(cr, version):
    if not version:
        return

    # 0. Rename the dependent tier-validation module (before its own load)
    _rename_tier_validation_module(cr)

    # 1. Rename tables
    cr.execute(
        "ALTER TABLE IF EXISTS strategic_capital_exp_ceiling "
        "RENAME TO strategic_expenditure_ceiling"
    )
    cr.execute(
        "ALTER TABLE IF EXISTS strategic_capital_exp_ceiling_line "
        "RENAME TO strategic_expenditure_ceiling_line"
    )

    # 2. ir_model / ir_model_fields model + relation references
    cr.execute(
        "UPDATE ir_model SET model='strategic.expenditure.ceiling' "
        "WHERE model='strategic.capital.exp.ceiling'"
    )
    cr.execute(
        "UPDATE ir_model SET model='strategic.expenditure.ceiling.line' "
        "WHERE model='strategic.capital.exp.ceiling.line'"
    )
    cr.execute(
        "UPDATE ir_model_fields SET model='strategic.expenditure.ceiling' "
        "WHERE model='strategic.capital.exp.ceiling'"
    )
    cr.execute(
        "UPDATE ir_model_fields SET model='strategic.expenditure.ceiling.line' "
        "WHERE model='strategic.capital.exp.ceiling.line'"
    )
    cr.execute(
        "UPDATE ir_model_fields SET relation='strategic.expenditure.ceiling' "
        "WHERE relation='strategic.capital.exp.ceiling'"
    )
    cr.execute(
        "UPDATE ir_model_fields SET relation='strategic.expenditure.ceiling.line' "
        "WHERE relation='strategic.capital.exp.ceiling.line'"
    )

    # 3. XMLIDs for the model rows, so model_<x> refs keep resolving
    cr.execute(
        "UPDATE ir_model_data SET name='model_strategic_expenditure_ceiling' "
        "WHERE module='tbip_budget_control' "
        "AND name='model_strategic_capital_exp_ceiling'"
    )
    cr.execute(
        "UPDATE ir_model_data SET name='model_strategic_expenditure_ceiling_line' "
        "WHERE module='tbip_budget_control' "
        "AND name='model_strategic_capital_exp_ceiling_line'"
    )

    # 4. history.move FK column (defined by the tier-validation module)
    cr.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
              SELECT 1 FROM information_schema.columns
              WHERE table_name = 'history_move'
                AND column_name = 'strategic_capital_exp_ceiling_id'
          ) THEN
            ALTER TABLE history_move
              RENAME COLUMN strategic_capital_exp_ceiling_id
                        TO strategic_expenditure_ceiling_id;
          END IF;
        END $$;
        """
    )

    # 5. Sequence code so running numbers continue
    cr.execute(
        "UPDATE ir_sequence SET code='strategic.expenditure.ceiling' "
        "WHERE code='strategic.capital.exp.ceiling'"
    )

    # 6. Stamp ceiling_type_option on existing rows (all pre-existing rows are
    #    capital expenditure). The column is created empty by the ORM after this
    #    pre-migration, so we populate it in a post-migration instead if needed;
    #    here we guard in case the column already exists.
    cr.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
              SELECT 1 FROM information_schema.columns
              WHERE table_name = 'strategic_expenditure_ceiling'
                AND column_name = 'ceiling_type_option'
          ) THEN
            UPDATE strategic_expenditure_ceiling sec
               SET ceiling_type_option = bct.type
              FROM budget_ceiling_type bct
             WHERE sec.ceiling_type = bct.id
               AND sec.ceiling_type_option IS NULL;
          END IF;
        END $$;
        """
    )
