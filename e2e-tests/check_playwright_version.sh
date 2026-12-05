#!/bin/sh
# Fails if Playwright is older than its latest release published at least 7 days ago.
# Each Playwright release ships its own Chromium build: an outdated Playwright means
# e2e tests run on an outdated Chromium, which can hide bugs that real users hit.
# The 7 days match Dependabot's cooldown (.github/dependabot.yml).
# Run from the e2e-tests directory. Requires npm and jq.

COOLDOWN_DAYS=7
outdated=0

for pkg in @playwright/test playwright; do
    installed=$(jq -r --arg pkg "$pkg" '.packages["node_modules/" + $pkg].version' package-lock.json)

    # Highest stable version (no alpha/beta) published more than COOLDOWN_DAYS ago
    required=$(npm view "$pkg" time --json \
        | jq -r --argjson days "$COOLDOWN_DAYS" '
            (now - $days * 86400 | todate) as $cutoff
            | to_entries[]
            | select(.key | test("^[0-9]+\\.[0-9]+\\.[0-9]+$"))
            | select(.value < $cutoff)
            | .key' \
        | sort -V | tail -n 1)

    if [ -z "$required" ]; then
        echo "::error::Could not fetch the published versions of $pkg from npm."
        exit 1
    fi

    echo "$pkg: installed $installed, latest release older than $COOLDOWN_DAYS days: $required"

    oldest=$(printf '%s\n%s\n' "$installed" "$required" | sort -V | head -n 1)
    if [ "$installed" != "$required" ] && [ "$oldest" = "$installed" ]; then
        echo "::error::$pkg $installed is outdated, upgrade it to $required or later in e2e-tests/package.json and package-lock.json."
        outdated=1
    fi
done

exit $outdated
