"""
[1. 수집] 블로그 '안녕, 사주명리'의 60일주 글을 받아 data/raw/ilju.json에 저장한다.
글 하나를 받을 때마다 저장하고 이미 받은 일주는 건너뛰므로, 중간에 끊겨도 다시 실행하면 이어서 받는다.
"""
import json
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

INDEX_URL = "https://yavares.tistory.com/pages/60%EC%9D%BC%EC%A3%BC-%ED%95%9C%EB%88%88%EC%97%90-%EB%B3%B4%EA%B8%B0"
HEADERS = {"User-Agent": "Mozilla/5.0 (saju-rag personal study project)"}
BLOCK_TAGS = ["p", "h1", "h2", "h3", "h4", "li", "blockquote", "tr"]
OUT = Path("data/raw/ilju.json")
DELAY = 1.5  # 서버에 부담을 주지 않기 위한 요청 간 대기(초)


def fetch(url: str) -> BeautifulSoup:
    res = requests.get(url, headers=HEADERS, timeout=15)
    res.raise_for_status()
    return BeautifulSoup(res.text, "html.parser")


def get_ilju_links() -> list[tuple[str, str]]:
    """목차 페이지에서 (일주 이름, 글 URL) 60개를 뽑는다."""
    body = fetch(INDEX_URL).select_one("div.contents_style")
    links = []
    for a in body.find_all("a", href=re.compile(r"^https://yavares\.tistory\.com/\d+$")):
        name = a.find(string=True, recursive=False)
        if name and re.fullmatch(r"[가-힣]{2}", name.strip()):
            links.append((name.strip(), a["href"]))
    return links


def extract_article(soup: BeautifulSoup) -> dict:
    """글에서 제목과 본문(블록 요소 하나 = 한 줄)을 뽑는다."""
    title = soup.select_one("meta[property='og:title']")["content"].strip()
    body = soup.select_one("div.contents_style")

    # 다른 글 미리보기 카드, 스크립트, 스타일은 본문이 아니므로 제거
    for tag in body.select("figure[data-ke-type='opengraph'], script, style"):
        tag.decompose()

    lines = []
    for el in body.find_all(BLOCK_TAGS):
        if el.find(BLOCK_TAGS):  # 안쪽 블록이 따로 처리되므로 중복 방지
            continue
        text = re.sub(r"[\s​\xa0]+", " ", el.get_text()).strip()
        if text:
            lines.append(text)
    return {"title": title, "text": "\n".join(lines)}


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    saved = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    results = {a["ilju"]: a for a in saved}

    failed = []
    for name, url in get_ilju_links():
        if name in results:
            continue
        try:
            article = extract_article(fetch(url))
        except Exception as e:  # 한 글이 실패해도 나머지는 계속 받는다
            print(f"{name} 실패: {e}")
            failed.append(name)
            continue
        results[name] = {"ilju": name, "url": url, **article}
        OUT.write_text(json.dumps(list(results.values()), ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{name} 저장 ({len(article['text'])}자)")
        time.sleep(DELAY)

    print(f"완료: {len(results)}개 일주 -> {OUT}")
    if failed:
        print("실패:", ", ".join(failed))


if __name__ == "__main__":
    main()
