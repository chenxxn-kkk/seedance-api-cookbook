#!/bin/sh
# Replace curl with a local shell function executable for the entire test.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -f "$tmp/curl" "$tmp/log" "$tmp/job.receipt" "$tmp/lost.receipt"; rmdir "$tmp"' EXIT
export CALLIRRA_API_KEY=offline-fixture
export CURL_LOG="$tmp/log"
cat > "$tmp/curl" <<'MOCK'
#!/bin/sh
set -eu
case " $* " in
  *" -X POST "*)
    case " $* " in *" --data-binary @- "*) ;; *) exit 3;; esac
    grep -q '"text_to_video"' || exit 4
    echo POST >> "$CURL_LOG"
    if [ "${SIMULATE_LOSS:-0}" = 1 ]; then exit 28; fi
    printf '%s\n' '{"job":{"id":"fixture-job","status":"queued"}}' ;;
  *"/v1/videos/fixture-job"*)
    echo GET >> "$CURL_LOG"
    printf '%s\n' '{"job":{"id":"fixture-job","status":"completed"}}' ;;
  *) exit 2 ;;
esac
MOCK
chmod +x "$tmp/curl"
export PATH="$tmp:$PATH"
sh "$root/curl-video.sh" submit "$root/examples/text.json" "$tmp/job.receipt"
test "$(sed -n '2p' "$tmp/job.receipt")" = fixture-job
if sh "$root/curl-video.sh" submit "$root/examples/text.json" "$tmp/job.receipt" 2>/dev/null; then exit 1; fi
sh "$root/curl-video.sh" resume fixture-job
if SIMULATE_LOSS=1 sh "$root/curl-video.sh" submit "$root/examples/text.json" "$tmp/lost.receipt" 2>/dev/null; then exit 1; fi
if sh "$root/curl-video.sh" submit "$root/examples/text.json" "$tmp/lost.receipt" 2>/dev/null; then exit 1; fi
test "$(cat "$tmp/log")" = "$(printf 'POST\nGET\nPOST\n')"
echo 'curl submit, resume and ambiguous acceptance checks passed'
