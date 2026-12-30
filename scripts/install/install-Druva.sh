#!/bin/bash
########################################################
# Druva inSync Client Install (Linux)
# Installs the newest supported inSync client, only when
# a user is logged in to a desktop session.
# Author: Calvin Payton
# v.01 12/2026
########################################################
# Requires: root, x86_64, systemd (loginctl), curl, jq.
# Supports: Ubuntu, RHEL, CentOS.
# Exit codes: 0 installed, 1 error,
#             2 no desktop user (safe to retry later).

set -euo pipefail

readonly CATALOG_URL="https://downloads.druva.com/insync/js/data.json"
readonly TRUSTED_PREFIX="https://downloads.druva.com/"
readonly MIN_USER_UID=1000  # Lower UIDs are system accounts

########################################################
# Logging
########################################################

# Write a timestamped message to stderr.
# Args: message text.
log() {
    printf '%s %s\n' "$(date '+%F %T')" "$*" >&2
}

# Log an error and stop the script.
# Args: message text. Exits with status 1.
die() {
    log "ERROR: $*"
    exit 1
}

########################################################
# Pre-flight Checks
########################################################

# Check for a logged-in desktop user.
# Args: lowest UID that counts as a person.
# Returns: 0 if found, 1 otherwise.
hasDesktopUser() {
    local minUid="$1" sessionId props uid

    while read -r sessionId _; do
        props=$(loginctl show-session "$sessionId" \
            -p User -p Class -p Type -p State) || continue

        # Skips login screens, SSH and closing sessions.
        grep -qx 'Class=user' <<<"$props" || continue
        grep -qxE 'Type=(x11|wayland)' <<<"$props" || continue
        grep -qxE 'State=(active|online)' <<<"$props" || continue

        uid=$(sed -n 's/^User=//p' <<<"$props")
        if (( uid >= minUid )); then
            return 0
        fi
    done < <(loginctl list-sessions --no-legend)

    return 1
}

# Confirm that required commands exist.
# Args: command names. Exits if any is missing.
requireCommands() {
    local name
    for name in "$@"; do
        command -v "$name" >/dev/null ||
            die "Missing required command: $name"
    done
}

# Read the distribution ID and release number.
# Args: path to an os-release file.
# Output: "<id> <release>".
readOsRelease() {
    # Subshell keeps the file's variables contained.
    ( . "$1" && printf '%s %s\n' "$ID" "$VERSION_ID" )
}

# Map a distribution ID to Druva's catalog names.
# Args: distribution ID.
# Output: "<catalog title> <package extension>".
mapDistro() {
    case "$1" in
        ubuntu) echo "Ubuntu deb" ;;
        rhel)   echo "RHEL rpm" ;;
        centos) echo "CentOS rpm" ;;
        *)      die "Unsupported distribution: $1" ;;
    esac
}

########################################################
# Catalog and Download
########################################################

# Choose the newest client that lists this OS release.
# Args: catalog title, extension, OS release.
# Input: catalog JSON on stdin.
# Output: version, URL and checksum, tab separated.
#         Empty if nothing matches.
selectInstaller() {
    local title="$1" extension="$2" release="$3"

    # The file name filter leaves out storage node, edge
    # server and AD connector packages.
    jq -r \
        --arg title "^$title" \
        --arg file "/(inSync|druva-insync-client)[^/]*[.]$extension$" \
        --arg release "(^|[^0-9.])${release//./[.]}([^0-9.]|$)" '
        [ .[]
          | select(.title | test($title; "i"))
          | .installerDetails[]
          | select((.downloadURL // "") | test($file))
          | select((.description // "") | test($release))
        ]
        | sort_by(.version | split(".") | map(tonumber))
        | last // empty
        | [.version, .downloadURL, (.SHA2Checksum // .md5sum)]
        | @tsv'
}

# Fetch a URL over HTTPS.
# Args: URL, output path ("-" for stdout).
# Side effects: network access, may write a file.
fetch() {
    curl --proto '=https' --tlsv1.2 -fsSL --retry 3 \
        --output "$2" "$1"
}

# Verify a file against the published checksum.
# Args: file path, expected hex digest.
# Exits on mismatch or unknown digest type.
verifyChecksum() {
    local file="$1" expected="${2,,}" tool actual

    # Druva's "md5sum" field can hold 40 characters,
    # which is SHA-1 length, so pick the tool by length.
    case "${#expected}" in
        32) tool=md5sum ;;
        40) tool=sha1sum ;;
        64) tool=sha256sum ;;
        *)  die "Unrecognized checksum: $expected" ;;
    esac

    actual=$("$tool" "$file" | cut -d' ' -f1)
    [[ "$actual" == "$expected" ]] ||
        die "Checksum mismatch for $file"
}

########################################################
# Installation
########################################################

# Install a local package and its dependencies.
# Args: package path, extension (deb or rpm).
# Side effects: changes installed system packages.
installPackage() {
    local package="$1" extension="$2"

    if [[ "$extension" == deb ]]; then
        apt-get update
        DEBIAN_FRONTEND=noninteractive \
            apt-get install -y "$package"
    elif command -v dnf >/dev/null; then
        dnf install -y "$package"
    else
        yum install -y "$package"
    fi
}

########################################################
# Main
########################################################

# Run the checks, then download, verify and install.
# Args: none. Exit codes are listed in the header.
main() {
    local osInfo distroId release distro title extension
    local catalog selection version url checksum
    local workDir package

    (( EUID == 0 )) || die "Run this script as root."
    requireCommands loginctl curl jq

    # Checked first so nothing is downloaded otherwise.
    if ! hasDesktopUser "$MIN_USER_UID"; then
        log "No desktop user is logged in. Nothing done."
        exit 2
    fi

    [[ "$(uname -m)" == x86_64 ]] ||
        die "Only x86_64 is supported."

    osInfo=$(readOsRelease /etc/os-release)
    read -r distroId release <<<"$osInfo"
    distro=$(mapDistro "$distroId")
    read -r title extension <<<"$distro"

    catalog=$(fetch "$CATALOG_URL" -)
    selection=$(selectInstaller \
        "$title" "$extension" "$release" <<<"$catalog")
    [[ -n "$selection" ]] ||
        die "No inSync client listed for $title $release."
    IFS=$'\t' read -r version url checksum <<<"$selection"

    # Refuse links that point away from Druva.
    [[ "$url" == "$TRUSTED_PREFIX"* ]] ||
        die "Untrusted download URL: $url"

    workDir=$(mktemp -d)
    trap "rm -rf -- '$workDir'" EXIT
    chmod 755 "$workDir"  # Lets apt's _apt user read it
    package="$workDir/${url##*/}"

    log "Downloading inSync $version for $title $release."
    fetch "$url" "$package"
    verifyChecksum "$package" "$checksum"

    log "Installing $package."
    installPackage "$package" "$extension"
    log "inSync $version installed."
}

main "$@"

sleep 30

/etc/druva/inSync --tokenv4 __SECRET:DRUVA_TOKEN__ --master "cloud.druva.com:443"