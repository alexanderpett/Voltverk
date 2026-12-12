<h1 align="center"><img src="assets/voltverk.svg" width="36" alt=""> Voltverk</h1>

<p align="center">
  Tegn enlinjeskjemaer, beregn fordelingsnett og dokumenter kursene lokalt på PC-en.
</p>

<p align="center">
  <a href="https://github.com/alexanderpett/voltverk/releases"><strong>Windows-utgaver</strong></a> ·
  <a href="Brukerveiledning.md">Brukerveiledning</a> ·
  <a href="docs/ovelser.md">Praktiske øvelser</a> ·
  <a href="https://github.com/alexanderpett/voltverk/issues/new/choose">Meld en feil</a>
</p>

[![Motortavlen i Voltverk med tre avganger og symbolbiblioteket for vern](docs/symbolbibliotek.png)](docs/symbolbibliotek.png)

**Prøv motortavlen.** Åpne [Motortavle.voltverk](examples/Motortavle.voltverk) fra **Fil → Åpne beregningseksempel…**. Velg **Vedlikehold av pumpe** og se hvilken kontaktor som åpner. Trykk <kbd>F5</kbd> for å beregne og <kbd>Ctrl</kbd> + <kbd>P</kbd> for å lage rapport.

## Hva viser vernkurven?

[**Utstyr → Verndata**](docs/vernbibliotek.md) lar deg oppdatere vernbiblioteket separat. I strøm–tid-diagrammet kan du skille IEC-prøvegrenser fra dokumenterte produktdata.

| IEC-referanse · C16 | IEC-referanse · gG 16 A |
| :--- | :--- |
| [![Skravert referanseområde for C16 ved 120 A](docs/iec-c16.png)](docs/iec-c16.png) | [![Prøvegrensene for en smeltesikring på 16 A ved 100 A](docs/iec-gg16.png)](docs/iec-gg16.png) |
| **120 A** ligger mellom prøvepunktene 80 og 160 A. Utløsningstiden ved 120 A er uavklart. | **100 A** ligger mellom prøvegrensene for smelting ved 0,1 s. Total brytetid må dokumenteres for produktet. |

| [Automatsikring C16](examples/Automatsikring-C16.voltverk) | [Tre effektbrytere i serie](examples/Selektivitet.voltverk) |
| :--- | :--- |
| [![Prøvestrømmene I1–I5 og motorstart i C16-diagrammet](docs/automatsikring-C16.png)](docs/automatsikring-C16.png) | [![Strøm–tid-diagram og tidsmarginer for tre effektbrytere](docs/vernkoordinering.png)](docs/vernkoordinering.png) |
| Sammenlign motorens startstrøm med kurven for **Siemens 5SL6** og kabelens strømføringsevne. | Ved **10 kA** skiller det **60 ms** mellom Q3 og Q2. Prøv å endre forsinkelsen på Q2. |

[**Prøv 24 V-eksemplet**](examples/Elektroniske-vern-24V.voltverk) · Velg Q1 og sammenlign med CBM E8 på 4 A. Bytt mellom ampere og × In. Skjul de stiplede hjelpelinjene med **Antatt forløp**.

| [ABB EPD24-E4 og CBM E8](docs/abb-epd24-innstillinger.md) | [Phoenix Contact CBM E8](docs/phoenix-innstillinger.md) |
| :--- | :--- |
| [![ABB EPD24-E4 og Phoenix CBM E8 med 4 A per kanal, startstrøm og Ik i kabelenden](docs/abb-epd.png)](docs/abb-epd.png) | [![Phoenix Contact CBM E8 med to dokumenterte terskler ved 4 A kanalinnstilling](docs/phoenix-cbm.png)](docs/phoenix-cbm.png) |

[Slik leser du kurvene](docs/kurveavlesning.md) · [Kilder for total brytetid](docs/total-brytetid-kilder.md)

## Fra motoravgang til lysbuestudie

| [Motorstarter og feeder](docs/motorstarter.md) | [Hendelsesenergi og vernebekledning](docs/lysbuegrunnlag.md) |
| :--- | :--- |
| [![Skuff med automatsikring, ABB UMC100.3 og motor](docs/motorstarter.png)](docs/motorstarter.png) | [![Lysbuestudie med to tavlefelt på hver sin side av prosjektgrensen](docs/lysbuevisning.png)](docs/lysbuevisning.png) |
| Velg en skuff i motortavlen og åpne **Utstyr → Motorstarter / feeder** for å prøve innstillinger. | Felt A og B har samme feilstrøm. Hvorfor overstiger bare B grensen på **8 cal/cm²**? [Prøv øvingsanlegget](examples/Lysbuestudie-8-cal.voltverk). |

Skjermbildene viser denne kodeversjonen med syntetiske data. Se [faggrunnlag](Faggrunnlag.html) og [dekning av normkrav](docs/kravdekning.md) før du vurderer et virkelig anlegg.

<details>
<summary>Installer, kjør fra kildekode eller bygg Windows-pakken</summary>

Pakk ut hele Windows-pakken og start **Voltverk.exe**. For å kjøre fra kildekode trenger du Python 3.11 eller nyere og Tk. På Debian og Ubuntu heter Tk-pakken `python3-tk`.

```sh
python -m pip install "reportlab>=4,<5"
python main.py
python -m unittest discover -s tests
python packaging/build_windows.py -o Voltverk-Windows-x64.zip
```

På en Linux-server uten skjerm kan du kjøre testene med `xvfb-run -a python -m unittest discover -s tests`. Se [testmatrisen](qa/README.md) og [logg over funn](qa/funn.md).

</details>

[Bidra](CONTRIBUTING.md) · [MIT-lisens](LICENSE) · [Tredjepartsmateriale](THIRD_PARTY.md)
