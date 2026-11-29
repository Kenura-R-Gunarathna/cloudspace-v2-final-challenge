// Default for local `npm run dev` / `npm run build` (outside Docker). The
// Docker image overwrites this file at container start from the
// API_BASE_URL env var - see docker-entrypoint.sh.
// Leave undefined by default so api.js uses import.meta.env.VITE_API_BASE_URL ?? "/api/v1".

