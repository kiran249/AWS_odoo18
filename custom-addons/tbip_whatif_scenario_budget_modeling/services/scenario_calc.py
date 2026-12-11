"""Pure-python what-if calculation engine.

Everything in here is free of ORM dependencies so the arithmetic can be unit
tested in isolation and reused by any model (scenarios, sensitivity sweeps,
reports...).

A "base line" is a dict with the keys:
    amount       (float)  baseline amount, costs are positive numbers
    line_type    (str)    'revenue' or 'cost'
    is_variable  (bool)   True when the line follows volume growth

Driver percentages are expressed in percent (10.0 means +10 %).
"""
import math

REVENUE = "revenue"
COST = "cost"
DRIVERS = ("growth", "price", "cost")
_EPS = 1e-9


def driver_factor(percent):
    """Return the multiplicative factor of a percentage driver."""
    return 1.0 + (percent or 0.0) / 100.0


def apply_drivers_to_line(amount, line_type, is_variable, growth=0.0, price=0.0, cost=0.0):
    """Project one baseline amount under the given drivers.

    * volume growth applies to every *variable* line (revenue and cost)
    * price applies to revenue lines only
    * input cost applies to cost lines only
    """
    factor = driver_factor(growth) if is_variable else 1.0
    if line_type == REVENUE:
        factor *= driver_factor(price)
    elif line_type == COST:
        factor *= driver_factor(cost)
    return (amount or 0.0) * factor


def totals(lines):
    """Return (revenue, cost, net) for an iterable of line dicts."""
    revenue = 0.0
    cost_total = 0.0
    for line in lines:
        if line["line_type"] == REVENUE:
            revenue += line["amount"] or 0.0
        elif line["line_type"] == COST:
            cost_total += line["amount"] or 0.0
    return revenue, cost_total, revenue - cost_total


def project_lines(base_lines, growth=0.0, price=0.0, cost=0.0):
    """Return the projected copy of base_lines (same order)."""
    return [
        dict(
            line,
            amount=apply_drivers_to_line(
                line["amount"], line["line_type"], line.get("is_variable"), growth, price, cost
            ),
        )
        for line in base_lines
    ]


def scenario_totals(base_lines, growth=0.0, price=0.0, cost=0.0):
    return totals(project_lines(base_lines, growth, price, cost))


def delta_vs_base(base_value, value):
    """Return (delta, delta_percent) of value against base_value."""
    delta = (value or 0.0) - (base_value or 0.0)
    percent = (delta / abs(base_value) * 100.0) if abs(base_value or 0.0) > _EPS else 0.0
    return delta, percent


def rank_by_net(items, precision=0.005):
    """Rank (key, net) pairs.

    Returns {key: 'best' | 'worst' | 'only' | False}. When every scenario has
    the same net result nobody is flagged.
    """
    items = list(items)
    if not items:
        return {}
    if len(items) == 1:
        return {items[0][0]: "only"}
    nets = [net for _key, net in items]
    best, worst = max(nets), min(nets)
    if best - worst <= precision:
        return {key: False for key, _net in items}
    result = {}
    for key, net in items:
        if abs(net - best) <= precision:
            result[key] = "best"
        elif abs(net - worst) <= precision:
            result[key] = "worst"
        else:
            result[key] = False
    return result


def driver_values(range_min, range_max, step, max_steps=1000):
    """Values from range_min to range_max (inclusive) by step."""
    if step <= 0:
        raise ValueError("Step must be strictly positive.")
    if range_max < range_min:
        raise ValueError("Range maximum must be greater than or equal to the minimum.")
    count = int(math.floor((range_max - range_min) / step + _EPS))
    if count + 1 > max_steps:
        raise ValueError("Too many steps (%s > %s)." % (count + 1, max_steps))
    values = [round(range_min + i * step, 6) for i in range(count + 1)]
    if values[-1] < range_max - 1e-6:
        values.append(round(range_max, 6))
    return values


def _assumptions(fixed, driver=None, value=None):
    values = {d: float((fixed or {}).get(d) or 0.0) for d in DRIVERS}
    if driver:
        values[driver] = value
    return values


def solve_break_even(base_lines, driver, fixed):
    """Exact driver value for which the net result is zero.

    The net result is linear in any single driver, so two evaluations are
    enough. Returns None when the driver has no effect on the net result.
    """
    if driver not in DRIVERS:
        raise ValueError("Unknown driver %r" % driver)
    a0 = _assumptions(fixed, driver, 0.0)
    a1 = _assumptions(fixed, driver, 100.0)
    n0 = scenario_totals(base_lines, a0["growth"], a0["price"], a0["cost"])[2]
    n1 = scenario_totals(base_lines, a1["growth"], a1["price"], a1["cost"])[2]
    slope = (n1 - n0) / 100.0
    if abs(slope) <= _EPS:
        return None
    return -n0 / slope


def sensitivity_table(base_lines, driver, fixed, range_min, range_max, step, max_steps=1000):
    """Sweep one driver while the two others stay at their fixed value.

    Returns a dict with base_net (net at the fixed point), rows, best, worst
    and break_even (exact value, may be outside the swept range).
    """
    if driver not in DRIVERS:
        raise ValueError("Unknown driver %r" % driver)
    fixed_values = _assumptions(fixed)
    base_net = scenario_totals(
        base_lines, fixed_values["growth"], fixed_values["price"], fixed_values["cost"]
    )[2]
    rows = []
    for value in driver_values(range_min, range_max, step, max_steps=max_steps):
        a = _assumptions(fixed_values, driver, value)
        revenue, cost_total, net = scenario_totals(base_lines, a["growth"], a["price"], a["cost"])
        rows.append({
            "driver_value": value,
            "revenue": revenue,
            "cost": cost_total,
            "net_result": net,
            "delta_net": net - base_net,
            "is_base": abs(value - fixed_values[driver]) < 1e-6,
        })
    best = max(rows, key=lambda r: r["net_result"]) if rows else None
    worst = min(rows, key=lambda r: r["net_result"]) if rows else None
    return {
        "base_net": base_net,
        "rows": rows,
        "best": best,
        "worst": worst,
        "break_even": solve_break_even(base_lines, driver, fixed_values),
    }
