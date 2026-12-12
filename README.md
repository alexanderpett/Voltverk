# Voltverk · Vernbibliotek

[**Last ned biblioteket**](https://github.com/alexanderpett/Voltverk/archive/refs/heads/verndata.zip) · [Artikkelindeks](index.json) · [Produsentveiledning](docs/vernformater.md) · [Til Voltverk](https://github.com/alexanderpett/Voltverk/tree/main)

**2026.12.1** · 1 355 profiler · 1 297 artikler · ABB, Eaton, Phoenix Contact, Schneider Electric og Siemens

I Voltverk med katalogstøtte åpner du **Utstyr → Verndata → Hent fra GitHub**. Se gjennom endringene før du installerer. [Slik oppdaterer du uten nett og går tilbake til medfølgende utgave.](docs/vernbibliotek.md)

| [ABB EPD24 · 4 A](devices/v-abb-2CDE601101R2004.json) | [Phoenix Contact CBM E8 · 4 A](devices/v-phoenix-2905744-4A.json) |
| :--- | :--- |
| [![ABB EPD24 med utkoblingspunkter ved overlast og strømbegrensning](docs/abb-epd.png)](docs/abb-epd.png) | [![Phoenix Contact med tersklene ved 4,4 A og over 5,2 A](docs/phoenix-cbm.png)](docs/phoenix-cbm.png) |

[24 V DC](docs/elektroniske-vern.md) · [Jordfeilvern](docs/nye-vern.md) · [Kurvegrunnlag per fabrikat](docs/verndekning.md) · [Total brytetid](docs/total-brytetid-kilder.md)

## Levere et vern

Ta utgangspunkt i en eksisterende [vernfil](devices/v-SE-A9F74316.json) eller lag et [utkast fra ETIM xChange](docs/vernformater.md). Én fil beskriver én produktvariant eller kanalinnstilling. Oppgi eksakt artikkelnummer, kilde, prøvetilstand, strømområde og hvilken tid produsenten måler.

```sh
python vern_exchange.py devices/v-SE-A9F74316.json
python vern_exchange.py .
```

Åpne et endringsforslag mot **verndata**. Send bare åpne produktverdier med kildelenker. Forvalteren kontrollerer opplysningene og [bygger indeksen](docs/vernbibliotek.md#bidra-med-nye-produkter) ved ny utgave.

[Profilskjema](device.schema.json) · [Indeksskjema](index.schema.json) · [Lisens for verktøyene](LICENSE)

Produktnavn og varemerker tilhører produsentene. En typisk tid, en magnetisk terskel eller et [IEC-prøvepunkt](docs/iec-referanser.md) dokumenterer alene ingen øvre total brytetid ved en bestemt lysbuestrøm.
