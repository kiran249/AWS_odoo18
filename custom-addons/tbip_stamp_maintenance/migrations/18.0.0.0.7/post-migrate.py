def migrate(cr, version):
    """Copy stamp face values from the old shared column to stamp_face_value."""
    if not version:
        return
    cr.execute("""
        UPDATE product_product pp
           SET stamp_face_value = pp.denomination_value
          FROM product_template pt
         WHERE pt.id = pp.product_tmpl_id
           AND pt.is_stamp_product = TRUE
           AND COALESCE(pp.stamp_face_value, 0) = 0
           AND COALESCE(pp.denomination_value, 0) <> 0
    """)