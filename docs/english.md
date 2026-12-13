# Voltverk for Windows

Draw a single-line diagram, size cables and check how a protective device responds to a fault. Voltverk is open-source software for AC and DC distribution networks. Choose English on the welcome screen. English, Swedish, Danish and German are drafts. Some dialogs, engineering messages and reports still use Norwegian. You can try the included examples without an account or an internet connection.

**[Download Voltverk 2026.12.7 for Windows x64](https://github.com/alexanderpett/Voltverk/releases/download/v2026.12.7/Voltverk-2026.12.7-Windows-x64.zip)** · [Release notes and SHA-256](https://github.com/alexanderpett/Voltverk/releases/tag/v2026.12.7) · [Contribute manufacturer data](manufacturers.md)

This is an early release. Work on copies and verify engineering inputs and results independently before making design or safety decisions.

![Single-line diagram of a motor control board](bilder/symbolbibliotek.png)

[Improve a translation on GitHub](../locales/README.md) by editing one spreadsheet column.

## Project defaults

![Welcome screen with editable language, region, standard and supply](bilder/first-launch.png)

Norway suggests NEK 400 with IEC 60364 and a 230 V IT system. Other regions suggest IEC 60364 and 400 V TN-S. Check the supply, frequency and national rules before use. Units are metric. A language change leaves existing project data and the design basis intact.

## Try a motor feeder

1. Extract the entire ZIP file and launch **Voltverk.exe** from the **Voltverk** folder. Choose your language, region and defaults for new projects. Revisit **File → Settings** any time. Restart to apply a changed language.
2. Choose **File → Open calculation example… → Motortavle.voltverk** to open the sample board.
3. Pick **Vedlikehold av pumpe** in the operating scenario menu. Press **F5** to recalculate and see which contactor opens.
4. Double-click a cable to inspect the installation method, current-carrying capacity and voltage drop. Select **Cancel** to discard edits.

## Check a project energy limit

Open **Lysbuestudie-8-cal.voltverk**. Choose **Incident energy** above the drawing. In the example, field B exceeds the 8 cal/cm² project limit. Switch to **Felt B frakoblet** to take that field offline. Choose **All scenarios** to include the other scenarios again.

![Incident energy at two work locations](bilder/lysbuevisning.png)

[Report an issue using synthetic data](https://github.com/alexanderpett/Voltverk/issues/new/choose) · [Browse the protection library](https://github.com/alexanderpett/Voltverk/tree/verndata) · [Back to the project](../README.md)
