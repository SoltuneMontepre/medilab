# Translation and menu conventions

## Languages

- Installing or upgrading `sol_laboratory` installs English and Vietnamese with Odoo's languages, which loads Odoo's own Vietnamese translations and each module's `i18n/vi.po`. Another language is installed from Odoo's settings, with no code change.
- Every string a user sees is written in English in the source and translated to Vietnamese in the module's `i18n/vi.po`. The source language is never Vietnamese.
- Vietnamese terms for domain concepts come from the [glossaries](../glossaries.md). Do not translate a glossary term differently in a module.
- A change to a user-facing string updates `i18n/vi.po` in the same change. Regenerate the template with `odoo i18n export -d <db> -o <module>/i18n/<module>.pot <module>` inside the Odoo container, then fill in the Vietnamese `msgstr`. Odoo reads `i18n/vi.po` merged with the template: the template's `#:` references replace those of `vi.po`, an entry the template lacks is dropped, and a record or view translation applies only to the references listed. A string reused by a new field, selection value or view therefore needs its new reference in the template as well as in `vi.po`.
- `TestTranslations` in `sol_laboratory` reads the `i18n/vi.po` of each installed `sol_` module merged with its template, as Odoo does, lists every user-facing string that has no Vietnamese at one of its places, and fails. A place is the field, selection value, record or view the string is on; for a string in Python or JavaScript code it is `odoo-python` or `odoo-javascript`, the mark the template's entry needs next to a `code:` reference. It runs with `task test:core`, so a missing translation or reference fails CI.
- A view string or a field value of an Odoo module that Odoo does not translate to Vietnamese is translated in `i18n_extra/vi.po` of the `sol_` module that depends on that Odoo module: `sol_laboratory` for `web`, `portal`, `auth_signup`, `calendar` and `hr_calendar`, `sol_commerce` for `account`, `payment` and `sale`. Odoo loads it with the module; each entry names the Odoo view, record or selection value it translates. Strings in Odoo's Python take translations only from their own module, so they cannot be translated this way. Nor can a string Odoo already translates: the translation Odoo loads first is kept. A record value Odoo prints in place of such a string, such as Vietnam's tax ID label, is set in the `sol_` module's data and translated in its `i18n/vi.po`.
- A string of Odoo's JavaScript or web templates that Odoo does not translate to Vietnamese is named in `sol_theme/static/src/js/odoo_translations.js` and translated in `sol_theme`'s `i18n/vi.po`. The back office and the portal use it when Odoo's own module has no translation for the string; `sol_theme` adds itself to the modules whose translations the portal loads.
- An upgrade keeps the Vietnamese a record or view already has, so a changed `msgstr` is not loaded by the upgrade alone. The module's post-migrate script passes the records the changed entries name to `reload_vietnamese` in `sol_laboratory/services/translations.py`, which drops their Vietnamese so the upgrade loads it again from `vi.po`.
- Check a translation by upgrading the module and switching your language to Vietnamese in your preferences.
- Text the system keeps as it was when written, such as the warnings a result was sent with or the role and level a signature was given at, is kept in every installed language in a translated field, so each reader reads their own.
- Text the system writes that people may also edit, such as a task's name and note or a sample named after its sample type, is a `WrittenChar` or `WrittenText` field of `sol_laboratory`: the system writes it in every installed language, and a person's edit replaces every language. A task the system names after a document's values, such as a payment's amount, is renamed when those values change.
- E-mails and reports are rendered in the recipient's language, as Odoo does: a template without a language uses its main recipient's contact language. A report sets `t-lang` to the customer's contact language.
- Amounts in words are the one Vietnamese source. The `num2words` of Odoo's image reads no currency in Vietnamese, so `res.currency.amount_to_text` in `sol_laboratory` writes a Vietnamese amount itself: `num2words` reads each group of three digits, and the code adds the scales, the zero hundreds and tens of later groups, "đồng" for VND and "và" before the subunits. It runs only for Vietnamese, so those words are not translated; every other language keeps Odoo's wording.

## Menus

- A MediLab module adds its menus to the apps [Module boundaries](../business/module-boundaries.md#menus) lists and keeps the Odoo apps' own menus. Master data goes in the Master Data app, and analysis under the Reporting menu of the app it is about and again in the Reports app, under the group of its area. An area no Odoo app holds, such as the laboratory's testing work, is its own app in the app launcher.
- An app is added only when it has at least one working menu item; Odoo hides root menus that have no action.
- Menu names reuse the glossary names. A new app or item with a domain term adds that term to the glossaries.

## Related documents

- [Glossaries](../glossaries.md)
