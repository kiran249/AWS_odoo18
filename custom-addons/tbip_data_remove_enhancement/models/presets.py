"""Module profiles: one removal profile per module prefix.

A profile collects every model *defined* by the installed modules whose name
starts with the prefix (models they only extend, like account.move, are left
to thetbip_data_remove steps). Transient and abstract models are never added.
Whether a model is a transaction or master data cannot be read from the code,
so each model is added as:

* TRANSACTION_MODELS: active, deleted by the profile;
* MASTER_MODELS: inactive, listed but kept;
* anything else: inactive with a note, to review and activate by hand.

The run order is computed from the foreign keys at run time.
"""

# ir.config_parameter holding the comma separated module prefixes
PARAM_MODULE_PREFIXES = "tbip_data_remove_enhancement.module_prefixes"
DEFAULT_MODULE_PREFIXES = "tbip_,zb_"

# never added to a profile
EXCLUDED_MODELS = {
    "payment.cancellation",
}

TRANSACTION_MODELS = {
    # payments
    "payment.order.line",
    "payment.order",
    # revenue / bills
    "revenue.collection.line",
    "revenue.receipt",
    "government.guarantee",
    "bill.notification",
    "history.move",
    # budget ceilings
    "budget.ceiling.details",
    "budget.ceiling.line",
    "budget.ceiling",
    "budget.ceiling.tier1.detail.account",
    "budget.ceiling.tier1.detail",
    "budget.ceiling.tier1.line",
    "budget.ceiling.tier1",
    "budget.ceiling.tier2.organization",
    "budget.ceiling.tier2.detail",
    "budget.ceiling.tier2.line",
    "budget.ceiling.tier2",
    # budget circulars
    "budget.circular.detail",
    "budget.circular.line",
    "budget.circular",
    # budget / distribution
    "budget.lines",
    "budget.distribution",
    "budget.budget",
    # budget planning
    "budget.planning.line.detail",
    "budget.planning.line",
    "budget.planning.macro.line",
    "budget.planning",
    # budget preparation
    "additional.details",
    "budget.preparation.l1.sector.line",
    "budget.preparation.l2",
    "budget.preparation.l1",
    "budget.preparation",
    # budget statements
    "budget.statement.revenue.detail",
    "budget.statement.expenditure.detail",
    "budget.statement.general.detail",
    "budget.statement.revenue.line",
    "budget.statement.expenditure.line",
    "budget.statement.general.line",
    "budget.base.line",
    "budget.state.budget.statement.summary.line",
    "budget.statement",
    # strategic ceilings
    "budget.strategic.ceiling.line.revenue",
    "budget.strategic.ceiling.line.expenditure",
    "budget.strategic.ceiling.line",
    "budget.strategic.sector.line",
    "budget.strategic.ceiling",
}

MASTER_MODELS = {
    "account.chapter",
    "account.fiscal.year",
    "account.payment.mode",
    "auth.document",
    "auth.document.line",
    "beneficiary.type",
    "bill.type",
    "bill.correction.tag",
    "budget.ceiling.type",
    "budget.macro.indicator",
    "budget.type",
    "organization.account.mapping",
    "organization.sector",
    "priority.type",
    "requisition.category",
    "revenue.type",
    "sub.status",
    "tier.definition",
    "tier.definition.tags",
    "tier.type",
    "tier.validation.exception",
    # linked to master records too (partners): removed per deleted record
    # through the profile's "Also Remove" options instead
    "tier.review",
    "auth.document.record",
}
