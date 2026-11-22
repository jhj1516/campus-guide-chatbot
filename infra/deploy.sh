#!/bin/bash
# 캠퍼스 길잡이 2주차 기본 환경 구성 (AWS CloudShell, 서울 리전에서 실행)
# 다시 실행해도 이미 있는 리소스는 건너뛴다.
set -euo pipefail
R=ap-northeast-2
ACC=$(aws sts get-caller-identity --query Account --output text)
BUCKET=campus-guide-docs-$ACC
TABLE=campus-guide-chat-logs
ROLE=campus-guide-lambda-role
FN=campus-guide-api
cd "$(dirname "$0")/.."

# 1) 문서 저장소: S3 (퍼블릭 차단, 버전 관리, 기본 암호화)
aws s3api head-bucket --bucket $BUCKET 2>/dev/null || \
  aws s3api create-bucket --bucket $BUCKET --region $R --create-bucket-configuration LocationConstraint=$R >/dev/null
aws s3api put-public-access-block --bucket $BUCKET --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket $BUCKET --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket $BUCKET --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
echo "S3: $BUCKET"

# 2) 대화 로그: DynamoDB (온디맨드)
aws dynamodb describe-table --table-name $TABLE >/dev/null 2>&1 || {
  aws dynamodb create-table --table-name $TABLE \
    --attribute-definitions AttributeName=sessionId,AttributeType=S AttributeName=ts,AttributeType=N \
    --key-schema AttributeName=sessionId,KeyType=HASH AttributeName=ts,KeyType=RANGE \
    --billing-mode PAY_PER_REQUEST >/dev/null
  aws dynamodb wait table-exists --table-name $TABLE; }
echo "DynamoDB: $TABLE"

# 3) 기본 접근 권한: Lambda 실행 역할 (최소 권한)
aws iam get-role --role-name $ROLE >/dev/null 2>&1 || {
  aws iam create-role --role-name $ROLE --assume-role-policy-document \
    '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
  aws iam attach-role-policy --role-name $ROLE --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  sleep 10; }
aws iam put-role-policy --role-name $ROLE --policy-name campus-guide-least-privilege --policy-document "{
  \"Version\":\"2012-10-17\",\"Statement\":[
   {\"Effect\":\"Allow\",\"Action\":[\"s3:ListBucket\"],\"Resource\":\"arn:aws:s3:::$BUCKET\"},
   {\"Effect\":\"Allow\",\"Action\":[\"s3:GetObject\"],\"Resource\":\"arn:aws:s3:::$BUCKET/*\"},
   {\"Effect\":\"Allow\",\"Action\":[\"dynamodb:PutItem\"],\"Resource\":\"arn:aws:dynamodb:$R:$ACC:table/$TABLE\"}]}"
echo "IAM: $ROLE"

# 4) 테스트 API: Lambda + API Gateway(HTTP API)
(cd lambda && python3 -m zipfile -c ../app.zip app.py)
ENV="Variables={DOCS_BUCKET=$BUCKET,LOG_TABLE=$TABLE}"
if aws lambda get-function --function-name $FN >/dev/null 2>&1; then
  aws lambda update-function-code --function-name $FN --zip-file fileb://app.zip >/dev/null
else
  aws lambda create-function --function-name $FN --runtime python3.12 --handler app.handler \
    --role arn:aws:iam::$ACC:role/$ROLE --zip-file fileb://app.zip --timeout 10 --environment "$ENV" >/dev/null
fi
aws lambda wait function-updated --function-name $FN
FN_ARN=$(aws lambda get-function --function-name $FN --query Configuration.FunctionArn --output text)

API_ID=$(aws apigatewayv2 get-apis --query "Items[?Name=='campus-guide-api'].ApiId | [0]" --output text)
if [ "$API_ID" = "None" ]; then
  API_ID=$(aws apigatewayv2 create-api --name campus-guide-api --protocol-type HTTP --target $FN_ARN --query ApiId --output text)
  aws lambda add-permission --function-name $FN --statement-id apigw-invoke --action lambda:InvokeFunction \
    --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:$R:$ACC:$API_ID/*" >/dev/null
fi
rm -f app.zip
echo "API: https://$API_ID.execute-api.$R.amazonaws.com/health"
