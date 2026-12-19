"""
[5. 청킹] 책 OCR 결과를 쪽 범위 설정에 따라 정제하고 소제목 단위 청크로 만든다.
입력  data/book/ranges_*.json        인쇄 쪽 범위, 장·주제·종류
      data/book/ocr/<책>/pNNN.json   04_ocr_book.py 결과
처리  1) 쪽 하단 머리글·쪽번호와 그림 라벨 잡음 삭제
      2) 줄 간격·들여쓰기로 문단과 소제목 구분
      3) 줄바꿈으로 끊긴 말 잇기, 쪽을 넘는 문단 잇기
      4) 소제목 단위 청크(최대 900자, 넘으면 문단·문장 경계에서 분할)와 메타데이터 부착
출력  JSONL(한 줄 = 청크 하나). 경로는 설정의 outputs(묶음별) 또는 output
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

MAX_CHARS = 900          # 청크 본문의 최대 길이
MIN_CHARS = 40           # 이보다 짧은 청크는 그림 라벨 조각으로 보고 제외
FOOTER_Y = 0.10          # 이보다 아래(쪽 하단)의 숫자 포함 줄은 머리글·쪽번호
PARA_GAP = 0.055         # 줄 간격이 이보다 크면 문단·소제목 앞의 빈 간격
INDENT = 0.015           # 본문 왼쪽 여백보다 이만큼 안쪽에서 시작하면 문단 첫 줄
HEADING_MAX_LEN = 30

HANGUL = re.compile(r"[가-힣]")
END_PUNCT = re.compile(r"[.?!”’\"')」』]$")
PUNCT_STRIP = re.compile(r"^[\W_]+|[\W_]+$")
PARTICLES = set("은는이가을를의에도로과와만")
TABLE_GAP = re.compile(r"\S {4,}\S")
CLEAN_CELL = re.compile(r"[가-힣0-9\s.,~〜:：()（）/\-]+")


# ── 1. 쪽 번호 ───────────────────────────────────────────────
def make_pager(cfg: dict):
    """인쇄 쪽 번호 -> PDF 쪽 번호 변환 함수. 중복 쪽이 있어 차이가 일정하지 않은 책은 page_map을 쓴다."""
    page_map = cfg.get("page_map")
    if not page_map:
        return lambda printed: printed + cfg["page_offset"]

    def to_pdf(printed: int) -> int:
        for m in page_map:
            if m.get("printed_from", -10**9) <= printed <= m.get("printed_to", 10**9):
                return printed + m["offset"]
        raise ValueError(f"page_map에 없는 쪽: {printed}")
    return to_pdf


# ── 2. 한 쪽을 소제목과 문단으로 ─────────────────────────────
def is_junk(text: str) -> bool:
    """그림·도표에서 나온 잡음 줄인지 판단한다. 한글로만 읽히는 표는 남긴다."""
    compact = re.sub(r"\s", "", text)
    if not compact or re.fullmatch(r"[\d\W]+", compact):
        return True
    if TABLE_GAP.search(text):
        cells = re.split(r" {4,}", text)
        return not all(CLEAN_CELL.fullmatch(c) and HANGUL.search(c) for c in cells)
    return len(HANGUL.findall(compact)) / len(compact) < 0.6


def page_blocks(rows: list[dict]) -> list[tuple]:
    """한 쪽의 줄들을 [('h', 소제목) | ('p', [줄들])]로 나눈다."""
    kept, prev_y = [], None
    for r in rows:
        if r["y"] < FOOTER_Y and re.search(r"\d", r["text"]):
            continue
        gap = prev_y - r["y"] if prev_y is not None else 1.0  # 윗줄과의 간격
        prev_y = r["y"]
        kept.append((gap, r))

    # 본문 왼쪽 여백 = 긴 줄들의 왼쪽 끝 중앙값
    lefts = sorted(r["x0"] for _, r in kept if r["x1"] - r["x0"] > 0.5)
    margin = lefts[len(lefts) // 2] if lefts else 0.0

    blocks, para, heading_idx = [], [], -5
    for idx, (gap, r) in enumerate(kept):
        text = r["text"].strip()
        next_gap = kept[idx + 1][0] if idx + 1 < len(kept) else 1.0
        short_plain = bool(
            len(text) <= HEADING_MAX_LEN
            and not END_PUNCT.search(text)
            and HANGUL.search(text)
            and not text.startswith(("•", "*", "-"))
            and not TABLE_GAP.search(text)
        )
        # 두 줄 제목: 소제목 바로 뒤의 짧은 줄이고 그 뒤에 큰 간격이 오면 제목에 이어 붙인다
        if blocks and blocks[-1][0] == "h" and not para and heading_idx == idx - 1 \
                and gap < PARA_GAP and short_plain and next_gap >= PARA_GAP:
            blocks[-1] = ("h", f"{blocks[-1][1]} {text}")
            heading_idx = idx
            continue
        if short_plain and gap >= PARA_GAP:            # 소제목
            if para:
                blocks.append(("p", para))
                para = []
            blocks.append(("h", text))
            heading_idx = idx
            continue
        if is_junk(text):
            continue
        indented = r["x0"] - margin >= INDENT and len(text) >= 15 and r["x1"] - r["x0"] > 0.5
        bullet = text.startswith(("•", "·", "ㆍ"))
        if (gap >= PARA_GAP or indented or bullet) and para:   # 새 문단
            blocks.append(("p", para))
            para = []
        para.append(re.sub(r" {4,}", "  ", text))
    if para:
        blocks.append(("p", para))
    return blocks


# ── 3. 끊긴 줄과 쪽 잇기 ─────────────────────────────────────
def build_vocab(ocr_dir: Path) -> Counter:
    """책 전체의 낱말 빈도. 줄의 처음·끝 조각은 잘린 말일 수 있어 줄 안쪽 낱말만 센다."""
    vocab = Counter()
    for f in ocr_dir.glob("p*.json"):
        for r in json.loads(f.read_text(encoding="utf-8")):
            vocab.update(PUNCT_STRIP.sub("", tok) for tok in r["text"].split()[1:-1])
    return vocab


def join_lines(lines: list[str], vocab: Counter) -> str:
    """줄바꿈으로 나뉜 줄을 잇는다. 단어 중간에서 끊긴 것으로 보이면 붙이고, 아니면 띄운다."""
    out = lines[0]
    for nxt in lines[1:]:
        w1 = out.split()[-1] if out.split() else ""
        w2 = PUNCT_STRIP.sub("", nxt.split()[0]) if nxt.split() else ""
        if out and END_PUNCT.search(out):
            sep = " "                      # 문장이 끝났으면 띄움
        elif len(w2) <= 1:
            sep = ""                       # 한 글자 조각은 앞 단어에 붙임
        elif w1 and w1[-1] in PARTICLES:
            sep = " "                      # 조사로 끝나면 새 낱말
        else:
            sep = " " if vocab[w2] >= 1 else ""   # 뒤 조각이 책에 낱말로 나오면 띄움
        out += sep + nxt
    return out


def read_blocks(ocr_dir: Path, first: int, last: int, to_pdf, vocab: Counter):
    """인쇄 쪽 first~last에서 ('h', 소제목, 쪽) / ('p', 문단, 시작 쪽)을 차례로 낸다.
    쪽 끝의 문단이 문장부호 없이 끝나면 다음 쪽의 첫 문단과 잇는다."""
    carry = None  # 아직 끝나지 않은 문단 (본문, 시작 쪽)
    for printed in range(first, last + 1):
        rows = json.loads((ocr_dir / f"p{to_pdf(printed):03d}.json").read_text(encoding="utf-8"))
        for kind, val in page_blocks(rows):
            if kind == "h":
                if carry:
                    yield ("p", *carry)
                    carry = None
                yield ("h", val, printed)
                continue
            text, start = join_lines(val, vocab), printed
            if carry:
                text, start, carry = f"{carry[0]} {text}", carry[1], None
            if END_PUNCT.search(text):
                yield ("p", text, start)
            else:
                carry = (text, start)
    if carry:
        yield ("p", *carry)


# ── 4. 청크 만들기 ───────────────────────────────────────────
def clean_heading(text: str) -> str:
    """소제목에 섞인 한자 인식 잡음을 지운다."""
    return re.sub(r"\s+", " ", re.sub(r"[^가-힣0-9\s,·()~\-]", "", text)).strip()


def pack(pieces: list[str], sep: str) -> list[str]:
    """조각들을 순서대로 모아 MAX_CHARS를 넘지 않는 묶음으로 만든다."""
    groups, cur = [], ""
    for piece in pieces:
        if cur and len(cur) + len(piece) + 1 > MAX_CHARS:
            groups.append(cur)
            cur = piece
        else:
            cur = f"{cur}{sep}{piece}".strip()
    return groups + [cur] if cur else groups


def split_long(paragraph: str) -> list[str]:
    """너무 긴 문단은 문장 경계에서 나눈다."""
    if len(paragraph) <= MAX_CHARS:
        return [paragraph]
    return pack(re.split(r"(?<=[.?!])\s+", paragraph), " ")


def collect_sections(rg: dict, blocks) -> list[dict]:
    """한 쪽 범위의 문단을 (부분, 소제목)이 같은 것끼리 묶는다.
    split_heading에 지정한 소제목이 나오면 다음 부분(예: 특징 -> 필요한 기운)으로 넘어간다."""
    split = rg.get("split_heading")
    part, heading, sections = 0, rg["topic"], []
    for kind, val, page in blocks:
        if kind == "h":
            heading = clean_heading(val) or heading
            if split and part == 0 and heading == split:
                part = 1
            continue
        if not sections or sections[-1]["key"] != (part, heading):
            sections.append({"key": (part, heading), "texts": [], "pages": set()})
        sections[-1]["texts"].append(val)
        sections[-1]["pages"].add(page)
    return sections


def make_label(chapter: str, topic: str, part: str | None, heading: str) -> str:
    """청크 앞에 붙이는 위치 표시: [장 > 주제 > 부분 > 소제목] (중복은 생략)"""
    if part and heading == part:
        names = [part]
    else:
        names = [x for x in (part, heading) if x and x != topic]
    return "[" + " > ".join([chapter, topic, *names]) + "]"


def chunk_range(index: int, rg: dict, cfg: dict, sections: list[dict]) -> tuple[list[dict], int]:
    """한 쪽 범위의 청크 목록과, 너무 짧아 제외한 개수를 돌려준다."""
    parts = rg.get("parts") or [None]
    kinds = rg.get("kinds") or [rg.get("kind")] * len(parts)
    prefix = cfg.get("id_prefix", "basic")

    chunks, dropped = [], 0
    for s in sections:
        part_no, heading = s["key"]
        part = parts[min(part_no, len(parts) - 1)]
        first, last = min(s["pages"]), max(s["pages"])
        for body in pack([p for t in s["texts"] for p in split_long(t)], "\n"):
            if len(body) < MIN_CHARS:
                dropped += 1
                continue
            chunks.append({
                "id": f"{prefix}-r{index:02d}-{len(chunks) + 1:02d}",
                "text": f"{make_label(rg['chapter'], rg['topic'], part, heading)} {body}",
                "source": cfg["book"],
                "chapter": rg["chapter"],
                "topic": rg["topic"],
                "kind": kinds[min(part_no, len(kinds) - 1)],
                **({"group": rg["group"]} if rg.get("group") else {}),
                **({"part": part} if part else {}),
                "heading": heading,
                "printed_pages": f"{first}-{last}" if first != last else str(first),
                "chars": len(body),
            })
    return chunks, dropped


def apply_fixes(chunks: list[dict], fixes: list[dict]) -> None:
    """손으로 고친 내용(설정의 text_fixes)을 다시 적용해, 새로 만들어도 수정이 유지되게 한다."""
    by_id = {c["id"]: c for c in chunks}
    for fx in fixes:
        chunk = by_id.get(fx["id"])
        if not chunk or fx["find"] not in chunk["text"]:
            print(f"[경고] text_fixes를 적용하지 못함: {fx['id']} (청크 번호나 내용이 바뀌었는지 확인)")
            continue
        chunk["text"] = chunk["text"].replace(fx["find"], fx["replace"], 1)
        chunk["chars"] -= len(fx["find"]) - len(fx["replace"])


def save(chunks: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in chunks) + "\n", encoding="utf-8")
    lengths = sorted(c["chars"] for c in chunks)
    print(f"{path}: 청크 {len(chunks)}개, 길이 중앙값 {lengths[len(lengths) // 2]}자 "
          f"(최소 {lengths[0]}, 최대 {lengths[-1]})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="data/book/ranges_basic.json")
    cfg = json.loads(Path(ap.parse_args().config).read_text(encoding="utf-8"))

    ocr_dir, to_pdf = Path(cfg["ocr_dir"]), make_pager(cfg)
    vocab = build_vocab(ocr_dir)

    chunks, dropped = [], 0
    for index, rg in enumerate(cfg["ranges"]):
        blocks = read_blocks(ocr_dir, *rg["printed"], to_pdf, vocab)
        made, short = chunk_range(index, rg, cfg, collect_sections(rg, blocks))
        chunks += made
        dropped += short
    apply_fixes(chunks, cfg.get("text_fixes", []))

    if "outputs" in cfg:      # 묶음(group)별로 파일을 나눠 저장
        for group, path in cfg["outputs"].items():
            save([c for c in chunks if c.get("group") == group], Path(path))
    else:
        save(chunks, Path(cfg["output"]))
    print(f"{MIN_CHARS}자 미만이라 제외한 조각: {dropped}개")


if __name__ == "__main__":
    main()
