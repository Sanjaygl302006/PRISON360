# PRISON360 — Accessibility Checklist (`ACCESSIBILITY_CHECKLIST.md`)

- [x] **Skip Link & Landmarks**: `Skip to main content` link targeting `#main-content`, `<header>`, `<nav aria-label="Primary navigation">`, `<nav aria-label="Breadcrumb">`, `<main>`.
- [x] **Active Route Indicator**: `aria-current="page"` on active navigation links.
- [x] **Keyboard & Focus**: Visible `#138A50` `:focus-visible` outline on all interactive elements; `Escape` closes mobile drawer and `ConfirmDialog`.
- [x] **ARIA & Live Regions**: `role="alert"` on error banners and live popups, `role="status"` + `aria-live="polite"` on toast banners, `role="dialog"` + `aria-modal="true"` on confirmation dialogs.
- [x] **Non-Color Indicators**: Severity and status badges always render text labels alongside color.
- [x] **Reduced Motion**: `@media (prefers-reduced-motion: reduce)` disables non-essential animations/transitions in `globals.css`.
- [x] **Multilingual UI**: EN / ಕನ್ನಡ switchable navigation and Unicode rendering without clipping.
