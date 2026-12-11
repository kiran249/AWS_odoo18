{
    'name': "ImpactPRO Many2one Hover Preview",
    'version': '18.0.0.0.1',
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    'summary': "Quick preview card for many2one fields: hover the eye icon "
               "next to the field to see the linked record without leaving "
               "the form.",
    'description':
                """
                Adds a many2one_preview widget that shows a small eye icon next to a many2one field.
                Hovering it (or tapping it on touch devices) opens a compact card of the linked record
                with its name, an optional image and any fields you choose, without leaving the form.
                Usage: widget="many2one_preview" with options
                {'preview_fields': 'email,phone,city', 'preview_image_field': 'avatar_128'}.
                Read-only: search, create and open work exactly as before.
                """,
    'depends': ['web'],
    'data': [],
    'assets': {
        'web.assets_backend': [
            'tbip_web_m2o_preview/static/src/**/*',
        ],
    },
    'images': ['tbip_web_m2o_preview/static/description/icon.png'],
    'installable': True,
    'license': 'LGPL-3',
}