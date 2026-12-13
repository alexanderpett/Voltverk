# Bidra til Voltverk

[Help translate Voltverk](locales/README.md) · [Rett en oversettelse uten å kode](locales/README.md)


Opprett en feilrapport eller et funksjonsønske i Issues. En kollega skal kunne forstå hendelsen uten å kjenne ditt anlegg. Bruk syntetiske betegnelser, enheter og et minimalt diagram som gjenskaper problemet. Behold operatørtegninger, kursopptak, sertifikater og lisensierte standarddokumenter i prosjektets private arbeidsområde.

Før en endring gjøres, beskriv hvilken arbeidsoppgave brukeren løser. Ved endring i beregninger oppgis metode, gyldighetsområde, enheter, forventet tall og grunnlag. En annen leser skal kunne gjenta kontrollen uavhengig. Bruk «Mangler grunnlag» når nødvendige inndata eller beregningsmetoden mangler.

Opprett en gren og en pull request knyttet til saken. Ta med en målrettet regresjonstest hvis oppførselen ellers kan falle ut ubemerket. Kjør testsuiten og prøv arbeidsflyten fra tegningen. Dokumenter eventuelle begrensninger og påvirkning på eksisterende prosjekter. Byggserveren kjører testene på Windows og Linux.

For oppfølging med Codex kan eieren lenke til saken eller PR-en i en oppgave. Beskriv ønsket sluttresultat. Agenten kan reprodusere feilen, gjennomgå endringen og opprette en rettelse på egen gren når GitHub-tilgangen tillater det. Fagansvarlig vurderer endringer i sikkerhetsrelaterte beregninger før utgivelse.

## Nye vern og utløserenheter

- Oppgi bestillingsnummer, variant, manualens utgave og sidetall for hver innstilling og tidskurve. Merk hvilke verdier som gjelder hele modulen, hvilke som gjelder én kanal og hvilke som er faste ved bestilling.
- Gå gjennom produsentens velgere, trinn, grenser, avhengigheter, enheter, deaktiveringsmuligheter og fabrikkvalg. Registrer også funksjoner som mangler støtte i [oversikten](docs/innstillingsdekning.md). Skill fabrikkvalg fra bekreftet innstilling i anlegget.
- Legg ved en syntetisk prøve før, på og etter hver terskel. Angi om tiden er typisk, en grense, til utløsing eller til fullstendig bryting. Vis antatte forbindelser stiplet. En interpolert illustrasjon skal aldri bli dokumentasjon av brytetid eller selektivitet.
- Prøv alle gyldige kanalstrømmer eller innstillingsområder, produktbytte, feil nett, lagring, ny åpning og angre. Kontroller både egenskapspanelet, kursskjemaet og strøm–tid-diagrammet. Ved nye betjeningsfunksjoner må støtten i programmet testes sammen med biblioteksfilen.
