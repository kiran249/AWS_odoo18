import logging

_logger = logging.getLogger(__name__)


def pre_init_hook(env):
    """Pre-create the invoice_policy column on sale_order.

    The field is a stored/precomputed compute field, so creating it through
    the ORM would trigger a recomputation on every existing sale order.
    Creating the column in SQL and filling it with the standard "product"
    policy keeps the installation fast.
    """
    _logger.info("Pre-creating column invoice_policy for table sale_order")
    env.cr.execute(
        """
        ALTER TABLE sale_order
        ADD COLUMN IF NOT EXISTS invoice_policy VARCHAR;
        """
    )
    env.cr.execute(
        """
        UPDATE sale_order
        SET invoice_policy = 'product'
        WHERE invoice_policy IS NULL;
        """
    )
