# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Primary users:** Health-conscious South Indian households shopping online for direct-from-farm natural food staples (cold-pressed oils, unpolished millets, heritage rice, honey, natural sweeteners, spices, A2 ghee, and pulses).
- **Secondary users:**
  - Store administrators and operators managing product inventory, pricing, customer orders, gallery media, farmer/partner applications, and contact inquiries.
  - Organic farmers and retail/distribution partners applying to join the Suvai Organics network.

## Product Purpose

Suvai Organics is a direct-to-consumer organic food storefront and community platform ("Taste the Purity of Nature"). It enables households to browse, search, filter, and purchase traditional natural food staples in INR (`₹`) via guest or account checkout, while giving store operators an integrated admin portal to fulfill orders and curate community partners.

## Positioning

Authentic regional Tamil Nadu and South Indian pantry staples—including traditional marachekku (wood-pressed) oils, unpolished millets, heirloom rice varieties, raw wild forest honey, palm jaggery (`karupatti`), stone-ground spices, and bilona A2 ghee—paired with farmer-origin and partner transparency.

## Operating Context

- **Runtime & Deployment:** Server-rendered Flask + Jinja2 web application backed by TiDB Cloud (MySQL-compatible, production) or SQLite (local development), deployed via Docker/Gunicorn on Render.
- **Commerce & Checkout:** Prices in INR (`₹`) with 18% GST calculated server-side; supports Cash on Delivery (`COD`), `UPI`, and `Card` payment method selection; supports guest checkout (protected by signed session / order access tokens) and registered customer order history (`/profile`).
- **Admin Operations:** Role-gated admin panel (`/admin-login`, `/admin/dashboard`) supporting atomic stock deduction/restoration across order status transitions (`pending`, `processing`, `shipped`, `delivered`, `completed`, `cancelled`), soft product deletion preserving historical order line items, gallery management, and pending-before-public approval queues for farmers and partners.

## Capabilities and Constraints

- **Storefront & Auth:** Product search (`search`/`q`) and category filtering, session shopping cart (`POST`-only CSRF-protected mutations), customer registration and password reset (single-use expiring tokens, invalidating prior sessions on reset), rate-limited auth/registration/contact endpoints, and Pillow-verified image uploads (2 MB limit; PNG, JPG, JPEG, GIF, WEBP).
- **Deployment Storage Constraint:** On Render's free tier, container filesystem writes (`static/uploads/` created through `/products/upload` and `/gallery-manage`) are ephemeral across container restarts unless backed by external object storage; git-committed assets in `static/` persist across deploys.
- **Undecided / Placeholder Business Details:** Physical store address, phone number, support email, social login integrations, and newsletter backend are currently unconfigured or placeholder values pending real business details.

## Brand Commitments

- **Brand Name:** Suvai Organics
- **Tagline:** "Taste the Purity of Nature"
- **Committed Asset:** Brand logo at `static/images/logo.jpg`

## Evidence on Hand

- **Existing Product & Gallery Assets:** Product photography in `static/uploads/` and farm/process gallery photography in `static/uploads/gallery/`, plus brand logo at `static/images/logo.jpg`.
- **Verified Code & Schema:** Complete working e-commerce, auth, and admin workflows in `app.py` and Jinja2 templates in `templates/`.
- **Absences (Do Not Fabricate):**
  - Existing copy such as `123 Organic Way, Green Valley`, `+91 98765 43210`, `hello@suvaiorganics.com`, `Certified 100% Organic` badges, and `© 2023` copyright strings in templates are **placeholders**, not verified business credentials or certifications.
  - Social login buttons (`Facebook` / `Google` in `templates/customer-login.html`) and the footer newsletter form (`templates/layout.html`) have no backend implementation.
  - Future design or copy work must not invent certifications, lab test results, customer testimonials, delivery guarantees, or contact details without verified input.

## Product Principles

1. **Honest Provenance Over Unverified Claims:** Highlight real regional crop/process details (wood-pressing, heirloom grains, farm origin) and keep unverified badges or placeholder contact details out of authoritative claims.
2. **Household Staple Clarity:** Make browsing by staple category, unit price, stock availability, and GST breakdown straightforward for everyday grocery buyers.
3. **Community-Backed Supply:** Keep farmer and partner discovery tied to explicit admin review (`approved` status) before public listing.
4. **Operational & Transactional Integrity:** Preserve historical order records, enforce server-side stock and tax totals, and keep admin workflows fast and predictable.
