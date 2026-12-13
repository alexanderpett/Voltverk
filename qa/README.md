# Kvalitetssikring mot Voltverk 3.0

[Dekningsmatrisen](coverage.toml) knytter hvert kontrollpunkt til en rolle, de konkrete testmetodene, eventuelle offentlige kilder og grensene for hva testene dekker. `automated` betyr at kontrollpunktet har navngitte tester. Kjøringen rapporterer `pass` først når alle disse testene har bestått. `pending` er et åpent kontrollpunkt som trenger mer underlag eller faglig vurdering. Resultatene gjelder testprosjektene. Samsvar for en installasjon krever faglig verifikasjon med anleggets eget underlag.

## Kjør testene

Bruk Python 3.11 eller nyere, Tk og ReportLab. Kjør fra rotmappen. På Linux uten aktiv skjerm, bruk Xvfb med `xauth`. På Windows eller Linux med aktiv skjerm kan du kjøre Python-kommandoen direkte. Alle tre rollene omfatter testmetoder med Tk og trenger aktiv skjerm eller Xvfb.

```sh
python -m pip install 'reportlab>=4,<5'
xvfb-run -a python qa/run.py
```

```sh
python qa/run.py --role stress
python qa/run.py --case NORM-OVERLOAD --output qa/results/overload
```

`report.json` inneholder test-ID, status og logg for hver navngitte test, koblingen til dekningsmatrisen, plattformen og eventuell GitHub-revisjon. `summary.md` viser status og hva hver kontroll dekker. En automatisert test som feiler, hoppes over, markerer forventet feil eller ikke lastes, gir feilkode. Et åpent `pending`-punkt står i rapporten uten å gi feilkode. Et utvalg som bare inneholder åpne punkter rapporteres samlet som `pending`.

GitHub Actions kjører testinventaret, dekningsmatrisen og tre serier med syntetiske kurs- og vernvarianter på Windows og Linux ved push, pull request og manuell kjøring av arbeidsflyten **Voltverk**. Begge plattformer får egen oppsummering og egen `voltverk-qa-*`-artefakt. Testkjøringen bruker lokale testdata og krever ingen modelltjeneste eller API-nøkkel.

## Agentroller for gjennomgang på forespørsel

[Arbeidskø og funnlogg](kampanje.md) beskriver kartlegging, tegning, stresstesting, normvurdering, retting og uavhengig kontroll.

Åpne prosjektets rotmappe i Codex og be eksplisitt om å delegere. Velg fagrollen endringen gjelder. Ved en større kampanje kan en kartlegger fordele oppgavene, en egen agent rette funn og en annen etterprøve rettelsene. Tegne- og stressrollen bruker `gpt-6.2-sol` med middels resonneringsnivå. Normrollen arver modellen fra økten. Modellvalg kan tilpasses i en lokal kopi av konfigurasjonen. Rollene kan også utføres manuelt ved å følge instruksjonene i TOML-filene. [Prosjektlokale rolledefinisjoner](../.codex/agents) · [OpenAI om prosjektlokale underagenter](https://learn.chatgpt.com/docs/agent-configuration/subagents)

| Agent | Rolle | Lokal kommando |
| --- | --- | --- |
| `voltverk_drawing` | Gjennomfør design og oppdatering fra tegningen, og kontroller lagret prosjekt og rapport. | `xvfb-run -a python qa/run.py --role drawing` |
| `voltverk_stress` | Prøv ufullstendig, motstridende og feilplassert underlag. Let særlig etter positive resultater på feil grunnlag. | `xvfb-run -a python qa/run.py --role stress` |
| `voltverk_standards` | Kontroller hvilket normpunkt og prosjektgrunnlag hvert testresultat faktisk dekker. | `xvfb-run -a python qa/run.py --role standards` |

Forslag til oppgave i Codex ved utgivelse:

> Be `voltverk_drawing`, `voltverk_stress` og `voltverk_standards` gjennomgå denne revisjonen parallelt. Gi hver agent ansvar for sin rolle i `qa/coverage.toml`. La dem kjøre den relevante rollen og undersøke konkrete avvik og åpne punkter knyttet til endrede filer. Bruk egne utdatamapper med `--output qa/results/drawing`, `--output qa/results/stress` og `--output qa/results/standards`. Bruk syntetiske kopier. Behold funnene lokalt. Samle resultatene med test-ID, reproduksjon, forventet og observert resultat, evidensgrense og gjenstående faglig kontroll.

Oppgi for hvert funn:

- Revisjon, plattform, kontroll-ID og test-ID eller en kort reproduksjon fra tegningen.
- Syntetisk prosjekt og driftsmodus, nødvendige inndata med enheter, samt forventet og observert resultat.
- Utgave og dokumentert normpunkt når relevant, med kilde og begrunnelse for anvendelighet. Oppgi manglende underlag eksplisitt.
- Konsekvensen, med høyest prioritet til en ubegrunnet positiv vurdering, og hvilke tester som må kjøres etter en eventuell rettelse.

## Kilder og vedlikehold

Kontroller kravdekning og metode mot prosjektets faggrunnlag. Bruk de redigerbare testprosjektene til å gjenta scenarier med konvensjonell utløsestrøm og skille mellom offshoreprosess og boligkvarter. [Kravdekning](../docs/kravdekning.md) · [Faggrunnlag](../Faggrunnlag.html) · [Automatsikring C16](../examples/Automatsikring-C16.voltverk) · [Offshore og boligkvarter](../examples/Offshore-og-boligkvarter.voltverk)

FEBDOK-referansen viser inndata, uavhengige formler, observerte verdier, avvik og åpne sammenligningspunkter for 690 V og 230 V IT. Kjør `STRESS-FEBDOK-NUMERIC` og `STRESS-FEBDOK-MISSING-INPUT` for å gjenta kontrollene. [Referanse og beregninger](../docs/febdok-referanse.md) · [Redigerbart prosjekt](../examples/Febdok-referanse-230V-IT.voltverk)

NEK 400:2026 gjelder fra 1. juli 2026. DSBs overgangsregler åpner også for prosjektering etter 2022-utgaven ut 2026, med utførelse og ferdigstillelse innen utgangen av 2027. Det prosjekterte grunnlaget må dokumenteres for det enkelte anlegget. [NEK 400](https://www.nek.no/produkter/nek-400/) · [DSBs overgangsregler](https://www.dsb.no/elsikkerhet/elektriske-anlegg-og-utstyr/overgangsregler-for-nek-400/)

IEC 60364-4-41 gjelder beskyttelse mot elektrisk støt. IEC 60364-4-43 gjelder overstrømsbeskyttelse. Bruk vurdert normutgave og eventuell norsk tilpasning når prosjektkrav og sammenligningsverdier fastsettes. [IEC 60364-4-41](https://webstore.iec.ch/en/publication/60169) · [IEC 60364-4-43](https://webstore.iec.ch/en/publication/28432)

IEC 61892-2 gjelder systemdesign for faste og flyttbare offshore petroleumsinnretninger. Havtils § 47 med veiledning gir grunnlag for å vurdere elektrisk forsyning i relevante driftsmodi. Bruk av et særskilt normgrunnlag for boligkvarteret må dokumenteres for prosjektet. [IEC 61892-2](https://webstore.iec.ch/en/publication/33805) · [Havtil § 47](https://www.havtil.no/regelverk/alle-forskrifter/innretningsforskriften/VII/47/?expandGuideline=true&hideParagraph=false)

IEC 60079-14 dekker design, utstyrsvalg, installasjon og førstegangsinspeksjon for relevante Ex-installasjoner. IEC 61892-7 dekker farlige områder offshore. Motortestene i matrisen dekker sammenligning av brytetid og dokumentert tE ved ett spesifisert driftspunkt. Resten av Ex-verifikasjonen står åpent. [IEC 60079-14](https://webstore.iec.ch/en/publication/66049) · [IEC 61892-7](https://webstore.iec.ch/en/publication/27009) · [Havtil § 10a](https://www.havtil.no/regelverk/alle-forskrifter/innretningsforskriften/III/10a/?expandGuideline=true&hideParagraph=false)

Ved ny dekning, legg inn en stabil kontroll-ID, rollen, den forventede adferden, evidensgrensen og nøyaktig test-ID. Oppdater kildene og angi utgaven og punktet når det er faglig verifisert. Offentlige produktsider dokumenterer utgave og overordnet virkeområde. Ved verifikasjon av normkrav, bruk lovlig tilgjengelig normtekst og referer til punktnummeret. Hold sertifikater, private prosjekter og lisensiert normtekst utenfor testdata og CI-artefakter. Se også [faggrunnlaget](../Faggrunnlag.html).

## GitHub Copilot i Windows-pakken

Under bygging kjører en egen Windows-jobb GitHub Copilot CLI med den utpakkede pakken i en mappe med mellomrom. En lokal testserver på 127.0.0.1 ber klienten kalle Voltverk med et syntetisk anlegg. Testen verifiserer lesing, to separate forslag, retur til lesetilgang og uendret prosjektfil. Den bruker ingen innlogging eller ekstern språkmodell. Tilgang hos den enkelte bruker og andre Copilot-klienter testes separat.

For å gjenta testen fra kildekoden med en utpakket Windows-pakke, kjør følgende i PowerShell på en isolert Windows-testmaskin.

~~~powershell
.\packaging\check_copilot.ps1 -Voltverk .\Voltverk
~~~

Skriptet laster ned en bestemt CLI-versjon fra npm og kontrollerer SHA-512 før utpakking. Bruk parameteren `-Copilot` med den lokale banen til en offisiell `copilot.exe` for å hoppe over nedlastingen.
