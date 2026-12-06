#!/usr/bin/env bash
# Builds the web app in mock mode for the browser flow tests (#435): the API is answered in
# the browser by web/src/shared/mocks, so no services are needed. Makes the standalone
# server playwright.flows.config.ts starts (web/.next/standalone/server.js).
# Needs web's dependencies installed (cd web && npm ci).
set -euo pipefail
cd "$(dirname "$0")/../web"
NEXT_PUBLIC_API_MOCKING=enabled npm run build
# The standalone server serves these from its own folder, so they're copied next to it.
cp -r .next/static .next/standalone/.next/static
cp -r public .next/standalone/public
