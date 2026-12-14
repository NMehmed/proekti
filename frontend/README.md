# Frontend

React + TypeScript + Vite, with Material UI for the components.

```bash
npm install      # once
npm run dev      # http://localhost:5173, needs the backend on port 8000
npm run build    # type-checks and builds into dist/
npm run lint
```

- `src/api/` talks to the Django API; `src/api/types.ts` mirrors the schemas in `core/schemas.py`.
- `src/auth/` keeps the signed-in user.
- `src/messages.ts` holds every text the interface shows.
