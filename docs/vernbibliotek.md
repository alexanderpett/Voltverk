# Oppdater vernbiblioteket

**Utstyr → Verndata** åpner en liste over produsentprofilene som er i bruk på denne PC-en. Søk på en modell eller et artikkelnummer, for eksempel `2905744`. Utgaven vises oppe til høyre.

1. Klikk **Hent fra GitHub**. Voltverk laster ned [verndata-grenen](https://github.com/alexanderpett/Voltverk/tree/verndata) over HTTPS. Ingen prosjektfiler sendes. Uten nett kan du velge **Åpne ZIP…** og bruke en [nedlastet vernpakke](https://github.com/alexanderpett/Voltverk/archive/refs/heads/verndata.zip).
2. Les endringslisten. En utgående artikkel forsvinner fra fremtidige valg. En eksisterende tegning beholder produktdata og innstillinger. Avslutt med **Lukk** for å avbryte.
3. Klikk **Installer oppdatering** for å erstatte produsentkatalogen. Åpne vernvelgeren på nytt. For å oppdatere et montert vern velger du produktet på nytt og kontrollerer innstillingene og beregningene i anlegget.
4. **Gjenopprett medfølgende…** går tilbake til katalogen i programversjonen. Egne profiler og lagrede anlegg beholdes.

Katalogen ligger i den lokale utstyrsdatabasen. Den byttes i én transaksjon. En ufullstendig pakke, endrede data med samme utgavenummer, en eldre utgave eller en ID som kolliderer med en lokal profil blir avvist. SHA-256 oppdager avvik mellom indeksen og filene. Kontrollsummene i pakken kan ikke bevise hvem som har laget den. Bruk bare pakker med kjent opphav.

## Hva oppdateres?

- [Produsentprofilene](verndekning.md) inneholder identifikasjon, merkedata, produkter med kurvebånd, enkelte prøvepunkter og kilder. Ett produkt kan ha flere kanalinnstillinger.
- [IEC-referanser](iec-referanser.md), beregningsmetoder og godkjente kombinasjoner av beregningsmodell og vern følger programversjonen. Nye produkter med støttede data kan distribueres i katalogen. Nye beregningsmodeller krever programoppdatering.
- Et tidsbånd eller en terskel sier ikke i seg selv hvor lang tid vernet trenger for å bryte en lysbue. Kontroller [vilkårene for total brytetid](total-brytetid-kilder.md) i de aktuelle driftstilfellene.

## Bidra med nye produkter

[Produsentveiledningen](vernformater.md) beskriver ETIM xChange, felt, kilder og prøvedata. Vurder også referansetemperatur, belastning før prøven, polbruk og frekvens. Oppgi betingelser og strømområde for hver tidsgrense. Legg aldri inn foreløpige tider som øvre grenser.

Gjør endringer på en gren fra `verndata`. Lever én fil per produktvariant i `devices/`. Bruk UTF-8, desimalpunkt, ampere, volt og sekunder. Særskilte enheter står i feltnavnet, for eksempel `residual_ma` og `icu_ka`. Bevar ledende nuller i artikkelnummer og GTIN. Bruk ny stabil ID ved endret artikkel, utløser, poltall, merkestrøm eller kanalinnstilling. Legg ved henvisninger til åpne kilder, aldri kundedata eller selve produsentdokumentene.

Kjør disse kontrollene fra roten av verndata-grenen med Python 3.11 eller nyere.

```sh
python vern_exchange.py devices/v-phoenix-2905744-4A.json
python vern_exchange.py .
```

Første kommando kontrollerer én profil, andre kontrollerer hele katalogen mot indeksen. Ved ny utgave bygger forvalteren indeksen med for eksempel `python vern_exchange.py . --version 2026.12.2` og kontrollerer den på nytt. Versjonene sorteres som år, tosifret måned og løpenummer. Katalogen må gjennom faglig kontroll av dokumentasjon, grensepunkter og konsekvenser for beregninger før den gjøres tilgjengelig. Programmet leser bare indeksen og de navngitte JSON-filene i minnet. Det kjører ingen kode fra arkivet.
