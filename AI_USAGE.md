# AI Usage Disclosure — Student Marketplace (`toffiqqq/BIS`)

This document describes how AI tools were used during the development of the **Student Marketplace** project, what was verified or modified manually, and how the results were tested[cite: 10, 12, 16].

## Summary Table

| AI tool | Used for | What we checked or changed |
| --- | --- | --- |
| **Gemini / ChatGPT** | Drafting Django models (`User`, `Category`, `ItemListing`, `Transaction`, `Review`), `forms.py` validation logic, and `Q()` search filters | Set explicit `ForeignKey` deletion rules (`RESTRICT`, `CASCADE`, `SET_NULL`) to avoid orphan records, enforced price bounds (`> 0` and `< 100,000 KZT`) and the 10-active-listings limit, and verified behavior with Django tests[cite: 11, 12, 16]. |
| **Gemini** | Generating initial Django HTML templates (`base.html`, `item_list.html`, `add_item.html`, `login.html`, `register.html`) and localization boilerplate (`{% load i18n %}`, `{% trans %}`) | Cleaned up template structure and navigation after branch merges, moved frontend assets/icons into local `static/` files so the UI works offline without relying on external CDN or internet access, and generated/compiled translation files (`.po` / `.mo`)[cite: 12, 16]. |
| **Gemini** | Creating PlantUML drafts for Use-case and ER diagrams and structuring the `seed_demo` management command | Checked that the ER diagram matches all 5 database models and key constraints, and tailored `seed_demo.py` to support phone-based demo sign-in and safe re-runs (`get_or_create`) without duplicating existing records. |
| **GitHub Copilot / IDE Assistant** | Boilerplate snippets for unit tests (`tests.py`, `tests_catalog.py`) and debugging environment/migration issues | Added assertions for edge cases (invalid prices, 11th active listing limit, ownership/access checks, transaction creation, and search) and ran the test suite locally[cite: 16]. |

## Manual Verification and Testing

- **Database & Constraints:** Verified migrations in PostgreSQL (with SQLite fallback via `DJANGO_DB=sqlite`) across all 5 entities (`User`, `Category`, `ItemListing`, `Transaction`, `Review`) and checked `on_delete` rules[cite: 11, 12, 16].
- **Business Rules & Auth:** Manually tested listing creation, price and active-listing limits, search across multiple fields/entities, status updates (`Active` → `Sold`) with `Transaction` records, and session/CSRF handling[cite: 11, 12, 16].
- **Offline Readiness:** Tested running the project locally with demo data (`seed_demo` / `seed_data.json`) and local static files so the live demonstration does not depend on external network access[cite: 12, 16].

## Individual Responsibility

Each team member reviewed and tested the parts they integrated and can explain how the code, database schema, validation, sessions, and templates work during the defense[cite: 12].