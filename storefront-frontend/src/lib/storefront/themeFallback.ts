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
        accent: "#eee4d2"
      },
      fonts: {
        heading: "Inter",
        body: "Inter"
      },
      radius: "none",
      spacing: "compact"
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
          layout: "slider"
        }
      },
      {
        id: "categories",
        enabled: true,
        type: "category_grid",
        settings: {
          title: "Shop by category",
          style: "tiles",
          limit: 10
        }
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
          link: "/products"
        }
      },
      {
        id: "promo",
        enabled: true,
        type: "promo_banner",
        settings: {
          title: "New in at {store}",
          text: "Fresh drops land every week. Be first in line.",
          button_label: "Shop Now",
          link: "/products?sort=newest"
        }
      },
      {
        id: "lookbook",
        enabled: true,
        type: "lookbook",
        settings: {
          title: "Shop the look",
          limit: 3
        }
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
          link: "/products?sort=newest"
        }
      },
      {
        id: "testimonials",
        enabled: false,
        type: "testimonials",
        settings: {
          title: "What our customers say",
          limit: 3
        }
      },
      {
        id: "instagram",
        enabled: true,
        type: "instagram",
        settings: {
          title: "Follow us on Instagram",
          text: "New drops and restocks, first."
        }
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
              text: "Pay when your order arrives"
            },
            {
              icon: "secure",
              title: "Secure checkout",
              text: "Your details stay private"
            },
            {
              icon: "shipping",
              title: "Ships across India",
              text: "Tracked to your door"
            },
            {
              icon: "whatsapp",
              title: "Help on WhatsApp",
              text: "Talk to the store directly"
            }
          ]
        }
      }
    ]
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
        accent: "#2f54eb"
      },
      fonts: {
        heading: "Inter",
        body: "Inter"
      },
      radius: "large",
      spacing: "compact"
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
          layout: "slider"
        }
      },
      {
        id: "categories",
        enabled: true,
        type: "category_grid",
        settings: {
          title: "Browse",
          style: "circles",
          limit: 10
        }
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
          link: "/products?sort=newest"
        }
      },
      {
        id: "promo",
        enabled: true,
        type: "promo_banner",
        settings: {
          title: "Everything {store}",
          text: "The full range, in one place.",
          button_label: "Shop all",
          link: "/products"
        }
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
          link: "/products"
        }
      },
      {
        id: "testimonials",
        enabled: true,
        type: "testimonials",
        settings: {
          title: "Reviews",
          limit: 3
        }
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
              text: "Pay when your order arrives"
            },
            {
              icon: "secure",
              title: "Secure checkout",
              text: "Your details stay private"
            },
            {
              icon: "shipping",
              title: "Ships across India",
              text: "Tracked to your door"
            },
            {
              icon: "whatsapp",
              title: "Help on WhatsApp",
              text: "Talk to the store directly"
            }
          ]
        }
      }
    ]
  },
  sol: {
    schema_version: 2,
    template: "sol",
    tokens: {
      colors: {
        background: "#ffffff",
        surface: "#fbf3ea",
        text: "#141414",
        muted: "#6b6b6b",
        accent: "#ef4b3f"
      },
      fonts: {
        heading: "Cormorant Garamond",
        body: "DM Sans"
      },
      radius: "large",
      spacing: "regular"
    },
    sections: [
      {
        id: "hero",
        enabled: true,
        type: "hero_slider",
        settings: {
          height: "tall",
          autoplay: false,
          button_label: "Shop the essentials",
          layout: "split"
        }
      },
      {
        id: "welcome",
        enabled: true,
        type: "rich_text",
        settings: {
          title: null,
          text: null,
          use_store_description: true
        }
      },
      {
        id: "categories",
        enabled: true,
        type: "category_grid",
        settings: {
          title: "Find your favourites",
          style: "panels",
          limit: 3
        }
      },
      {
        id: "best",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "Best sellers",
          source: "featured",
          layout: "grid",
          limit: 8,
          link: "/products"
        }
      },
      {
        id: "promo",
        enabled: true,
        type: "promo_banner",
        settings: {
          title: "A little gift from {store}",
          text: "Wrapped and ready, delivered across India.",
          button_label: "Shop gifts",
          link: "/products"
        }
      },
      {
        id: "lookbook",
        enabled: true,
        type: "lookbook",
        settings: {
          title: "Shop the look",
          limit: 3
        }
      },
      {
        id: "testimonials",
        enabled: true,
        type: "testimonials",
        settings: {
          title: "Loved by our customers",
          limit: 3
        }
      },
      {
        id: "instagram",
        enabled: true,
        type: "instagram",
        settings: {
          title: "Say hello on Instagram",
          text: "New launches and behind the scenes."
        }
      }
    ]
  },
  loom: {
    schema_version: 2,
    template: "loom",
    tokens: {
      colors: {
        background: "#faf8f5",
        surface: "#ece6dc",
        text: "#2b2620",
        muted: "#7d7468",
        accent: "#5e4b3c"
      },
      fonts: {
        heading: "Montserrat",
        body: "Inter"
      },
      radius: "none",
      spacing: "regular"
    },
    sections: [
      {
        id: "hero",
        enabled: true,
        type: "hero_slider",
        settings: {
          height: "tall",
          autoplay: false,
          button_label: "Discover",
          layout: "stacked"
        }
      },
      {
        id: "story",
        enabled: true,
        type: "rich_text",
        settings: {
          title: "Made to last",
          text: null,
          use_store_description: true
        }
      },
      {
        id: "categories",
        enabled: true,
        type: "category_grid",
        settings: {
          title: "Shop by collection",
          style: "panels",
          limit: 2
        }
      },
      {
        id: "best",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "Best sellers",
          source: "featured",
          layout: "grid",
          limit: 4,
          link: "/products"
        }
      },
      {
        id: "new-in",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "New this season",
          source: "newest",
          layout: "grid",
          limit: 4,
          link: "/products?sort=newest"
        }
      },
      {
        id: "promo",
        enabled: true,
        type: "promo_banner",
        settings: {
          title: "The limited edition",
          text: "Small runs, made with care. Once they are gone, they are gone.",
          button_label: "Discover now",
          link: "/products"
        }
      },
      {
        id: "lookbook",
        enabled: true,
        type: "lookbook",
        settings: {
          title: "Styled by {store}",
          limit: 3
        }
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
              text: "Pay when your order arrives"
            },
            {
              icon: "secure",
              title: "Secure checkout",
              text: "Your details stay private"
            },
            {
              icon: "shipping",
              title: "Ships across India",
              text: "Tracked to your door"
            },
            {
              icon: "whatsapp",
              title: "Help on WhatsApp",
              text: "Talk to the store directly"
            }
          ]
        }
      }
    ]
  },
  gallery: {
    schema_version: 2,
    template: "gallery",
    tokens: {
      colors: {
        background: "#ffffff",
        surface: "#f3f3f1",
        text: "#111111",
        muted: "#7a7a7a",
        accent: "#111111"
      },
      fonts: {
        heading: "Inter",
        body: "Inter"
      },
      radius: "none",
      spacing: "airy"
    },
    sections: [
      {
        id: "hero",
        enabled: true,
        type: "hero_slider",
        settings: {
          height: "tall",
          autoplay: false,
          button_label: "Shop",
          layout: "stacked"
        }
      },
      {
        id: "lookbook",
        enabled: true,
        type: "lookbook",
        settings: {
          title: "Stories",
          limit: 2
        }
      },
      {
        id: "new-in",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "New arrivals",
          source: "newest",
          layout: "grid",
          limit: 4,
          link: "/products?sort=newest"
        }
      },
      {
        id: "about",
        enabled: true,
        type: "rich_text",
        settings: {
          title: null,
          text: null,
          use_store_description: true
        }
      },
      {
        id: "categories",
        enabled: true,
        type: "category_grid",
        settings: {
          title: "Collections",
          style: "tiles",
          limit: 4
        }
      },
      {
        id: "instagram",
        enabled: true,
        type: "instagram",
        settings: {
          title: "Follow",
          text: null
        }
      }
    ]
  },
  rive: {
    schema_version: 2,
    template: "rive",
    tokens: {
      colors: {
        background: "#fbf7f1",
        surface: "#f1e9dd",
        text: "#1f2233",
        muted: "#7a7468",
        accent: "#1f2a4d"
      },
      fonts: {
        heading: "Cormorant Garamond",
        body: "Inter"
      },
      radius: "small",
      spacing: "airy"
    },
    sections: [
      {
        id: "hero",
        enabled: true,
        type: "hero_slider",
        settings: {
          height: "tall",
          autoplay: true,
          button_label: "Discover",
          layout: "slider"
        }
      },
      {
        id: "new-in",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "New in",
          source: "newest",
          layout: "grid",
          limit: 8,
          link: "/products?sort=newest"
        }
      },
      {
        id: "categories",
        enabled: true,
        type: "category_grid",
        settings: {
          title: "Our collections",
          style: "tiles",
          limit: 4
        }
      },
      {
        id: "story",
        enabled: true,
        type: "rich_text",
        settings: {
          title: "Our story",
          text: null,
          use_store_description: true
        }
      },
      {
        id: "lookbook",
        enabled: true,
        type: "lookbook",
        settings: {
          title: "The lookbook",
          limit: 3
        }
      },
      {
        id: "featured",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "Favourites",
          source: "featured",
          layout: "carousel",
          limit: 12,
          link: "/products"
        }
      },
      {
        id: "testimonials",
        enabled: true,
        type: "testimonials",
        settings: {
          title: "Kind words",
          limit: 3
        }
      },
      {
        id: "instagram",
        enabled: true,
        type: "instagram",
        settings: {
          title: "Join us on Instagram",
          text: "Every new piece, first."
        }
      }
    ]
  },
  swell: {
    schema_version: 2,
    template: "swell",
    tokens: {
      colors: {
        background: "#fffdf7",
        surface: "#fff1c9",
        text: "#111111",
        muted: "#5f5f5f",
        accent: "#ff5a36"
      },
      fonts: {
        heading: "Space Grotesk",
        body: "Space Grotesk"
      },
      radius: "large",
      spacing: "regular"
    },
    sections: [
      {
        id: "hero",
        enabled: true,
        type: "hero_slider",
        settings: {
          height: "tall",
          autoplay: true,
          button_label: "Learn more",
          layout: "slider"
        }
      },
      {
        id: "stats",
        enabled: true,
        type: "stats",
        settings: {
          items: [
            {
              value: "100%",
              label: "Made in India"
            },
            {
              value: "7 days",
              label: "Easy exchanges"
            },
            {
              value: "COD",
              label: "Pay on delivery"
            }
          ]
        }
      },
      {
        id: "ticker",
        enabled: true,
        type: "marquee",
        settings: {
          text: "Free shipping across India · Cash on delivery · Easy exchanges"
        }
      },
      {
        id: "featured",
        enabled: true,
        type: "product_rail",
        settings: {
          title: "The line-up",
          source: "featured",
          layout: "carousel",
          limit: 12,
          link: "/products"
        }
      },
      {
        id: "story",
        enabled: true,
        type: "rich_text",
        settings: {
          title: "Why {store}",
          text: null,
          use_store_description: true
        }
      },
      {
        id: "categories",
        enabled: true,
        type: "category_grid",
        settings: {
          title: "Pick your vibe",
          style: "panels",
          limit: 3
        }
      },
      {
        id: "promo",
        enabled: true,
        type: "promo_banner",
        settings: {
          title: "Fresh drop",
          text: "New colours just landed.",
          button_label: "Shop now",
          link: "/products?sort=newest"
        }
      },
      {
        id: "instagram",
        enabled: true,
        type: "instagram",
        settings: {
          title: "Tag us",
          text: "Show us how you wear it."
        }
      }
    ]
  }
};

/** Older names a store may still carry: street is Pulse now, everything else Classic. */
export function templateFor(theme: string | null | undefined): ThemeTemplate {
  if (theme === "street") return "pulse";
  if (theme && theme in PRESETS) return theme as ThemeTemplate;
  return "classic";
}

export function fallbackTheme(theme: string | null | undefined): ThemeDocument {
  return structuredClone(PRESETS[templateFor(theme)]);
}
