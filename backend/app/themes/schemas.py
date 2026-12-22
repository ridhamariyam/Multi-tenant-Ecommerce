"""A store's theme as data: design tokens plus an ordered list of typed sections.

The storefront mirrors these types in src/types/theme.ts. Every document the
API stores has passed ThemeDocument, so the storefront can trust its shape.
Settings are closed (extra keys are refused) so a typo can't slip through.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.themes.constants import FONTS, MAX_SECTIONS, RADII, SCHEMA_VERSION, SPACINGS, TEMPLATES

Template = Literal[TEMPLATES]  # type: ignore[valid-type]
Font = Literal[FONTS]  # type: ignore[valid-type]
Radius = Literal[RADII]  # type: ignore[valid-type]
Spacing = Literal[SPACINGS]  # type: ignore[valid-type]
Hex = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
# A path on the store ("/products?sort=newest") or an https link; never "//host" or javascript:.
Link = Annotated[str, StringConstraints(pattern=r"^(/([^/\s]\S*)?|https://\S+)$", max_length=500)]
Title = Annotated[str, StringConstraints(min_length=1, max_length=80, strip_whitespace=True)]
Text = Annotated[str, StringConstraints(max_length=200, strip_whitespace=True)]
SectionId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")]


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Colors(_Closed):
    background: Hex
    surface: Hex
    text: Hex
    muted: Hex
    accent: Hex


class Fonts(_Closed):
    heading: Font
    body: Font


class Tokens(_Closed):
    """The template's design tokens. Brand colours (primary/secondary) stay on the store."""

    colors: Colors
    fonts: Fonts
    radius: Radius
    spacing: Spacing


# --- Section settings, one model per section type ---------------------------------
# Content a merchant already manages elsewhere (banners, categories, products,
# looks, reviews, the Instagram link) is read live; settings only say how to show it.


class HeroSliderSettings(_Closed):
    """The store's homepage banners (Customise store), as a slider.

    With no banners yet it shows the store's name and tagline over the accent colour.
    """

    height: Literal["short", "tall"] = "tall"
    autoplay: bool = True
    button_label: Title = "Shop now"
    # slider: one banner at a time; split: the first two side by side;
    # stacked: every banner full width, one under the other.
    layout: Literal["slider", "split", "stacked"] = "slider"


class CategoryGridSettings(_Closed):
    title: Title = "Shop by category"
    style: Literal["tiles", "circles", "panels"] = "tiles"  # panels: tall photos, label on a button
    limit: int = Field(default=6, ge=2, le=12)


class ProductRailSettings(_Closed):
    title: Title
    source: Literal["featured", "newest"] = "featured"
    layout: Literal["grid", "carousel"] = "grid"
    limit: int = Field(default=8, ge=2, le=24)
    link: Link | None = "/products"


class LookbookSettings(_Closed):
    """Lookbooks were removed (22 Dec 2026): kept so designs saved with this section still open. Draws nothing."""

    title: Title = "Shop the look"
    limit: int = Field(default=3, ge=1, le=12)


class PromoBannerSettings(_Closed):
    title: Title
    text: Text | None = None  # "{store}" in the title or text becomes the store's name
    button_label: Title = "Shop now"
    link: Link = "/products"


class TestimonialsSettings(_Closed):
    """Shoppers' own words: approved four- and five-star reviews. Hidden while there are none."""

    title: Title = "What our customers say"
    limit: int = Field(default=3, ge=1, le=6)


class InstagramSettings(_Closed):
    """A link to the store's Instagram (site settings). Hidden while none is set."""

    title: Title = "Follow us on Instagram"
    text: Text | None = "New arrivals and styling ideas, every week."


class TrustItem(_Closed):
    icon: Literal["cod", "secure", "shipping", "whatsapp", "exchange", "quality"]
    title: Title
    text: Text | None = None


def _default_trust() -> list[TrustItem]:
    return [
        TrustItem(icon="cod", title="Cash on delivery", text="Pay when your order arrives"),
        TrustItem(icon="secure", title="Secure checkout", text="Your details stay private"),
        TrustItem(icon="shipping", title="Ships across India", text="Tracked to your door"),
        TrustItem(icon="whatsapp", title="Help on WhatsApp", text="Talk to the store directly"),
    ]


class TrustBadgesSettings(_Closed):
    items: list[TrustItem] = Field(default_factory=_default_trust, min_length=1, max_length=4)


class RichTextSettings(_Closed):
    title: Title | None = None
    text: Annotated[str, StringConstraints(max_length=1000, strip_whitespace=True)] | None = None
    # With no text: the store's description.
    use_store_description: bool = True


class MarqueeSettings(_Closed):
    """A band of text that scrolls sideways (still for anyone who asks for reduced motion)."""

    text: Text = "Free shipping across India · Cash on delivery · Easy exchanges"


class StatItem(_Closed):
    value: Annotated[str, StringConstraints(min_length=1, max_length=12, strip_whitespace=True)]
    label: Annotated[str, StringConstraints(min_length=1, max_length=60, strip_whitespace=True)]


def _default_stats() -> list[StatItem]:
    return [
        StatItem(value="100%", label="Made in India"),
        StatItem(value="7 days", label="Easy exchanges"),
        StatItem(value="COD", label="Pay on delivery"),
    ]


class StatsSettings(_Closed):
    """Big numbers with a short label under each."""

    items: list[StatItem] = Field(default_factory=_default_stats, min_length=1, max_length=4)


class _SectionBase(_Closed):
    id: SectionId
    enabled: bool = True


class HeroSliderSection(_SectionBase):
    type: Literal["hero_slider"]
    settings: HeroSliderSettings = Field(default_factory=HeroSliderSettings)


class CategoryGridSection(_SectionBase):
    type: Literal["category_grid"]
    settings: CategoryGridSettings = Field(default_factory=CategoryGridSettings)


class ProductRailSection(_SectionBase):
    type: Literal["product_rail"]
    settings: ProductRailSettings


class LookbookSection(_SectionBase):
    type: Literal["lookbook"]
    settings: LookbookSettings = Field(default_factory=LookbookSettings)


class PromoBannerSection(_SectionBase):
    type: Literal["promo_banner"]
    settings: PromoBannerSettings


class TestimonialsSection(_SectionBase):
    type: Literal["testimonials"]
    settings: TestimonialsSettings = Field(default_factory=TestimonialsSettings)


class InstagramSection(_SectionBase):
    type: Literal["instagram"]
    settings: InstagramSettings = Field(default_factory=InstagramSettings)


class TrustBadgesSection(_SectionBase):
    type: Literal["trust_badges"]
    settings: TrustBadgesSettings = Field(default_factory=TrustBadgesSettings)


class RichTextSection(_SectionBase):
    type: Literal["rich_text"]
    settings: RichTextSettings = Field(default_factory=RichTextSettings)


class MarqueeSection(_SectionBase):
    type: Literal["marquee"]
    settings: MarqueeSettings = Field(default_factory=MarqueeSettings)


class StatsSection(_SectionBase):
    type: Literal["stats"]
    settings: StatsSettings = Field(default_factory=StatsSettings)


SECTION_SETTINGS: dict[str, type[BaseModel]] = {
    "hero_slider": HeroSliderSettings,
    "category_grid": CategoryGridSettings,
    "product_rail": ProductRailSettings,
    "lookbook": LookbookSettings,
    "promo_banner": PromoBannerSettings,
    "testimonials": TestimonialsSettings,
    "instagram": InstagramSettings,
    "trust_badges": TrustBadgesSettings,
    "rich_text": RichTextSettings,
    "marquee": MarqueeSettings,
    "stats": StatsSettings,
}
SECTION_TYPES = tuple(SECTION_SETTINGS)
Section = Annotated[
    Union[
        HeroSliderSection, CategoryGridSection, ProductRailSection, LookbookSection, PromoBannerSection,
        TestimonialsSection, InstagramSection, TrustBadgesSection, RichTextSection, MarqueeSection, StatsSection,
    ],
    Field(discriminator="type"),
]  # fmt: skip


class ThemeDocument(_Closed):
    schema_version: Literal[SCHEMA_VERSION] = SCHEMA_VERSION  # type: ignore[valid-type]
    template: Template
    tokens: Tokens
    sections: list[Section] = Field(max_length=MAX_SECTIONS)

    @model_validator(mode="after")
    def _sections_are_consistent(self) -> "ThemeDocument":
        ids = [s.id for s in self.sections]
        if len(ids) != len(set(ids)):
            raise ValueError("Section ids must be unique")
        return self


# --- API reads ----------------------------------------------------------------------


class ThemeRead(BaseModel):
    template: str
    published: ThemeDocument
    draft: ThemeDocument | None
    published_version: int
    published_at: datetime
    draft_updated_at: datetime | None
    # The brand's plan includes the theme editor (drafts, publish, restore).
    editable: bool


class ThemeVersionRead(BaseModel):
    version: int
    template: str
    source: str
    created_at: datetime
    created_by_user_id: UUID | None
    current: bool
    # False for versions of retired templates (kept for the record only).
    restorable: bool = True
