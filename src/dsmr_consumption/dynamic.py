"""Dutch dynamic contracts. Market rates exclude taxes and supplier charges."""

import logging
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import requests
from django.utils import timezone as clock

from dsmr_consumption.models.energysupplier import EnergySupplierPrice, MarketDay
from dsmr_consumption.models.consumption import ElectricityConsumption, GasConsumption

LOG = logging.getLogger("dsmrreader")
NL = ZoneInfo("Europe/Amsterdam")
DAY = timedelta(days=1)
INTERVALS = {15: "QUARTER", 60: "HOUR", 1440: "DAY"}


class IncompleteDay(LookupError):
    """Retry later instead of persisting an invented zero price."""


def bounds(day, interval):
    hour = 6 if interval == 1440 else 0
    return tuple(datetime.combine(d, time(hour), NL).astimezone(timezone.utc) for d in (day, day + DAY))


def validate(payload, day, interval):
    cursor, end = bounds(day, interval)
    prices = []
    for row in payload["base"]:
        stop = end if interval == 1440 else cursor + timedelta(minutes=interval)
        price = Decimal(str(row["price"]["value"]))
        if (
            datetime.fromisoformat(row["start"]) != cursor
            or datetime.fromisoformat(row["end"]) != stop
            or cursor >= end
            or not price.is_finite()
        ):
            raise ValueError(f"Invalid EnergyZero interval {cursor}")
        prices.append(str(price))
        cursor = stop
    if cursor != end:
        raise ValueError(f"Incomplete EnergyZero day {day}")
    return prices


def fetch(day, interval, source="energyzero"):
    if source != "energyzero":
        raise ValueError("Unsupported price source")
    key = dict(day=day, interval=interval, source=source)
    if MarketDay.objects.filter(**key).exists():
        return
    response = requests.get(
        "https://public.api.energyzero.nl/public/v1/prices",
        params={
            "date": day.strftime("%d-%m-%Y"),
            "interval": "INTERVAL_" + INTERVALS[interval],
            "energyType": "ENERGY_TYPE_GAS" if interval == 1440 else "ENERGY_TYPE_ELECTRICITY",
        },
        timeout=5,
    )
    response.raise_for_status()
    prices = validate(response.json(), day, interval)
    MarketDay.objects.get_or_create(**key, defaults={"prices": prices})


def required(day, contract):
    yield day, contract.interval
    if contract.dynamic_gas:
        yield day - DAY, 1440
        yield day, 1440


def run(scheduled_process):
    today = clock.now().astimezone(NL).date()
    # Tomorrow may not be published yet. Do not let it block today's data.
    from dsmr_stats.services import get_next_day_to_generate

    days = [today, today - DAY]
    if clock.now().astimezone(NL).hour >= 13:
        days.append(today + DAY)
    if EnergySupplierPrice.objects.filter(dynamic=True).exists() and ElectricityConsumption.objects.exists():
        days.append(get_next_day_to_generate())
    for day in dict.fromkeys(days):
        for contract in EnergySupplierPrice.objects.filter(dynamic=True, start__lte=day, end__gte=day):
            for date, interval in required(day, contract):
                if interval == 1440 and date > today:
                    continue
                try:
                    fetch(date, interval, contract.source)
                except (requests.RequestException, ValueError, KeyError, ArithmeticError, TypeError) as exc:
                    LOG.warning("EnergyZero %s (%s min): %s", date, interval, exc)
    scheduled_process.delay(minutes=30)


def rates(contract, day, interval):
    try:
        row = MarketDay.objects.get(day=day, interval=interval, source=contract.source)
    except MarketDay.DoesNotExist as exc:
        raise IncompleteDay(f"Missing market prices {day} ({interval} min)") from exc
    return [Decimal(p) for p in row.prices]


def electricity(contract, base):
    buy = (base + contract.purchase_fee + contract.energy_tax) * (1 + Decimal(contract.vat) / 100)
    sell = (base - contract.return_fee) * (1 + Decimal(contract.return_vat) / 100)
    return buy, sell


def gas(contract, base):
    return (base + contract.gas_fee + contract.gas_tax) * (1 + Decimal(contract.vat) / 100)


def current(contract, stamp, gas_only=False):
    local = stamp.astimezone(NL)
    day = local.date()
    if gas_only:
        if contract.dynamic_gas:
            contract.gas_price = gas(contract, rates(contract, day - DAY if local.hour < 6 else day, 1440)[0])
        return
    start, _ = bounds(day, contract.interval)
    slot = (stamp.astimezone(timezone.utc) - start) // timedelta(minutes=contract.interval)
    buy, sell = electricity(contract, rates(contract, day, contract.interval)[slot])
    contract.electricity_delivered_1_price = contract.electricity_delivered_2_price = buy
    contract.electricity_returned_1_price = contract.electricity_returned_2_price = sell


def calculate(contract, day, result):
    from dsmr_consumption.services import round_decimal

    start, end = bounds(day, contract.interval)
    step = timedelta(minutes=contract.interval)
    prices = [electricity(contract, p) for p in rates(contract, day, contract.interval)]
    # DSMR stores cumulative meter positions at the end of the compacted minute.
    fields = ("delivered_1", "delivered_2", "returned_1", "returned_2")
    records = ElectricityConsumption.objects.order_by("read_at").values_list("read_at", *fields)
    first = records.filter(read_at__lte=start).last()
    if first is None or start - first[0] > timedelta(minutes=2):
        raise IncompleteDay(f"No midnight anchor {day}")
    last = first
    costs = [Decimal(0), Decimal(0)]
    for row in records.filter(read_at__gt=start, read_at__lte=end).iterator():
        slot = (row[0] - start - timedelta(microseconds=1)) // step
        if row[0] - last[0] > step:
            raise IncompleteDay(f"Meter gap at {row[0]}")
        buy, sell = prices[slot]
        for i in (0, 1):
            used = row[i + 1] - last[i + 1]
            returned = row[i + 3] - last[i + 3]
            if min(used, returned) < 0:
                raise IncompleteDay(f"Meter reset at {row[0]}")
            costs[i] += used * buy - returned * sell
        last = row
    if last == first or (end <= clock.now() and end - last[0] > timedelta(minutes=2)):
        raise IncompleteDay(f"No final reading {day}")
    current(contract, min(clock.now(), end - timedelta(microseconds=1)))
    for i in (0, 1):
        key = "electricity" + str(i + 1)
        result[key + "_cost"] = round_decimal(costs[i])
        for offset, suffix in ((1, ""), (3, "_returned")):
            name = key + suffix
            result[name + "_start"] = first[i + offset]
            result[name + "_end"] = last[i + offset]
            result[name] = last[i + offset] - first[i + offset]
    result["electricity_merged"] = result["electricity1"] + result["electricity2"]
    result["electricity_returned_merged"] = result["electricity1_returned"] + result["electricity2_returned"]
    result["electricity_cost_merged"] = result["electricity1_cost"] + result["electricity2_cost"]
    if contract.dynamic_gas:
        calculate_gas(contract, day, result)
    result["total_cost"] = round_decimal(
        result["electricity_cost_merged"] + result.get("gas_cost", 0) + contract.fixed_daily_cost
    )


def calculate_gas(contract, day, result):
    from dsmr_consumption.services import round_decimal

    start, end = bounds(day, contract.interval)
    change, _ = bounds(day, 1440)
    before = gas(contract, rates(contract, day - DAY, 1440)[0])
    after = before if clock.now() < change else gas(contract, rates(contract, day, 1440)[0])
    contract.gas_price = before if clock.now() < change else after
    rows = GasConsumption.objects.filter(read_at__gte=start, read_at__lt=end).values_list(
        "read_at", "currently_delivered"
    )
    volume = cost = Decimal(0)
    for stamp, amount in rows:
        volume += amount
        cost += amount * (before if stamp < change else after)
    result["gas"] = volume
    result["gas_cost"] = round_decimal(cost)
    if "gas_end" in result:
        result["gas_start"] = result["gas_end"] - volume
