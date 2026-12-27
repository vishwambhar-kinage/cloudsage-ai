#!/usr/bin/env bash
# Reads .env, stores keys in SSM Parameter Store (encrypted) and deploys.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || { echo "Create .env first: cp .env.example .env"; exit 1; }
get() { { grep -E "^$1=" .env || true; } | head -1 | cut -d= -f2- | tr -d '\r"'; }
REGION=$(get AWS_REGION); REGION=${REGION:-ap-south-1}
for name in anthropic_api_key github_token teams_webhook_url; do
  value=$(get "$(echo "$name" | tr a-z A-Z)")
  if [ -n "$value" ]; then
    printf '%s' "$value" | aws ssm put-parameter --region "$REGION" --name "/cloudsage/$name" \
      --type SecureString --overwrite --value file:///dev/stdin >/dev/null
  else
    aws ssm delete-parameter --region "$REGION" --name "/cloudsage/$name" >/dev/null 2>&1 || true
  fi
done
params=("AlertEmail=$(get ALERT_EMAIL)" "VpcId=$(get VPC_ID)" "SubnetId=$(get SUBNET_ID)")
repo=$(get GITHUB_REPO)
if [ -n "$repo" ]; then params+=("GitHubRepo=$repo"); fi
sam deploy --stack-name cloudsage-ai --region "$REGION" --resolve-s3 \
  --capabilities CAPABILITY_IAM --parameter-overrides "${params[@]}"
