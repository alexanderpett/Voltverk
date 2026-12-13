# Jordfeilvern med produsentdata

| Serie | Artikler | Poler | Dokumentert tidsgrunnlag |
|---|---:|---|---|
| ABB DS203NC L og DS203NC | 176 | 3P+N | Kaldt termisk utløsebånd og separate magnetiske prøvegrenser |
| Schneider Electric Acti9 iDPN N og H Vigi | 58 | 1P+N | Prøvetider for 30 mA jordfeilvern samt magnetisk terskelområde |
| Schneider Electric Acti9 iID | 95 | 2P og 4P | Prøvetider ved jordfeil, også for selektive varianter |

Alle 329 bestillingsnumre er kontrollert mot de angitte katalogsidene. Ved gjenbruk må nett, polutførelse, utgave og merkedata stemme med den konkrete enheten. Ingen av disse tidsgrunnlagene dokumenterer total brytetid ved en gitt lysbuestrøm.

## ABB

[DS203NC, dokument 2CSC423030B0201, rev. B, november 2024](https://search.abb.com/library/Download.aspx?DocumentID=2CSC423030B0201&LanguageCode=en&DocumentPartId=&Action=Launch) gir merkedata på side 10, bestillingsnumre på side 12–17 og utløsekarakteristikker på side 20. Ved 400–415 V er Icn etter IEC/EN 61009-1 henholdsvis 4,5 og 6 kA for L og ordinær serie. Icu etter IEC/EN 60947-2 er henholdsvis 6 og 10 kA.

Båndene er omtrentlige avlesninger av begge heltrukne grafene på logaritmiske akser. Profilene dekker bare deler av det termiske området ved kaldstart. B og C har referanse 30 °C, K har 20 °C. For K stopper båndet ved 3 × In. Prøvene ved driftstemperatur og T1-prøven ved 6 × In står separat i beskrivelsen. ABB avgrenser de magnetiske prøveverdiene til 16⅔–50 Hz, selv om merkefrekvensen er 50/60 Hz.

For en DS203NC C16 er de magnetiske prøvegrensene 80 A og 160 A. Ved 50 Hz oppgir ABB over 0,1 s ved nedre prøvegrense og under 0,1 s ved øvre. Vernet kan løse ut mellom grensene. Ved vurdering av motorstart må både strøm og varighet kontrolleres.

## Schneider Electric

[Acti 9, versjon 2.0, mai 2017](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf) viser iID på side 52–55, iDPN Vigi på side 65–66 og jordfeilprøver på side 222–223. Lenker i profilene går til PDF-siden som kan ha et annet nummer enn trykt side.

- iDPN i dette utvalget har én beskyttet fase og nøytral ved 230–240 V, 50 Hz. 1P+N må vurderes særskilt i anlegg uten nøytralleder. N og H har henholdsvis 6 og 10 kA Icn.
- iID trenger eget overstrømsvern. Betinget kortslutningsstrøm brukes aldri som selvstendig bryteevne.
- Jordfeiltidene gjelder sinusformet vekselstrøm ved angitte prøvepunkter. For 30 mA følger profilen IEC/EN-kolonnen uten det nasjonale unntaket for Singapore. Ved høyere følsomhetstall er siste prøve 500 A, lagret som 500 000 mA. For S beskriver nedre grense korteste tid uten utløsning, øvre grense maksimal responstid.

En katalogoppføring kan gjelde en utgått enhet. Sjekk marked og erstatningsprodukt i [produktvelgeren](https://www.se.com/uk/en/work/support/product-selector/) og i lokalt datablad, for eksempel [A9D32616](https://www.se.com/no/no/product/download-pdf/A9D32616). Tidsdata er knyttet til artikkel og kildeutgave. En foreslått etterfølger arver ingen av disse verdiene automatisk.
