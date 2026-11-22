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

## 구조

```
lambda/app.py     테스트 API (GET /health)
infra/deploy.sh   AWS 환경 구성·배포 스크립트 (AWS CLI)
```

## 개발 환경

- 코드 작성: Claude Code
- 소스 관리: Git + GitHub
- 배포 도구: AWS CloudShell (AWS CLI v2)
