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


class LookbookSettings(_Closed):
    # "runway": the full-screen try-the-look viewer. Only as the first section.
    layout: Literal["runway"] = "runway"


class ProductGridSettings(_Closed):
    heading: Title | None = None  # None: the store's name
    show_description: bool = True
    # Show only when no lookbook is shown above it (a store without looks yet).
    only_without_lookbook: bool = False


class HeroSettings(_Closed):
    style: Literal["wordmark"] = "wordmark"
    heading: Title | None = None  # None: the store's name
    show_category_links: bool = True
    show_description: bool = True


class QuickLinksSettings(_Closed):
    label: Title = "Shop by"


class ProductCarouselSettings(_Closed):
    title: Title
    source: Literal["featured", "newest"] = "featured"
    link: Link | None = None
    # Hide when it would repeat the featured products exactly.
    hide_if_same_as_featured: bool = False


class TextBannerSettings(_Closed):
    title: Title
    subtitle: Text | None = None  # "{store}" becomes the store's name
    link: Link = "/products"


class CategoryCarouselSettings(_Closed):
    title: Title = "Shop by Category"


class BannerGridSettings(_Closed):
    button_label: Title = "Shop Now"


class PriceGridSettings(_Closed):
    title: Title = "Shop by Price"


class TrendingGridSettings(_Closed):
    title: Title = "Trending Now"
    link_label: Title = "View all"


class FeaturedProductSettings(_Closed):
    eyebrow: Title = "Spotlight"
    pairs_title: Title = "Complete the look"


class Button(_Closed):
    label: Title
    link: Link
    style: Literal["dark", "light"] = "light"


class ButtonRowSettings(_Closed):
    buttons: list[Button] = Field(min_length=1, max_length=3)


class ServiceTilesSettings(_Closed):
    pass


class _SectionBase(_Closed):
    id: SectionId
    enabled: bool = True

class LookbookSection(_SectionBase):
    type: Literal["lookbook"]
    settings: LookbookSettings = Field(default_factory=LookbookSettings)


class ProductGridSection(_SectionBase):
    type: Literal["product_grid"]
    settings: ProductGridSettings = Field(default_factory=ProductGridSettings)


class HeroSection(_SectionBase):
    type: Literal["hero"]
    settings: HeroSettings = Field(default_factory=HeroSettings)


class QuickLinksSection(_SectionBase):
    type: Literal["quick_links"]
    settings: QuickLinksSettings = Field(default_factory=QuickLinksSettings)


class ProductCarouselSection(_SectionBase):
    type: Literal["product_carousel"]
    settings: ProductCarouselSettings


class TextBannerSection(_SectionBase):
    type: Literal["text_banner"]
    settings: TextBannerSettings


class CategoryCarouselSection(_SectionBase):
    type: Literal["category_carousel"]
    settings: CategoryCarouselSettings = Field(default_factory=CategoryCarouselSettings)


class BannerGridSection(_SectionBase):
    type: Literal["banner_grid"]
    settings: BannerGridSettings = Field(default_factory=BannerGridSettings)


class PriceGridSection(_SectionBase):
    type: Literal["price_grid"]
    settings: PriceGridSettings = Field(default_factory=PriceGridSettings)


class TrendingGridSection(_SectionBase):
    type: Literal["trending_grid"]
    settings: TrendingGridSettings = Field(default_factory=TrendingGridSettings)


class FeaturedProductSection(_SectionBase):
    type: Literal["featured_product"]
    settings: FeaturedProductSettings = Field(default_factory=FeaturedProductSettings)


class ButtonRowSection(_SectionBase):
    type: Literal["button_row"]
    settings: ButtonRowSettings


class ServiceTilesSection(_SectionBase):
    type: Literal["service_tiles"]
    settings: ServiceTilesSettings = Field(default_factory=ServiceTilesSettings)


SECTION_SETTINGS: dict[str, type[BaseModel]] = {
    "lookbook": LookbookSettings,
    "product_grid": ProductGridSettings,
    "hero": HeroSettings,
    "quick_links": QuickLinksSettings,
    "product_carousel": ProductCarouselSettings,
    "text_banner": TextBannerSettings,
    "category_carousel": CategoryCarouselSettings,
    "banner_grid": BannerGridSettings,
    "price_grid": PriceGridSettings,
    "trending_grid": TrendingGridSettings,
    "featured_product": FeaturedProductSettings,
    "button_row": ButtonRowSettings,
    "service_tiles": ServiceTilesSettings,
}
SECTION_TYPES = tuple(SECTION_SETTINGS)
Section = Annotated[
    Union[
        LookbookSection, ProductGridSection, HeroSection, QuickLinksSection, ProductCarouselSection,
        TextBannerSection, CategoryCarouselSection, BannerGridSection, PriceGridSection, TrendingGridSection,
        FeaturedProductSection, ButtonRowSection, ServiceTilesSection,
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
        for index, section in enumerate(self.sections):
            if section.type == "lookbook" and section.settings.layout == "runway" and index != 0:
                raise ValueError("The runway lookbook takes the whole page: it can only be the first section")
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
