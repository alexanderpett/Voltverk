# Elektroniske vern for 24 V DC

Marker vernet i enlinjeskjemaet og klikk **Velg vern…** i egenskapspanelet. Søk etter artikkelnummer, for eksempel **2905744**, og velg kanalstrøm. Bruk ett vernsymbol per beskyttet avgang. En fysisk åttekanalsenhet kan ha forskjellige innstillinger på de åtte kanalene. Gi derfor hver avgang en entydig identifikasjon.

Biblioteket har 75 kanalprofiler for 17 artikler fra ABB og Phoenix Contact. Velg **Utgangskanal** på flerkanalsvern og **Kanalstrøm In** der strømmen kan stilles inn. Kurven følger den valgte kanalprofilen. Se [ABB EPD24](abb-epd24-innstillinger.md), [Phoenix Contact CBM og CBMC](phoenix-innstillinger.md) og [innstillinger for AC-vern](innstillingsdekning.md).

## Sammenlign to kanalinnstillinger

- Under **Sammenlign DC-vern** kan du legge en ekstra kurve over den valgte. Sammenligningen bytter ikke vern i anlegget. **Innkoblingsstrøm** og **Ik i kabelenden** legger bare til markører.
- Når diagrammet bare viser elektroniske DC-vern, kan **× In** vise hver kurve i forhold til sin egen kanalstrøm. Ved 1,5 × In er strømmen 3 A for en 2 A-kanal og 9 A for en 6 A-kanal. Markørene følger valgt vern. Under diagrammet vises avlesningsstrømmen for begge vernene. Slå av **× In** for å sammenligne ved samme strøm i ampere.
- Trinnene viser produktets oppgitte områder og tider. **>** betyr at terskelen må overskrides. Voltverk interpolerer ingen tider mellom trinnene. Slå av **Antatt forløp** for å skjule stiplede hjelpelinjer. En forlengelse forbi typisk strømbegrensning gir ingen bekreftet utkoblingstid.

## Prøv Phoenix Contact CBM E8 med 2 A på én kanal

Velg **CBM E8 24DC/0.5-10A NO-R** med **2 A** og åpne strøm–tid-diagrammet for et 24 V DC-nett.

| Strøm i kanalen | Oppgitt utkoblingstid |
| --- | --- |
| 2,2 til og med 2,6 A | 29,5–30,5 s, typisk 30 s |
| Over 2,6 A og opp til typisk strømbegrensning | 5–50 ms, typisk 20 ms |

Strømbegrensningen ved 2 A innstilling er typisk 3 A. Produsenten angir 300 A kortslutningskoblingsevne for enheten. Dette er tre forskjellige størrelser. Kontroller strømforsyningens maksimale strøm og behov for forankoblet sikring. For 80 A samlet kreves dobbel IN+ med minst 2 × 6 mm² og hensyn til temperatur. Ved 40, 50, 60 og 70 °C oppgir produsenten henholdsvis 80, 60, 50 og 40 A.

| Serie | Utganger | Valg per kanal i ampere | Kilde |
| --- | ---: | --- | --- |
| CBM E8 NO-R | 8 | 0,5 · 1 · 2 · 4 · 6 · 10 | [2905744](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbm-e8-24dc05-10a-no-r-2905744) |
| CBM E4 NO-R | 4 | 0,5 · 1 · 2 · 4 · 6 · 10 | [2905743](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbm-e4-24dc05-10a-no-r-2905743) |
| CBMC E4 NO, 1–4 A | 4 | 1 · 2 · 3 · 4 | [2906031](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbmc-e4-24dc1-4a-no-2906031) |
| CBMC E4, 1–10 A | 4 | Hele trinn fra 1 til 10 | [NO 2906032](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbmc-e4-24dc1-10a-no-2906032) · [NO-C 2908716](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbmc-e4-24dc1-10a-no-c-2908716) · [IOL 2910411](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbmc-e4-24dc1-10a-iol-2910411) |

På hver produktside står tidene under **Technical data → Electrical properties → Load circuit → Shutdown time**. CBM har aktiv strømbegrensning. CBMC har egne utkoblingsdata med 1 s i området 1,2–2 × In og maksimalt 10 ms ved kortslutning over 2 × In.

## ABB EPD24

| Serie | Utganger | Valg per kanal i ampere | Virkemåte |
| --- | ---: | --- | --- |
| [EPD24-TB-101](https://library.e.abb.com/public/2ff88bf66ae66ce3c125784500273cee/2CDC444002D0201.pdf#page=4) | 1 | 0,5 · 1 · 2 · 3 · 4 · 6 · 8 · 10 · 12 | Fast verdi per artikkel. Typisk 3 s ved overlast. Aktiv strømbegrensning avhengig av merkestrøm. |
| [EPD24-E4 1-10](https://new.abb.com/products/2CDE601102R0110/epd24-e4-1-10) | 4 | Hele trinn fra 1 til 10 | Tidsstyrt. Ved 23 °C og 24 V er typiske tider 3 s, 0,5 s, 0,1 s, 12 ms og 2 ms når strømmen passerer henholdsvis 1,05, 1,35, 2, 2,5 og 3 × In. |
| [EPD24-A4 0.5-12](https://new.abb.com/products/2CDE601102R0512/epd24-a4-0-5-12) | 4 | 0,5 · 1 · 2 · 3 · 4 · 5 · 6 · 8 · 10 · 12 | Aktiv strømbegrensning. Typisk 3 s ved 1,2 × In. Ved kortslutning oppgir ABB typisk 10 ms–1 s avhengig av strøm og innstilling. |

[ABB 9AKK108467A7088 rev. B, side 11 og 14–15](https://library.e.abb.com/public/0f60694c843848e383a5c844cdfa6043/9AKK108467A7088_Rev_B.pdf#page=11) angir alle innstillingsverdiene for E4 og A4. Begge tabellene omfatter 6 A, som er utelatt fra produktkortets kortere liste på nett. Kontroller at databladet gjelder den faktiske utgaven.

For TB-101 er referansetemperaturen 25 °C. Ved tett montering uten konveksjon angir ABB høyst 80 % ved kontinuerlig drift. [ABB 2CDC114102L0201, side 3](https://library.e.abb.com/public/cde4a94bcbbc413485443385f409f11c/2CDC114102L0201.pdf#page=3) viser også 18 prøver med CP-C.1-strømforsyninger. For et TB-101 på 6 A målte ABB 104 ms med 10 A-kilden og 127,46 ms med 20 A-kilden. Ampereverdiene beskriver strømforsyningene. Siden kortslutningsstrømmene mangler, står disse tidene bare i produktmerknadene.

## Bruk og avgrensninger

- Voltverk lagrer artikkel, valgt innstilling, driftsspenningsområde, antall kanaler, kilde og ETIM-klasse EC003538 (10.0). Ulike kanalvalg for samme artikkel har egne profil-ID-er og felles GTIN der produsenten har publisert dette.
- Kontroller kanalvalg, strømbegrensning i kilden, samtidig belastning av hele modulen, temperatur, eventuelle forankoblede vern og ledningsbeskyttelse separat. Voltverk grupperer ikke kanalene automatisk til én fysisk modul.
- Typisk utkoblingstid, kortslutningskoblingsevne og strømbegrensning dokumenterer ikke alene total brytetid for en installert vernkjede. Disse profilene kan derfor ikke i seg selv gi godkjent kortslutningsbeskyttelse, selektivitet eller lysbueberegning.
