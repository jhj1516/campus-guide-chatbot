"""캠퍼스 길잡이 API.

GET  /        채팅 웹 화면
POST /chat    {"question": "...", "category": "...", "sessionId": "..."} → 답변 + 출처
GET  /health  S3·DynamoDB 접근 점검
직접 호출 {"action": "ingest"}  문서 적재 (API로는 열지 않음, IAM 권한자만 aws lambda invoke 로 실행)
"""
import json
import os
import pathlib
import time
import uuid

import boto3

import rag

s3 = boto3.client("s3")
table = boto3.resource("dynamodb").Table(os.environ["LOG_TABLE"])
INDEX_HTML = (pathlib.Path(__file__).parent / "index.html").read_text(encoding="utf-8")


def resp(code, body, ctype="application/json; charset=utf-8"):
    if not isinstance(body, str):
        body = json.dumps(body, ensure_ascii=False)
    return {"statusCode": code, "headers": {"Content-Type": ctype}, "body": body}


def health():
    checks = {}
    try:
        s3.head_bucket(Bucket=rag.BUCKET)
        checks["s3_docs_bucket"] = "ok"
    except Exception as e:
        checks["s3_docs_bucket"] = f"error: {e}"
    try:
        table.put_item(Item={"sessionId": "healthcheck", "ts": int(time.time() * 1000), "requestId": str(uuid.uuid4())})
        checks["dynamodb_log_table"] = "ok"
    except Exception as e:
        checks["dynamodb_log_table"] = f"error: {e}"
    ok = all(v == "ok" for v in checks.values())
    return resp(200 if ok else 500, {"status": "ok" if ok else "degraded", "service": "campus-guide-chatbot",
                                     "region": os.environ.get("AWS_REGION"), "checks": checks})


def chat(event):
    try:
        req = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return resp(400, {"error": "JSON 본문이 필요합니다."})
    question = (req.get("question") or "").strip()
    if not question or len(question) > 500:
        return resp(400, {"error": "질문을 1~500자로 입력하세요."})
    started = time.time()
    result = rag.ask(question, req.get("category") or None)
    result["latencyMs"] = int((time.time() - started) * 1000)
    try:  # 로그 실패가 답변을 막지 않게 한다
        table.put_item(Item={
            "sessionId": str(req.get("sessionId") or "anonymous")[:64], "ts": int(time.time() * 1000),
            "question": question, "answer": result["answer"] or "", "noAnswer": result["noAnswer"],
            "sources": [s["title"] for s in result["sources"]],
            "bestScore": str(result["bestScore"]), "latencyMs": result["latencyMs"]})
    except Exception as e:
        print("log error:", e)
    return resp(200, result)


def handler(event, context):
    if event.get("action") == "ingest":
        return rag.ingest()
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    if path == "/health":
        return health()
    if path == "/chat" and method == "POST":
        return chat(event)
    if path in ("/", "/index.html") and method == "GET":
        return resp(200, INDEX_HTML, "text/html; charset=utf-8")
    return resp(404, {"error": "not found"})
