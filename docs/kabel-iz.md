# Strømføringsevne for kabel i luft

I **Kabel** velger du **E · Flerleder i luft (inkl. stige)**, kabelprodukt, forlegning og omgivelsestemperatur. Voltverk beregner strømføringsevnen når kabelen og forlegningen dekkes av tabellene. **Data…** viser tabellstrømmen, antallet belastede ledere og korreksjonsfaktorene.

**Iz = tabellstrøm × temperaturfaktor × gruppefaktor × annen korreksjonsfaktor.** Den siste faktoren er 1 til du eventuelt endrer den. Tabellstrømmen gjelder én flerlederkabel ved 30 °C i luft og 90 °C tillatt ledertemperatur. L1–L2 og fase–nøytral bruker to belastede ledere. En trefasemating bruker tre. Kabelens tillatte temperatur kommer fra produktet. Omgivelsestemperaturen gjelder luften rundt kabelen. [NEK 400:2022, tabell 52B-12 og 52B-14](https://www.nek.no/wp-content/uploads/2025/02/NEK4002022kompendium2025.pdf#page=100)

Grunnlaget gjelder katalogidentifiserte Draka BFOU og RFOU kraftkabler med flere ledere, kobber, EPR og merkespenning 0,6/1 kV ved 50 eller 60 Hz. Tillegg 52B.1 åpner for armerte flerlederkabler. Voltverk oppgir hvilken tabellutgave som er brukt. Sjekk anvendeligheten mot prosjektets normgrunnlag og de faktiske installasjonsforholdene, særlig ved offshoreinstallasjon. Drakas B.4-verdier for generell fast installasjon har egne referansebetingelser. [NEK, tillegg 52B](https://www.nek.no/wp-content/uploads/2025/02/NEK4002022kompendium2025.pdf#page=84) · [Draka Oil & Gas 2016](https://www.powerandcables.com/wp-content/uploads/2017/02/Prysmian-Draka-Cables-NEK-606-BFOU-RFOU.pdf)

Forlegningsvalgene gjelder horisontal bro eller stige, ett lag med tilsvarende likt belastede kabler og minst 20 mm til vegg. Oppgi antallet kabler på den mest belastede broen eller stigen. Med flere broer må du bekrefte minst 300 mm fri vertikal avstand mellom dem. **Minst én kabeldiameter** gjelder fri avstand mellom nabokablene, målt mot den største ytre diameteren. **Annen føring / flere lag** lar strømføringsevnen stå åpen for en dokumentert kabelrad. [NEK, tabell 52B-20](https://www.nek.no/wp-content/uploads/2025/02/NEK4002022kompendium2025.pdf#page=107) · [ABB, Electrical installation handbook, tabell 7 og 8](https://search.abb.com/library/Download.aspx?DocumentID=1SDC010002D0206&LanguageCode=en&DocumentPartId=&Action=Launch)

For mellomliggende antall kabler eller broer bruker Voltverk neste større tabulerte gruppe. Åtte kabler gir dermed faktoren for ni. Mellom to temperaturtrinn brukes neste høyere temperatur. Mangler raden, antallet belastede ledere, temperaturgrunnlaget eller geometrien, viser kabelvinduet årsaken. Kabelens spenningsfall har et eget beregningsgrunnlag.

| Kabel | Belastede ledere | Omgivelse | Én stige, åtte berørende kabler og annen faktor 0,70 | Iz |
|---|---:|---:|---|---:|
| 3×95/50 mm² Cu | 3 | 30 °C | 298 A × 1,00 × 0,78 × 0,70 | 162,71 A |
| 3×95/50 mm² Cu | 3 | 35 °C | 298 A × 0,96 × 0,78 × 0,70 | 156,20 A |
| 2×6/6 mm² Cu | 2 | 35 °C | 63 A × 0,96 × 0,78 × 0,70 | 33,02 A |
| 2×2,5/6 mm² Cu | 2 | 35 °C | 36 A × 0,96 × 0,78 × 0,70 | 18,87 A |

Febdok viser 162,7 A for 95 mm² ved 30 °C og 32,9 A for 6 mm² ved 35 °C. Voltverk bruker temperaturfaktoren 0,96 fra tabellen ved 35 °C. En uavrundet termisk faktor kan forklare forskjellen. Skjermbildene angir ikke hvilken faktor Febdok brukte. [Sammenligning med beregningsprosjektet](febdok-referanse.md)
