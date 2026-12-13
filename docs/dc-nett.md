# DC-nett og strømforsyninger

Åpne kilden og velg **Mating → Type foranliggende nett → Likestrømskilde (DC)**. Starter tegningen med en fordeling, ligger kildevalgene under **Nettsystem** i fordelingens kursdata. Velg et forhåndsvalg som passer anlegget, eller registrer de enkelte verdiene.

![Eksempel med to parallelle strømforsyninger på 24 V IT, innstilt på 25 V](dc-nett.png)

## Systemjording og midtleder

**Fordelingssystem** beskriver hvordan kilden og utsatte ledende deler er jordet. Velg IT, TN eller TT. TN-S, TN-C og TN-C-S kan angis når utførelsen er kjent. **Systemjording ved kilden** beskriver hvilken del av DC-kretsen som har forbindelse med jord.

- I et IT-nett velger du isolert fra jord eller jordet gjennom impedans.
- I et TN- eller TT-nett angir du jordet L+, L− eller midtpunkt. Kontroller hvordan utsatte ledende deler er jordet før du velger TN eller TT.
- For et telekomanlegg med jordet pluss velger du **L+ til jord · DC ground (telekom)**. For et anlegg med −48 V på L− i forhold til jord oppgir du 48 V som positiv spenning mellom polene.

**Midtleder** beskriver lederføringen. Et jordet midtpunkt kan finnes uten at en midtleder er fremført.

| Valg | Betydning |
| --- | --- |
| Ingen fremført midtleder | Forsyningen bruker L+ og L−. Eventuell PE er en egen beskyttelsesleder. |
| M | Separat midtleder. PE har beskyttelsesfunksjonen. |
| PEM | Én leder kombinerer funksjonene til PE og M i en TN-del med jordet midtpunkt. |

Spenningsfall og DC-endefeil beregnes mellom L+ og L−. Last mellom én pol og M, strøm i midtleder og feil mot jord krever egne vurderinger. Bekreft **Utførelse av returleder** i kabelens kortslutningsdata. Ubekreftet retur gir et anslag med like ledere. Velger du annen returvei, stopper beregningen av samlet spenningsfall og endespenning på denne og etterfølgende kabler.

## Spenning ved kilden og ved lasten

| Felt | Bruk i Voltverk |
| --- | --- |
| Nominell spenning Un | Grunnlag for dimensjonerende strøm og prosentvis spenningsfall. |
| Innstilt spenning Uinn | Spenningen satt på strømforsyningen. Et tomt felt følger Un. Endespenningen er Uinn minus samlet spenningsfall. |
| Laveste kildespenning Umin | Dokumentert verdi for minste feilstrøm. Oppgis separat sammen med største indre resistans Rmax og kildehenvisning. |

En last på 120 W ved Un = 24 V gir Ib = 5 A. Med 0,20 Ω samlet ledermotstand blir spenningsfallet 1 V eller 4,17 % av Un. Med Uinn = 25 V viser kabelvinduet 24 V ved lasten. Et prosjektkrav på maksimalt 4 % spenningsfall er fortsatt overskredet.

Dette er en stasjonær beregning ved Ib. Kontroller også spenningstoleranser ved tomgang og full last. For elektroniske vern med dokumentert spenningsområde kontrollerer Voltverk både Un og Uinn. Et dokumentert DC-utløsepunkt må dekke den innstilte kildespenningen. En høyere Uinn endrer ikke dokumentert Umin automatisk.

## Flere PSU-er på samme skinne

Registrer strømforsyningene som **én kilde**. Oppgi antallet i parallell, tilgjengelig kontinuerlig strøm totalt og en referanse som dokumenterer verdien ved aktuell temperatur, lastdeling og eventuell reserve. Dersom to enheter på 10 A er dimensjonert for at én skal kunne falle ut, må du bruke dokumentert kapasitet for denne driftstilstanden. Voltverk sammenligner totalen du oppgir med beregnet Ib.

Registrer kortslutningsdata for hele den aktive forsyningen. Modellen bruker Umin delt på summen av Rmax og varm sløyfemotstand. Antall PSU-er alene gir ingen sikker opplysning om lastdeling eller feilstrøm. Ved strømbegrensning, utkobling eller pulserende gjenstart må strømforløpet gjennom vernets brytetid dokumenteres særskilt.

Endrer du Un, følger Uinn den nye verdien til du oppgir en egen innstilling. Endring av Un, Uinn eller antall PSU-er arkiverer tidligere kapasitets- og feildata. Kontroller verdiene på nytt. Ved åpning av eldre anlegg bevares eksisterende opplysninger. En tidligere angivelse av jordet pol må suppleres med polaritet og fordelingssystem.
