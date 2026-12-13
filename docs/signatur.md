# Kontroller en Windows-utgave

Fra og med 2026.12.5 publiserer Voltverk separate digitale signaturer for hele Windows-pakken og for startfilen. [Sigstore](https://www.sigstore.dev/) knytter signaturen til Voltverks GitHub-arbeidsflyt. Byttes en fil ut, skal kontrollen av den filen feile.

**Kontroller ZIP-filen før du pakker den ut.** Det er bare ZIP-signaturen som også dekker Python-koden, bibliotekene og resten av innholdet. En gyldig signatur sier hvor filen kommer fra. Elektriske beregninger må fortsatt kontrolleres uavhengig.

## Slik kontrollerer du 2026.12.6

1. Hent [Windows-pakken og begge filene som ender på .sigstore.json](https://github.com/alexanderpett/Voltverk/releases/tag/v2026.12.6) til samme mappe.
2. Installer [Cosign 3 fra Sigstore](https://docs.sigstore.dev/cosign/system_config/installation/).
3. Åpne PowerShell i mappen. Kjør kommandoene under. Hvis en kontroll feiler, stopp og hent nye filer fra den offisielle utgivelsen.

~~~powershell
$zip = 'Voltverk-2026.12.6-Windows-x64.zip'
$identity = 'https://github.com/alexanderpett/Voltverk/.github/workflows/sign-release.yml@refs/heads/main'
$issuer = 'https://token.actions.githubusercontent.com'
cosign verify-blob --bundle "$zip.sigstore.json" --certificate-identity $identity --certificate-oidc-issuer $issuer $zip
if ($LASTEXITCODE -ne 0) { throw 'Kunne ikke bekrefte ZIP-signaturen' }

$dest = Join-Path $PWD ('Voltverk-' + [guid]::NewGuid())
Expand-Archive -LiteralPath $zip -DestinationPath $dest -ErrorAction Stop
$exe = Join-Path $dest 'Voltverk/Voltverk.exe'
cosign verify-blob --bundle Voltverk.exe.sigstore.json --certificate-identity $identity --certificate-oidc-issuer $issuer $exe
if ($LASTEXITCODE -ne 0) { throw 'Kunne ikke bekrefte startfilen' }
~~~

Begge kontrollene skal gi **Verified OK**. Bruk alltid signaturer fra samme utgave som ZIP-filen.

Windows leser innebygde Authenticode-signaturer. Versjon 2026.12.6 har separate Sigstore-signaturer og kan fortsatt vises med ukjent utgiver. Behold sikkerhetsinnstillingene på PC-en. Følg lokale IT-regler ved installasjon. [Microsoft Store-pakking](microsoft-store.md) og [WinGet](winget.md) er egne steg i distribusjonen.

## Rutine for nye utgivelser

1. Kjør Windows release fra main på samme commit som den nye versjonstaggen. Vent til alle plattformtester og Windows-byggingen har bestått. Ta vare på ID-en til den vellykkede Windows release-kjøringen.
2. Etter publisering kjører du [Sign Windows release](https://github.com/alexanderpett/Voltverk/actions/workflows/sign-release.yml) på main med tagg og kjørings-ID. Signeringsjobben kontrollerer bygg, tagg, sjekksum og publisert innhold mot hverandre før den signerer. Den bruker kortlivede sertifikater og kontrollerer eksisterende signaturer ved gjentatt kjøring. Filer skal aldri overskrives.
3. Kontroller begge publiserte signaturer med samme utsteder og identitet som over. Bytt ut versjonsnummeret i filnavnet. Stans ved avvik og undersøk årsaken.
4. Kjør [Test Windows distribution](https://github.com/alexanderpett/Voltverk/actions/workflows/check-distribution.yml) på main med de samme verdiene. Kontroller WinGet på Windows og test bygging av MSIX før innsending til Microsoft.
