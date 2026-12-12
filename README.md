![Voltverk – elektriske fordelingsnett](docs/bilder/voltverk.jpg)

<p align="center">
  <a href="https://github.com/alexanderpett/voltverk/releases/latest"><strong>Last ned for Windows x64</strong></a> ·
  <a href="Brukerveiledning.md">Brukerveiledning</a> ·
  <a href="examples/AB-fordeling.voltverk">Øvingsanlegg</a> ·
  <a href="https://github.com/alexanderpett/Voltverk/tree/verndata">Vernbibliotek</a> ·
  <a href="https://github.com/alexanderpett/voltverk/issues/new/choose">Meld en feil</a>
</p>

Tegn enlinjeskjemaer, beregn fordelingsnett og lag PDF-rapporter lokalt på PC-en.

[![A/B-fordeling med to innmatinger og en seksjonsbryter i Voltverk](docs/bilder/enlinjeskjema.png)](docs/bilder/enlinjeskjema.png)

Pakk ut ZIP-filen og start **Voltverk.exe**. Velg **Fil → Åpne beregningseksempel… → AB-fordeling.voltverk** og trykk <kbd>F5</kbd>.

## Hva skjer når A forsyner begge seksjonene?

Velg **Kontroll → Driftsscenario…**. Koble ut S2 og lukk seksjonsbryteren QS.

| Normaldrift | A forsyner B |
| :--- | :--- |
| [![Åpen seksjonsbryter og to separate innmatinger](docs/bilder/normaldrift.png)](docs/bilder/normaldrift.png) | [![S2 er ute og seksjonsbryteren er lukket](docs/bilder/drift-a.png)](docs/bilder/drift-a.png) |
| **85,28 A** i hver tavleseksjon | **170,57 A** i TA, 79,43 A ledig |

## Fra kabelvalg til vernkurve

| Kursdata | Strøm og tid |
| :--- | :--- |
| [![Kabel WA i kursvinduet](docs/bilder/kabel.png)](docs/bilder/kabel.png) | [![Termisk toleransebånd og magnetisk terskel for ABB S203-C63](docs/bilder/strom-tid.png)](docs/bilder/strom-tid.png) |
| Dobbeltklikk på **WA** for å se lengde, tverrsnitt og strømføringsevne. | Velg **ABB S203-C63** på QA for å prøve **Kontroll → Strøm–tid-diagram…**. |

<details>
<summary>Se vernvelgeren med filtrering på fabrikat og poltall</summary>

![Valg av trepolet vern på avgang QA med sammenligning mot belastningsstrømmen](docs/bilder/vernvalg.png)

</details>

## [Vernbiblioteket](https://github.com/alexanderpett/Voltverk/tree/verndata)

| [ABB EPD24](https://github.com/alexanderpett/Voltverk/blob/verndata/devices/v-abb-2CDE601101R2004.json) | [Phoenix Contact CBM E8](https://github.com/alexanderpett/Voltverk/blob/verndata/devices/v-phoenix-2905744-4A.json) |
| :--- | :--- |
| [![Typisk overlasttid for ABB EPD24 ved 4,4 A](https://raw.githubusercontent.com/alexanderpett/Voltverk/verndata/docs/abb-epd.png)](https://github.com/alexanderpett/Voltverk/blob/verndata/docs/abb-epd.png) | [![Tidsområde for Phoenix Contact CBM E8 ved 4,4 A](https://raw.githubusercontent.com/alexanderpett/Voltverk/verndata/docs/phoenix-cbm.png)](https://github.com/alexanderpett/Voltverk/blob/verndata/docs/phoenix-cbm.png) |

Forhåndsvisning av 24 V DC i Voltverk 2026.12.1. [Utforsk produktdata](https://github.com/alexanderpett/Voltverk/blob/verndata/docs/verndekning.md) · [Bidra med en vernfil](https://github.com/alexanderpett/Voltverk/blob/verndata/docs/vernformater.md)

Øvingsanlegget har syntetiske data. Kontroller forutsetningene i [faggrunnlaget](Faggrunnlag.html) før du bruker resultater fra et virkelig anlegg.

<details>
<summary>Kjør fra kildekode, test og bygg for Windows</summary>

Bruk Python 3.11 eller nyere og Tk. På Debian og Ubuntu heter Tk-pakken `python3-tk`.

```sh
python -m pip install "reportlab>=4,<5"
python main.py
python -m unittest discover -s tests
python packaging/build_windows.py -o Voltverk-Windows-x64.zip
```

På en Linux-server uten skjerm kan du kjøre testene med `xvfb-run -a python -m unittest discover -s tests`.

</details>

[Bidra med en endring](CONTRIBUTING.md) · [MIT-lisens](LICENSE) · [Tredjepartsmateriale](THIRD_PARTY.md)
