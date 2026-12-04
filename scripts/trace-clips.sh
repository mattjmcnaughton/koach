#!/usr/bin/env bash
# Turn each failing test's Playwright trace into video clips, one per page, next
# to its trace.zip. Traces hold a timestamped frame each time a page repaints,
# for every page a test opens, including the pages specs open themselves, which
# Playwright's own video recording only finalises when the spec closes them.
# Uses the ffmpeg `playwright install chromium` downloads, which reads frames
# only from a pipe, as Playwright's own recorder feeds it.
# Usage: scripts/trace-clips.sh <playwright output dir>
set -euo pipefail

ffmpeg=$(ls ~/.cache/ms-playwright/ffmpeg-*/ffmpeg-linux 2>/dev/null | head -1)
ffmpeg=${ffmpeg:-ffmpeg}
fps=25

find "${1:?usage: trace-clips.sh <dir>}" -name trace.zip | while read -r trace; do
  frames=$(mktemp -d)
  unzip -q -o "$trace" 'resources/page@*.jpeg' -d "$frames" 2>/dev/null || true
  # Frame names are page@<page id>-<epoch ms>.jpeg.
  for page in $(ls "$frames/resources" 2>/dev/null | sed -E 's/-[0-9]+\.jpeg$//' | sort -u); do
    shots=$(ls "$frames/resources/$page"-*.jpeg | sort -t- -k2 -n)
    # Each frame repeats until the next one, at most 3 s so idle waits stay
    # short; the last one holds for a second.
    {
      previous=""
      for frame in $shots "end"; do
        if [ -n "$previous" ]; then
          if [ "$frame" = end ]; then
            gap=1000
          else
            ms=${frame##*-}
            gap=$((${ms%.jpeg} - previous_ms))
          fi
          [ "$gap" -gt 3000 ] && gap=3000
          for _ in $(seq $(((gap * fps + 999) / 1000))); do cat "$previous"; done
        fi
        [ "$frame" = end ] && break
        previous=$frame
        previous_ms=${frame##*-}
        previous_ms=${previous_ms%.jpeg}
      done
    } | "$ffmpeg" -loglevel error -y -f image2pipe -framerate "$fps" -c:v mjpeg -i pipe:0 \
      -an -c:v vp8 -b:v 1M -deadline realtime -speed 8 \
      -vf "pad=ceil(iw/2)*2:ceil(ih/2)*2" \
      "$(dirname "$trace")/${page//@/-}.webm"
  done
  rm -rf "$frames"
done
