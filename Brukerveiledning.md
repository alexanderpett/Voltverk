# Voltverk for Windows

**Offisiell utgave under utprøving.** Bruk en kopi av eksisterende anlegg. Kontroller importerte verdier og verifiser resultater uavhengig før prosjektering. [Faglige avgrensninger](qa/funn.md)

## Kontroller eldre prosjekter etter oppgradering

- **Kabel.** Ved metode E må du bekrefte største antall belastede kurser på én bro eller stige. Eldre fritekst vises som hjelp. Etter endret gruppering eller avstand må manuell Iz og Iz for nøytrallederen vurderes på nytt.
- **Vern.** Kontroller bryteevne for hver feiltype. Bekreft lederpar, innstillinger, frekvens, temperatur og største feilstrøm ved vernet. En vist innslagsterskel dokumenterer ikke total brytetid.
- **Lysbue.** Velg riktig side av vernet. En kjent overskridelse beholdes selv om et annet beregningstilfelle mangler grunnlag. Bekreft alle tilfellene før valg av vernebekledning.
- **Febdok.** Kontroller spesielt IΔn, vernklasse og viklingsretning mot originalen. Tidligere lagrede verdier rettes ikke automatisk. Hvis en gammel innsetting har mistet kildearkivet, importer originalen som nytt anlegg og sammenlign.
- **Flytting.** Dra symboler for å bevare tilkoblinger. Les varselet før du klipper ut deler av et nett.

## Fra blankt ark til første beregning

Pakk ut hele ZIP-filen, åpne mappen Voltverk og dobbeltklikk på Voltverk.exe. Programmet åpner et tomt enlinjeskjema. Behold program- og kjøremiljømappene sammen med programfilen hvis du flytter installasjonen.

Ved **Fil → Nytt prosjekt…** kan du starte med tom tegning eller velge mating og første fordeling. Velg foranliggende nett, generator, DC-kilde eller nett med transformator. Dobbeltklikk på matingen for å angi fordelingssystem og nettdata. En oppgitt største trefaset kortslutningsstrøm og en minste topolet kortslutningsstrøm registreres under hver sin feiltype.

1. Plasser en fordeling fra symbolbiblioteket. Gi den navn eller tag. Dobbeltklikk for å angi spenningssystem, nominell spenning, merkestrøm og eksisterende belastning. Oppgi 0 A hvis hele belastningen skal tegnes. Ved trefase er spenningen mellom fasene.
2. Plasser et vern og en last. Dra en forbindelse fra utgangen på fordelingen til inngangen på vernet, deretter fra vernet til lasten. Du kan også bruke Forbindelse og klikke på symbolene i materetningen. En intern forbindelse representerer null impedans. Bruk kabel for en fysisk kabelstrekning.
3. Dobbeltklikk på et symbol eller en kabel, eller marker objektet og trykk Enter. Velg et tilkoblet objekt i miniatyrskjemaet for å fortsette i samme vindu. OK beholder alle endringene sammen, og Avbryt forkaster utkastet. Du kan tegne videre med ufullstendige data. Rull med hjulet, zoom med Ctrl + hjul og panorer ved å holde hjulknappen inne og dra. F tilpasser tegningen.
4. Trykk F5 for å beregne. Velg en rad under Kontrollresultater for å se grunnlag, verdi, grense og vurdering. Tavlen viser strøm og ledig kapasitet når begge kan bestemmes. Kontroll → Tegning skjuler beregningsvisningen.
5. Lagre med Ctrl+S. Filen med endelsen .voltverk inneholder tegningen, prosjektdataene, driftsbildene og de valgte profildataene i lesbart JSON-format. Ctrl+O åpner den igjen.

Under **Symbolbibliotek → Vern** kan du plassere et generelt vern eller velge apparattype direkte. Dobbeltklikk på symbolet for å endre **Vernetype**. Ved bytte oppbevarer Voltverk produkt- og innstillingsdata under den opprinnelige typen. Jordfeilbryter (RCCB) gir jordfeilbeskyttelse, mens jordfeilautomat (RCBO) også har overstrømsutløsning. Beregning av utkobling krever data for det valgte apparatet. Lastbryter og lastskillebryter ligger under **Brytere og kontaktorer**. Kontakten i enlinjeskjemaet følger apparatets stilling i aktivt driftsscenario. [Vis symbolbiblioteket og eksempel på enlinjeskjema](docs/symbolbibliotek.png)

## Tegn og rediger enlinjeskjemaet

**Verktøybåndet.** Dra en knapp for å endre rekkefølgen. Høyreklikk på en kommando for å legge den i **Favoritter**. Med **Tilpass** kan du velge flere knapper eller tilbakestille fanen. Dobbeltklikk på en fane eller trykk **Ctrl+F1** for å skjule eller vise båndet. Velg driftsbilde i listen øverst eller åpne **Konfigurer…** for å endre bryterstillinger.

**Plassering.** Dra et symbol fra **Symbolbibliotek**, eller velg symbol og klikk på arket. Marker et symbol og trykk **R** for å dreie det 90°. Dra i rotasjonshåndtaket for trinn på 15°, eller hold **Shift** inne for finjustering. Rotasjon endrer geometrien. Vernets elektriske tilkoblinger følger med.

**Linjeføring.** Velg **Forbindelse** med **C**, klikk på et tilkoblingspunkt og sett eventuelle knekkpunkter på arket før du klikker på neste terminal. **Tilbake** tar bort siste knekkpunkt og **Esc** avbryter. Hold **Alt** når du starter for å bytte mellom rettvinklet og direkte linje. Dra i en valgt linje eller i knekkpunktet for å flytte det. Dobbeltklikk på knekkpunktet for å fjerne det. Under **Rediger** kan du velge **Rett linje** eller **Automatisk**. Kabellengde angis i kabelvinduet og påvirkes ikke av hvordan streken tegnes.

**Felles mating.** Koble inngangen på ett vern til inngangen på et annet. Prikken viser et felles elektrisk punkt foran begge vern. En eksisterende matekabel beholder kabeldataene. Du kan koble lasten til hver sin utgang og åpne én avgang uten å koble ut den andre. Full parallellkobling krever at også utgangene har et felles punkt. En krysning av streker alene kobler ingenting sammen. Kontroller alltid mateveiene før du gjør en vurdering i et nett med flere kilder eller parallelle grener.

**Kopiering.** Dra en ramme rundt en gruppe. Bruk **Ctrl+X** for å klippe ut eller **Ctrl+C** for å kopiere. Høyreklikk på arket og velg **Lim inn her**, eller bruk **Ctrl+V**. Kontroller tagger og kursnummer i kopien. Når du kobler til en ny avgang, fortsetter Voltverk den lokale nummerserien. Etter -F01, -F02 og -F03 foreslås -F04.

**Ved første oppstart** kan du velge språk og land uavhengig, justere forslagene og trykke **Kom i gang**. **Senere** beholder gjeldende oppsett og viser dialogen ved neste oppstart. Etterpå kan du gå til **Fil → Innstillinger**. Endret språk vises neste gang du starter Voltverk. Lengder, tverrsnitt og temperatur vises i metriske enheter.

![Velkomstvinduet med forslag for Norge](docs/bilder/forste-oppstart.png)

**Startverdier.** Under **Fil → Innstillinger** kan du velge nett, frekvens, starttegning og normgrunnlag. For Norge foreslås 230 V IT, 50 Hz og NEK 400:2026 med IEC 60364. For andre land foreslås 400 V TN-S, 50 Hz og IEC 60364. Kontroller forslagene og nasjonale særkrav. Valg av land alene dokumenterer ikke samsvar med nasjonale standarder. Endringer i startverdiene gjelder fremtidige prosjekter. Du kan også styre rullehjul, rutenett, festing og linjeføring. Røde felt eller ledetekster viser hvilke opplysninger som mangler for en vurdering. Kontroller antatte verdier mot anlegget.

**Vern.** Trinn, bue og differansestrømmerke viser henholdsvis termisk, elektromagnetisk og jordfeilutløsning der funksjonen er kjent. Utformingen bygger på funksjonstegn i NEK 144:2017. Et generelt vern kan mangle opplysninger om utløser. **Velg vern** starter med valgt apparattype. Bruk **Nullstill filtre** for å se andre typer. Velger du en annen type, følger symbolet produktvalget. Ved manglende treff kan du registrere et dokumentert produkt lokalt.

**Motoravgang.** Velg fordeling og åpne **Utstyr → Motorstarter / feeder**. Vern, kontaktor og last kan redigeres enkeltvis. Velg en del av skuffen og åpne samme kommando for å endre styreenheten. [Fremgangsmåte og produsentgrunnlag](docs/motorstarter.md)

### Ny last på en eksisterende avgang

Tegn lasten, marker den og velg **Utstyr → Ledig avgang**. Søk for eksempel etter **C16**, **C20** eller tavlens tag. Listen viser vern uten utgående forbindelse og uten registrert belastning. Kolonnen **Stilling** viser vernets stilling i aktivt driftsscenario. En ledig avgang kan stå åpen. Sjekk at tegningen stemmer med den eksisterende tavlen.

Velg avgang og angi avstanden til lasten. **Koble til og velg kabel…** åpner kabeltabellen for den nye forbindelsen. **Koble til** lar deg legge inn kabeldata senere. Trykk F5 for å se tavlebelastning, spenningsfall og hvilke feilstrømmer det valgte vernet kan koble ut ved kursenden.

### Beskyttelse mot elektrisk sjokk

Åpne kursdata på utstyret og velg **Beskyttelse mot elektrisk sjokk**. På en kabel finner du dette valget under **Avansert**. Registrer beskyttelsestiltaket for kursen. Ved automatisk utkobling viser kontrollen hvilke opplysninger som finnes om PE-kontinuitet, utjevningsforbindelse og utkobling ved jordfeil. En egen utjevningsleder og beskyttelse via kursens PE er ulike utførelser.

Har du en dokumentert jordfeilstudie, legg inn utkoblingsprinsipp, vern, brytetid og krav for kursen. **Bekreft studie for aktiv matevei** knytter studien til tegningen. Åpner du et prosjekt med tidligere bekreftede studier, kontroller underlaget og bekreft studiene på nytt én gang. Etter en endring i mating, kabel, vern eller nettgrunnlag viser F5 om studien må bekreftes på nytt.

For IT dokumenterer du berøringsspenning og varsling eller utkobling ved første jordfeil. Brytetiden og tidsgrensen gjelder andre jordfeil på en annen spenningsførende leder. Angi om studien dekker felles beskyttelsesjord, separate jordelektroder eller begge utførelser. Kontrollen bygger på dokumentene du oppgir. En minste topolet kortslutningsstrøm på et IT-nett er et eget feiltilfelle.

For dobbel eller forsterket isolasjon, elektrisk adskillelse, SELV og PELV viser dialogen egne felt for den valgte utførelsen. For en stikkontakt må også selve kursen, kontakten og bruksstedet vurderes. Et klasse II-apparat som kan plugges inn, dokumenterer bare apparatets utførelse. Rapporten viser grunnlaget for kontrollen som er utført.

## Åpne og redigere en kurs

Dobbeltklikk på en rad i objekttreet eller på et symbol eller en forbindelse i enlinjeskjemaet. Pilen ved en rad i treet folder grenen ut eller inn. Øverst i kursvinduet vises de tegnede forbindelsene rundt valgt objekt. Klikk på et symbol eller en kabel i utsnittet, eller velg fra «Objekt i kretsen». En UPS kan ha flere innkommende forbindelser. Tegn hver mating og velg de faktiske tilkoblingene i UPS-vinduet.

Fyll ut de opplysningene du har. Velg «Kortslutningsdata» i kursvinduet for matingen, «Velg vern…» på vernet og kabelvelgeren på den aktuelle kabelen. I UPS-vinduet registreres blant annet inn- og utgangsdata, statisk omløpsbryter, tåleevne og feilstrøm med tilhørende varighet. Merkedata og dokumentreferanser er tilgjengelige selv om en beregningsmodell mangler. «Beregn utkast · F5» viser kontroller før du bekrefter. Ctrl+Z i hovedvinduet angrer hele redigeringen. Foretrekker du fortløpende redigering ved siden av tegningen, aktiver Vis → Vis egenskapspanelet. Valget huskes på PC-en.

## Legg inn kursdata med felthjelp

Når et tallfelt er tomt, viser det hvor opplysningen kan hentes eller hvilke enheter som gjelder. Sett markøren i feltet og trykk F1 for å lese hjelpen. Under Vis → Vis hjelpetekst ved musepekeren kan du slå av eller på hjelpen som vises når pekeren hviler over et felt. F1 er alltid tilgjengelig.

«Arvet» viser en verdi fra beregningsgrunnlaget eller en oppstrøms mating. Felthjelpen viser hvor den kommer fra. Vil du beholde arven, lar du den lokale verdien stå åpen. «Forslag» er en verdi du kan velge. For en generator kan du for eksempel angi merkeytelse og effektfaktor og få forslag til aktiv merkeeffekt. Velg forslaget for å ta det inn i utkastet. Kortslutningsdata og tillatt utkoblingstid må fortsatt hentes fra gyldig beregnings- eller kravgrunnlag.

Har en belysningsarmatur en oppgitt inngangseffekt på 18 W, kan du skrive **18 W** i effektfeltet. Voltverk lagrer 0,018 kW. Tall uten enhet i dette feltet tolkes som kW. For en stikkontakt angir merkestrømmen hva selve stikkontakten er dimensjonert for. Lasten som tas med i beregningen har et eget felt.

## Endre lasttype

Dobbeltklikk på lasten og velg **Lasttype**. Velg Last, Stikkontakt eller Belysningsarmatur (lampe). Samme objekt beholder tag, plassering, tilkoblinger og felles lastdata. Data som bare gjelder stikkontakten, slik som skjøteledning, hentes frem igjen hvis du bytter tilbake. **Avbryt** forkaster hele utkastet. Etter **OK** angrer Ctrl+Z endringen i hovedvinduet.

## Prøv 22 kW på en eksisterende tavle

Velg Fil → Åpne tegneeksempel. Hovedtavle T1 har 250 A kapasitet og 160 A eksisterende last. Avgang Q1 er 63 A. Koble Q1 til den frakoblede lasten M1 og trykk F5. Ved 400 V balansert trefase og cos φ = 0,90 blir 22 kW elektrisk inngangseffekt til 35,28 A. Vernet har 27,72 A igjen. Tavlen får 195,28 A samlet belastning og 54,72 A reserve. Prøv 190 A som tavlekapasitet for å se en overskridelse på 5,28 A.

Før eksisterende last én gang. Dersom 160 A omfatter 12 A på en tegnet avgang, kan du registrere 12 A på avgangen og 148 A på tavlen. Motorens mekaniske akslingseffekt må omregnes til elektrisk inngangseffekt før den legges inn som last.

## Lysbuestudie og grense for hendelsesenergi

Velg **Hendelsesenergi** over tegningen. Studien bruker samme hovedvindu og velger verktøyene for hendelsesenergi på båndet. Trykk **Esc** eller velg **Enlinjeskjema** for å fortsette å tegne med samme utvalg og zoom. Du kan fremdeles åpne en kurs fra **Utstyr → Åpne kurs**.

Første gang er maksimal hendelsesenergi fylt ut med **8 cal/cm²**. Velg **Bruk** for å aktivere studien med denne grensen, eller skriv inn prosjektets egen verdi. Med en grense på 8 regnes nøyaktig 8 som innenfor. Et tomt felt gir en studie uten prosjektgrense.

**Prosjektgrense…** øverst i studien åpner innstillingen igjen. Samme knapp finnes i **Studiegrunnlag…** mens du redigerer et arbeidssted. Enlinjeskjemaet og en åpen, beregnet oversikt under **Alle driftsbilder** oppdateres når du velger **Bruk**. Fjern haken for aktivering i **Prosjektgrense…** hvis du vil slå av modulen. Lagre prosjektfilen for å beholde endringene etter at du lukker programmet.

1. Velg et tavlefelt i enlinjeskjemaet og åpne **Studiegrunnlag…**. På et nytt felt foreslår Voltverk VCB, 32 mm elektrodeavstand, 610 mm arbeidsavstand og et tavlerom med bredde, høyde og dybde på 508 mm. Tilpass forslaget til feltets innvendige mål og den aktuelle arbeidsoppgaven. **Lagre** tar verdiene i bruk. For elektroder i friluft trenger du bare avstandene. Når du velger en bryter, angir du også om arbeidet gjelder tilførsels- eller lastsiden. [Se konstruksjonsdata for et nytt tavlefelt](docs/lysbue-konstruksjonsdata.png)
2. Kontroller lokal trefaset feilstrøm og hvilket vern som bryter en feil på denne siden. Modulen beregner både nominell og redusert lysbuestrøm. Bruk vernets dokumenterte totale brytetid ved den aktuelle strømmen, eller legg inn dokumenterte tider for hvert tilfelle med referanse. Ved lysbuedeteksjon skal tiden inkludere deteksjon, styring og bryterens åpning og slukking. Ved manuelle tider må gyldigheten bekreftes for det aktuelle driftsbildet.
3. Les energien og NFEAs PPE-nivå ved tavlen. I **Valgt arbeidssted** vises arbeidsavstand, lysbuegrense ved 1,2 cal/cm², dimensjonerende tilfelle og tidsgrunnlag. En ufullstendig beregning kan allerede vise en overskridelse hvis et av de beregnede tilfellene er over prosjektgrensen.
4. Åpne **Alle driftsbilder → Kontroller alle driftsbilder** for å sammenligne grunnstilling og lagrede scenarier. Kontrollen gjelder arbeidsstedene og strømtilfellene som inngår i prosjektet. Et innkommerfelt før et vern kan ha høyere energi enn samleskinnen etter vernet.

Velg **Eksporter tidsgrunnlag for vern…** i lysbuevinduet for å kontrollere de 1 185 overstrømsvernene i katalogutvalget mot strømmer og bryteevne på det valgte arbeidsstedet. CSV-en viser beregnet normal og redusert lysbuestrøm, maksimal dokumentert total brytetid og kilden til hver anvendt tid. [Eksempel på to arbeidssteder og dekning per vernfamilie](docs/lysbue-verndekning.md)

Med automatisk tidsgrunnlag undersøkes også overgangene mellom dokumenterte verntrinn og mulige energitopper ved konstant brytetid. Bruker du manuelle tider, kan du legge inn en mellomliggende feilstrøm med egne dokumenterte tider. Et punkt over grensen vises selv om tidene ved andre strømmer fortsatt mangler.

Åpne **Fil → Åpne beregningseksempel… → Lysbuestudie-8-cal.voltverk** for å prøve dette. De to 400 V-feltene har samme feilstrømmer og arbeidsavstand på 457,2 mm. I normaldrift gir de ulike brytetidene henholdsvis 6,17 og 9,88 cal/cm². Velg driftsbildet «Felt B frakoblet» og sammenlign resultatet for dette driftsbildet med kontrollen av alle driftsbilder. [Skjermbilde](docs/lysbuevisning.png) · [Faggrunnlag med Febdok, NFEA, ETAP og IEEE](docs/lysbuegrunnlag.md)

## Flere fordelinger og driftsbilder

Dobbeltklikk på en fordeling for å se belastningsstrøm **Ib**, strømreserve og last per fase. En blå avlesning gjelder valgt driftsbilde. Ved ufullstendig fasefordeling viser «Tegnet last alene» hvor mye av lasten som er kjent. På en tilførselskabel kan du lese av korrigert **Iz**, forankoblet vern og beregnet spenning ved fordelingen. Verdier merket «Arvet» følger prosjektet eller mateveien. Angi temperatur inne i tavlen under **Data for fordelingen**, og kabelens omgivelsestemperatur i kabelvinduet. **Avansert → Fordelingsdata** samler dimensjoneringsgrunnlag, materiell og kursreferanser. **F5** oppdaterer resultatene i utkastet, og **OK** tar endringene inn i tegningen. [Skjermbilde av fordelingsvinduet](docs/fordeling.png)

Legg uavhengige forsyninger og fordelinger på samme ark. Fil → Sett inn nett fra fil legger en annen Voltverk-tegning inn i prosjektet. Prosjekttreet viser kurser, objekter og forbindelser. Velg i treet eller direkte i tegningen. Dra en ramme for flervalg. Ctrl+C, Ctrl+V og Ctrl+D kopierer, limer inn og dupliserer utvalget. Når du kopierer en forbindelse alene, følger endepunktene med. Dra et markert symbol for å flytte gruppen. Ctrl+Z angrer.

Velg Driftsscenario → Konfigurer… for å prøve normal-, nød- eller vedlikeholdsdrift. Opprett et navngitt scenario, åpne eller lukk de aktuelle apparatene og velg Bruk scenario. Grunnstilling følger apparatenes normalstillinger. Kontroller resultatene for hvert driftsbilde. Flere kilder kan tegnes på samme skinne, og parallelle forbindelser kan tegnes mellom to symboler. Velg Generator i symbolgruppen Forsyning og fordeling. På kilder som er forbundet i samme nett, tar fanen Parallelle kilder imot dokumenterte kildeekvivalenter for et synkront, balansert trefasenett på ett spenningsnivå. Kontrollresultatene viser beregnede trefasede kortslutningsstrømmer ved konkrete knutepunkter når grunnlaget dekker nettområdet. Stasjonær sirkulasjonsstrøm ved tomgang har et eget sett med inndata. Lastdeling i drift, innkoblingsforløp og jordfeil krever andre modeller. For transformator, UPS, vekselretter og frekvensomformer trenger den forenklede modellen dokumentert utgangsspenning og system, utgangsekvivalent, virkningsgrad og inngangsgrunnlag. Lasten på utgangen bidrar til belastningen på inngangen.

**UPS med separat statisk omløp.** Tegn begge mateforbindelsene frem til UPS-en. Åpne **Bypass og feildata** og velg de to direkte tilkoblede objektene under likeretterens mating og omløpsmating. Velg deretter UPS-en i **Driftsscenario** og angi **Normaldrift** eller **Via bypass**. Begge tilførsler kan være spenningssatt. Ved drift gjennom statisk omløp kan likeretteren samtidig ta ladeeffekt. Registrer dokumenterte verdier for ladeeffekt og effektfaktor, også ved bekreftet nullforbruk. Virkningsgrad og effektfaktor for omløpet gjelder det valgte driftspunktet. Vekselretterens kortslutningsgrunnlag gjelder normaldrift. Feil gjennom statisk bryter, intern spenningsreduksjon, overlast og selve omkoblingen må vurderes særskilt. En ekstern mekanisk servicebypass kan tegnes som egen strømvei med egne kabler og apparater.

**Omformingsgrenser.** Sekundærsiden til en transformator følger primærfrekvensen. Velg fordelingssystem på utgangen etter koblingsskjemaet. Det gjelder også UPS, frekvensomformer og vekselretter. Velg felles omgivelsestemperatur for kabel i prosjektets beregningsgrunnlag og overstyr den i kursdata for traseer med andre forhold.


## DC-nett og parallelle strømforsyninger

Velg **Kontroll → Nettdata** og en DC-kilde. Velg fordelingssystem, jordet pol eller midtpunkt og eventuell midtleder. **M** er en separat midtleder. **PEM** kombinerer beskyttelsesleder og midtleder. I telekomanlegg med jordet pluss velger du **L+ til jord · DC ground (telekom)**.

**Nominell spenning** brukes for laststrøm og som referanse for prosentvis spenningsfall. **Innstilt spenning** angir startspenningen for beregnet driftsspenning ved lasten. En strømforsyning med Un på 24 V, innstilling på 25 V og tap på 1 V gir 24 V ved lasten. Spenningsfallet er fortsatt 1 V eller 4,17 % av Un. Dokumenter samlet kapasitet og feilstrømsgrunnlag ved parallell drift. [DC-nett og strømforsyninger](docs/dc-nett.md)

## Foranliggende nett og regelgrunnlag

Åpne **Kontroll → Nettdata** fra et blankt ark eller med matingen valgt. På fanen **Mating** velger du nett med oppgitte verdier, generator eller DC-kilde. Velg et forhåndsvalg for nettsystem for å fylle inn spenning, jordingsprinsipp og lederføring. Verdiene kan redigeres enkeltvis. For en rottavle finnes disse opplysningene på **Nettsystem**. Fanen **Kortslutningsdata** i samme kursvindu følger den valgte strømart og lederføring. Bekreft endringene samlet med **OK**. Når mategrunnlaget endres, arkiveres tidligere beregningsgrunnlag i prosjektfilen. Angi bekreftede verdier på **Kortslutningsdata** for det nye driftsbildet.

Eksempelvis gir en dokumentert 400 V symmetrisk stjernekilde med N fremført en nominell L–N-spenning på 400/√3 ≈ 231 V. IT-nett uten N har ingen utledet L–N-verdi. Første jordfeil i IT og jordretur i TT krever en egnet feilmodell. Koblingsgruppen Dyn11 betyr høyspenningsvikling i trekant, lavspenningsvikling i stjerne med tilgjengelig nøytralpunkt og klokketall 11. Fremføring av N og jording av nøytralpunktet registreres separat.

Kontroller merkeplate og frekvens før valg av motorkobling. Ved 400 V har en motor merket Δ230/Y400 stjerne som nominell driftskobling, mens en motor merket Δ400/Y690 har trekant. En eventuell stjerne–trekantstarter krever egen vurdering. [Jordingssystemer](https://www.electrical-installation.org/enwiki/Definition_of_standardised_earthing_schemes) · [ABB, lavspenningsmotorer, avsnitt 3.8.1](https://library.e.abb.com/public/e20ddd6a89ed4815821e8163f569bf63/Standard_LV_Motors_Manual_EN_01_2009%20Rev%20D.pdf#page=9)

På **Kortslutningsdata** velger du trefase, fase–fase, fase–N eller fase–PE. Angi maksimum og minimum hver for seg. Du kan bruke Ik i A eller kA RMS og feilens cos φ, eller oppgi R og X i ohm. Trefase krever verdier per fase. En tolederfeil krever hele feilsløyfen og spenningen mellom feilpunktene. Oppgi spenningsfaktor c fra det aktuelle driftsbildet og dokument, revisjon og side. En dokumentert Ik-verdi kan registreres før du kjenner alle data for videre beregning. Flere feilgrunnlag lagres på samme mating. For en tidligere registrert tolederfeil, velg feiltypen og **Bruk denne feilsløyfen i beregningen** for å endre aktiv sløyfe.

For DC brukes kildens laveste spenning, største indre motstand og varm sløyfemotstand til å beregne en metallisk topolet feil. Modellen krever like frem- og returledere. En strømbegrenset vekselretter trenger eget strøm–tid-grunnlag. Fil → Åpne beregningseksempel gir tilgang til det syntetiske A/B-nettet.

### Velg standarder for en anleggsdel

Et nytt prosjekt har **NEK 400:2026 og IEC 60364** som prosjekteringsgrunnlag. Det samme grunnvalget brukes når du åpner en eldre fil som mangler standardvalg. Tidligere valgte standarder, utgaver og egne dokumenterte krav følger prosjektet videre.

1. Velg **Kontroll → Dimensjonsgrunnlag → Normgrunnlag**. Velg **Offshoreinstallasjon** hvis IEC 61892, IEC 60364 og IEC 60079-14 inngår i prosjektet. Med **Egendefinert** kan du velge andre kombinasjoner og angi utgaver eller delstandarder.
2. Dobbeltklikk på tavlen der et annet grunnlag skal begynne. Velg **Normgrunnlag → Boligkvarter** og **Dette objektet og nedstrøms kurser**. Tavlen og avgangene får NEK 400:2026. Den innkommende kabelen følger fortsatt grunnlaget på tilførselssiden. I **Offshore-og-boligkvarter.voltverk** kan du se forskjellen på W2 og W3.
3. Velg **Bare dette objektet** når unntaket gjelder én komponent eller kabel. **Gjenoppta arv** fjerner det lokale standardvalget. Ved motstridende standarder fra flere matinger kan du sette et eksplisitt grunnlag på fellesfordelingen. Et skifte av driftsscenario påvirker beregnede strømmer. En lokalt valgt områdegrense gjelder i alle driftsbilder.

**Prosjekteringsgrunnlag** viser hvilke standarder som er valgt for området. For hver kontroll viser Voltverk hvilket konkret krav som er prøvd. Områdeklassifisering, nasjonale særkrav og øvrige vilkår må vurderes for den aktuelle installasjonen. I **Kontrollvalg for prosjektet** velger du hvilke kontroller som skal kjøres.

En referansegrense og en begrunnet overstyrt tidsgrense vurderes hver for seg. Oppgi total brytetid for riktig vern, feiltype, strøm og driftsscenario. For eksempel kan 0,30 s oppfylle en prosjektgrense på 0,50 s samtidig som en referansegrense på 0,20 s overskrides. Tallene er illustrative.

## Kabler, vernutstyr og kurver

### Rediger en kabel

Dobbeltklikk på kabelen i enlinjeskjemaet. På **Kabel** finner du identifikasjonen øverst, opplysninger om forlegningen til venstre, temperatur og énveis lengde i midten og spenningsfall til høyre. Bruk **Valg av kabel…** for å søke etter kabeltype, ledertall og tverrsnitt. **Data…** viser opplysningene om kabelen som er valgt. **OK** beholder endringene i kursen. **Avbryt** forkaster utkastet. [Se kabelvinduet](docs/kabelmeny.png)

| Opplysning | Hvor verdien kommer fra |
|---|---|
| Installasjonsmetode og gruppering | Velg den faktiske forlegningen. Ved metode E kan du beskrive antall kurser, avstand, underlag og antall broer eller stiger. Angi flest kurser på én bro eller stige. For standardforlegning i ett lag gjelder minst 20 mm til vegg. |
| Omgivelsestemperatur og korreksjon | Bruk prosjekttemperaturen, eller angi lokal temperatur for traseen. «Annen korreksjonsfaktor» multipliseres med tabellens korreksjoner. Verdien 1 gir ingen tilleggskorreksjon. |
| Maks. ledertemperatur i drift | Hentes fra produktdata for valgt kabel. Draka BFOU 0,6/1 kV tåler 90 °C kontinuerlig ledertemperatur. Ved 35 °C luft rundt kabelen viser vinduet derfor 35 °C for omgivelsen og 90 °C som ledergrense. |
| Kabeltype, tverrsnitt og impedans | Hentes fra valgt produkt der kabelregisteret inneholder data. Frekvensen følger matingen. Der lederoppbygningen og fasetilkoblingen gir grunnlag, følger N-lederens impedans faselederens. Skjerm og PE telles separat. |
| Laststrøm og strømføringsevne | Laststrømmen Ib følger belastningen i aktivt driftsbilde. Strømføringsevnen Iz trenger grunnlag for kabelen ved valgt temperatur og forlegning. Instrument- og datakabler kan finnes i registeret uten strømverdi for kraftlast. |

For Draka BFOU 2×6/6 bruker Voltverk tabellens lederresistans ved 90 °C, 3,97 Ω/km, til resistivt spenningsfall og ledertap. Den faktiske ledertemperaturen ved en bestemt last krever en måling eller en termisk beregning som tar hensyn til forlegningen og omgivelsene. [Draka Oil & Gas, produktdata s. 56 og lederresistans s. 62](https://www.powerandcables.com/wp-content/uploads/2017/02/Prysmian-Draka-Cables-NEK-606-BFOU-RFOU.pdf#page=57)

Spenningsfall og spenning gjelder aktivt driftsbilde og den valgte kabelenden. Maksimal lengde i spenningsfallsfeltet gjelder prosjektets dokumenterte spenningsfallsgrense ved uendret last. Vernets utkobling ved kursenden har en egen kontroll.

**Avansert** samler blant annet manuelle kabelverdier, dokumentasjon for feilsløyfen og prosjektets krav til spenningsfall. Har du en dokumentert **samlet korreksjonsfaktor**, angi faktor og referanse her. Den samlede faktoren erstatter de automatiske faktorene og eventuell tilleggskorreksjon. Hvis dokumentasjonen bare angir en ekstra reduksjon, bruker du **Annen korreksjonsfaktor** på hovedsiden.

Kabelregisteret inneholder blant annet Draka BFOU/RFOU, ToughCat og utvalgte Nexans PN/RK/RK 90/RKK. I kabelvelgeren viser **Kabeldata og impedans** hvilke temperaturer og frekvenser som gjelder for R og X. Egen kabelrad kan også angi N-lederens tverrsnitt og impedans.

For Draka BFOU og RFOU flerleder kraftkabel 0,6/1 kV beregner Voltverk Iz etter metode E fra tabellstrøm, antall belastede ledere, omgivelsestemperatur og forlegning. Eksempelvis gir 3×95/50 mm² med tre belastede faseledere ved 30 °C, åtte kabler på én stige og annen faktor 0,70 en Iz på **162,71 A**. **Data…** viser beregningsgrunnlaget. [Tabeller og gyldighetsområde for Iz](docs/kabel-iz.md) · [Sammenligning med Febdok](docs/febdok-referanse.md)

For en høytemperaturkabel kan du registrere produsentens strømverdi ved aktuell omgivelsestemperatur, tillatt ledertemperatur, installasjonsvilkår og referanse i en bedriftsrad. Når omgivelsestemperaturen når kabelens tillatte kontinuerlige ledertemperatur, er den termiske marginen brukt opp. Kontroller feilsløyfe og vernets brytetid på nytt ved kabelbytte.

Utstyr → Kabler lar deg opprette bedriftens kabelrader og importere/eksportere dem i semikolonseparert CSV. Eksport gir kolonneoverskriftene. Bibliotek → Produktbibliotek viser standardprofiler og egne profiler. Marker et apparat og velg Bibliotek → Velg vern eller utstyr for å knytte produktdata til tegningen. Utvalget omfatter blant annet ABB S200 og Schneider Acti9 samt eksempler på UPS, transformator, kontaktor, frekvensomformer og lastbryter. Sjekk modell, poltall, spenning og kildereferanse for hvert faktisk apparat.

### Oppdatere og velge vern

Åpne **Utstyr → Verndata**. Velg **Hent fra GitHub** eller **Åpne ZIP…**. Kontroller nye, endrede og utgående profiler før du trykker **Installer oppdatering**. Du kan gå tilbake med **Gjenopprett medfølgende…**. Eksisterende anlegg beholder verndataene sine til du velger en profil på nytt. Se [vernfiler og oppdateringer](docs/vernbibliotek.md).

Velg fabrikat **IEC** for [generiske prøvegrenser for B, C, D og gG](docs/iec-referanser.md). For [elektroniske 24 V-vern](docs/elektroniske-vern.md) velger du kanalstrøm. Kontroller samlet belastning på modulen separat.

Vernkurven viser tidsbånd, prøvepunkter og terskler. Stiplede hjelpelinjer under **Antatt forløp** binder sammen sammenlignbare punkter og forlenger enkelte kurver. Fjern haken for å skjule dem. For de medfølgende ABB-profilene er det termiske båndet avlest fra en kaldstartkurve. For enkelte profiler finnes bare magnetisk utløseområde. Total brytetid, selektivitet og kaskadebeskyttelse krever dokumentasjon for den aktuelle verninnstillingen og vernparet.

## Resultater og tiltak

Beregnet viser en størrelse uten en egen godkjenningsgrense. Oppgitte kildestrømmer identifiseres som oppgitt i grunnlaget i PDF-rapporten. Innenfor og Avvik gjelder det navngitte kriteriet. Mangler grunnlag viser hvilke opplysninger som trengs. Utelatt kan følge av kontrollvalg eller driftsbilde.

Kabelkontrollene omfatter IB ≤ In ≤ Iz, dokumentert konvensjonell utløsestrøm I₂, adiabatisk holdfasthet med I²t og spenningsfall langs mateveien. For stikkontakter kan programmet beregne lengdegrense for skjøtekabel ut fra tilgjengelig spenningsfall, minste feilstrøm eller begge kriteriene. Ved kombinasjon gjelder den laveste beregnede grensen. Feilstrømkontrollen krever dokumentert aktiv sløyfe og utløsebetingelse. Oppgi antall ledere for å vise hele dimensjonen på tegningen. Ved Ex e/eb-motor sammenlignes sertifisert tE med dokumentert brytetid ved samme IA/IN og aktivt motorvern. Jordfunksjonene PE, IS, IE og FE har egne dokumentreferanser. Varmebelastning av PE kan kontrolleres med oppgitte data.

Marker en resultatrad og velg Kontroll → Vurder tiltak. Prøv en tilgjengelig kabel eller et vern, sammenlign konsekvensene og velg Bekreft endring hvis løsningen skal inn i prosjektet. Etter en endring må alle berørte resultater og driftsscenarioer vurderes.

## Import fra Febdok

Velg **Fil → Importer Febdok som nytt anlegg…** for å åpne en FDWB-eksport som et eget prosjekt. Velg **Fil → Importer Febdok til dette anlegget…** for å legge nettet til i prosjektet som er åpent. Ved innsetting kan du beholde nettet som en egen del eller velge fordelingen som skal mate den importerte starttavlen. **Rediger → Angre** tar tilbake hele innsettingen.

Importvinduet viser hvor kabler og vern er brukt, hvilke produktdata som følger med eksporten og hvilke produkter du kan velge fra biblioteket. Se gjennom uavklarte treff før du bekrefter. En kabel uten oppgitt lengde trenger også en lengde i kabelvinduet selv om du har valgt kabeltype. Lagre resultatet som en `.voltverk`-fil. Bruk **Hjelp → Importmerknader** for å gå tilbake til importgrunnlaget og **Ctrl+F** for å finne en kurs eller tavle i tegningen.

## Rapport og utveksling

Fil → Rapport og utskrift (Ctrl+P) lager en lokal PDF direkte. Velg hele anlegget, en anleggsdel med aktive nedstrøms kurser, markerte objekter eller en ramme i tegningen. Ved rammevalg avbryter Esc og går tilbake til forrige omfang. Velg ønskede rapportdeler. Tabellen for foranliggende nett viser feiltype, minimum eller maksimum, dokumentert verdi og kilde. Kursfortegnelsen kobler hver kabel til fra- og til-objektet og viser lengde, dimensjonerende strøm, strømføringsevne og spenningsfall både på kabelen og fra matingen i volt og prosent. En tankestrek angir manglende verdi. Verifikasjon, enlinjeskjema og registrerte inndata kan velges hver for seg. Beregningen bruker hele det aktive nettet selv om rapporten viser et utsnitt. Grensesnitt mot utelatte komponenter vises med navn og type. Forhåndsvis / skriv ut åpner PDF-en i standardleseren.

Rapport → Tegning (SVG) gir en vektortegning. Rapport → Resultater (CSV) eksporterer beregningene. Fil → Importer kursliste fra Excel eller CSV knytter kolonner fra .xlsx, CSV og TSV til tavle, vern, last og elektriske opplysninger. Velg regneark i en Excel-fil. Kjente kolonnenavn foreslås automatisk. Rapport → Excel lager ark for komponenter, forbindelser og kontroller med navngitte endepunkter, kontrollgrunnlag og beregningsresultater. Kontroller enheter og forhåndsvisning. Voltverk-prosjekter med formatversjon 1 kan åpnes direkte. Bruk Hjelp → Importmerknader for detaljer om konverteringen.

## Manglende grunnlag i rapporter

Se gjennom rapportstatus og listen over mangler før du bruker resultatene. En ufullstendig beregning kan brukes som arbeidsutkast. Rett opp opplysningene for hvert berørt objekt og kjør beregningen på nytt. [Rapportstatus og kontroll av grunnlaget](docs/rapportgrunnlag.md)

## Lokal agenttilkobling (MCP)

Velg **AI → Koble til Copilot**. Lagre prosjektet og velg ønsket klient og arbeidsmappe. Velg **Test lokalt** og deretter **Lagre oppsett**. Åpne mappen i VS Code eller GitHub Copilot CLI, eller løsningen i Visual Studio. Oppsettet gjelder GitHub Copilot. Den ordinære Microsoft Copilot-appen i Windows har ikke dokumentert støtte for oppsettet. Oppsettet inneholder lokale stier og bør holdes utenfor Git. Verktøysvar kan sendes til KI-tjenesten. Serveren leser lagret prosjekt ved oppstart. Start tilkoblingen på nytt etter at du har lagret en ny revisjon. [Veiledning for GitHub Copilot](docs/copilot.md)

Klienten kan lese modellen, liste navngitte revisjoner med bruker og tidspunkt, sammenligne en revisjon med arbeidsmodellen, hente feltbeskrivelser, søke i de medleverte katalogene, beregne alternativer og skrive et forslag til den angitte .voltforslag-filen. Prosjekt og forslag er separate filer. Velg AI → Gjennomgå forslag og les forskjellene fra den åpne tegningen. Avvis lukker forslaget. Bruk i tegningen oppdaterer arbeidskopien og beregner den på nytt. Forslag må samsvare med den åpne prosjektrevisjonen. Lagre prosjektet etter aksept. Ved nytt forslag brukes en ny forslagsfil eller en ledig filsti.

## Faggrunnlag og dekning

Hjelp → Faggrunnlag inneholder kildehenvisninger, sammenligning med FEBDOKs brukerhåndbok. For offshoreprosjekter må regelgrunnlaget passe til innretning, driftsmodus og beskyttelsesformål. Modellen dekker utvalgte stasjonære beregninger og kontroller med dokumenterte inndata. Full normverifikasjon, dynamisk UPS-/generatoranalyse, detaljerte vernparstudier og full Ex-vurdering krever ytterligere metoder og dokumentasjon.

## Velg vern i en kurs

Dobbeltklikk på vernet i enlinjeskjemaet og åpne **Velg vern…**. Bruk søk eller filtrer på bryterklasse, fabrikat, utløser, karakteristikk, poltall og merkestrøm. Dimensjoneringsgrunnlaget øverst følger den valgte kursen i aktivt driftsscenario. Hver kandidat viser belastning, startforløp, utkobling og bryteevne. Velg en rad for å se grunnlaget for en vurdering som er uavklart.

**Sammenlign og juster…** åpner strøm–tid-diagrammet mens du prøver en kandidat. For et montert vern kan du åpne samme visning direkte fra **Kontroll → Selektivitet**. Vernene følger den aktive mateveien på samme spenningsnivå. En åpen bryter, en omformingsgrense eller flere mulige mateveier avgrenser sammenligningen.

Velg vernet du vil justere. I et støttet MicroLogic 5.0-vern kan du endre langtidsinnstillingene Ir og tr, korttidsinnstillingene Isd og tsd, I²t og momentanutløseren Ii. Listene viser trinnene for den monterte utløseren. Diagram og tabell følger endringene umiddelbart. Oppgi faktiske innstillinger fra anlegget eller velg eksplisitt å prøve forslagene. **Bruk innstillinger** tar med endringene fra alle justerte vern. **Avbryt** forkaster utkastet. Hvis du åpnet visningen fra kursdata, fullfører du også kursdialogen med **OK**.

Velg **Avlesningsstrøm** eller klikk i diagrammet. I fanen **Selektivitet** er Δt tidligste oppstrøms tid minus seneste nedstrøms tid ved samme strøm. Positive verdier viser hvor mye tid som skiller båndene ved avlesningen. Null betyr berøring. Ved negativ verdi viser tabellen om båndene overlapper eller om oppstrømsvernet har raskest bånd. Åpne **Grunnlag for vernpar…** for å se hvilke tidsgrenser, kilder og innstillinger som ligger bak. Kurveavsnitt kan mangle når produsenten bare har dokumentert en terskel, én grense eller enkelte strømområder. Fanen **Kurvegrunnlag og last** viser slike vilkår.

Kolonnen **Produsenttabell** gjelder nabovern med dokumentert parkombinasjon. Lokal Ik maks ved det nedstrøms vernet sammenholdes med produsentens grense for aktuell spenning, frekvens og verninnstilling. Et eksempel er Eaton NZMB1-A63 foran FAZ-C16/3 ved 400 V AC. Ir må være 63 A og momentaninnstillingen 630 A. Den registrerte grensen er 1,5 kA. Ved nøyaktig tabellgrense står resultatet uavklart fordi kilden angir strøm under grensen. For strøm over grensen kreves annet dokumentert grunnlag for å bekrefte selektiviteten.

**Ctrl+P → Vernkoordinering og selektivitetsgrenser** tar med nabopar som ligger i rapportutvalget. Velg en felles avlesningsstrøm, eller la hvert par bruke lokal Ik maks. Rapporten viser tider, differanse, innstillinger og kildegrunnlag. Det lokale MCP-verktøyet `protection_pair_readout` leser de samme størrelsene.

### Automatsikringer og effektbrytere i diagrammet

Bruk **Bare valgt** for å lese ett vern, eller **Hele vernkjeden** for å sammenligne vern i serie. Tegnforklaringen viser produkt, belastningsstrøm, strømføringsevne og tilgjengelige kortslutningsstrømmer. Diagonalene for faseleder og PE følger t = (kS/I)² fra 0,1 til 5 s. Strømmen er strømmen i den enkelte lederen. Linjene krever registrert materiale-/temperaturfaktor k, tverrsnitt S og dokumentreferanse på kabelen. PE krever også at kabelens PE-funksjon er angitt. Ved svært korte brytetider trengs vernets gjennomslupne I²t for kontroll av lederens tåleevne.

### Les av ett elektronisk vern på 24 V

1. Åpne [Elektroniske-vern-24V.voltverk](examples/Elektroniske-vern-24V.voltverk) fra **Fil → Åpne beregningseksempel…**. Marker Q1 og åpne **Strøm–tid**. Q1 er en ABB EPD24-E4 på 4 A. Q2 i tegningen er en separat avgang med Phoenix Contact CBM E8.
2. Skriv for eksempel 4 A i **Innkoblingsstrøm** og 10,5 A i **Ik i kabelenden**. Eksempelverdiene er midlertidige markører som bare vises i diagrammet.
3. Med **× In** er valgt kanalstrøm referansen. Slå av **× In** for å vise ampere. Velg Q2 i tegningen for å åpne den andre avgangen separat.
4. Velg **Utgangskanal** og **Kanalstrøm In**. Se trinnene flytte seg. **Bruk innstillinger** lagrer valgene i prosjektutkastet. **Avbryt** forkaster forsøket. Lagre anlegget på vanlig måte for å beholde endringene.
5. Kontroller montasje, betingelser og tider under **Grunnlag**. Hvert symbol representerer én kanal. Felles signaler, total last og temperatur for modulen må kontrolleres samlet.

[ABB EPD24](docs/abb-epd24-innstillinger.md) · [Phoenix Contact CBM og CBMC](docs/phoenix-innstillinger.md) · [Innstillinger for AC-vern](docs/innstillingsdekning.md)

### Prøvegrenser og innstillinger for AC-vern

For jordfeilautomater med dokumenterte differansestrømprøver viser **Jordfeil · IΔ** et eget diagram i mA. Avlesning av en tidsgrense for jordfeil gjelder bare de angitte prøvevilkårene.

For automatsikringer med identifisert IEC/EN 60898-1-grunnlag viser fanen **Prøvestrømmer I1–I5** de anvendelige typeprøvene. I₁ og I₂ er konvensjonell ikke-utløsestrøm og konvensjonell utløsestrøm. I₃ har et tidsintervall. I₄ og I₅ gjelder det magnetiske utløseområdet. For C16 er strømverdiene 18,08 A, 23,20 A, 40,80 A, 80 A og 160 A. Les tilstand og tidsvilkår på den enkelte raden. Den tilhørende produsentkurven viser hvordan et konkret produkt oppfører seg over et strømområde.

For **ABB Tmax XT1N TMD** bruker ABB I1 om den termiske innstillingen og I3 om magnetutløseren. Disse betegnelsene tilhører effektbryterens utløser. Ved det midtre og nedre merket viser diagrammet det kalde termiske båndet skalert etter I1. Skaleringen brukes bare til tegning. Ved tidskontroll med den medleverte kurven kreves bekreftet Ir = In og produsentens angitte kaldtilstand. [ABBs karakteristikker, s. 1/24](https://library.e.abb.com/public/3690268915324a179858bc85b3a3e9af/Tmax%20XT_IEC_TECHNICAL%20CHARACTERISTICS_2020_1SDC210099D0205.pdf#page=28)

For **ComPacT NSX630N med MicroLogic 2.3** gjelder de to fysiske innstillingene Ir og Isd. Ii er fast ved 6 930 A og langtidsforsinkelsen er fast ved 16 s for 6 × Ir. Langtidskurven i diagrammet er avlest fra produsentens figur for 630 A. Terskelsonene er markert. Et tidsbånd eller en dokumentert øvre tidsgrense har egen tegning og kilde. Dette gjør det mulig å se forløpet og samtidig lese hvilke tider som har grunnlag for tallfestet sammenligning. [Schneider Electric, figur på s. 243](https://productinfo.se.com/compactnsxuserguide/doca0187-compact-nsx-user-guide/English/DOCA0187EN-04.pdf#page=243)

## Les kabelvernet i strøm–tid-vinduet

I **Automatsikring-C16.voltverk** er motorens belastningsstrøm 10,58 A, vernets merkestrøm 16 A og kabelens korrigerte strømføringsevne 24 A. Iz er strømmen kabelen kan føre kontinuerlig ved den oppgitte forlegningen og temperaturen. Den termiske delen av C16-kurven angir hvor lang tid et vedvarende overstrømsnivå kan ta før utløsning. Kurven kan derfor krysse ved Iz.

Øvingen bruker IEC 60364-4-43:2023, punkt 431.4.2. Første vilkår er IB ≤ In ≤ Iz, med Ir for et justerbart vern der det er relevant. Andre vilkår er I₂ ≤ 1,45 × Iz. Her er I₂ = 23,2 A og grensen 34,8 A. Hvis du endrer Iz til 12 A i en kopi av øvingen, overskrider In kabelens strømføringsevne, og I₂ overskrider grensen på 17,4 A. [Se avvikene ved Iz = 12 A](docs/kabelvern-C16-avvik.png) · [IEC 60364-4-43:2023](https://webstore.iec.ch/en/publication/28432)

Grunnvalget gir den generelle IEC-kontrollen automatisk. For et avvikende, dokumentert I₂-krav kan du angi faktor og kravreferanse i prosjektets beregningsgrunnlag eller på kabelen under **Avansert → Kabelkontroll → Overbelastningsbeskyttelse**. Utgave og virkeområde for et strengere særkrav må passe til anleggsdelen.

Ved kortslutning sammenlignes vernets dokumenterte største gjennomslupne energi I²t med lederens termiske tåleevne k²S². I øvingen er grensene 327 184 A²s for faselederen og 193 600 A²s for PE. Øvingen oppgir ingen maksimal gjennomsluppet energi for de aktuelle feilene. Disse vurderingene står derfor åpne selv om kravene til overbelastningsbeskyttelse er oppfylt. [Dimensjonering ved kortslutning](https://www.electrical-installation.org/enwiki/Verification_of_the_withstand_capabilities_of_cables_under_short-circuit_conditions)

I **Avansert** på kabelen oppgir du material- og temperaturgrunnlag for hver leder og egen referanse for vernets øvre totale I²t. **Bekreft I²t-grunnlag** viser installert vern, innstillinger, driftsbilde og aktuelle feilstrømsområder. Bekreft bare når dokumentasjonen dekker hele intervallene ved den angitte spenningen og polkoblingen, med total brytetid opptil 5 s innenfor temperaturgrensene. Ved endring av aktiv matevei eller feilstrømskilde må du kontrollere energiunderlaget på nytt, også når feilstrømmen fortsatt har samme tallverdi. Eldre prosjekter beholder energiverdier og referanser. Åpne **Bekreft I²t-grunnlag** og bekreft dem for den aktuelle mateveien før verifikasjon. I Siemens-eksemplet gir produsentens energidiagram et grafisk sammenligningsgrunnlag. [Siemens 5SL6, figur for C-karakteristikk på s. 84](https://cache.industry.siemens.com/dl/files/792/45302792/att_1130773/v1/MAN_L1V30914799-01_en_en-US.pdf#page=86)

For en stasjonær DC-feil mellom pluss og minus beregner Voltverk minste strøm ved kursenden fra kilde og dokumentert returleder. Oppgi også prospektiv maksimalstrøm ved kabelstart, referanse til DC-studien og energigrunnlag for vernets DC-polkobling, polaritet og tidskonstant L/R. DC-jordfeil og tidsvarierende feilbidrag fra omformere krever separat vurdering.

## Vurder en kabel eller et vern før du velger

Åpne **Kabel**, legg inn lengden og trykk **Valg av kabel…**. Kolonnene **Kabelreferanse** og **Overlastvern** sammenholder kandidaten med kursen. Åpne **Vurdering i kursen** for verdiene bak indikasjonen og resultatene av beregningen med denne kabelen. **Vis minste kandidat** markerer det første sammenlignbare tverrsnittet med tilstrekkelig kabelreferanse under forutsetningen om ideell kilde. **Bruk valgt kabel** legger valget i kursutkastet. Kontroller deretter strømføringsevne, spenningsfall, kortslutningsholdfasthet og utkoblingstid med data for hele kursen.

I **Velg vern** kan du kombinere filtrene for fabrikat, poltall og karakteristikk med kandidatens egnethet. Ved valg av topolet ABB S200, velg **ABB**, **Automatsikring** og **2 poler** og les S202-betegnelsen og artikkelnummeret i kandidatens produktdata. Kontroller strømmen ved kursenden for minste utløsestrøm og ved vernets tilkobling for bryteevne. Motorstart og verninnstillinger har egne vurderinger. En manglende kilde eller uavklart faseføring vises i vurderingen mens du fortsatt kan tegne og velge utstyr.

## Kontroller kortslutning ved kursenden

Trykk **F5**, og åpne **Kursender…** ved kontrollresultatene. Følg kabelraden fram til endepunktet. Les feiltype, beskyttende vern, minste kortslutningsstrøm og dokumentert tidsgrense. Hver relevant feiltype har en egen rad. Et resultat for en trefasefeil dekker bare den raden. Krav ved jordfeil ligger under egne kontroller.

For en enfaseavgrening fra en trefasetavle, åpne **Avansert → Kortslutning ved kursende** på kabelen og velg den faktiske fasetilkoblingen. I oppstrømsnettets **Kortslutningsdata** angir du kildestudien for samme lederpar. Ved L–N trenger beregningen også impedansen i nøytrallederen hele veien tilbake til kilden. Ved L–L brukes feilsløyfen gjennom to faseledere. Kontroller spenningsgrunnlag, spenningsfaktor og varm sløyfeimpedans før du leser Ik min. Et enpolet vern alene identifiserer ikke lederparet.

**Kabelreferanse** angir hva den valgte kabelmotstanden gir under de viste forutsetningene når kilden er ideell og forankoblet impedans og reaktans er utelatt. Bruk verdien til å oppdage for eksempel en lang kurs som kan ligge under vernets magnetiske utløseområde. Den fullstendige feilsløyfen kan fremdeles mangle i modellen.

Oppgi tillatt brytetid med dokument, utgave og punkt for den aktuelle kortslutningen. Sammenlign den med øvre dokumenterte **totale brytetid** for vernet ved kursendens feilstrøm. Et verns prøvepunkt kan dokumentere utløsning uten å dokumentere tiden fram til strømmen er brutt. Kontroller også bryteevne ved største feilstrøm og kabelens kortslutningsholdfasthet i de tilhørende kontrollene. «Mangler grunnlag» krever oppfølging før kursen kan ferdigverifiseres.

## Finn en kurs og kontroller fase og vern

**Ctrl+F** åpner søk etter tag, kursnummer, navn eller fordeling. Velg et treff for å sentrere tegningen. I en stor modell kan du også velge en kontrollrad for å finne objektet det gjelder.

Angi L1–N, L2–N eller L3–N når en enfasekurs forsynes fra en trefasetavle med fremført nøytral. Kontroller nominell referansespenning og nøytrallederens impedans. Ved justerbare vern registreres merkestrøm In og faktisk innstilt strøm Ir for langtidsutløseren separat. I strøm–tid-diagrammet vises laststrømmen ved siden av vernets dokumenterte kurve. Et magnetisk terskelområde angir strøm, og en dokumentert starttid gir et eget punkt for motoren.

Forskjellige varslingsgrenser kan gjelde fram til siste fordeling og videre til lasten. På en tilførselskabel kan du angi lokalt spenningsfallskrav og velge **Grensen gjelder bare denne forbindelsen**. Kontroller at etterfølgende kurser fortsatt bruker prosjektgrensen.

## Revisjoner og felles prosjektmappe

Velg **Rapport → Ny revisjon** og bekreft forslaget, eller oppgi prosjektets egen revisjonsbetegnelse. Voltverk lagrer tegningen og et øyeblikksbilde i samme .voltverk-fil. Fortsett å redigere og lagre som vanlig. I **Fil → Revisjoner og endringslogg** kan du sammenligne to revisjoner eller en revisjon med arbeidstegningen. Fanen **Hvem gjorde hva** viser lagrede endringer med tidspunkt, brukernavnet fra operativsystemet, berørte objekter og verdier før og etter lagring. Historikken følger med ved **Lagre som**. Den er en prosjektlogg som kan leses og redigeres med vanlige filverktøy.

En bedrift kan bruke **Fil → Felles prosjektmappe** med en SMB-mappe på en filserver som støtter fillåsing og atomisk erstatning av filer. Gi redaktører rettigheter til å opprette, endre og erstatte filer i mappen. Alle må åpne prosjektet fra den samme fysiske mappen. Lokalt synkroniserte SharePoint-, OneDrive- og Dropbox-kopier har hver sin lås på hver PC og egner seg til utveksling av lukkede kopier.

**Åpne og reserver** gir første bruker skriverett. Andre kan åpne prosjektet for lesing, navigere i tegningen og lage rapporter. Lesernes tegning oppdateres etter hver lagring. Et kursvindu viser dataene som gjaldt da vinduet åpnet. **Fil → Frigi reservasjon** lar en kollega overta og lar deg følge videre endringer. Kollegaen velger **Fil → Reserver for redigering** for å laste den nyeste utgaven. Vanlig åpning av en prosjektfil bruker samme reservasjon. Operativsystemet frigir låsen når prosessen avsluttes. Den lille .vlock-filen ved siden av prosjektet kan ligge på plass også etter lukking.

Bruk samme Voltverk-versjon for samarbeid. Endrer et eksternt verktøy prosjektfilen mens du redigerer, stopper Voltverk lagringen og lar deg bevare arbeidet under et annet filnavn. Revisjoner ligger i prosjektfilen og følger den ordinære sikkerhetskopieringen av prosjektmappen.
