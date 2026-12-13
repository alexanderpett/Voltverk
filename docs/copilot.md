# GitHub Copilot i Voltverk

Med **AI → Koble til Copilot** kan du gi GitHub Copilot tilgang til ett lagret Voltverk-prosjekt via en lokal MCP-server. Du trenger en lokal installasjon av VS Code med Copilot eller GitHub Copilot CLI og tilgang til å bruke MCP. Logg inn i klienten. Windows-pakken til Voltverk har med Python og serveren.

## Første tilkobling

1. Åpne et testprosjekt. Velg **AI → Koble til Copilot** og eventuelt **Lagre prosjekt**. Velg en privat arbeidsmappe med **Velg mappe**. Standardvalget er mappen med prosjektfilen.
2. Velg **GitHub Copilot · VS Code og CLI**. Fjern haken for separate forslag hvis du bare vil lese eller beregne. Velg **Test lokalt**. Testen starter serveren, åpner prosjektet og ber om listen over verktøy. Copilot-pålogging og nettverk testes separat i klienten.
3. Se gjennom kommandoen og velg **Lagre oppsett**. Voltverk tester serveren på nytt og legger til `voltverk` i `.mcp.json`. Hvis en annen Voltverk-tilkobling finnes fra før, får du spørsmål før den erstattes. Andre servere beholdes.
4. Velg **Åpne i VS Code** eller åpne samme mappe manuelt. Kontroller kommandoen før du godkjenner serveren. Start en ny Copilot-chat med verktøy aktivert og prøv «Bruk project_read fra voltverk og vis prosjektnavnet». Kontroller at klienten faktisk kaller verktøyet.

**Personvern.** MCP-serveren leser den lagrede modellen og kan vise revisjonsopplysninger. Verktøyenes svar kan sendes til KI-tjenesten. Også andre verktøy i klienten kan ha egne filrettigheter. Følg prosjektets regler for deling. Hold oppsettsfilen med lokale filstier, prosjektet og forslagene utenfor Git. En egen arbeidsmappe kan brukes selv om prosjektfilen ligger et annet sted.

## Fra forslag til tegning

Be for eksempel Copilot om å «Bruke project_read, foreslå et tydeligere prosjektnavn og lagre det som et forslag med stage_proposal. La prosjektfilen være urørt».

1. Velg **AI → Gjennomgå forslag**. Forslag legges ved prosjektfilen som `Navn.voltforslag`, `Navn.2.voltforslag` osv. Velg **Oppdater liste** om filen ble laget mens vinduet var åpent. **Velg fil** åpner et forslag fra en annen mappe.
2. Velg **Vis endringer**. Les endringene, og velg **Avvis** eller **Bruk i tegningen**. Et forslag må passe til gjeldende prosjektinnhold. Med lesetilgang kan du se gjennom forslag.
3. Kontroller beregningsgrunnlaget og resultatene faglig. Du kan angre i arbeidskopien før du velger **Lagre**. Start MCP-serveren på nytt etter lagring slik at den leser den nye modellen. Be om et nytt forslag hvis det gamle tilhører en tidligere revisjon.

## Hvis verktøyene mangler

- **Ny Copilot i VS Code** leser `mcpServers` i `.mcp.json` i roten av arbeidsmappen. Sjekk hvilken mappe som faktisk er åpen, hvilke servere klienten har godkjent og organisasjonens MCP-innstillinger.
- **Eldre VS Code med Local** bruker `servers` i `.vscode/mcp.json`. Velg **VS Code · eldre Local-oppsett** før lagring. Bruk bare ett aktivt oppsett per prosjekt for å unngå konkurrerende tilkoblinger.
- **Copilot CLI** kan lese `.mcp.json` i en betrodd, lokal Git-arbeidsmappe. Åpne CLI der og bruk `/mcp` for å se serverne. Ingen global brukerfil endres av Voltverk.
- **Oppsettsfil med kommentarer eller ukjent format** blir stående uendret. Bruk **Kopier JSON** og legg inn bare oppføringen `voltverk` under riktig nøkkel i klientens konfigurasjon.
- **Flyttet prosjekt eller ny Voltverk-mappe** krever oppdatert kommando. Åpne prosjektet og lagre oppsettet på nytt. Fjern tilkoblingen ved å slette bare oppføringen `voltverk` i oppsettsfilen og starte klienten på nytt.

[Microsofts referanse for oppsett av MCP i VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) · [GitHubs veiledning for Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers)
