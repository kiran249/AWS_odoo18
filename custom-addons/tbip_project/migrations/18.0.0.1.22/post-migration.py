import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Seed the Beneficiary Location Breakdown from each project's existing
    Physical Project Location as a single 100% row.

    Without this, every project that already carries a location would open the
    tab with an empty table, and the 100%-total constraint would block the next
    save until someone re-entered the location by hand. One row per project,
    only where a Province is already set and no breakdown exists yet.
    """
    cr.execute("""
        INSERT INTO project_geo_allocation
            (project_id, sequence, province_id, district_id, sub_district_id,
             village_id, location_id, percentage, amount,
             create_uid, write_uid, create_date, write_date)
        SELECT
            p.id, 10, p.province_id, p.district_id, p.sub_district_id,
            p.village_id,
            COALESCE(p.village_id, p.sub_district_id, p.district_id, p.province_id),
            100.0, COALESCE(p.cost_estimate_total, 0.0),
            1, 1, NOW(), NOW()
        FROM project_project p
        WHERE p.province_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM project_geo_allocation g WHERE g.project_id = p.id
          )
    """)
    _logger.info(
        "tbip_project: seeded %s Beneficiary Location Breakdown row(s) from the "
        "existing Physical Project Location", cr.rowcount)
