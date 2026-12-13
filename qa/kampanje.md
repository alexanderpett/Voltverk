# Arbeidskø for utforskende testing

Koordinatoren fordeler kursene mellom agenter og fører én rad per reproduserbart funn. Hver rad følger en feil fra observasjon til retting og uavhengig etterprøving.

| Oppgave | Ansvar | Leveranse |
|---|---|---|
| Kartlegg tester og manglende dekning | `voltverk_mapper` | Finn en konkret uklarhet i testinventaret og en påstand som kan prøves gjennom brukergrensesnittet eller beregningsmotoren. |
| Tegn, endre og gjenåpne | `voltverk_drawing` | Prosedyre, inndata, driftsbilde og resultater før og etter endring. |
| Prøv grenseverdier og motstridende data | `voltverk_stress` | Minste reproduksjon, forventet resultat med referanse og faktisk resultatrad. |
| Avklar kravets virkeområde | `voltverk_standards` | Normutgave, anvendelig krav og hvilket produkt- eller anleggsunderlag som mangler. |
| Rett et bekreftet funn | `voltverk_repair` | Regresjon som feiler på basisrevisjonen, kodeendring og resultat etter retting. |
| Etterprøv rettingen | `voltverk_verify` | Gjenta med en annen agent enn den som rettet feilen. Prøv også et gyldig og et ugyldig nabotilfelle. Gjenåpne hvis noe fortsatt avviker. |

## Loggføring

Bruk et stabilt funnnummer og basisrevisjonen til reproduksjonen. Registrer forventet verdi, observert verdi, fil eller test-ID, konsekvens og ansvarlig rolle. Ved retting registreres endringsrevisjon, resultat fra regresjon og en uavhengig kontroll. Mulige feil uten tilstrekkelig grunnlag blir stående åpne. Se [funnene fra første kampanje](funn.md).

Kjør `python qa/inventory.py` for å lage testinventar med resultat per metode og kobling til matrisen. Velg aktiv skjerm eller Xvfb på Linux. Kjør `python qa/stress_sweep.py --output qa/results/it-230v.jsonl` for det syntetiske 230 V IT-nettet. Hver linje inneholder inngangsdata, forventede og observerte resultater og eventuelle avvik. Testene dekker tre fasepar, fem laster, ti lengder, to tverrsnitt og tilstedeværende eller manglende sløyfereferanse. Gjenta et avvik med samme verdier i referanseprosjektet.

Kjør `python qa/fault_sweep.py --output qa/results/fault-sweep.json` for å prøve forgrenede 690/230 V-nett, vern og driftsbilder. Rapporten angir nettdata og avvik for hver variant som feiler.

Kjør `python qa/dc_sweep.py --output qa/results/dc-sweep.json` for å prøve likestrømskursene. Loggen dekker blant annet returvei, polspenning og vernets utkoblingsgrunnlag.

GitHub Actions kjører testinventaret, de tre seriene av beregningsforsøk og dekningsmatrisen ved kodeendringer. Kjøringene bruker ingen modell. Koordinatoren starter de utforskende agentene i avgrensede puljer. En økt med en fast ukesreserve trenger oppdatert informasjon om ukekvoten. Ved manglende måling kan brukeren velge å kjøre videre med ukjent restkvote.
