def migrate(cr, version):
    """Split legacy 'procurement' source into Contract / Purchase Order.

    asset.asset: 'procurement' was replaced by 'contract' and
    'purchase_order' (driven by the source PO's document_type).
    Records still holding 'procurement' would break the Selection
    widget, so convert them here.
    """
    if not version:
        return

    # Asset register: map by the linked PO's document type.
    cr.execute("""
        UPDATE asset_asset a
           SET source = CASE WHEN po.document_type = 'contract'
                             THEN 'contract' ELSE 'purchase_order' END
          FROM purchase_order po
         WHERE a.source = 'procurement'
           AND po.id = a.source_purchase_order_id
    """)
    # Leftovers with no PO linked.
    cr.execute("""
        UPDATE asset_asset
           SET source = 'purchase_order'
         WHERE source = 'procurement'
    """)

    # Acquisition requests: same legacy cleanup as 18.0.0.5.
    cr.execute("""
        UPDATE asset_acquisition_request
           SET source = 'manual'
         WHERE source IN ('procurement', 'project')
    """)