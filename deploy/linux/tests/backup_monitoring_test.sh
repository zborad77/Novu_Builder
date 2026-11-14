#!/bin/sh
# Copyright (c) 2026 Novusion
# Website: https://novusion.com
# Contact: info@novusion.com
#
# Author: Pavel Dostál
# Project: NovuConstruct
# Module: deploy/linux/tests
# Description: Behaviour test of bin/nc-backup (F9.1) and bin/nc-wg-metrics (F9.3) against
#              stubs of restic, runuser, pg_dump, pg_restore and wg – nothing leaves the host.
# Created: 2026-11-13
#
#   sh deploy/linux/tests/backup_monitoring_test.sh   (part of tests/validate-configs.sh)
#
# Work directory: $NC_BACKUP_TEST_DIR, else a fresh mktemp -d (CI container).
set -eu
D=$(cd "$(dirname "$0")/.." && pwd)
BACKUP="$D/bin/nc-backup"
WGM="$D/bin/nc-wg-metrics"
W=${NC_BACKUP_TEST_DIR:-$(mktemp -d)}
mkdir -p "$W"
W=$(cd "$W" && pwd)
fails=0
ok()  { echo "OK   backup: $*"; }
bad() { echo "FAIL backup: $*"; fails=$((fails + 1)); }

# ── stubs ────────────────────────────────────────────────────────────────────
STUBS="$W/stubs"
rm -rf "${STUBS:?}" "${W:?}/etc" "${W:?}/data" "${W:?}/state" "${W:?}/metrics" "${W:?}/uploaded" "${W:?}/sys" \
  "${W:?}/app" "${W:?}/deploy-state"
mkdir -p "$STUBS" "$W/etc/secrets" "$W/etc/wireguard" "$W/data/garage/data" "$W/uploaded" "$W/app" "$W/deploy-state"
stub() { cat > "$STUBS/$1"; chmod +x "$STUBS/$1"; }

stub runuser <<'EOF'
#!/bin/sh
while [ "$1" != -- ]; do shift; done; shift
exec "$@"
EOF
stub pg_dump <<'EOF'
#!/bin/sh
[ "${STUB_PG_DUMP_FAIL:-0}" = 1 ] && exit 1
printf 'PGDMP-stub'
EOF
stub pg_restore <<'EOF'
#!/bin/sh
exit 0
EOF
# psql: the Alembic revision; STUB_REV_CHANGE=1 → another revision from the 3rd query on
# (a migration during the dump), STUB_NO_ALEMBIC=1 → no alembic_version table
stub psql <<'EOF'
#!/bin/sh
n=$(($(cat "$STUB_PSQL_COUNT" 2>/dev/null || echo 0) + 1)); echo "$n" > "$STUB_PSQL_COUNT"
for a in "$@"; do last=$a; done
case "$last" in
  *to_regclass*) [ "${STUB_NO_ALEMBIC:-0}" = 1 ] && echo f || echo t ;;
  *string_agg*) if [ "${STUB_REV_CHANGE:-0}" = 1 ] && [ "$n" -gt 2 ]; then echo def456; else echo abc123; fi ;;
  *) exit 1 ;;
esac
EOF
stub garage <<'EOF'
#!/bin/sh
echo "garage $* secret=${GARAGE_RPC_SECRET_FILE:-}" >> "$STUB_LOG"
EOF
# restic: every backup gets a new snapshot ID (printed as --json summary) that later
# `snapshots` lists; directories ending in /wireguard or /manifest are copied to $STUB_UPLOADED
stub restic <<'EOF'
#!/bin/sh
echo "restic $*" >> "$STUB_LOG"
for a in "$@"; do
  case "$a" in */wireguard|*/manifest) [ -d "$a" ] && cp "$a"/* "$STUB_UPLOADED"/ 2>/dev/null || true ;; esac
done
for a in "$@"; do
  case "$a" in
    backup)
      [ "${STUB_RESTIC_FAIL:-}" = backup ] && exit 1
      lines=$(wc -l < "$STUB_LOG"); id=$(printf '%08x%056d' "$((lines))" 0)
      [ "${STUB_RESTIC_LOSE:-0}" = 1 ] || echo "$id" >> "$STUB_SNAPS"
      echo '{"message_type":"status","percent_done":1}'
      echo "{\"message_type\":\"summary\",\"files_new\":1,\"snapshot_id\":\"$id\"}"
      exit 0 ;;
    snapshots) printf '['; sed 's/.*/{"id":"&"},/' "$STUB_SNAPS" 2>/dev/null | tr -d '\n'; echo '{}]'; exit 0 ;;
    forget|prune|init) exit 0 ;;
  esac
done
exit 0
EOF
stub wg <<'EOF'
#!/bin/sh
case "$2" in
  wg-nc|wg-down) printf 'PEERKEYA+/=\t1763000000\nPEERKEYB=\t0\n' ;;
  wg-empty) ;;
  *) exit 1 ;;
esac
EOF

printf 'pw\n' > "$W/etc/secrets/RESTIC_PASSWORD"
printf 'key\n' > "$W/etc/secrets/BACKUP_SSH_KEY"
printf '[storage.example.invalid]:23 ssh-ed25519 AAAAstub\n' > "$W/etc/known_hosts"
printf 'NC_X=1\n' > "$W/etc/core.env"
cat > "$W/etc/wireguard/wg-nc.conf" <<'EOF'
[Interface]
Address    = 10.50.0.1/16
PrivateKey = SECRETPRIVATEKEYSECRETPRIVATEKEYSECRETPRIV=
[Peer]
PublicKey    = PEERKEYA+/=
PresharedKey = SECRETPSKSECRETPSKSECRETPSKSECRETPSKSECRET=
EOF

APP_SHA=0123456789abcdef0123456789abcdef01234567
printf 'NC_RELEASE_SHA=%s\nNC_STAGED_AT=x\n' "$APP_SHA" > "$W/app/.nc-release"

export STUB_LOG="$W/restic.log" STUB_UPLOADED="$W/uploaded" STUB_SNAPS="$W/snaps" STUB_PSQL_COUNT="$W/psql.count"
run_backup() {  # run_backup REPO KNOWN_HOSTS [nc-backup args…] → exit code in $rc
  rc=0; repo=$1; kh=$2; shift 2
  rm -f "$STUB_SNAPS" "$STUB_PSQL_COUNT" "$W/uploaded/manifest.json"
  env PATH="$STUBS:$PATH" NC_BACKUP_ENV=/nonexistent \
    RESTIC_REPOSITORY="$repo" RESTIC_PASSWORD_FILE="$W/etc/secrets/RESTIC_PASSWORD" \
    NC_BACKUP_SSH_KEY="$W/etc/secrets/BACKUP_SSH_KEY" NC_BACKUP_KNOWN_HOSTS="$kh" \
    NC_BACKUP_STATE="$W/state" NC_BACKUP_METRICS_DIR="$W/metrics" NC_DATA_ROOT="$W/data" \
    NC_BACKUP_CONFIG_PATHS="$W/etc" NC_BACKUP_SECRETS_DIR="$W/etc/secrets" NC_WG_DIR="$W/etc/wireguard" \
    NC_APP_LINK="$W/app" NC_DEPLOY_STATE="$W/deploy-state" \
    NC_GARAGE_BIN="$STUBS/garage" NC_GARAGE_RPC_SECRET_FILE="$W/etc/secrets/GARAGE_RPC_SECRET" \
    sh "$BACKUP" "$@" > "$W/out.txt" 2>&1 || rc=$?
}
mf() { sed -n "s/^  \"$1\": \"\{0,1\}\([^\",]*\)\"\{0,1\},\{0,1\}\$/\1/p" "$W/uploaded/manifest.json" 2>/dev/null; }
set_tag() { sed -n 's/.*--tag \(nc-set-[0-9TZ]*-[0-9a-f]*\).*/\1/p' "$STUB_LOG" | sort -u; }
metric() { awk -v m="$1" '$1 == m { print $2 }' "$W/metrics/nc_backup.prom" 2>/dev/null; }
REPO=sftp://u1@storage.example.invalid:23/./nc

# 1. a repository on this server is refused (off-host only)
: > "$STUB_LOG"
run_backup /var/backups/restic "$W/etc/known_hosts"
if [ "$rc" -eq 2 ] && [ ! -s "$STUB_LOG" ]; then ok "local repository refused"; else bad "local repository accepted (rc=$rc)"; fi

# 2. no pinned host key → refused
run_backup "$REPO" "$W/etc/missing_known_hosts"
if [ "$rc" -eq 2 ] && [ ! -s "$STUB_LOG" ]; then ok "missing pinned host key refused"; else bad "missing host key accepted (rc=$rc)"; fi

# 3. successful run
: > "$STUB_LOG"
run_backup "$REPO" "$W/etc/known_hosts"
if [ "$rc" -eq 0 ]; then ok "backup run exit 0"; else bad "backup run rc=$rc: $(cat "$W/out.txt")"; fi
[ "$(metric nc_backup_last_run_success)" = 1 ] && ok "metric success 1" || bad "metric success not 1"
first_ok=$(metric nc_backup_last_success_timestamp_seconds)
[ "${first_ok:-0}" -gt 0 ] && ok "last success timestamp set" || bad "last success timestamp missing"
tags=$(set_tag)
case "$tags" in nc-set-*-*) [ "$(printf '%s\n' "$tags" | wc -l)" -eq 1 ] && ok "one common set ID: $tags" || bad "several set IDs: $tags" ;;
  *) bad "no set ID tag" ;; esac
for t in nc-db nc-storage nc-config nc-manifest; do
  grep -q "backup .*--tag $t --tag $tags --tag nc-scheduled" "$STUB_LOG" \
    && ok "restic backup --tag $t in the set" || bad "no restic backup --tag $t with the set tags"
done
mline=$(grep -n "backup .*--tag nc-manifest" "$STUB_LOG" | cut -d: -f1 | head -n 1)
last=$(grep -n "backup .*--tag nc-" "$STUB_LOG" | cut -d: -f1 | tail -n 1)
[ -n "$mline" ] && [ "$mline" = "$last" ] && ok "manifest uploaded last" || bad "manifest not uploaded last"
dline=$(grep -n "backup .*--tag nc-db" "$STUB_LOG" | cut -d: -f1 | head -n 1)
gline=$(grep -n "^garage .*meta snapshot" "$STUB_LOG" | cut -d: -f1 | head -n 1)
sline=$(grep -n "backup .*--tag nc-storage" "$STUB_LOG" | cut -d: -f1 | head -n 1)
[ -n "$gline" ] && [ "$dline" -lt "$gline" ] && [ "$gline" -lt "$sline" ] \
  && ok "dump → garage meta snapshot → object snapshot" || bad "wrong order of dump / meta snapshot / objects"
grep -q "^garage -c .* meta snapshot secret=$W/etc/secrets/GARAGE_RPC_SECRET" "$STUB_LOG" \
  && ok "garage RPC secret passed as file" || bad "garage meta snapshot without the secret file"
[ "$(mf set_id)" = "${tags#nc-set-}" ] && ok "manifest set_id" || bad "manifest set_id '$(mf set_id)'"
[ "$(mf kind)" = scheduled ] && ok "manifest kind scheduled" || bad "manifest kind '$(mf kind)'"
[ "$(mf alembic_revision)" = abc123 ] && ok "manifest Alembic revision" || bad "manifest Alembic revision '$(mf alembic_revision)'"
[ "$(mf app_sha)" = "$APP_SHA" ] && [ "$(mf app_sha_source)" = release ] && ok "manifest application SHA" \
  || bad "manifest application SHA '$(mf app_sha)'"
[ "$(mf dump_sha256)" = "$(printf 'PGDMP-stub' | sha256sum | awk '{print $1}')" ] && ok "manifest dump SHA-256" \
  || bad "manifest dump SHA-256 '$(mf dump_sha256)'"
for t in nc-db nc-storage nc-config; do
  grep -q "\"$t\": \"[0-9a-f]\{64\}\"" "$W/uploaded/manifest.json" 2>/dev/null \
    && ok "manifest snapshot ID $t" || bad "manifest without snapshot ID of $t"
done
grep -q "snapshots --json --tag $tags" "$STUB_LOG" && ok "set verified off-host" || bad "set not verified"
grep -q "NC_BACKUP_SET_ID=${tags#nc-set-}" "$W/state/last-set.env" 2>/dev/null && grep -q "NC_BACKUP_SET_ID=${tags#nc-set-}" "$W/out.txt" \
  && ok "set ID printed and kept in last-set.env" || bad "set ID not reported"
grep -q "StrictHostKeyChecking=yes" "$STUB_LOG" && grep -q "UserKnownHostsFile=$W/etc/known_hosts" "$STUB_LOG" \
  && ok "SFTP pinned host key" || bad "SFTP host key not pinned"
grep -q -- "--exclude $W/etc/secrets" "$STUB_LOG" && ok "secrets excluded" || bad "secrets not excluded"
grep -q "forget .*--tag nc-scheduled --group-by host,paths --keep-daily 7 --keep-weekly 4 --keep-monthly 6" "$STUB_LOG" \
  && grep -q "forget .*--tag nc-predeploy --group-by host,paths --keep-last 10" "$STUB_LOG" && grep -q "restic .* prune" "$STUB_LOG" \
  && ok "retention 7/4/6 + last 10 pre-deploy sets" || bad "retention missing"
if [ -f "$W/uploaded/wg-nc.conf" ] && ! grep -q SECRET "$W/uploaded/wg-nc.conf" \
  && grep -q 'PublicKey    = PEERKEYA' "$W/uploaded/wg-nc.conf"; then
  ok "WireGuard config uploaded without private keys"
else bad "WireGuard private key leaked or config missing"; fi
[ ! -d "$W/state/staging" ] && [ ! -d "$W/state/lock" ] && ok "staging and lock removed" || bad "staging or lock left behind"

# 4. failed pg_dump → exit 1, success 0, previous success timestamp kept
STUB_PG_DUMP_FAIL=1; export STUB_PG_DUMP_FAIL
run_backup "$REPO" "$W/etc/known_hosts"
unset STUB_PG_DUMP_FAIL
[ "$rc" -eq 1 ] && ok "pg_dump failure exit 1" || bad "pg_dump failure rc=$rc"
[ "$(metric nc_backup_last_run_success)" = 0 ] && ok "metric success 0 after failure" || bad "failure not visible in metrics"
[ "$(metric nc_backup_last_success_timestamp_seconds)" = "$first_ok" ] \
  && ok "last success timestamp kept" || bad "last success timestamp overwritten"

# 5. failed upload → exit 1, success 0
STUB_RESTIC_FAIL=backup; export STUB_RESTIC_FAIL
run_backup "$REPO" "$W/etc/known_hosts"
unset STUB_RESTIC_FAIL
[ "$rc" -eq 1 ] && [ "$(metric nc_backup_last_run_success)" = 0 ] && ok "restic failure reported" || bad "restic failure rc=$rc"

# 5a. manual pre-deploy set (T7.1): own kind tag, target SHA in the manifest
TARGET=fedcba9876543210fedcba9876543210fedcba98
: > "$STUB_LOG"
run_backup "$REPO" "$W/etc/known_hosts" pre-deploy "$TARGET"
tags=$(set_tag)
if [ "$rc" -eq 0 ] && grep -q "backup .*--tag nc-db --tag $tags --tag nc-predeploy" "$STUB_LOG" \
  && [ "$(mf kind)" = predeploy ] && [ "$(mf target_sha)" = "$TARGET" ] && [ "$(mf app_sha)" = "$APP_SHA" ]; then
  ok "pre-deploy set with target SHA"
else bad "pre-deploy set rc=$rc kind='$(mf kind)' target='$(mf target_sha)': $(cat "$W/out.txt")"; fi
grep -q "NC_BACKUP_KIND=predeploy" "$W/state/last-set.env" 2>/dev/null && ok "last-set.env kind predeploy" || bad "last-set.env not updated"

# 5b. invalid target SHA → refused before anything is uploaded
: > "$STUB_LOG"
run_backup "$REPO" "$W/etc/known_hosts" pre-deploy 'main;rm'
[ "$rc" -eq 2 ] && [ ! -s "$STUB_LOG" ] && ok "invalid target SHA refused" || bad "invalid target SHA rc=$rc"

# 5c. a migration during the dump → failed set, no manifest
STUB_REV_CHANGE=1; export STUB_REV_CHANGE
: > "$STUB_LOG"
run_backup "$REPO" "$W/etc/known_hosts"
unset STUB_REV_CHANGE
if [ "$rc" -eq 1 ] && ! grep -q "tag nc-manifest" "$STUB_LOG" && [ "$(metric nc_backup_last_run_success)" = 0 ]; then
  ok "revision change during the dump fails the set"
else bad "revision change during the dump rc=$rc"; fi

# 5d. database without alembic_version → revision 'none'
STUB_NO_ALEMBIC=1; export STUB_NO_ALEMBIC
run_backup "$REPO" "$W/etc/known_hosts"
unset STUB_NO_ALEMBIC
[ "$rc" -eq 0 ] && [ "$(mf alembic_revision)" = none ] && ok "no alembic_version → revision none" || bad "no alembic_version rc=$rc"

# 5e. a part missing in the repository after upload → failed set
STUB_RESTIC_LOSE=1; export STUB_RESTIC_LOSE
run_backup "$REPO" "$W/etc/known_hosts"
unset STUB_RESTIC_LOSE
[ "$rc" -eq 1 ] && [ "$(metric nc_backup_last_run_success)" = 0 ] && ok "missing snapshot fails the set" || bad "missing snapshot rc=$rc"

# 5f. no release marker → application SHA from deployed.env, else 'unknown' with a warning
mv "$W/app/.nc-release" "$W/app/release.off"
printf 'NC_DEPLOYED_SHA=%s\n' "$TARGET" > "$W/deploy-state/deployed.env"
run_backup "$REPO" "$W/etc/known_hosts"
[ "$rc" -eq 0 ] && [ "$(mf app_sha)" = "$TARGET" ] && [ "$(mf app_sha_source)" = deployed.env ] \
  && ok "application SHA from deployed.env" || bad "application SHA from deployed.env '$(mf app_sha)'"
rm -f "$W/deploy-state/deployed.env"
run_backup "$REPO" "$W/etc/known_hosts"
[ "$rc" -eq 0 ] && [ "$(mf app_sha)" = unknown ] && grep -q "application SHA unknown" "$W/out.txt" \
  && ok "unknown application SHA recorded and warned" || bad "unknown application SHA rc=$rc '$(mf app_sha)'"
mv "$W/app/release.off" "$W/app/.nc-release"

# 6. nc-wg-metrics (F9.3): wg-nc up with two peers, wg-nc-admin missing, wg-down present
#    but administratively down, wg-empty up without peers; required peer marked
mkdir -p "$W/sys/wg-nc" "$W/sys/wg-down" "$W/sys/wg-empty"
echo 0x1091 > "$W/sys/wg-nc/flags"     # IFF_UP set
echo 0x1090 > "$W/sys/wg-down/flags"   # IFF_UP cleared (ip link set down)
echo 0x1091 > "$W/sys/wg-empty/flags"
run_wgm() {  # run_wgm VAR=VALUE… → exit code in $rc
  rc=0
  env PATH="$STUBS:$PATH" NC_BACKUP_METRICS_DIR="$W/metrics" NC_WG_SYSFS="$W/sys" \
    NC_WG_INTERFACES="wg-nc wg-nc-admin wg-down wg-empty" "$@" sh "$WGM" > "$W/out.txt" 2>&1 || rc=$?
}
P="$W/metrics/nc_wg.prom"
has() { grep -qx "$1" "$P"; }
run_wgm NC_WG_REQUIRED_PEERS="wg-nc:PEERKEYB=" NC_WG_HANDSHAKE_MAX_AGE_OVERRIDES="wg-empty:0 wg-nc-admin:86400"
[ "$rc" -eq 0 ] && ok "nc-wg-metrics exit 0" || bad "nc-wg-metrics rc=$rc: $(cat "$W/out.txt")"
has 'nc_wg_interface_up{interface="wg-nc"} 1' && ok "wg-nc up" || bad "wg-nc up missing"
has 'nc_wg_interface_up{interface="wg-nc-admin"} 0' && ok "missing wg-nc-admin reported down" || bad "missing wg-nc-admin not reported"
has 'nc_wg_interface_up{interface="wg-down"} 0' && ok "link-down interface reported down" || bad "link-down interface reported up"
has 'nc_wg_interface_up{interface="wg-empty"} 1' && ok "wg-empty up" || bad "wg-empty up missing"
has 'nc_wg_peer_latest_handshake_timestamp_seconds{interface="wg-nc",peer="PEERKEYA+/="} 1763000000' \
  && ok "peer handshake" || bad "peer handshake missing"
has 'nc_wg_interface_latest_handshake_timestamp_seconds{interface="wg-nc"} 1763000000' \
  && ok "interface newest handshake" || bad "interface newest handshake missing"
has 'nc_wg_interface_peers{interface="wg-nc"} 2' && ok "peer count" || bad "peer count missing"
has 'nc_wg_interface_latest_handshake_timestamp_seconds{interface="wg-empty"} 0' && has 'nc_wg_interface_peers{interface="wg-empty"} 0' \
  && ok "interface without peers: handshake 0" || bad "interface without peers not reported"
if grep -q 'nc_wg_interface_latest_handshake_timestamp_seconds{interface="wg-nc-admin"}' "$P"; then
  bad "handshake reported for a missing interface"
else ok "no handshake series for a missing interface"; fi
has 'nc_wg_handshake_max_age_seconds{interface="wg-nc"} 900' && ok "default handshake limit 900 s" || bad "default handshake limit missing"
has 'nc_wg_handshake_max_age_seconds{interface="wg-nc-admin"} 86400' && has 'nc_wg_handshake_max_age_seconds{interface="wg-empty"} 0' \
  && ok "per-interface handshake limits" || bad "per-interface handshake limits ignored"
has 'nc_wg_peer_required{interface="wg-nc",peer="PEERKEYB="} 1' && ok "required peer" || bad "required peer missing"

# 7. an invalid limit is refused and the previous metrics stay in place
cp "$P" "$W/prev.prom"
run_wgm NC_WG_HANDSHAKE_MAX_AGE=15m
if [ "$rc" -eq 2 ] && cmp -s "$P" "$W/prev.prom"; then ok "invalid handshake limit refused"; else bad "invalid handshake limit rc=$rc"; fi
run_wgm NC_WG_HANDSHAKE_MAX_AGE_OVERRIDES="wg-nc:-1"
if [ "$rc" -eq 2 ] && cmp -s "$P" "$W/prev.prom"; then ok "invalid override refused"; else bad "invalid override rc=$rc"; fi

[ "$fails" -eq 0 ] && echo "backup_monitoring_test: ALL PASSED" || { echo "backup_monitoring_test: $fails FAILED"; exit 1; }
