# Kurvegrunnlag i vernbiblioteket

Det medfølgende vernbiblioteket 2026.12.1 har **1 355 produsentprofiler for 1 297 artikler**. Samme artikkel kan ha flere innstillinger. Med 65 generiske IEC-referanser er det 1 420 valg i vernlisten. [Biblioteket kan oppdateres separat](vernbibliotek.md). Lokale profiler kommer i tillegg.

Velg **Kurvegrunnlag** i vernlisten for å filtrere på tilgjengelige data. Klikk i kolonnen for å åpne **Kurvegrunnlag og prøvepunkter**. Der finner du prøvestrøm i ampere, tidsgrenser i sekunder, forventet resultat, prøvetilstand og kilder for valgt produkt. Marker et prøvepunkt for å lese prøvetilstanden. I **Kurvegrunnlag og prøvepunkter** og **Verndata og kurve** kan du klikke på en kildelenke for å åpne produsentens dokumentasjon.

## Dekning etter fabrikat og bryterklasse

| Fabrikat | Bryterklasse | Profiler | Produktkurve | Innstillingsmodell | Bare I1–I5 | Jordfeilprøver | Elektronisk utkobling | IEC-referanse | Med I1–I5 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ABB | Automatsikring | 233 | 232 | 0 | 1 | 0 | 0 | 0 | 233 |
| ABB | Effektbryter | 12 | 8 | 4 | 0 | 0 | 0 | 0 | 0 |
| ABB | Elektronisk vern DC | 29 | 0 | 0 | 0 | 0 | 29 | 0 | 0 |
| ABB | Jordfeilautomat | 176 | 176 | 0 | 0 | 0 | 0 | 0 | 0 |
| Eaton | Automatsikring | 48 | 48 | 0 | 0 | 0 | 0 | 0 | 0 |
| Eaton | Automatsikring DC | 24 | 24 | 0 | 0 | 0 | 0 | 0 | 0 |
| Eaton | Effektbryter | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| IEC | Automatsikring | 45 | 0 | 0 | 0 | 0 | 0 | 45 | 0 |
| IEC | Smeltesikring | 20 | 0 | 0 | 0 | 0 | 0 | 20 | 0 |
| Phoenix Contact | Elektronisk vern DC | 46 | 0 | 0 | 0 | 0 | 46 | 0 | 0 |
| Schneider Electric | Automatsikring | 531 | 531 | 0 | 0 | 0 | 0 | 0 | 531 |
| Schneider Electric | Effektbryter | 6 | 0 | 6 | 0 | 0 | 0 | 0 | 0 |
| Schneider Electric | Jordfeilautomat | 58 | 0 | 0 | 0 | 58 | 0 | 0 | 0 |
| Schneider Electric | Jordfeilbryter | 95 | 0 | 0 | 0 | 95 | 0 | 0 | 0 |
| Siemens | Automatsikring | 96 | 96 | 0 | 0 | 0 | 0 | 0 | 96 |
| **Sum** | | **1420** | **1116** | **10** | **1** | **153** | **75** | **65** | **860** |

Kolonnene fra **Produktkurve** til **IEC-referanse** teller hver profil én gang etter det første kurvegrunnlaget i vernvelgeren. **Med I1–I5** teller i tillegg alle produsentprofiler med én eller flere slike typeprøver. Disse kan også ha produktkurve. Prøvepunktene gjelder bestemte strømmer, starttilstander og tidsgrenser.

- [Jordfeilvern](nye-vern.md) omfatter 234 jordfeilautomater og 95 jordfeilbrytere. De 176 ABB-automatene har produktkurve for overstrøm. De 153 Schneider-profilene har prøvetider for differansestrøm. For iDPN vises også magnetiske terskler.
- [Elektroniske vern for 24 V DC](elektroniske-vern.md) har 75 profiler for 17 artikler. Kanalinnstilling og strømforsyning påvirker utkoblingen. En typisk tid gir ingen garantert øvre tidsgrense.
- [IEC-referansene](iec-referanser.md) viser prøvegrenser for B-, C- og D-automater og gG-smeltesikringer. Skravuren viser usikkerheten mellom prøvene. Fullført bryting må dokumenteres for produktet.

Produsentkurver dekker de angitte strømområdene. En innstillingsmodell krever at du velger vernets faktiske innstillinger før du kan lese av tider. Magnetiske terskler brukes også i diagrammet når produsenten oppgir dem.

## Hva tidsdataene dekker

Lysbuestudien krever total brytetid ved strømmen gjennom vernet. En utløseterskel alene gir ingen tidsgrense. [Artikkelvis dekning](lysbue-verndekning.md) · [Gjennomgåtte produsentkilder](total-brytetid-kilder.md)

- **ABB S200** bruker avleste toleransebånd fra produsentens kaldstartkurver. Utvalget av strømpunkter og magnetiske terskler avhenger av karakteristikken. [ABB, MCB technical details](https://library.e.abb.com/public/c874b174d67c4892b7d28f5b94aa48b9/B_ELSB_Cat_2022_01_MCBs.pdf#page=7)
- **ABB S202** har to beskyttede poler. Katalogen dekker 11 B-varianter (4, 6, 10, 13, 16, 20, 25, 32, 40, 50 og 63 A), og 17 varianter hver av C og D (0,5, 1, 1,6, 2, 3, 4, 6, 8, 10, 13, 16, 20, 25, 32, 40, 50 og 63 A). Hvert artikkelnummer er kontrollert mot ABBs bestillingsliste og produktsertifikatet. S202-B4 har diskrete prøvepunkter. ABBs avleste B-kurve dekker 6–63 A. Sertifikatet oppgir Icn = 6 kA ved 400 V AC og Icn1 = 6 kA for enkeltpolprøven. Icn1 brukes ved bekreftet L–N i et 230 V fase–nøytral-system. [ABB, bestillingsliste 2026, side 213](https://library.e.abb.com/public/c9c80efae9d545f19a5c64653076699d/ABB%20Bruttopreisliste%202026_PDF.pdf#page=213) · [AENOR, produktsertifikat, side 6–8](https://library.e.abb.com/public/e2e2eb42763647a6bdfb893b0a5472d8/Certificate%20AENOR_S200_B-C-D_UNE-EN%2060898_030-002431_G.pdf#page=6)
- **ABB S200M** har 132 utførelser fordelt på S202M (2P), S203M (3P) og S204M (4P). Hvert poltall har ti B-utførelser fra 6 til 63 A og 17 utførelser for hver av C og D fra 0,5 til 63 A. ABB oppgir Icn = 10 kA ved 400 V AC. [Bestillingsnumre, PDF s. 221–222, 226 og 231](https://library.e.abb.com/public/c9c80efae9d545f19a5c64653076699d/ABB%20Bruttopreisliste%202026_PDF.pdf#page=221) · [Bryteevne, PDF s. 14](https://library.e.abb.com/public/e1feaf53e4b99c8ac1257e36003719a4/Modular%20DIN%20Comps%20MCB%20RCB%20Meters%20Surge%209AKK106354A1400.pdf#page=14) · [Toleransebånd, PDF s. 7](https://library.e.abb.com/public/c874b174d67c4892b7d28f5b94aa48b9/B_ELSB_Cat_2022_01_MCBs.pdf#page=7)
- **ABB SACE Tmax XT1N 160 TMD** dekker 3-polede utgaver fra 32 til 160 A. Det avleste termiske båndet gjelder kaldt vern med trefaselast, Ir = In og 1,5–6 × In. ABB bruker I1 om overlastinnstillingen og I3 om den faste magnetiske utløseterskelen. Disse fabrikantbetegnelsene har andre betydninger enn prøvepunktene for automatsikringer. [ABB, termisk bånd](https://library.e.abb.com/public/3690268915324a179858bc85b3a3e9af/Tmax%20XT_IEC_TECHNICAL%20CHARACTERISTICS_2020_1SDC210099D0205.pdf#page=28) · [ABB, innstillinger og bryteevne](https://library.e.abb.com/public/946efedf6071472681c39488ef6b2f12/1SDC210100D0206_Tmax%20XT_IEC_EN_08_2024.pdf#page=58)
- **ABB SACE Tmax XT4V 160, Ekip Dip LSI** dekker fast trepolet bryter med utløser på 40, 63, 100 eller 160 A. ABBs toleranser gjelder når utløseren har full egenforsyning fra to eller tre faser. Velg faktiske innstillinger for å vise kaldt L-bånd og dokumenterte deler av S-trinnet med fast tid. I-trinnet har en oppgitt maksimal utløsertid på 40 ms. For 690 V oppgir ABB Icu = 50 kA. Vurdering av total brytetid krever dokumentasjon for tiden helt frem til brutt strøm. [Bryteevne, PDF s. 25](https://library.e.abb.com/public/946efedf6071472681c39488ef6b2f12/1SDC210100D0206_Tmax%20XT_IEC_EN_08_2024.pdf#page=25) · [Utløserfunksjoner, PDF s. 63 og 65](https://library.e.abb.com/public/946efedf6071472681c39488ef6b2f12/1SDC210100D0206_Tmax%20XT_IEC_EN_08_2024.pdf#page=63) · [Bryter og utløser, PDF s. 277–278](https://library.e.abb.com/public/946efedf6071472681c39488ef6b2f12/1SDC210100D0206_Tmax%20XT_IEC_EN_08_2024.pdf#page=277)
- **Eaton FAZ** har egne profiler for AC og DC og for regionale artikkelnumre. De seks europeiske FAZ-C 3P har et avlest termisk utløsebånd fra 1,5 til 4 × In. Parvise selektivitetsgrenser gjelder de konkrete kombinasjonene i produsenttabellen. **NZMB1-A63** har et termisk bånd ved Ir = 63 A. [Eaton EA-katalog](https://www.eaton.com/content/dam/eaton/products/low-voltage-power-distribution-controls-systems/Eaton%20EA%20Low%20Voltage%20Final%20Distribution%20Catalogue.pdf) · [FAZ, CA003028DE](https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/circuit-breakers/faz-xeffect-miniature-circuit-breaker/eaton-xeffect-faz-mcb-catalog-ca003028de-de-de.pdf#page=21) · [NZMB1-A63](https://www.eaton.com/gr/en-gb/skuPage.259077.html)
- **Schneider Electric ComPacT NS** med MicroLogic 5.0 beregner dokumenterte deler av L-, S- og I-karakteristikken ved valgte innstillinger. **NSX630N** med MicroLogic 2.3 har egne Ir- og Isd-innstillinger, og fast momentanutløser. [MicroLogic 5.0](https://productinfo.se.com/compactnsmicrologic/doca0217-compact-ns-micrologic-trip-unit-basic/English/DOCA0217EN.pdf) · [NSX630N med MicroLogic 2.3](https://productinfo.se.com/compactnsxuserguide/doca0187-compact-nsx-user-guide/English/DOCA0187EN-04.pdf#page=180)
- **Schneider Electric Acti9 iC60N, H og L** har henholdsvis 171, 168 og 96 utførelser. Icn ved 400 V for flerpolte vern er henholdsvis 6, 10 og 15 kA. iC60N og H omfatter B, C og D. iC60L omfatter B og C. Det brukes separate termiske bånd for 0,5–4 A og 6–63 A. [Bestillingstabeller og bryteevne, PDF s. 8–12](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=8) · [VDE-sertifikat 40029044](https://download.se.com/files?p_Doc_Ref=C_Licence_VDE_iC60NH_Ales&p_File_name=VDE_CERTIFICATE_0040029044_60898-1-Ales.pdf#page=2)
- **Schneider Electric C120N og C120H** har 48 utførelser hver i 63, 80, 100 og 125 A. Temperatur, strømområde, spenning og bryteevne må kontrolleres før en grense for total brytetid kan brukes. [Bestillingstabeller, PDF s. 18–20](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=18) · [Schneider Electric, tidskurver CA908024E](https://ckm-content.se.com/ckmContent/sfc/servlet.shepherd/document/download/0691H00000F9sX6QAJ#page=2)
- **Siemens 5SL6** har 28 topolede og 28 firepolede automatsikringer, med Icn = 6 kA ved 400 V AC. For begge poltallene dekker B-karakteristikken 6–63 A og C-karakteristikken 0,3–63 A. [Bestillingsnumre, PDF s. 16–17](https://cache.industry.siemens.com/dl/files/638/109750638/att_1102893/v1/03_Leitungsschutzschalter_LV10_042022_DE_202204291518002943.pdf#page=16) · [Bryteevne, PDF s. 67](https://cache.industry.siemens.com/dl/files/792/45302792/att_1130773/v1/MAN_L1V30914799-01_en_en-US.pdf#page=67)
- **Siemens’ karakteristikker** har grafisk avleste termiske utløsebånd for B- og C-karakteristikk ved 30 °C. 1P- og 3P-utgavene dekker 6–63 A. Grafen viser også den avleste overgangen fra 60 minutter og et eget elektromagnetisk område ned til figurens nedre grense ved 10 ms. Metode og avlesningspunkter står i [Kurveavlesning](kurveavlesning.md). [Siemens SENTRON, side 67–68](https://cache.industry.siemens.com/dl/files/792/45302792/att_1130773/v1/MAN_L1V30914799-01_en_en-US.pdf#page=69)

Før en kurve brukes i et anlegg, kontrollerer vernvelgeren blant annet strømtype, spenning og frekvens mot vernets registrerte anvendelsesvilkår. En produsentkurve viser det dokumenterte strømområdet og den oppgitte typen tid. Verifikasjon av total brytetid og parvis selektivitet krever grunnlag for den konkrete feilen og kombinasjonen av vern.

Ved en lysbue vurderer Voltverk fullført bryting ved både beregnet og redusert lysbuestrøm. Eksporten for et valgt arbeidssted omfatter overstrømsvern i katalogen. Rene jordfeilbrytere, elektroniske kanalvern for DC og generiske IEC-referanser er utelatt. [Resultater per artikkel og strømtilfelle](lysbue-verndekning.md) · [Produsentkilder for total brytetid](total-brytetid-kilder.md)

## Vern i eldre prosjekter

107 produktutførelser hadde bare merkedata eller utløseterskler. Disse er tatt ut av standardutvalget for nye vern. Det gjelder 56 Siemens 5SU1 jordfeilautomater, 36 Siemens 3VA1/3VL effektbrytere og 15 Schneider Electric TeSys GV2ME motorvernbrytere. Et vern som allerede inngår i en tegning, kan fortsatt åpnes som **Montert**. Egne profiler i det lokale utstyrsbiblioteket kan også velges videre.
