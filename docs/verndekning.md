# Kurvegrunnlag i vernbiblioteket

Voltverk 2.6 inneholder 397 innebygde vernprofiler. En rad i vernlisten tilsvarer en produktutførelse med eget poltall, merkestrøm eller artikkelnummer. Lokale bibliotekprofiler kommer i tillegg.

Velg **Kurvegrunnlag** i vernlisten for å filtrere på tilgjengelige data. Klikk i kolonnen for å åpne **Kurvegrunnlag og prøvepunkter**. Der finner du prøvestrøm i ampere, tidsgrenser i sekunder, forventet resultat, prøvetilstand og kilder for valgt produkt. En markering i tabellen viser hele teksten for prøvepunktet.

## Dekning etter fabrikat og bryterklasse

| Fabrikat | Bryterklasse | Profiler | Produktkurve | Innstillingsmodell | Bare prøvepunkter¹ | Terskler² | Bare merkedata | Med prøvepunkter³ |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| ABB | Automatsikring | 101 | 100 | 0 | 1 | 0 | 0 | 101 |
| ABB | Effektbryter | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| Eaton | Automatsikring | 48 | 42 | 0 | 0 | 6 | 0 | 0 |
| Eaton | Automatsikring DC | 24 | 24 | 0 | 0 | 0 | 0 | 0 |
| Eaton | Effektbryter | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| Schneider Electric | Automatsikring | 34 | 34 | 0 | 0 | 0 | 0 | 34 |
| Schneider Electric | Effektbryter | 6 | 0 | 6 | 0 | 0 | 0 | 0 |
| Schneider Electric | Motorvernbryter | 15 | 0 | 0 | 0 | 15 | 0 | 0 |
| Siemens | Automatsikring | 68 | 68 | 0 | 0 | 0 | 0 | 68 |
| Siemens | Effektbryter | 36 | 0 | 0 | 0 | 36 | 0 | 0 |
| Siemens | Jordfeilautomat | 56 | 0 | 0 | 0 | 0 | 56 | 0 |
| **Sum** | | **397** | **277** | **6** | **1** | **57** | **56** | **203** |

¹ Prøvepunkter er beste tilgjengelige tidsgrunnlag for den aktuelle profilen. Produktstandard og B-, C- eller D-karakteristikk må være dokumentert. Prøvene har egne starttilstander og tidsgrenser.

² Utløseterskler eller innstillingsområder er dokumentert. Det mangler et tidsbånd for vurdering av utløsetid ved en vilkårlig strøm.

³ Denne siste kolonnen teller også vern med både produktkurve og standardiserte prøvepunkter. Den teller profiler med ett eller flere av I1–I5. Hver profil telles én gang i de øvrige kurvekolonnene. Filteret i vernlisten tar med alle produkter med det valgte grunnlaget.

## Hva tidsdataene dekker

- **ABB S200** bruker avleste toleransebånd fra produsentens kaldstartkurver. Utvalget av strømpunkter og magnetiske terskler avhenger av karakteristikken. [ABB, MCB technical details](https://library.e.abb.com/public/c874b174d67c4892b7d28f5b94aa48b9/B_ELSB_Cat_2022_01_MCBs.pdf#page=7)
- **ABB S202** har to beskyttede poler. Katalogen dekker 11 B-varianter (4, 6, 10, 13, 16, 20, 25, 32, 40, 50 og 63 A), og 17 varianter hver av C og D (0,5, 1, 1,6, 2, 3, 4, 6, 8, 10, 13, 16, 20, 25, 32, 40, 50 og 63 A). Hvert artikkelnummer er kontrollert mot ABBs bestillingsliste og produktsertifikatet. S202-B4 har diskrete prøvepunkter. ABBs avleste B-kurve dekker 6–63 A. Sertifikatet oppgir Icn = 6 kA ved 400 V AC og Icn1 = 6 kA for enkeltpolprøven. Icn1 brukes ved bekreftet L–N i et 230 V fase–nøytral-system. [ABB, bestillingsliste 2026, side 213](https://library.e.abb.com/public/c9c80efae9d545f19a5c64653076699d/ABB%20Bruttopreisliste%202026_PDF.pdf#page=213) · [AENOR, produktsertifikat, side 6–8](https://library.e.abb.com/public/e2e2eb42763647a6bdfb893b0a5472d8/Certificate%20AENOR_S200_B-C-D_UNE-EN%2060898_030-002431_G.pdf#page=6)
- **ABB SACE Tmax XT1N 160 TMD** dekker 3-polede utgaver fra 32 til 160 A. Det avleste termiske båndet gjelder kaldt vern med trefaselast, Ir = In og 1,5–6 × In. ABB bruker I1 om overlastinnstillingen og I3 om den faste magnetiske utløseterskelen. Disse fabrikantbetegnelsene har andre betydninger enn prøvepunktene for automatsikringer. [ABB, termisk bånd](https://library.e.abb.com/public/3690268915324a179858bc85b3a3e9af/Tmax%20XT_IEC_TECHNICAL%20CHARACTERISTICS_2020_1SDC210099D0205.pdf#page=28) · [ABB, innstillinger og bryteevne](https://library.e.abb.com/public/946efedf6071472681c39488ef6b2f12/1SDC210100D0206_Tmax%20XT_IEC_EN_08_2024.pdf#page=58)
- **Eaton FAZ** har egne profiler for AC og DC og for regionale artikkelnumre. Kurver og parvise selektivitetsgrenser gjelder utførelsene som står i den enkelte dokumentreferansen. **NZMB1-A63** har et termisk bånd ved Ir = 63 A. [Eaton EA-katalog](https://www.eaton.com/content/dam/eaton/products/low-voltage-power-distribution-controls-systems/Eaton%20EA%20Low%20Voltage%20Final%20Distribution%20Catalogue.pdf) · [FAZ, CA003028DE](https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/circuit-breakers/faz-xeffect-miniature-circuit-breaker/eaton-xeffect-faz-mcb-catalog-ca003028de-de-de.pdf) · [NZMB1-A63](https://www.eaton.com/gr/en-gb/skuPage.259077.html)
- **Schneider Electric ComPacT NS** med MicroLogic 5.0 beregner dokumenterte deler av L-, S- og I-karakteristikken ved valgte innstillinger. **NSX630N** med MicroLogic 2.3 har egne Ir- og Isd-innstillinger, og fast momentanutløser. **TeSys GV2ME** oppgir magnetisk terskel, toleranse og utløseklasse for den aktuelle utgaven. [MicroLogic 5.0](https://productinfo.se.com/compactnsmicrologic/doca0217-compact-ns-micrologic-trip-unit-basic/English/DOCA0217EN.pdf) · [NSX630N med MicroLogic 2.3](https://productinfo.se.com/compactnsxuserguide/doca0187-compact-nsx-user-guide/English/DOCA0187EN-04.pdf#page=180) · [TeSys-katalog](https://download.se.com/files?filename=Catalog&p_Doc_Ref=MKTED210011EN)
- **Schneider Electric Acti9 iC60N** dekker C-karakteristikk for 1P og 3P. De 14 topolede utførelsene har to beskyttede poler, B- eller C-karakteristikk og merkestrøm 6, 10, 13, 16, 20, 25 eller 32 A. Kurven viser total brytetid i det publiserte termiske området. De topolede vernene har Icn = 6 kA ved 400 V fase–fase og Icn1 = 6 kA ved 230 V fase–nøytral. [Schneider Electric, 2P-bestillingstabell og bryteevne](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=8) · [VDE-sertifikat EN 60898-1:2019](https://download.se.com/files?p_Doc_Ref=C_Licence_VDE_iC60NH_Ales&p_File_name=VDE_CERTIFICATE_0040029044_60898-1-Ales.pdf#page=8) · [Schneider Electric CA908024E, side 3](https://ckm-content.se.com/ckmContent/sfc/servlet.shepherd/document/download/0691H00000F9sX6QAJ#page=2)
- **Siemens 5SL6** har 28 topolede automatsikringer med to beskyttede poler, Icn = 6 kA ved 400 V AC. B-karakteristikken dekker 6–63 A og C-karakteristikken 0,3–63 A. Artikkelnummeret kommer fra 2P-kolonnen i bestillingstabellen. [Siemens, LV 10, side 3/12](https://cache.industry.siemens.com/dl/files/638/109750638/att_1102893/v1/03_Leitungsschutzschalter_LV10_042022_DE_202204291518002943.pdf#page=16)
- **Siemens’ karakteristikker** har grafisk avleste termiske utløsebånd for B- og C-karakteristikk ved 30 °C. 1P- og 3P-utgavene dekker 6–63 A. Grafen viser også den avleste overgangen fra 60 minutter og et eget elektromagnetisk område ned til figurens nedre grense ved 10 ms. Metode og avlesningspunkter står i [Kurveavlesning](kurveavlesning.md). [Siemens SENTRON, side 67–68](https://cache.industry.siemens.com/dl/files/792/45302792/att_1130773/v1/MAN_L1V30914799-01_en_en-US.pdf#page=69)
- **Siemens 5SU1, 3VA1 TM210 og 3VL** har egne produktposter for den angitte bryteren og utløserenheten. For 5SU1 er jordfeilutløsning og kortslutningsbryteevne særskilte egenskaper. For 3VA1 og 3VL viser bibliotekkortet de dokumenterte innstillingene. [Siemens 5SU1](https://cache.industry.siemens.com/dl/files/639/109750639/att_1144045/v1/04_ResidualCurrentProtectiveDevices_LV10_042023_EN_202306011610411215.pdf) · [3VA1](https://cache.industry.siemens.com/dl/files/637/109750637/att_959094/v1/LV10_042018_Chap02_EN_web_201808061237372074.pdf) · [3VL250N](https://sieportal.siemens.com/en-sa/products-services/detail/3VL37201AE360AA0)

Før en kurve brukes i et anlegg, kontrollerer vernvelgeren blant annet strømtype, spenning og frekvens mot vernets registrerte anvendelsesvilkår. En produsentkurve viser det dokumenterte strømområdet og den oppgitte typen tid. Verifikasjon av total brytetid og parvis selektivitet krever grunnlag for den konkrete feilen og kombinasjonen av vern.
