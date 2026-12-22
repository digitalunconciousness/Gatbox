#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# archive/install.sh — the GATBOX archive, installed in its own container from a checkout of this repository.
#
#   git clone https://github.com/digitalunconciousness/Gatbox.git && cd Gatbox
#   sudo bash archive/install.sh                    # install (or update: re-run it after a `git pull`)
#   bash archive/install.sh --check                 # what a run would change; no root, nothing changed
#   sudo bash archive/install.sh --allow-unmounted  # /srv/archive isn't a mount point (a test box only)
#
# Idempotent: a re-run changes nothing unless the checkout or archive.conf changed, and restarts the service only then.
# It needs no internet once the packages are there. It does NOT touch Proxmox or Cloudflare: archive/RUNBOOK.md writes those
# steps out. The owner runs this herself, in the container; nothing else does.
#
# What it does:
#   1  packages: python3, poppler-utils (page images of a PDF for the pages), curl  (skipped when present)
#   2  the gatbox-archive user, and /srv/archive (its own mount point: it refuses a plain directory, or the root disk would
#      silently fill)
#   3  the files from this checkout (the table below), the pages' two fonts (pinned by sha256, fetched once: an offline
#      re-run needs nothing) and /etc/gatbox-archive/archive.conf (only if absent)
#   4  the service: enabled, started, restarted only when its files or archive.conf changed (the service reads the conf
#      when it starts, so an edit to it means nothing until then; /var/lib/gatbox-archive/conf.sha256 remembers which
#      conf the service was last started with). And gatbox-archive-sweep.timer, enabled: the integrity sweep every 4 hours,
#      each stored file re-hashed once a week (gatboxarchive/sweep.py)
#
# Test knobs: ARCHIVE_PREFIX=DIR installs under DIR and ARCHIVE_NO_SYSTEM=1 skips users, packages and systemctl;
# ARCHIVE_FONTS_BASE=URL and ARCHIVE_FONTS_TABLE=FILE point the font fetch at a local copy and its own checksums.
set -euo pipefail

REPO=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
PREFIX=${ARCHIVE_PREFIX:-}
NO_SYSTEM=${ARCHIVE_NO_SYSTEM:-}
DATA=${ARCHIVE_DATA:-/srv/archive}
CHECK=0; UNMOUNTED=0
for a in "$@"; do
    case "$a" in
        --check) CHECK=1 ;;
        --allow-unmounted) UNMOUNTED=1 ;;
        -h|--help) sed -n '3,21p' "$0"; exit 0 ;;
        *) echo "unknown option: $a" >&2; exit 2 ;;
    esac
done

# repo path -> installed path, mode
MANIFEST="
backend/gatboxlib/__init__.py                  /usr/local/lib/gatbox/gatboxlib/__init__.py           644
backend/gatboxlib/library.py                   /usr/local/lib/gatbox/gatboxlib/library.py            644
backend/gatboxlib/filestore.py                 /usr/local/lib/gatbox/gatboxlib/filestore.py          644
backend/gatboxlib/sparse.py                    /usr/local/lib/gatbox/gatboxlib/sparse.py             644
backend/gatboxlib/sweep.py                     /usr/local/lib/gatbox/gatboxlib/sweep.py              644
archive/gatboxarchive/__init__.py              /usr/local/lib/gatbox/gatboxarchive/__init__.py       644
archive/gatboxarchive/api.py                   /usr/local/lib/gatbox/gatboxarchive/api.py            644
archive/gatboxarchive/cli.py                   /usr/local/lib/gatbox/gatboxarchive/cli.py            644
archive/gatboxarchive/pages.py                 /usr/local/lib/gatbox/gatboxarchive/pages.py          644
archive/gatboxarchive/server.py                /usr/local/lib/gatbox/gatboxarchive/server.py         644
archive/gatboxarchive/tokens.py                /usr/local/lib/gatbox/gatboxarchive/tokens.py         644
archive/gatboxarchive/diskstore.py             /usr/local/lib/gatbox/gatboxarchive/diskstore.py      644
archive/gatboxarchive/sweep.py                 /usr/local/lib/gatbox/gatboxarchive/sweep.py          644
archive/static/archive.css                     /usr/local/share/gatbox-archive/static/archive.css    644
archive/static/archive.js                      /usr/local/share/gatbox-archive/static/archive.js     644
archive/gatbox-archive                         /usr/local/bin/gatbox-archive                         755
archive/gatbox-archive.service                 /etc/systemd/system/gatbox-archive.service            644
archive/gatbox-archive-sweep.service           /etc/systemd/system/gatbox-archive-sweep.service      644
archive/gatbox-archive-sweep.timer             /etc/systemd/system/gatbox-archive-sweep.timer        644
"
# The pages' fonts: Chakra Petch + Share Tech Mono (SIL OFL, the design tokens' fonts), the same google/fonts commit and
# checksums as the deck's bootstrap. The archive serves them itself (no CDN); without them the pages use system fonts.
FONTS_REV=23e54b51ddffbc7713c583748e3bd86f62b1fa4a
FONTS_BASE=${ARCHIVE_FONTS_BASE:-https://raw.githubusercontent.com/google/fonts/$FONTS_REV}
FONTDIR=/usr/local/share/gatbox-archive/static/fonts
if [ -n "${ARCHIVE_FONTS_TABLE:-}" ]; then FONTS=$(cat "$ARCHIVE_FONTS_TABLE"); else FONTS="
ofl/chakrapetch/ChakraPetch-SemiBold.ttf      ChakraPetch-SemiBold.ttf   45264de3204ddbd5fb3e14a2402acd5c630d16650ae5fc221d2c52da46a6734b
ofl/chakrapetch/OFL.txt                       ChakraPetch-OFL.txt        13831d02389d917d22fcfa6c79f98f8acbf61d230add0e73a4d4dc5f3bfb9e56
ofl/sharetechmono/ShareTechMono-Regular.ttf   ShareTechMono-Regular.ttf  9ceab1f87414829af259c0f537573ae03ef7dd3147c0b27a36a1a0beb6732677
ofl/sharetechmono/OFL.txt                     ShareTechMono-OFL.txt      9d96f445b6e9c701428811d0177f894874f8d6f07ecc30d568c506542368f3ff
"; fi
WANT_FONTS=1
[ -z "$NO_SYSTEM" ] || [ -n "${ARCHIVE_FONTS_BASE:-}" ] || WANT_FONTS=0      # a test run has no network unless it brings its own copy
CONF_EXAMPLE=archive/archive.conf.example
CONF=/etc/gatbox-archive/archive.conf
UNIT=/etc/systemd/system/gatbox-archive.service
DROPIN=/etc/systemd/system/gatbox-archive.service.d/private.conf
SWEEP_DROPIN=/etc/systemd/system/gatbox-archive-sweep.service.d/disks.conf
STAMP=/var/lib/gatbox-archive/conf.sha256       # the checksum of the archive.conf the service was last started with

log() { printf '  %s\n' "$*"; }
changed_files=()
sweep_changed=()     # the sweep's own units: they need a daemon-reload and the timer, not a restart of the archive
DIFFS=()

conf_sum() {   # the checksum of archive.conf; prints nothing and fails when there is none yet
    [ -f "$PREFIX$CONF" ] && sha256sum < "$PREFIX$CONF" | cut -d' ' -f1
}
conf_changed() {   # true when archive.conf exists and isn't the one the service was last started with (no stamp counts as changed)
    local now
    now=$(conf_sum) || return 1
    [ "$now" != "$(cat "$PREFIX$STAMP" 2>/dev/null)" ]
}
stamp_conf() {   # remember the conf as the one the service is running with
    mkdir -p "$(dirname "$PREFIX$STAMP")" && conf_sum > "$PREFIX$STAMP"
}

differs() {   # <repo path> <installed path>: true when the installed file is missing or different
    [ ! -f "$PREFIX$2" ] || ! cmp -s "$REPO/$1" "$PREFIX$2"
}

font_good() {   # <local name> <sha256>: the installed font is the pinned one
    echo "$2  $PREFIX$FONTDIR/$1" | sha256sum -c --status 2>/dev/null
}
fetch_font() {   # <path in google/fonts> <local name> <sha256>
    local f="$PREFIX$FONTDIR/$2"
    font_good "$2" "$3" && return 0
    mkdir -p "$PREFIX$FONTDIR"
    curl -fsSL --retry 2 -o "$f.part" "$FONTS_BASE/$1" \
        && echo "$3  $f.part" | sha256sum -c --status && mv "$f.part" "$f" && chmod 644 "$f" && return 0
    rm -f "$f.part"
    return 1
}

# --- what would change ---------------------------------------------------------------------------------------------
while read -r src dst mode; do
    [ -n "$src" ] || continue
    [ -f "$REPO/$src" ] || { echo "the checkout has no $src" >&2; exit 1; }
    if differs "$src" "$dst"; then
        DIFFS+=("install    $dst")
        case "$dst" in */gatbox-archive-sweep.*) sweep_changed+=("$dst") ;; *) changed_files+=("$dst") ;; esac
    fi
done <<<"$MANIFEST"
[ -f "$PREFIX$CONF" ] || DIFFS+=("create     $CONF (from $CONF_EXAMPLE; never overwritten after this)")
if [ "$WANT_FONTS" = 1 ]; then
    while read -r path name sum; do
        [ -n "$name" ] || continue
        font_good "$name" "$sum" || DIFFS+=("fetch      $FONTDIR/$name")
    done <<<"$FONTS"
fi

private_allow=""
disks_dir=""
if [ -f "$PREFIX$CONF" ]; then
    private_allow=$(sed -n 's/^ARCHIVE_PRIVATE_ALLOW=//p' "$PREFIX$CONF" | head -1 | tr -d ' "')
    disks_dir=$(sed -n 's/^ARCHIVE_DISKS=//p' "$PREFIX$CONF" | head -1 | tr -d ' "')
fi
case "$disks_dir" in
    "") ;;
    /*) ;;
    *) echo "ARCHIVE_DISKS must be an absolute path, got '$disks_dir'" >&2; exit 1 ;;
esac
# The drop-in: the private network the listener may answer, and the deck's disk images folder (the unit may write only /srv/archive).
want_dropin=""
if [ -n "$private_allow" ] || [ -n "$disks_dir" ]; then
    want_dropin="[Service]"
    [ -n "$private_allow" ] && want_dropin=$(printf '%s\nIPAddressAllow=%s' "$want_dropin" "$private_allow")
    [ -n "$disks_dir" ] && want_dropin=$(printf '%s\nReadWritePaths=%s' "$want_dropin" "$disks_dir")
fi
have_dropin=""
[ -f "$PREFIX$DROPIN" ] && have_dropin=$(cat "$PREFIX$DROPIN")
[ "$want_dropin" = "$have_dropin" ] || DIFFS+=("drop-in    $DROPIN (${want_dropin:+$(printf '%s' "$want_dropin" | tail -n +2 | tr '\n' ' ')}${want_dropin:-removed})")
# The sweep moves a damaged disk image aside, into <disks>/damaged/, so it may write the disk images folder too.
want_sweep_dropin=""
[ -z "$disks_dir" ] || want_sweep_dropin=$(printf '[Service]\nReadWritePaths=%s' "$disks_dir")
have_sweep_dropin=""
[ -f "$PREFIX$SWEEP_DROPIN" ] && have_sweep_dropin=$(cat "$PREFIX$SWEEP_DROPIN")
[ "$want_sweep_dropin" = "$have_sweep_dropin" ] \
    || DIFFS+=("drop-in    $SWEEP_DROPIN (${want_sweep_dropin:+ReadWritePaths=$disks_dir}${want_sweep_dropin:-removed})")
# The folder must be the service's: a fresh Proxmox mount point is root's, and the archive would then fail to start (the owner's
# container, 2026-11-17). So an existing folder with another owner is put right too, not only a missing one.
disks_owner_ok() { [ "$(stat -c %U:%G "$disks_dir" 2>/dev/null)" = "gatbox-archive:gatbox-archive" ]; }
if [ -z "$NO_SYSTEM" ] && [ -n "$disks_dir" ]; then
    if [ ! -d "$disks_dir" ]; then DIFFS+=("create     $disks_dir (the deck's disk images)")
    elif ! disks_owner_ok; then DIFFS+=("chown      $disks_dir to gatbox-archive (it is $(stat -c %U:%G "$disks_dir"))"); fi
fi
! conf_changed || DIFFS+=("restart    gatbox-archive (archive.conf changed since the service was last started)")

if [ -z "$NO_SYSTEM" ]; then
    command -v pdftoppm >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1 && command -v curl >/dev/null 2>&1 \
        || DIFFS+=("apt        python3 poppler-utils curl ca-certificates")
    getent passwd gatbox-archive >/dev/null || DIFFS+=("create     user gatbox-archive")
    systemctl is-enabled --quiet gatbox-archive-sweep.timer 2>/dev/null || DIFFS+=("enable     gatbox-archive-sweep.timer")
    mountpoint -q "$DATA" 2>/dev/null || { [ "$UNMOUNTED" = 1 ] || DIFFS+=("REFUSE     $DATA is not a mount point (--allow-unmounted for a test box)"); }
fi

if [ "$CHECK" = 1 ]; then
    if [ "${#DIFFS[@]}" = 0 ]; then echo "archive: nothing to change"; else printf 'archive would:\n'; printf '  %s\n' "${DIFFS[@]}"; fi
    exit 0
fi

if [ -z "$NO_SYSTEM" ] && [ "$(id -u)" != 0 ]; then echo "run it with sudo (or --check to look)" >&2; exit 1; fi
if [ -z "$NO_SYSTEM" ] && ! mountpoint -q "$DATA" 2>/dev/null && [ "$UNMOUNTED" != 1 ]; then
    echo "$DATA is not a mount point. Create the data mount in Proxmox first (RUNBOOK step 1), or pass --allow-unmounted on a test box." >&2
    exit 1
fi

# --- 1, 2: packages, user, data -----------------------------------------------------------------------------------------
if [ -z "$NO_SYSTEM" ]; then
    if ! { command -v pdftoppm >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1 && command -v curl >/dev/null 2>&1; }; then
        log "apt: python3 poppler-utils curl ca-certificates"
        apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 poppler-utils curl ca-certificates
    fi
    getent passwd gatbox-archive >/dev/null || {
        useradd --system --home-dir "$DATA" --no-create-home --shell /usr/sbin/nologin gatbox-archive && log "user gatbox-archive"; }
    install -d -m 0750 -o gatbox-archive -g gatbox-archive "$DATA"
    if [ -n "$disks_dir" ] && { [ ! -d "$disks_dir" ] || ! disks_owner_ok; }; then
        # install -d sets the owner and mode on a folder that is already there (a mount point) as well as making a missing one
        install -d -m 0750 -o gatbox-archive -g gatbox-archive "$disks_dir" && log "$disks_dir is the service's (the deck's disk images)"
        restart_disks=1
    fi
fi

# --- 3: files -----------------------------------------------------------------------------------------------------------------
while read -r src dst mode; do
    [ -n "$src" ] || continue
    if differs "$src" "$dst"; then
        install -D -m "$mode" "$REPO/$src" "$PREFIX$dst" && log "installed $dst"
    fi
done <<<"$MANIFEST"
fonts_fetched=0
if [ "$WANT_FONTS" = 1 ]; then
    fonts_ok=1
    while read -r path name sum; do
        [ -n "$name" ] || continue
        if ! font_good "$name" "$sum"; then
            if fetch_font "$path" "$name" "$sum"; then log "font $name"; fonts_fetched=$((fonts_fetched + 1)); else fonts_ok=0; fi
        fi
    done <<<"$FONTS"
    [ "$fonts_ok" = 1 ] || log "!! couldn't fetch the fonts (no internet?). The pages use system fonts until a re-run gets them."
fi
if [ ! -f "$PREFIX$CONF" ]; then
    install -D -m 0644 "$REPO/$CONF_EXAMPLE" "$PREFIX$CONF" && log "created $CONF: look it over; a later change to it restarts the service on the next run of this script"
fi
if [ "$want_dropin" != "$have_dropin" ]; then
    if [ -n "$want_dropin" ]; then
        mkdir -p "$(dirname "$PREFIX$DROPIN")" && printf '%s\n' "$want_dropin" > "$PREFIX$DROPIN" && log "drop-in $DROPIN: $(printf '%s' "$want_dropin" | tail -n +2 | tr '\n' ' ')"
    else
        rm -f "$PREFIX$DROPIN" && log "removed $DROPIN"
    fi
    changed_files+=("$DROPIN")
fi
if [ "$want_sweep_dropin" != "$have_sweep_dropin" ]; then
    if [ -n "$want_sweep_dropin" ]; then
        mkdir -p "$(dirname "$PREFIX$SWEEP_DROPIN")" && printf '%s\n' "$want_sweep_dropin" > "$PREFIX$SWEEP_DROPIN" \
            && log "drop-in $SWEEP_DROPIN: ReadWritePaths=$disks_dir"
    else
        rm -f "$PREFIX$SWEEP_DROPIN" && log "removed $SWEEP_DROPIN"
    fi
    sweep_changed+=("$SWEEP_DROPIN")
fi

# --- 4: the service ----------------------------------------------------------------------------------------------------------
# The conf is read when the service starts. If it is not the one the service was last started with, restart. The stamp is
# written only after a restart that worked, so a failed one is tried again by the next run.
restart_conf=0
if conf_changed; then restart_conf=1; fi
if [ -z "$NO_SYSTEM" ]; then
    if [ "${#changed_files[@]}" -gt 0 ] || [ "$restart_conf" = 1 ] || [ "${restart_disks:-0}" = 1 ] || ! systemctl is-enabled --quiet gatbox-archive 2>/dev/null; then
        systemctl daemon-reload
        systemctl enable gatbox-archive >/dev/null 2>&1 || true
        if systemctl restart gatbox-archive; then
            stamp_conf
            if [ "$restart_conf" = 1 ]; then log "gatbox-archive (re)started: archive.conf changed"; else log "gatbox-archive (re)started"; fi
        else
            log "!! gatbox-archive did not restart: journalctl -u gatbox-archive"
        fi
    fi
    # The sweep: a timer, never started here (a first sweep of a full archive reads every image; it waits for the timer).
    if [ "${#sweep_changed[@]}" -gt 0 ] || ! systemctl is-enabled --quiet gatbox-archive-sweep.timer 2>/dev/null; then
        systemctl daemon-reload
        if systemctl enable --now gatbox-archive-sweep.timer >/dev/null 2>&1; then log "gatbox-archive-sweep.timer enabled"
        else log "!! gatbox-archive-sweep.timer was not enabled: systemctl status gatbox-archive-sweep.timer"; fi
    fi
    # "active" is true for a moment even when the service is about to crash and restart (Restart=always), so ask it: health
    # on the tunnel port, a few tries while it starts.
    bind=$(sed -n 's/^ARCHIVE_TUNNEL_BIND=//p' "$PREFIX$CONF" | head -1 | tr -d ' "'); bind=${bind:-127.0.0.1:8080}
    up=0
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        if curl -fsS --max-time 2 "http://$bind/api/v1/health" >/dev/null 2>&1; then up=1; break; fi
        sleep 1
    done
    if [ "$up" = 1 ]; then log "gatbox-archive is running on $bind"
    else log "!! gatbox-archive is NOT answering on $bind: journalctl -u gatbox-archive -n 30"; fi
elif [ "$restart_conf" = 1 ]; then
    stamp_conf                    # a test run has no service: take the conf as the one it started with
fi

if [ "${#changed_files[@]}" = 0 ] && [ "${#sweep_changed[@]}" = 0 ] && [ "$fonts_fetched" = 0 ] && [ "$restart_conf" = 0 ] \
        && [ -f "$PREFIX$CONF" ]; then
    echo "archive: nothing to change"
fi
echo "Next: archive/RUNBOOK.md (the Cloudflare tunnel and Access, the tokens)."
