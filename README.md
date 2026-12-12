# sayangchun.github.io

Personal static site: profile, work, updates, reviews and workflow. No build step — plain HTML / CSS / JS, hosted directly on GitHub Pages.

## How updates happen

There is no CMS and no admin panel. The workflow is:

1. Hand the content to an AI (body, title, date, summary, which section it belongs to)
2. The AI edits the HTML / CSS / JS in the repo and commits it
3. Push to GitHub; Pages deploys automatically

**Useful things to state up front:**

| Field | Example |
|------|---------|
| Section | Work / Updates / Workflow / Reviews / Profile |
| Title | *Something* |
| Date | December 12, 2026 |
| Summary | One line for the list page |
| Body | Full text (Markdown or plain text is fine) |
| Extras | Links, whether a detail page is needed, whether navigation or styles change |

## Structure

```
.
├── index.html              # Profile
├── achievements.html       # Work (list)
├── updates.html            # Updates (list)
├── reviews.html            # Reviews (list)
├── workflow.html           # Workflow
├── avatar.png              # Favicon / logo
├── assets/
│   ├── style.css           # Site styles (includes dark mode)
│   ├── nav.js              # Injects the sidebar and highlights the current page
│   ├── reviews.js          # Review filters and counters
│   └── covers/             # Review covers, 3:4
└── posts/
    ├── achievements/       # Work detail pages
    └── reviews/            # Review detail pages
```

- **List pages**: one `.entry` block per record in the matching root-level HTML file.
- **Detail pages**: under `posts/<section>/`, linked from the list title, with a back-link to the parent list.
- **Navigation**: every page just loads `assets/nav.js`; the script resolves links from the site root, so detail pages need no hand-written relative navigation.

## Local preview

Any static server pointed at the repo root works:

```bash
npx serve .
```

Opening `index.html` directly also mostly works, but some paths behave differently under `file://` — prefer a local server.

## Deployment

Push to GitHub, then in the repository's Settings → Pages choose the branch and root directory. The site lives at `https://sayangchun.github.io`.

## License

MIT · Copyright (c) 2026 SayangChun
