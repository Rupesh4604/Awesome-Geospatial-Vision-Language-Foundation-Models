"""Downloads what the paper network is built from, for every arXiv paper the repo tracks.

papers/authors.json  title, authors, date, abstract (arXiv API)         committed
papers/s2.json       citation count, reference ids (Semantic Scholar)   committed
papers/text/<id>.txt full text, only for spotting dataset names         local only (gitignored)

Only missing metadata and texts are downloaded; citations are refreshed on every run.
Usage (repo root):  python scripts/fetch_papers.py   then   python scripts/build_graph.py
"""
import html
import io
import json
import pathlib
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "papers"
TEXT = OUT / "text"
ARXIV = re.compile(r"(?:arxiv\.org/abs/|hf\.co/papers/)(\d{4}\.\d{4,5})")
NS = {"a": "http://www.w3.org/2005/Atom"}


def get(url, data=None):
    """Fetch a URL, waiting and retrying on rate limits and network errors; a 404 is final."""
    request = urllib.request.Request(url, data=data, headers={
        "User-Agent": "paper-network/1.0", "Content-Type": "application/json"})
    for attempt in range(5):
        try:
            return urllib.request.urlopen(request, timeout=90).read()
        except urllib.error.HTTPError as error:
            if error.code == 404 or attempt == 4:
                raise
        except OSError:
            if attempt == 4:
                raise
        time.sleep(30)


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8", newline="\n")


def metadata(ids):
    path = OUT / "authors.json"
    papers = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    missing = [i for i in ids if i not in papers]
    for start in range(0, len(missing), 50):
        feed = get("https://export.arxiv.org/api/query?max_results=50&id_list=" + ",".join(missing[start:start + 50]))
        for entry in ET.fromstring(feed).findall("a:entry", NS):
            key = re.sub(r"v\d+$", "", entry.find("a:id", NS).text.split("/abs/")[1])
            papers[key] = {
                "title": " ".join(entry.find("a:title", NS).text.split()),
                "authors": [a.find("a:name", NS).text for a in entry.findall("a:author", NS)],
                "date": entry.find("a:published", NS).text[:10],
                "abstract": " ".join(entry.find("a:summary", NS).text.split())}
        time.sleep(5)
    save(path, papers)
    print(f"metadata: {len(missing)} new, {sum(i in papers for i in ids)}/{len(ids)} papers", flush=True)


def citations(ids):
    path = OUT / "s2.json"
    known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    try:
        reply = json.loads(get("https://api.semanticscholar.org/graph/v1/paper/batch?fields=citationCount,references.paperId",
                               json.dumps({"ids": ["ARXIV:" + i for i in ids]}).encode()))
    except OSError as error:
        print(f"citations: Semantic Scholar unavailable ({error}); kept the previous file")
        return
    for key, paper in zip(ids, reply):
        if paper:
            refs = sorted(r["paperId"] for r in paper.get("references") or [] if r.get("paperId"))
            known[key] = {"c": paper["citationCount"], "r": refs or known.get(key, {}).get("r", [])}
    save(path, known)
    print(f"citations: {len(known)} papers", flush=True)


def plain_text(page):
    if page[:4] == b"%PDF":
        import pypdf  # only for papers that have no HTML version
        return "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(page)).pages)
    body = page.decode("utf-8", "replace")
    body = re.sub(r"<(script|style|math)[\s\S]*?</\1>", " ", body)
    body = re.sub(r'<section[^>]*class="ltx_bibliography[\s\S]*?</section>', " ", body)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


def texts(ids):
    failed = []
    for key in ids:
        path = TEXT / f"{key}.txt"
        if path.exists():
            continue
        for url in (f"https://arxiv.org/html/{key}", f"https://arxiv.org/pdf/{key}"):
            try:
                path.write_text(plain_text(get(url)), encoding="utf-8")
                break
            except (OSError, ImportError) as error:
                problem = str(error)
                time.sleep(3)
        else:
            failed.append(f"{key} ({problem})")
        time.sleep(3)
    print(f"text: {sum((TEXT / f'{i}.txt').exists() for i in ids)}/{len(ids)} papers", *failed, sep="\n  ")


def main():
    sources = ("03-registry/models.json", "03-registry/leaderboard.json", "README.md")
    ids = sorted({i for f in sources for i in ARXIV.findall((ROOT / f).read_text(encoding="utf-8"))})
    TEXT.mkdir(parents=True, exist_ok=True)
    metadata(ids)
    citations(ids)
    texts(ids)


if __name__ == "__main__":
    main()
