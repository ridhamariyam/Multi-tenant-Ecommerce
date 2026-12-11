import type { ThemeDocument, ThemeTemplate } from "@/types/theme";

/**
 * The theme a store gets when the API sends none (an API from before the
 * theme engine, during a deploy) or a local `DEV_THEME_OVERRIDE`. Exact copies
 * of backend/app/themes/presets.py as the API stores them (regenerate this
 * file when a preset changes); the API's own document always wins.
 */
export const PRESETS: Record<ThemeTemplate, ThemeDocument> = {
  classic: {
    schema_version: 2,
    template: "classic",
    tokens: {
      colors: {
        background: "#ffffff",
        surface: "#f4f4f4",
        text: "#111111",
        muted: "#737373",
        accent: "#eee4d2",
      },
      fonts: {
        heading: "Inter",
        body: "Inter",
      },
      radius: "none",
      spacing: "compact",
    },
    sections: [
      {
        id: "hero",
        enabled: true,
        type: "hero_slider",
        settings: {
          height: "tall",
          autoplay: true,
          button_label: "Shop Now",
        },
      },
      {
        id: "categories",
        enabled: true,
        type: "category_grid",
        settings: {
          title: "Shop by category",
          style: "tiles",
          limit: 10,
        },
      },
      {
        id: "featured",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "Top Picks",
          source: "featured",
          layout: "carousel",
          limit: 12,
          link: "/products",
        },
      },
      {
        id: "promo",
        enabled: true,
        type: "promo_banner",
        settings: {
          title: "New in at {store}",
          text: "Fresh drops land every week. Be first in line.",
          button_label: "Shop Now",
          link: "/products?sort=newest",
        },
      },
      {
        id: "lookbook",
        enabled: true,
        type: "lookbook",
        settings: {
          title: "Shop the look",
          limit: 3,
        },
      },
      {
        id: "new-in",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "New In",
          source: "newest",
          layout: "carousel",
          limit: 12,
          link: "/products?sort=newest",
        },
      },
      {
        id: "testimonials",
        enabled: false,
        type: "testimonials",
        settings: {
          title: "What our customers say",
          limit: 3,
        },
      },
      {
        id: "instagram",
        enabled: true,
        type: "instagram",
        settings: {
          title: "Follow us on Instagram",
          text: "New drops and restocks, first.",
        },
      },
      {
        id: "trust",
        enabled: false,
        type: "trust_badges",
        settings: {
          items: [
            {
              icon: "cod",
              title: "Cash on delivery",
              text: "Pay when your order arrives",
            },
            {
              icon: "secure",
              title: "Secure checkout",
              text: "Your details stay private",
            },
            {
              icon: "shipping",
              title: "Ships across India",
              text: "Tracked to your door",
            },
            {
              icon: "whatsapp",
              title: "Help on WhatsApp",
              text: "Talk to the store directly",
            },
          ],
        },
      },
    ],
  },
  pulse: {
    schema_version: 2,
    template: "pulse",
    tokens: {
      colors: {
        background: "#ffffff",
        surface: "#f2f3f7",
        text: "#0f1115",
        muted: "#626875",
        accent: "#2f54eb",
      },
      fonts: {
        heading: "Inter",
        body: "Inter",
      },
      radius: "large",
      spacing: "compact",
    },
    sections: [
      {
        id: "hero",
        enabled: true,
        type: "hero_slider",
        settings: {
          height: "short",
          autoplay: true,
          button_label: "Shop the drop",
        },
      },
      {
        id: "categories",
        enabled: true,
        type: "category_grid",
        settings: {
          title: "Browse",
          style: "circles",
          limit: 10,
        },
      },
      {
        id: "new-in",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "Just in",
          source: "newest",
          layout: "carousel",
          limit: 12,
          link: "/products?sort=newest",
        },
      },
      {
        id: "promo",
        enabled: true,
        type: "promo_banner",
        settings: {
          title: "Everything {store}",
          text: "The full range, in one place.",
          button_label: "Shop all",
          link: "/products",
        },
      },
      {
        id: "featured",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "Top picks",
          source: "featured",
          layout: "grid",
          limit: 8,
          link: "/products",
        },
      },
      {
        id: "testimonials",
        enabled: true,
        type: "testimonials",
        settings: {
          title: "Reviews",
          limit: 3,
        },
      },
      {
        id: "trust",
        enabled: true,
        type: "trust_badges",
        settings: {
          items: [
            {
              icon: "cod",
              title: "Cash on delivery",
              text: "Pay when your order arrives",
            },
            {
              icon: "secure",
              title: "Secure checkout",
              text: "Your details stay private",
            },
            {
              icon: "shipping",
              title: "Ships across India",
              text: "Tracked to your door",
            },
            {
              icon: "whatsapp",
              title: "Help on WhatsApp",
              text: "Talk to the store directly",
            },
          ],
        },
      },
    ],
  },
};

/** Older names a store may still carry: street is Pulse now, everything else Classic. */
export function templateFor(theme: string | null | undefined): ThemeTemplate {
  if (theme === "pulse" || theme === "street") return "pulse";
  return "classic";
}

export function fallbackTheme(theme: string | null | undefined): ThemeDocument {
  return structuredClone(PRESETS[templateFor(theme)]);
}
