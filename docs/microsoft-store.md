# Voltverk i Microsoft Store

Byggeren lager en **usignert MSIX for innsending** fra den testede Windows-pakken.
[Microsoft signerer Store-pakken](https://learn.microsoft.com/en-us/windows/msix/package/signing-package-overview)
ved innsending. Distribusjon krever godkjenning. ZIP-filen på GitHub og den
frittstående oppstarteren får ingen Windows-signatur gjennom denne prosessen.

## Prøv pakkingen uten konto

Bruk Windows x64, Windows SDK med MakeAppx, Python 3.13 og Pillow. Kjør i rotmappen
til den aktuelle utgaven. Hent ZIP-filen og SHA256SUMS.txt fra samme verifiserte
[GitHub-utgivelse](https://github.com/alexanderpett/Voltverk/releases/latest).
Tilpass versjonen og kontroller opprinnelsen til filene før bruk.

~~~powershell
python -m pip install Pillow==12.1.1
python packaging/test_msix.py
$version = "2026.12.5"
$zip = "Voltverk-$version-Windows-x64.zip"
$hash = (Get-Content .\SHA256SUMS.txt -First 1).Split(" ")[0]
python packaging/build_msix.py --zip $zip --version $version --sha256 $hash --smoke-test
~~~

Prøven kontrollerer kontrollsummen, versjonen og x64-filene. MakeAppx bygger
en midlertidig pakke med testidentitet som slettes etter kontroll. Ingen konto,
installasjon eller opplasting er involvert.

## Klargjør innsending

1. [Registrer riktig kontotype og bekreft utgiverens identitet](https://learn.microsoft.com/en-us/windows/apps/publish/partner-center/open-a-developer-account).
   Reserver produktnavnet i Partner Center.
2. Kopier verdiene fra **Product identity** til miljøvariablene under.
   Bruk **Package/Identity/Name** for `STORE_NAME`, **Package/Identity/Publisher**
   for `STORE_PUBLISHER` og **Package/Properties/PublisherDisplayName** for
   `STORE_PUBLISHER_DISPLAY_NAME`. Bruk den tildelte utgiverstrengen med `CN=`.
3. Bygg med samme versjon og kontrollsum som i prøven.

~~~powershell
python packaging/build_msix.py --zip $zip --version $version --sha256 $hash `
  --name "$env:STORE_NAME" --publisher "$env:STORE_PUBLISHER" `
  --publisher-display-name "$env:STORE_PUBLISHER_DISPLAY_NAME" `
  --output "Voltverk-$version-x64.msix"
~~~

Versjonen 2026.12.5 blir 2026.12.5.0. Microsoft Store disponerer siste felt.
Send MSIX-pakken til Partner Center sammen med norsk beskrivelse, skjermbilder,
personvernerklæring og kontaktopplysninger. Begrunn `runFullTrust` med at
Voltverk er et Win32-skrivebordsprogram med medfølgende Python og lokalt filvalg.
Prøv først en lukket testgruppe. Kontroller oppstart fra Start-menyen, åpning
og lagring av egne prosjekter, PDF-eksport, Copilot-oppsett og oppgradering
før bred publisering. Omtal programmet som under utprøving.

Etter publisering kan IT-ansvarlige sjekke Store-katalogen med
`winget search Voltverk --source msstore`. Bruk tildelt produkt-ID ved
[installasjon med WinGet](https://learn.microsoft.com/en-us/windows/package-manager/winget/install).
[Den portable WinGet-pakken](winget.md) har en egen distribusjonskanal.
