#!/bin/sh
# POSIX shell, curl and Python 3. No external packages.
set -eu
: "${CALLIRRA_API_KEY:?Set CALLIRRA_API_KEY first}"
works_as_python() {
  "$1" -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1
}
if [ -n "${PYTHON:-}" ]; then
  works_as_python "$PYTHON" || { echo "PYTHON must point to a working Python 3.9+ interpreter." >&2; exit 2; }
  python_bin=$PYTHON
elif works_as_python python3; then
  python_bin=python3
elif works_as_python python; then
  python_bin=python
else
  echo "Python 3.9+ is required. Set PYTHON to the interpreter path." >&2
  exit 2
fi
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
api=https://api.callirra.com/v1/videos
call_api() {
  curl --disable --fail-with-body --silent --show-error --max-time 30 \
    -H "Authorization: Bearer $CALLIRRA_API_KEY" "$@"
}
job_field() {
  "$python_bin" -c 'import json,sys; v=json.load(sys.stdin)["job"][sys.argv[1]]; assert isinstance(v,str) and v and "\n" not in v; print(v)' "$1"
}

case "${1:-}" in
  submit)
    [ "$#" -eq 3 ] || { echo "submit FILE NEW_RECEIPT" >&2; exit 2; }
    "$python_bin" -c 'import sys; sys.path.insert(0,sys.argv[1]); from cookbook import check_request,load_request; check_request(load_request(sys.argv[2]),live=True)' "$root" "$2"
    umask 077
    (set -C; printf 'submission started\n' > "$3") || exit 1
    response=$(call_api -X POST -H 'Content-Type: application/json' --data-binary @- "$api" < "$2") || {
      echo "Submission outcome needs review. Keep the receipt and inspect GET /v1/videos." >&2; exit 1; }
    id=$(printf '%s' "$response" | job_field id) || {
      echo "Missing job ID. Keep the receipt and inspect GET /v1/videos." >&2; exit 1; }
    printf 'Accepted job ID: %s\n' "$id" >&2
    printf '%s\n' "$id" >> "$3"
    ;;
  status|resume)
    [ "$#" -eq 2 ] || { echo "status ID | resume ID" >&2; exit 2; }
    escaped=$("$python_bin" -c 'import sys,urllib.parse; s=sys.argv[1]; assert s and s not in (".",".."); print(urllib.parse.quote(s,safe=""))' "$2")
    deadline=$(( $(date +%s) + 900 ))
    while :; do
      response=$(call_api "$api/$escaped")
      id=$(printf '%s' "$response" | job_field id)
      [ "$id" = "$2" ] || { echo "Unexpected job ID." >&2; exit 1; }
      status=$(printf '%s' "$response" | job_field status)
      printf '%s %s\n' "$id" "$status"
      case "$status" in completed) exit 0;; failed|cancelled|expired) exit 1;; esac
      [ "$1" = resume ] || exit 0
      [ "$(date +%s)" -lt "$deadline" ] || { echo "Timed out. Resume the same ID." >&2; exit 1; }
      sleep 5
    done
    ;;
  *) echo "submit FILE NEW_RECEIPT | status ID | resume ID" >&2; exit 2 ;;
esac
