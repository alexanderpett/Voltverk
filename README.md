# Voltverk

Voltverk er et lokalt PC-program for å tegne, beregne og dokumentere elektriske fordelingsnett. Tegn først. Du kan koble sammen komponenter og åpne kursdata senere, selv om merkedata, kabelvalg eller kortslutningsgrunnlag mangler.

## Nytt i 2026.12.0

Dra et vern fra **Symbolbibliotek** til tegningen, roter det med håndtaket og koble det til ved å klikke på terminalene. Klikk i ledig plass underveis for å legge et knekkpunkt. To innganger kan få samme matepunkt. Du kan tegne om ledningene og flytte en hel gren uten å endre kabelens registrerte lengde.

- Bruk hjulet for å rulle, **Ctrl + hjul** for å zoome og hold hjulknappen inne for å panorere. **F** viser hele tegningen.
- Høyreklikk på en knapp for å legge den i **Favoritter**. **Ctrl+F1** skjuler eller viser båndet. Driftsscenarioet er alltid tilgjengelig øverst.
- Velg en fordeling og åpne **Utstyr → Motorstarter / feeder** for å bygge en [redigerbar avgang med styreenhet](docs/motorstarter.md).
- **Fil → Innstillinger** styrer tegneverktøyene og hva nye prosjekter starter med. Utgangspunktet er 230 V IT, 50 Hz og NEK 400 med IEC 60364.

![Motortavle med tre skuffer og symbolbiblioteket for vern](docs/symbolbibliotek.png)

Prøv [øvingsanlegget med tre skuffer](examples/Motortavle.voltverk). Velg **Vedlikehold av pumpe** for å koble ut én gren. Eksempelet har syntetiske data og er beregnet på å lære tegneverktøyene.

## Kom i gang

Åpne den utpakkede Windows-mappen og start **Voltverk.exe**. Du kan kjøre fra kildekoden med Python 3.11 eller nyere, Tk og ReportLab. På Debian/Ubuntu følger Tk med pakken `python3-tk`.

```sh
python -m pip install "reportlab>=4,<5"
python main.py
```

Dobbeltklikk på et objekt eller en forbindelse for å åpne kursen. F5 beregner gjeldende driftsscenario. Ctrl+P åpner rapportdialogen. Se [brukerveiledningen](Brukerveiledning.md) og [faggrunnlaget](Faggrunnlag.html) for beregningsforutsetninger, datagrunnlag og dekningsgrenser.

Nye prosjekter starter med **NEK 400:2026 og IEC 60364**. Åpne **Fil → Åpne beregningseksempel… → Offshore-og-boligkvarter.voltverk** for å prøve forskjellige standarder i samme anlegg. Dobbeltklikk på boligfordelingen TB og åpne **Normgrunnlag**. Den innkommende kabelen W2 følger offshoreprosjektets grunnlag, mens den utgående kabelen W3 arver boligfordelingens valg. [Velg standarder for en anleggsdel](Brukerveiledning.md#velg-standarder-for-en-anleggsdel)

**Kortslutning ved kursenden.** Trykk F5 og velg **Kursender…** for å se Ik min, vernets respons og tidskrav per kabel og feiltype. Rapportdialogen kan ta med samme oversikt. [Slik leser du endepunktskontrollen](Brukerveiledning.md#kontroller-kortslutning-ved-kursenden)

## Les strøm–tid-diagrammet

Velg **Fil → Åpne beregningseksempel…**. To korte eksempler viser hvordan du leser ulike vern.

- **NSX630N.voltverk** har Schneider ComPacT NSX630N med MicroLogic 2.3. Marker Q3 og åpne **Kontroll → Selektivitet**. Trykk **Bare valgt**. Sett avlesningsstrømmen til 5 000 A med Ir på 630 A og Isd på 3 150 A. Korttidstrinnet har 20 ms ikke-utløsningstid og 80 ms maksimal brytetid. Ved 3 150 A befinner avlesningen seg i selve terskelområdet. [Se diagrammet](docs/nsx630n.png)
- **Automatsikring-C16.voltverk** har en trepolet C16. I strøm–tid-vinduet viser kabelvernet begge overbelastningsvilkår for W1. I₂ er 23,2 A og den valgte IEC-grensen er 34,8 A. Velg **Prøvestrømmer I1–I5** for å se verndataene. Tabellen angir prøvestrøm, tidsvilkår og starttilstand for hver prøve. I₂ prøves med varmt vern etter I₁. [Se C16-eksemplet](docs/automatsikring-C16.png)

I vernvelgeren kan du filtrere på **Kurvegrunnlag**. Hver innebygde vernprofil har en produsentkurve, en innstillingsmodell eller dokumenterte prøvepunkter. Åpne profilen for å se hvilke strømmer og innstillinger tidsdataene dekker. Lokale profiler og verndata fra tidligere prosjekter er fortsatt tilgjengelige. [Dekning per fabrikant og produktgruppe](docs/verndekning.md) · [Kilder og metode for kurveavlesning](docs/kurveavlesning.md)

## Prøv vernkoordinering på tre effektbrytere

Velg **Fil → Åpne beregningseksempel… → Selektivitet.voltverk**. Marker Q3 i tegningen og velg **Kontroll → Selektivitet**. Sett avlesningsstrømmen til **10 000 A**. Q2 har da tidligste oppstrøms tid 0,14 s og Q3 har seneste nedstrøms tid 0,08 s. Velg Q2 under **Juster vern** og endre korttidsforsinkelsen tsd fra 0,2 s til 0 s. Tidsmarginen går fra +0,06 s til −0,06 s. **Avbryt** lar deg gjenta forsøket med de opprinnelige innstillingene.

[Vernvalg med kursens dimensjoneringsgrunnlag](docs/vernvalg.png) · [Strøm–tid-diagram med tre vern og selektivitetstabell](docs/vernkoordinering.png)

## Prinsipper for utviklingen

- **Tegningen kommer først.** En ukjent verdi skal kunne stå åpen. Separate kilder, omløp og avgreninger skal kunne tegnes slik de er bygget. Beregningsmotoren angir hvilke driftstilfeller den kan løse.
- **Minst mulig inntasting.** Bruk merkedata fra bibliotek, arv langs faktisk matevei og størrelser som kan utledes. Vis kilden og enheten. Brukeren avgjør når en foreslått verdi skal bli prosjekteringsgrunnlag.
- **Etterprøvbare kontroller.** Knytt resultatet til objekt, driftsform, beregnet verdi, grense og kravgrunnlag. Vis hva som mangler før en kontroll kan avgjøres.
- **Åpen utveksling.** Prosjektfilen er UTF-8 JSON med stabile objekt-ID-er. Kurslister kan hentes fra Excel, CSV og TSV. Eksport støtter Excel, CSV, PDF og SVG. Spesifikke inndata, revisjoner og topologi følger prosjektfilen.
- **Lokalt først, også for AI.** En lokal MCP-klient kan lese en valgt prosjektfil, søke i kataloger, beregne og skrive et eget endringsforslag. Ingen tjeneste trenger å lytte på nettverket. Brukeren vurderer forslaget i tegningen.
- **Samme prosjekt på tvers av fag og tid.** Registrer revisjon når et grunnlag skal fryses, og sammenlign etter videre redigering. Bruk en felles prosjektkatalog når andre skal følge de lagrede endringene.

## Lysbuestudie

Åpne **Fil → Åpne beregningseksempel… → Lysbuestudie-8-cal.voltverk** og velg **Kontroll → Lysbuestudie**. På enlinjeskjemaet vises hendelsesenergi i cal/cm², PPE-nivå etter NFEA og resultat mot prosjektets energigrense. I øvingen ligger felt A under 8 cal/cm². Felt B har lengre brytetid og overskrider grensen. Velg et felt for å se feilstrømmer, lysbuestrøm, utkoblingstid og lysbuegrense. [Skjermbilde](docs/lysbuevisning.png) · [Beregningsgrunnlag og kilder](docs/lysbuegrunnlag.md)

## Tester og bygg

[Kampanje og funnlogg](qa/funn.md) viser kontroller som avdekket feil i beregning, tegning og rapportering. Hver kjøring på Windows og Linux publiserer et komplett testinventar, kontrollmatrise og resultater for 600 IT-kursvarianter, 387 nett- og vernvarianter og 330 likestrømsvarianter. [Arbeidskø og kommandoer](qa/kampanje.md)

Spor testingen fram mot 3.0 i [testmatrisen og oppsettet for testagentene](qa/README.md). [Sammenligningen med Febdok](docs/febdok-referanse.md) viser forutsetninger, målte avvik og åpne punkter. [Dekning av normkrav](docs/kravdekning.md) beskriver hva verifikasjonene omfatter for NEK 400, IEC 60364 og offshoreinstallasjoner.

```sh
python -m unittest discover -s tests
python packaging/build_windows.py -o Voltverk-Windows-x64.zip
```

GUI-testene trenger en skjerm. På en Linux-byggserver kan de kjøres med `xvfb-run -a python -m unittest discover -s tests`. Windows-byggeren kontrollerer nedlastet kjøremiljø og PDF-avhengigheter mot SHA-256. Den kan også bruke en tidligere kontrollert Windows-utgave med `--from-release`.

## Bidra

Bruk **Issues** til feil og ønsker. Oppgi Voltverk-versjon, forventet resultat og en kort fremgangsmåte som kan prøves på et syntetisk anlegg. Endringsforslag behandles som pull requests. Se [bidragsveiledningen](CONTRIBUTING.md).

Den egenutviklede programkoden er tilgjengelig under [MIT-lisensen](LICENSE). Produktnavn, standardhenvisninger og tekniske katalogdata er knyttet til opphavskildene. Se [tredjepartsmateriale](THIRD_PARTY.md).
