from . import models




def post_init_hook(env):
    """Create the level fields and split existing analytic accounts."""
    env["account.analytic.plan"].search([])._sync_segment_fields()
    env["account.analytic.account"].search([])._split_segment_code()