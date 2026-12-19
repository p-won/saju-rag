"""
[4. OCR] 스캔본 PDF를 쪽별로 읽어 줄의 위치와 글자를 저장한다. (macOS Vision, 한글 우선)
출력  data/book/ocr/<책 이름>/pNNN.json
      줄마다 y(0=아래, 1=위), x0/x1(왼쪽/오른쪽 끝), h(글자 높이), text. 위치는 청킹에서 사용한다.
필요  macOS, Xcode 명령행 도구(swiftc), poppler(pdftoppm, pdfinfo)
이미 만든 쪽은 건너뛰므로 중간에 끊겨도 다시 실행하면 이어서 한다.
"""
import argparse
import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SWIFT_SRC = Path(__file__).parent / "04_ocr_page.swift"
OUT_ROOT = Path("data/book/ocr")
DPI = 200
WORKERS = 3
ROW_TOLERANCE = 0.008  # 같은 줄로 볼 세로 위치 차이 (쪽 높이 대비 비율)


def build_binary() -> Path:
    """Swift OCR 도구를 한 번만 컴파일한다."""
    binary = OUT_ROOT / ".bin" / "ocr_page"
    if not binary.exists():
        binary.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["swiftc", "-O", str(SWIFT_SRC), "-o", str(binary)], check=True)
    return binary


def page_count(pdf: Path) -> int:
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, errors="replace").stdout
    return int(next(l.split()[1] for l in out.splitlines() if l.startswith("Pages:")))


def arrange(raw: str) -> list[dict]:
    """OCR 조각을 위에서 아래로 정렬하고, 같은 높이의 조각은 왼쪽부터 한 줄로 묶는다."""
    items = []  # (y, x0, x1, h, text)
    for line in raw.splitlines():
        parts = line.split("\t", 4)
        if len(parts) == 5:
            items.append((*map(float, parts[:4]), parts[4]))
    items.sort(key=lambda t: -t[0])

    rows = []
    for item in items:
        if rows and abs(rows[-1][0][0] - item[0]) <= ROW_TOLERANCE:
            rows[-1].append(item)
        else:
            rows.append([item])

    result = []
    for row in rows:
        row.sort(key=lambda t: t[1])
        result.append({
            "y": round(sum(t[0] for t in row) / len(row), 4),
            "x0": round(row[0][1], 4),
            "x1": round(max(t[2] for t in row), 4),
            "h": round(max(t[3] for t in row), 4),
            "text": "    ".join(t[4] for t in row),
        })
    return result


def ocr_page(pdf: Path, page: int, binary: Path) -> list[dict]:
    """PDF 한 쪽을 이미지로 바꾼 뒤 OCR한다."""
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "page"
        subprocess.run(
            ["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(DPI), "-png", "-singlefile", str(pdf), str(prefix)],
            capture_output=True, check=True,
        )
        raw = subprocess.run([str(binary), f"{prefix}.png"], capture_output=True, text=True, check=True).stdout
    return arrange(raw)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", required=True, type=Path)
    pdf = parser.parse_args().pdf

    book_dir = OUT_ROOT / pdf.stem
    book_dir.mkdir(parents=True, exist_ok=True)
    binary = build_binary()
    total = page_count(pdf)
    todo = [p for p in range(1, total + 1) if not (book_dir / f"p{p:03d}.json").exists()]
    print(f"{pdf.name}: 전체 {total}쪽, 이번에 처리할 쪽 {len(todo)}개")

    def work(page: int) -> None:
        rows = ocr_page(pdf, page, binary)
        (book_dir / f"p{page:03d}.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for done, _ in enumerate(pool.map(work, todo), 1):
            if done % 25 == 0 or done == len(todo):
                print(f"  {done}/{len(todo)}쪽 완료", flush=True)


if __name__ == "__main__":
    main()
