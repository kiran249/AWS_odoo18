def migrate(cr, version):
    """Infrastructure and Goods & Supplies existed before nature_type did:
    mark them Capital so Capital projects can still pick them."""
    cr.execute("""
        UPDATE project_type_output SET nature_type = 'capital'
        WHERE type IN ('infrastructure', 'goods_supply') AND nature_type IS NULL
    """)
