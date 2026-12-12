# IEC-referanser i strøm–tid-diagrammet

Velg **IEC** som fabrikat i vernvelgeren, velg en automatsikring eller en gG-smeltesikring og åpne **Strøm–tid**. Bruk disse profilene til en første sammenligning når produktet ennå er ukjent. De 65 referansene er skilt fra produsentartiklene. Du kan velge mellom 15 merkestrømmer per karakteristikk B, C og D fra 2 til 125 A og 20 gG-størrelser fra 16 til 1 250 A.

**Skravuren viser usikkerheten mellom standardiserte prøvepunkter.** Ruter og piler viser hvilke strømmer, tidsgrenser og forsøksbetingelser som er oppgitt. Klikk på en rad under diagrammet for å se betingelsene. Ved avlesning mellom punktene forblir brytetiden uavklart.

Slå av **Antatt forløp** for å skjule de stiplede hjelpelinjene. De binder sammen eller forlenger utvalgte prøvegrenser slik at du kan følge formen på kurven. En loddrett strek ved en terskel gir ingen bestemt utløsetid. Prøvepunktene og skravuren har samme betydning med og uten hjelpelinjer.

Se også [avlesning av produsentkurver og jordfeilprøver](kurveavlesning.md) og [hvilke vern som kan stilles inn](innstillingsdekning.md).

## Hvorfor 160 A ikke er en garantert startstrøm for C16

En kald C16-automat har to ulike magnetiske prøver. Ved 80 A (5 × In) skal den holde i 0,1 s. Ved 160 A (10 × In) skal den løse ut på under 0,1 s. Allerede mellom disse punktene kan den løse ut momentant. En vurdering av motorstart krever også strømforløp, varighet, termisk tilstand og produktets egne grenser.

[Se eksemplet med C16](iec-c16.png)

På et fast AC-vern med bare type, karakteristikk og merkestrøm kan **Antatt IEC-referanse** vises som sammenligning. Det betyr at samsvar med IEC 60898-1 må bekreftes. Referansen utelates ved annen oppgitt produktstandard, DC, ugyldig innstilling eller inkompatible nettdata. Den generiske D-profilen viser standardutførelsen med øvre prøvestrøm 20 × In. Ved ukjent D-utførelse må den øvre grensen dokumenteres før hele sonen vises.

## gG 16 A

[Se eksemplet med gG 16 A](iec-gg16.png)

| Prøve | Strøm | Grense i prøveoppsettet |
| --- | ---: | --- |
| Inf | 20 A | Skal holde i én time |
| If | 25,6 A | Skal løse ut innen én time |
| G1 | 33 A | Smeltetid minst 10 s |
| G2 | 65 A | Utkobling innen 5 s |
| G3 | 85 A | Smeltetid minst 0,1 s |
| G4 | 150 A | Smeltetid høyst 0,1 s |

Smeltetiden slutter når lysbuen oppstår i sikringen. Total brytetid omfatter også tiden til denne lysbuen slukker. G4 gir dermed ingen garanti for at strømmen er brutt innen 0,1 s ved 150 A.

## Hva Voltverk kan utlede

Skravuren bygger på en antakelse om at tiden avtar eller holder seg konstant når strømmen øker under samme forsøksbetingelser. For hvert tidsintervall vises de svakeste tilgjengelige grensene på hver side. Det gir brede, trinnvise felt uten interpolasjon eller et vilkårlig prosentpåslag. For en automatsikring inngår den varme I2-prøven kun som eget punkt. Den blandes ikke med kaldprøvene. Det er uvisst hvilke tilleggsmarginer andre programmer bruker.

Feltene gir ingen garantert verstefallskurve. De kan verken bekrefte selektivitet, termisk kortslutningsbeskyttelse eller total brytetid ved en bestemt lysbuestrøm. For slike kontroller må du velge dokumentert utstyr og bekrefte relevante innstillinger, nettdata og brytetider. En verdi merket **typisk** for et elektronisk DC-vern er heller ingen dokumentert øvre tidsgrense. En pil mot høyre med **>** betyr at trinnet gjelder først over den markerte strømmen.

## Kilder

- [IEC 60898-1:2015](https://webstore.iec.ch/en/publication/21972), tabell 7 og punkt 9.10. Se også [Siemens SENTRON, Miniature Circuit Breakers – Technology, side 22](https://cache.industry.siemens.com/dl/files/304/109482304/att_866617/v1/MiniatureCircuitBreakers_primer_EN_201601250852395217.pdf#page=22) om prøvestrømmene for B, C og D.
- [Schneider Electric, CA908036E, utgave 3.2, side 2](https://tekdok.dk/flipbooks/CA908036E/CA908036E.pdf#page=2). Tabellene «Asymptotes» og «Gates» er grunnlaget for gG-referansene. Se også [IEC 60269-1:2024, innholdsoversikt, tabell 3 og 4](https://cdn.standards.iteh.ai/samples/103793/ce909189015d482aa95279655a7e2fcc/IEC-60269-1-2024.pdf).
