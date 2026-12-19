# RAG를 활용한 개인 맞춤형 사주 상담 챗봇

생년월일시로 사주 팔자(만세력)를 계산하고, 십신·일주 해석을 RAG로 검색해 개인 맞춤형 상담 답변을 만드는 챗봇이다. 챗봇은 **Dify 챗플로우**로 구성했고, 이 저장소에는 지식 베이스를 만드는 데이터 파이프라인, Dify에 넣은 코드, 평가 노트북이 들어 있다.

## 전체 구조

```text
[데이터 파이프라인: 이 저장소 루트의 01~08 스크립트]
   블로그·vault·스캔 도서 → 수집·정제·OCR·청킹 → data/dify_upload/final/ (업로드 파일)
                                              → data/rules/ (십신 규칙 표)
                    ↓ 업로드
[Dify 챗플로우: dify/]
   사용자 질문 → 만세력 계산(코드) → 십신·규칙 설정(코드) → 성향·궁합 정리(코드)
              → 지식 검색(일주 / vault / 도서) → LLM 답변
                    ↓
[평가: dify/평가지표_*.ipynb]
   만세력 계산 정확도 · 검색 MRR · 블라인드 테스트
```

## 폴더 구성

| 경로 | 내용 |
|---|---|
| `01_crawl_ilju.py` ~ `08_build_knowledge.py` | 데이터 수집부터 Dify 업로드 파일 생성까지의 파이프라인 |
| `04_ocr_page.swift` | macOS Vision OCR 도구 |
| `data/` | 원자료, 정제 결과, 규칙 표, Dify 업로드 파일 |
| `dify/` | Dify 앱 내보내기 파일(`.ifpkg`), 챗플로우에 넣은 코드와 평가 노트북, 만세력 평가 데이터(`manseryeok_100_eval.csv`) |
| `requirements.txt` | 파이썬 패키지 |

## Dify 챗플로우 (`dify/`)

| 파일 | 역할 |
|---|---|
| `RAG를 활용한 개인 맞춤형 사주 상담 챗봇.ifpkg` | Dify 앱 내보내기 파일. Dify에서 DSL로 가져오면 챗플로우가 복원된다 |
| `코드_만세력계산.ipynb` | 생년월일시·출생 도시로 연·월·일·시주 계산(절기, 경도 보정). Dify 코드 노드에 들어간 코드 |
| `코드2_RAG규칙설정.ipynb` | 사주에서 십신을 계산하고 검색 규칙을 정함 |
| `코드3_성향 파악.ipynb` | 궁합 질문 감지, 천간 합·극 정리, 검색어 생성 |

## 평가 (`dify/평가지표_*.ipynb`)

| 노트북 | 평가 내용 |
|---|---|
| `평가지표_만세력계산.ipynb` | 만세력 계산 결과를 `sajupy`와 비교(절입일 경계·도시·시간 모름 케이스). 결과는 `manseryeok_100_eval.csv` |
| `평가지표_MRR.ipynb` | 사람 30명 × 질문 2개를 챗플로우에 실행해 검색 순위(MRR) 측정. Dify API 키가 필요하며 코드에는 넣지 않고 환경변수 `DIFY_API_KEY`로 읽는다 |
| `평가지표_블라인드 테스트.ipynb` | 본인 사주 해석과 타인 해석을 무작위 순서로 보여 주고 '더 나 같은' 쪽을 고르게 한 결과의 통계 분석 |

---

## 데이터 파이프라인: 수집부터 Dify 입력 전까지

### 1. 개요

RAG 사주 챗봇에 넣을 자료를 만드는 과정이다. 자료는 **검색용 지식**(Dify 지식 베이스)과 **계산용 규칙**(룰 엔진) 두 갈래로 나뉜다.

```text
블로그 60일주 ─ ①수집 ─ ②정제 ───────────────────→ ilju.json            ┐
외부 vault ───────────── ③선별 ───────────────────→ vault_saju.json      ├ ⑧지식 정리 → Dify 업로드 파일
스캔본 도서 ─ ④OCR ─┬─ ⑤청킹 ─────────────────────→ book_*_chunks.jsonl  ┘            (검색용 지식)
                    └─ ⑥규칙 원문 추출 ───────────→ rule_sources/*.md    ┐ 계산용 규칙
블로그 + 청크 + vault 십신표 ─ ⑦표 생성·검증 ─────→ sipsin_tables.json   ┘
```

| 단계 | 코드 | 입력 | 출력 |
|---|---|---|---|
| ① 수집 | `01_crawl_ilju.py` | 블로그 목차·글 | `data/raw/ilju.json` |
| ② 정제 | `02_clean_ilju.py` | `data/raw/ilju.json` | `data/processed/ilju.json` |
| ③ 선별 | `03_filter_vault.py` | vault JSON | `data/processed/vault_saju.json` |
| ④ OCR | `04_ocr_book.py`, `04_ocr_page.swift` | 스캔 PDF | `data/book/ocr/<책>/pNNN.json` |
| ⑤ 청킹 | `05_chunk_book.py` | OCR 결과, 쪽 범위 설정 | `data/processed/book_*.jsonl` |
| ⑥ 규칙 원문 | `06_extract_rule_sources.py` | OCR 결과, 쪽 범위 설정 | `data/book/rule_sources/*.md` |
| ⑦ 룰 표 | `07_build_sipsin_tables.py` | 십신표, 블로그, 기본 권 청크 | `data/rules/sipsin_tables.json` |
| ⑧ 지식 정리 | `08_build_knowledge.py` | ②③⑤ 결과, vault 원본 | `data/processed/ilju_merged_chunks.jsonl`, `data/dify_upload/final/` |

**개발 환경:** Python 3.11(requests, BeautifulSoup4), Swift + macOS Vision(OCR), poppler(`pdftoppm`, `pdfinfo`)

### 2. 데이터 출처

| 자료 | 내용 | 용도 |
|---|---|---|
| 블로그 '안녕, 사주명리' (yavares.tistory.com) | 60일주 해설 글 | 일주 지식 |
| legend-saju vault (Apache-2.0) | 명리 용어·해석 항목, 십신표 | 보조 지식, 규칙 표 |
| 『나의 사주명리』 기본·심화 (스캔본) | 이론, 천간·지지·십신, 판정 규칙 | 이론 지식, 규칙 근거 |

### 3. 단계별 방법과 결과

#### ① 수집
- 목차 페이지에서 일주 이름(한글 두 글자)이 붙은 링크 60개를 추출한다.
- 본문의 블록 요소 하나를 한 줄로 저장하고, 미리보기 카드·스크립트·스타일은 제외한다.
- 요청 간 1.5초를 대기한다. 글마다 저장해 중단 후 이어받을 수 있다.
- **결과:** 60개 글, 약 30만 4천 자

#### ② 정제
| 규칙 | 이유 |
|---|---|
| 제로폭 문자·연속 공백 정리 | 검색 잡음 제거 |
| 참고자료를 메타데이터로 이동 | 본문과 출처 분리 |
| 첫 소제목 앞 인사말 삭제 | 내용 없는 문장 제거 |
| 내부 링크·링크 안내 문장 삭제 | 검색에 불필요 |
| 소제목 단위 섹션 분리 | 의미 단위 검색 |

- 소제목 판별: 35자 이하이고, 문장으로 끝나지 않으며, 'OO일주'가 들어 있는 줄
- **결과:** 60개 일주, 774개 섹션, 본문 약 25만 3천 자

#### ③ 선별
- 사주명리 핵심 영역만 남긴다(자미두수·주역·풍수·관상 등 제외).
- 관점을 통일하기 위해 학파 표기가 '대만', '일본'으로 시작하는 항목을 제외한다.
- 다른 학파가 함께 적힌 항목은 남기고 `mixed_school`로 표시한다.

```python
core = [(a, i, f) for a in areas if a["areaKey"] in CORE_AREAS for i, f in enumerate(a["facts"])]
kept = [to_item(a, i, f) for a, i, f in core if not f["school"].startswith(DROP_SCHOOL_PREFIX)]
```
- **결과:** 전체 777개 → 사주 영역 433개 → 최종 424개(다른 학파 병기 118개)

#### ④ OCR
- PDF 안의 텍스트 층은 스캔 당시의 OCR 결과라서 오타가 있었다. 그래서 쪽 이미지를 새로 인식했다.
- 200dpi 이미지로 변환한 뒤 macOS Vision으로 인식한다(Python에서 Swift 도구 호출).

```swift
req.recognitionLevel = .accurate
req.usesLanguageCorrection = true
req.recognitionLanguages = ["ko-KR", "zh-Hant"]
```
- 글자뿐 아니라 **줄의 위치(y, 좌우 끝, 글자 높이)** 를 저장해 청킹에서 문서 구조를 복원한다.
- 세로 위치 차이가 쪽 높이의 0.8% 이내인 조각은 한 줄로 묶는다.
- **결과:** 기본 302쪽, 심화 346쪽

#### ⑤ 청킹
**쪽 범위 설정(JSON):** 사용할 쪽, 장·주제·종류, 인쇄 쪽과 PDF 쪽의 차이를 코드 밖에서 관리한다. 심화 권의 중복 쪽(PDF 176~177쪽)은 `page_map`으로 건너뛴다.

**처리 규칙**
| 대상 | 규칙 |
|---|---|
| 머리글·쪽번호 | 쪽 하단 10% 영역의 숫자 포함 줄 삭제 |
| 그림·도표 잡음 | 한글 비율 60% 미만인 줄 삭제(한글로만 읽히는 표는 유지) |
| 소제목 | 30자 이하, 문장부호 없음, 윗줄과 간격이 큰 줄 |
| 문단 | 큰 줄 간격, 들여쓰기, 글머리표에서 분리 |
| 끊긴 단어 | 책 전체의 낱말 빈도로 붙일지 띄울지 결정 |
| 쪽 넘김 | 문장부호 없이 끝난 문단은 다음 쪽과 연결 |
| 길이 | 최대 900자(문단·문장 경계 분할), 40자 미만 제외 |

```python
def pack(pieces, sep):
    """조각들을 순서대로 모아 MAX_CHARS를 넘지 않는 묶음으로 만든다."""
    groups, cur = [], ""
    for piece in pieces:
        if cur and len(cur) + len(piece) + 1 > MAX_CHARS:
            groups.append(cur)
            cur = piece
        else:
            cur = f"{cur}{sep}{piece}".strip()
    return groups + [cur] if cur else groups
```
- 청크 앞에 `[장 > 주제 > 소제목]`을 붙여 청크만 보고도 맥락을 알 수 있게 했다.
- 메타데이터: `id, source, chapter, topic, kind, group, part, heading, printed_pages, chars`
- 손으로 고친 내용은 설정의 `text_fixes`에 기록해 다시 생성해도 유지한다.

| 파일 | 범위 | 청크 수 | 길이 중앙값 | 최소~최대 |
|---|---|---|---|---|
| `book_basic_chunks_1` | 기본 1·3·4장(만세력·천간·지지) | 166 | 325자 | 66~872 |
| `book_basic_chunks_2` | 기본 2·5장(음양오행·십신) | 149 | 385자 | 49~889 |
| `book_deep_chunks` | 심화 선택 범위 | 101 | 401자 | 45~898 |

#### ⑥ 규칙 원문 추출
판정 규칙으로 옮길 부분은 청킹하지 않고 쪽 표시가 있는 마크다운으로 뽑았다.

| 원문(인쇄 쪽) | 규칙 |
|---|---|
| 심화 20~32쪽 | 왕상휴수사 |
| 심화 33~100쪽 | 십신 그룹의 많음·부족과 필요한 기운 |
| 심화 107~130쪽 | 천간의 합과 극 |

#### ⑦ 룰 표 생성과 검증
십신 계산에 필요한 고정 표 3개(십신표, 지장간, 십신 그룹)를 만들고 **서로 다른 근거로 교차 검증**한다. 하나라도 틀리면 실행이 중단된다.

```python
def sipsin_by_rule(day_stem, other):
    """오행 관계(같음·생함·극함·극당함·생받음)와 음양 일치 여부로 십신을 정한다."""
    pairs = [("비견", "겁재"), ("식신", "상관"), ("편재", "정재"), ("편관", "정관"), ("편인", "정인")]
    rel = (ELEMENT_IDX[STEM_ELEMENT[other]] - ELEMENT_IDX[STEM_ELEMENT[day_stem]]) % 5
    return pairs[rel][0 if STEM_YANG[day_stem] == STEM_YANG[other] else 1]
```

| 검증 | 결과 |
|---|---|
| 십신표 100칸 = 오행·음양 규칙 계산값 | 일치 |
| 지장간 일수 합 30일, 블로그와 도서의 구성 비교(12지지) | 일치 |
| 블로그의 일주별 '대표 육친' 문장 = 표 계산값 | 59개 일치 |

검증 중 계해일주 글에 '계축일주'로 적힌 오타를 발견해, 문장 속 이름이 아닌 글의 일주를 기준으로 비교했다.

#### ⑧ 지식 정리와 업로드 파일
같은 내용이 두 검색 지식에 겹치지 않도록 역할을 나눈다.

| 지식 | 구성 | 청크 수 |
|---|---|---|
| 일주 | 블로그 일주 글 + vault 일주론 60개를 일주·분야 단위로 통합 | 551 |
| vault | 일주론을 제외한 vault 항목 | 364 |
| 도서 | 기본(166 + 149), 심화(101) | 416 |

- 일주 청크는 분야(구성·성향·직업·재물·연애·결혼 등)별로 최대 900자이며 `[갑자일주 > 성향]` 머리표를 붙인다.
- 같은 항목이 길어서 나뉜 연속 청크에만 앞 청크의 마지막 문장(80~150자)을 중첩한다.
- 특정 연도에만 해당하는 2020·2021년 운세는 제외한다.
- 업로드 파일은 청크 본문만 담아 `{`로 구분하고, 임베딩 API의 요청 제한(429 오류)을 피하도록 일주는 4개(138·138·138·137청크), vault는 2개(182·182청크) 파일로 나누고, 도서는 지식마다 파일 하나로 만든다.
- **결과:** 8개 파일, 1,331청크, 최대 984자. 완전히 같은 청크 없음.

### 4. 시행착오와 의사결정

| 문제 | 시도 | 결정 |
|---|---|---|
| 도서의 한자 깨짐·오타 | PDF 로더 4종 비교: 의심 토큰 50개가 모두 그대로 남음 | 텍스트 층을 버리고 Vision OCR 재인식 |
| 텍스트 파일의 한자 잡음 | 한자·도표 잡음 제거 코드 작성 | OCR 방식 전환 후 사용 중단 |
| 띄어쓰기·맞춤법 오류 | 교정 라이브러리 시험(고침과 함께 손상 발생) | 원문을 바꾸지 않기로 함 |
| 블로그와 vault의 일주 내용 중복 | 일주 단위 통합 청크 생성 | 일주 지식에 통합하고 vault에서는 일주론 제외 |
| 임베딩 429 오류 | 분당 요청 제한 확인 | 파일을 나눠 순서대로 업로드(일주·vault 200청크 이하) |

### 5. 한계
- OCR은 한자 인식이 약해 일부 쪽에 기호 잡음이 남아 있을 수 있다.
- 줄 간격과 위치에 기반한 규칙이라, 다른 판형의 책에는 기준값을 다시 맞춰야 한다.
- OCR 전체 쪽의 정확도는 전수 검수하지 않았다.
- OCR 단계는 macOS에서만 실행된다.

### 6. 실행 방법
`saju-rag/` 폴더에서 순서대로 실행한다.

```bash
pip install -r requirements.txt
python 01_crawl_ilju.py
python 02_clean_ilju.py
python 03_filter_vault.py
python 04_ocr_book.py --pdf ../나의사주명리_기본.pdf
python 04_ocr_book.py --pdf ../나의사주명리_심화.pdf
python 05_chunk_book.py
python 05_chunk_book.py --config data/book/ranges_deep.json
python 06_extract_rule_sources.py
python 07_build_sipsin_tables.py
python 08_build_knowledge.py
```

Dify에는 `data/dify_upload/final/`의 파일을 올린다. 지식별로 하나의 지식 베이스를 만들고 `_1of…` 파일부터 순서대로 추가한다.
설정: 구분자 `{`, 최대 청크 길이 2,000, 인덱스 고품질, 임베딩 `text-embedding-3-small`.
