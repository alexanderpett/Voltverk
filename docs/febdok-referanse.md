# Sammenligning med Febdok for 690/230 V IT ved 60 Hz

Voltverk gjengir de avrundede effektverdiene på 690 V, laststrømmen på 230 V og den reaktive komponenten av transformatorens kortslutningsspenning. Beregnet spenningsfall i kabelen er 0,21 og 0,04 prosentpoeng høyere enn Febdok-avlesningene. Med den modellerte minimumssløyfen er kortslutningsstrømmen ved kursenden 4,5 % og 5,4 % høyere. Strømføringsevnen for de to kabelvariantene med metode E og vernets brytetid står uavklart.

## Slik gjentas beregningen

Referanseprosjektet har NEK 400:2022 som eksplisitt normgrunnlag, slik det står i Febdok-bildene. Nye prosjekter i Voltverk foreslår NEK 400:2026 og IEC 60364.

1. Åpne [referanseprosjektet](../examples/Febdok-referanse-230V-IT.voltverk). Det viser en generisk enlinje med 690 V IT, en transformator og en 150 m kurs til en 2 kW last. Prosjektet starter med BFOU 2×2,5/6. Velg **Kontroll → Beregn og kontroller** hvis resultatene ikke allerede er oppdatert.
2. Åpne **Kursdata** på W1. Bekreft L1–L2, 150 m, 35 °C og 60 Hz. Metode E og åtte kretser er registrert i eksemplet. Termisk dimensjonering av BFOU M og BFOU-E trenger den tilhørende metode E-tabellen og korreksjonsfaktorene. Det offentlige Draka-katalogvalget gir geometri, R90 for spenningsfall og X ved 60 Hz.
3. Åpne **Velg kabel** og prøv BFOU 2×6/6. Spenningsfallet oppdateres fra produktdataene. For den syntetiske feilberegningen velger du metallisk LL-sløyfe og oppgir R kald = 6,22 Ω/km, R varm = 7,94 Ω/km og X = 0,224 Ω/km for *hele lederparet*. Bruk Draka 2016 s. 62 og øvingsantakelsen om to like ledere med R20/R90 og X60 som referanse. For 2×2,5/6 er de tilsvarende verdiene 15,12, 19,28 og 0,258 Ω/km. Voltverk fjerner kabelfølsomt sløyfegrunnlag ved kabelbytte.
4. For å gjenta B.4-øvelsen for strømføringsevne, velg generell fast installasjon og oppgi en samlet korreksjonsfaktor **0,6545** med dokumentreferanse. Faktoren består av 1,10 for 35 °C, 0,85 for flere enn seks flerlederkabler og den oppgitte øvrige faktoren 0,70. Tabellen viser dette B.4-resultatet som en egen sammenligning.
5. Kjør følgende fra prosjektmappen for å gjenta sammenligningen i den samme beregningsmotoren. Testene leser den medfølgende prosjektfilen, prøver begge kabelvariantene og sammenligner mot selvstendige formler og oppgitte avrundede avlesninger.

```bash
python -m unittest discover -s tests -p test_febdok_reference.py -v
```

## 690 V og transformatorens merkedata

| Størrelse | Febdok | Voltverk eller åpen beregning |
|---|---:|---:|
| Aktiv effekt ved 2 500 A og cos φ 0,90 | 2 689 kW | 2 689,009 kW |
| Tilsynelatende effekt ved 2 500 A | 2 987,8 kVA | 2 987,788 kVA |
| Aktiv effekt ved 63 A og cos φ 0,90 | 67,76 kW | 67,763 kW |
| Tilsynelatende effekt ved 63 A | 75,29 kVA | 75,292 kVA |
| Reaktiv kortslutningsspenning, 100 kVA Dy11, 690/230 V | 2,828 % | 2,828427 % |

Effekttallene gjelder symmetrisk drift ved de to oppgitte strømmene, der *S* = √3 × *U* × *I* og *P* = *S* × cos φ. Testen bruker egne lastmodeller for de to driftspunktene. I den medfølgende enlinjen er 2 500 A og 63 A merkestrømmer, mens primær laststrøm står åpen i påvente av dokumentert inngangsgrunnlag for transformatoren. Feltforslaget for uₓ regner √(3² − 1²) % fra uₖ = 3 % og uᵣ = 1 %. Toleransene følger visningspresisjonen i Febdok, ±0,5 kW eller ±0,005 kW for de aktive effekttallene, ±0,05 kVA eller ±0,005 kVA for de tilsynelatende effekttallene og ±0,0005 prosentpoeng for uₓ.

**38 kA / cos φ 0,40** er en oppgitt **maksimal 3P-feil** ved 690 V, mens **21,4 kA / cos φ 0,38** er en oppgitt **minimal LL-feil** ved 690 V. De legges inn som to kildestudier med henholdsvis antatt cₘₐₓ = 1,10 og cₘᵢₙ = 0,95. Det gir 0,004613 + j0,010569 Ω per fase for 3P-maks og 0,011640 + j0,028333 Ω for hele LL-min-sløyfen. Testen kontrollerer innlesing, konvertering og at de øvrige grensene mangler. Selvstendig sammenligning på 690 V krever kildeimpedansene og driftstilstandene som lå bak avlesningene.

## Kursen på 230 V

Skjermbildene viser både bytte av tverrsnitt og bytte av kabelvariant. Først ligger det en Draka **BFOU M 2×2,5/6 Cu** på 150 m, deretter en **BFOU-E 2×6/6 Cu** på samme strekning. Begge er lagt etter referanseinstallasjonsmetode E. Voltverk-øvelsen bruker offentlige katalograder for BFOU. For en sammenligning på produktnivå trengs kabeldata for hver av de to konkrete variantene.

Lasten ligger mellom L1 og L2. Både håndberegningen og Voltverk gir **8,69565 A** i de to faselederne fra 2 000 W / 230 V, med 0 A i L3 og uten nøytralleder. Toleransen mot avlesningen 8,696 A er ±0,0005 A. Kursenden får en metallisk LL-feil. Ingen IT-jordfeil eller gjennomsluppet energi utledes fra den.

For spenningsfallet bruker Voltverk to like faseledere, nominell laststrøm og Draka-tabellens R90, 9,64 og 3,97 Ω/km per leder. Ved cos φ = 1 er den langsgående modellen ΔU = 2 × ℓ × R90 × I. Spenningene i selve prosjektet regnes fra den nominelle 230 V-sekundærmatingen. Febdoks 1,28 % forsyningsfall brukes bare i de to siste tabellradene, slik at den gjenværende kabeldifferansen kan leses på samme referanse. For en beregning av forsyningsfallet trenger vi belastning og driftsimpedanser foran kursen.

For LL-minimum på 230 V brukes en separat, eksplisitt sekundærstudie. Den tar den primære LL-min-impedansen via (230/690)², legger til to like transformatorkomponenter og antar symmetrisk nett, lik positiv og negativ sekvensimpedans for transformatoren og neglisjerbar serieimpedans i 690 V-mateveien. Én komponent er (230²/100 000) × (0,01 + j0,028284) Ω. Kildeekvivalenten på sekundærsiden blir 0,011873 + j0,033073 Ω. Deretter bruker Voltverk Iₖ,ₘᵢₙ = 0,95 × 230 V / |Z for kilden + 2 × ℓ × (R90 + jX60)|. X60 per leder er 0,129 og 0,112 Ω/km. Dette er en analytisk studie med de oppgitte antakelsene og et innlest primært grensepunkt. Den målte eller beregnede AC-motstanden til BFOU M ved aktuell ledertemperatur og Febdoks spenningsfaktor er uavklart. [Draka Oil & Gas 2016, s. 62 og 206–207](https://www.powerandcables.com/wp-content/uploads/2017/02/Prysmian-Draka-Cables-NEK-606-BFOU-RFOU.pdf)

| Størrelse | 2×2,5/6 Febdok | 2×2,5/6 Voltverk | Avvik | 2×6/6 Febdok | 2×6/6 Voltverk | Avvik |
|---|---:|---:|---:|---:|---:|---:|
| Spenningsfall i kabelen | 10,72 % | 10,9338 % | +0,2138 pp | 4,46 % | 4,5028 % | +0,0428 pp |
| Spenning ved kursenden med nominell 230 V mating | — | 204,852 V | — | — | 219,643 V | — |
| Minimum LL ved kursenden | 72 A | 75,221 A | +3,221 A | 172 A | 181,370 A | +9,370 A |
| Iz med metode E | 18,8 A | Uavklart | — | 32,9 A | Uavklart | — |
| Iz med B.4 som sammenligningsgrunnlag | 18,8 A ved E | 17,017 A | −1,783 A | 32,9 A ved E | 28,798 A | −4,102 A |
| Samlet fall etter at avlest 1,28 % er lagt til | 12,00 % | 12,2138 % | +0,2138 pp | 5,74 % | 5,7828 % | +0,0428 pp |
| Spenning med samme oppgitte forsyningsfall | 202,4 V | 201,908 V | −0,492 V | 216,8 V | 216,699 V | −0,101 V |

B.4-verdiene 17,017 A og 28,798 A bruker henholdsvis 26 og 44 A som kataloggrunnlag ved 45 °C, multiplisert med 0,6545. Differansen under metode E kan først vurderes når vi har tabellverdien for hver kabelvariant og alle faktorene Febdok bruker for metode E, åtte kretser og 35 °C. Testene sammenholder mot håndberegningen med opptil 10⁻⁹ A, V eller prosentpoeng for kursverdiene. De følger dessuten det observerte avviket i dette scenariet. Grensene i regresjonstesten gir ingen akseptgrense for bruk i et anlegg.

### Rekonstruksjon av 18,8 og 32,9 A

Med to belastede ledere gir NEK 400:2022 tabell 52B-12 referansestrømmene 36 og 63 A. For åtte berørende kabler i ett lag på stige oppgir Schneider en gruppefaktor på 0,78. Hvis temperaturfaktoren beregnes med konstant termisk motstand som √((90−35)/(90−30)) og øvrig faktor er 0,70 som i Febdok, blir resultatene **18,819 og 32,934 A**. Begge avrundes til skjermverdiene. Brukes i stedet temperaturfaktoren 0,96 fra tabell 52B-14, blir avlesningene 18,9 og 33,0 A. Febdoks ukorrigerte Iz og de faktiske faktorene for hver artikkel vil skille disse forklaringene. [NEK, tabell 52B-12](https://www.nek.no/wp-content/uploads/2025/02/NEK4002022kompendium2025.pdf#page=100) · [NEK, temperaturfaktorer](https://www.nek.no/wp-content/uploads/2025/02/NEK4002022kompendium2025.pdf#page=102) · [Schneider Electric, figur G16](https://www.electrical-installation.org/enwiki/General_method_for_cable_sizing)

For de armerte offshorekablene gjenstår produktverifikasjon ved den aktuelle montasjen. Prysmian knytter BFOU M 2×2,5/6, SAP 20496347, til 26 A etter IEC 61892-4 ved 45 °C. To oppførte BFOU-E 2×6/6-artikler har 3,97 Ω/km ved driftstemperatur og 0,113 Ω/km reaktans ved 60 Hz. Tabellen mangler Iz for disse to artiklene. Et egnet produsent- eller beregningsgrunnlag må omfatte temperatur, gruppering, belastede ledere og montasje. [Prysmian BFOU M](https://datasheet.prysmian.com/pdf/datasheet/nb-NO/307487#page=18) · [Prysmian BFOU-E](https://datasheet.prysmian.com/pdf/datasheet/nb-NO/364423#page=9)

## Bryteevne og utkoblingstid

### Varmekursen direkte på 690 V

Den separate varmekursen på 690 V har 4,14 kW mellom L1 og L2, 6 A og 200 m BFOU M 2×1,5/4 Cu. Febdok viser Iz 13,6 A og 9,09 % samlet spenningsfall, hvorav 5,37 % i kurskabelen. Den valgte topolte S200M C16 står med for lav tillatt spenning. For Ik2p,min på 94 A viser programmet 19,278 s, og for den særskilte jordfeilraden Ifj2p,min på 60 A viser det 45,996 s mot kursens viste jordfeilkrav på 0,1 s. Vinduet gjelder kortslutningsbeskyttelse. Verdiene er avlest fra bildene. Voltverks egen regresjon prøver spenningsavvisning for den dokumenterte S202-varianten, mens de angitte S200M-tidene krever eget produkt- og feilsløyfegrunnlag.

### Varmekursen etter transformatoren

Febdok viser ABB **S200M C, 16 A, 2P**, **Ics 10 kA ved 230 V**, **6,093 kA ved vernet**, tallet **16,4 A** ved temperaturkorreksjonen og tidene **32,566 s** og **0,01 s** for kabelalternativene på henholdsvis 2,5 og 6 mm². Disse verdiene er avlesninger. Eksemplet bygger ingen tids- eller bryteevnevurdering på dem. En tilsvarende vurdering krever full typekode, produktets bryteevne ved relevant spenning og polkobling, feiltype og driftsbilde for 6,093 kA, dokumentert temperaturkorreksjon og produsentens totale brytetid for aktuell feilstrøm. Den analytiske sekundærstudien gir 6,218 kA for **minimum LL** ved det ideelle grensepunktet. Den kan ikke brukes for å gjengi 6,093 kA ved vernet uten den opprinnelige feiltypen og de aktuelle impedansene.

Voltverks standard **ABB S202**-profil tilhører en annen produktserie enn **S200M**. Om en strøm ligger over eller under en magnetisk innslagsterskel er et eget spørsmål fra dokumentert total brytetid. Prosjektet beholder åpen I₂-, bryteevne- og tidskontroll. For sporbarhet fører også et kabelbytte uten oppdaterte sløyfedata til åpen Ik,min-kontroll. [Oversikt over verngrunnlaget i Voltverk](verndekning.md)

### Produktkontroll for S202M-C16

ABBs **S202M-C16, 2CDS272001R0164** svarer til familie, poltall og merkestrøm i bildet. Sikker identifikasjon krever artikkelnummeret for vernet i Febdok eller tavlen. Ved 230 V AC og to poler oppgir ABB Icn 10 kA etter IEC/EN 60898-1, og Icu 25 kA og Ics ca. 18,8 kA etter IEC/EN 60947-2. Disse størrelsene dekker ulike prøver. Febdoks felt «Ics 10 kA» alene avgjør ikke hvilken prøveserie eller artikkel som er brukt. 690 V direkte over brytekretsen overstiger produktets oppgitte maksimale driftsspenning på 440 V AC. [ABB Norge, artikkel](https://new.abb.com/products/no/2CDS272001R0164/s202m-c16) · [ABB Italia, artikkelens bryteevner](https://catalogo-generale.abb.com/interruttori-magnetotermici/interruttori-magnetotermici/S550307) · [ABB, tekniske data](https://library.e.abb.com/public/5906ba49c10644479a1901b80e143498/2CDC002157D0202_view.pdf#page=2)

Ved 72 A er strømmen 4,5 × In. Ved 172 A er den 10,75 × In, like over det øvre magnetiske prøvepunktet 160 A. Typeprøven under angitte forhold gir grunnlag for å vurdere magnetisk utløsning. For å lukke sammenligningen mot 32,566 s og 0,01 s trengs dokumentert total brytetid for riktig strøm, polkobling, spenning og apparat. [IEC 60898-1, punkt 9.10.3](https://webstore.iec.ch/en/publication/21972) · [ABB, karakteristikker](https://library.e.abb.com/public/5906ba49c10644479a1901b80e143498/2CDC002157D0202_view.pdf)
