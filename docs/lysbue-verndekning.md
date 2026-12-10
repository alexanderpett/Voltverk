# Total brytetid for 514 vern

Ved en lysbue trengs tiden fra feilen oppstår til strømmen er brutt. Voltverk har en dokumentert øvre grense for denne tiden i deler av strømområdet for **100 av 514 artikkelnumre**. Av disse har **56** en polutførelse som kan inngå i den trefasede IEEE 1584-studien. Nettspenning, bryteevne, innstillinger og lysbuestrøm avgjør om tiden kan brukes på et bestemt arbeidssted. [Kontroll per artikkel i det syntetiske 400 V-eksemplet (CSV)](lysbue-verndekning.csv)

| Fabrikat og familie | Artikkelnumre | Hva produsentgrunnlaget dekker |
|---|---:|---|
| Schneider Electric Acti9 iC60N/H | 94 | Dokumentert øvre total brytetid på 10 ms når lysbuestrømmen ligger over øvre magnetterskel og til og med 20 × In, innenfor produktets dokumenterte AC-bruk og bryteevne. Magnetterskelen er 5 × In for B og 10 × In for C. 50 av artiklene er tre- eller firepolede. [CA908024E, s. 2–3](https://ckm-content.se.com/ckmContent/sfc/servlet.shepherd/document/download/0691H00000F9sX6QAJ#page=1) |
| Schneider Electric ComPacT NS630bN–NS1600N, MicroLogic 5.0 | 5 | Maksimal brytetid i dokumenterte S- og I-områder. Faktiske dreiebryterinnstillinger, toleransegrenser og bryteevne inngår i kontrollen. [DOCA0217EN, s. 19 og 21](https://productinfo.se.com/compactnsmicrologic/doca0217-compact-ns-micrologic-trip-unit-basic/English/DOCA0217EN.pdf#page=19) |
| Schneider Electric ComPacT NSX630N, MicroLogic 2.3 | 1 | Maksimal brytetid ved dokumentert korttids- eller momentanutløsning for den aktuelle utførelsen. [Produkt C63N32D630](https://www.se.com/ww/en/product/C63N32D630/) |
| ABB | 245 | Katalogen har foreløpig ingen anvendbar numerisk øvre total brytetid for disse artikkelnumrene. |
| Siemens | 96 | Katalogen har foreløpig ingen anvendbar numerisk øvre total brytetid for disse artikkelnumrene. |
| Eaton | 73 | Katalogen har foreløpig ingen anvendbar numerisk øvre total brytetid for disse artikkelnumrene. |

Vern med dokumentert bryteevne, innstilling eller utløsekarakteristikk kan fortsatt brukes i andre beregninger. For lysbuestudiet krever en automatisk tid at produsenten dekker fullført bryting ved den undersøkte strømmen. En utløsegrense på 100 ms eller en innstilt tidsforsinkelse på 50 ms kan gjelde bare én del av hendelsesforløpet. [Åpne produsentkilder og begrunnelse for tidsområdene](total-brytetid-kilder.md)

## Syntetisk 400 V-eksempel

Ved felt T1 er nettets Ik3p min og maks henholdsvis 12 og 20 kA. Ik3p maks ved det oppstrøms vernet er 20 kA. Det monterte vernet er en ComPacT NS1000N med MicroLogic 5.0, artikkel C100N350FM. Innstillingene er Ir = 1000 A, tr = 16 s, Isd = 2000 A, tsd = 0,2 s, I²t av og Ii av. [Eksempelprosjekt](../examples/Lysbuestudie-8-cal.voltverk)

| Arbeidssted T1 | Ik3p | Normal lysbuestrøm | Maks. total brytetid | Redusert lysbuestrøm | Maks. total brytetid |
|---|---:|---:|---:|---:|---:|
| Minste trefasefeil | 12 kA | 8,489 kA | 200 ms | 7,406 kA | 200 ms |
| Største trefasefeil | 20 kA | 14,098 kA | 200 ms | 12,300 kA | 200 ms |

Av de 514 katalogradene har én dokumentert tid ved alle fire strømmer med de oppgitte innstillingene. 247 har en uegnet polutførelse eller strømart, 220 har for lav bryteevne, 28 mangler bryteevne ved angitt spenning og frekvens, og 18 mangler øvre total brytetid for disse strømmene eller de aktuelle innstillingene. I felt T2 gir samme artikkel 320 ms med en annen innstilling. CSV-en skiller installert vern fra katalogalternativer og lar manglende tider stå åpne. Usikre mellomområder i vernkarakteristikken vurderes i selve feltstudien. [Artikkelvis resultat](lysbue-verndekning.csv)

## Syntetisk kontroll ved 690 V

Her er Ik3p ved arbeidsstedet satt til 1,453–2,178 kA, med vertikale elektroder i fri luft (VOA), elektrodeavstand 50 mm og arbeidsavstand 405 mm. Kontrollen forutsetter separat 38 kA maksimal prospektiv kortslutningsstrøm ved vernet. Den bruker ABB Tmax XT4V 160 med Ekip Dip LSI 63 A (1SDA100261R1 + 1SDA100270R1), innstilt til Ir = 63 A, tr = 36 s, Isd = 346,5 A, tsd = 0,05 s, I²t av og Ii av.

| Arbeidssted | Ik3p | Beregnet normal lysbuestrøm | Beregnet redusert lysbuestrøm |
|---|---:|---:|---:|
| Minste trefasefeil | 1,453 kA | 0,914 kA | 0,820 kA |
| Største trefasefeil | 2,178 kA | 1,391 kA | 1,248 kA |

Det avrundede referansebildet viser henholdsvis 0,914 og 1,392 kA ved normal lysbuestrøm. Med de viste inngangsverdiene får Voltverk 0,91380 og 1,39149 kA. XT4V har dokumentert bryteevne på 50 kA ved 690 V. Det mangler dokumentert øvre total brytetid for denne utløseren, innstillingen og de fire undersøkte lysbuestrømmene. Ingen av de 514 radene gir en automatisk tid i dette kontrolltilfellet. [690 V-kontroll per artikkel (CSV)](lysbue-verndekning-690V.csv) · [Syntetisk 690 V-prosjekt](../examples/Lysbuestudie-690V.voltverk)

De 45 ms i referansen gjelder den valgte lysbuevakten. Bruk av en slik tid i et prosjekt krever dokumentasjon for hele kjeden frem til slukket lysbue. [Regresjonstester for begge eksempler](../tests/test_arc_flash_catalog.py)

## Gjenta for et annet arbeidssted

Åpne arbeidsstedet i lysbuevisningen og velg **Eksporter tidsgrunnlag for vern…**. Rapporten bruker aktivt driftsbilde og gjeldende verninnstillinger. Kolonnene viser øvre total brytetid i sekunder ved normal og redusert lysbuestrøm for Ik3p min, maks og eventuelt valgt mellompunkt. «Tidsgrunnlag i katalogen» viser om artikkelen har et dokumentert tidsområde i noen godkjent bruk. «Kilde til anvendt brytetid» identifiserer grunnlaget for tidene som faktisk vises. «Temperatur i vernets fordeling» følger fordelingen som mater vernet via en direkte intern forbindelse, eller en temperatur oppgitt ved selve vernet. For iC60 faller den dokumenterte tiden bort når denne temperaturen overskrider driftsområdet. Tabellen undersøker vernets egen karakteristikk. Feltspesifikke, manuelt bekreftede tider og separat lysbuebeskyttelse vurderes i arbeidsstedets studie.

Følgende kommandoer gjenskaper CSV-filene for de to eksempelprosjektene fra kildekoden.

```sh
python arc_flash_catalog.py examples/Lysbuestudie-8-cal.voltverk T1 vern-400V.csv
python arc_flash_catalog.py examples/Lysbuestudie-690V.voltverk T1 vern-690V.csv
```
