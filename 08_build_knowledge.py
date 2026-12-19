"""
[8. 지식 정리] 검색용 자료를 겹치지 않게 정리해 Dify 업로드 파일을 만든다.
일주 지식   블로그 일주 글 + vault 일주론을 일주·분야 단위로 합쳐 청킹 (2020·2021년 운세는 제외)
vault 지식  vault 항목 중 일주론을 뺀 나머지 (일주론은 일주 지식에 이미 포함)
도서 지식   05_chunk_book.py가 만든 청크 그대로
입력  data/processed/ilju.json, vault_saju.json, book_*_chunks*.jsonl
      data/external/legend-saju/myeongri-vault-trilingual.json (일주론 원문)
출력  data/processed/ilju_merged_chunks.jsonl     일주 청크와 메타데이터
      data/dify_upload/final/  ilju_<번호>of<개수>.txt, vault_<번호>of<개수>.txt,
                               book_basic_1.txt, book_basic_2.txt, book_deep.txt
      청크 본문만 담고 '{' 줄로 구분한다. 일주는 4개, vault는 2개 파일로 고르게 나눈다(파일당 200청크 이하).
Dify 설정   구분자 {, 최대 청크 길이 2000
"""
import json
import math
import re
from pathlib import Path

PROCESSED = Path("data/processed")
UPLOAD = Path("data/dify_upload/final")
VAULT_RAW = Path("data/external/legend-saju/myeongri-vault-trilingual.json")

DELIMITER = "{"
FILE_COUNT = {"ilju": 4, "vault": 2}  # 지식별 파일 수 (여기에 없는 지식은 파일 하나)
MAX_CHARS = 900                     # 일주 청크의 최대 길이
OVERLAP_MIN, OVERLAP_MAX = 80, 150  # 같은 항목이 나뉜 연속 청크에 붙이는 중첩 길이(문장 단위)

ILJU_AREAS = ("gapja60_a", "gapja60_b")   # vault의 일주론 영역
YEAR_FORTUNE = re.compile(r"\d{4}년.*운세")
FIELDS = ["구성", "성향", "직업·재물", "연애·결혼", "기타", "유명인", "자기 대입"]
SOURCE_LABEL = {"blog": "블로그", "vault": "고전 요약"}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ── 1. 일주 지식: 블로그 + vault 일주론 ──────────────────────
def blog_field(heading: str) -> str:
    """블로그 소제목을 통합 분야로 분류한다."""
    if re.search(r"더 알아보기|십신표|육친|십이운성", heading):
        return "구성"
    if re.search(r"직업|재물|직장", heading):
        return "직업·재물"
    if re.search(r"여자|남자", heading):
        return "연애·결혼"
    if re.search(r"유명인|인물", heading):
        return "유명인"
    if heading.strip() == "기타":
        return "기타"
    return "성향"


def unify(record: dict, fact: dict | None) -> dict[str, list]:
    """한 일주의 자료를 분야별 [(출처, 소제목, 본문)]으로 모은다. 글은 고치지 않는다."""
    fields = {name: [] for name in FIELDS}
    for sec in record["sections"]:
        if not YEAR_FORTUNE.search(sec["heading"]):
            fields[blog_field(sec["heading"])].append(("blog", sec["heading"], sec["text"]))
    if fact:
        fields["구성"] += [("vault", "정의", fact["definition"]), ("vault", "관계", fact["relations"])]
        fields["성향"].append(("vault", "요약", fact["interpretation"]))
        fields["자기 대입"].append(("vault", "활용", fact["application"]))
    return {name: items for name, items in fields.items() if items}


def pack(pieces: list[str], sep: str, limit: int) -> list[str]:
    """조각들을 순서대로 모아 limit을 넘지 않는 묶음으로 만든다."""
    groups, cur = [], ""
    for piece in pieces:
        if cur and len(cur) + len(piece) + 1 > limit:
            groups.append(cur)
            cur = piece
        else:
            cur = f"{cur}{sep}{piece}".strip()
    return groups + [cur] if cur else groups


def split_text(text: str, limit: int) -> list[str]:
    """줄 경계에서 나누고, 한 줄이 너무 길면 문장 경계에서 나눈다."""
    pieces = []
    for line in text.split("\n"):
        pieces += [line] if len(line) <= limit else pack(re.split(r"(?<=[.?!])\s+", line), " ", limit)
    return pack(pieces, "\n", limit)


def tail_sentences(text: str) -> str:
    """앞 청크 끝의 문장들을 80~150자 범위에서 가져온다. 문장 중간에서 자르지 않는다."""
    chosen, total = [], 0
    for sentence in reversed(re.split(r"(?<=[.?!])\s+", text.strip())):
        add = len(sentence) + (1 if chosen else 0)
        if total + add > OVERLAP_MAX:
            break
        chosen.insert(0, sentence)
        total += add
        if total >= OVERLAP_MIN:
            break
    return " ".join(chosen)


def field_chunks(items: list) -> list[list[dict]]:
    """한 분야의 항목들을 조각내고 MAX_CHARS 이하의 묶음으로 만든다."""
    groups, cur, size = [], [], 0
    for source, heading, text in items:
        label = f"({SOURCE_LABEL[source]} · {heading})"
        for raw in split_text(text, MAX_CHARS - 40):
            part = {"source": source, "item": (source, heading), "label": label, "raw": raw}
            length = len(label) + len(raw) + 2
            if cur and size + length > MAX_CHARS:
                groups.append(cur)
                cur, size = [], 0
            cur.append(part)
            size += length
    return groups + [cur] if cur else groups


def build_ilju(blog: list[dict], vault_raw: dict) -> list[dict]:
    facts = {}
    for area in vault_raw["areas"]:
        if area["areaKey"] in ILJU_AREAS:
            for fact in area["facts"]:
                if match := re.match(r"^([가-힣]{2}) 일주", fact["termKr"]):
                    facts[match.group(1)] = fact

    chunks = []
    for record in blog:
        name, number = record["ilju"], 0
        for field, items in unify(record, facts.get(name)).items():
            groups = field_chunks(items)
            for i, group in enumerate(groups):
                lines = [f"{p['label']} {p['raw']}" for p in group]
                # 앞 청크와 같은 항목이 이어질 때만 앞 청크의 마지막 문장들을 덧붙인다
                if i and groups[i - 1][-1]["item"] == group[0]["item"]:
                    if overlap := tail_sentences(groups[i - 1][-1]["raw"]):
                        lines[0] = f"{group[0]['label']} {overlap}\n{group[0]['raw']}"
                number += 1
                chunks.append({
                    "id": f"ilju-{name}-{number:02d}",
                    "text": f"[{name}일주 > {field}] " + "\n".join(lines),
                    "ilju": name,
                    "field": field,
                    "sources": sorted({p["source"] for p in group}),
                })
    return chunks


# ── 2. 업로드 파일 ───────────────────────────────────────────
def write_upload(name: str, texts: list[str]) -> None:
    """한 지식의 청크를 저장한다. FILE_COUNT에 있는 지식은 그 개수의 파일로 고르게 나눈다."""
    assert not any(DELIMITER in t for t in texts), f"{name}: 본문에 구분자가 들어 있음"
    count = FILE_COUNT.get(name, 1)
    size = math.ceil(len(texts) / count)
    for i in range(count):
        part = texts[i * size:(i + 1) * size]
        path = UPLOAD / (f"{name}.txt" if count == 1 else f"{name}_{i + 1}of{count}.txt")
        path.write_text(f"\n{DELIMITER}\n".join(part) + "\n", encoding="utf-8")
        print(f"  {path.name:24} 청크 {len(part):3}개, 최대 {max(map(len, part))}자")


def main() -> None:
    ilju = build_ilju(read_json(PROCESSED / "ilju.json"), read_json(VAULT_RAW))
    (PROCESSED / "ilju_merged_chunks.jsonl").write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in ilju) + "\n", encoding="utf-8")

    vault = [v for v in read_json(PROCESSED / "vault_saju.json") if v["area_key"] not in ILJU_AREAS]

    datasets = {
        "ilju": ilju,
        "vault": vault,
        "book_basic_1": read_jsonl(PROCESSED / "book_basic_chunks_1.jsonl"),
        "book_basic_2": read_jsonl(PROCESSED / "book_basic_chunks_2.jsonl"),
        "book_deep": read_jsonl(PROCESSED / "book_deep_chunks.jsonl"),
    }

    UPLOAD.mkdir(parents=True, exist_ok=True)
    for old in UPLOAD.glob("*.txt"):  # 이전에 만든 파일이 남지 않게 비운다
        old.unlink()
    for name, chunks in datasets.items():
        write_upload(name, [c["text"] for c in chunks])
    print("전체 청크:", sum(len(c) for c in datasets.values()))


if __name__ == "__main__":
    main()
