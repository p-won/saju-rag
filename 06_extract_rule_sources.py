"""
[6. 규칙 원문] 룰 엔진으로 옮길 쪽 범위를 청킹하지 않고 읽기 좋은 마크다운으로 뽑는다.
입력  data/book/ranges_deep.json의 rule_sources 항목
출력  data/book/rule_sources/<file>   (쪽 표시 + 소제목 + 문단)
정제 규칙은 05_chunk_book.py와 같음
"""
import importlib
import json
from pathlib import Path

_chunk = importlib.import_module("05_chunk_book")      # 숫자로 시작하는 모듈명은 import 문을 못 쓴다
build_vocab, clean_heading, make_pager, read_blocks = (
    _chunk.build_vocab, _chunk.clean_heading, _chunk.make_pager, _chunk.read_blocks)

CONFIG = Path("data/book/ranges_deep.json")
OUT_DIR = Path("data/book/rule_sources")


def main() -> None:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    ocr_dir, to_pdf = Path(cfg["ocr_dir"]), make_pager(cfg)
    vocab = build_vocab(ocr_dir)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    for src in cfg["rule_sources"]:
        first, last = src["printed"]
        lines = [
            f"# {cfg['book']} {first}~{last}쪽: {src['name']}",
            "",
            f"- 용도: {src['rule']}",
            f"- RAG에도 사용: {'예' if src['also_rag'] else '아니오'}",
            "- 쪽 번호는 인쇄된 쪽 번호이고, 정제 규칙은 05_chunk_book.py와 같다(한자·도표 잡음은 일부 남아 있을 수 있음).",
            "",
        ]
        current_page, paragraphs = None, 0
        for kind, val, page in read_blocks(ocr_dir, first, last, to_pdf, vocab):
            if page != current_page:
                lines += ["", f"<!-- 인쇄 {page}쪽 -->"]
                current_page = page
            if kind == "h":
                lines += ["", f"## {clean_heading(val) or val}", ""]
            else:
                lines += [val, ""]
                paragraphs += 1
        path = OUT_DIR / src["file"]
        path.write_text("\n".join(lines), encoding="utf-8")
        print(f"{src['name']} ({first}~{last}쪽): 문단 {paragraphs}개 -> {path}")


if __name__ == "__main__":
    main()
