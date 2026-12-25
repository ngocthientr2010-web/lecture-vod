#!/usr/bin/env bash
# Tao web/config.js tu stack lecturevod-backend va dua web player len bucket web.
# Chay trong CloudShell, tai thu muc goc cua repo: bash web/deploy-web.sh
set -euo pipefail

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="lecturevod-${ACCOUNT}-web"
API=$(aws cloudformation describe-stacks --stack-name lecturevod-backend \
  --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text)

echo "window.API_URL = \"${API}\";" > web/config.js

aws s3 sync web/ "s3://${BUCKET}/" --delete --exclude "*.sh" --exclude "*.md"

echo "Da trien khai. Mo: http://${BUCKET}.s3-website-us-east-1.amazonaws.com"