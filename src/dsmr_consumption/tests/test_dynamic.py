from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from dsmr_consumption import dynamic
from dsmr_consumption.models.energysupplier import EnergySupplierPrice, MarketDay


class TestDynamic(TestCase):
    def test_dst(self):
        for day, count in [(date(2026, 3, 29), 92), (date(2026, 10, 25), 100)]:
            start, end = dynamic.bounds(day, 15)
            rows = []
            for _ in range(count):
                stop = start + timedelta(minutes=15)
                rows.append(dict(start=start.isoformat(), end=stop.isoformat(), price={"value": "-0.1"}))
                start = stop
            self.assertEqual(start, end)
            self.assertEqual(len(dynamic.validate({"base": rows}, day, 15)), count)
            for broken in (rows[:-1], rows[1:], rows + rows[:1]):
                with self.assertRaises(ValueError):
                    dynamic.validate({"base": broken}, day, 15)

    def test_negative_price(self):
        c = EnergySupplierPrice(
            supplier="Example",
            purchase_fee=Decimal("0.02"),
            energy_tax=Decimal("0.01"),
            return_fee=Decimal("0.01"),
            vat=21,
            return_vat=0,
        )
        self.assertEqual(dynamic.electricity(c, Decimal("-0.10")), (Decimal("-0.0847"), Decimal("-0.11")))

    def test_gas_switch(self):
        day = date(2026, 1, 1)
        for offset in (0, 1):
            MarketDay.objects.create(
                source="energyzero", interval=1440, day=day - timedelta(days=offset), prices=[str(offset + 1)]
            )
        c = EnergySupplierPrice(dynamic_gas=True, vat=0)
        change, _ = dynamic.bounds(day, 1440)
        dynamic.current(c, change - timedelta(seconds=1), True)
        self.assertEqual(c.gas_price, 2)
        dynamic.current(c, change, True)
        self.assertEqual(c.gas_price, 1)

    @patch("dsmr_consumption.dynamic.requests.get")
    def test_invalid_fetch(self, get):
        get.return_value.json.return_value = {"base": []}
        with self.assertRaises(ValueError):
            dynamic.fetch(date(2026, 1, 1), 60)
        self.assertFalse(MarketDay.objects.exists())

    def test_quarter_boundaries(self):
        from dsmr_consumption.models.consumption import ElectricityConsumption

        day = date(2026, 1, 1)
        contract = EnergySupplierPrice(dynamic=True, interval=15, vat=0)
        start, _ = dynamic.bounds(day, 15)
        MarketDay.objects.create(source="energyzero", day=day, interval=15, prices=["0.20", "-0.10"] + ["0"] * 94)
        for i in range(97):
            ElectricityConsumption.objects.create(
                read_at=start + timedelta(minutes=15 * i),
                delivered_1=min(i, 2),
                delivered_2=0,
                returned_1=0,
                returned_2=int(i >= 2),
                currently_delivered=0,
                currently_returned=0,
            )
        result = {}
        dynamic.calculate(contract, day, result)
        self.assertEqual(result["electricity1_cost"], Decimal("0.10"))
        self.assertEqual(result["electricity2_cost"], Decimal("0.10"))
        self.assertEqual(result["total_cost"], Decimal("0.20"))
        ElectricityConsumption.objects.filter(read_at=start + timedelta(minutes=15)).delete()
        with self.assertRaises(dynamic.IncompleteDay):
            dynamic.calculate(contract, day, {})

    def test_overlapping_contract(self):
        from dsmr_consumption.forms import EnergySupplierPriceForm

        day = date(2026, 1, 1)
        EnergySupplierPrice.objects.create(start=day, end=day, description="fixed")
        form = EnergySupplierPriceForm(
            data=dict(
                start=day - dynamic.DAY,
                end=day + dynamic.DAY,
                description="New",
                supplier="Example",
                source="energyzero",
                dynamic=True,
                interval=60,
                vat=21,
                return_vat=0,
                purchase_fee=0,
                return_fee=0,
                energy_tax=0,
                gas_fee=0,
                gas_tax=0,
                fixed_daily_cost=0,
                gas_price=0,
                electricity_delivered_1_price=0,
                electricity_delivered_2_price=0,
                electricity_returned_1_price=0,
                electricity_returned_2_price=0,
            )
        )
        self.assertFalse(form.is_valid())
        self.assertIn("Combineer", str(form.non_field_errors()))
