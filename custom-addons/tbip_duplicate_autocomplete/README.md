# TBIP Duplicate Autocomplete

Reusable OWL field widget that renders any Char field with an autocomplete
dropdown of existing matching records. Helps prevent duplicate creation
across any model that has a "name-like" field.

## Installation

Add `tbip_duplicate_autocomplete` to your addons path. Install once. This
module ships infrastructure only — no views are modified and no data is
seeded.

## Usage

Apply the widget in any form view on the field the user types into:

```xml
<field name="name"
       widget="duplicate_name_autocomplete"
       options="{
           'display_fields': ['id', 'name', 'city', 'country_id', 'email', 'vat'],
           'on_select': 'open'
       }"/>
```

## Options

| Option           | Type     | Default                       | Purpose                                                             |
| ---------------- | -------- | ----------------------------- | ------------------------------------------------------------------- |
| `model`          | string   | current record's model        | Model to search                                                     |
| `search_field`   | string   | current field name            | Field used for the `ilike` search                                   |
| `display_fields` | array    | `['id', 'name']`              | Fields fetched and shown in each suggestion row                     |
| `domain`         | array    | `[]`                          | Extra domain applied on top of the `ilike` filter                   |
| `min_chars`      | number   | `2`                           | Minimum characters before searching                                 |
| `limit`          | number   | `10`                          | Max suggestions to show                                             |
| `on_select`      | string   | `open`                        | `"open"` (navigate to record) or `"fill"` (autofill current field)  |

## Examples

### res.partner name (typical duplicate-prevention on contact form)

```xml
<xpath expr="//sheet//h1/field[@name='name']" position="attributes">
    <attribute name="widget">duplicate_name_autocomplete</attribute>
    <attribute name="options">{
        "display_fields": ["id", "name", "city", "country_id", "email", "vat"],
        "on_select": "open"
    }</attribute>
</xpath>
```

### hr.employee

```xml
<xpath expr="//field[@name='name']" position="attributes">
    <attribute name="widget">duplicate_name_autocomplete</attribute>
    <attribute name="options">{
        "display_fields": ["id", "name", "work_email", "department_id", "job_title"]
    }</attribute>
</xpath>
```

### product.template with active + sale filter

```xml
<attribute name="widget">duplicate_name_autocomplete</attribute>
<attribute name="options">{
    "display_fields": ["id", "name", "default_code", "categ_id"],
    "domain": [["active", "=", true], ["sale_ok", "=", true]],
    "min_chars": 3
}</attribute>
```

### account.analytic.account — autofill instead of open

```xml
<attribute name="widget">duplicate_name_autocomplete</attribute>
<attribute name="options">{
    "display_fields": ["id", "name", "code", "plan_id"],
    "on_select": "fill"
}</attribute>
```

## Behavior notes

* Search is case-insensitive (`ilike`) but accent-sensitive.
* The current record is auto-excluded from suggestions (so editing an
  existing record doesn't suggest itself).
* Many2one values in `display_fields` are auto-unwrapped from
  `[id, display_name]` to just the display name.
* On any search failure the widget silently returns no suggestions
  rather than blocking typing.

## Author

Techno Brain Group · LGPL-3
