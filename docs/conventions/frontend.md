# Frontend conventions

Code rules for the web client: views, templates, styles and scripts.

## Components

- Use the Odoo components and Bootstrap version bundled with the project's pinned Odoo source. Check that source when the documentation targets another Owl version.
- Mount portal Owl components through Odoo's `public_components` registry and `owl-component` elements. Keep adapters limited to form values and domain data; keyboard navigation, dropdown positioning and selection belong to Odoo's component.
- Keep native form fields as a fallback when enhancing a server-rendered form. Selecting a catalog filter changes its form value; the Search action submits the combined filters.
- Share control styles through `sol_theme` rather than recreating them in each portal page. Preserve URL navigation, form submission, preview-before-upload and access rules when reusing a component.
- Style a component's outer control without boxing its internal search input or adding another caret. Keep Odoo's popup layout and internal decorations.

## Icons

- **Odoo icon names.** A button's `icon` and an `<i class="oi" data-icon="…">` take a Material Symbols name of Odoo's icon font, such as `history` or `lock_open`. A Font Awesome name such as `fa-history` is not in that font and shows as stray characters beside the icon.

## Related documents

- [UX and UI](ux-ui.md)
- [Styling](styling.md)
