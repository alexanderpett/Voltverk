# Avlesning av produsentkurver

**Antatt forløp** viser stiplede hjelpelinjer gjennom hull i kurven eller utenfor siste kjente punkt. Fjern avmerkingen for å skjule hjelpelinjene. En hjelpelinje gir ingen utløsetid, tidsmargin eller bekreftelse på selektivitet. Ved avlesning gjelder tidsgrensene og prøvevilkårene for den valgte artikkelen.

Ved endret Ir kan Voltverk vise et skalert termisk bånd for ABB XT1 TMD og Eaton NZMB1-A63. Den magnetiske terskelen følger sin egen innstilling. Skaleringen brukes bare i diagrammet. Se [innstillinger og begrensninger for effektbrytere](innstillingsdekning.md).

## Jordfeil · IΔ

Når vernet har egne jordfeilprøver, viser **Jordfeil · IΔ** differansestrømmen i milliampere. For en jordfeilautomat på 16 A med IΔn = 30 mA tilsvarer 5 × IΔn en differansestrøm på 150 mA. Prøvene beskriver jordfeilfunksjonen. Laststrøm, kortslutningsstrøm og lysbuestrøm hører til andre vurderinger. En holdestrøm uten oppgitt tid vises bare som en grense.

## Termiske kurver for automatsikringer

Tabellen viser områdene som er avlest i produsentens figurer. Se [dekning per produktgruppe, merkestrøm og poltall](verndekning.md) og [elektroniske DC-vern med egen visning i × In](elektroniske-vern.md).

| Produkt | Figur som er avlest | Avlest termisk område | Tidsdefinisjon |
| --- | --- | --- | --- |
| Siemens 5SL6 B | SENTRON L1V30914799-01, 11/2022, s. 67 | 1,5–2,9 × In | Utløsertid ved 30 °C og 50/60 Hz |
| Siemens 5SL6 C | Samme manual, s. 68 | 1,5–4,8 × In | Utløsertid ved 30 °C og 50/60 Hz |
| ABB S200 og S200M, D | MCBs technical details, s. 1/7, øvre høyre diagram | 1,6–9,5 × In | Utløsertid fra kald tilstand, 30 °C, heltrukne AC-kurver |
| Schneider Electric iC60N/H/L | CA908024E v4.1, s. 3, øvre venstre figur for 0,5–4 A | 1,5–3,0 × In | Total brytetid i figurens termiske område ved 30 °C og 50/60 Hz |
| Schneider Electric iC60N/H/L | CA908024E v4.1, s. 3, øvre høyre figur for 6–63 A | 1,5–3,0 × In | Total brytetid i figurens termiske område ved 30 °C og 50/60 Hz |
| Schneider Electric C120N/H | CA908024E v4.1, s. 3, nedre venstre figur | 1,5–3,0 × In | Total brytetid i figurens termiske område ved 30 °C og 50/60 Hz |

Siemens viser en felles figur for automatsikringer i den angitte familien og klassen. ABB viser felleskurver for flere merkestrømmer. Grensene for den enkelte merkestrømmen ved prøvestrømmene I1–I5 kan være snevrere. Schneider bruker forskjellige figurer for ulike merkestrømmer og standarder. For Acti9 bruker Voltverk figurene for IEC/EN 60898-1 ved 30 °C. [Artikler og grenser for total brytetid](total-brytetid-kilder.md) · [Siemens s. 67–68](https://cache.industry.siemens.com/dl/files/792/45302792/att_1130773/v1/MAN_L1V30914799-01_en_en-US.pdf#page=69) · [ABB s. 1/7](https://library.e.abb.com/public/c874b174d67c4892b7d28f5b94aa48b9/B_ELSB_Cat_2022_01_MCBs.pdf#page=7) · [Schneider Electric s. 3](https://ckm-content.se.com/ckmContent/sfc/servlet.shepherd/document/download/0691H00000F9sX6QAJ#page=2)

## Avlesning og presisjon

Strømaksen er kalibrert mot figurens rutenett i multipler av In. Tidsaksen er kalibrert i sekunder. For Siemens er ytterkantene av det grå båndet lest i bildets opprinnelige oppløsning, med én piksel på hver side av valgt strømkolonne. For ABB og Schneider er snittene gjennom produsentens vektorlinjer brukt. Ved hvert termisk anker er nedre tid redusert minst 7 prosent og øvre tid økt minst 7 prosent før avrunding utover. Interpolasjonen mellom ankerne følger de logaritmiske aksene. En etterkontroll ved 1001 strømmer per figur viste at begge avleste kanter lå innenfor det viste båndet i hvert av de seks termiske områdene.

Eksempelvis gir Siemens C-figuren ved 2,55 × In omtrent 7,8–45,7 s. Voltverk viser 7,2–49 s, ved 40,8 A for C16. ABB D ved 6 × In gir omtrent 0,50–8,59 s og vises som 0,46–9,2 s. Schneider iC60 C16 ved 2 × In gir omtrent 6,72–122,2 s og vises som 6,2–140 s. Ved samme strømforhold viser Voltverk 12–78 s for iC60 C4 og 12–220 s for C120 C125.

For Siemens tegnes to ekstra grafiske soner. Den første følger den synlige termiske delen fra 1,13 × In opptil figurens avgrensning ved 60 minutter. Den andre følger begge kantene gjennom det elektromagnetiske området ned til den synlige tidsaksens grense ved 10 ms. De bratte overgangene ligger ved de loddrette kantene i originalfiguren, med figurens oppløsning. Produsentens oppgitte magnetiske terskler og standardens prøvestrømmer har egne markeringer. Den flate, avklipte kanten ved 10 ms betegner tegnegrensen. Begge disse ekstra sonene brukes kun i diagrammet.

Driftskontroll, Ex-motorens tE-verifikasjon og utkoblingstidskrav bruker særskilt dokumenterte verdier. Avstanden mellom to avleste bånd er en grafisk tidsavstand ved den angitte strømmen. Tall for verifisert kortslutningsselektivitet krever en produsenttabell for den aktuelle kombinasjonen og driftsbetingelsene.

## Artikkelnumre og apparatdata

Siemens-artikkelnumrene er kontrollert mot LV 10 04/2022, s. 3/12–3/13 (PDF-side 16–17) for 1P, 2P, 3P og 4P. ABB-artiklene er kontrollert mot S200 bestillingstabell for Type D og tilhørende sertifikat med prøvespenning og Icn. For Acti9 kommer artikkelnummer og bryteevne fra produktkatalogen. Tidskontrollen bruker den høyeste av figurens øvre magnetterskel og produktets oppgitte toleransegrense. [Schneider Electric 2P](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=8) · [Siemens 5SL6](https://cache.industry.siemens.com/dl/files/638/109750638/att_1102893/v1/03_Leitungsschutzschalter_LV10_042022_DE_202204291518002943.pdf#page=16) · [ABB S200](https://library.e.abb.com/public/e1feaf53e4b99c8ac1257e36003719a4/Modular%20DIN%20Comps%20MCB%20RCB%20Meters%20Surge%209AKK106354A1400.pdf#page=16) · [ABB-sertifikat](https://library.e.abb.com/public/e2e2eb42763647a6bdfb893b0a5472d8/Certificate%20AENOR_S200_B-C-D_UNE-EN%2060898_030-002431_G.pdf) · [Schneider Electric iC60N](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=8)
