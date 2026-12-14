# Interface web : build Vite, puis fichiers statiques servis par nginx, qui
# relaie /api, /media et /admin vers l'API (service « backend »).

FROM node:22-bookworm-slim AS build
WORKDIR /app

# Le gestionnaire de paquets suit le fichier de verrouillage présent.
COPY package.json pnpm-lock.yaml* package-lock.json* ./
RUN set -eu; \
    if [ -f pnpm-lock.yaml ]; then \
        npm install -g pnpm@10 >/dev/null; \
        pnpm install --frozen-lockfile || pnpm install --no-frozen-lockfile; \
    elif [ -f package-lock.json ]; then \
        npm ci || npm install; \
    else \
        npm install; \
    fi

COPY . .
RUN if [ -f pnpm-lock.yaml ]; then pnpm run build; else npm run build; fi

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
