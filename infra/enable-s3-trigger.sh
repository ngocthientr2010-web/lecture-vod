#!/usr/bin/env bash
# Gan S3 event (ObjectCreated) cua bucket raw vao Lambda submit-job.
# Chay SAU KHI stack lecturevod-backend da deploy xong.
set -euo pipefail

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
FN_ARN=$(aws cloudformation describe-stacks --stack-name lecturevod-backend \
  --query "Stacks[0].Outputs[?OutputKey=='SubmitJobFunctionArn'].OutputValue" --output text)

aws s3api put-bucket-notification-configuration \
  --bucket "lecturevod-${ACCOUNT}-raw" \
  --notification-configuration "{\"LambdaFunctionConfigurations\":[{\"Id\":\"submit-job-on-upload\",\"LambdaFunctionArn\":\"${FN_ARN}\",\"Events\":[\"s3:ObjectCreated:*\"]}]}"

echo "Da gan trigger: s3://lecturevod-${ACCOUNT}-raw -> ${FN_ARN}"