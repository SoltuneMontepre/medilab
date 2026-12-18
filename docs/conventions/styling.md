# Styling conventions

How screens look, so the same meaning always has the same look.

## Colors carry meaning

Buttons, status badges and list rows take their color from what they mean. The colors are the theme tokens in `sol_theme/static/src/scss/tokens.scss`, which `odoo_variables.scss` maps onto Odoo's theme colors, so views use the Odoo classes and stylesheets use the tokens; neither repeats a color code.

`sol_theme` is optional, so the stylesheets of the other modules get the tokens from `sol_laboratory/static/src/system/token_defaults.scss` when it is not installed. That file gives each token they use a value in Odoo's own look with `!default`, and `sol_theme` sets its own values first. A token a stylesheet starts to use gets its default in the same change; `test_theme_token_defaults.py` fails when one is missing.

| Meaning                                   | Color  | Token                     | Buttons                                              | Statuses and rows                                                  |
| ----------------------------------------- | ------ | ------------------------- | ---------------------------------------------------- | ------------------------------------------------------------------ |
| Destroys, stops or refuses                | Red    | `$ml-danger`              | `btn-danger`: cancel, delete, reject, release a lock | `decoration-danger`: cancelled, rejected, failed, overdue          |
| Accepts or finishes                       | Green  | `$ml-success`             | `btn-success`: accept, approve, confirm, mark done   | `decoration-success`: done, approved, signed, sent                 |
| Waits for someone or something            | Yellow | `$ml-warning`             | none                                                 | `decoration-warning`: open in a queue, pending, waiting to sign    |
| Moves the work forward                    | Blue   | `$ml-primary`, `$ml-accent` | `btn-primary`: claim, start, send for approval     | `decoration-info`: assigned, in progress, scheduled                |
| Anything else                             | Grey   | `$ml-text-muted`          | `btn-secondary`                                      | `decoration-muted`: archived, finished rows in a list of open work |

- The button that confirms a dialog is green, and the button that closes it without saving is grey.
- A destructive action never takes the green or blue of an accepting one, even when it is the main action of the screen.
- A color is never the only sign: the label or the status text says the same thing.
- An action looks like a button, with its fill and border, in lists too; a link only opens another record or page.
- Controls take `$ml-border-control` for their outline, which meets 3:1 on white; `$ml-border` is only for dividers and cards.
- Sizes, letter spacing, line heights, focus ring and icons come from the `$ml-font-size-*`, `$ml-letter-spacing-*`, `$ml-line-height-*`, `$ml-focus-ring` and `$ml-icon-*` tokens.
- Input and button sizes use the shared `$ml-control-*` tokens. Choose Bootstrap's normal, small or large control classes; a page does not set another control height or font size.
- Input focus uses the primary border and a one-pixel inset ring, so it remains visible without adding a halo outside the control. Invalid inputs use the same treatment in red.
- Related-record buttons share the normal control height, small icons and spacing between buttons. Their labels precede the count or amount; Odoo handles the overflow menu.
- Grouped lists align the group name, record count and totals vertically. Compact group controls keep collapsed rows at the normal group height; source keys and URLs can be optional columns when the review value is the primary content.
- Menu gutters and item spacing use the shared `$ml-menu-*` tokens. Button text and icons are vertically centred. Selection indicators have their own space inside the highlighted row.
- Navigation dropdowns, including overflow entries and nested groups, share the outlined related-record button style: a dark text label without a leading icon, white surface and pale hover or current-page highlight. Leave space between entries and wrap long labels. Mobile navigation keeps the same appearance with larger touch targets. Account actions and presence choices use the same outlined rows; retain status dots, keep the selection check inside the row and leave a gap between nested menus.
- Filter, group-by, sort and column menus use the same outlined rows without decorative icons. Keep native selection checks, column checkboxes and sort-direction arrows inside the row, with reserved space; long labels wrap instead of clipping.
- Record action menus use the outlined rows. Dropdowns opened from fields in forms and dialogs retain their component's original option styling: autocomplete and Odoo SelectMenu choices stay flat, without individual button outlines. The popup has one outer border in the field's focus colour. Keep the search input unboxed and preserve disabled choices and selection behavior.
- Search facets use one pale surface with a single outline. Their label has no separate colour block; text and the remove button are vertically centred, and facets can wrap within the search field.
- Hovered and selected menu items use dark text on a pale background. Keep the colour of semantic icons and use a checkmark or weight to distinguish selection; do not put blue text on a blue highlight.
- A flag that only one line of a list can have is a checkbox that clears the others when ticked, not a toggle.
- `sol_theme` overrides Odoo and Bootstrap styles that are set with `!important` or with more specific selectors, so its stylesheets use `!important` where an override needs it. SonarQube ignores its rule S9423 (`!important`) for `sol_theme/static/src/scss/`, set in `sonar-project.properties`.

## Corner radii

The back office and portals use two rectangular corner radii, including hover, focus, selected and disabled states:

| Element | Token | Radius |
| --- | --- | --- |
| Buttons of every size, inputs, selects, search fields, menu options and tab highlights | `$ml-radius-control` | 6 px |
| Cards, grouped sections, tables, dropdown containers, popovers, dialogs, notifications and login panels | `$ml-radius-surface` | 10 px |

Keep existing circular avatars, status dots and pill badges. Joined controls keep square internal corners; an inset border follows its container's radius minus the border width. Chart markers and brand artwork retain their geometry. Radius changes do not change layout, spacing, colours or the number of frames. Use these tokens and Odoo's mapped variables instead of adding a page-specific radius.

## Customer portal

The customer and subcontractor portals, including the catalog, cart, orders, support, account, notifications and dispatches, look like the back office, so customers, subcontractors and staff see one product.

- **Same variables.** Both bundles load `component_variables.scss` for Bootstrap controls and `components.scss` for shared control, focus, menu and tab rules. `sol_theme` adds Odoo's `web/static/src/scss/bootstrap_overridden.scss` to `web._assets_frontend_helpers`, so the colours, text, links, borders, radii and fonts that `odoo_variables.scss` sets reach both. `frontend_variables.scss` holds the portal's white page, table spacing and header variables.
- **Page surfaces.** Portal pages with the shared navigation use `$ml-bg` behind white cards, with the same border, radius, heading spacing and table padding on the home dashboard, catalog, orders, support and account. Support lists, request forms and conversations sit inside cards; profiles, addresses, contacts, settings and notifications use the same surface. Address cards fit the available width, and notification settings keep their table usable on small screens. The `/my` and `/my/home` aliases use the same layout.
- **Header.** The header is the back office's navbar: `bg-primary`, its links in `$ml-text-on-primary`, and the current section underlined in `$ml-accent-light`.
- **Components.** Reuse Odoo's Owl components and Bootstrap controls before writing another implementation. Searchable catalog filters use Odoo's `SelectMenu`; their adapter supplies sample hierarchy and the native form value. Account links use Bootstrap `nav-pills` on a white surface while retaining their own URLs. Portal breadcrumbs name their link back to the account home. Bootstrap dropdowns and dialogs share the menu and modal styles. Buttons take the colours of `$o-btns-bs-override`, and `buttons.scss` and `modals.scss` load in both bundles. Page styles hold layout and domain-specific content.
- **States.** Equivalent controls use the same borders, typography, sizes, focus, hover, invalid and disabled states on both sides. Shared rules may normalize a back-office override that conflicts with these conventions.
- **Conversations.** The portal's isolated chatter stylesheet loads the shared controls and `composer.scss`, so its message box has the same spacing, focus and button styles as the back office.
- **No other palette.** Odoo colours the portal's links and primary buttons with the company's e-mail colours; `sol_theme` removes them, so the theme's colours apply.

## Medilab Mobile

[Medilab Mobile](../functional/laboratory_module/applications/medilab-mobile.md) looks like the web, so a person sees one product on both.

- **Tokens.** `src/applications/medilab-mobile/src/theme.ts` holds the tokens of `tokens.scss` under the same names in camel case, such as `$ml-primary-light` as `colors.primaryLight`. A token changed on the web is changed there in the same change. Screens take colours, sizes and radii from `theme.ts` and never repeat a colour code.
- **Colors by meaning.** The table above applies to the phone: a button's `tone` is `primary`, `success`, `danger` or `secondary`, and a status badge's `tone` is `info`, `success`, `warning`, `danger` or `muted`, for the same meanings as the web's `btn-*` and `decoration-*`.
- **Icons.** The phone uses Material Design Icons, the set the web names `mdi:<name>`, through `MaterialCommunityIcons` of `@expo/vector-icons`, so an action keeps the same icon on the web and the phone.
- **Light only.** The app has the web's light theme and no dark theme.
- **Brand.** The app icon, the splash screen and the sign-in screen show the MediLab mark of `sol_theme/static/src/img/medilab.svg`. The splash screen and the navbar take `$ml-primary`.

## Medilab Sync

[Medilab Sync](../functional/laboratory_module/applications/medilab-sync.md) shows the web's logo, so a person recognises it as MediLab on the desktop.

- **Brand.** The installer, the taskbar and tray, the window and the Windows Store tiles show the MediLab mark of `sol_theme/static/src/img/medilab.svg`. `public/app-icon.svg` and `src-tauri/icons/logo.svg` are copies of it, and every icon in `src-tauri/icons/` is generated from it with `bunx tauri icon`; a test fails when the copies differ from the web's mark. A change to the mark regenerates them in the same change.

## Related documents

- [UX and UI](ux-ui.md)
- [Translation and menus](translation.md)
- [Module structure](module_structure.md)
