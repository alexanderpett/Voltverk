# Voltverk med WinGet

WinGet er Microsofts pakkebehandler for Windows. Et IT-miljø kan bruke den til å installere,
oppgradere og avinstallere samme utgave på mange PC-er. Voltverk bruker den samme
[Windows-pakken som på GitHub](https://github.com/alexanderpett/Voltverk/releases/latest).
Programmet kjører lokalt. I tillegg til bokmål finnes språkutkast på engelsk, svensk, dansk og tysk.

## Finn pakken

Kjør følgende i PowerShell for å sjekke om Microsoft har publisert pakken i sin katalog.

~~~powershell
winget show --id Voltverk.Voltverk --exact --source winget
~~~

Hvis søket mangler treff, bruk ZIP-filen fra GitHub. Pakk ut hele mappen og start
**Voltverk.exe**. Når pakken er tilgjengelig i katalogen, kontroller utgiver, versjon og
nedlastingsadresse før installasjon.

~~~powershell
winget install --id Voltverk.Voltverk --exact --source winget --scope user
~~~

Åpne en ny terminal og skriv **Voltverk**. Senere oppgraderinger kan kjøres med
**winget upgrade --id Voltverk.Voltverk --exact --source winget**. Lagre prosjektene
utenfor programmappen og lukk programmet før oppgradering eller avinstallasjon.

## Prøv en testet pakke før den finnes i katalogen

For IT-miljøer som tillater lokale WinGet-manifester, finnes det en egen ZIP med fire YAML-filer når Windows-testen for utgaven har bestått. Hent **Voltverk-2026.12.7-WinGet.zip** fra [utgivelsen](https://github.com/alexanderpett/Voltverk/releases/tag/v2026.12.7). Pakk ut arkivet, åpne PowerShell i mappen som inneholder **manifests**, og kjør følgende.

~~~powershell
$m = '.\manifests\v\Voltverk\Voltverk\2026.12.7'
winget validate --manifest $m
if ($LASTEXITCODE -ne 0) { throw 'WinGet avviste manifestet' }
winget install --manifest $m --scope user
~~~

WinGet laster ned Windows-pakken fra GitHub og kontrollerer SHA-256. Stopp ved en advarsel. Behold gjeldende sikkerhetsinnstillinger. Hvis lokale manifester er sperret, kan du bruke den ordinære Windows-pakken i tråd med lokale IT-regler. Katalogkommandoen og automatiske katalogoppgraderinger krever separat godkjenning hos Microsoft.

## Klargjør en utgave for katalogen

Følgende er for vedlikeholdere. Bruk Python 3.11 eller nyere og den ferdige Windows-pakken.
Fullfør eventuell kodesignering og pakking før du beregner kontrollsummen.
WinGet kontrollerer SHA-256 for hele ZIP-filen. Windows kontrollerer en eventuell
Authenticode-signatur på den kjørbare filen separat.

Eksemplet bruker den publiserte utgaven 2026.12.7 og kontrollerer en lokal kopi av ZIP-filen
mot den utgitte kontrollsummen. Bytt versjon og kontrollsum sammen for hver nye utgave.

~~~powershell
python packaging/test_winget.py
$version = '2026.12.7'
$sha256 = (Get-Content .\SHA256SUMS.txt -First 1).Split(" ")[0]
$zip = "Voltverk-$version-Windows-x64.zip"
python packaging/winget.py --version $version --sha256 $sha256 --archive $zip --output staging
~~~

Generatoren lager fire YAML-filer med versjon, installasjonsdata, bokmål og engelsk.
Den krever en versjonsbundet GitHub-adresse og kan kontrollere den mot argumentet
**--url**. Ingen filer lastes opp. Opprett en ny katalog hvis en tidligere generert
pakke avviker. En publisert utgave med endret innhold må få et nytt versjonsnummer.

WinGet pakker ut hele arkivet for gjeldende bruker. Startfilen trenger både **runtime**
og **program** i samme mappe. Innstillingen **ArchiveBinariesDependOnPath** ber WinGet
legge selve programmappen i søkestien, slik at startfilen finner den medfølgende Python-tolken.

## Kontroller installasjon og avinstallasjon

Prøv i et isolert Windows-miljø med en oppdatert WinGet-klient som støtter skjema 1.28.0.
Ved sperre mot lokale manifester kan vedlikeholdere bruke Microsofts
[Windows Sandbox-test](https://github.com/microsoft/winget-pkgs/blob/master/Tools/SandboxTest.ps1).

~~~powershell
$manifest = "staging/manifests/v/Voltverk/Voltverk/$version"
winget validate --manifest $manifest
winget install --manifest $manifest --scope user
winget list --name Voltverk --exact --source winget
~~~

Start Voltverk fra en ny terminal og åpne **Fil → Åpne beregningseksempel… → Motortavle.voltverk**.
Kontroller at tegningen vises. Lukk programmet før avinstallering. Ved installasjon med lokalt manifest oppretter WinGet en egen produktkode. Avinstaller **Voltverk** under **Innstillinger → Apper → Installerte apper** i Windows og kontroller at oppføringen er borte.

Følg [Microsofts sjekkliste](https://github.com/microsoft/winget-pkgs/blob/master/doc/FirstContribution.md).
Send kun de fire manifestene for én versjon til **microsoft/winget-pkgs** per pull request.
Microsoft kan kreve bidragsavtale og egne kontroller før publisering.
