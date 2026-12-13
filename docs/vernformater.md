# Fra produsentkatalog til vernfil

**Anbefaling til produsenter.** Behold produktidentiteten fra den eksisterende katalogen. Lever strøm–tid-data og prøvevilkår i en egen JSON-fil for hver vernvariant. En produsent som allerede leverer ETIM xChange, kan lenke til filen fra produktet. Voltverk leser profilene i `voltverk.protection/1`. Tabellen nedenfor beskriver hvordan en leverandør kan konvertere fra andre formater før levering.

## Lag et utkast fra ETIM xChange

En produsent med en xChange 2.0-katalog kan kjøre [vern_etim.py](../vern_etim.py) lokalt med Python 3.11 eller nyere. Verktøyet bruker bare standardbiblioteket. Her er et eksempel med et oppdiktet artikkelnummer.

```sh
python vern_etim.py katalog.json --order-code 00016 --manufacturer "Eksempel" --release 11.0 -o utkast.json
```

- Bruk en UTF-8-katalog av typen `FULL` med maksimalt 16 MiB og 20 000 produkter. Begrens utvalget ved eksport om nødvendig. Kontroller først formatet mot xChange-skjemaet.
- Oppgi eksakt artikkelnummer. Produsent og ETIM-utgave er valgfrie når treffet er entydig. Flere treff krever et smalere utvalg. Utelat `-o` for å se utkastet på skjermen. Eksisterende filer blir bevart.
- Verktøyet leser identitet og utvalgte egenskaper fra ETIM 10.0 eller 11.0 for automatsikring (`EC000042`), jordfeilbryter (`EC000003`), jordfeilautomat (`EC000905`), motorvernbryter (`EC000074`), effektbryter (`EC000228`) og apparatvern (`EC003538`). Det følger ingen nettlenker og leser ingen vedlegg.
- Resultatet er merket **DRAFT**. `profile` inneholder forslag til felter. `review_only` holder blant annet spenningsavhengig bryteevne, flere GTIN-alternativer og enkeltstående tidsverdier adskilt fra beregningsdata. `source` har katalog-ID og SHA-256 for sporbarhet.
- Kontroller forslaget mot databladet før du overfører feltene til en separat vernfil. Fyll ut stabil ID, navn, modell, kilder, manglende merkedata og dokumentasjon for aktuelle kontroller. Verktøyet utleder aldri merkestrøm fra modellnavn, DC fra «24 V» eller en kurve fra én utkoblingstid. Utkastet kan ikke legges direkte i vernbiblioteket.

## Hva som kan gjenbrukes

| Kilde | Hva den gir | Hva en vernfil i tillegg må beskrive |
|---|---|---|
| [ETIM xChange og BMEcat](https://www.etim-international.com/classification/exchange-format/) | Produktnummer, GTIN, klasse, egenskaper og vedlegg. xChange bruker JSON, BMEcat bruker XML. | Tidens betydning, nedre og øvre grense, innstillinger og gyldig strømområde. |
| [IEC 61360-1 og IEC CDD](https://webstore.iec.ch/en/publication/28560) og [ECLASS](https://eclass.eu/en/eclass-standard/basic-advanced) | Standardiserte egenskaper og klassifikasjon. ECLASS viser en effektbryter som eksempel på flat og hierarkisk struktur. | Koblingen mellom hver måleserie, utløser og konkret variant. Bevar original identifikator og enhet ved konvertering. |
| [IDTA 02003, tekniske data i Asset Administration Shell](https://industrialdigitaltwin.org/en/wp-content/uploads/sites/2/2025/03/IDTA-02003_Generic-Frame-for-Technical-Data.pdf) og [Eplan Data Portal](https://www.eplan.com/int/en/support/data-portal.html) | Strukturert utstyrsinformasjon fra en digital tvilling eller EDZ-artikkel. | Avtale om hvilken delmodell eller hvilket vedlegg som dokumenterer vernfunksjonen. Avklar rett til viderebruk. |
| [EPRI OpenDSS TCC_Curve](https://opendss.epri.com/TCC_Curve.html) | En tidsserie med antall punkter, `C_Array` og `T_Array` i sekunder. | Oppgi om første akse er ampere eller et multiplum av en innstilling. Enkeltserien alene identifiserer verken produktet eller begge grensene i et toleransebånd. |
| [CIM for Norge, Breaker](https://cim4.no/Models/Profiles/CoreEquipment/ConcreteClasses/Breaker/) og [Fuse](https://cim4.no/Models/Profiles/CoreEquipment/ConcreteClasses/Fuse/) | Nettobjekter, identitet, normalstilling og merkestrøm i en CIM-profil i IEC 61970-familien. | Referanse til vernets artikkel og korrekt kurve. Nettobjektets ID tilhører installasjonen. |
| [IEC 61850 og SCL](https://iec61850.dvl.iec.ch/) | Konfigurasjon og samspill mellom enheter i et automatiseringssystem. | En reléinnstilling må knyttes til den faktiske bryteren og øvrige ledd i utkoblingskjeden. |

## Eksempel fra ETIM for C16

Vi har sammenholdt skjemaet og eksempelfilen i [xChange 2.0](https://www.etim-international.com/wp-content/uploads/2025/11/ETIM-xChange_V2.0-2026-04-30.zip) med [ETIM 11.0, metrisk CSV](https://www.etim-international.com/wp-content/uploads/2026/11/ETIM-11.0-ALL-SECTORS-CSV-METRIC-EI-2026-12-02.zip). **Formatversjon, klassifikasjonsutgave og katalogversjon er tre forskjellige opplysninger.** ETIM 11.0 har 47 egenskaper for automatsikring, klasse `EC000042`, klasseversjon 10. Ingen av disse egenskapene angir et komplett bånd for total brytetid.

| Kilde på produktet i xChange | Felt under `data` i vernfilen |
|---|---|
| `ProductIdentification.ManufacturerName` og `ManufacturerProductNumber` | `manufacturer` og `order_code`. Behold innledende nuller. |
| `ProductIdentification.ProductGtin[]` | `gtin` for riktig handelsenhet, som tekst. |
| `EtimClassification[]` med `EtimClassCode` og `EtimReleaseVersion` | `etim_class` = `EC000042` og `etim_release` = `11.0` |
| `EF000227` = 16 A og `EF000889` = `EV000084` | `rating` = 16 og `characteristic` = `C` |
| `EF008618` og `EF005548` | `poles` er totalt poltall. Angi beskyttede poler særskilt i `pole_configuration`. |
| `EF027114` og `EF027115` | Icn ved henholdsvis 230 og 400 V AC. Bruk `icn_ka` sammen med riktig spenning, standard og kilde. Bevar eventuelle øvrige vilkår i underlaget. |

To fallgruver ved import er spesielt viktige.

- I [ETIM 10.0](https://www.etim-international.com/wp-content/uploads/2024/12/ETIM-10.0-ALL-SECTORS-CSV-METRIC-EI-2024-12-05.zip) var kodene for de samme Icn-spenningene henholdsvis `EF009556` og `EF009555`. En verdi ved 230 V gir i seg selv ingen dokumentasjon av enpolet bryteevne Icn1.
- For apparatvern i klasse `EC003538` gir `EF011922` aktiv strømbegrensning som faktor og `EF011925` utkoblingstid i **ms**. Én slik tid gir ingen kurve over alle strømmer. Oppgi hvilken kanal, strøm, spenning og lasttilstand tiden gjelder, og konverter ms til s.

I `ProductAttachments[]` kan leverandøren bruke `AttachmentDetails[].AttachmentUri` for kildelenker. xChange 2.0 skiller blant annet mellom datablad (`ATX003`), diagram (`ATX010`) og andre vedlegg (`ATX099`). Avtal bruken av sistnevnte for en vernfil med mottakeren. ETIM-kodene følger [ETIM Internationals lisens for klassifikasjonsmodellen](https://www.etim-international.com/classification/license-info/).

## Hvilke data bør produsenten levere?

1. Oppgi nøyaktig bestillingskode, utløser, merkestrøm, AC/DC, spenning og polkobling. Ved flere kanalinnstillinger må filens ID identifisere varianten entydig.
2. Oppgi dokumentnummer, revisjon, side eller tabell og nettadresse. Ved bruk av en veileder, ta med programversjon, alle relevante valg, temperatur og starttilstand. [ABB Curves](https://new.abb.com/low-voltage/support/software) og [Siemens SIMARIS curves](https://resources.sw.siemens.com/en-US/download-simaris-curves/) viser utløsekarakteristikker. [ABB SOC](https://www.lowvoltage-tools.abb.com/soc/) og [Schneiders koordineringsveileder](https://www.electrical-installation.org/enwiki/Coordination_between_circuit-breakers) dokumenterer kombinasjoner av apparater under angitte vilkår.
3. For et dokumentert tidsbånd angis `curve_points` som stigende rader med `[strøm i A, nedre tid i s, øvre tid i s]`. Bruk `curve_time_kind` lik `trip` for utløsertid og `clearing` bare der produsenten dekker tiden helt til strømmen er brutt. Legg ved `curve_ref` og `curve_conditions`. Bruk separate prøvedata ved diskrete utkoblingsprøver. Unngå å fylle hull med oppdiktede punkter.
4. Kontroller produktfilen mot `device.schema.json` ([JSON Schema 2020-12](https://json-schema.org/draft/2020-12)) og kjør `python vern_exchange.py devices/v-ARTIKKEL.json` med riktig filnavn. Send fil og kildereferanser til gjennomgang. Publiser kun materiale som kan deles.
5. Ved utgivelse bygger forvalteren `index.json` med ny versjon og SHA-256 per fil. Kjør `python vern_exchange.py .` i katalogroten for å kontrollere samsvar. En kontrollsum avdekker endringer i filen. Faglig kontroll av dataene og tillit til utgiveren må vurderes separat.
