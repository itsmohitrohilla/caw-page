#!/bin/bash
# Puts the page on AWS, with the values from .env: bash aws/deploy.sh   Safe to run again; it never touches what people have sent.
# On GitHub there is no .env: it then sends only the page and the code, and leaves the settings on AWS as they are.
set -euo pipefail
cd "$(dirname "$0")/.."
get() { { grep -E "^$1[[:space:]]*=" .env || true; } | tail -1 | cut -d= -f2- | sed -E "s/^[[:space:]\"']+//; s/[[:space:]\"']+$//"; }
if [ -f .env ]; then
  unset AWS_PROFILE AWS_SESSION_TOKEN
  AWS_ACCESS_KEY_ID=$(get AWS_access_key_id) AWS_SECRET_ACCESS_KEY=$(get AWS_secret_access_key)
  export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
elif [ -z "${GITHUB_ACTIONS:-}" ]; then
  echo "No .env here" >&2; exit 1
fi
export AWS_DEFAULT_REGION=ap-south-1 AWS_PAGER="" # Mumbai
STACK=${STACK:-caw}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT # only this user can open it

npm run build
npx esbuild aws/handler.js --bundle --minify --platform=node --target=node22 --external:@aws-sdk/* --outfile="$work/index.js" --log-level=warning
(cd "$work" && zip -q code.zip index.js)
(cd public && zip -qr "$work/site.zip" . -x '*.DS_Store')

if [ -f .env ]; then
# Test keys would take a pretend payment and thank the buyer for it, so payments stay closed until .env holds the live ones.
case $(get RAZORPAY_KEY_ID) in rzp_live_*) live=1 ;; *) live= ; echo "Payments are closed: no live Razorpay key in .env" ;; esac
# The secrets go through that private folder, never through the command line.
DOOR=$(printf %s "$(get ADMIN_KEY) door" | openssl dgst -sha256 -hmac "$(get ADMIN_PASSWORD)" | awk '{print $NF}')
for pair in "Door=$DOOR" "AdminKey=$(get ADMIN_KEY)" "AdminUser=$(get ADMIN_USER)" "AdminPassword=$(get ADMIN_PASSWORD)" \
  "MailUser=$(get MAIL_USER)" "MailPassword=$(get google_app_password)" "PaidEmails=$(get PAID_EMAILS)" "Discord=$(get DISCORD_URL)" "MailModel=$(get MAIL_MODEL)" \
  "RazorpayId=${live:+$(get RAZORPAY_KEY_ID)}" "RazorpaySecret=${live:+$(get RAZORPAY_KEY_SECRET)}" "RazorpayWebhook=$(get RAZORPAY_WEBHOOK_SECRET)"; do printf '%s\0' "$pair"; done |
  node -e 'process.stdout.write(JSON.stringify(require("fs").readFileSync(0,"utf8").split("\0").filter(Boolean)))' > "$work/values.json"
aws cloudformation deploy --stack-name "$STACK" --template-file aws/template.yaml --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset --parameter-overrides "file://$work/values.json"
fi

out() { aws cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
APP=$(out App)
aws lambda update-function-code --function-name "$(out Function)" --zip-file "fileb://$work/code.zip" --query LastUpdateStatus --output text
read -r JOB PLACE < <(aws amplify create-deployment --app-id "$APP" --branch-name main --query '[jobId,zipUploadUrl]' --output text)
curl -fsS -T "$work/site.zip" "$PLACE"
aws amplify start-deployment --app-id "$APP" --branch-name main --job-id "$JOB" --query jobSummary.status --output text
for _ in $(seq 60); do
  state=$(aws amplify get-job --app-id "$APP" --branch-name main --job-id "$JOB" --query job.summary.status --output text)
  case $state in SUCCEED) out Address; exit ;; FAILED | CANCELLED) break ;; esac
  sleep 3
done
echo "The files did not go up: $state" >&2; exit 1
