"""
[3. 선별] 외부 지식 자료(legend-saju vault)에서 사주명리 항목만 골라 data/processed/vault_saju.json에 저장한다.
선별 기준
  1. 영역: 사주명리 핵심 영역만 (자미두수·주역·풍수·관상·무속 등은 제외)
  2. 학파: 관점을 통일하기 위해 '대만', '일본'으로 시작하는 항목은 제외
     (다른 학파가 함께 적힌 항목은 남기고 mixed_school=true로 표시)
"""
import json
import re
from pathlib import Path

SRC = Path("data/external/legend-saju/myeongri-vault-trilingual.json")
OUT = Path("data/processed/vault_saju.json")

CORE_AREAS = {
    "cheongan", "jiji", "ohaeng", "twelve_unseong", "sipseong", "gyeokguk", "yongsin",
    "sinsal", "hapchung", "gapja_eumnap", "daeun_seun", "gapja60_a", "gapja60_b",
    "sipsin_ilgan", "gyeokguk_ex", "sinsal_ex", "sipsin_combo", "sipsin_sal", "gungwi",
    "johoo", "application",
}
DROP_SCHOOL_PREFIX = ("대만", "일본")
MIXED_SCHOOL = re.compile(r"대만|맹파|일본|학파별|학파차")
TEXT_FIELDS = ("definition", "interpretation", "application", "relations")


def to_item(area: dict, index: int, fact: dict) -> dict:
    """원문 항목 하나를 '[영역 > 용어] 본문' 형태의 검색용 항목으로 바꾼다."""
    head = f"[{area['areaLabel']} > {fact['termKr']}({fact['hanja']})]"
    body = " ".join(fact[k] for k in TEXT_FIELDS if fact.get(k))
    return {
        "id": f"{area['areaKey']}-{index:02d}",
        "area_key": area["areaKey"],
        "area_label": area["areaLabel"],
        "term_kr": fact["termKr"],
        "hanja": fact["hanja"],
        "text": f"{head} {body}",
        "safety": fact.get("safety", ""),
        "school": fact["school"],
        "source": fact["source"],
        "mixed_school": bool(MIXED_SCHOOL.search(fact["school"])),
    }


def main() -> None:
    areas = json.loads(SRC.read_text(encoding="utf-8"))["areas"]
    core = [(a, i, f) for a in areas if a["areaKey"] in CORE_AREAS for i, f in enumerate(a["facts"])]
    kept = [to_item(a, i, f) for a, i, f in core if not f["school"].startswith(DROP_SCHOOL_PREFIX)]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8")

    total = sum(len(a["facts"]) for a in areas)
    print(f"전체 {total}개 -> 사주 영역 {len(core)}개 -> 학파 제외 후 {len(kept)}개 "
          f"(다른 학파 병기 {sum(k['mixed_school'] for k in kept)}개) -> {OUT}")


if __name__ == "__main__":
    main()
