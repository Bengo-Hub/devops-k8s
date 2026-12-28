#!/bin/sh
# Checks which platform database backups the nightly job would delete.
# It runs the function out of the CronJob manifest itself, touches nothing and needs no cluster.
#
#   sh scripts/tools/test-backup-retention.sh
set -eu

MANIFEST="$(dirname "$0")/../../manifests/backup/postgresql-backup-cronjob.yaml"
FUNC=$(sed -n '/# BEGIN expired_backups/,/# END expired_backups/p' "$MANIFEST")
[ -n "$FUNC" ] || { echo "FAIL: function not found in $MANIFEST"; exit 1; }
eval "$FUNC"

fail() { echo "FAIL: $1"; exit 1; }
NL='
'

# Every night for 45 nights up to Thursday 31 December 2026: add the new backup, then delete what
# the job would delete.
kept=""
for night in 1117 1118 1119 1120 1121 1122 1123 1124 1125 1126 1127 1128 1129 1130 \
  1201 1202 1203 1204 1205 1206 1207 1208 1209 1210 1211 1212 1213 1214 1215 1216 1217 1218 \
  1219 1220 1221 1222 1223 1224 1225 1226 1227 1228 1229 1230 1231; do
  new="bengobox_2026${night}_203004.sql.gz"
  all="$kept$new$NL"
  expired=$(printf '%s' "$all" | expired_backups 7 4)
  kept="" count=0
  for f in $all; do
    case "$NL$expired$NL" in
      *"$NL$f$NL"*) [ "$f" != "$new" ] || fail "$night: the new backup itself would be deleted" ;;
      *) kept="$kept$f$NL"; count=$((count + 1)) ;;
    esac
  done
  [ "$count" -le 11 ] || fail "$night: $count copies kept, 11 is the most"
done
echo "kept after 45 nights:"
printf '%s' "$kept"

# The last seven days, then the running week's last copy (Thursday 24th) and three Sundays.
want=""
for day in 1206 1213 1220 1224 1225 1226 1227 1228 1229 1230 1231; do
  want="${want}bengobox_2026${day}_203004.sql.gz$NL"
done
[ "$kept" = "$want" ] || fail "expected:$NL$want"

# A second backup on one day counts once: the later one stays.
out=$(printf '%s\n' bengobox_20261228_090000.sql.gz bengobox_20261228_203004.sql.gz | expired_backups 7 4)
[ "$out" = "bengobox_20261228_090000.sql.gz" ] || fail "same day: got '$out'"

# Unknown files are left alone, and a short list loses nothing.
out=$(printf '%s\n' manifest.json bengobox_old.sql.gz bengobox_20261227_203004.sql.gz bengobox_20261228_203004.sql.gz | expired_backups 7 4)
[ -z "$out" ] || fail "nothing should be deleted, got '$out'"

# The year change stays within one week: Monday 28 December 2026 to Sunday 3 January 2027.
out=$(for d in 20261228 20261229 20261230 20261231 20270101 20270102 20270103; do echo "bengobox_${d}_203004.sql.gz"; done | expired_backups 0 4)
case "$out" in *20270103*) fail "the week's last copy should stay" ;; esac
[ "$(echo "$out" | grep -c .)" -eq 6 ] || fail "one copy should stay for the week over new year, deleted: $out"

echo "OK"
