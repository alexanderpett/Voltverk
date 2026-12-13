# Prøv Voltverk med øvingsanlegg

Velg **Fil → Åpne beregningseksempel…** og åpne filen du vil prøve. Eksemplene har syntetiske data. Bruk **Lagre som…** for å beholde dine egne endringer.

## 1. Koble ut én av tre avganger

Åpne [Motortavle.voltverk](../examples/Motortavle.voltverk). Velg **Vedlikehold av pumpe** i listen over driftsscenarioer. Kontaktoren på -F02 åpner. Se hvilke laster som fortsatt har mating. Velg **Grunnstilling** for å gå tilbake.

Marker T1 og velg **Utstyr → Motorstarter / feeder**. Kontroller at du får foreslått -F04. [Slik setter du inn en skuff](motorstarter.md)

For å øve på tegning kan du også dra et vern fra **Symbolbibliotek**, rotere det med håndtaket og koble sammen to innganger. Legg inn et knekkpunkt ved å klikke på arket mellom terminalene. Kontroller at kabelens oppgitte lengde er uendret når du flytter grenen. [Navigasjon, tegning og hurtigtaster](../Brukerveiledning.md#tegn-og-rediger-enlinjeskjemaet)

## 2. Les prøvepunktene for en C16

Åpne [Automatsikring-C16.voltverk](../examples/Automatsikring-C16.voltverk). Marker Q1, velg **Kontroll → Selektivitet** og åpne **Prøvestrømmer I1–I5**.

- Finn I₄ på 80 A og I₅ på 160 A. Ved referansevilkårene for prøven skal vernet holde i 0,1 s ved I₄ og løse ut på under 0,1 s ved I₅. Strømmene avgrenser terskelområdet. En startstrøm på for eksempel 120 A må vurderes mot det aktuelle vernets kurve, strømforløpet og starttilstanden.
- Finn I₂ på 23,2 A og sammenlign med 1,45 × Iz for W1, som er 34,8 A. I₂ prøves med varmt vern etter I₁. Les begge overbelastningsvilkårene nederst i vinduet.
- Åpne vernvelgeren og filtrer på **Kurvegrunnlag**. Finn igjen hvilke data som gjelder valgt vern og under hvilke vilkår. For en lysbuestudie trengs total brytetid ved den aktuelle lysbuestrømmen.

Bruk **Nullstill filtre** i vernvelgeren. Velg **C16 · IEC-referanse** på samme avgang og gjenta avlesningen ved 120 A. Du ser nå hvilke grenser du kan lese av uten en produktkurve. Bytt til **gG 16 A · IEC-referanse** og sammenlign prøvegrensene ved 0,1 s. Velg **Avbryt** hvis du vil beholde produktet i øvingsanlegget.

[Produktkurven](automatsikring-C16.png) · [IEC C16](iec-c16.png) · [IEC gG 16 A](iec-gg16.png) · [Kilder og metode](kurveavlesning.md)

## 3. Les korttidstrinnet på en effektbryter

Åpne [NSX630N.voltverk](../examples/NSX630N.voltverk), velg Q3 og åpne **Kontroll → Selektivitet → Bare valgt**. Bryteren er en Schneider ComPacT NSX630N med MicroLogic 2.3.

Sett avlesningsstrømmen til **5 000 A** med Ir på 630 A og Isd på 3 150 A. Korttidstrinnet viser 20 ms ikke-utløsningstid og 80 ms maksimal brytetid. Flytt avlesningen til 3 150 A og se hva som skjer når du kommer inn i terskelområdet.

[Se effektbryteren i diagrammet](nsx630n.png)

## 4. Sammenlign tre vern i serie

Åpne [Selektivitet.voltverk](../examples/Selektivitet.voltverk), velg Q3 og åpne **Kontroll → Selektivitet**.

1. Les av ved **10 000 A**. Q2 har tidligste oppstrøms tid 0,14 s og Q3 har seneste nedstrøms tid 0,08 s. Forskjellen er 0,06 s.
2. Velg Q2 under **Juster vern**. Endre korttidsforsinkelsen tsd fra 0,2 s til 0 s. Nå går tidsmarginen fra +0,06 s til −0,06 s.
3. Undersøk kolonnen **Produsenttabell**. Tidsmarginen i diagrammet alene dokumenterer ikke selektivitet for vernparet. Velg **Avbryt** for å beholde opprinnelig innstilling.

[Se strøm–tid-diagrammet](vernkoordinering.png) · [Se vernvelgeren](vernvalg.png)

## 5. Undersøk hvorfor to tavlefelt får forskjellig hendelsesenergi

Åpne [Lysbuestudie-8-cal.voltverk](../examples/Lysbuestudie-8-cal.voltverk) og velg **Kontroll → Lysbuestudie**. Begge feltene har samme feilstrøm og arbeidsavstand i øvingen. Med lengre brytetid overskrider felt B prosjektgrensen på 8 cal/cm². Velg hvert felt og sammenlign lysbuestrøm, utkoblingstid, lysbuegrense og anbefalt bekledningsnivå etter NFEA.

[Se studien](lysbuevisning.png) · [Beregningsgrunnlag og kilder](lysbuegrunnlag.md)

## 6. Følg normgrunnlaget gjennom en fordeling

Åpne [Offshore-og-boligkvarter.voltverk](../examples/Offshore-og-boligkvarter.voltverk). Dobbeltklikk på boligfordelingen TB og åpne **Normgrunnlag**. W2 kommer inn til TB og følger offshoreprosjektets grunnlag. W3 går ut fra TB og arver boligfordelingens valg.

Trykk **F5** og velg **Kursender…** for å se minste kortslutningsstrøm, vernets respons og tidskrav per kabel og feiltype. Med **Ctrl+P** kan du ta med den samme oversikten i rapporten.

[Velg standarder for en anleggsdel](../Brukerveiledning.md#velg-standarder-for-en-anleggsdel) · [Kontroller kortslutning ved kursenden](../Brukerveiledning.md#kontroller-kortslutning-ved-kursenden)

## Flere ressurser

- [Lokal agenttilkobling](../Brukerveiledning.md#lokal-agenttilkobling-mcp) og [revisjoner av prosjektet](../Brukerveiledning.md#revisjoner-og-felles-prosjektmappe)
- [Testprogram](../qa/kampanje.md), [sammenligning med Febdok](febdok-referanse.md) og [kontroller mot normkrav](kravdekning.md)
