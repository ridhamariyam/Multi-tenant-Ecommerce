import type { ThemeDocument, ThemeTemplate } from "@/types/theme";

/**
 * The theme a store gets when the API sends none: an API from before the
 * theme engine (during a deploy), or a local `DEV_THEME_OVERRIDE`. Copies of
 * backend/app/themes/presets.py for the two looks the storefront had before
 * the engine; the API's own document always wins.
 */
const LOOKBOOK_HOME: Omit<ThemeDocument, "schema_version" | "template"> = {
  tokens: {
    colors: {
      background: "#ffffff",
      surface: "#f6e4cf",
      text: "#0d133c",
      muted: "#6b6f86",
      accent: "#0d133c",
    },
    fonts: {
      heading: "Playfair Display",
      body: "Montserrat",
    },
    radius: "none",
    spacing: "regular",
  },
  sections: [
    {
      id: "lookbook",
      type: "lookbook",
      enabled: true,
      settings: {
        layout: "runway",
      },
    },
    {
      id: "products",
      type: "product_grid",
      enabled: true,
      settings: {
        heading: null,
        show_description: true,
        only_without_lookbook: true,
      },
    },
  ],
};

const STREET_HOME: Omit<ThemeDocument, "schema_version" | "template"> = {
  tokens: {
    colors: {
      background: "#ffffff",
      surface: "#f3f3f3",
      text: "#111111",
      muted: "#737373",
      accent: "#ff5000",
    },
    fonts: {
      heading: "Inter",
      body: "Inter",
    },
    radius: "pill",
    spacing: "compact",
  },
  sections: [
    {
      id: "hero",
      type: "hero",
      enabled: true,
      settings: {
        style: "wordmark",
        heading: null,
        show_category_links: true,
        show_description: true,
      },
    },
    {
      id: "quick-links",
      type: "quick_links",
      enabled: true,
      settings: {
        label: "Shop by",
      },
    },
    {
      id: "featured",
      type: "product_carousel",
      enabled: true,
      settings: {
        title: "Featured",
        source: "featured",
        link: "/products",
        hide_if_same_as_featured: false,
      },
    },
    {
      id: "new-in-banner",
      type: "text_banner",
      enabled: true,
      settings: {
        title: "New In",
        subtitle: "The latest from {store}",
        link: "/products?sort=newest",
      },
    },
    {
      id: "categories",
      type: "category_carousel",
      enabled: true,
      settings: {
        title: "Spotlight Categories",
      },
    },
    {
      id: "new-in",
      type: "product_carousel",
      enabled: true,
      settings: {
        title: "New In",
        source: "newest",
        link: "/products?sort=newest",
        hide_if_same_as_featured: true,
      },
    },
    {
      id: "banners",
      type: "banner_grid",
      enabled: true,
      settings: {
        button_label: "Shop Now",
      },
    },
    {
      id: "prices",
      type: "price_grid",
      enabled: true,
      settings: {
        title: "Shop by Price",
      },
    },
    {
      id: "trending",
      type: "trending_grid",
      enabled: true,
      settings: {
        title: "Trending Now",
        link_label: "View all",
      },
    },
    {
      id: "spotlight",
      type: "featured_product",
      enabled: true,
      settings: {
        eyebrow: "Spotlight",
        pairs_title: "Complete the look",
      },
    },
    {
      id: "more",
      type: "button_row",
      enabled: true,
      settings: {
        buttons: [
          {
            label: "Shop all products",
            link: "/products",
            style: "dark",
          },
          {
            label: "Shop new in",
            link: "/products?sort=newest",
            style: "light",
          },
        ],
      },
    },
    {
      id: "services",
      type: "service_tiles",
      enabled: true,
      settings: {},
    },
  ],
};

const TEMPLATES: readonly ThemeTemplate[] = [
  "classic",
  "modern",
  "luxe",
  "street",
  "ethnic",
];
const LEGACY: Record<string, ThemeTemplate> = {
  runway: "luxe",
  minimal: "modern",
};

/** The template a stores.theme value names (legacy runway/minimal included). */
export function templateFor(theme: string | null | undefined): ThemeTemplate {
  if (theme && (TEMPLATES as readonly string[]).includes(theme))
    return theme as ThemeTemplate;
  return (theme && LEGACY[theme]) || "classic";
}

export function fallbackTheme(theme: string | null | undefined): ThemeDocument {
  const template = templateFor(theme);
  const base = template === "street" ? STREET_HOME : LOOKBOOK_HOME;
  return { schema_version: 1, template, ...structuredClone(base) };
}
