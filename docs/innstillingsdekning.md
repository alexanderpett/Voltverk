# Hvilke vern kan stilles inn?

I den medfølgende katalogen har **19 av 1 256 AC-profiler justerbare utløsere**. Velg riktig artikkel i vernvelgeren og kontroller de faktiske innstillingene mot fronten på vernet. I strøm–tid-diagrammet kan du prøve andre verdier. Prøveinnstillingene dokumenterer ingen innregulering i anlegget.

For de andre **1 237 AC-profilene** følger karakteristikk, merkestrøm og eventuell jordfeilfølsomhet av artikkelnummeret. Ønsker du for eksempel C16 i stedet for B16, velger du en annen artikkel. Bredden på et utløsebånd viser variasjon ved en gitt strøm. Den angir ikke hvilke verdier brukeren kan stille inn.

## Justerbare effektbrytere

**In** er utløserens merkestrøm. **Ir** er innstilt overlaststrøm. **Isd** er terskelen for korttidsforsinket utløsning, **Ii** terskelen for momentan utløsning. På ABB-fronten brukes henholdsvis I1, I2 og I3. Forskjellen mellom In og Ir avgjør hvilke terskler som flytter seg når du endrer overlastinnstillingen.

| Familie og antall | Hva kan endres i Voltverk? | Hva må kontrolleres separat? |
|---|---|---|
| ABB Tmax XT1N 160 TMD, 8 | Termisk I1 ved 0,70, 0,85 og 1,00 × In. Katalogen viser disse som min., midt og maks. | Magnetisk I3 er fast. Den er 450 A for de registrerte 32 og 40 A-utgavene og 10 × In for 50–160 A. Kurven viser kald utløsertid ved 40 °C og symmetrisk trefaseoverlast. |
| Eaton NZMB1-A63, 1 | Ir 50–63 A og Ii 378–630 A. Skriv avlest verdi i feltet eller velg et av ytterpunktene. | Produsenten oppgir innstillingsområdene og viser to separate justeringer. En fullstendig liste med mellomtrinn mangler. Selektivitetstabellen for de registrerte FAZ-parene gjelder bare ved Ir = 63 A og Ii = 630 A. |
| ABB Tmax XT4V 160, Ekip Dip LSI, 4 | I1 fra 0,40 til 1,00 × In i trinn på 0,02. t1 er 3, 12, 36 eller 60 s ved 3 × I1. I2 og I3 har hver 15 strømvalg og av. t2 er 0,05, 0,1, 0,2 eller 0,4 s med fast eller invers tid. | Begge kortslutningsterskler følger **In**. For invers S gjelder t2 ved 10 × In. Voltverk viser terskler for invers S og I. ABBs grense på 40 ms gjelder utløseren. Total brytetid mangler. G-funksjonen krever en annen utløser. |
| Schneider Electric ComPacT NS630bN–NS1600N, MicroLogic 5.0, 5 | Ir og tr, Isd og tsd, I²t på/av og Ii med av-stilling. Isd følger **Ir** og Ii følger **In**. Med I²t på er minste tsd 0,1 s. | Modellen gjelder standardplugg C33542. Lavt og høyt område samt plugg uten langtidsvern (C33543–C33545) er ikke modellert. Den inverse delen under 10 × Ir gir ingen dokumentert tidsmargin. |
| Schneider Electric ComPacT NSX630N, MicroLogic 2.3, 1 | Ir er produktet av grovvalg Io og fininnstilling. 81 kombinasjoner gir 80 ulike Ir-verdier. Isd har ni trinn fra 1,5 til 10 × **Ir**. | Fast tr er 16 s ved 6 × Ir. Korttidsforsinkelsen og Ii på 6 930 A er faste. 450 A kan bety både 450 × 1 og 500 × 0,90. Kontroller hjulene på stedet ved behov. Katalogen omfatter 3P-utgaven. |

### Slik leser du de termiske kurvene

ABB angir horisontalaksen i multipler av I1 og Eaton i multipler av Ir. Et punkt ved 3 × I1 på en XT1 TMD 100 A tilsvarer 300 A ved maksimal innstilling og 255 A ved midtmerket 85 A. Magnetisk I3 står på 1 000 A ved begge innstillingene. Ved endret Ir kan diagrammet vise det skalerte termiske båndet for de opprinnelige profilene. Denne visningen gir ingen tidsmargin eller beregnet total brytetid ved en lysbue.

For NZMB1-A63 oppgir Eaton både 378 og 380 A som nedre grense i ulike felt på produktsiden. Voltverk bruker 378 A fordi dette stemmer med 6 × 63 A i [CA013003EN, s. 58](https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/molded-case-circuit-breakers/emea---nzm-moulded-case-circuit-braker/documentation/en/eaton-digital-nzm-catalog-ca013003en-en-us.pdf#page=30).

For MicroLogic 5.0 nevner teksten i manualen 5 × In som et mulig Ii-trinn. Fronttegningen og katalogens tabell viser 2, 3, 4, 6, 8, 10, 12, 15 × In og av. Voltverk følger de to sistnevnte kildene.

### Produsentkilder for justerbare vern

- ABB [Tmax XT, 1SDC210100D0206, tabell 3/20](https://library.e.abb.com/public/946efedf6071472681c39488ef6b2f12/1SDC210100D0206_Tmax%20XT_IEC_EN_08_2024.pdf#page=58) og [Ekip Dip LSI, tabell 3/25 og 3/27](https://library.e.abb.com/public/946efedf6071472681c39488ef6b2f12/1SDC210100D0206_Tmax%20XT_IEC_EN_08_2024.pdf#page=63). [Termiske kurver for XT1, 1SDC210099D0205, s. 1/21 og 1/24](https://library.e.abb.com/public/3690268915324a179858bc85b3a3e9af/Tmax%20XT_IEC_TECHNICAL%20CHARACTERISTICS_2020_1SDC210099D0205.pdf#page=28).
- Eaton [artikkel 259077](https://www.eaton.com/gr/en-gb/skuPage.259077.html), [innstillingsorganer, IL01203004Z, s. 3](https://www.eaton.com/content/dam/eaton/technicaldocumentation/il/circuit-breakers/nzm/eaton-cirucit-breaker-switch-disconnector-nzmb-il01203004z.pdf#page=3), [kurve 051 (EPS)](https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/circuit-breakers/molded-case-circuit-breakers/eaton-circuit-breaker-nzm-mccb-characteristic-curve-051.eps) og [FAZ, CA003028DE, s. 30 og 33](https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/circuit-breakers/faz-xeffect-miniature-circuit-breaker/eaton-xeffect-faz-mcb-catalog-ca003028de-de-de.pdf#page=34).
- Schneider Electric [MicroLogic 5.0, DOCA0217EN-00, s. 16–21 og 35](https://productinfo.se.com/compactnsmicrologic/doca0217-compact-ns-micrologic-trip-unit-basic/English/DOCA0217EN.pdf#page=16) og [ComPacT NS, LVPED211021EN, s. A-9](https://download.se.com/files?p_Doc_Ref=LVPED211021EN#page=25).
- Schneider Electric [MicroLogic 2.3, NNZ4765307-01, s. 9](https://www.se.com/ww/en/download/document/NNZ4765307/) og [DOCA0187EN-04, s. 180–181](https://productinfo.se.com/compactnsxuserguide/doca0187-compact-nsx-user-guide/English/DOCA0187EN-04.pdf#page=180).

## Faste utgaver

Tabellen viser alternativene på tvers av artikler. Enkelte kombinasjoner av poltall, karakteristikk, In og IΔn finnes bare i deler av en serie.

| Serie og produsentgrunnlag | AC-profiler | Hva følger artikkelen? |
|---|---:|---|
| ABB [S200 og S200 M](https://library.e.abb.com/public/c874b174d67c4892b7d28f5b94aa48b9/B_ELSB_Cat_2022_01_MCBs.pdf#page=7) | 233 | S201, S202, S203 og S202M–S204M. B, C eller D. S202-B4 har standardprøver uten eget termisk kurvebånd. |
| Siemens [SENTRON 5SL6](https://cache.industry.siemens.com/dl/files/792/45302792/att_1130773/v1/MAN_L1V30914799-01_en_en-US.pdf#page=69) | 96 | B eller C, 1–4 poler. Ingen innstillinger for kommunikasjon eller måling i disse profilene. |
| Schneider Electric Acti9 [iC60N/H/L](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=8) og [C120N/H](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=18) | 531 | 435 iC60 og 96 C120. B, C eller D. For iC60L omfatter utvalget B og C. Den magnetiske terskeltoleransen er fast. |
| Eaton [FAZ-C](https://www.eaton.com/content/dam/eaton/products/low-voltage-power-distribution-controls-systems/Eaton%20EA%20Low%20Voltage%20Final%20Distribution%20Catalogue.pdf#page=51) | 48 | Fast C, 2–4 poler. 42 artikler fra EA-katalogen og seks europeiske artikler i [selektivitetstabellen](https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/circuit-breakers/faz-xeffect-miniature-circuit-breaker/eaton-xeffect-faz-mcb-catalog-ca003028de-de-de.pdf#page=34). |
| Schneider Electric [Acti9 iID](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=34) | 95 | Jordfeilbryter. Type AC, A eller SI, IΔn 30, 100, 300 eller 500 mA. Selektiv S er en egen variant. Separat overstrømsvern kreves. |
| Schneider Electric [Acti9 iDPN N/H Vigi](https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=42) | 58 | Jordfeilautomat 1P+N, B eller C og 30 mA. Jordfeilprøvene og overstrømsegenskapene behandles hver for seg. |
| ABB [DS203NC og DS203NC L](https://search.abb.com/library/Download.aspx?DocumentID=2CSC423030B0201&LanguageCode=en&DocumentPartId=&Action=Launch#page=12) | 176 | Jordfeilautomat 3P+N, B, C eller K. IΔn 30, 100 eller 300 mA. Type og følsomhet er registrert. Separate numeriske tidsprøver for jordfeil mangler i profilene. |

## Avgrensning og kontroll

Gjennomgangen 12. desember 2026 omfattet alle AC-profilene i den medfølgende katalogen. For de 19 justerbare profilene ble programmets innstillingsvalg sammenholdt med produsentkildene. Hvert valg ble prøvd enkeltvis i innstillingsmodellen med øvrige verdier satt til prøveinnstillinger. Testen omfatter ikke alle kombinasjoner. For faste vern er produktfamilier og varianttabeller undersøkt. En full kontroll av monteringsanvisningen for hvert artikkelnummer gjenstår.

I tillegg finnes 24 faste [Eaton FAZ-C-DC](https://www.eaton.com/content/dam/eaton/products/low-voltage-power-distribution-controls-systems/Eaton%20EA%20Low%20Voltage%20Final%20Distribution%20Catalogue.pdf#page=67) og 75 kanalprofiler for [elektroniske 24 V-vern](elektroniske-vern.md). Se egne veiledninger for [ABB EPD24](abb-epd24-innstillinger.md) og [Phoenix Contact CBM og CBMC](phoenix-innstillinger.md). De 65 [IEC-referansene](iec-referanser.md) holdes utenfor produsenttallene. Synkroniserte kataloger og lokale profiler kan avvike.

[Datadekning per familie](verndekning.md) · [Dokumentasjon av total brytetid](total-brytetid-kilder.md) · [Lysbuestudie per artikkel](lysbue-verndekning.md)
