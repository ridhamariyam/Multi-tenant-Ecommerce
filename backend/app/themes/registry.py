"""The template registry: every template the platform offers, in one place.

`in_gallery` decides whether merchants see it in their template picker;
an operator can assign any registered template to any brand regardless
(POST /platform/brands/{id}/template). Which plans may pick a template is the
plan feature theme_templates_all (Classic is open to every plan).

Adding a template: docs/adding-a-template.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.themes.constants import CLASSIC, GALLERY, LOOM, PULSE, RIVE, SOL, SWELL, TEMPLATES


@dataclass(frozen=True)
class TemplateInfo:
    key: str
    name: str
    description: str
    # Shown in the merchant's template picker.
    in_gallery: bool
    # Every plan may use it (otherwise it needs theme_templates_all).
    every_plan: bool


REGISTRY: dict[str, TemplateInfo] = {
    CLASSIC: TemplateInfo(
        key=CLASSIC,
        name="Default",
        description=(
            "Streetwear store look: full-width banner, category cards, "
            "product carousels and a banner grid."
        ),
        in_gallery=True,
        every_plan=True,
    ),
    PULSE: TemplateInfo(
        key=PULSE,
        name="Pulse",
        description="Bold and product-led: short banner, category chips and product rails first.",
        in_gallery=True,
        every_plan=False,
    ),
    SOL: TemplateInfo(
        key=SOL,
        name="Sol",
        description="Fresh and bright: two photos side by side, a big welcome line, tall category panels and bold colour blocks.",
        in_gallery=True,
        every_plan=False,
    ),
    LOOM: TemplateInfo(
        key=LOOM,
        name="Loom",
        description="Calm and crafted: full-width banners one after another, your story, category tiles and best-seller rows.",
        in_gallery=True,
        every_plan=False,
    ),
    GALLERY: TemplateInfo(
        key=GALLERY,
        name="Gallery",
        description="Editorial and quiet: large photos with short headlines, plenty of white space and a light touch on products.",
        in_gallery=True,
        every_plan=False,
    ),
    RIVE: TemplateInfo(
        key=RIVE,
        name="Rive",
        description="Soft and elegant: cream tones, serif headings, a gentle slideshow and a neat product grid.",
        in_gallery=True,
        every_plan=False,
    ),
    SWELL: TemplateInfo(
        key=SWELL,
        name="Swell",
        description="Loud and playful: one hero product, big numbers, a scrolling text band and chunky blocks of colour.",
        in_gallery=True,
        every_plan=False,
    ),
}

assert set(REGISTRY) == set(TEMPLATES), "Every template needs a registry entry (and the other way round)"


def gallery() -> list[TemplateInfo]:
    return [info for info in REGISTRY.values() if info.in_gallery]
