from datetime import date

import requests
from django.core.management.base import BaseCommand, CommandError

from dsmr_consumption import dynamic


class Command(BaseCommand):
    help = "Cache EnergyZero market prices for an inclusive range of contracted days."

    def add_arguments(self, parser):
        parser.add_argument("start", type=date.fromisoformat)
        parser.add_argument("end", type=date.fromisoformat)

    def handle(self, *args, **options):
        day = options["start"]
        if day > options["end"]:
            raise CommandError("Start must precede end")
        missing = 0
        while day <= options["end"]:
            for contract in dynamic.EnergySupplierPrice.objects.filter(dynamic=True, start__lte=day, end__gte=day):
                for target, interval in dynamic.required(day, contract):
                    try:
                        dynamic.fetch(target, interval, contract.source)
                    except (requests.RequestException, ValueError, KeyError, ArithmeticError, TypeError) as exc:
                        self.stderr.write(f"{target} ({interval} min): {exc}")
                        missing += 1
            day += dynamic.DAY
        if missing:
            raise CommandError(f"{missing} failed requests. See above.")
