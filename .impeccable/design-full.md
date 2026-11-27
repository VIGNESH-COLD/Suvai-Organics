---
name: Suvai Organics Design System
brand: Suvai Organics
tagline: Taste the Purity of Nature
primary: "#3b592e"
primary-dark: "#25381d"
secondary: "#d7e4cb"
accent: "#8c5a20"
accent-warm: "#c99752"
light: "#f4f7f0"
surface: "#ffffff"
dark: "#1f2d19"
muted: "#4b5546"
font-heading: "Playfair Display"
font-body: "Poppins"
css-output: "static/css/app.css"
---

# Suvai Organics Design System

A warm farm-editorial visual language built for **Suvai Organics**, connecting Tamil Nadu households directly with regional natural growers offering wood-pressed oils, unpolished millets, heirloom rice, spices, and raw traditional sweeteners.

---

## 1. Visual Direction & Brand Personality

- **Character:** Grounded, sunlit agrarian editorial: clear product photography framed on soft leaf-tinted parchment (`#f4f7f0`) and crisp white surfaces (`#ffffff`) rather than sterile retail gray or decorative glassmorphism.
- **Voice:** Honest regional stewardship. Copy reflects verifiable Tamil Nadu pantry traditions, clear pack weights (`unit` field), exact stock counts, and direct Cash on Delivery / doorstep UPI checkout without exaggerated claims.
- **Surfaces:** Two coherent workspaces sharing one compiled stylesheet (`static/css/app.css`):
  - **Public Storefront (`layout.html`):** Sticky white navigation, warm ivory background (`#f8f5e9`), deep forest (`#25381d`) headers/footers, and warm earth amber (`#8c5a20`) primary actions.
  - **Admin Portal (`admin-layout.html`):** High-clarity operational workspace anchored by deep forest-slate sidebar (`#1a3329` / `#284d3e`), white tables, and WCAG AA status badges.

---

## 2. Color Palette & Contrast Roles

All foreground/background pairings meet WCAG 2.1 AA (`>= 4.5:1` normal text, `>= 3:1` large text & UI boundaries).

### Storefront Tokens

| Token | CSS Variable | Hex | Role & Contrast Guidance |
| --- | --- | --- | --- |
| Primary Forest | `--color-primary` | `#3b592e` | Primary buttons with `#ffffff` text (~8.0:1), links on `#ffffff`/`#f8f5e9`, `:focus-visible` outline |
| Deep Forest | `--color-primary-dark` | `#25381d` | Section headings, footer/hero bands, primary text on `--color-secondary` / `--color-accent-warm` |
| Sage Tint | `--color-secondary` | `#d7e4cb` | Category pills, soft divider borders, subtle hero highlights (always pair with `--color-primary-dark` text, never white text) |
| Harvest Amber | `--color-accent` | `#8c5a20` | High-contrast secondary CTAs with `#ffffff` text (~5.3:1), prices/badges on white |
| Warm Mustard | `--color-accent-warm` | `#c99752` | Accent subheadings on `--color-primary-dark` (`>= 4.5:1`) or dark-ink badges (`--color-primary-dark` text only) |
| Leaf Tint | `--color-light` | `#f4f7f0` | Default page canvas (`<body>`), inset panels |
| Surface White | `--color-surface` | `#ffffff` | Cards, navigation bar, forms, checkout summary |
| Ink Dark | `--color-dark` | `#1f2d19` | Primary body copy across `#ffffff` and `#f8f5e9` (~12:1) |
| Olive Muted | `--color-muted` | `#4b5546` | Captions, metadata, pack details, placeholders (~7.0:1 on white) |
| Soft Border | `--color-border` | `#dce3d5` | Hairline card and input separators |

### Admin Tokens

| Token | CSS Variable | Hex | Role |
| --- | --- | --- | --- |
| Admin Primary | `--color-admin-primary` | `#1a3329` | Persistent sidebar surface |
| Admin Secondary | `--color-admin-secondary` | `#284d3e` | Sidebar dividers and hover borders |
| Admin Accent | `--color-admin-accent` | `#4ade80` | Decorative icons on `#1a3329` dark sidebar only (never on white backgrounds) |
| Admin Light | `--color-admin-light` | `#f0fdf4` | Light green admin highlight surface |

### Forbidden Pairings

- White text (`#ffffff`) on `--color-secondary` (`#d7e4cb`), `--color-accent-warm` (`#c99752`), `#4ade80`, or `yellow-500`.
- Low-contrast gray text (`text-gray-400`) for readable captions or form placeholders; use `--color-muted` (`#4b5546`) or `placeholder:text-gray-500`.
- One-sided border accents (`border-l-4`) on rounded boxes; use uniform `border` or background tint.

---

## 3. Typography & Rhythm

- **Display / Headings:** `'Playfair Display', Georgia, serif` (`font-heading`) — applied to `h1`–`h4` with `text-wrap: balance`.
- **Body / UI / Forms:** `'Poppins', system-ui, -apple-system, sans-serif` (`font-body`).
- **Numeric Precision:** `.tabular-nums` (`font-variant-numeric: tabular-nums`) on all `₹` prices, SKUs, stock counts, cart totals, dates, and order numbers.
- **Heading Hierarchy:** Every template uses exactly one `<h1>` inside `<main>` (or `admin-layout.html` header), followed sequentially by `<h2>` and `<h3>`. Brand names in `<header>` use `<span>`, never `<h1>`.
- **Fluid Scale:**
  - Storefront hero `<h1>`: `text-3xl sm:text-4xl md:text-5xl` (`1.875rem` → `3rem`)
  - Page section `<h2>`: `text-2xl sm:text-3xl` (`1.5rem` → `1.875rem`)
  - Card title `<h3>`: `text-lg sm:text-xl` (`1.125rem` → `1.25rem`)
  - Body / descriptions: `text-sm`–`text-base` (`0.875rem`–`1rem`, `1.5–1.65` line height)

---

## 4. Layout, Spacing & Grid

- **Container:** Tailwind `.container mx-auto px-4` with generous section breathing room (`py-12 md:py-16`) on marketing/community bands and compact page headers (`py-8 md:py-12`) on transactional views (`cart.html`, `checkout.html`, `login`, `register`).
- **Checkout & Auth Flow:** Linear stepped checkout header (`Cart → Checkout Details → Confirmation`) and single-column `max-w-md`/`max-w-xl` auth forms keep transactional screens focused without decorative full-height hero banners.
- **Horizontal Overflow Guard:** Zero negative outer offsets (`-right-6`) or fixed-width boxes without `overflow-x-auto`; verified clean at `390px` mobile and `1280px` desktop viewports.

---

## 5. Component Library

- **Navigation Header (`layout.html`):** Sticky top bar with logo link, horizontal desktop links (`.nav-link` animated bottom underline, `aria-current="page"`), live cart badge (`cart_item_count`), and mobile drawer with `aria-expanded`, `inert` attribute locking when closed, and `Escape` key return focus.
- **Product Card (`index.html`, `products.html`):** Flat single-surface white card (`border border-secondary/80 rounded-2xl`), lazy-loaded product image linking to `/products/<id>`, clear pack `unit` pill (`500 ml`, `1 kg`, `pack`), stock indicator, quantity input guarded by `[1, stock]`, and full-width `Add to Cart` submit control.
- **Form Inputs & Buttons:** Every control meets a minimum `44×44px` interactive hit target (`min-h-[44px] min-w-[44px]`), pairs explicit `<label for>` + `id`, preserves `form_data` on server validation failure, and removes artificial client-side submit spinners or fake payment inputs.
- **Admin Data Tables (`admin-layout.html`):** Wrapped in `.overflow-x-auto`, paired with `tabular-nums`, status pills (`amber`, `blue`, `indigo`, `emerald`, `red`), and full-contrast row actions.

---

## 6. Imagery, Illustration & Surface Rules

- **Verified Local Assets:** Product photos live in `static/uploads/` and farm scenes in `static/uploads/gallery/`, resized and progressive-JPEG optimized (`<= 310 KB`). Storefront logo (`static/images/logo.jpg`) is compressed to `< 10 KB` alongside `64×64` `static/images/favicon.png`.
- **Lazy Loading & Alt Text:** Off-screen catalog and gallery photos include `loading="lazy"` and descriptive Tamil Nadu farming/pantry `alt` text.
- **Surface Restraint:** Zero nested bordered cards inside cards, zero external texture overlays (`transparenttextures.com`), zero gradient-clipped headline text (`bg-clip-text`), zero frosted glass cards (`backdrop-blur`), and zero pulsing circle avatar placeholders (`animate-pulse`).

---

## 7. Motion & Reduced-Motion

- **Transitions:** Tactile `200ms–300ms` color/elevation transitions (`cubic-bezier(0.22, 1, 0.36, 1)`) on buttons, links, and hover image scale (`group-hover:scale-105`).
- **Immediate First Paint:** No sections start hidden at `opacity: 0` waiting on `IntersectionObserver`.
- **Reduced Motion:** `static/src/input.css` enforces global `@media (prefers-reduced-motion: reduce)` resetting `scroll-behavior: auto` and `0.01ms` animation/transition durations.

---

## 8. Accessibility & Quality Guardrails

- **Skip Navigation:** Storefront and Admin layouts open with an accessible `Skip to main content` link targeting `<main id="main-content">` / `<main id="admin-main">`.
- **Focus Indicators:** Global `:focus-visible` applies a `2px solid var(--color-primary)` outline with `2px` offset (`outline-white` on dark `#1a3329` admin navigation).
- **Keyboard Drawers & Modals:** Storefront mobile drawer (`layout.html`), admin mobile sidebar (`admin-layout.html`), and gallery photo lightbox (`gallery.html`) manage `aria-expanded`, `aria-modal`, `Escape` dismissal, and focus restoration.
- **Build Pipeline:** Compiled via Tailwind CLI (`npx tailwindcss@3 -i static/src/input.css -o static/css/app.css --minify`) with no CDN runtime `<script>` tags and strict CSP enforcement in `app.py`.
