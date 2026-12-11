# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from . import models
from . import wizard


def populate_unrevisioned_name(env):
    env.cr.execute(
        "UPDATE procurement_plan"
        "SET unrevisioned_name = name "
        "WHERE unrevisioned_name is NULL"
    )
