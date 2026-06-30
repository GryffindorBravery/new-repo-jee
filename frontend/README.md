# Frontend

A single self-contained file: `index.html` (HTML + CSS + vanilla JavaScript).
No build step, no Node.js, no framework — it talks directly to the FastAPI
backend over `fetch()`.

The only external dependencies are loaded from a CDN at runtime:
- Google Fonts (Inter)
- Chart.js (for the results dashboard charts)

## How it's served

`app/main.py` mounts this folder at `/static` and serves `index.html`
directly at `/`. There is nothing to install or build — just start the
backend (`./start.sh` or `uvicorn app.main:app`) and open
`http://localhost:8000/`.

## Structure

The app is a tiny hash-based single-page app:
- `#home`, `#questionnaire`, `#predict`, `#results`, `#upload` are the
  five views, each a `<div class="view">` toggled via `navigate(view)`.
- `navigate()` keeps `window.location.hash` in sync with the visible view,
  so the URL always reflects the current screen and survives a refresh.
- The latest prediction result is cached in `sessionStorage` (key
  `jee_predictions_v1`) so refreshing the page or returning to `#results`
  later in the same tab restores the results without re-submitting the
  form.
