![Voltverk – elektriske fordelingsnett](docs/bilder/voltverk.jpg)

# Voltverk

Tegn enlinjeskjemaet, velg driftsbilde og se hvordan lasten fordeler seg. Voltverk er et lokalt PC-program for å beregne og dokumentere elektriske fordelingsnett. Du kan begynne med en skisse og fylle inn kabel-, kilde- og verndata etter hvert.

**[Last ned for Windows x64](https://github.com/alexanderpett/Voltverk/releases/latest)** · [Brukerveiledning](Brukerveiledning.md) · [Beregningseksempel](examples/AB-fordeling.voltverk) · [Meld en feil](https://github.com/alexanderpett/Voltverk/issues/new/choose)

[![To tavleseksjoner med hver sin mating, en åpen seksjonsbryter og to utgående kurser i Voltverk](docs/bilder/enlinjeskjema.png)](docs/bilder/enlinjeskjema.png)

*Eksemplet «A/B-fordeling med seksjonsbryter» i Voltverk 2.5. Åpne det fra Fil → Åpne beregningseksempel og trykk F5 for å beregne normaldrift.*

## Kom i gang

Åpne den utpakkede Windows-mappen og start **Voltverk.exe**. Du kan kjøre fra kildekoden med Python 3.11 eller nyere, Tk og ReportLab. På Debian/Ubuntu følger Tk med pakken `python3-tk`.

```sh
python -m pip install "reportlab>=4,<5"
python main.py
```

Dobbeltklikk på et objekt eller en forbindelse for å åpne kursen. F5 beregner gjeldende driftsscenario. Ctrl+P åpner rapportdialogen. Se [brukerveiledningen](Brukerveiledning.md) og [faggrunnlaget](Faggrunnlag.html) for beregningsforutsetninger, datagrunnlag og dekningsgrenser.

## Prinsipper for utviklingen

- **Tegningen kommer først.** En ukjent verdi skal kunne stå åpen. Separate kilder, omløp og avgreninger skal kunne tegnes slik de er bygget. Beregningsmotoren angir hvilke driftstilfeller den kan løse.
- **Minst mulig inntasting.** Bruk merkedata fra bibliotek, arv langs faktisk matevei og størrelser som kan utledes. Vis kilden og enheten. Brukeren avgjør når en foreslått verdi skal bli prosjekteringsgrunnlag.
- **Etterprøvbare kontroller.** Knytt resultatet til objekt, driftsform, beregnet verdi, grense og kravgrunnlag. Vis hva som mangler før en kontroll kan avgjøres.
- **Åpen utveksling.** Prosjektfilen er UTF-8 JSON med stabile objekt-ID-er. Kurslister kan hentes fra Excel, CSV og TSV. Eksport støtter Excel, CSV, PDF og SVG. Spesifikke inndata, revisjoner og topologi følger prosjektfilen.
- **Lokalt først, også for AI.** En lokal MCP-klient kan lese en valgt prosjektfil, søke i kataloger, beregne og skrive et eget endringsforslag. Ingen tjeneste trenger å lytte på nettverket. Brukeren vurderer forslaget i tegningen.
- **Samme prosjekt på tvers av fag og tid.** Registrer revisjon når et grunnlag skal fryses, og sammenlign etter videre redigering. Bruk en felles prosjektkatalog når andre skal følge de lagrede endringene.

## Tester og bygg

```sh
python -m unittest discover -s tests
python packaging/build_windows.py -o Voltverk-Windows-x64.zip
```

GUI-testene trenger en skjerm. På en Linux-byggserver kan de kjøres med `xvfb-run -a python -m unittest discover -s tests`. Windows-byggeren kontrollerer nedlastet kjøremiljø og PDF-avhengigheter mot SHA-256. Den kan også bruke en tidligere kontrollert Windows-utgave med `--from-release`.

## Bidra

Bruk **Issues** til feil og ønsker. Oppgi Voltverk-versjon, forventet resultat og en kort fremgangsmåte som kan prøves på et syntetisk anlegg. Endringsforslag behandles som pull requests. Se [bidragsveiledningen](CONTRIBUTING.md).

Den egenutviklede programkoden er tilgjengelig under [MIT-lisensen](LICENSE). Produktnavn, standardhenvisninger og tekniske katalogdata er knyttet til opphavskildene. Se [tredjepartsmateriale](THIRD_PARTY.md).
