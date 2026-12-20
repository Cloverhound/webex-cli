# Sourced by every probe. wx runs the CLI as WEBEX_PROBE_USER in WEBEX_PROBE_ORG,
# naming both on each call: a saved default organization would otherwise win over
# the user's own, and WEBEX_TOKEN or WEBEX_REFRESH_TOKEN over the user's login.
# WEBEX names the CLI binary to test (default: webex).
webex=${WEBEX:-webex}
user=${WEBEX_PROBE_USER:?set WEBEX_PROBE_USER to the admin to run as}
org=${WEBEX_PROBE_ORG:?set WEBEX_PROBE_ORG to the UUID of the test organization}
if [ -n "${WEBEX_TOKEN:-}${WEBEX_REFRESH_TOKEN:-}" ]; then
  echo "unset WEBEX_TOKEN and WEBEX_REFRESH_TOKEN: either would be used in place of $user's login" >&2
  exit 1
fi

wx() { "$webex" "$@" --user "$user" --organization "$org"; }

# wxs sends a write the CLI would refuse, since a probe tests what Webex does
# with it; only commands whose operation has tested facts take --skip-checks.
wxs() { wx "$@" --skip-checks; }

fail() { echo "FAIL: $*"; exit 1; }
