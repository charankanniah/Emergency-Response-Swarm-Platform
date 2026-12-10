# ReliefGrid Frontend (`reliefgrid-frontend`)

React 18 + Vite + TypeScript + Tailwind CSS + Leaflet + Recharts frontend for ReliefGrid.

## Local Setup

```bash
npm install
copy .env.example .env   # or cp .env.example .env
npm run dev
```

## Tests & Production Build

```bash
npm test
npm run build
```

## Vercel Deployment

- **Root Directory**: `reliefgrid-frontend`
- **Build Command**: `npm run build`
- **Output Directory**: `dist`
- **Env Var**: `VITE_API_BASE_URL=https://your-swarmcore-api.onrender.com`
- `vercel.json` handles SPA client-side routing rewrites to `/index.html`.
