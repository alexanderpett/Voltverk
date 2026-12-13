# Funn fra stresstesting av Voltverk

Basis for de bekreftede feilene var `5dfd097` (2.6.0-rc.7). Alle eksemplene bruker syntetiske prosjektdata. [Arbeidskø og reproduksjon](kampanje.md) · [Kontrollpunkter og test-ID-er](coverage.toml)

| ID | Reproduksjon og observert feil | Rettelse og kontroll |
|---|---|---|
| V-01 | Et prøvevern med maks 440 V AC, In 16 A og dokumentert I₂ på 23,2 A sto på 690 V. Voltverk viste spenningsavvik for vernet, samtidig som både lederkoordinering og I₂ sto innenfor på en kabel med Iz 32 A. | `157b8dc`. Overlastkontrollen bruker vernets dokumenterte driftsspenning. Uavhengig test ga uavklart ved 441 og 690 V, og innenfor ved 439 og 440 V. På 690 V stjernenett med L1–N ble korrekt polspenning 398,37 V. Se STRESS-UE-OVERLOAD. |
| V-02 | Et prosjekt med 690 V i det redigerbare feltet kunne overstyre ABBs 440 V-grense for en S202-C16 med verifisert artikkelnummer. Etter første retting kunne små bokstaver i fabrikatet eller mellomrom i artikkelnummeret fortsatt omgå kontrollen. | `157b8dc`, etterprøvd og korrigert videre i `ca68768`. Samme ABB-artikkel gir avvik ved 690 V også ved formateringsforskjeller. En strengere prosjektgrense på 380 V gjelder fortsatt. En annen artikkel beholder sitt eget grunnlag. Se STRESS-UE-OVERLOAD. |
| V-03 | En BFOU 3G2,5 med to arbeidsledere og PE fikk en bekreftet trefasefeil i et 230 V IT-testnett. Uavhengig prøve med 35 m kabel ga tidligere 286,26 A som minste trefasefeil. | `2091761`. Tre faser på den kabelen gir konflikt. Med L3–L1 og 2,3 kW ved cos φ 0,8 gir samme prøve 12,50 A last og 247,91 A minste topolte feilstrøm. Med tre arbeidsledere og separat PE består den gyldige trefaseprøven. Se STRESS-ARBEIDSLEDERE. |
| V-04 | En avgang med registrert eksisterende last kunne tilbys som ledig så lenge den manglet tegnet utgående forbindelse. I listen så åpne og lukkede reserver ellers like ut. | `5598134`. Positiv eksisterende last og ugyldig registrert last utelukker avgangen. Ledige vern viser bryterstillingen i aktivt scenario. Se DRAW-RESERVE-STATUS. |
| V-05 | Ved PDF-eksport fra lesetilgang kunne en ny revisjon komme inn mens fildialogen sto åpen. Rapporten viste ny revisjon og ny belastning, men manglet den nye kursen og kabelen i utvalget «Hele anlegget». | `5598134`. Rapportutvalg og beregninger hentes fra samme revisjon. Testen eksporterer etter en faktisk oppdatering i lesersesjonen. Se DRAW-RAPPORT-REVISJON. |
| V-06 | I en TN-S-kurs kunne god utkoblingstid og PE nedstrøms vernet gi positiv sjokkkontroll selv om PE i matekabelen foran vernet var registrert brutt. | `01fb03c`. PE-sporet følges tilbake gjennom matingen. Dokumentert brudd gir avvik på kabel og tilkoblet utstyr, og manglende dokumentasjon blir synlig. Se NORM-ADS-MATEVEI. |
| V-07 | I IT-nett kunne én oppgitt tid på 0,18 s mot 0,40 s gi positiv kontroll. Endringer i en annen spenningssatt kurs på samme sekundærnett påvirket heller ikke gyldigheten av studien. | `01fb03c`. Første jordfeil og den relevante jordingsordningen ved andre jordfeil dokumenteres hver for seg. Endringer i aktive søsterkurser krever ny bekreftelse. En endring bare på en frakoblet søsterkurs påvirker ikke den bekreftede studien. |
| V-08 | Et 30 mA jordfeilvern kunne få positiv kontroll på en transformatorside med oppgitt PEN. Et mellomliggende direkte UPS-omløp kunne skjule motstridende jordingssystemer lenger oppstrøms. | `01fb03c`. Sporet gjennom aktive omløp og dokumentert PEN kontrolleres. I en uavhengig prøve med to UPS-er ga den motstridende overgangen TN-S til TT uavklart. Ved dokumentert direkte mating og sammenhengende TN-S er positiv dokumentkontroll fortsatt mulig. |
| V-09 | En bekreftet jordfeilstudie kunne godtas for eksplisitt uforenlige fasepar eller vekselstrøm kombinert med et jordingssystem merket DC. En 6,6 kV-kurs kunne få positiv kontroll etter lavspenningsgrunnlag. | `01fb03c`. ADS-raden holder slike tilfeller åpne. En uavhengig prøve kontrollerte også at et gyldig fasepar, dokumentert likestrømsmating og en ubekreftet faseangivelse uten direkte motstrid behandles etter eget underlag. |
| V-10 | Endring i lokal nedstrøms norm- eller jordingsbasis kunne la en gammel jordfeilstudie stå som bekreftet. Endring av en bryters grunnstilling kunne omvendt ugyldiggjøre studien selv når aktivt scenario holdt samme bryter lukket. | `01fb03c`. Bekreftelsen følger det dokumenterte grunnlaget og den aktive konfigurasjonen. Eldre bekreftelser må kontrolleres og bindes på nytt i kursdata. |
| V-11 | I en likestrømskurs på 440 V kunne en ekstern tidsstudie gi positiv tidsvurdering for et vern med dokumentert grense 250 V for polkoblingen. På 250 V kunne 10 001 A godtas mot en bryteevne på 10 000 A. | `fa95c48`. Feilstrømmen beholdes. Tidsraden står uavklart utenfor dokumentert bruksområde. En uavhengig prøve bekreftet at 9 999 og 10 000 A beholdt den dokumenterte tiden, mens 10 001 og 12 000 A ble stående åpne. Se STRESS-EKSTERN-BRYTETID. |
| V-12 | En foreslått skjøtekabel på 50 m kunne få positiv kontroll mot beregnet 75 m på DC selv om returlederen i den eksisterende kursen var ukjent. | `fa95c48`. Den resistive modellverdien viser nå antakelsen om like tur- og returledere. Kontroll av foreslått lengde står uavklart når returveien eller omformerens feilstrømsforløp trenger dokumentasjon. Se STRESS-FORLENGELSE og STRESS-DC-KURSENDE. |
| V-13 | På en 400 V L–L-kurs kunne en ekstern brytetid på 0,12 s gi positiv kontroll ved 6 001 A selv om det aktuelle ABB-vernet hadde Icn 6 000 A. | `fa95c48`. Uavhengig kontroll av både kabelenden og kursens tidsrad viste at 5 999 og 6 000 A beholdt brytetiden. Ved 6 001 og 6 500 A sto tiden uavklart. Egen prøve omfattet L–N og polens spesifikke grense. Se STRESS-EKSTERN-BRYTETID. |
| V-14 | En bekreftet I²t-verdi for fase eller PE kunne gjenbrukes etter at kildehenvisningen eller mateveien endret seg, dersom ny impedans ga samme tall for feilstrømmen. | `309ae3c`. Bekreftelsen følger kildegrunnlag, aktiv matevei, vern og leder. En endring bare av kildens visningsnavn beholder gyldigheten. Eldre energiverdier og referanser beholdes og kan bekreftes på nytt i Kursdata. Se STRESS-ENERGI-MATEVEI. |
| V-15 | En oppgitt gjennomsluppet energi kunne gi positiv termisk kontroll for 3 000 A i faselederen ved dokumentert Icn 2 kA. På DC kunne tilleggsopplysninger etter angitt polspenning gjøre at spenningsgrensen falt bort. | `309ae3c`. Fase og PE kontrolleres mot hvert sitt feilstrømsområde ved aktuell polkobling. Ved ulike utfall etter Icn og Icu viser programmet begge verdiene og krever avklaring. I en uavhengig DC-prøve ble 3 199 og 3 200 A beholdt ved Icu 3,2 kA. Ved 3 201 A ble energikontrollen uavklart. Se STRESS-ENERGI-MATEVEI. |
| V-16 | På en 690/400 V-transformator sto PE-kontrollen åpen selv om TN-S var uttrykkelig angitt på sekundærsiden, med egen sløyfestudie og vern på den siden. | `309ae3c`. Modellen bruker dokumentasjonen fra sekundærsiden. I prøven med 2,5 mm² PE og k = 176 er tålegrensen 193 600 A²s. Ved 1,5 mm² er den 69 696 A²s. Bekreftet energi 100 000 A²s ga henholdsvis innenfor og avvik. Se STRESS-ENERGI-MATEVEI. |

## Tavler, kabel og vern i 2.6.0-rc.14

I utgangspunktet for denne gjennomgangen, `21628de`, ga metode E uavklart Iz i 230 V-eksemplet selv med identifisert kabel, gruppering og temperatur. Kjøringen med 600 IT-kurser kontrollerer nå også tallet for Iz mot en uavhengig multiplikasjon av tabellstrøm og korreksjonsfaktorer. [Kabelgrunnlag og sammenligning med Febdok](../docs/kabel-iz.md)

Lastbryterens kontaktblad hadde forskjellig retning i biblioteket og i tegningen. Regresjonen kontrollerer hengsel, kontaktende og bryterstilling i paletten, i skjemaet og etter rotasjon til kursstripen. GUI-testene plasserer nå vern og last fra sine respektive grupper. [Symboltester](../tests/test_diagram_symbols.py)

Artikkelkontrollen skiller mellom bryteevne, utløsetid og øvre total brytetid. De 1 185 radene er undersøkt både i et 400 V-eksempel med dokumentert tidsgrunnlag og i et 690 V-eksempel der vernet oppfyller kravet til bryteevne og total brytetid står åpen. [Rapport med artikkelvise resultater](../docs/lysbue-verndekning.md)

En ekstra kontroll av Windows-pakken under Wine ga én feil ved endring av UPS-vinduets bredde. Sporing av fem feltgrupper viste én samlet overgang til endelig størrelse, tett på testens faste grense på 350 ms. Ved 1 180 piksler beholdt gruppene sine endelige bredder på 566 og 567 piksler resten av målingen på 2,3 sekunder. Testen kontrollerer nå at vinduet når ønsket bredde og at gruppene stabiliserer seg innen en frist. [Regresjon for størrelsesendring](../tests/test_circuit_fields.py)

## Uavhengige beregninger

For den syntetiske 230 V IT-kursen sammenlignes beregnet spenningsfall, minste topolte feilstrøm, strøm i hver leder og status ved manglende underlag. Kjøringen dekker 600 kombinasjoner. Sløyfereferansen er fjernet i halvparten av dem. Metode E og total brytetid forblir uavklart når korrekt produktunderlag mangler.

En separat prøve av 387 nett-, kurs- og vernvarianter omfatter forgreninger på 690 og 230 V, ulike fasepar, kildeimpedanser, lastvinkler, lengder, verninnstillinger og driftsbilder. I den første kjøringen ble 8 982 forventninger kontrollert, deriblant 756 topolte og 324 trefasede feilstrømmer. Det syntetiske transformatornettet bruker en oppgitt sekundærekvivalent.

Likestrømsprøven omfatter 330 syntetiske tilfeller og 2 586 sammenligninger. 54 tilfeller bruker radielle kurser, 180 endrer blant annet returvei, vern og aktiv forsyning, og 96 prøver dokumentert bryteevne og polspenning. IT-serien omfatter 4 800 sammenligninger. De tre seriene dekker samlet 1 317 tilfeller og 16 368 sammenligninger.

I en separat gjennomgang i PC-programmet fulgte en agent en 230 V IT-kurs gjennom kabelvalg, mating A og B, frakobling, angre, gjør om, lagring og gjenåpning. Alle 130 delkontrollene besto. På 100 m kabel med 3 kW last sank spenningsfallet fra 25,15 til 6,13 V da tverrsnittet økte fra 2,5 til 10 mm². Etter dokumentasjon av den nye sløyfen ble minste L–L-feilstrøm 368,43 A på mating A og 200,72 A på mating B. Med begge inntak åpne viste kurset «Frakoblet» og holdt tilbake tallverdiene.

## Verndata og produsentkatalog 2026.12.1

Etter endring av en Acti9-kurve kunne den tidligere øvre brytetiden følge med. Et endret spenningsområde kunne også utvide bruken av en innebygd utløsermodell, og to profiler med samme artikkelnummer kunne bli forvekslet i lysbueeksporten. [Regresjonene](../tests/test_vern_updates.py) sammenligner kurve og modell med medfølgende data, avviser duplikater og kontrollerer installert variant. Egne DC-kanalinnstillinger for samme artikkel har separate profil-ID-er.

For elektroniske vern på 24 V tester vi også overgang til feil spenningsområde eller AC etter valg. Kontrollen følger vernet gjennom [lagring, gjenåpning og typebytte](../tests/test_electronic_devices.py). Samlet belastning på en flerkanalsmodul må fremdeles vurderes separat.

## Sammenhengende kurver og utstyrsspesifikke innstillinger

Punktvisningen gjorde de tidsstyrte trinnene vanskelige å lese. [Terskelprøvene](../tests/test_curve_steps.py) kontrollerer nå åpne grenser og oppgitte tidsområder. På CBM begrenses det fargede tidsområdet til det typiske strømbegrensningsnivået. Den stiplede fortsettelsen gir ingen avlesbar tid. Grensene for elektronisk utkobling brukes ikke som dokumentert total brytetid.

[Prøver i vinduet](../tests/test_channel_plot.py) kontrollerer at en ekstra DC-kurve ikke kan legges til og at markørene forblir lokale, og at skifte av kanalstrøm bytter hele profilen. [Innstillingstestene](../tests/test_vern_settings_ui.py) følger valg gjennom redigering, lagring, gjenåpning og angre.

Vernvelgeren viste opprinnelig 4 A etter at brukeren hadde justert CBM E8 til 0,5 A i diagrammet. Regresjonstesten kontrollerer at rad, aktivt strømfilter og valgt profil følger den nye innstillingen helt frem til «Bruk justeringer».

## Arbeidsflate, DC og rapporter i 2026.12.4

- GitHub-testene i Windows avdekket stiforskjeller fra korte mappenavn, en klikkfeil etter bytte av dokumentlenke og manglende tegneplass ved stor tekst. Testene kontrollerer samme fil med full sti, direkte lenkeklikk og kompakt valg av arbeidssted.

- Når et kabelskjema ble utvidet, fulgte ikke rulleområdet alltid med. [Veksling mellom korte og lange skjemaer](../tests/test_cable_editor_ui.py) kontrollerer at de nederste valgene kan nås.
- [Hendelsesenergi i hovedvinduet](../tests/test_arc_workspace.py) beholder utvalg og zoom i tegningen ved retur. Utklipp og sletting er sperret for den skjulte tegningen mens studien har fokus.
- Ved bytte av DC-profil kunne forrige Uinn følge med, og annen returvei kunne gi et tilsynelatende gyldig spenningsfall. [DC-prøvene](../tests/test_dc_network.py) skiller Un, Uinn og Umin og kontrollerer når beregning må avventes.
- [Rapportprøvene](../tests/test_report_basis.py) sjekker blant annet at ugyldig DC-grunnlag gir utkast også ved avgrenset nettutskrift, og at utelatte kontroller og ufullstendig grunnlag er synlige ved eksport.
- [AI-dialogene](../tests/test_copilot_setup.py) tester den lokale MCP-prosessen og gjennomgang av forslag. Copilot-konto, organisasjonstilgang og ekstern chat inngår ikke i testen.

## Rettelser i 2026.12.5

- [Vernvalg](../tests/test_protection_picker.py) vurderer hver tilgjengelige feiltype ved vernet. [Kursenden](../tests/test_endpoint_protection.py) skiller bekreftet innslag fra total brytetid ved manglende maksimalstrøm, høy temperatur og overskredet bryteevne.
- [Strøm–tid](../tests/test_coordination_ui.py) tar hensyn til bekreftet lederpar. Endret frekvens eller verninnstilling kan gjøre en tidligere tidsgrense ugyldig.
- [Lysbuestudien](../tests/test_arc_flash_example.py) beholder overskridelsen på 9,88 cal/cm² i øvingsanlegget hvis et ugyldig tilleggspunkt oppgis. Ugyldig klemmeside på vern gir uavklart resultat.
- [Kabelkontrollen](../tests/test_cable_method_e.py) henter riktig tabell ved bytte fra E til B.4 og avviser motstridende produktdata. [Kabelvinduet](../tests/test_cable_editor_ui.py) krever eksplisitt antall kurser per bro og tømmer foreldede manuelle strømverdier.
- [Importen](../tests/test_febdok_equipment.py) avviser automatisk katalogtreff ved motstridende vernklasse og IΔn. [Innsetting og utklipp](../tests/test_febdok_workflow.py) beholder kildedata ved overføring av hele importerte nett. [Delutvalg](../tests/test_editor_connections.py) gir varsel før tilstøtende kabeldata kan gå tapt.

## Forhold som fortsatt trenger underlag

Total brytetid for ABB S200M og spenningsfall og feilstrøm gjennom 690/230 V-matingen står fortsatt åpne. De fire installasjonsverifikasjonene i matrisen trenger også ytterligere anleggsdokumentasjon. [Forutsetninger og sammenligninger](../docs/febdok-referanse.md)
