#!/usr/bin/env bash
# Builds the standalone prototype into docs/product/koach-prototype.html.
set -euo pipefail
cd "$(dirname "$0")"
pnpm --package=typescript@5.9.3 dlx tsc --noEmit
pnpm dlx esbuild@0.27.2 app.tsx --bundle --minify --format=iife --legal-comments=inline \
  --supported:inline-script=true --define:process.env.NODE_ENV='"production"' --outfile=compiled.js
pnpm dlx --allow-build=@parcel/watcher @tailwindcss/cli@4.1.18 -i style.css -o compiled.css --minify
node embed.mjs ../docs/product/koach-prototype.html
rm -f compiled.js compiled.css
