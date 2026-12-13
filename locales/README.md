# Help translate Voltverk

You can fix a word directly on GitHub. No programming, installation or electrical project files are needed. Norwegian Bokmål is the source language. The other languages are drafts. Start with one small correction.

| Language | Dictionary | Edit on GitHub |
| --- | --- | --- |
| English | [en.csv](en.csv) | [Edit English](https://github.com/alexanderpett/Voltverk/edit/main/locales/en.csv) |
| Svenska | [sv.csv](sv.csv) | [Ändra svenska](https://github.com/alexanderpett/Voltverk/edit/main/locales/sv.csv) |
| Dansk | [da.csv](da.csv) | [Ret dansk](https://github.com/alexanderpett/Voltverk/edit/main/locales/da.csv) |
| Deutsch | [de.csv](de.csv) | [Deutsch bearbeiten](https://github.com/alexanderpett/Voltverk/edit/main/locales/de.csv) |

## Send a correction

1. Sign in to GitHub. Follow the edit link for your language. Choose **Fork this repository** if asked. You can also open a dictionary above and click the pencil.
2. Find the phrase. Edit only the second column. In the English row `Åpne prosjekt…;Open project…` the part to edit is `Open project…`. Keep the first column, header, units and names in braces such as `{count}` unchanged. You may move a placeholder within the sentence.
3. Choose **Commit changes**. Describe the screen and the improvement. Choose a new branch if offered, then **Propose changes** and **Create pull request**. GitHub will check the files. Use only synthetic examples.
4. If a phrase is missing, open a [translation issue](https://github.com/alexanderpett/Voltverk/issues/new) with the screen, original text and suggested wording. For Norwegian corrections or a new language, use the same route so the keys can be updated together.

## Prefer a spreadsheet?

Open the file as UTF-8, choose semicolon as separator and import both columns as **text**. Save as UTF-8 CSV with the same two columns. Keep any double quotes around text containing a semicolon. Upload the corrected file under its original name to your fork and open a pull request.

## Norsk bokmål

Velg språket i tabellen og rett oversettelsen i andre kolonne. Behold norsk tekst i første kolonne og ord i klammeparenteser. Velg **Commit changes**, deretter **Create pull request**. Beskriv hvor i programmet teksten vises. Ved manglende eller feil norsk tekst kan du [melde fra her](https://github.com/alexanderpett/Voltverk/issues/new).

## What the files control

These files change display text in the startup screen, settings, ribbon, drawing tools and selected dialogs. A missing translation falls back to Norwegian. Project text, identifiers, units and calculations do not change with the display language. Some detailed reports, messages and engineering windows are still in Norwegian. A language or country selection does not establish compliance with local rules.

Maintainers can run `python -m unittest discover -s tests -p test_localization.py`. The tests check for missing rows, duplicate keys, empty values and changed placeholders. Every translation is loaded locally.
