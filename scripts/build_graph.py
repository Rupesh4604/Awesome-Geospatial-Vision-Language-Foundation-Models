"""Builds 03-registry/network.json (papers, similarity links, domains, author teams) for network.html.

Usage (repo root):  python scripts/fetch_papers.py   then   python scripts/build_graph.py
Inputs live in papers/ (see fetch_papers.py). Needs networkx and numpy.
"""
import collections
import json
import math
import pathlib
import re
import sys
import unicodedata

import networkx as nx

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / "papers"
if not any((CACHE / "text").glob("*.txt")):
    sys.exit("No paper text in papers/text. Run: python scripts/fetch_papers.py")
read = lambda p: p.read_text(encoding="utf-8")
ARXIV = re.compile(r"(?:arxiv\.org/abs/|hf\.co/papers/)(\d{4}\.\d{4,5})")

models = json.loads(read(ROOT / "03-registry/models.json"))["models"]
bench = json.loads(read(ROOT / "03-registry/leaderboard.json"))["benchmarks"]
readme = read(ROOT / "README.md")
meta = json.loads(read(CACHE / "authors.json"))

# Area of work = the README section a paper is listed under.
areas, section = {}, ""
for line in readme.splitlines():
    if line.startswith("#"):
        section = line.lstrip("# ")
    elif line.startswith("|") and section:
        for i in ARXIV.findall(line):
            areas.setdefault(i, section)
        for url in re.findall(r"\((https?://[^)\s]+)\)", line):
            areas.setdefault(url, section)

nodes, edges = {}, []


def paper(key, name, link, kind, year, org=""):
    n = nodes.get(key)
    if n:
        if name not in n["names"]:
            n["names"].append(name)
        return
    nodes[key] = {"id": key, "kind": kind, "names": [name], "link": link, "year": year, "org": org}


def keyof(link, name):
    m = ARXIV.search(link)
    return m.group(1) if m else "x:" + name


for m in models:
    paper(keyof(m["link"], m["name"]), m["name"], m["link"],
          "vlm" if m.get("track") == "vlm" else "vision", m["year"], m.get("org", ""))
for b in bench:
    paper(keyof(b["link"], b["name"]), b["name"], b["link"], "benchmark", b["year"])
for k, n in nodes.items():
    info = meta.get(k, {})
    n["title"] = info.get("title", "")
    n["authors"] = info.get("authors", [])
    # LHRS-Bot-Nova shares LHRS-Bot's README row, which links only the first paper
    n["area"] = areas.get(k) or areas.get(n["link"]) or (areas.get("2402.02544") if k == "2411.09301" else None) or {"vlm": "Vision-Language (other)", "vision": "Vision Foundation Models",
                                 "benchmark": "Benchmarks"}[n["kind"]]


# ---- authors: one node per name, split when two papers with that name share nothing else
def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z ]", " ", s.lower()).split())


by_name = collections.defaultdict(list)
display = {}
for k, n in nodes.items():
    for a in n["authors"]:
        if k not in by_name[norm(a)]:
            by_name[norm(a)].append(k)
        display.setdefault(norm(a), a)


def linked(p, q, me):
    others = lambda k: {norm(a) for a in nodes[k]["authors"]} - {me}
    orgs = lambda k: set(nodes[k]["org"].replace("+", "").split("/")) - {"", "Academic", "Multiple"}
    return bool(others(p) & others(q) or orgs(p) & orgs(q))


ambiguous = 0
for name, papers in sorted(by_name.items()):
    groups = []
    for p in papers:
        hit = [g for g in groups if any(linked(p, q, name) for q in g)]
        merged = [p] + [q for g in hit for q in g]
        groups = [g for g in groups if g not in hit] + [merged]
    ambiguous += len(groups) > 1
    for i, g in enumerate(sorted(groups, key=len, reverse=True)):
        key = f"a:{name}:{i}"
        nodes[key] = {"id": key, "kind": "author", "names": [display[name]], "papers": len(g),
                      "sameName": len(groups) > 1}
        edges += [[key, p, "wrote"] for p in g]

# ---- datasets and benchmarks mentioned in each paper's text (case-sensitive, at least twice)
DATASETS = {
    "BigEarthNet": r"BigEarthNet", "EuroSAT": r"EuroSAT", "fMoW": r"(?:fMoW|FMoW)", "DOTA": r"DOTA",
    "DIOR": r"DIOR", "FAIR1M": r"FAIR1M", "xBD": r"xBD", "xView": r"xView", "LEVIR": r"LEVIR(?:-CD|-CC)?",
    "SECOND (change)": r"SECOND", "iSAID": r"iSAID", "LoveDA": r"LoveDA", "OpenEarthMap": r"OpenEarthMap",
    "Potsdam": r"Potsdam", "Vaihingen": r"Vaihingen", "UCM": r"(?:UCM|UC Merced)", "AID": r"AID",
    "NWPU": r"NWPU(?:-RESISC45|-VHR-?10|-Captions)?", "RSICD": r"RSICD", "RSVQA": r"RSVQA",
    "RSITMD": r"RSITMD", "SEN12MS": r"SEN12MS", "Sen1Floods11": r"Sen1Floods11", "So2Sat": r"So2Sat",
    "SpaceNet": r"SpaceNet", "PASTIS": r"PASTIS(?:-R)?", "MADOS": r"MADOS", "DynamicEarthNet": r"DynamicEarthNet",
    "EarthNet2021": r"EarthNet2021", "MajorTOM": r"Major[- ]?TOM", "SSL4EO": r"SSL4EO(?:-S12)?",
    "MillionAID": r"Million-?AID", "SkyScript": r"SkyScript", "RS5M": r"RS5M", "LHRS-Align": r"LHRS-Align",
    "MMRS-1M": r"MMRS(?:-1M)?", "RSTeller": r"RSTeller", "ChatEarthNet": r"ChatEarthNet",
    "EarthReason": r"EarthReason", "RRSIS-D": r"RRSIS-D", "RefSegRS": r"RefSegRS", "RSICap": r"RSICap",
    "DisasterM3": r"DisasterM3", "MME-RealWorld": r"MME-RealWorld", "LRS-VQA": r"LRS-VQA",
    "GeoChat-Instruct": r"GeoChat-Instruct", "VHR-10": r"VHR-?10", "DeepGlobe": r"DeepGlobe",
}
vocab = {name: (pat, "d:" + name, "dataset") for name, pat in DATASETS.items()}
for k, n in list(nodes.items()):
    if n["kind"] == "benchmark" or any(x == b["name"] for b in bench for x in n["names"]):
        for name in {b["name"] for b in bench if keyof(b["link"], b["name"]) == k}:
            for alias in re.split(r" / ", re.sub(r" \(.*\)", "", name)):
                vocab[alias] = (re.escape(alias), k, "benchmark")

text_count = 0
for k, n in list(nodes.items()):
    f = CACHE / "text" / f"{k}.txt"
    if n["kind"] == "author" or not f.exists():
        continue
    body = read(f).partition("\nLINKS ")[0]
    cut = max(body.rfind(" References "), body.rfind("\nReferences"), body.rfind("REFERENCES"))
    if cut > len(body) * 0.4:
        body = body[:cut]
    if len(body) < 5000:
        continue
    text_count += 1
    n["textRead"] = True
    for name, (pat, target, kind) in vocab.items():
        if target == k or len(re.findall(rf"(?<![\w-]){pat}(?![\w]|-[A-Z0-9])", body)) < 2:
            continue
        if target not in nodes:
            nodes[target] = {"id": target, "kind": "dataset", "names": [name]}
        if [k, target, "mentions"] not in edges:
            edges.append([k, target, "mentions"])

# ---- paper to paper similarity
s2 = json.loads(read(CACHE / "s2.json"))
P = sorted(k for k, n in nodes.items() if n["kind"] in ("vision", "vlm", "benchmark"))
STOP = set("the a an and or of to in for on with we our is are this that by from as it its be can which these their "
           "remote sensing model models based image images data propose proposed method methods results".split())
tf = {k: collections.Counter(w for w in re.findall(r"[a-z][a-z-]+", (meta.get(k, {}).get("title", "") + " " +
      meta.get(k, {}).get("abstract", "")).lower()) if w not in STOP) for k in P}
df = collections.Counter(w for k in P for w in tf[k])
vec = {}
for k in P:
    v = {w: c * math.log(len(P) / df[w]) for w, c in tf[k].items()}
    z = math.sqrt(sum(x * x for x in v.values())) or 1
    vec[k] = {w: x / z for w, x in v.items()}
authors_of = {k: {a for a, b, r in edges if r == "wrote" and b == k} for k in P}
refs = {k: set(s2.get(k, {}).get("r", [])) for k in P}
overlap = lambda a, b: len(a & b) / math.sqrt(len(a) * len(b)) if a and b else 0.0


def similarity(a, b):
    text = sum(x * vec[b].get(w, 0) for w, x in vec[a].items())
    return 0.5 * overlap(refs[a], refs[b]) + 0.3 * text + 0.2 * overlap(authors_of[a], authors_of[b])


sim = {a: sorted(((round(similarity(a, b), 3), b) for b in P if b != a), reverse=True)[:6] for a in P}
links = {tuple(sorted((a, b))): w for a in P for w, b in sim[a][:4] if w > 0.05}

# ---- author teams: communities of papers that share authors
co = nx.Graph()
co.add_nodes_from(P)
for i, a in enumerate(P):
    for b in P[i + 1:]:
        if authors_of[a] & authors_of[b]:
            co.add_edge(a, b, weight=len(authors_of[a] & authors_of[b]))
teams = sorted((c for c in nx.community.louvain_communities(co, weight="weight", seed=7)), key=lambda c: (-len(c), min(c)))
team_of, team_names = {}, {}
for members in teams:
    if len(members) < 3:
        name = ""
    else:
        count = collections.Counter(a for k in members for a in authors_of[k])
        name = " · ".join(nodes[a]["names"][0] for a, _ in sorted(count.items(), key=lambda x: (-x[1], x[0]))[:2])
    for k in members:
        team_of[k] = name


def radius(k):
    return 0.011 + 0.0042 * min(s2.get(k, {}).get("c", 0), 900) ** 0.33


def layout(group_of):
    """One circle per group, packed largest first; papers inside pulled together by similarity."""
    groups = collections.defaultdict(list)
    for k in P:
        groups[group_of[k]].append(k)
    # group "" = no recurring team: each of those papers is placed on its own, without a blob
    for k in groups.pop("", []):
        groups["\0" + k] = [k]
    order = sorted(groups, key=lambda g: (-len(groups[g]), g))
    local, size = {}, {}
    for g in order:
        members = groups[g]
        sub = nx.Graph()
        sub.add_nodes_from(members)
        sub.add_weighted_edges_from((a, b, w) for (a, b), w in links.items() if a in sub and b in sub)
        R = 1.75 * math.sqrt(sum(radius(k) ** 2 for k in members))
        start = nx.spring_layout(sub, seed=7, iterations=80, k=1.6 / len(sub) ** 0.5) if len(sub) > 1 else {members[0]: (0, 0)}
        pts = {k: [float(x) * R * 0.85, float(y) * R * 0.85] for k, (x, y) in start.items()}
        for _ in range(300):  # push overlapping bubbles apart, keep them inside the circle
            for i, a in enumerate(members):
                for b in members[i + 1:]:
                    dx, dy = pts[b][0] - pts[a][0], pts[b][1] - pts[a][1]
                    d, need = math.hypot(dx, dy) or 1e-6, radius(a) + radius(b) + 0.022
                    if d < need:
                        push = (need - d) / 2 / d
                        pts[a][0] -= dx * push; pts[a][1] -= dy * push
                        pts[b][0] += dx * push; pts[b][1] += dy * push
            for k in members:
                d = math.hypot(*pts[k])
                if d > R:
                    pts[k] = [pts[k][0] * R / d, pts[k][1] * R / d]
        local[g], size[g] = pts, R + (0.05 if g[0] != "\0" else 0.0)
    discs = {}
    for g in order:
        step = 0
        while True:
            r, t = 0.01 * step ** 0.62, step * 2.399963
            x, y = 1.35 * r * math.cos(t), r * math.sin(t)
            if all(math.hypot(x - dx, y - dy) > size[g] + dr + 0.035 for dx, dy, dr in discs.values()):
                break
            step += 1
        discs[g] = (x, y, size[g])
    pos = {k: (discs[g][0] + x, discs[g][1] + y) for g in order for k, (x, y) in local[g].items()}
    lo = [min(d[i] - d[2] for d in discs.values()) for i in (0, 1)]
    hi = [max(d[i] + d[2] for d in discs.values()) for i in (0, 1)]
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    f = 2 / max(hi[0] - lo[0], hi[1] - lo[1])
    pos = {k: (x - cx, y - cy) for k, (x, y) in pos.items()}
    discs = {g: (x - cx, y - cy, r) for g, (x, y, r) in discs.items()}
    return ({k: [round(x * f, 4), round(y * f, 4)] for k, (x, y) in pos.items()},
            [{"name": g, "x": round(x * f, 4), "y": round(y * f, 4), "r": round(r * f, 4), "n": len(groups[g])}
             for g, (x, y, r) in discs.items() if g[0] != "\0"], f)


by_domain, domain_blobs, f1 = layout({k: nodes[k]["area"] for k in P})
by_team, team_blobs, f2 = layout(team_of)
mentions = collections.defaultdict(list)
for a, b, r in edges:
    if r == "mentions":
        mentions[a].append(nodes[b]["names"][0])
papers = []
for k in P:
    n, m = nodes[k], meta.get(k, {})
    papers.append({
        "id": k, "name": " / ".join(n["names"]), "title": m.get("title") or n["names"][0], "kind": n["kind"],
        "authors": n["authors"],
        "keys": [next(x for x in authors_of[k] if x.startswith(f"a:{norm(a)}:")) for a in n["authors"]], "date": m.get("date", str(n["year"])),
        "year": int(m.get("date", str(n["year"]))[:4]), "domain": n["area"], "team": team_of[k], "link": n["link"],
        "abstract": m.get("abstract", ""), "cites": s2.get(k, {}).get("c"), "datasets": sorted(mentions[k]),
        "similar": [b for w, b in sim[k] if w > 0.05], "domainXY": by_domain[k], "teamXY": by_team[k],
        "rDomain": round(radius(k) * f1, 4), "rTeam": round(radius(k) * f2, 4)})
(ROOT / "03-registry/network.json").write_text(json.dumps(
    {"papers": papers, "links": [[a, b, w] for (a, b), w in sorted(links.items())],
     "blobs": {"domain": domain_blobs, "team": team_blobs}}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(len(papers), "papers", len(links), "links", len(domain_blobs), "domains", len(team_blobs), "teams")
print([(b["name"], b["n"]) for b in team_blobs])
