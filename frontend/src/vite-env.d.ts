/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the Django API (empty = same origin, proxied by Vite in dev). */
  readonly VITE_API_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
