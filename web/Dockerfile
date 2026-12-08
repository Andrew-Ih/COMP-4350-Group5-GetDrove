# Image for the Next.js frontend (issue #107). Build from the repo root with Compose,
# or directly:  docker build -t getdrove-web web/
#
# Three stages: install dependencies, build, then a small runtime image that holds only
# Next.js' standalone server (no node_modules), running as a non-root user.

# The Node image is written out in each FROM line (not an ARG) so Dependabot can see it and
# open a PR when there's an update (#179). Change all three lines together.

# ---- 1. Dependencies (cached until package.json or package-lock.json change)
FROM node:24-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# ---- 2. Build
FROM node:24-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
# NEXT_PUBLIC_ values are built into the browser code, so they're needed here, not at run
# time. Stripe's publishable key is public by design (the secret key never comes here).
ARG NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY=""
ENV NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY=$NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# ---- 3. Runtime
FROM node:24-alpine AS runtime
# The server only needs node: remove npm, npx and corepack, which carry their own
# dependencies (Trivy flagged npm's copy of tar), and take Alpine's security fixes.
RUN apk upgrade --no-cache \
 && rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
      /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0

COPY --from=build --chown=node:node /app/public ./public
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static

USER node
EXPOSE 3000
CMD ["node", "server.js"]
