"""
[7. 룰 표] 십신 계산에 쓰는 고정 표 세 가지를 한 파일(data/rules/sipsin_tables.json)로 만든다.
  1. sipsin_matrix        일간 10개 × 천간 10개 → 십신            (legend-saju 표를 한글 키로 정리)
  2. branch_hidden_stems  지지 12개 → 지장간(여기·중기·정기, 일수) (블로그 일주 글 + 책 기본 4장에서 추출·대조)
  3. sipsin_groups        십신 10개 → 5군(비겁·식상·재성·관성·인성)
만들면서 확인하는 것(하나라도 틀리면 멈춤)
  - 십신 표 100칸이 오행 생극·음양 규칙으로 계산한 값과 같은가
  - 지장간 일수 합이 30일인가, 블로그와 책의 지장간 순서,구성이 같은가
  - 블로그가 일주마다 쓴 "~일주를 대표하는 육친은 OO" 문장과, 이 표로 계산한 값(일간 × 일지의 정기)이 같은가
"""
import json
import re
from collections import Counter
from pathlib import Path

OUT = Path("data/rules/sipsin_tables.json")
MATRIX_SRC = Path("data/external/legend-saju/sipsin-ilgan-matrix.json")
BLOG_SRC = Path("data/processed/ilju.json")
BOOK_SRC = [Path("data/processed/book_basic_chunks_1.jsonl"), Path("data/processed/book_basic_chunks_2.jsonl")]

STEMS = [("갑", "甲", "목", "양"), ("을", "乙", "목", "음"), ("병", "丙", "화", "양"), ("정", "丁", "화", "음"),
         ("무", "戊", "토", "양"), ("기", "己", "토", "음"), ("경", "庚", "금", "양"), ("신", "辛", "금", "음"),
         ("임", "壬", "수", "양"), ("계", "癸", "수", "음")]
BRANCHES = [("자", "子", "수"), ("축", "丑", "토"), ("인", "寅", "목"), ("묘", "卯", "목"), ("진", "辰", "토"),
            ("사", "巳", "화"), ("오", "午", "화"), ("미", "未", "토"), ("신", "申", "금"), ("유", "酉", "금"),
            ("술", "戌", "토"), ("해", "亥", "수")]
SIPSIN = ["비견", "겁재", "식신", "상관", "편재", "정재", "편관", "정관", "편인", "정인"]
GROUPS = {"비겁": ["비견", "겁재"], "식상": ["식신", "상관"], "재성": ["편재", "정재"], "관성": ["편관", "정관"], "인성": ["편인", "정인"]}
BOOK_TOPIC_TO_BRANCH = {"자수": "자", "축토": "축", "인목": "인", "묘목": "묘", "진토": "진", "사화": "사", "오화": "오",
                        "미토": "미", "신금(지지)": "신", "유금": "유", "술토": "술", "해수": "해"}

HANJA_TO_STEM = {h: k for k, h, _, _ in STEMS}
HANJA_TO_BRANCH = {h: k for k, h, _ in BRANCHES}
STEM_ELEMENT = {k: e for k, _, e, _ in STEMS}
STEM_YANG = {k: y == "양" for k, _, _, y in STEMS}
ELEMENT_IDX = {e: i for i, e in enumerate("목화토금수")}


def sipsin_by_rule(day_stem: str, other: str) -> str:
    """일간과 다른 천간의 십신: 오행 관계(같음·내가 생함·내가 극함·나를 극함·나를 생함)와 음양 일치 여부."""
    pairs = [("비견", "겁재"), ("식신", "상관"), ("편재", "정재"), ("편관", "정관"), ("편인", "정인")]
    rel = (ELEMENT_IDX[STEM_ELEMENT[other]] - ELEMENT_IDX[STEM_ELEMENT[day_stem]]) % 5
    return pairs[rel][0 if STEM_YANG[day_stem] == STEM_YANG[other] else 1]


def build_matrix():
    src = json.loads(MATRIX_SRC.read_text(encoding="utf-8"))
    matrix = {}
    for cell in src["cells"]:
        day = HANJA_TO_STEM[cell["ilgan_hanja"][0]]
        matrix[day] = {HANJA_TO_STEM[h]: re.sub(r"\(.*\)", "", v) for h, v in cell["map"].items()}
    bad = [(d, o) for d in matrix for o in matrix[d] if matrix[d][o] != sipsin_by_rule(d, o)]
    assert len(matrix) == 10 and all(len(v) == 10 for v in matrix.values()), "십신 표가 10×10이 아님"
    assert not bad, f"규칙과 다른 칸: {bad}"
    return matrix


def parse_blog_hidden():
    """블로그 일주 글의 '子(자수) / 초기 : 10일 - 壬(임수) / 중기 : 없음 / 정기 : 20일 - 癸(계수)' 표."""
    head = re.compile(r"^([子丑寅卯辰巳午未申酉戌亥])\(([가-힣]{2})\)$")
    ent = re.compile(r"^(초기|중기|정기)\s*:\s*(?:(\d+)일\s*-\s*([甲乙丙丁戊己庚辛壬癸])\(([가-힣]{2})\)|없음)")
    found = {b: [] for _, b, _ in BRANCHES}
    for rec in json.loads(BLOG_SRC.read_text(encoding="utf-8")):
        for sec in rec["sections"]:
            lines = [l.strip() for l in sec["text"].split("\n")]
            for i, l in enumerate(lines):
                m = head.match(l)
                if not m:
                    continue
                row = {}
                for l2 in lines[i + 1:i + 4]:
                    e = ent.match(l2)
                    if e and e.group(2):
                        row[e.group(1)] = (HANJA_TO_STEM[e.group(3)], int(e.group(2)))
                if row:
                    found[m.group(1)].append(tuple(sorted(row.items())))
    table = {}
    for _, hanja, _ in BRANCHES:
        # 일수 합이 30일인 표만 후보로 삼고(오타 방지), 가장 많이 나온 값을 쓴다
        ok = [r for r in found[hanja] if sum(d for _, (_, d) in r) == 30]
        assert ok, f"{hanja}: 일수 합이 30일인 지장간 표가 없음"
        table[HANJA_TO_BRANCH[hanja]] = dict(Counter(ok).most_common(1)[0][0])
    return table, {HANJA_TO_BRANCH[h]: len(v) for h, v in found.items()}


def parse_book_hidden():
    out = {}
    for line in [l for src in BOOK_SRC for l in src.read_text(encoding="utf-8").splitlines()]:
        c = json.loads(line)
        if not c["chapter"].startswith("4장") or c["topic"] not in BOOK_TOPIC_TO_BRANCH:
            continue
        m = re.search(r"구성 요소\(지장간\)\s*:\s*([가-힣+]+)", c["text"])
        if m:
            out[BOOK_TOPIC_TO_BRANCH[c["topic"]]] = [s[0] for s in m.group(1).split("+")]
    return out


def build_hidden():
    blog, counts = parse_blog_hidden()
    book = parse_book_hidden()
    result, problems = {}, []
    for b, hanja, _ in BRANCHES:
        row = blog[b]
        stems = [row[k][0] for k in ("초기", "중기", "정기") if k in row]
        if b in book and book[b] != stems:
            problems.append(f"{b}: 블로그 {stems} ≠ 책 {book[b]}")
        result[b] = {
            "hanja": hanja,
            "여기": {"stem": row["초기"][0], "days": row["초기"][1]},
            "중기": {"stem": row["중기"][0], "days": row["중기"][1]} if "중기" in row else None,
            "정기": {"stem": row["정기"][0], "days": row["정기"][1]},
        }
    assert not problems, "블로그와 책의 지장간이 다름: " + "; ".join(problems)
    return result, counts, book


def validate_with_blog_statements(matrix, hidden):
    """블로그: '갑자일주를 대표하는 육친은 정인(正印)' → 일간 × (일지의 정기)로 계산한 값과 비교."""
    pat = re.compile(r"([가-힣]{2})일주를 대표하는 육친은\s*([가-힣]{2})")
    checked, wrong, name_typos = 0, [], []
    for rec in json.loads(BLOG_SRC.read_text(encoding="utf-8")):
        text = "\n".join(s["text"] for s in rec["sections"])
        m = pat.search(text)
        if not m:
            continue
        said_name, said = m.groups()
        name = rec["ilju"]                      # 문장 속 이름이 아니라 글의 일주 이름 기준 (블로그에 복사 오타가 있음)
        if said_name != name:
            name_typos.append((name, said_name))
        calc = matrix[name[0]][hidden[name[1]]["정기"]["stem"]]
        checked += 1
        if calc != said:
            wrong.append((name, said, calc))
    return checked, wrong, name_typos


def main() -> None:
    matrix = build_matrix()
    hidden, blog_counts, book = build_hidden()
    checked, wrong, name_typos = validate_with_blog_statements(matrix, hidden)
    assert not wrong, f"블로그의 대표 육친 문장과 다른 일주: {wrong}"

    data = {
        "schema_version": "sipsin_tables.v1",
        "note": "십신 계산용 고정 표 모음. 지지의 십신은 지지의 정기(지장간 마지막) 천간을 일간과 비교해 sipsin_matrix로 구한다.",
        "sources": {
            "sipsin_matrix": {"origin": "legend-saju sipsin-ilgan-matrix.json (Apache-2.0, data/external/legend-saju/ 참고)",
                              "edited": "천간을 한글 키로 바꾸고 '편관(칠살)'의 괄호 설명을 지움",
                              "verified": "100칸 모두 오행 생극·음양 규칙으로 계산한 값과 일치"},
            "branch_hidden_stems": {"origin": "블로그 '안녕, 사주명리' 일주 글의 지장간 표 + 나의사주명리 기본 4장의 '구성 요소(지장간)'",
                                    "verified": "일수 합 30일, 블로그와 책의 지장간 순서·구성 일치(책에서 읽힌 12지지 모두), 블로그의 일주별 '대표 육친' 문장과 일치"},
            "sipsin_groups": {"origin": "책 기본 5장의 십신 분류(비겁·식상·재성·관성·인성)"},
        },
        "labels": {
            "stems": {k: {"hanja": h, "name": f"{k}{e}", "element": e, "yinyang": y} for k, h, e, y in STEMS},
            "branches": {k: {"hanja": h, "element": e} for k, h, e in BRANCHES},
            "branches_note": "지지의 음양은 학파마다 달라(자·오·사·해 등) 넣지 않았다.",
        },
        "sipsin_matrix": matrix,
        "branch_hidden_stems": hidden,
        "sipsin_groups": {"group_of": {s: g for g, ss in GROUPS.items() for s in ss}, "members": GROUPS},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"저장: {OUT} ({OUT.stat().st_size // 1024}KB)")
    print("검증 통과: 십신 표 100칸 = 규칙 계산값")
    print(f"검증 통과: 지장간 일수 합 30일, 블로그·책 일치(책에서 읽은 지지 {len(book)}개), 블로그 표 읽은 횟수 {sum(blog_counts.values())}")
    print(f"검증 통과: 블로그 '대표 육친' 문장 {checked}개가 표로 계산한 값과 모두 일치")
    if name_typos:
        print("  참고: 블로그 글의 일주 이름과 문장 속 일주 이름이 다른 오타:", ", ".join(f"{n} 글에 '{t}일주'" for n, t in name_typos))


if __name__ == "__main__":
    main()
