# Rapportgrunnlag

Åpne **Rapport og utskrift** og velg omfang og rapportdeler. Du ser status før du lagrer eller skriver ut. Velg **Vis funn…** for å se hva som mangler, hvilket objekt det gjelder og hva kontrollen bygger på. Velg et understreket objektnavn for å gå til komponenten eller kabelen i enlinjeskjemaet. Korriger dataene og åpne rapporten på nytt.

| Merking | Betydning |
| --- | --- |
| **UTKAST** | Minst ett punkt mangler grunnlag. Avklar punktene før du bruker resultatene til dimensjonering. Samtidige avvik vises også. |
| **AVVIK** | Ett eller flere kontrollerte krav er brutt. |
| **BEGRENSET** | Kontrollvalget eller driftsbildet utelater deler av vurderingen. Sjekk hva som er utelatt. |
| **DATAUTDRAG** | Du har valgt et utdrag, eller resultatene gir ingen kravkontroll. Eksempler er en tegning, registrerte data og beregnede verdier alene. |
| **Valgte kontroller** | Resultatene gjelder de viste kontrollene for valgte objekter i dette driftsscenarioet. |

Voltverk beregner det aktive nettet før filtrering på rapportutvalg. Kontroll av en markert kabel bruker dermed lasten og mateveien i hele nettet. En feil på en annen kurs vises i utdraget bare dersom den påvirker en av kontrollene i utvalget. Unngå å tolke en avgrenset rapport som en vurdering av hele anlegget.

## Hva blir kontrollert?

- Uavklarte resultater, avvik og utelatte kontroller holdes adskilt. En oppgitt feilstrøm eller beregnet strøm er i seg selv ingen bekreftelse på at et krav er oppfylt.
- Rapporten ser etter sentrale inndata for valgte vurderinger. Dette omfatter blant annet spenningssystem og spenning, tavlekapasitet og eksisterende last, effekt, verninnstillinger, kabellengde, ledertverrsnitt og korrigert Iz. Gyldige arvede verdier tas med. Skriv 0 A ved en tavle uten eksisterende last.
- På AC sjekkes blant annet frekvens og effektfaktor for last. Ved oppgitt feilstrøm trenger modellen også spenningsfaktor og feilens cos φ for å beregne kildeimpedansen. På DC kan innstilt spenning følge nominell spenning. Kontroller at Umin ikke overstiger innstilt spenning, og at Rmax er positiv og dokumentert.
- Utelatte kontroller får ingen resultatverdi. En frakoblet vei i valgt driftsscenario regnes ikke som et kravbrudd.
- Kursendekontroll og vernkoordinering viser manglende underlag også når den generelle verifikasjonsdelen er slått av. Tidsavstand mellom kurver alene dokumenterer ikke selektivitet.

PDF og utskrift har status på hver side. Excel og CSV har en kolonne for rapportstatus. I Excel ligger de konkrete funnene på arket **Kontroller**. HTML-rapporten viser status over skjemaet og i kontrolltabellen.

Antallet uavklarte punkter er antallet vurderinger som trenger oppfølging. Ett manglende felt kan påvirke flere kontroller. Programmet kan ikke bekrefte at en innskrevet verdi eller dokumentreferanse er riktig for det fysiske anlegget. Verifiser forutsetninger, produktdata og aktuelle normkrav faglig før bruk.
