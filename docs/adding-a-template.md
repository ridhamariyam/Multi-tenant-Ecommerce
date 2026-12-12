# Adding a store template

Templates are added one at a time, when a Growth or Pro client picks a design
from the gallery. A template is **data plus, at most, a few new section
components**. Every template runs on one engine, so products, cart, checkout,
accounts and the theme history work the same in all of them.

Today's templates are **Classic** (the default, every plan, and Basic's only
template), and for Pro (theme_templates_all): **Pulse**, **Sol**, **Loom**,
**Gallery**, **Rive** and **Swell**. Section types beyond the originals:
`marquee` (scrolling text band) and `stats` (big numbers); the hero has
`layout` slider/split/stacked and the category grid a `panels` style.

## What a template is

| Piece | Where | What it holds |
|---|---|---|
| Registry entry | `backend/app/themes/registry.py` | Key, name, description. `in_gallery` controls whether merchants can see it. `every_plan` controls whether Basic may use it. |
| Preset | `backend/app/themes/presets.py` | The starting `ThemeDocument`: design tokens (colours, fonts, radius, spacing) and the ordered list of sections with their settings. |
| Storefront copy of the preset | `storefront-frontend/src/lib/storefront/themeFallback.ts` | An exact copy of the preset. It is used only when the API sends no theme. |
| Look | `storefront-frontend/src/components/theme/Theme.module.css` | Classic is the base style. A template overrides it under `:global(body[data-template='<key>'])`. |
| New section types (optional) | `backend/app/themes/schemas.py`, `storefront-frontend/src/types/theme.ts`, `storefront-frontend/src/components/theme/ThemeHome.tsx` | A settings model, the matching TypeScript type, and a renderer in `SECTIONS`. |

The brand's own colours (Customise store) always win over the template's
accent and surface colours (`storefront-frontend/src/lib/storefront/theme.ts`).
Design the template so it still looks right with any brand colour.

## Steps

1. **Name it.** Pick a short lowercase key (for example `kasavu`) and an
   original display name. Don't reuse the names, markup, CSS, copy or images of
   another company's theme or website. Everything must be our own work.

2. **Backend constants.** Add the key to `TEMPLATES` in
   `backend/app/themes/constants.py`. Also add it to `LEGACY_THEMES`, mapped to
   itself.

3. **Registry.** Add a `TemplateInfo` to `REGISTRY` in
   `backend/app/themes/registry.py`. Start with `in_gallery=False`: operators
   can assign it to a brand straight away, but merchants don't see it yet.
   Set `every_plan=False` unless Basic should get it too. An import-time
   assertion fails if `TEMPLATES` and `REGISTRY` don't match.

4. **Preset.** Add the starting document to `PRESETS` in
   `backend/app/themes/presets.py`. Reuse existing section types where you
   can (`hero_slider`, `category_grid`, `product_rail`, `lookbook`,
   `promo_banner`, `testimonials`, `instagram`, `trust_badges`, `rich_text`).
   Fonts must come from `FONTS` in `constants.py`. Include a `lookbook`
   section; it shows nothing on Basic (no lookbooks there) and the brand's
   looks from Growth up.

5. **Migration.** The database only accepts known template names
   (`store_themes.template_valid` and `store_theme_versions.template_valid`).
   Add a migration that widens both check constraints, with a downgrade that
   narrows them again. Keep a single Alembic head. Check the migration on a
   throwaway Postgres: upgrade, `alembic check`, downgrade, upgrade.

6. **Storefront.** Add the key to `ThemeTemplate` in
   `storefront-frontend/src/types/theme.ts`, and copy the preset into
   `themeFallback.ts` exactly as the API stores it (run
   `ThemeDocument.model_validate(preset(key)).model_dump(mode="json")`).
   Then add the template's look to `Theme.module.css` under
   `body[data-template='<key>']`. Use the `--t-*` variables (accent, surface,
   text, fonts, radius), not fixed colours, so brand colours still apply.

7. **A new section type (only if needed).** Add a settings model and a
   section class to `schemas.py` (and to the `Section` union and
   `SECTION_SETTINGS`). Add the TypeScript type to `types/theme.ts`, and add a
   renderer to `SECTIONS` in `ThemeHome.tsx`. If the section shows store
   content, load that content in `lib/storefront/home.ts` only when the
   section is enabled. A section with nothing to show must render nothing,
   never an empty box. Adding a section type to an existing schema doesn't
   need a schema version bump. Removing or renaming one does.

8. **Tests.** Extend `backend/tests/brands/test_store_theme.py` and
   `test_theme_plan.py`: the preset validates, the operator can assign the
   template, and plans without `theme_templates_all` can't switch to it
   (unless `every_plan`). Run the theme, brands and CMS test folders, the
   storefront type-check and lint, and both builds.

9. **Try it on the client's brand.** Assign it as an operator: Platform admin
   → Brands → the brand's **Template** picker (or
   `POST /platform/admin/brands/{id}/template`). This publishes the preset as a
   new theme version, so the brand can restore its old look from the history.
   To preview locally without touching data, run
   `DEV_THEME_OVERRIDE=<key> npm run dev` in `storefront-frontend`.

10. **Open it to merchants.** When the template is ready for everyone on
    Growth/Pro, set `in_gallery=True`. It then shows up in Store & branding →
    Template.

## Rules that don't change

- `/storefront/resolve` is never cached. A template change shows up on the
  next page load.
- A downgraded store keeps the template it has. Only switching to another one
  is locked (`ThemeService._allow_template`).
- Retiring a template follows the `e2a4c6e8f0b1` pattern. Move its stores to
  another template in a migration, keep its old versions in history, and list
  it in `RETIRED_TEMPLATES`. Never delete a store's theme history.
