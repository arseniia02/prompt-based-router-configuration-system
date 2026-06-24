# Frontend: Prompt-Based Network Intelligence

React.js + JavaScript + Vite + Tailwind CSS frontend for the router configuration automation coursework.

## Run

```bash
npm install
npm run dev
```

The app expects backend endpoints under `/api` by default. Set `VITE_API_BASE_URL` if the backend runs elsewhere.

## Data Rules

- No fake users, routers, audit events, generated commands, deployment results, or router status are hardcoded.
- Tables show empty states until backend data exists.
- The chat workspace shows no generated result until backend returns one.
- Router secrets are accepted only in secure form inputs and must be handled by backend secret storage.
- The database-facing router credential field is only the credential reference.
- No previous sessions or previous requests pages are included because chat history is not stored.

## Public Entry Flow

- The first screen is `LandingPage.jsx`.
- Login opens `LoginPage.jsx` and protected pages open only after the backend returns an active user with role `ADMIN` or `NETWORK_ENGINEER`.
- Initial Admin Registration opens only when `checkInitialAdminExists()` returns `false`.
- If the backend says an administrator already exists, the user sees: `Initial administrator already exists. Please log in.`
- Normal users cannot self-register.
