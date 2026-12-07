Change Log
==========

Version 18.0.1.0.1
-------------------
- Module folder renamed to ``tbip_metabase_api`` to match the asset paths,
  template names, icon and settings keys it already used
- Sync Dashboards and Test Connection report with a notification instead of
  raising an error, so synced dashboards are no longer rolled back
- Sync matches archived dashboards too (no duplicate-ID error on re-sync)
- Sync falls back to Metabase's search API when the dashboard list endpoint
  is not available
- Dashboard viewer uses Odoo's rpc helper

Version 18.0.1.0.0
-------------------
- Initial release with API Key + Signed JWT embedding
- Metabase connection settings in Odoo Settings (Site URL, API Key, Secret Key, Token Expiry)
- **Test Connection** button to verify API key works
- **Sync Dashboards** button to auto-import all dashboards from Metabase via API
- Per-dashboard **Check Embedding Status** button (uses API to verify if embedding is published)
- Per-dashboard **Open in Metabase** button (opens dashboard in new tab)
- SQL constraint to prevent duplicate Metabase Dashboard IDs
- ``enable_embedding`` field with visual ribbon warning if not enabled
- JWT tokens generated server-side with configurable expiry
- Secret key masked in settings UI
- Group-based access control per dashboard
- Tab-based dashboard viewer in Odoo backend with signed JWT iframe URLs
