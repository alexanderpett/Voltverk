# ABB EPD24 i Voltverk

Velg **Elektronisk vern DC** og søk etter **EPD24** i vernvelgeren. Bruk ett symbol per avgang. For E4 og A4 velger du den strømmen som dreiebryteren på den aktuelle kanalen viser. For TB-101 velger du artikkelen med riktig merkestrøm. **In** i diagrammet er merkestrømmen for én kanal.

| Variant | Kanaler | Tilgjengelige strømmer i A | Fabrikkinnstilling | Karakteristikk |
|---|---:|---|---|---|
| [E4 1-10](https://new.abb.com/products/2CDE601102R0110/epd24-e4-1-10) | 4 | 1 · 2 · 3 · 4 · 5 · 6 · 7 · 8 · 9 · 10 | 10 A per kanal | Tidsstyrt |
| [A4 0.5-12](https://new.abb.com/products/2CDE601102R0512/epd24-a4-0-5-12) | 4 | 0,5 · 1 · 2 · 3 · 4 · 5 · 6 · 8 · 10 · 12 | 12 A per kanal | Aktiv strømbegrensning |
| [TB-101](https://library.e.abb.com/public/2ff88bf66ae66ce3c125784500273cee/2CDC444002D0201.pdf#page=2) | 1 | 0,5 · 1 · 2 · 3 · 4 · 6 · 8 · 10 · 12 | Fast per artikkel | Aktiv strømbegrensning |

Begge firekanalsvernene har et trinn på 6 A. Det mangler i kortlisten på ABBs nettsider, men står i [manualen 9AKK108467A7088 rev. B, side 11 og 14–15](https://library.e.abb.com/public/0f60694c843848e383a5c844cdfa6043/9AKK108467A7088_Rev_B.pdf#page=11). Karakteristikk, tider og varselgrenser følger produktet. Kontroller den fysiske innstillingen før du bruker fabrikkverdien.

## Les trinnene for E4

Ved 24 V DC og 23 °C brukes den høyeste terskelen som strømmen **overskrider**. For en kanal satt til 6 A gir eksempelvis 13 A typisk 100 ms og 16 A typisk 12 ms.

| Terskel | Eksempel med In = 6 A | Typisk utkoblingstid |
|---|---:|---:|
| > 1,05 × In | > 6,3 A | 3 s |
| > 1,35 × In | > 8,1 A | 0,5 s |
| > 2 × In | > 12 A | 100 ms |
| > 2,5 × In | > 15 A | 12 ms |
| > 3 × In | > 18 A | 2 ms |

[ABB, side 14](https://library.e.abb.com/public/0f60694c843848e383a5c844cdfa6043/9AKK108467A7088_Rev_B.pdf#page=14) viser en trappekurve. Under 1,05 × In angir ABB normalt ingen utkobling. Ved selve første terskel mangler et tidskrav. Tidene er typiske og gir ingen garantert maksimal brytetid.

**A4** har typisk 3 s ved 1,2 × In. Ved aktiv strømbegrensning angir ABB typisk 10 ms–1 s. **TB-101** har typisk 3 s ved overlast fra 1,1 × In og 100 ms–3 s ved strømbegrensning, referert til 25 °C. Begrensningsnivået avhenger av valgt strøm. Se [A4, side 15](https://library.e.abb.com/public/0f60694c843848e383a5c844cdfa6043/9AKK108467A7088_Rev_B.pdf#page=15) og [TB-101, side 4](https://library.e.abb.com/public/2ff88bf66ae66ce3c125784500273cee/2CDC444002D0201.pdf#page=4).

## Oppstart, tilbakestilling og signaler

| Fast funksjon | E4 og A4 | TB-101 |
|---|---|---|
| Innkobling ved spenningspåslag | Kanal 1–4 etter typisk 100, 200, 300 og 400 ms | Typisk 0,5 s |
| Etter overlast eller kortslutning | Utkoblingen lagres. Lokal knapp eller felles RST med stigende flanke, minst 100 ms lavt og 100 ms høyt signal | Lokal av/på-bryter. Ingen RST-inngang |
| Underspenning | Typisk ut under 16 V og automatisk inn over 19 V | Ut under 8 V, ingen reset nødvendig etter underspenning |
| Innkobling etter RST eller underspenning | Kanal 1–4 etter typisk 5, 100, 200 og 300 ms | Ingen kaskade |
| Varsel og signal | LED blinker grønt og oransje over ca. 80 % av In. Felles potensialfri kontakt 13–14 | Overlast vises med oransje LED. Egen potensialfri kontakt 13–14 |

Kontakt 13–14 er lukket i normal drift og åpen ved utkobling. Startforsinkelsene gjelder innkobling av last. De skal ikke legges til utkoblingstiden. Se [E4 og A4, side 3–6 og 11–12](https://library.e.abb.com/public/0f60694c843848e383a5c844cdfa6043/9AKK108467A7088_Rev_B.pdf#page=4) og [TB-101, side 2–3](https://library.e.abb.com/public/2ff88bf66ae66ce3c125784500273cee/2CDC444002D0201.pdf#page=2).

Kontroller samlet strøm, tilgjengelig feilstrøm fra forsyningen og temperatur for hele modulen. Utganger skal ikke parallellkobles. [ABB oppgir](https://library.e.abb.com/public/0f60694c843848e383a5c844cdfa6043/9AKK108467A7088_Rev_B.pdf#page=16) 40 A for E4 og 48 A for A4 ved individuell montering opp til 60 °C. Ved 70 °C er grensene 32 og 36 A. E4 er uegnet ved batteribufret forsyning. For A4 ber ABB om egen avklaring.

For TB-101 oppgir manualen fra 2011 drift ved 0–50 °C. [Produktkortet for 6 A](https://new.abb.com/products/2CDE601101R2006/epd24-tb-101-6a) oppgir −25 til +60 °C. Sjekk dokumentasjonen for montert utgave før du bruker en utvidet temperaturgrense.
