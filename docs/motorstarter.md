# Motorstarter og feeder

## Prøv tre skuffer

Åpne **Fil → Åpne beregningseksempel… → Motortavle.voltverk**. De tre utgående kursene har et felles matepunkt. Velg **Vedlikehold av pumpe** i scenariolisten og se kontaktoren i -F02 åpne. Gå tilbake til **Grunnstilling**. Marker UMC100.3 i -F01 og åpne **Utstyr → Motorstarter / feeder**. Velger du i stedet T1 og åpner samme kommando, foreslår Voltverk en ny avgang med kursnummer -F04.

![Redigering av UMC100.3 i øvingsanlegget](motorstarter.png)

Øvingsanlegget har syntetiske data for å prøve tegning og driftsscenarioer. Det mangler blant annet feilstrømmer, kabeldimensjoner og innstillinger for de konkrete kortslutningsvernene. Prøv **F5** for å finne hva som gjenstår før en faglig vurdering.

## Fra skuff til enlinjeskjema

1. Velg en fordeling og åpne **Utstyr → Motorstarter / feeder**. Med tomt utvalg legges avgangen på et ledig sted med fri tilkobling. Velg **Direktestarter** for motor eller **Kontaktoravgang** for annen fast last.
2. Kontroller kursnummeret som foreslås fra fordelingen, og velg kortslutningsvern og styreenhet. Skissefeltet viser rekkefølgen. Fyll inn merkestrøm fra merkeskiltet og tilført aktiv effekt i kW. For motor må tilført effekt ta hensyn til virkningsgraden. Røde ledetekster viser hvor viktige data mangler.
3. Under **Styring og vern** registrerer du innstillingene for den aktuelle skuffen. Aktiver bare de funksjonene styreenheten og måleutstyret støtter. Grensene for høy strøm, lav strøm og blokkert rotor oppgis i prosent av merkestrømmen. Et eksternt jordfeilrelé har egne felt for mA og sekunder. Angi dokument og revisjon i **Innstillingsreferanse**.
4. Velg **Sett inn skuff**. Voltverk legger inn kortslutningsvern, kontaktor og last. Forbindelsene i skuffen er interne, og den utgående kabelen kan dimensjoneres i kabelvinduet. Dobbeltklikk på hvert apparat for å velge konkret produkt, merkedata og tilstand. Dersom skuffen har flere effektkomponenter, tegner du disse med de vanlige symbolene.

## Endring og gjenbruk

Velg et av skuffens symboler og åpne samme kommando for å endre styreenhet og innstillinger. Ved bytte av styreenhet settes modellavhengige felt tilbake til den nye profilens verdier. Innenfor samme åpne vindu husker Voltverk også utkastet til den forrige profilen. **Avbryt** forkaster endringene.

Dra en ramme rundt hele avgangen og bruk **Ctrl+D** for å lage en selvstendig kopi. Kontroller kursnummer, identifikasjon, last og innstillinger før du kobler den til. Kontaktoren kan åpnes eller lukkes i driftsscenarioet.

## Hva beregningen bruker

Voltverk beregner på den tegnede effektkretsen. Styreenhetens data følger kontaktoren som innstillingsdokumentasjon. Tid for kontaktortilbakemelding, utløserklasse og forsinkelse for jordfeilrelé har egne betydninger. Kortslutningskontroll og lysbueberegning trenger dokumentert total brytetid for vernkjeden ved aktuell strøm. En eventuell separat jordfeilbryter legges inn som eget apparat.

## Produsentgrunnlag

**ABB UMC100.3** har direkte måleområde 0,24–63 A og utløserklassene 5, 10, 20, 30 og 40. Profilen bruker området ved direkte måling. Ved ekstern strømtrafo registreres omsetningen for den valgte utførelsen. [ABB Universal Motor Controller 100.3](https://new.abb.com/low-voltage/products/motor-controllers/universal-motor-controllers/umc100-3)

**Siemens SIMOCODE pro V** og **SIMOCODE M-CP** bruker et felt for den konkrete målemodulen. M-CP er utviklet med tanke på uttrekkbare MCC-skuffer. Kontroller tilleggsmodulene og utløserklassen i bestillingsunderlaget. [Siemens SIMOCODE](https://www.siemens.com/en-us/products/sirius/simocode/)

**Schneider Electric TeSys T LTMR08MBD** har direkte måleområde 0,4–8 A, styrespenning 24 V DC og Modbus. Disse opplysningene gjelder den valgte varianten. [Schneider Electric LTMR08MBD](https://www.se.com/us/en/product/LTMR08MBD/)
