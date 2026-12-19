"""
[2. 정제] 블로그 일주 글(data/raw/ilju.json)을 RAG용 구조(data/processed/ilju.json)로 바꾼다.
정제 규칙
  1. 문자 정리: 제로폭 문자, &nbsp;, 연속 공백
  2. '<<참고자료>>' 이하는 본문에서 빼고 references 메타데이터로 이동
  3. 첫 소제목('OO일주 기본성향') 앞의 인사말 삭제
  4. 블로그 내부 링크 줄과 '링크를 참고' 같은 안내 문장 삭제
  5. 소제목 단위로 섹션 분리
"""
import json
import re
from pathlib import Path

SRC = Path("data/raw/ilju.json")
OUT = Path("data/processed/ilju.json")

INVISIBLE = re.compile("[​‌‍﻿\xa0]|&nbsp;")
REF_MARKER = "<<참고자료>>"
LINK_LINE = re.compile(r"^\d{4}/\d{2}/\d{2} - \[")
POINTER_SENTENCE = re.compile(r"[^.!?\n]*(?:링크|카테고리를 참고|글을 읽으시면 도움)[^.!?\n]*[.!?]?")
SUB_HEADING = re.compile(r"^\(\d\) .{1,15}$")


def normalize(line: str) -> str:
    return re.sub(r"\s+", " ", INVISIBLE.sub(" ", line)).strip()


def is_heading(line: str, ilju: str) -> bool:
    """'갑자일주 기본성향'처럼 일주 이름이 들어가고 문장으로 끝나지 않는 짧은 줄."""
    if len(line) > 35 or re.search(r"[.!?다요]$", line):
        return False
    return re.search(rf"{ilju}일주(?:\s|$)", line) is not None


def split_references(lines: list[str]) -> tuple[list[str], list[str]]:
    """(본문, 참고자료)로 나눈다."""
    if REF_MARKER not in lines:
        return lines, []
    i = lines.index(REF_MARKER)
    return lines[:i], lines[i + 1:]


def drop_intro(lines: list[str], ilju: str) -> list[str]:
    """'기본성향' 소제목부터 남긴다."""
    pattern = rf"{ilju}일주 ?기본 ?(?:성향|특성)"
    start = next((i for i, l in enumerate(lines) if re.fullmatch(pattern, l)), None)
    if start is None:
        print(f"  [경고] {ilju}: '기본성향' 소제목을 못 찾아 인사말을 지우지 못했습니다")
        return lines
    return lines[start:]


def drop_links(lines: list[str]) -> list[str]:
    cleaned = (normalize(POINTER_SENTENCE.sub("", l)) for l in lines if not LINK_LINE.match(l))
    return [l for l in cleaned if l]


def split_sections(lines: list[str], ilju: str) -> list[dict]:
    """소제목마다 섹션을 만들고, '(1) …' 형태의 작은 제목은 '상위 > 하위'로 잇는다."""
    sections, parent, current = [], None, None
    for line in lines:
        if is_heading(line, ilju):
            title = normalize(line.replace(f"{ilju}일주", ""))
            parent = title.replace("기본 성향", "기본성향").replace("기본 특성", "기본특성") or "개요"
            current = {"heading": parent, "lines": []}
            sections.append(current)
        elif SUB_HEADING.match(line) and parent:
            current = {"heading": f"{parent} > {line}", "lines": []}
            sections.append(current)
        elif current:
            current["lines"].append(line)
    return [{"heading": s["heading"], "text": "\n".join(s["lines"])} for s in sections if s["lines"]]


def clean_article(article: dict) -> dict:
    ilju = article["ilju"]
    lines = [l for l in map(normalize, article["text"].split("\n")) if l]
    lines, references = split_references(lines)
    lines = drop_links(drop_intro(lines, ilju))
    return {
        "ilju": ilju,
        "ilgan": ilju[0],
        "url": article["url"],
        "title": article["title"],
        "references": references,
        "sections": split_sections(lines, ilju),
    }


def main() -> None:
    articles = [clean_article(a) for a in json.loads(SRC.read_text(encoding="utf-8"))]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(articles, ensure_ascii=False, indent=2), encoding="utf-8")

    n_sections = sum(len(a["sections"]) for a in articles)
    chars = sum(len(s["text"]) for a in articles for s in a["sections"])
    print(f"{len(articles)}개 일주, {n_sections}개 섹션, 본문 {chars}자 -> {OUT}")


if __name__ == "__main__":
    main()
