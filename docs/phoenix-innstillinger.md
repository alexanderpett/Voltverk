# Phoenix Contact CBM og CBMC på 24 V DC

**Velg artikkel og still inn strømmen for hver kanal.** I tabellene er In den lagrede kanalstrømmen. En CBM E8 kan for eksempel ha 2 A på kanal 1 og 6 A på kanal 2. De to kanalene får ulike strømgrenser med samme tidskarakteristikk. Phoenix Contact beskriver ingen justerbar utkoblingstid eller alternativ tidskurve for artiklene nedenfor.

## Kanalvalg og datablad

Artikkelnumrene lenker til databladene. Sidetallene gjelder utgavene hentet 12. desember 2026. Se «Load circuit → Shutdown time» og «Trigger characteristic in the DC range» hvis sidenumrene er endret.

| Artikkel | Utførelse | Valg per kanal | Fabrikkinnstilling | Data / kurve, side |
| --- | --- | --- | --- | --- |
| [2905744](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbm-e8-24dc05-10a-no-r-2905744?type=pdf#page=9) | CBM E8 NO-R, 8 kanaler | 0,5 · 1 · 2 · 4 · 6 · 10 A | 0,5 A, av | 2–3 / 9–10 |
| [2905743](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbm-e4-24dc05-10a-no-r-2905743?type=pdf#page=8) | CBM E4 NO-R, 4 kanaler | 0,5 · 1 · 2 · 4 · 6 · 10 A | 0,5 A, av | 2–3 / 8–9 |
| [2906031](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbmc-e4-24dc1-4a-no-2906031?type=pdf#page=8) | CBMC E4 NO | 1–4 A i trinn på 1 A | 4 A, av | 2–3 / 8 |
| [2906032](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbmc-e4-24dc1-10a-no-2906032?type=pdf#page=8) | CBMC E4 NO | 1–10 A i trinn på 1 A | 4 A, av | 2–3 / 8 |
| [2908716](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbmc-e4-24dc1-10a-no-c-2908716?type=pdf#page=8) | CBMC E4 NO-C | 1–10 A i trinn på 1 A, kan leveres låst | Etter bestilling | 2–3 / 8 |
| [2910411](https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-cbmc-e4-24dc1-10a-iol-2910411?type=pdf#page=11) | CBMC E4 IOL | 1–10 A i trinn på 1 A | 4 A, av | 3–4 / 11 |

## Slik leses strøm–tid-kurven

| Serie | Strøm gjennom kanalen | Elektronisk utkobling |
| --- | --- | --- |
| CBM E8 og E4 | 1,1 til og med 1,3 × In | Typisk 30 s, oppgitt område 29,5–30,5 s |
| CBM E8 og E4 | Over 1,3 × In | Typisk 20 ms, oppgitt område 5–50 ms |
| CBMC E4 | 1,2 til og med 2 × In | 1 s |
| CBMC E4 | Kortslutning over 2 × In | Høyst 10 ms |

**Eksempel med CBM E8 stilt på 4 A.** Fra 4,4 til og med 5,2 A er typisk tid 30 s. Først over 5,2 A gjelder det raske trinnet. Aktiv strømbegrensning ligger typisk ved 6 A. Dette tilsvarer 1,5 × In for trinnene 2, 4, 6 og 10 A. På 0,5 og 1 A ligger begrensningen typisk ved 2 × In. Det forklarer hvorfor produsenten viser to diagrammer. CBMC-databladene viser en egen karakteristikk og oppgir ingen slik begrensningsfaktor.

**Er 12 s en eldre innstilling?** For 2905744 viser også de arkiverte Phoenix Contact-databladene fra [2017, side 3 og 5](https://media.soselectronic.com/KatList/Phoenix/2905744.pdf#page=3) og [2025, side 3 og 9–10](https://docs.rs-online.com/c3eb/0900766b8171ed4d.pdf#page=3) samme 30 s og 20 ms. Tidsaksen er logaritmisk. Den stopper ved 10 ms i dagens diagram, mens talltabellen angir nedre grense 5 ms. Ingen av disse kildene dokumenterer et trinn på 12 s.

## Hva kan endres på enheten?

- **CBM NO-R** har en strømvelger og en knapp per kanal. Den lagrede verdien gjelder til ny verdi bekreftes ved å holde knappen inne i ett sekund. Merkestrømsassistenten varsler med gult og grønt blink hvis valgt trinn er for lavt for lasten. Felles forvarsel ved over 80 % av In og 10 s sperretid etter utkobling er faste funksjoner. Fallende flanke på RST tilbakestiller feilutløste kanaler. Manuelt avslåtte kanaler forblir av. Se [MNR 9067103-04, side 1–2, avsnitt 4–7](https://www.phoenixcontact.com/product/product/MjkwNTc0NA/downloads/7643830?_realm=us&_locale=en-US).
- **CBMC NO og NO-C** har én knapp per kanal. Hold knappen i over to sekunder for å åpne programmering, bruk korte trykk for å velge trinn og hold igjen i over to sekunder for å lagre. Programmering avsluttes etter 60 s uten aktivitet. Bestillingssuffikset FIX sperrer endring av kanalstrøm. Signalkontakten NO åpner ved feilutkobling eller spenning utenfor området. NO2 åpner også ved manuelt avslått kanal. Kontroller bestilt utførelse. Sperretiden etter feil er 5 s. Se [MNR 9072677-03, side 1, avsnitt 5–6](https://www.phoenixcontact.com/product/product/MjkwODcxNg/downloads/11326119?_realm=us&_locale=en-US).
- **CBMC IOL** gir flere valg for betjening og oppstart. [Brukerhåndbok 108147_en_00, side 10, 19–25 og 29](https://www.phoenixcontact.com/product/product/MjkxMDQxMQ/downloads/3941529?_realm=us&_locale=en-US#page=23) beskriver parametrene nedenfor. Sykliske kommandoer går tapt ved spenningsbortfall.

| IO-Link-indeks, desimal | Innstilling | Omfang |
| --- | --- | --- |
| 3328 | Ved spenningsretur brukes sist lagrede tilstand fra knapp eller asyklisk skriving (standard), eller alle kanaler av | Hele enheten |
| 3329 | Kanal av eller på | Per kanal |
| 3330 | Tillat lokal programmering (standard) eller sperr endring av strøm | Per kanal |
| 3331 | Merkestrøm i hele ampere | Per kanal |
| 12 | Bit 1 sperrer opplasting til master, bit 2 sperrer lokal strømjustering, bit 3 sperrer all knappebetjening. Alle tre sperrer er av ved levering | Hele enheten |

## Kontroller før dimensjonering

- **Samlet last og temperatur.** CBM E8 har grenser på 80, 60, 50 og 40 A ved henholdsvis 40, 50, 60 og 70 °C. Over 40 A kreves begge IN+. Ved 80 A oppgis minst 2 × 6 mm². Manualen angir maksimalt 70 A for UL 2367. CBM E4 har 40 A ved 70 °C. CBMC E4 med 1–4 A har 16 A samlet. For 1–10 A gjelder 40, 36, 32, 28 og 24 A ved henholdsvis 35, 41, 47, 54 og 60 °C.
- **Driftsspenning.** CBM-databladene oppgir 16,5–30 V DC, mens monteringsanvisningen fra 2020 oppgir 18–30 V DC. Kontroller aktuell utgave ved drift under 18 V. CBMC-databladene oppgir 18–30 V DC.
- **Forsyning og utkobling.** Databladene oppgir 300 A kortslutningskoblingsevne og krav om forankoblet sikring dersom strømforsyningens maksimalstrøm overstiger denne verdien. Kontroller også at tilgjengelig feilstrøm faktisk når kurvetrinnet. Måletoleransen for strøm gir ingen egen tidsmargin. Elektronisk utkoblingstid dokumenterer ikke alene total brytetid i et lysbuestudium.
