# Avlesning av produsentkurver

Her vises hvordan grafikken for Siemens 5SL6, ABB S200 og Schneider Electric Acti9 iC60N er avlest. Siemens har 68 produktprofiler med B- eller C-karakteristikk, ABB har 100 med B-, C- eller D-kurve og Schneider har 34 med B- eller C-kurve. Utvalget omfatter én-, to- og trepolede vern. ABB S202-B4 har diskrete prøvepunkter. [Dekning per produktgruppe, merkestrøm og poltall](verndekning.md)

| Produkt | Figur som er avlest | Avlest termisk område | Tidsdefinisjon |
| --- | --- | --- | --- |
| Siemens 5SL6 B | SENTRON L1V30914799-01, 11/2022, s. 67 | 1,5–2,9 × In | Utløsertid ved 30 °C og 50/60 Hz |
| Siemens 5SL6 C | Samme manual, s. 68 | 1,5–4,8 × In | Utløsertid ved 30 °C og 50/60 Hz |
| ABB S201-D, S202-D og S203-D | MCBs technical details, s. 1/7, øvre høyre diagram for S200, D | 1,6–9,5 × In | Utløsertid fra kald tilstand, 30 °C, heltrukne AC-kurver |
| Schneider Electric iC60N B/C | CA908024E v4.1, s. 3, øvre høyre figur for 6–63 A | 1,5–3,0 × In | Total brytetid i figurens termiske område ved 30 °C og 50/60 Hz |

Siemens viser en felles figur for automatsikringer i den angitte familien og klassen. ABB viser felleskurver for flere merkestrømmer. Grensene for den enkelte merkestrømmen ved prøvestrømmene I1–I5 kan være snevrere. Schneider bruker forskjellige figurer for ulike merkestrømmer og standarder. Tallene i Voltverk gjelder figuren for IEC/EN 60898-1 ved 30 °C. [Siemens s. 67–68](https://cache.industry.siemens.com/dl/files/792/45302792/att_1130773/v1/MAN_L1V30914799-01_en_en-US.pdf#page=69) · [ABB s. 1/7](https://library.e.abb.com/public/c874b174d67c4892b7d28f5b94aa48b9/B_ELSB_Cat_2022_01_MCBs.pdf#page=7) · [Schneider Electric s. 3](https://ckm-content.se.com/ckmContent/sfc/servlet.shepherd/document/download/0691H00000F9sX6QAJ#page=2)

## Avlesning og presisjon

Strømaksen er kalibrert mot figurens rutenett i multipler av In. Tidsaksen er kalibrert i sekunder. For Siemens er ytterkantene av det grå båndet lest i bildets opprinnelige oppløsning, med én piksel på hver side av valgt strømkolonne. For ABB og Schneider er snittene gjennom produsentens vektorlinjer brukt. Ved hvert termisk anker er nedre tid redusert minst 7 prosent og øvre tid økt minst 7 prosent før avrunding utover. Interpolasjonen mellom ankerne følger de logaritmiske aksene. En etterkontroll ved 1001 strømmer per figur viste at begge avleste kanter lå innenfor det viste båndet i hvert av de fire termiske områdene.

Eksempelvis gir Siemens C-figuren ved 2,55 × In omtrent 7,8–45,7 s. Voltverk viser 7,2–49 s, ved 40,8 A for C16. ABB D ved 6 × In gir omtrent 0,50–8,59 s og vises som 0,46–9,2 s. Schneider C ved 2 × In gir omtrent 6,73–122,9 s og vises som 6,2–140 s.

For Siemens tegnes to ekstra grafiske soner. Den første følger den synlige termiske delen fra 1,13 × In opptil figurens avgrensning ved 60 minutter. Den andre følger begge kantene gjennom det elektromagnetiske området ned til den synlige tidsaksens grense ved 10 ms. De bratte overgangene ligger ved de loddrette kantene i originalfiguren, med figurens oppløsning. Produsentens oppgitte magnetiske terskler og standardens prøvestrømmer har egne markeringer. Den flate, avklipte kanten ved 10 ms betegner tegnegrensen. Begge disse ekstra sonene brukes kun i diagrammet.

Driftskontroll, Ex-motorens tE-verifikasjon og utkoblingstidskrav bruker særskilt dokumenterte verdier. Avstanden mellom to avleste bånd er en grafisk tidsavstand ved den angitte strømmen. Tall for verifisert kortslutningsselektivitet krever en produsenttabell for den aktuelle kombinasjonen og driftsbetingelsene.

## Artikkelnumre og apparatdata

Siemens-artikkelnumrene er kontrollert mot 1P-, 2P- og 3P-kolonnene i LV 10 04/2022, s. 3/12 (PDF-side 16). ABB-artiklene er kontrollert mot S200 bestillingstabell for Type D og tilhørende sertifikat med prøvespenning og Icn. For Acti9 kommer artikkelnummer og bryteevne fra produktkatalogen. De topolede B- og C-utførelsene har terskler fra produsentens figur ved 30 °C etter IEC/EN 60898-1. [Schneider Electric 2P](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=8) · [Siemens 5SL6](https://cache.industry.siemens.com/dl/files/638/109750638/att_1102893/v1/03_Leitungsschutzschalter_LV10_042022_DE_202204291518002943.pdf#page=16) · [ABB S200](https://library.e.abb.com/public/e1feaf53e4b99c8ac1257e36003719a4/Modular%20DIN%20Comps%20MCB%20RCB%20Meters%20Surge%209AKK106354A1400.pdf#page=16) · [ABB-sertifikat](https://library.e.abb.com/public/e2e2eb42763647a6bdfb893b0a5472d8/Certificate%20AENOR_S200_B-C-D_UNE-EN%2060898_030-002431_G.pdf) · [Schneider Electric iC60N](https://ckm-content.se.com/ckmContent/sfc/servlet.shepherd/document/download/0698V00000p02ACQAY#page=1)
