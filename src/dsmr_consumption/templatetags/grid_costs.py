from django import template

from dsmr_consumption.grid import FIELDS, net

register = template.Library()


@register.filter
def fixed_rows(data):
    parts = {k: data.get(k) or 0 for k in FIELDS}
    fixed = data.get("fixed_cost") or 0
    if not any(parts.values()):
        return [("Vaste kosten", fixed)] if fixed else []
    return [
        ("Vastrecht leverancier", fixed - net(parts)),
        ("Netbeheer stroom", parts["grid_electricity"]),
        ("Netbeheer gas", parts["grid_gas"]),
        ("Vermindering energiebelasting", -parts["tax_reduction"]),
    ]


@register.filter
def annual_rows(annual):
    if not any(annual.values()):
        return []
    return [
        ("Netbeheer stroom", annual["grid_electricity_annual"]),
        ("Netbeheer gas", annual["grid_gas_annual"]),
        ("Vermindering energiebelasting", -annual["tax_reduction_annual"]),
    ]
