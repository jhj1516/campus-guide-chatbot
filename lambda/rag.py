"""RAG 핵심 로직: 문서 적재(분할·임베딩) / 검색 / 근거 기반 답변 생성."""
import json
import os
import re

import boto3

s3 = boto3.client("s3")
bedrock = boto3.client("bedrock-runtime")

BUCKET = os.environ["DOCS_BUCKET"]
EMBED_MODEL = os.environ.get("EMBED_MODEL", "amazon.titan-embed-text-v2:0")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "")
MIN_SCORE = float(os.environ.get("MIN_SCORE", "0.3"))
TOP_K = 5
INDEX_KEY = "index/index.json"
REPO_URL = os.environ.get("REPO_URL", "")
NO_ANSWER = "NO_ANSWER"


def embed(text):
    body = json.dumps({"inputText": text, "dimensions": 1024, "normalize": True})
    res = bedrock.invoke_model(modelId=EMBED_MODEL, body=body)
    return json.loads(res["body"].read())["embedding"]


# ---------- 적재 ----------
def parse_doc(key, raw):
    meta, body = {}, raw
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
        body = m.group(2)
    meta["source"] = key.split("/")[-1]
    meta["url"] = f"{REPO_URL}/blob/main/docs/{meta['source']}" if REPO_URL else ""
    return meta, body


def chunk(meta, body):
    """'## 소제목' 단위로 나눈다. 문서가 작아 섹션 하나가 한 청크다."""
    # ponytail: 섹션 단위 분할. 섹션이 길어지면 길이 기준(약 300토큰·20% 겹침)으로 다시 자른다.
    out = []
    for sec in re.split(r"\n(?=## )", body):
        sec = sec.strip()
        if not sec.startswith("## "):
            continue
        heading, _, text = sec.partition("\n")
        heading = heading[3:].strip()
        out.append({**meta, "section": heading,
                    "text": f"[{meta.get('title', '')}] {heading}\n{text.strip()}"})
    return out


def ingest():
    keys = [o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET, Prefix="docs/").get("Contents", [])
            if o["Key"].endswith(".md")]
    chunks = []
    for key in sorted(keys):
        raw = s3.get_object(Bucket=BUCKET, Key=key)["Body"].read().decode("utf-8").replace("\r\n", "\n")
        chunks += chunk(*parse_doc(key, raw))
    for c in chunks:
        c["vec"] = embed(c["text"])
    s3.put_object(Bucket=BUCKET, Key=INDEX_KEY, Body=json.dumps(chunks, ensure_ascii=False).encode(),
                  ContentType="application/json")
    global _index
    _index = None
    return {"documents": len(keys), "chunks": len(chunks)}


# ---------- 검색 ----------
_index = None


def load_index():
    global _index
    if _index is None:
        _index = json.loads(s3.get_object(Bucket=BUCKET, Key=INDEX_KEY)["Body"].read())
    return _index


def search(question, category=None):
    # ponytail: 전체 청크와 내적(정규화 벡터라 코사인과 같음). 문서가 수천 개를 넘으면 S3 Vectors 인덱스로 교체.
    qv = embed(question)
    hits = []
    for c in load_index():
        if category and c.get("category") != category:
            continue
        hits.append((sum(a * b for a, b in zip(qv, c["vec"])), c))
    hits.sort(key=lambda h: h[0], reverse=True)
    return hits[:TOP_K]


# ---------- 생성 ----------
SYSTEM = (
    "당신은 한양대학교 ERICA 학생을 돕는 학사 안내 챗봇입니다. "
    "반드시 아래 [자료]에 있는 내용만 근거로 한국어로 답하세요. "
    "질문이 직접 묻는 내용만 1~3문장으로 답하고, 질문과 관련 없는 자료의 내용은 덧붙이지 마세요. "
    "답변의 각 문장 끝에 근거 자료 번호를 [1]처럼 붙이세요. "
    "자료에 답이 없거나 확실하지 않으면 다른 말 없이 " + NO_ANSWER + " 한 단어만 출력하세요. "
    "자료에 없는 날짜, 숫자, 규정을 지어내지 마세요."
)


def answer(question, hits):
    context = "\n\n".join(f"[{i}] (출처: {c['title']} - {c['section']})\n{c['text']}"
                          for i, (_, c) in enumerate(hits, 1))
    res = bedrock.converse(
        modelId=CHAT_MODEL,
        system=[{"text": SYSTEM}],
        messages=[{"role": "user", "content": [{"text": f"[자료]\n{context}\n\n[질문]\n{question}"}]}],
        inferenceConfig={"maxTokens": 600, "temperature": 0},
    )
    return res["output"]["message"]["content"][0]["text"].strip()


def ask(question, category=None):
    hits = search(question, category)
    best = hits[0][0] if hits else 0.0
    if best < MIN_SCORE:
        return {"answer": None, "noAnswer": True, "reason": "low_score", "bestScore": round(best, 3), "sources": []}
    text = answer(question, hits)
    if NO_ANSWER in text:
        return {"answer": None, "noAnswer": True, "reason": "model", "bestScore": round(best, 3), "sources": []}
    cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", text) if 1 <= int(n) <= len(hits)})
    sources = [{"n": n, "title": hits[n - 1][1]["title"], "section": hits[n - 1][1]["section"],
                "category": hits[n - 1][1].get("category"), "date": hits[n - 1][1].get("date"),
                "url": hits[n - 1][1]["url"], "score": round(hits[n - 1][0], 3),
                "snippet": hits[n - 1][1]["text"].split("\n", 1)[-1][:220]} for n in cited]
    return {"answer": text, "noAnswer": False, "bestScore": round(best, 3), "sources": sources}
