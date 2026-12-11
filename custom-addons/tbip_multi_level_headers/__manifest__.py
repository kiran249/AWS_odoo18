{
    'name': 'ImpactPRO Multi Level Header',
    'version': '18.0.1.0.4',
    'summary': 'Generic reusable widget that adds spanning group-header labels above any One2many list columns.',
    'description': """
        Provides the `multi_header_group` field widget.
        Drop it on any One2many / Many2many field and configure column groups via
        the `options` attribute or a computed JSON field — no Python changes required.
        Usage
        -----
        <!-- Dynamic (Python-computed year labels) -->
        <field name="my_groups_json" invisible="1"/>
        <field name="line_ids"
               widget="multi_header_group"
               nolabel="1"
               options='{"groups_field":"my_groups_json", "row_col_count":1}'>
          <list editable="bottom">...</list>
        </field>

        <!-- Static -->
        <field name="line_ids"
               widget="multi_header_group"
               nolabel="1"
               options='{
                   "groups":[{"label":"Q1","columns":["a","b","c"],"color":"#3b82f6"},
                              {"label":"Q2","columns":["d","e","f"],"color":"#3b82f6"}],
                   "row_col_count":1}'>
          <list editable="bottom">...</list>
        </field>

        Options
        -------
        groups_field   Name of a Char field on the parent record holding a JSON array
                       of group definitions (computed in Python). Takes priority over groups.
        groups         Static array of group definitions (inline in XML).
        row_col_count  Number of fixed left columns before the first group (default 1).

        Group definition keys
        ---------------------
        label    Text shown in the spanning header cell. Empty string = spacer.
        columns  List of field names under this group (span auto-calculated).
        span     Explicit column count (alternative to columns).
        color    Background hex color (e.g. "#3b82f6"). White text applied automatically.
    """,
    'category': 'Technical',
    'author': 'Techno Brain Group',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['web'],
    'data': [],
    'assets': {
        'web.assets_backend': [
            'tbip_multi_level_headers/static/src/css/tbip_header_grouping_widget.css',
            'tbip_multi_level_headers/static/src/js/tbip_header_grouping_widget.js',
            'tbip_multi_level_headers/static/src/xml/tbip_header_grouping_widget.xml',
        ],
    },
    'images': 'tbip_multi_level_headers/static/description/icon.png',
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
