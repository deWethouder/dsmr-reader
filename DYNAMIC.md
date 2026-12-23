# Dynamische energiecontracten

Deze uitbreiding van DSMR-reader 6.2.3 van Dennis Siemensma valt onder dezelfde [licentie](LICENSE.md). De uitbreiding is gericht op Nederlandse meters en Europe/Amsterdam.

## Instellen

1. Maak voor installatie een PostgreSQL-back-up. Voer de Django-migraties uit. De Docker-image doet dit bij het starten.
2. Open het beheer van energieleveranciers en voeg een contract toe. Kies een inclusieve periode, naam en leverancier. Vink dynamische stroom aan en kies uur of kwartier. Laat de vier vaste stroomprijzen op nul.
3. Vul bedragen in euro per kWh of m³ exclusief btw in. Controleer ook de btw voor teruglevering. Alle opslagen en belastingen starten op nul. Vul zelf de contractbedragen in. Vul vaste dagkosten en een eventuele vaste gasprijs inclusief btw in.
4. Gebruik bij optioneel dynamisch gas de gasopslag en gasbelasting en laat de vaste gasprijs op nul. De gasdag wisselt om 06.00 uur. Gebruik één gecombineerd contract per periode. Splits bij tariefwijzigingen.
5. Na opslaan haalt de DSMR-backend prijzen op. Controleer het logboek op ontbrekende gegevens.

EnergyZero is de standaard en momenteel de enige bron. De openbare API levert de marktprijs in het veld `base`. De leverancier is een apart vrij tekstveld. Zijn tarieven worden niet automatisch bepaald.

- Afname = (markt + inkoopopslag + stroombelasting) × (1 + btw / 100)
- Terugleververgoeding = (markt − inhouding) × (1 + teruglever-btw / 100)
- Gas = (markt + gasopslag + gasbelasting) × (1 + btw / 100)

Negatieve waarden blijven behouden. De dagkosten bestaan uit afname verminderd met terugleververgoeding plus gas en vaste kosten. Het model voert geen jaarlijkse saldering, staffels of afzonderlijke onbalansverrekening uit.

## Historische prijzen

De achtergrondtaak controleert elk halfuur op ontbrekende dagen. Complete prijsreeksen blijven lokaal bewaard. Gebruik voor oudere periodes eerst `python manage.py dsmr_dynamic_prices YYYY-MM-DD YYYY-MM-DD` en controleer de uitvoer. De beschikbaarheid van historische prijzen is beperkt. Importeer uitsluitend voor dagen met voldoende meetgegevens. Na een back-up kan de bestaande opdracht `python manage.py dsmr_stats_recalculate_prices` kosten in het hele archief opnieuw berekenen. Deze opdracht wijzigt ook dagen buiten het dynamische contract.

De berekening gebruikt ElectricityConsumption en de verbruiksintervallen van GasConsumption. Bewaar voldoende detail. Stroom wordt geboekt op het interval eindigend bij de meettijd. Kortere meetgaten worden aan dat interval toegerekend. Bij een reset, een te groot stroommeetgat of ontbrekende prijzen wordt geen dagbedrag verzonnen. De archiefverwerking wacht dan op herstel. Controleer de logmeldingen en herstel de meetgegevens of corrigeer de contractperiode. Het herstelcommando op basis van alleen dagstanden slaat dynamische dagen over.
