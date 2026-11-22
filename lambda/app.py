"""캠퍼스 길잡이 - 2주차 테스트 API (GET /health).

S3 문서 버킷 접근과 DynamoDB 로그 기록이 IAM 권한대로 동작하는지 함께 확인한다.
"""
import json
import os
import time
import uuid

import boto3

s3 = boto3.client("s3")
table = boto3.resource("dynamodb").Table(os.environ["LOG_TABLE"])
BUCKET = os.environ["DOCS_BUCKET"]


def handler(event, context):
    checks = {}
    try:
        s3.head_bucket(Bucket=BUCKET)
        checks["s3_docs_bucket"] = "ok"
    except Exception as e:  # 권한/버킷 오류를 응답에 그대로 보여 준다
        checks["s3_docs_bucket"] = f"error: {e}"
    try:
        table.put_item(Item={"sessionId": "healthcheck", "ts": int(time.time() * 1000),
                             "requestId": str(uuid.uuid4()), "path": event.get("rawPath", "")})
        checks["dynamodb_log_table"] = "ok"
    except Exception as e:
        checks["dynamodb_log_table"] = f"error: {e}"

    ok = all(v == "ok" for v in checks.values())
    return {
        "statusCode": 200 if ok else 500,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps({"status": "ok" if ok else "degraded", "service": "campus-guide-chatbot",
                            "region": os.environ.get("AWS_REGION"), "checks": checks}, ensure_ascii=False),
    }
