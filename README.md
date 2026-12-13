![Voltverk – elektriske fordelingsnett](docs/bilder/voltverk.jpg)

<p align="center">
  <a href="https://github.com/alexanderpett/Voltverk/releases/download/v2026.12.7/Voltverk-2026.12.7-Windows-x64.zip"><strong>Last ned 2026.12.7 for Windows x64</strong></a> ·
  <a href="https://github.com/alexanderpett/Voltverk/releases/tag/v2026.12.7">Versjonsmerknader</a> ·
  <a href="https://github.com/alexanderpett/Voltverk/blob/v2026.12.7/Brukerveiledning.md">Brukerveiledning</a> ·
  <a href="https://github.com/alexanderpett/Voltverk/tree/verndata">Vernbibliotek</a> ·
  <a href="https://github.com/alexanderpett/Voltverk/issues/new/choose">Meld en feil</a>
</p>

**Voltverk** er et gratis, åpent Windows-program for enlinjeskjemaer, kabeldimensjonering, kortslutningsberegning, vernkoordinering og lysbuestudier. Prosjektene lagres lokalt.

[Hurtigstart på én side (PDF)](docs/Voltverk-hurtigstart.pdf) · [Kontroller signaturen](docs/signatur.md) · [WinGet](docs/winget.md) · [English quick start](docs/english.md) · [Help translate / Bidra med språk](locales/README.md) · [For protective device manufacturers](docs/manufacturers.md)

**Første oppstart** gir valg av språk, land, normprofil og nett. Du kan endre valgene senere under **Fil → Innstillinger**. Bokmål er grunnspråket. Engelsk, svensk, dansk og tysk er utkast. Enkelte fagvinduer, rapporter og meldinger er fortsatt på norsk.

> **Offisiell utgave under utprøving.** Bruk en kopi av prosjektet. Kontroller underlag og resultater uavhengig før dimensjonering. [Se åpne faglige kontrollpunkter](qa/funn.md).

[![Tre avganger på motortavlen og det nye symbolbiblioteket i Voltverk](docs/bilder/symbolbibliotek.png)](docs/bilder/symbolbibliotek.png)

**Prøv en motortavle.** Velg **Pakk ut alle** i Windows, åpne mappen **Voltverk** og start **Voltverk.exe**. Åpne **Fil → Åpne beregningseksempel… → Motortavle.voltverk**. Velg et driftsscenario og trykk <kbd>F5</kbd>.

## Hvilket felt overstiger 8 cal/cm²?

[![Felt A er innenfor prosjektgrensen med 6,17 cal/cm². Felt B er over med 9,88 cal/cm².](docs/bilder/lysbuevisning.png)](docs/bilder/lysbuevisning.png)

Åpne **Lysbuestudie-8-cal.voltverk** og velg **Hendelsesenergi** over tegningen. Bytt til **Felt B frakoblet** og sammenlign med **Alle driftsbilder**.

| [Strømforsyning og DC-nett](https://github.com/alexanderpett/Voltverk/blob/v2026.12.7/docs/dc-nett.md) | [Rapport og utskrift](https://github.com/alexanderpett/Voltverk/blob/v2026.12.7/docs/rapportgrunnlag.md) |
| :--- | :--- |
| [![To parallelle strømforsyninger med Un 24 V og Uinn 25 V](docs/bilder/dc-nett.png)](docs/bilder/dc-nett.png) | [<img src="docs/bilder/rapport.png" alt="Rapporten er merket som utkast. Vis funn åpner listen over mangler." width="315">](docs/bilder/rapport.png) |
| Angi nominell og innstilt spenning hver for seg. Velg jording, midtleder og antall parallelle PSU-er. | Med <kbd>Ctrl</kbd> + <kbd>P</kbd> ser du om grunnlaget er komplett. Velg **Vis funn…** for å finne berørte kurser. |

## Strøm–tid for 24 V DC

| [ABB EPD24-E4](https://github.com/alexanderpett/Voltverk/blob/v2026.12.7/docs/abb-epd24-innstillinger.md) | [Phoenix Contact CBM E8](https://github.com/alexanderpett/Voltverk/blob/v2026.12.7/docs/phoenix-innstillinger.md) |
| :--- | :--- |
| [![Kanalinnstillinger og tidsstyrte trinn for ABB EPD24-E4](docs/bilder/abb-epd.png)](docs/bilder/abb-epd.png) | [![Terskler og tidsområde for Phoenix Contact CBM E8](docs/bilder/phoenix-cbm.png)](docs/bilder/phoenix-cbm.png) |

[Utforsk produktdata](https://github.com/alexanderpett/Voltverk/tree/verndata) · [Koble til GitHub Copilot](https://github.com/alexanderpett/Voltverk/blob/v2026.12.7/docs/copilot.md) · [Se alle eksemplene](https://github.com/alexanderpett/Voltverk/tree/v2026.12.7/examples)

Bildene viser syntetiske øvingsanlegg i Voltverk. Se [faggrunnlaget](https://github.com/alexanderpett/Voltverk/blob/v2026.12.7/Faggrunnlag.html) før du vurderer et virkelig anlegg.

<details>
<summary>Øv på A/B-fordeling</summary>

[![A/B-fordeling med to innmatinger og en seksjonsbryter](docs/bilder/enlinjeskjema.png)](docs/bilder/enlinjeskjema.png)

Velg [AB-fordeling.voltverk](examples/AB-fordeling.voltverk) i eksempelsamlingen. [Se flere øvelser](docs/ovelser.md).

</details>

<details>
<summary>Kjør fra kildekode, test og bygg for Windows</summary>

Bruk [kildekoden for 2026.12.7](https://github.com/alexanderpett/Voltverk/tree/v2026.12.7) for å kjøre samme versjon som Windows-pakken.

Bruk Python 3.11 eller nyere og Tk. På Debian og Ubuntu heter Tk-pakken `python3-tk`.

```sh
git clone --branch v2026.12.7 --depth 1 https://github.com/alexanderpett/Voltverk.git Voltverk-2026.12.7
cd Voltverk-2026.12.7
python -m pip install "reportlab>=4,<5"
python main.py
python -m unittest discover -s tests
python packaging/build_windows.py -o Voltverk-Windows-x64.zip
```

På en Linux-server uten skjerm kan du kjøre testene med `xvfb-run -a python -m unittest discover -s tests`.

</details>

[Bidra med en endring](CONTRIBUTING.md) · [MIT-lisens](LICENSE) · [Tredjepartsmateriale](THIRD_PARTY.md)
