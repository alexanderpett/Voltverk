# Total brytetid for 1 185 vern

**537 av 1 185 artikkelnumre** har dokumentert øvre total brytetid i deler av strømområdet. Av disse har **270** tre eller fire poler. For hver lysbuestrøm må Voltverk også kontrollere nettspenning, bryteevne og verninnstillinger. I det syntetiske 400 V-eksemplet har én artikkel dokumentert tid ved alle fire strømmene. Ved 690 V har ingen det.

[400 V-kontroll per artikkel (CSV)](lysbue-verndekning.csv) · [690 V-kontroll per artikkel (CSV)](lysbue-verndekning-690V.csv) · [Kilder og strømgrenser](total-brytetid-kilder.md)

## Hva inngår i kontrollen?

De 514 opprinnelige artiklene er supplert med 437 automatsikringer og 234 jordfeilautomater. Eksporten omfatter overstrømsvern og motorvern. De 24 Eaton FAZ DC-variantene i den opprinnelige listen er fortsatt merket «Utenfor trefaset AC». De 65 generiske IEC-profilene, 75 elektroniske DC-vernene og 95 separate jordfeilbryterne er utelatt. En prøvetid ved jordfeil eller overlast gir ingen sikker øvre tid til fullført bryting av en trefaset lysbue.

| Fabrikat og familie | Artikkelnumre | Hva produsentgrunnlaget dekker |
|---|---:|---|
| Schneider Electric Acti9 iC60N/H/L | 435 | 10 ms over øvre magnetterskel til og med 20 × In. Grensen er 5 × In for B, 10 × In for C og 14,4 × In for D. For iC60L kreves en registrert temperatur på 30 °C ved vernet. 216 artikler har tre eller fire poler. |
| Schneider Electric Acti9 C120N/H | 96 | 10 ms i samme område for B og C. For D må strømmen være over 14 × In og høyst 20 × In. 48 artikler har tre eller fire poler. [CA908024E, s. 2–3](https://ckm-content.se.com/ckmContent/sfc/servlet.shepherd/document/download/0691H00000F9sX6QAJ#page=1) |
| Schneider Electric ComPacT NS630bN–NS1600N, MicroLogic 5.0 | 5 | Maksimal brytetid i dokumenterte S- og I-områder. Faktiske dreiebryterinnstillinger, toleransegrenser og bryteevne inngår i kontrollen. [DOCA0217EN, s. 19 og 21](https://productinfo.se.com/compactnsmicrologic/doca0217-compact-ns-micrologic-trip-unit-basic/English/DOCA0217EN.pdf#page=19) |
| Schneider Electric ComPacT NSX630N, MicroLogic 2.3 | 1 | Maksimal brytetid ved dokumentert korttids- eller momentanutløsning for den aktuelle utførelsen. [Produkt C63N32D630](https://www.se.com/ww/en/product/C63N32D630/) |
| Schneider Electric Acti9 iDPN Vigi | 58 | Jordfeilautomater med én beskyttet fase og nøytral. Jordfeilprøvene gir ingen øvre total brytetid ved trefaset lysbue. |
| ABB DS203NC | 176 | Jordfeilautomater med dokumentert bryteevne. En øvre total brytetid ved aktuell lysbuestrøm mangler. |
| Øvrige ABB-vern | 245 | Katalogen har foreløpig ingen anvendbar numerisk øvre total brytetid for disse artikkelnumrene. |
| Siemens | 96 | Katalogen har foreløpig ingen anvendbar numerisk øvre total brytetid for disse artikkelnumrene. |
| Eaton | 73 | Katalogen har foreløpig ingen anvendbar numerisk øvre total brytetid for disse artikkelnumrene. |

Vern med dokumentert bryteevne, innstilling eller utløsekarakteristikk kan fortsatt brukes i andre beregninger. For lysbuestudiet krever en automatisk tid at produsenten dekker fullført bryting ved den undersøkte strømmen. En utløsegrense på 100 ms eller en innstilt tidsforsinkelse på 50 ms kan gjelde bare én del av hendelsesforløpet. [Åpne produsentkilder og begrunnelse for tidsområdene](total-brytetid-kilder.md)

## Syntetisk 400 V-eksempel

Ved felt T1 er nettets Ik3p min og maks henholdsvis 12 og 20 kA. Ik3p maks ved det oppstrøms vernet er 20 kA. Det monterte vernet er en ComPacT NS1000N med MicroLogic 5.0, artikkel C100N350FM. Innstillingene er Ir = 1000 A, tr = 16 s, Isd = 2000 A, tsd = 0,2 s, I²t av og Ii av. [Eksempelprosjekt](../examples/Lysbuestudie-8-cal.voltverk)

| Arbeidssted T1 | Ik3p | Normal lysbuestrøm | Maks. total brytetid | Redusert lysbuestrøm | Maks. total brytetid |
|---|---:|---:|---:|---:|---:|
| Minste trefasefeil | 12 kA | 8,489 kA | 200 ms | 7,406 kA | 200 ms |
| Største trefasefeil | 20 kA | 14,098 kA | 200 ms | 12,300 kA | 200 ms |

Ved T1 er C100N350FM den eneste artikkelen med dokumentert tid ved alle fire strømmer. I felt T2 gir samme artikkel 320 ms med en annen innstilling. En annen katalogartikkel arver aldri innstillingene til det monterte vernet. Tomme tidsfelt betyr at kontrollen mangler grunnlag for å angi en tid ved den aktuelle strømmen.

| Resultat ved T1 | 400 V, 20 kA ved vernet | 690 V, 38 kA ved vernet |
|---|---:|---:|
| Dokumentert tid ved alle fire strømmer | 1 | 0 |
| Uegnet polutførelse eller strømart | 528 | 528 |
| Overskredet driftsspenning | 0 | 88 |
| Mangler dokumentert bryteevne ved aktuell spenning og frekvens | 28 | 551 |
| For lav bryteevne | 610 | 14 |
| Mangler øvre total brytetid ved strømmen eller innstillingen | 18 | 4 |
| **Totalt** | **1 185** | **1 185** |

Hver artikkel får ett resultat per eksempel. En artikkel som faller ut på grunn av for lav bryteevne, kommer ikke videre til kontroll av brytetid. Usikre mellomområder i vernkarakteristikken vurderes i selve feltstudien.

## Syntetisk kontroll ved 690 V

Her er Ik3p ved arbeidsstedet satt til 1,453–2,178 kA, med vertikale elektroder i fri luft (VOA), elektrodeavstand 50 mm og arbeidsavstand 405 mm. Kontrollen forutsetter separat 38 kA maksimal prospektiv kortslutningsstrøm ved vernet. Den bruker ABB Tmax XT4V 160 med Ekip Dip LSI 63 A (1SDA100261R1 + 1SDA100270R1), innstilt til Ir = 63 A, tr = 36 s, Isd = 346,5 A, tsd = 0,05 s, I²t av og Ii av.

| Arbeidssted | Ik3p | Beregnet normal lysbuestrøm | Beregnet redusert lysbuestrøm |
|---|---:|---:|---:|
| Minste trefasefeil | 1,453 kA | 0,914 kA | 0,820 kA |
| Største trefasefeil | 2,178 kA | 1,391 kA | 1,248 kA |

Det avrundede referansebildet viser henholdsvis 0,914 og 1,392 kA ved normal lysbuestrøm. Med de viste inngangsverdiene får Voltverk 0,91380 og 1,39149 kA. XT4V har dokumentert bryteevne på 50 kA ved 690 V. Det mangler dokumentert øvre total brytetid for denne utløseren, innstillingen og de fire undersøkte lysbuestrømmene. Ingen av de 1 185 artiklene gir en automatisk tid ved noen av disse fire strømmene. [690 V-kontroll per artikkel (CSV)](lysbue-verndekning-690V.csv) · [Syntetisk 690 V-prosjekt](../examples/Lysbuestudie-690V.voltverk)

De 45 ms i referansen gjelder den valgte lysbuevakten. Bruk av en slik tid i et prosjekt krever dokumentasjon for hele kjeden frem til slukket lysbue. [Regresjonstester for begge eksempler](../tests/test_arc_flash_catalog.py)

## Gjenta for et annet arbeidssted

Åpne arbeidsstedet i lysbuevisningen og velg **Eksporter tidsgrunnlag for vern…**. Rapporten bruker aktivt driftsbilde og gjeldende verninnstillinger. Kolonnene viser øvre total brytetid i sekunder ved normal og redusert lysbuestrøm for Ik3p min, maks og eventuelt valgt mellompunkt. «Tidsgrunnlag i katalogen» viser om artikkelen har et dokumentert tidsområde i noen godkjent bruk. «Kilde til anvendt brytetid» identifiserer grunnlaget for tidene som faktisk vises. «Temperatur i vernets fordeling» følger fordelingen som mater vernet via en direkte intern forbindelse, eller en temperatur oppgitt ved selve vernet. For iC60 og C120 faller den dokumenterte tiden bort når temperaturen ligger utenfor gyldig område. Tabellen undersøker vernets egen karakteristikk. Feltspesifikke, manuelt bekreftede tider og separat lysbuebeskyttelse vurderes i arbeidsstedets studie.

Følgende kommandoer gjenskaper CSV-filene for de to eksempelprosjektene fra kildekoden.

```sh
python arc_flash_catalog.py examples/Lysbuestudie-8-cal.voltverk T1 docs/lysbue-verndekning.csv
python arc_flash_catalog.py examples/Lysbuestudie-690V.voltverk T1 docs/lysbue-verndekning-690V.csv
```
