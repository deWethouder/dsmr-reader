from typing import ClassVar
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext, gettext_lazy as _

from dsmr_backend.mixins import ModelUpdateMixin


class EnergySupplierPrice(ModelUpdateMixin, models.Model):
    """
    Represents the price you are charged by your energy supplier. Prices are per unit, which is either one kWh or m3 gas
    """

    start = models.DateField(  # type: ignore[var-annotated]
        db_index=True,
        verbose_name=_("Contract start"),
    )
    end = models.DateField(  # type: ignore[var-annotated]
        db_index=True,
        verbose_name=_("Contract end"),
        help_text=_("Set to a far future date when there is not contract end."),
    )
    description = models.CharField(  # type: ignore[var-annotated]
        max_length=255,
        verbose_name=_("Contract name"),
        help_text=_("For your own reference, i.e. the name of your supplier"),
    )
    electricity_delivered_1_price = models.DecimalField(  # type: ignore[var-annotated]
        max_digits=11,
        decimal_places=6,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name=_("Tariff 1 delivered price (€/kWh)"),
        help_text=_("Set to zero when: Unused / Defined in other contract / Not applicable to your situation"),
    )
    electricity_delivered_2_price = models.DecimalField(  # type: ignore[var-annotated]
        max_digits=11,
        decimal_places=6,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name=_("Tariff 2 delivered price (€/kWh)"),
        help_text=_("Set to zero when: Unused / Defined in other contract / Not applicable to your situation"),
    )
    gas_price = models.DecimalField(  # type: ignore[var-annotated]
        max_digits=11,
        decimal_places=6,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name=_("Gas price (€/m³)"),
        help_text=_("Set to zero when: Unused / Defined in other contract / Not applicable to your situation"),
    )
    electricity_returned_1_price = models.DecimalField(  # type: ignore[var-annotated]
        max_digits=11,
        decimal_places=6,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name=_("Tariff 1 returned price (€/kWh)"),
        help_text=_("Set to zero when: Unused / Defined in other contract / Not applicable to your situation"),
    )
    electricity_returned_2_price = models.DecimalField(  # type: ignore[var-annotated]
        max_digits=11,
        decimal_places=6,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name=_("Tariff 2 returned price (€/kWh)"),
        help_text=_("Set to zero when: Unused / Defined in other contract / Not applicable to your situation"),
    )
    fixed_daily_cost = models.DecimalField(  # type: ignore[var-annotated]
        max_digits=11,
        decimal_places=6,
        default=0,
        verbose_name=_("Fixed daily costs (€/day)"),
        help_text=_(
            "Both positive and negative prices allowed. Set to zero when: Unused / Defined in other contract / "
            "Not applicable to your situation"
        ),
    )

    grid_electricity_annual = models.DecimalField(
        "Netbeheer stroom (€/jaar)", max_digits=12, decimal_places=4, default=0, validators=[MinValueValidator(0)]
    )
    grid_gas_annual = models.DecimalField(
        "Netbeheer gas (€/jaar)", max_digits=12, decimal_places=4, default=0, validators=[MinValueValidator(0)]
    )
    tax_reduction_annual = models.DecimalField(
        "Vermindering energiebelasting (€/jaar)",
        max_digits=12,
        decimal_places=4,
        default=0,
        validators=[MinValueValidator(0)],
    )

    supplier = models.CharField("Leverancier", max_length=120, blank=True)
    dynamic = models.BooleanField("Dynamisch stroomcontract", default=False)
    source = models.CharField("Prijsbron", max_length=24, choices=[("energyzero", "EnergyZero")], default="energyzero")
    interval = models.PositiveSmallIntegerField("Prijsinterval", choices=[(60, "Uur"), (15, "Kwartier")], default=60)
    dynamic_gas = models.BooleanField("Dynamisch gas (gasdag vanaf 06.00)", default=False)
    purchase_fee = models.DecimalField("Inkoopopslag €/kWh", max_digits=10, decimal_places=6, default=0)
    return_fee = models.DecimalField("Inhouding teruglevering €/kWh", max_digits=10, decimal_places=6, default=0)
    energy_tax = models.DecimalField("Stroombelasting €/kWh", max_digits=10, decimal_places=6, default=0)
    gas_fee = models.DecimalField("Gasopslag €/m³", max_digits=10, decimal_places=6, default=0)
    gas_tax = models.DecimalField("Gasbelasting €/m³", max_digits=10, decimal_places=6, default=0)
    vat = models.DecimalField("Btw afname (%)", max_digits=10, decimal_places=6, default=21)
    return_vat = models.DecimalField("Btw teruglevering (%)", max_digits=10, decimal_places=6, default=0)

    def __str__(self):
        return self.description or gettext("Energy supplier price contract")

    class Meta:
        default_permissions: ClassVar[tuple[str, ...]] = tuple()
        verbose_name = _("Energy supplier (price) contract")
        verbose_name_plural = _("Energy supplier (price) contracts")


class MarketDay(models.Model):
    source = models.CharField(max_length=24)
    day = models.DateField()
    interval = models.PositiveSmallIntegerField()
    prices = models.JSONField()
    fetched = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = (("source", "day", "interval"),)
