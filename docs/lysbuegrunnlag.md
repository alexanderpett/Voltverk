# Hendelsesenergi ved lysbue

Et mål på **maks 8 cal/cm²** gjelder den termiske energien som kan treffe en flate ved arbeidsstedet. Oppgi derfor hvilket tavlefelt som undersøkes, avstanden fra lysbuen til personens hode eller overkropp, og hvilket driftsbilde som er lagt til grunn. En annen avstand, en alternativ mating eller et arbeid på den andre siden av en bryter kan endre resultatet vesentlig. [NFEA, «Lysbuerisiko, krav til og bruk av bekledning», revisjon 2 (2021), s. 10–12 og 20–21](https://nfea.no/lysbuerisiko-krav-til-og-bruk-av-bekledning/)

## Beregningen

IEEE 1584-2018 beskriver en empirisk modell for trefaset vekselstrøm fra 208 V til 15 kV ved 50 eller 60 Hz. Modellen har også grenser for feilstrøm, elektrodegap, arbeidsavstand og utstyrsgeometri. Likestrøm og enfasede feil krever et annet beregningsgrunnlag. For kontroll av en implementasjon finnes regneeksempler i vedlegg D og referansekalkulatorer hos IEEE. [IEEE 1584-2018 med rettelsesblad](https://standards.ieee.org/ieee/1584/5802/) · [IEEE DataPort, referansekalkulatorer](https://ieee-dataport.org/open-access/arc-flash-ie-and-iarc-calculators)

| Underlag | Betydning for vurderingen |
|---|---|
| Mating, spenning og feilstrøm ved arbeidsstedet | Bruk største og minste forventede metalliske trefasefeil på dette punktet og i dette driftsbildet. Prospektiv feilstrøm og beregnet lysbuestrøm har hver sin funksjon. |
| Utforming og arbeidsavstand | Oppgi elektrodeavstand og om elektrodene er vertikale i kapsling (VCB), avsluttes mot en isolerende barriere (VCBB), er horisontale i kapsling (HCB) eller står vertikalt eller horisontalt i fri luft (VOA, HOA). Ved kapsling brukes målene på rommet der lysbuen kan oppstå. |
| Vern og total utkoblingstid | For hvert tilfelle trengs tiden fra lysbuen oppstår til strømmen er brutt. Ved separat deteksjon og bryter trenger beregningen hele kjeden. Vernets innstilling, strømmen gjennom vernet og hvilken side av vernet arbeidet gjelder, bestemmer om tidsunderlaget gjelder. |
| Energi og avstand | Oppgi hendelsesenergi i cal/cm² ved arbeidsavstand. Den termiske lysbuegrensen er avstanden der energien er 1,2 cal/cm². En prosjektgrense på 8 cal/cm² og den termiske lysbuegrensen svarer på to forskjellige spørsmål. |

Febdok undersøker både minste og største trefasefeilstrøm. IEEE 1584-2018 skiller dessuten mellom beregnet og redusert lysbuestrøm ved et gitt nettgrunnlag. Hver lysbuestrøm trenger en tilsvarende brytetid. I Febdoks eksempel tar utkoblingen ca. 0,22 s ved høy feilstrøm og ca. 52,9 s ved lav feilstrøm. Eksemplet viser hvorfor et automatisk tidstak på to sekunder kan skjule det dimensjonerende tilfellet. Et eventuelt kortere eksponeringsforløp trenger en begrunnelse for det konkrete arbeidet. [Febdok, «Hendelsesenergi i Febdok», versjon 1, s. 8–13](https://files.febdok.no/febdok/veiledning/faglig/Febdok_Hendelsesenergi_versjon-1.pdf#page=8)

Et mellomliggende strømnivå like under et hurtigutløsertrinn kan også gi lengre brytetid og høyere energi. Ved vurdering av et helt strømområde må underlaget dekke relevante trinn, driftsbilder og alternative innstillinger. En vurdering av bare endepunktene gjelder de undersøkte tilfellene. På klemmene foran en innkommende bryter må en finne vernet som faktisk kan bryte feilen på den siden. Fysiske skiller kan gi grunnlag for egne studier av innkommerfelt og samleskinne. [NFEA, s. 11, 12 og 20](https://nfea.no/lysbuerisiko-krav-til-og-bruk-av-bekledning/)

Voltverk undersøker også strømmer ved overgangene mellom dokumenterte verntrinn. Innenfor et område med samme dokumenterte øvre brytetid søker programmet numerisk etter toppverdier for energi ved arbeidsavstand og for lysbuegrensen. På ett syntetisk 208 V-felt med 0,1905 s brytetid ga 45 og 80 kA henholdsvis 7,74 og 7,96 cal/cm². Ved ca. 61,93 kA ble energien 8,02 cal/cm². Dersom den totale brytetiden mangler i et undersøkt overgangsområde, blir resultatet uavklart. En allerede påvist overskridelse beholdes. [Regresjonstester for mellomliggende strømmer](../tests/test_arc_flash_transitions.py)

Ved manuelle tider dekker dokumentasjonen de enkelte strømtilfellene som er lagt inn. Et ekstra mellompunkt kan registreres med egne tider for nominell og redusert lysbuestrøm. «Innenfor ved prøvde strømmer» gjelder bare de viste arbeidsstedene, strømmene og driftsbildene. Prosjektets fagansvarlige må vurdere om disse dekker arbeidet som skal utføres.

Hvilke vern som har en anvendbar brytetid avhenger av lysbuestrømmen ved arbeidsstedet og største kortslutningsstrøm ved vernet. Katalogkontrollen sammenholder disse med dokumenterte tidsområder og de registrerte verninnstillingene. [Tidsgrunnlag for de 1 185 overstrømsvernene med eksempler og CSV](lysbue-verndekning.md)

## Energinivå og prosjektgrense

Tabellen bruker de inklusive øvre grensene i NFEAs veiledning fra 2021. Nivåene gjelder beregnet hendelsesenergi. Virksomheten velger bekledning for det konkrete arbeidet ut fra risiko og plaggenes dokumenterte lysbueytelse. NFPA 70Es oppgavebaserte kategorimetode har egne forutsetninger. [NFEA, s. 10–12 og vedlegg D](https://nfea.no/lysbuerisiko-krav-til-og-bruk-av-bekledning/)

| Energi ved arbeidsavstand, cal/cm² | Energinivå etter NFEA | Prosjektmål på maks 8 |
|---|---|---|
| Til og med 1,2 | PPE 0 | Innenfor |
| Over 1,2 til og med 4 | PPE 1 | Innenfor |
| Over 4 til og med 8 | PPE 2 | Innenfor |
| Over 8 til og med 25 | PPE 3 | Overskredet |
| Over 25 til og med 40 | PPE 4 | Overskredet |
| Over 40 | Over PPE 4 | Overskredet |

Sammenlign før avrunding. En verdi på 8,004 cal/cm² overskrider 8 selv om den ved visning med to desimaler blir 8,00. Et annet prosjekt kan for eksempel ha maks 6 cal/cm². En verdi på 7 er da fortsatt PPE 2, men overskrider prosjektets grense. Manglende beregningsgrunnlag må være synlig når en avgjør om grensen er oppfylt. Vurderingen gjelder termisk eksponering. Arbeidsmetode, elektrisk sjokk, trykk, lyd og flygende deler inngår i den separate risikovurderingen. [NFEA, s. 10–12 og 20](https://nfea.no/lysbuerisiko-krav-til-og-bruk-av-bekledning/)

## Enlinjevisningen som arbeidsverktøy

ETAPs AC-modul sammenholder energien ved hver samleskinne for flere driftsbilder. Resultater kan vises i dataruter på enlinjeskjemaet, og vernets tidskarakteristikk kan undersøkes når en søker etter årsaken til en høy verdi. Febdok viser energi, lysbuestrøm, lysbuetid og grenseavstand for de undersøkte strømtilfellene. I et enlinjeskjema er det dermed nyttig å lese energi og PPE-nivå rett ved tavlen, med arbeidsavstand, dimensjonerende tilfelle og vern tilgjengelig i detaljene. Farge kan supplere tekst for overskridelse og manglende underlag. [ETAP, AC Arc Flash Analysis](https://etap.com/product/arc-flash-software) · [Febdok, s. 12–13](https://files.febdok.no/febdok/veiledning/faglig/Febdok_Hendelsesenergi_versjon-1.pdf#page=12)

## Etterprøving av beregningskjernen

I eksemplet i IEEE 1584-2018 vedlegg D.2 gir 480 V og 45 kA boltet trefasefeil en nominell lysbuestrøm på ca. 28,79 kA. Med 0,0613 s total brytetid blir energien ca. 2,77 cal/cm². Den reduserte strømmen på ca. 25,24 kA gir 12,70 cal/cm² når brytetiden øker til 0,319 s. Begge tilfellene sammenlignes med publiserte referanseverdier i regresjonstestene. De omfatter også mellomspenningseksemplet i vedlegg D.1. [Tester av beregningskjernen](../tests/test_arc_flash_calc.py) · [IEEE 1584-2018](https://standards.ieee.org/ieee/1584/5802/)

En separat sammenligning med publiserte regnearkresultater omfattet 64 872 ulike kombinasjoner av geometri, nettdata og tid, med både nominell og redusert lysbuestrøm. Største relative avvik i hendelsesenergi var under 0,00025 %. Referansedataene bygger på en versjon av IEEE-regnearket der utgiveren av datasettet har rettet en formelfeil. Sammenligningen kan gjentas med `python qa/arc_flash_reference.py --csv <lokal-CSV>`. [Kontrollskript](../qa/arc_flash_reference.py) · [Regnearkdata og korrigeringer](https://github.com/LiaungYip/arcflash/tree/2a4bd82c6cbbef533f6d7e8f120e212e91a4f7cf/arcflash/ieee_1584/additional_test_cases)
