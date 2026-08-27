# UI — React Application

Frontend built with **React + Vite**.

## Structure
```
ui/
├─ public/                  # Static assets
├─ src/
│  ├─ assets/               # Images, fonts, icons
│  ├─ components/           # Reusable UI components
│  │  ├─ common/            # Buttons, inputs, modals
│  │  └─ feature-specific/  # Feature-scoped components
│  ├─ pages/                # Page-level components
│  │  ├─ Home/
│  │  ├─ Login/
│  │  └─ Dashboard/
│  ├─ layouts/              # Page layout wrappers
│  ├─ hooks/                # Custom React hooks
│  ├─ services/             # API client and service calls
│  ├─ context/              # React Context providers
│  ├─ store/                # Zustand global store
│  ├─ utils/                # Utility functions
│  ├─ styles/               # Global CSS
│  ├─ App.jsx
│  └─ main.jsx
├─ tests/                   # Unit and integration tests (Vitest)
├─ e2e/                     # End-to-end tests (Playwright)
└─ docs/                    # UI-specific documentation
```

## Scripts
| Command            | Description              |
|--------------------|--------------------------|
| `npm run dev`      | Start dev server         |
| `npm run build`    | Production build         |
| `npm run test`     | Run unit/integration tests |
| `npm run e2e`      | Run Playwright e2e tests |
| `npm run lint`     | Run ESLint               |

## How to run (Windows 11)

1. Open cmd
2. cd apps/ui 
3. npm install (only for the first time and after adding any new dependency)
4. npm run dev
5. Then visit http://localhost:3000
6. Log in with admin@llmgateway.local / admin123 (or viewer@llmgateway.local / viewer123 for read-only)
7. Use one of the seeded API keys (llmgw_pr_..., etc.) in the Playground.
