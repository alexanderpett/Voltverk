# GitHub Copilot i Voltverk

Koble et lagret prosjekt til **GitHub Copilot** i VS Code, Copilot CLI eller Visual Studio. Windows-pakken inneholder Python og en lokal MCP-server. Klienten må være installert på samme PC, med GitHub-innlogging og tillatelse til å bruke MCP.

Windows-appen **Microsoft Copilot** har ingen dokumentert tilkobling via disse prosjektfilene. Microsoft 365 Copilot og Copilot Studio har egne oppsett for eksterne tilkoblinger. Voltverk kommuniserer direkte med klienten via `stdio` og åpner ingen nettverksport.

## Prøv med et øvingsprosjekt

1. Åpne en kopi av et eksempel i Voltverk og velg **AI → Koble til Copilot**. Lagre prosjektet hvis du blir bedt om det.
2. Velg klient og en privat arbeidsmappe. Prosjektfilen kan ligge i en annen mappe. Fjern haken for separate forslag hvis du bare vil lese og beregne.
3. Se over kommandoen. Velg **Lagre oppsett**. Voltverk tester serveren lokalt og legger til `voltverk` i oppsettsfilen. Du får spørsmål før en tidligere Voltverk-tilkobling erstattes.
4. Åpne mappen eller løsningen i klienten som angitt nedenfor. Godkjenn bare mapper, servere og kommandoer du kjenner.
5. Start en ny chat med verktøy aktivert. Be om «Bruk project_read fra voltverk og vis bare prosjektnavnet». Se etter et vellykket kall til `project_read` og kontroller navnet. Et svar fra chatten alene bekrefter ikke forbindelsen.

| Klient | Oppsettsfil i valgt mappe | Slik kontrollerer du forbindelsen |
|---|---|---|
| GitHub Copilot · VS Code | `.mcp.json` med `mcpServers` | Velg **Åpne i VS Code** og sjekk at `voltverk` er tilgjengelig i Copilot. |
| GitHub Copilot · CLI | `.mcp.json` med `mcpServers` | Start `copilot` i denne mappen. Skriv `/mcp list` i økten og sjekk at `voltverk` er tilkoblet. |
| GitHub Copilot · Visual Studio | `.vs/mcp.json` med `servers` | Velg mappen med løsningen ved lagring, åpne løsningen og aktiver `voltverk` i verktøylisten i Copilot Chat. |
| VS Code · eldre Local-oppsett | `.vscode/mcp.json` med `servers` | Bruk **MCP: List Servers** i kommandopaletten og start `voltverk`. |

**Hva sendes videre?** Selv om du bare spør om navnet, returnerer `project_read` hele den lagrede modellen til klienten. Verktøy kan også hente revisjonsopplysninger. Disse dataene kan sendes videre til KI-tjenesten. Andre verktøy i klienten kan ha egne filrettigheter. Følg prosjektets regler for deling og hold prosjekt, oppsettsfil og forslag utenfor Git. Voltverk gjør ingen endringer i klientens globale brukerprofil.

## Fra forslag til tegning

Be Copilot om å «Bruke project_read, foreslå et tydeligere prosjektnavn og lagre det som et forslag med stage_proposal. La prosjektfilen være urørt».

1. Velg **AI → Gjennomgå forslag**. Forslag legges ved prosjektfilen som `Navn.voltforslag`, `Navn.2.voltforslag` osv. Bruk **Oppdater liste** hvis vinduet allerede står åpent. **Velg fil** åpner et forslag fra en annen mappe.
2. Velg **Vis endringer**. Les gjennom endringene og velg **Avvis** eller **Bruk i tegningen**. Forslaget må passe til gjeldende prosjektinnhold. Med lesetilgang kan du se gjennom forslag.
3. Kontroller beregningsgrunnlaget og resultatene faglig. Du kan angre i arbeidskopien før du velger **Lagre**. Start MCP-serveren på nytt etter lagring. Be om et nytt forslag hvis det gamle tilhører en tidligere revisjon.

## Feilsøking

- **Test lokalt** starter den medfølgende serverkommandoen, kontrollerer verktøylisten og sammenligner svaret fra `project_read` med det åpne prosjektet. Den bruker ingen Copilot-konto eller KI-tjeneste og skriver ingen oppsettsfil.
- **Testen virker, men Copilot finner ingen verktøy.** Kontroller arbeidsmappen, valgt klient, pålogging, tillit og organisasjonens MCP-innstillinger. Bruk ett aktivt oppsett per prosjekt. Start en ny økt.
- **Copilot CLI finner ingen server.** `copilot mcp get voltverk` viser innlastet konfigurasjon. Kontroller live-status i økten med `/mcp list`. Hvis klienten krever en Git-mappe for automatisk søk, kan du starte `copilot --additional-mcp-config "@.mcp.json"` fra arbeidsmappen etter å ha kontrollert alle serverne i filen.
- **Oppsett med kommentarer eller ukjent format.** Voltverk lar filen stå uendret. Bruk **Kopier JSON** og legg inn bare oppføringen `voltverk` under riktig nøkkel i klientens oppsett.
- **Flyttet prosjekt eller ny Voltverk-mappe.** Pakk ut hele Windows-pakken. Åpne prosjektet og lagre oppsettet på nytt. For å koble fra sletter du bare oppføringen `voltverk` i oppsettsfilen og starter klienten på nytt.

## Offisiell dokumentasjon

[VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) · [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) · [Visual Studio](https://learn.microsoft.com/en-us/visualstudio/ide/mcp-servers) · [MCP på Windows](https://learn.microsoft.com/en-us/windows/ai/mcp/overview) · [Microsoft 365 Copilot](https://learn.microsoft.com/en-us/microsoft-365/copilot/connectors/federated-connectors-overview) · [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-add-existing-server-to-agent)
