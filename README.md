# 캠퍼스 길잡이 (한양대학교 ERICA RAG 챗봇)

학사 공지·학칙·장학금·졸업 요건 문서를 근거로 ERICA 재학생의 질문에 출처와 함께 답하는 RAG 챗봇입니다.
클라우드 아키텍처 수업 프로젝트 저장소입니다.

## 2주차: 기본 환경

| 구성 | AWS 서비스 | 이름 |
|---|---|---|
| 문서 저장소 | Amazon S3 (퍼블릭 차단, 버전 관리, SSE-S3 암호화) | `campus-guide-docs-<계정ID>` |
| 대화 로그 | Amazon DynamoDB (온디맨드) | `campus-guide-chat-logs` |
| 접근 권한 | AWS IAM 역할 (S3 읽기, DynamoDB PutItem만 허용) | `campus-guide-lambda-role` |
| 백엔드 실행 환경 | AWS Lambda (Python 3.12) | `campus-guide-api` |
| API | Amazon API Gateway (HTTP API) | `campus-guide-api` |

리전: 아시아 태평양(서울) `ap-northeast-2`

## 배포

AWS CloudShell에서:

```bash
git clone <이 저장소 주소> && cd campus-guide-chatbot
bash infra/deploy.sh
```

마지막 줄에 출력되는 주소(`https://<api-id>.execute-api.ap-northeast-2.amazonaws.com/health`)를 열면
S3·DynamoDB 접근 결과가 담긴 JSON이 돌아옵니다.

## 3주차: RAG MVP

- **데이터 준비:** `docs/*.md`(실습용 가상 학사 문서 6개) → S3 업로드 → `## 소제목` 단위로 분할 →
  Titan Text Embeddings V2(1024차원) → 벡터 인덱스(`s3://<버킷>/index/index.json`) 적재
- **질문·답변:** 질문 임베딩 → 코사인 유사도 상위 5개 검색 → 최고 유사도가 기준(0.3) 미만이면 "근거 없음" →
  Bedrock 생성 모델(Claude Haiku, 계정에서 안 되면 Amazon Nova)이 자료만으로 답하고 문장마다 [번호] 인용 → 인용된 자료만 출처 카드로 표시
- **웹 화면:** `GET /` (질문 입력, 분류 필터, 예시 질문, 답변·출처 카드)

| 경로 | 설명 |
|---|---|
| `GET /` | 채팅 웹 화면 |
| `POST /chat` | `{"question": "...", "category": "장학"}` → 답변 + 출처 |
| `GET /health` | S3·DynamoDB 접근 점검 |

MVP에서는 문서가 수십 개라 벡터를 JSON 인덱스에 두고 Lambda 안에서 검색합니다.
문서가 많아지면 1주차 설계대로 Bedrock Knowledge Bases + S3 Vectors로 옮깁니다.

## 구조

```
docs/             실습용 가상 학사 문서 (Markdown + 메타데이터)
lambda/app.py     API 라우팅, 로그 기록
lambda/rag.py     적재(분할·임베딩) / 검색 / 근거 기반 답변 생성
lambda/index.html 웹 화면
infra/deploy.sh   AWS 환경 구성·배포·문서 적재 스크립트 (AWS CLI)
```

## 개발 환경

- 코드 작성: Claude Code
- 소스 관리: Git + GitHub
- 배포 도구: AWS CloudShell (AWS CLI v2)
