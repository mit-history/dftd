import argparse
import csv
import json
import re
import sqlite3
import subprocess
import tempfile
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from email.utils import parsedate_to_datetime
from itertools import chain
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src/data"
OUT = DATA / "author-names"
STANDARDIZED = DATA / "standardized-data"
CACHE = ROOT / "src/.observablehq/cache/author-search.sqlite"


def open_cache(*, readonly=False, timeout=5):
    if readonly:
        return closing(sqlite3.connect(CACHE.as_uri() + "?mode=ro", uri=True, timeout=timeout))
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    return closing(sqlite3.connect(CACHE, timeout=timeout))


def cache_tables(db):
    return {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def compile_mapping(path, args):
    counts, earliest = count_names()
    path.parent.mkdir(exist_ok=True)
    data = read_mapping(path)
    if args.mode == "auto":
        collect_candidates(path, data, counts, earliest, args.limit)
        if args.collect_only:
            return
        data = read_mapping(path)

    report, skipped = seed_source_ids(data, source_references())
    write_reports(counts, report)
    names = {name for _, name in counts}
    eligible = names - skipped
    groups = group(eligible, data["mapped"], args.ids, data["ids"])
    respect_reviews(groups, data)

    if args.mode in WIKIDATA_MODES:
        enrich_groups(args, counts, earliest, groups, data["ids"])
        groups = group(eligible, groups)
        respect_reviews(groups, data)
    if args.consolidate:
        consolidate(counts, groups, data)
        respect_reviews(groups, data)

    publish_groups(path, data, groups, names, counts)
    if args.mode == "auto":
        viaf_pipeline(path, reconcile=True)


def collect_candidates(path, data, counts, earliest, limit):
    trial = {label: list(names) for label, names in data["mapped"].items()}
    ids = data["ids"].copy()
    with ThreadPoolExecutor(max_workers=2) as pool:
        records = pool.submit(viaf_pipeline, path, search=True, expand=True, limit=limit)
        batch = pool.submit(search, counts, earliest, trial, limit, ids, batch=True)
        batch.result()
        identified = records.result()
    search(counts, earliest, trial, limit, ids, excluded=identified)


def enrich_groups(args, counts, earliest, groups, ids):
    cached = args.mode in {"cached", "auto"}
    try:
        search(counts, earliest, groups, 0 if cached else args.limit, ids,
               batch=cached or args.mode == "batch", titles=args.mode == "titles")
    except (URLError, TimeoutError, RuntimeError) as exc:
        raise SystemExit(f"Wikidata lookup stopped: {exc}. Rerun the same command to resume from cache.") from exc

PARTICLES = set("de du des d le la les van von der den da di del sieur comte abbe auteur".split())
GENERATIONS = set("elder younger junior senior jr sr pere fils aine jeune jungere altere ii iii".split())

def words(name):
    plain = unicodedata.normalize("NFKD", name.casefold())
    tokens = re.findall(r"[^\W\d_]+", "".join(c for c in plain if not unicodedata.combining(c)))
    return tuple(sorted(w for w in tokens if w not in {"dit", "dite", "ps", "pseud"}))

def query_name(name):
    match = re.fullmatch(r"([^(),]+)(?:,\s*|\s*\()([^(),]+)\)?", name)
    if match and not re.match(r"(the |Duke |Margravine )", match[2], re.I):
        return f"{match[2]} {match[1].strip()}"
    return name

def name_groups(counts, mapped):
    pending = defaultdict(set)
    totals = Counter()
    for (_, name), count in counts.items():
        key = words(name)
        if name not in mapped and len(key) >= 2 and not re.search(r"\d|\?|\b(?:ou|et|and|musique de)\b", name, re.I):
            pending[key].add(name)
            totals[key] += count
    return {k: sorted(pending[k]) for k in sorted(pending, key=lambda k: (-totals[k], k))}


def best_query(names):
    return min(map(query_name, names), key=lambda q: (bool(re.search(r"[,()]", q)), len(q), q))

def needs_review(spellings):
    orders = defaultdict(set)
    for name in spellings:
        if name.count("(") != name.count(")") or name.endswith((",", "…")):
            return True
        if "-" in name and len(name.split()) == 1:
            return True
        parts = re.fullmatch(r"([^(),]+)[,(]\s*([^(),]+)\)?", name)
        if parts:
            orders[words(parts[1])].add(tuple(re.findall(r"[^\W\d_]+", parts[2].casefold())))
    return any(len(variants) > 1 for variants in orders.values())

def title_signature(title):
    text = re.sub(r"^(.*?)\s*\((le|la|les)\)$", r"\2 \1", title.strip().casefold())
    plain = unicodedata.normalize("NFKD", text)
    return tuple(re.findall(r"[^\W_]+", "".join(c for c in plain if not unicodedata.combining(c))))

def sparql_forms(original):
    forms = {original}
    for part in [original, *re.split(r"\s+(?:-?\s*pseud\.?\s*-?|dit[e]?|ou|aka)\s+", original, flags=re.I)]:
        part = part.strip(" *…")
        inverted = re.sub(r"^\(([^)]+)\),?\s+(.+)", r"\2 \1", part)
        stripped = re.sub(r"\([^()]*\)", "", part).strip(" ,")
        if stripped.casefold() in {"madame", "monsieur", "mme", "m.", "mlle"}:
            stripped = ""
        for raw in (part, inverted, query_name(part), stripped):
            name = " ".join(re.sub(r"[()\[\]*]", "", raw).split()).strip(", .")
            if not name:
                continue
            forms.add(name)
            forms.add(re.sub(r"\b(\w)\.(?=\s)", r"\1", name))
            forms.add(re.sub(r"\b([A-Z]) (?=\w)", r"\1. ", name))
            tokens = name.split()
            if len(tokens) > 1 and "," not in name:
                i = len(tokens) - 1
                while i and tokens[i-1].casefold() in PARTICLES:
                    i -= 1
                if i:
                    forms.add(" ".join(tokens[i:]) + ", " + " ".join(tokens[:i]))
                    if i < len(tokens)-1:
                        forms.add(" ".join(tokens[:i] + tokens[-1:]))
    for form in list(forms):
        forms.add("".join(c for c in unicodedata.normalize("NFD", form)
                          if not unicodedata.combining(c)).replace("’", "'"))
    return sorted(forms)

def performances():
    bounds = json.loads((DATA / "timeline-ranges.json").read_text(encoding="utf-8"))
    paths = sorted(STANDARDIZED.glob("*.csv"))
    if not paths:
        raise SystemExit("Generate the standardized CSVs with node src/data/performances.json.js --csv")
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = csv.DictReader(f)
            required = {"source", "place", "authors", "title", "year"}
            if not required.issubset(rows.fieldnames or []):
                raise ValueError(f"Missing standardized performance columns in {path.name}")
            for row in rows:
                if not row["year"]:
                    continue
                year = int(row["year"])
                if bounds["minYear"] <= year <= bounds["maxYear"]:
                    yield row, year

def count_names():
    counts = Counter()
    earliest = {}
    for row, year in performances():
        source = row["place"] if row["source"].startswith("teatro ") else row["source"].title()
        for name in {credit.strip() for credit in row["authors"].split(";")}:
            if name:
                counts[source, name] += 1
                earliest[name] = min(year, earliest.get(name, year))
    return counts, earliest

def play_titles():
    titles = defaultdict(dict)
    for row, _ in performances():
        name, title = row["authors"], row["title"]
        if name and ";" not in name and len(title) >= 5:
            titles[name][title.casefold()] = title
    return titles

def credit_metadata():
    refs = {}

    def remember(catalogue, name, viaf, person_id, label="", status=""):
        key = catalogue, name.strip(), viaf or ""
        ref = dict(person_id=person_id, label=label, status=status)
        if refs.setdefault(key, ref) != ref:
            raise ValueError(f"Conflicting source metadata for {key}")

    with (DATA / "london/LSDB-TransnationalStages-Sample.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("AuthorVIAF") or row.get("AuthorWikidata"):
                remember("theatronomics", row["AuthorName"], row["AuthorVIAF"], row["AuthorId"],
                         row["AuthorLabel"], row["AuthorReview"])
    if __package__:
        from .fetch_dutch_ids import read_author_links
    else:
        from fetch_dutch_ids import read_author_links
    for name, link in read_author_links(DATA / "dutch_data_1638_1815.csv").items():
        remember("onstage", name, link["VIAF"], link["Id"], link["Label"])
    with (DATA / "danish-works.json").open(encoding="utf-8") as f:
        for work in json.load(f):
            for credit in work.get("contributors") or []:
                person = credit.get("person") or {}
                if person.get("viaf_id") or person.get("wikidata_id"):
                    remember("artex", person["name"], person.get("viaf_id"), str(person["id"]), person["name"])
    return refs

def source_references():
    catalogues = {"dutch": "onstage", "danish": "artex",
                  "drury lane": "theatronomics", "covent garden": "theatronomics"}
    refs = credit_metadata()
    seen = set()
    for row, _ in performances():
        catalogue = catalogues.get(row["source"], row["source"])
        names = [n.strip() for n in row["authors"].split(";")]
        columns = []
        for field in ("viaf_id", "wikidata_id"):
            raw = row.get(field)
            values = [v.strip() for v in raw.split(";")] if raw else [""] * len(names)
            if len(values) != len(names):
                raise ValueError(f"Misaligned {field} for {row['authors']!r}")
            columns.append(values)
        for name, value, qid in zip(names, *columns):
            key = catalogue, name, value
            if (key, qid) in seen:
                continue
            seen.add((key, qid))
            ref = refs.get(key, {})
            viaf = value or None
            if qid == "DNE":
                qid = None
            if not viaf and not qid:
                continue
            if not name or (viaf and not re.fullmatch("[1-9][0-9]*", viaf)):
                raise ValueError(f"Invalid VIAF credit: {key}")
            if qid and not re.fullmatch("Q[1-9][0-9]*", qid):
                raise ValueError(f"Invalid Wikidata ID for {name}: {qid}")
            yield dict(name=name, catalogue=catalogue, person_id=ref.get("person_id"),
                       label=ref.get("label"), status=ref.get("status"),
                       viaf_id=viaf, wikidata_id=qid)

def linked_credits(claims, accepted, owners):
    graph = defaultdict(set)
    for link in chain.from_iterable(claims.values()):
        name = link["name"]
        nodes = [("name", name)]
        if link.get("person_id"):
            nodes.append((link["catalogue"], link["person_id"]))
        for value in (link.get("viaf_id"), link.get("wikidata_id")):
            if value:
                nodes.append(("authority", value))
                if value in owners:
                    nodes.append(("group", owners[value]))
        if name in accepted:
            nodes.append(("group", accepted[name]))
        for node in nodes[1:]:
            graph[nodes[0]].add(node)
            graph[node].add(nodes[0])

    seen = set()
    for name in sorted(claims):
        start = ("name", name)
        if start in seen:
            continue
        component, pending = set(), [start]
        while pending:
            node = pending.pop()
            if node not in component:
                component.add(node)
                pending.extend(graph[node])
        seen.update(component)
        names = sorted(n for kind, n in component if kind == "name")
        labels = {n for kind, n in component if kind == "group"}
        yield names, labels, [r for n in names for r in claims[n]]


def seed_source_ids(data, links):
    groups, ids, viafs = data["mapped"], data["ids"], data["viaf_by_name"]
    accepted = {n: label for label, variants in groups.items() for n in variants}
    owners = {q: label for label, q in ids.items()}
    owners.update({v: accepted[n] for n, v in viafs.items()})
    blocked = set().union(*review_pairs(data))
    claims = defaultdict(list)
    for link in links:
        claims[link["name"]].append(link)
    added, skipped, report = set(), set(), []
    for names, labels, refs in linked_credits(claims, accepted, owners):
        viaf_ids = {r["viaf_id"] for r in refs if r.get("viaf_id")}
        wikidata_ids = {r["wikidata_id"] for r in refs if r.get("wikidata_id")}
        if not viaf_ids and not wikidata_ids:
            continue
        for label in labels:
            viaf_ids.update(viafs[n] for n in groups[label] if n in viafs)
            if ids.get(label):
                wikidata_ids.add(ids[label])
        label = next(iter(labels), None) or next((r["label"] for r in refs if r.get("label")), names[0])
        issue = ""
        if len(labels) > 1 or len(viaf_ids) > 1 or len(wikidata_ids) > 1:
            issue = "conflicting identifiers"
        elif any(r.get("status") for r in refs):
            issue = next(r["status"] for r in refs if r.get("status"))
        elif blocked.intersection([label, *names, *groups.get(label, [])]):
            issue = "prior review"
        elif not labels and (label in groups or label in accepted or (label in claims and label not in names)):
            issue = "label collision"
        if issue:
            skipped.update(set(names) - accepted.keys())
        else:
            variants = groups.setdefault(label, [])
            for n in names:
                if n not in variants:
                    variants.append(n)
                    added.add(n)
            if wikidata_ids:
                remember_id(ids, label, next(iter(wikidata_ids)))
            if viaf_ids:
                viafs.update(dict.fromkeys(variants, next(iter(viaf_ids))))
        for r in refs:
            report.append([r["name"], r["catalogue"], r.get("person_id"), r.get("viaf_id"),
                           r.get("wikidata_id"), label, issue or "accepted"])
    data["uncertain"] = [e for e in data["uncertain"]
                         if not (sparql_suggestion(e) and set(e["group_a"]) <= added)]
    return report, skipped


def frequencies(counts):
    totals = Counter()
    for (_, name), count in counts.items():
        totals[name] += count
    return totals


def write_reports(counts, report):
    review = ROOT / "dist/source-ids.csv"
    review.parent.mkdir(exist_ok=True)
    with review.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "catalogue", "person_id", "viaf_id", "wikidata_id", "group", "status"])
        writer.writerows(report)
    with (OUT / "names.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["source", "count", "name"])
        for (source, name), count in sorted(counts.items(), key=lambda x: (x[0][0], -x[1], x[0][1])):
            writer.writerow([source, count, name])


def read_mapping(path):
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if "mapped" not in data:
        data = {"mapped": data}
    for section in ("uncertain", "keep_separate"):
        data.setdefault(section, [])
    ids = {}
    viaf_by_name = {}
    for label, entry in data["mapped"].items():
        if isinstance(entry, dict):
            data["mapped"][label] = entry["names"]
            viaf = entry.get("viaf_id")
            if viaf is not None:
                if not re.fullmatch(r"[1-9][0-9]*", str(viaf)):
                    raise ValueError(f"Invalid VIAF ID for {label}: {viaf}")
                viaf_by_name.update(dict.fromkeys(entry["names"], str(viaf)))
            if entry.get("wikidata_id"):
                remember_id(ids, label, entry["wikidata_id"])
    data["viaf_by_name"] = viaf_by_name
    data.setdefault("unmapped", [])
    data["unmapped"] = unresolved_names(data)
    data["ids"] = ids
    return data


def remember_id(ids, label, qid):
    if not re.fullmatch(r"Q[1-9]\d*", qid):
        raise ValueError(f"Invalid Wikidata ID for {label}: {qid}")
    if label in ids and ids[label] != qid:
        raise ValueError(f"Conflicting Wikidata IDs for {label}")
    ids[label] = qid


def sparql_suggestion(entry):
    return bool(entry["group_b"]) and all(re.match(r"^Q[1-9][0-9]* — ", v) for v in entry["group_b"])


def uncertain_spellings(data):
    names = set()
    for entry in data["uncertain"]:
        names.update(entry["group_a"])
        if not sparql_suggestion(entry):
            names.update(entry["group_b"])
    return names


def unresolved_names(data):
    assigned = {n for entry in data["mapped"].values()
                for n in (entry["names"] if isinstance(entry, dict) else entry)}
    pending = uncertain_spellings(data) - assigned - set(data["unmapped"])
    return sorted([*data["unmapped"], *pending], key=lambda n: (n.casefold(), n))


def separate_reviews(data):
    pending = uncertain_spellings(data)
    return dict(data, unmapped=[n for n in data["unmapped"] if n not in pending])


def review_pairs(data):
    pairs = {}
    for section in ("uncertain", "keep_separate"):
        for entry in data[section]:
            if section == "uncertain" and sparql_suggestion(entry):
                continue
            for left in entry["group_a"]:
                for right in entry["group_b"]:
                    pairs[frozenset((left, right))] = section
    return pairs


def respect_reviews(groups, data):
    owner = {n: label for label, names in groups.items() for n in [label, *names]}
    remove = defaultdict(set)
    for left, right in review_pairs(data):
        label = owner.get(left)
        if label is None or label != owner.get(right):
            continue
        protected = {label, *data["mapped"].get(label, [])}
        additions = {left, right} - protected
        if not additions:
            raise ValueError(f"Conflicting mapping for {left!r} and {right!r}. Resolve the review entry first.")
        remove[label].update(additions)
    for label, names in remove.items():
        groups[label] = [n for n in groups[label] if n not in names]
        if not groups[label]:
            del groups[label]
    return groups


def group(names, mapping, ids=(), known_ids=None):
    exact = {}
    candidates = defaultdict(set)
    for label, variants in mapping.items():
        for name in variants:
            if name in exact and exact[name] != label:
                raise ValueError(f"Multiple mappings for {name}")
            exact[name] = label
        for variant in [label, *variants]:
            candidates[words(variant)].add(label)
    labels = set(mapping)
    for qid in ids:
        label, variants = wikidata(qid)
        if known_ids is not None:
            label = next((k for k, v in known_ids.items() if v == qid), label)
            remember_id(known_ids, label, qid)
        labels.add(label)
        for variant in variants:
            candidates[words(variant)].add(label)
    groups = defaultdict(list)
    for name in sorted(names, key=lambda n: (n.casefold(), n)):
        label = exact.get(name, name if name in labels else None)
        key = words(name)
        if not label and len(key) >= 2 and len(candidates[key]) == 1:
            label = next(iter(candidates[key]))
        if label:
            groups[label].append(name)
    return groups


def consolidate(counts, groups, data):
    mapped = {n for variants in groups.values() for n in variants}
    blocked = review_pairs(data)
    for key, names in name_groups(counts, mapped).items():
        if len(names) < 2 or needs_review(names):
            continue
        if len(set(key) - PARTICLES - GENERATIONS) < 2:
            continue
        if any(pair.issubset(names) for pair in blocked):
            continue
        label = best_query(names)
        if label not in groups and label not in mapped:
            groups[label] = sorted(names, key=lambda n: (n.casefold(), n))


def apply_matches(groups, ids, proposed):
    by_id = {qid: label for label, qid in ids.items()}
    owners = {n: label for label, variants in groups.items() for n in variants}
    candidates = defaultdict(set)
    for choices in proposed.values():
        for qid, names in choices.items():
            for name in names:
                if name in owners:
                    candidates[owners[name]].add(qid)
    for label, choices in proposed.items():
        if len(choices) != 1:
            continue
        qid, names = next(iter(choices.items()))
        target = by_id.get(qid, label)
        if ids.get(target, qid) != qid:
            continue
        previous = {owners[n] for n in names if n in owners}
        if any(ids.get(key, qid) != qid or len(candidates[key]) > 1 for key in previous):
            continue
        if target in groups and target not in ids and target not in previous:
            continue
        for key in previous:
            names.update(groups.pop(key, []))
        names.update(groups.get(target, []))
        groups[target] = sorted(names, key=lambda n: (n.casefold(), n))
        remember_id(ids, target, qid)
        by_id[qid] = target
        owners.update(dict.fromkeys(names, target))


def inventory_and_owners(data):
    spellings = Counter(unresolved_names(data))
    owners = {}
    for label, entry in data["mapped"].items():
        spellings.update(entry["names"])
        for key in ("wikidata_id", "viaf_id"):
            value = entry[key]
            if value:
                if str(value) in owners:
                    raise ValueError(f"Duplicate authority ID {value}")
                owners[str(value)] = label
    if any(count != 1 for count in spellings.values()):
        raise ValueError("Duplicate spelling in mapping")
    return spellings, owners


def write_mapping(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def publish_groups(path, data, groups, names, counts):
    ids = data.pop("ids")
    viaf_by_name = data.pop("viaf_by_name")
    seen_viaf = set()
    data["mapped"] = {}
    for label, variants in sorted(groups.items()):
        matches = {viaf_by_name[n] for n in variants if n in viaf_by_name}
        if len(matches) > 1 or matches & seen_viaf:
            raise ValueError(f"Conflicting VIAF assignment for {label}")
        seen_viaf.update(matches)
        data["mapped"][label] = {
            "viaf_id": next(iter(matches), None),
            "wikidata_id": ids.get(label),
            "names": variants,
        }
    assigned = {name for variants in groups.values() for name in variants}
    if sum(map(len, groups.values())) != len(assigned) or not assigned <= names:
        raise ValueError("Invalid or duplicate spelling in mapping")
    linked = [ids[label] for label in groups if label in ids]
    if len(linked) != len(set(linked)):
        raise ValueError("A Wikidata ID cannot belong to two different identities")
    data["unmapped"] = sorted(names - assigned, key=lambda name: (name.casefold(), name))
    pending = (names - assigned) & uncertain_spellings(data)
    data = separate_reviews(data)
    write_mapping(path, data)
    print(f"{len(counts)} source/name rows, {len(names)} spellings, "
          f"{sum(map(len, groups.values()))} mapped to {len(groups)} identities ({len(linked)} with Wikidata IDs), "
          f"{len(pending)} uncertain, {len(data['unmapped'])} unmapped")


USER_AGENT = "DFTD-AuthorReviewAutomation/1.0 (tbhoang@mit.edu)"


WAIT_FOR_SERVICE = False


class DeferredRequest(RuntimeError):
    def __init__(self, reason, delay):
        self.status = "deferred_maxlag" if reason == "maxlag" else "deferred_retry"
        self.delay = delay
        super().__init__(f"{self.status} ({reason}), retry after {delay:.0f}s")


def retry_delay(header, minimum):
    if header:
        try:
            seconds = int(header) if header.isdigit() else parsedate_to_datetime(header).timestamp() - time.time()
            return max(minimum, seconds)
        except (ValueError, TypeError, OverflowError):
            pass
    return minimum


def request_json(request, timeout):
    with open_cache() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS deferred_requests (
            service TEXT, job TEXT, status TEXT, retry_at REAL, PRIMARY KEY(service,job))""")
        service = request.host
        params = parse_qs(request.data.decode() if request.data else request.full_url.partition("?")[2])
        job = request.full_url if service == "viaf.org" else json.dumps(params, sort_keys=True)
        cooldown = db.execute("SELECT MAX(retry_at) FROM deferred_requests WHERE service=?", (service,)).fetchone()[0]
        if cooldown and cooldown > time.time():
            raise RuntimeError(f"{service} cooling down for {int(cooldown-time.time())+1}s")
        try:
            if service == "viaf.org":
                result = viaf_request(request.full_url, timeout)
            else:
                result = request_with_retries(request, timeout)
        except DeferredRequest as exc:
            with db:
                db.execute("INSERT OR REPLACE INTO deferred_requests VALUES (?,?,?,?)",
                           (service, job, exc.status, time.time() + exc.delay))
            raise
        with db:
            db.execute("DELETE FROM deferred_requests WHERE service=? AND (job=? OR retry_at<=?)",
                       (service, job, time.time()))
        return result


def request_with_retries(request, timeout):
    delay = 5
    attempts = 0
    while True:
        attempts += 1
        retry = ""
        try:
            time.sleep(0.5)
            with urlopen(request, timeout=timeout) as response:
                data = json.load(response)
                retry = response.headers.get("Retry-After", "")
            error = data.get("error")
            if not error:
                return data
            reason = error["code"]
            if reason not in {"maxlag", "ratelimited"}:
                raise RuntimeError(error["info"])
        except HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504}:
                raise
            reason = str(exc.code)
            retry = exc.headers.get("Retry-After", "")
        except (URLError, TimeoutError) as exc:
            reason = str(exc)
        throttled = reason in {"429", "ratelimited"}
        delay = max(delay, 60 if throttled else 5)
        pause = retry_delay(retry, delay)
        if attempts >= (4 if WAIT_FOR_SERVICE else 2) or pause > 30 or throttled:
            raise DeferredRequest(reason, pause)
        print(f"Wikidata ({reason}). Retrying in {pause:.0f}s.", flush=True)
        time.sleep(pause)
        delay = min(900, delay * 2)


def viaf_request(url, timeout):
    for attempt in range(4):
        time.sleep(2)
        try:
            with tempfile.NamedTemporaryFile() as headers:
                raw = subprocess.check_output([
                    "curl", "-sSL", "--max-time", str(timeout), "-D", headers.name,
                    "--user-agent", USER_AGENT,
                    "-w", "\n%{http_code}", "-H", "Accept: application/json", url])
                body, status = raw.rsplit(b"\n", 1)
                final = headers.read().strip().split(b"\r\n\r\n")[-1]
        except (OSError, subprocess.CalledProcessError) as exc:
            raise URLError(str(exc)) from exc
        if status == b"403" or b"<!doctype html" in body[:256].lower():
            raise URLError(f"VIAF HTTP {status.decode()}: access blocked or HTML returned instead of JSON")
        if status == b"200":
            return json.loads(re.sub(rb'"ns\d+:', b'"', body))
        if status not in (b"429", b"500", b"502", b"503", b"504"):
            raise URLError(f"VIAF HTTP {status.decode()}")
        match = re.search(rb"(?im)^retry-after:[ \t]*([^\r\n]+)", final)
        header = match[1].decode().strip() if match else ""
        pause = retry_delay(header, (60 if status == b"429" else 5) * 2**attempt)
        if not WAIT_FOR_SERVICE or attempt == 3 or pause > 300:
            raise DeferredRequest(f"VIAF HTTP {status.decode()}", pause)
        print(f"VIAF HTTP {status.decode()}. Retrying in {pause:.0f}s.", flush=True)
        time.sleep(pause)


def progress(service, done, total, started):
    elapsed = max(time.monotonic() - started, 0.001)
    rate = 60 * done / elapsed
    print(f"{service}: {done}/{total} completed, {rate:.1f}/min, "
          f"estimated {(total-done)/rate:.1f} min left", flush=True)


def wikidata(qid):
    if not re.fullmatch(r"Q[1-9]\d*", qid):
        raise SystemExit(f"Expected a Wikidata ID, got {qid}")
    url = f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=20) as response:
        item = next(iter(json.load(response)["entities"].values()))
    label = item["labels"]["en"]["value"]
    aliases = [a["value"] for lang in item.get("aliases", {}).values() for a in lang]
    return label, [label, *aliases]


def sparql_request(query, timeout=75):
    request = Request("https://query.wikidata.org/sparql",
                      data=urlencode({"format": "json", "query": query}).encode(),
                      headers={"User-Agent": USER_AGENT, "Accept": "application/sparql-results+json"})
    return request_json(request, timeout)


# Playwright, writer, author, poet, composer, novelist, librettist, choreographer.
OCCUPATIONS = {"Q214917", "Q36180", "Q482980", "Q49757", "Q36834", "Q6625963",
               "Q8178443", "Q2490358"}


LANGUAGES = ("en", "fr", "nl", "es", "da", "de", "it", "pt")


# The language of the source is just a lookup hint, not a nationality assignment.
SOURCE_SITES = {"Dutch": "nlwiki", "French": "frwiki", "Saint-Domingue": "frwiki",
                "New Orleans": "frwiki", "Teatro de la Cruz": "eswiki",
                "Teatro del Príncipe": "eswiki"}


def api(**params):
    url = "https://www.wikidata.org/w/api.php?" + urlencode(dict(params, format="json", maxlag=5))
    request = Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )
    return request_json(request, 30)


def values(item, prop):
    for claim in item["claims"].get(prop, []):
        if claim.get("rank") != "deprecated":
            value = claim["mainsnak"].get("datavalue", {}).get("value")
            if isinstance(value, dict):
                yield value


def years(item, prop):
    return [int(v["time"].split("-")[0]) for v in values(item, prop)
            if v.get("precision", 0) >= 9 and v["time"].startswith("+")]


def individual_results(db, queries, limit):
    db.execute("CREATE TABLE IF NOT EXISTS discoveries (query TEXT PRIMARY KEY, result TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS entity_metadata (qid TEXT PRIMARY KEY, result TEXT)")
    cached = {q: json.loads(raw) for q, raw in db.execute("SELECT query,result FROM searches")}
    discovered = {q: json.loads(raw) for q, raw in db.execute("SELECT * FROM discoveries")}
    metadata = {q: json.loads(raw) for q, raw in db.execute("SELECT * FROM entity_metadata")}
    missing = [q for q in dict.fromkeys(queries) if q not in cached]
    missing.sort(key=lambda q: q not in discovered)
    missing = missing[:limit]
    started = time.monotonic()
    completed = 0
    try:
        for start in range(0, len(missing), 10):
            chunk = missing[start:start + 10]
            for query in chunk:
                if query in discovered:
                    continue
                result = api(action="wbsearchentities", language="en", search=query, limit=10)
                ids = None if "search-continue" in result else [item["id"] for item in result["search"]]
                with db:
                    db.execute("INSERT OR REPLACE INTO discoveries VALUES (?,?)", (query, json.dumps(ids)))
                discovered[query] = ids
            ids = sorted({q for name in chunk for q in discovered[name] or []} - metadata.keys())
            for pos in range(0, len(ids), 50):
                batch = ids[pos:pos + 50]
                entities = api(action="wbgetentities", ids="|".join(batch), props="labels|aliases|claims",
                               languages="|".join(LANGUAGES))["entities"]
                if not set(batch) <= entities.keys():
                    raise RuntimeError("Incomplete entity response")
                with db:
                    for qid in batch:
                        item = entities[qid]
                        record = None
                        if "claims" in item and any(v.get("id") == "Q5" for v in values(item, "P31")):
                            labels = item.get("labels", {})
                            variants = [v["value"] for v in labels.values()]
                            variants += [v["value"] for group in item.get("aliases", {}).values() for v in group]
                            relevant = any(v.get("id") in OCCUPATIONS for v in values(item, "P106"))
                            record = [variants, [qid, labels.get("en", {}).get("value"), relevant,
                                                 years(item, "P569"), years(item, "P570")]]
                        metadata[qid] = record
                        db.execute("INSERT OR REPLACE INTO entity_metadata VALUES (?,?)", (qid, json.dumps(record)))
            with db:
                for query in chunk:
                    hits = [metadata[i][1] for i in discovered[query] or [] if metadata[i]
                            and any(words(alias) == words(query) for alias in metadata[i][0])]
                    db.execute("INSERT OR REPLACE INTO searches VALUES (?,?)", (query, json.dumps(hits)))
                    cached[query] = hits
            completed += len(chunk)
            progress("Wikidata search", completed, len(missing), started)
    except (URLError, TimeoutError, RuntimeError, ValueError) as exc:
        print(f"Deferred individual lookups: {exc}", flush=True)
    return cached, completed


def choose(matches, first_year):
    possible = [m for m in matches if not m[3] or min(m[3]) <= first_year]
    if len(possible) != 1:
        return None
    qid, label, relevant, births, deaths = possible[0]
    if label and relevant and (births or deaths) and all(b <= first_year for b in births):
        return qid, label


def lookup_batch(queries):
    literals = " ".join(json.dumps(q, ensure_ascii=False) + "@" + lang
                        for q in queries for lang in LANGUAGES)
    sparql = """
    SELECT DISTINCT ?name ?person ?english ?occupation ?born ?died WHERE {
      VALUES ?name { %s }
      { ?person rdfs:label ?name } UNION { ?person skos:altLabel ?name }
      ?person wdt:P31 wd:Q5 .
      OPTIONAL { ?person rdfs:label ?english . FILTER(LANG(?english) = "en") }
      OPTIONAL { ?person wdt:P106 ?occupation . }
      OPTIONAL { ?person wdt:P569 ?born . }
      OPTIONAL { ?person wdt:P570 ?died . }
    }""" % literals
    rows = sparql_request(sparql, 25)["results"]["bindings"]

    found = {q: {} for q in queries}
    for row in rows:
        name = row["name"]["value"]
        qid = row["person"]["value"].rsplit("/", 1)[1]
        match = found[name].setdefault(qid, [qid, row.get("english", {}).get("value", name), False, [], []])
        occupation = row.get("occupation", {}).get("value", "").rsplit("/", 1)[-1]
        match[2] |= occupation in OCCUPATIONS
        for prop, dest in [("born", 3), ("died", 4)]:
            date = row.get(prop, {}).get("value", "")
            year = re.match(r"^([0-9]{4})-", date)
            if year and int(year[1]) not in match[dest]:
                match[dest].append(int(year[1]))
    return {q: list(items.values()) for q, items in found.items()}


def title_results(db, jobs, counts, limit):
    db.execute("CREATE TABLE IF NOT EXISTS title_matches (site TEXT, title TEXT, result TEXT, PRIMARY KEY(site,title))")
    cached = {(s, t): json.loads(raw) for s, t, raw in db.execute("SELECT * FROM title_matches")}
    sites = defaultdict(Counter)
    for (source, name), count in counts.items():
        sites[words(name)][SOURCE_SITES.get(source, "enwiki")] += count
    selected = {}
    todo = defaultdict(list)
    for key, query in jobs.items():
        site = sites[key].most_common(1)[0][0]
        selected[query] = site
        if (site, query) not in cached and (limit is None or sum(map(len, todo.values())) < limit):
            todo[site].append(query)

    completed = 0
    for site, queries in todo.items():
        for start in range(0, len(queries), 12):
            batch = queries[start:start+12]
            try:
                response = api(action="wbgetentities", sites=site, titles="|".join(batch),
                               props="sitelinks|labels|claims", sitefilter=site,
                               languages="en|fr|nl|de|es|da|it")
            except (URLError, TimeoutError, RuntimeError, ValueError, KeyboardInterrupt) as exc:
                print(f"Stopped after {completed} title lookups: {exc}. Rerun --titles to resume.")
                return {q: cached.get((s, q), []) for q, s in selected.items()}, completed
            found = {title: [] for title in batch}
            for item in response["entities"].values():
                if not any(v.get("id") == "Q5" for v in values(item, "P31")):
                    continue
                title = item.get("sitelinks", {}).get(site, {}).get("title")
                if title not in found:
                    continue
                labels = item.get("labels", {})
                label = labels.get("en", {}).get("value") or title
                if not any(words(v["value"]) == words(title) for v in labels.values()):
                    continue
                relevant = any(v.get("id") in OCCUPATIONS for v in values(item, "P106"))
                found[title].append([item["id"], label, relevant, years(item, "P569"), years(item, "P570")])
            with db:
                db.executemany("INSERT OR REPLACE INTO title_matches VALUES (?,?,?)",
                               [(site, q, json.dumps(matches)) for q, matches in found.items()])
            cached.update({(site, q): matches for q, matches in found.items()})
            completed += len(batch)
            print(f"Checked {completed} new titles ({site})", flush=True)
    return {q: cached.get((s, q), []) for q, s in selected.items()}, completed


def batch_results(db, queries, limit):
    db.execute("CREATE TABLE IF NOT EXISTS exact_labels (query TEXT PRIMARY KEY, result TEXT)")
    known = {q: json.loads(raw) for q, raw in db.execute("SELECT query, result FROM exact_labels")}
    db.execute("CREATE TABLE IF NOT EXISTS multilingual (query TEXT PRIMARY KEY, result TEXT)")
    multilingual = {q: json.loads(raw) for q, raw in db.execute("SELECT * FROM multilingual")}
    known.update(multilingual)
    previous = {q: json.loads(raw) for q, raw in db.execute("SELECT query, result FROM searches")}
    for query, hits in previous.items():
        if hits:
            combined = {item[0]: item for item in known.get(query, [])}
            combined.update({item[0]: item for item in hits})
            known[query] = list(combined.values())
    missing = [q for q in dict.fromkeys(queries) if q not in multilingual and not known.get(q)][:limit]
    started = time.monotonic()
    for start in range(0, len(missing), 30):
        if start:
            time.sleep(1)
        try:
            batch = lookup_batch(missing[start:start + 30])
        except (URLError, TimeoutError, RuntimeError, ValueError, KeyboardInterrupt) as exc:
            print(f"Stopped at {start} new names: {exc}. Saving completed matches. Rerun --batch to resume.")
            return known, start
        with db:
            db.executemany("INSERT OR REPLACE INTO multilingual VALUES (?,?)",
                           [(q, json.dumps(matches)) for q, matches in batch.items()])
        known.update(batch)
        progress("Wikidata batch", start + len(batch), len(missing), started)
    return known, len(missing)


def search(counts, earliest, groups, limit, ids, batch=False, titles=False, excluded=()):
    mapped = {n for label, variants in groups.items() if label in ids for n in variants}
    mapped.update(excluded)
    pending = name_groups(counts, mapped)
    proposed = defaultdict(lambda: defaultdict(set))
    with open_cache() as db:
        db.execute("CREATE TABLE IF NOT EXISTS searches (query TEXT PRIMARY KEY, result TEXT)")
        jobs = {key: best_query(variants) for key, variants in pending.items()}
        if titles:
            cached, requests = title_results(db, jobs, counts, limit)
        elif batch:
            cached, requests = batch_results(db, jobs.values(), limit)
            if limit == 0:
                title_cache, _ = title_results(db, jobs, counts, 0)
                for query, hits in title_cache.items():
                    if hits and not cached.get(query):
                        cached[query] = hits
        else:
            cached, requests = individual_results(db, jobs.values(), limit)
        for key, query in jobs.items():
            names = pending[key]
            if query not in cached:
                continue
            matches = cached[query]
            match = choose(matches, min(earliest[n] for n in names))
            if match:
                qid, label = match
                if qid == "Q1709082" and "Bondt, Reinier de" in names:
                    continue
                proposed[label][qid].update(names)
    apply_matches(groups, ids, proposed)
    print(f"{requests} new Wikidata searches, {len(pending)} eligible spelling groups")


def viaf_json(url):
    return request_json(Request(url), 30)


def viaf_suggestions(label):
    response = viaf_json("https://viaf.org/viaf/AutoSuggest?query=" + quote(label, safe=""))
    if "result" not in response:
        raise ValueError("Unexpected VIAF suggestion response")
    return response["result"] or []


def viaf_record(viaf):
    url = f"https://viaf.org/viaf/{viaf}?httpAccept=application/json"
    record = viaf_json(url).get("VIAFCluster", {})
    if str(record.get("viafID")) != str(viaf):
        raise ValueError(f"Missing or redirected VIAF record: {viaf}")
    return record


def viaf_links(qid):
    url = f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"
    item = request_json(Request(url, headers={"User-Agent": USER_AGENT}), 50)["entities"].get(qid, {})
    return {claim["mainsnak"]["datavalue"]["value"]
            for claim in item.get("claims", {}).get("P214", [])
            if claim["rank"] != "deprecated" and "datavalue" in claim["mainsnak"]}


def wikidata_links(viaf):
    return record_links(viaf_record(viaf))


def record_links(record):
    if record.get("nameType") != "Personal":
        return set()
    sources = (record.get("sources") or {}).get("source", [])
    if isinstance(sources, dict):
        sources = [sources]
    return {s["content"][4:] for s in sources
            if isinstance(s, dict) and s.get("content", "").startswith("WKP|")}


def many(value):
    return value if isinstance(value, list) else [value] if value else []


def authority_names(record):
    for heading in many((record.get("mainHeadings") or {}).get("data")):
        if isinstance(heading.get("text"), str):
            yield heading["text"]
    for alias in many((record.get("x400s") or {}).get("x400")):
        fields = many(alias.get("datafield", {}).get("subfield"))
        yield " ".join(str(f.get("content", "")) for f in fields if f.get("code") in ("a", "b", "q"))


def authority_index(records):
    index = defaultdict(dict)
    for v, record in records.items():
        if record.get("nameType") != "Personal" or str(record.get("viafID")) != v:
            continue
        for alias in authority_names(record):
            key = words(alias)
            if key:
                index[key].setdefault(v, alias)
    return index


def viaf_work_titles(record):
    return {title_signature(t["title"]) for t in many((record.get("titles") or {}).get("work"))
            if isinstance(t, dict) and isinstance(t.get("title"), str)}


def viaf_cache(db, table, queries, fetch, limit):
    db.execute(f"CREATE TABLE IF NOT EXISTS {table} (query TEXT PRIMARY KEY, result TEXT)")
    cached = {q: json.loads(raw) for q, raw in db.execute(f"SELECT query,result FROM {table}")}
    missing = [q for q in dict.fromkeys(queries) if q not in cached][:limit]
    started = time.monotonic()
    done = 0
    for i, query in enumerate(missing, 1):
        try:
            result = fetch(query)
        except ValueError as exc:
            print(f"Skipped {query}: {exc}", flush=True)
            continue
        except (URLError, TimeoutError, RuntimeError, KeyboardInterrupt) as exc:
            print(f"Stopped at {query}: {exc}. Rerun to resume.")
            break
        with db:
            db.execute(f"INSERT OR REPLACE INTO {table} VALUES (?,?)", (query, json.dumps(result)))
        cached[query] = result
        done += 1
        if done == 1 or done % 10 == 0 or i == len(missing):
            progress(table, done, len(missing), started)
    print(f"{table}: {sum(q in cached for q in queries)}/{len(queries)} cached")
    return cached


def reconcile_viaf(data, records, known, earliest, candidates, jobs):
    mapped = data["mapped"]
    blocked = review_pairs(data)
    owners = {e["wikidata_id"]: label for label, e in mapped.items() if e.get("wikidata_id")}
    works = play_titles()
    aliases = authority_index(records)
    reviewed_names = set().union(*blocked)
    assigned = set()
    pending = set(data["unmapped"])
    titles = {v: viaf_work_titles(r) for v, r in records.items()}
    for query, names in jobs.items():
        if query in mapped or not set(names) <= pending:
            continue
        if any(v not in records for v in candidates[query]):
            continue
        ids = set().union(*(aliases[words(n)] for n in names))
        if not ids:
            continue
        if len(ids) > 1:
            credits = {title_signature(t) for n in names for t in works[n].values()}
            supported = {v for v in ids if titles[v] & credits}
            if len(supported) != 1:
                continue
            v = next(iter(supported))
            if not any(len(t) >= 2 and len("".join(t)) >= 10 for t in titles[v] & credits):
                continue
            if any(len(t) >= 2 and longer[:len(t)] == t
                   for other in ids - {v} for longer in titles[other] for t in credits):
                continue
            if not record_links(records[v]) or any(v not in aliases[words(n)] for n in names):
                continue
        else:
            v = next(iter(ids))
        record = records[v]
        links = record_links(record)
        if len(links) > 1:
            continue
        qid = next(iter(links), None)
        if qid and qid not in owners:
            if v in known and mapped[known[v]].get("wikidata_id"):
                continue
            qid = None
        if qid and v in known and known[v] != owners[qid]:
            continue
        label = known.get(v) or owners.get(qid)
        if label and (mapped[label].get("viaf_id") not in (None, v) or
                      (qid and mapped[label].get("wikidata_id") not in (None, qid))):
            continue
        birth = re.match(r"^[12]\d{3}", str(record.get("birthDate", "")))
        for name in names:
            key = words(name)
            if (name in reviewed_names or len(set(key) - PARTICLES - GENERATIONS) < 2 or v not in aliases[key]
                    or name not in earliest or not birth or int(birth[0]) + 12 > earliest[name]):
                continue
            shared = any(len(t) >= 8 and title_signature(t) in titles[v] for t in works[name].values())
            if len(ids) > 1 and not shared:
                continue
            if not shared and not (label and v in known and qid and owners.get(qid) == label
                                   and v in candidates[query] and len(key) >= 3):
                continue
            if not label:
                if v not in candidates[query] or query in mapped:
                    continue
                label = query
                mapped[label] = {"viaf_id": v, "wikidata_id": qid, "names": []}
            entry = mapped[label]
            if any(frozenset((name, n)) in blocked for n in [label, *entry["names"]]):
                continue
            known[v] = label
            entry["viaf_id"] = v
            if qid:
                owners[qid] = label
                entry["wikidata_id"] = qid
            entry["names"].append(name)
            entry["names"].sort(key=lambda n: (n.casefold(), n))
            assigned.add(name)
    data["unmapped"] = [n for n in data["unmapped"] if n not in assigned]
    print(f"Reconciled {len(assigned)} spellings")


def viaf_pipeline(path, search=False, expand=False, reconcile=False, limit=None):
    original = path.read_bytes()
    data = json.loads(original)
    data["unmapped"] = unresolved_names(data)
    mapped = data["mapped"]
    counts, earliest = count_names()
    freq = frequencies(counts)
    known = {e["viaf_id"]: label for label, e in mapped.items() if e.get("viaf_id")}
    jobs = {label: list(e["names"]) for label, e in mapped.items() if not e.get("viaf_id")}
    for name in data["unmapped"]:
        jobs.setdefault(query_name(name), []).append(name)
    jobs = dict(sorted(jobs.items(), key=lambda p: -sum(freq[n] for n in p[1])))
    with open_cache() as db:
        hits = viaf_cache(db, "viaf_searches", jobs, viaf_suggestions, limit if search else 0)
        candidates = defaultdict(dict)
        for query in jobs:
            for hit in hits.get(query, []):
                v = str(hit.get("viafid", ""))
                if hit.get("nametype") == "personal" and re.fullmatch("[1-9][0-9]*", v):
                    candidates[query].setdefault(v, hit.get("term", ""))
        targets = dict.fromkeys([*known, *(v for ids in candidates.values() for v in ids)])
        records = viaf_cache(db, "viaf_records", targets, viaf_record, limit if expand else 0)
    if reconcile:
        reconcile_viaf(data, records, known, earliest, candidates, jobs)
        if path.read_bytes() != original:
            raise SystemExit("Mapping changed during reconciliation")
        write_mapping(path, separate_reviews(data))
    output = ROOT / "dist/viaf-review.csv"
    output.parent.mkdir(exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["query", "spellings", "viaf_record", "suggestion", "wikidata", "status"])
        for query, names in jobs.items():
            for v, term in candidates[query].items() or [("", "")]:
                status = "pending" if query not in hits else "no result" if not v else "cached" if v in records else "suggestion"
                writer.writerow([query, " | ".join(names), f"https://viaf.org/viaf/{v}" if v else "",
                                 term, " | ".join(sorted(record_links(records.get(v, {})))), status])
    print(output)
    if search and expand and not reconcile:
        reconcile_viaf(data, records, known, earliest, candidates, jobs)
        return {name for entry in mapped.values() if entry.get("viaf_id") for name in entry["names"]}


def sync_ids(path):
    original = path.read_bytes()
    data = json.loads(original)
    mapped = data["mapped"]
    used = {entry.get(field) for entry in mapped.values()
            for field in ("wikidata_id", "viaf_id")}
    added = 0
    for label, entry in mapped.items():
        qid, viaf = entry.get("wikidata_id"), entry.get("viaf_id")
        if bool(qid) == bool(viaf):
            continue
        try:
            if qid:
                field = "viaf_id"
                candidates = {v for v in viaf_links(qid) if re.fullmatch(r"[1-9][0-9]*", v)
                              and wikidata_links(v) == {qid}}
            else:
                field = "wikidata_id"
                candidates = {q for q in wikidata_links(viaf) if re.fullmatch(r"Q[1-9][0-9]*", q)
                              and viaf_links(q) == {viaf}}
            if len(candidates) != 1 or candidates & used:
                print(f"Review {label}: no unique, unused reciprocal ID")
                continue
            candidate = candidates.pop()
            entry[field] = candidate
            used.add(candidate)
            added += 1
        except (URLError, TimeoutError, RuntimeError, ValueError, KeyError, KeyboardInterrupt) as exc:
            print(f"Stopped at {label}: {exc}. Rerun --sync-ids to resume.")
            break
    if added:
        if path.read_bytes() != original:
            raise SystemExit("Mapping changed during lookup. Rerun --sync-ids.")
        write_mapping(path, separate_reviews(data))
    print(f"Added {added} reciprocal ID links")


RELATED_JOB = re.compile(
    r"\b(?:playwright|dramatist|librettist|composer|poet|poetess|writer|author|novelist|"
    r"translator|songwriter|hymnwriter|lyricist|screenwriter|dramaturg|actor|actress|"
    r"comedian|theatre|theater|opera|ballet|choreographer|dancer|musician|singer|"
    r"conductor|organist|pianist|violinist|harpsichordist|kapellmeister|music director|"
    r"auteur|dramaturge|écrivain|compositeur|toneelschrijver|dichter|komponist|"
    r"dramatiker|dramaturgo|compositor|compositore|commediografo|forfatter)\b", re.I)


OCCUPATION_CLASSES = ("playwright", "writer / literary occupation", "other related occupation",
                      "other occupation", "occupation missing")


def related_job(candidate):
    return candidate["relevant"] or any(RELATED_JOB.search(job) for job in candidate["occupations"])


def occupation_rank(c):
    jobs = {j.casefold() for j in c["occupations"]}
    if jobs & {"playwright", "dramatist", "toneelschrijver", "dramatiker", "dramaturgo", "commediografo"}:
        return 0
    if jobs & {"writer", "author", "novelist", "poet", "librettist", "écrivain", "auteur", "forfatter"}:
        return 1
    if related_job(c):
        return 2
    return 3 if jobs else 4


def shortlist_candidate(name, q, candidate, earliest, owners):
    if name in earliest and any(int(d[:4]) > earliest[name] for d in candidate["born"]
                                if re.match(r"^\d{4}-", d)):
        return False
    return related_job(candidate) or q in owners or any(v in owners for v in candidate["viaf"])


def sparql_batch(names):
    pairs = "\n".join(f"({json.dumps(n, ensure_ascii=False)} {json.dumps(form, ensure_ascii=False)}@{lang})"
                      for n in names for form in sparql_forms(n) for lang in LANGUAGES)
    query = """
    SELECT DISTINCT ?original ?name ?person ?personLabel ?born ?died
                    ?occupation ?occupationLabel ?viaf WHERE {
      VALUES (?original ?name) { %s }
      { ?person rdfs:label ?name } UNION { ?person skos:altLabel ?name }
      ?person wdt:P31 wd:Q5 .
      OPTIONAL { ?person wdt:P569 ?born }
      OPTIONAL { ?person wdt:P570 ?died }
      OPTIONAL { ?person wdt:P106 ?occupation }
      OPTIONAL { ?person wdt:P214 ?viaf }
      SERVICE wikibase:label {
        bd:serviceParam wikibase:language "en,fr,nl,da,de,es,it,pt" .
      }
    }""" % pairs
    result = sparql_request(query)
    fields = set("original name person personLabel born died occupation occupationLabel viaf".split())
    rows = result["results"]["bindings"]
    if not fields <= set(result["head"]["vars"]) or not isinstance(rows, list):
        raise ValueError("Incomplete SPARQL response")
    found = {n: {} for n in names}
    for row in rows:
        r = {k: v["value"] for k, v in row.items()}
        q = r["person"].rsplit("/", 1)[-1]
        if not re.fullmatch(r"Q[1-9]\d*", q) or not r["name"] or not r["personLabel"]:
            raise ValueError("Incomplete candidate")
        candidate = found[r["original"]].setdefault(q, dict(label=r["personLabel"], relevant=False,
            aliases=[], born=[], died=[], occupations=[], viaf=[]))
        candidate["relevant"] |= r.get("occupation", "").split("/")[-1] in OCCUPATIONS
        alias = r["name"] + "@" + row["name"]["xml:lang"]
        for field, value in (("aliases", alias), ("born", r.get("born")), ("died", r.get("died")),
                             ("occupations", r.get("occupationLabel") or r.get("occupation")), ("viaf", r.get("viaf"))):
            if value and value not in candidate[field]:
                candidate[field].append(value)
    return found


def sparql_cache(names, online, limit):
    failed = set()
    with open_cache() as db:
        db.execute("CREATE TABLE IF NOT EXISTS sparql_p214_v1 (name TEXT PRIMARY KEY, forms TEXT, result TEXT)")
        cached = {n: json.loads(raw) for n, forms, raw in db.execute("SELECT * FROM sparql_p214_v1")
                  if n in names and json.loads(forms) == sparql_forms(n)}
        if not online:
            return cached, failed
        pending = [n for n in names if n not in cached][:limit]
        size = 20
        while pending:
            batch = pending[:size]
            try:
                result = sparql_batch(batch)
            except DeferredRequest as exc:
                if len(batch) > 1 and re.search("timed out|timeout|504", str(exc), re.I):
                    size = len(batch) // 2
                    print(f"{exc}. Reducing batch to {size}", flush=True)
                    time.sleep(exc.delay)
                    continue
                failed.update(batch)
                print(f"Deferred: {exc}")
                break
            except (OSError, RuntimeError, ValueError, KeyError, TypeError, KeyboardInterrupt) as exc:
                failed.update(batch)
                print(f"Stopped: {exc}. Rerun --sparql to resume.")
                break
            with db:
                db.executemany("INSERT OR REPLACE INTO sparql_p214_v1 VALUES (?,?,?)",
                               [(n, json.dumps(sparql_forms(n)), json.dumps(result[n])) for n in batch])
            cached.update(result)
            del pending[:len(batch)]
            print(f"SPARQL: {len(cached)}/{len(names)} cached", flush=True)
    return cached, failed


def sparql_target(data, owners, name, q, candidate, earliest, blocked):
    viafs = candidate["viaf"]
    if len(viafs) > 1 or any(not re.fullmatch("[1-9][0-9]*", v) for v in viafs):
        return "", "conflicting P214"
    labels = {owners[k] for k in [q, *viafs] if k in owners}
    if len(labels) > 1:
        return "", "conflicting owners"
    label = next(iter(labels), candidate["label"])
    entry = data["mapped"].get(label, {})
    if entry and (not labels or entry["wikidata_id"] not in (None, q) or
                  (viafs and entry["viaf_id"] not in (None, *viafs))):
        return label, "identifier or label conflict"
    if name in blocked or label in blocked or blocked.intersection(entry.get("names", [])):
        return label, "prior review"
    if name in earliest and any(int(d[:4]) > earliest[name] for d in candidate["born"]
                                if re.match(r"^\d{4}-", d)):
        return label, "born after performance"
    return label, ""


def sparql_auto_matches(data, owners, cached, earliest, blocked, works):
    with open_cache() as db:
        records = {}
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='viaf_records'").fetchone():
            records = {v: json.loads(raw) for v, raw in db.execute("SELECT query,result FROM viaf_records")}
    verified = {}
    for name in data["unmapped"]:
        key = words(name)
        if name not in earliest or len(set(key) - PARTICLES - GENERATIONS) < 2:
            continue
        plausible = {}
        for q, c in cached.get(name, {}).items():
            if not any(words(a.rsplit("@", 1)[0]) == key for a in c["aliases"]):
                continue
            birth = c["born"]
            year = int(birth[0][:4]) if len(birth) == 1 and re.match(r"^\d{4}-", birth[0]) else None
            if year and year + 12 > earliest[name]:
                continue
            jobs = {job.casefold() for job in c["occupations"]}
            specialist = bool(jobs & {"playwright", "dramatist", "librettist", "composer", "opera composer"})
            if related_job(c) or not jobs:
                plausible[q] = (c, year, specialist)
        if len(plausible) != 1:
            continue
        q, (c, year, specialist) = next(iter(plausible.items()))
        label, issue = sparql_target(data, owners, name, q, c, earliest, blocked)
        if issue or not year or not c["occupations"]:
            continue
        entry = data["mapped"].get(label, {})
        titles = set()
        if entry.get("wikidata_id") == q:
            titles.update(title_signature(t) for n in entry["names"] for t in works[n])
        if c["viaf"]:
            record = records.get(c["viaf"][0])
            if record:
                links = record_links(record)
                if links and links != {q}:
                    continue
                if links == {q}:
                    titles.update(viaf_work_titles(record))
        shared = titles.intersection(title_signature(t) for t in works[name])
        corroborated = any(len(t) >= 2 and len("".join(t)) >= 10 for t in shared)
        if corroborated or (specialist and earliest[name] - year <= 110):
            verified[name] = q
    return verified


def sparql_approvals():
    approvals = OUT / "sparql-approved.csv"
    if not approvals.exists():
        raise SystemExit(f"Create {approvals} with original,qid columns for verified matches")
    verified = {}
    with approvals.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not {"original", "qid"} <= set(reader.fieldnames or []):
            raise SystemExit("Expected original,qid columns")
        for row in reader:
            name, q = row["original"], row["qid"]
            if verified.setdefault(name, q) != q:
                raise SystemExit(f"Competing approvals for {name}")
    return verified


def update_sparql_reviews(data, cached, earliest, applied, auto):
    reviews = []
    for entry in data["uncertain"]:
        if sparql_suggestion(entry) and len(entry["group_a"]) == 1:
            name = entry["group_a"][0]
            if name in applied or (auto and name in cached):
                continue
        reviews.append(entry)
    queued = 0
    if auto:
        _, owners = inventory_and_owners(data)
        for name in data["unmapped"]:
            options = []
            for q, c in sorted(cached.get(name, {}).items(), key=lambda pair: (occupation_rank(pair[1]), pair[0])):
                if not shortlist_candidate(name, q, c, earliest, owners):
                    continue
                options.append(f"{q} — {c['label']}")
            if options:
                reviews.append({"group_a": [name], "group_b": options})
                queued += 1
        print(f"Queued {queued} spellings in uncertain for manual review")
    data["uncertain"] = reviews


def sparql_apply(path, original, data, cached, earliest, blocked, limit, verified, auto=False):
    inventory, owners = inventory_and_owners(data)
    applied = set()
    for name, q in verified.items():
        if name not in data["unmapped"]:
            if q in owners and name in data["mapped"][owners[q]]["names"]:
                continue
            raise SystemExit(f"Unknown or conflicting spelling {name}")
        if limit and len(applied) >= limit:
            break
        candidate = cached.get(name, {}).get(q)
        if not candidate:
            raise SystemExit(f"No cached match for {name} / {q}")
        label, issue = sparql_target(data, owners, name, q, candidate, earliest, blocked)
        if issue:
            raise SystemExit(f"{name}: {issue}")
        entry = data["mapped"].setdefault(label, dict(names=[], wikidata_id=None, viaf_id=None))
        entry["wikidata_id"] = q
        owners[q] = label
        if candidate["viaf"]:
            entry["viaf_id"] = candidate["viaf"][0]
            owners[entry["viaf_id"]] = label
        entry["names"].append(name)
        applied.add(name)
    data["unmapped"] = [n for n in data["unmapped"] if n not in applied]
    before = json.loads(original)
    if (inventory_and_owners(data)[0] != inventory or
            any(before[k] != data[k] for k in ("uncertain", "keep_separate"))):
        raise ValueError("Inventory or decisions changed")
    update_sparql_reviews(data, cached, earliest, applied, auto)
    output = separate_reviews(data)
    if inventory_and_owners(output)[0] != inventory:
        raise ValueError("Review update changed the spelling inventory")
    if output != before:
        if path.read_bytes() != original:
            raise SystemExit("Mapping changed during reconciliation")
        write_mapping(path, output)
    print(f"Applied {len(applied)} spellings")


def sparql_pipeline(mode, limit=None):
    path = OUT / "mapping.json"
    original = path.read_bytes()
    data = json.loads(original)
    data["unmapped"] = unresolved_names(data)
    _, owners = inventory_and_owners(data)
    names = data["unmapped"]
    cached, failed = sparql_cache(names, mode == "sparql", limit)
    counts, earliest = count_names()
    blocked = set().union(*review_pairs(data))
    works = play_titles()
    if mode in {"sparql-reconcile", "sparql-auto"}:
        verified = (sparql_auto_matches(data, owners, cached, earliest, blocked, works)
                    if mode == "sparql-auto" else sparql_approvals())
        sparql_apply(path, original, data, cached, earliest, blocked, limit, verified, auto=mode == "sparql-auto")
        _, owners = inventory_and_owners(data)
    sources = defaultdict(set)
    for source, name in counts:
        sources[name].add(source)
    report = ROOT / "dist/sparql-review.csv"
    report.parent.mkdir(exist_ok=True)
    remaining = data["unmapped"]
    shortlist_path = report.with_name("sparql-shortlist.csv")
    sizes = []
    with report.open("w", encoding="utf-8-sig", newline="") as f, shortlist_path.open(
            "w", encoding="utf-8-sig", newline="") as short:
        writer = csv.writer(f)
        filtered = csv.writer(short)
        header = "original qid label wikidata_url viaf_url_from_P214 aliases born died occupations first_year sources solo_titles existing_group shared_titles evidence status".split()
        writer.writerow(header)
        filtered.writerow(header)
        for name in remaining[:limit if mode == "sparql-review" else None]:
            hits = cached.get(name, {})
            rows = []
            shortlist = {q for q, c in hits.items() if shortlist_candidate(name, q, c, earliest, owners)}
            for q, c in hits.items():
                label, issue = sparql_target(data, owners, name, q, c, earliest, blocked)
                entry = data["mapped"].get(label, {})
                shared = {works[name][t] for n in entry.get("names", []) for t in works[name].keys() & works[n].keys()}
                relevant = related_job(c)
                local = {SOURCE_SITES.get(s, "")[:2] for s in sources[name]}
                lang = any(alias.split("@")[-1] in local for alias in c["aliases"])
                evidence = [text for ok, text in [(shared, "shared solo title"), (relevant, OCCUPATION_CLASSES[occupation_rank(c)]),
                            (lang, "source language"), (entry and not issue, "existing ID")] if ok]
                if q in shortlist:
                    status = issue or ("ambiguous" if len(shortlist) > 1 else "needs verification")
                else:
                    status = issue or ("other occupation" if c["occupations"] else "occupation missing")
                rows.append(((bool(issue), not shared, occupation_rank(c), not lang, q), [
                    q, c["label"], "https://www.wikidata.org/wiki/" + q,
                    " | ".join("https://viaf.org/viaf/" + v for v in c["viaf"]),
                    *(" | ".join(sorted(c[k])) for k in ("aliases", "born", "died", "occupations")),
                    label if entry else "", " | ".join(sorted(shared)), " | ".join(evidence), status]))
            if not rows:
                status = "no match" if name in cached else "deferred" if name in failed else "pending"
                rows.append(((), [""] * 11 + [status]))
            sizes.append(len(shortlist))
            for _, row in sorted(rows):
                fields = [name, *row[:8], earliest.get(name), " | ".join(sorted(sources[name])),
                                 " | ".join(sorted(works[name].values())[:10]), *row[8:]]
                writer.writerow(fields)
                if row[0] in shortlist:
                    filtered.writerow(fields)
    print(f"Shortlist: {sum(sizes)} candidates, {sizes.count(1)} single-candidate spellings, "
          f"{sum(n > 1 for n in sizes)} ambiguous")
    print(f"{len(cached)} searched (including cache), {sum(bool(h) for h in cached.values())} matched candidates, "
          f"{sum(len(h)>1 for h in cached.values())} ambiguous before filtering, {len(failed)} deferred, "
          f"{len(names)-len(cached)-len(failed)} pending, {len(remaining)} unresolved")
    print(report)
    if failed:
        raise SystemExit(1)


def authority_batch(keys, reverse):
    if not all(re.fullmatch(r"[1-9][0-9]*" if reverse else r"Q[1-9][0-9]*", k) for k in keys):
        raise ValueError("Invalid authority key")
    if reverse:
        values = "VALUES ?key { " + " ".join(map(json.dumps, keys)) + " }"
        join = "?person wdt:P214 ?key ."
    else:
        values = "VALUES (?key ?person) { " + " ".join(f"(wd:{k} wd:{k})" for k in keys) + " }"
        join = ""
    query = """
    SELECT DISTINCT ?key ?person ?human ?label ?job ?title ?born ?viaf WHERE {
      %s
      OPTIONAL {
        %s
        ?person wdt:P31 wd:Q5 .
        BIND(true AS ?human)
        OPTIONAL { ?person rdfs:label ?label FILTER(lang(?label)="en") }
        OPTIONAL { ?person wdt:P569 ?born }
        OPTIONAL { ?person wdt:P214 ?viaf }
        OPTIONAL { ?person wdt:P106 ?job .
                   OPTIONAL { ?job rdfs:label ?title FILTER(lang(?title)="en") } }
      }
    }""" % (values, join)
    response = sparql_request(query, 70)
    if not set("key person human label job title born viaf".split()) <= set(response["head"]["vars"]):
        raise ValueError("Incomplete authority query")
    results = {}
    for binding in response["results"]["bindings"]:
        row = {k: v["value"] for k, v in binding.items()}
        key = row["key"].split("/")[-1]
        people = results.setdefault(key, {})
        if "human" not in row:
            continue
        q = row["person"].split("/")[-1]
        if not re.fullmatch("Q[1-9][0-9]*", q) or (not reverse and key != q):
            raise ValueError("Unexpected Wikidata item")
        c = people.setdefault(q, dict(label=row.get("label", q), occupations=[], relevant=False,
                                      born=[], viaf=[]))
        job = row.get("job", "").split("/")[-1]
        c["relevant"] |= job in OCCUPATIONS
        for field, value in (("occupations", row.get("title", job)), ("born", row.get("born")),
                             ("viaf", row.get("viaf"))):
            if value and value not in c[field]:
                c[field].append(value)
    if set(results) != set(keys):
        raise ValueError("Incomplete authority batch")
    return results


def authority_name_matches(label, variants, candidate):
    def tokens(value):
        return set(words(value)) - PARTICLES - {"sir", "jr", "junior"}
    target = tokens(candidate)
    for original in [label, *variants]:
        source = tokens(original)
        if source and source == target:
            return True
        if len(source & target) >= 2 and (source <= target or target <= source):
            return True
    return False


def reverse_authorities(path, limit):
    raw = path.read_bytes()
    data = json.loads(raw)
    inventory, owners = inventory_and_owners(data)
    mapped = data["mapped"]
    _, earliest = count_names()
    keys = [e["wikidata_id"] or e["viaf_id"] for e in mapped.values()]
    stopped = False
    aliases = defaultdict(set)
    try:
        with open_cache() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='sparql_p214_v1'").fetchone():
                for result, in db.execute("SELECT result FROM sparql_p214_v1"):
                    for q, hit in json.loads(result).items():
                        aliases[q].update(a.rsplit("@", 1)[0] for a in hit["aliases"])
            db.execute("CREATE TABLE IF NOT EXISTS authority_jobs_v1 (key TEXT PRIMARY KEY, result TEXT, checked REAL)")
            found = {key: json.loads(s) for key, s in db.execute(
                "SELECT key,result FROM authority_jobs_v1 WHERE checked > ?", (time.time()-7*86400,))}
            for e in mapped.values():
                q, v = e["wikidata_id"], e["viaf_id"]
                if q and q in found.get(v, {}) and q not in found:
                    found[q] = {q: found[v][q]}
            missing = sorted({k for k in keys if k and k not in found})[:limit]
            for reverse in (True, False):
                jobs = [k for k in missing if k.isdigit() == reverse]
                for i in range(0, len(jobs), 50):
                    batch = authority_batch(jobs[i:i+50], reverse)
                    with db:
                        db.executemany("INSERT OR REPLACE INTO authority_jobs_v1 VALUES (?,?,?)",
                                       [(k, json.dumps(hits), time.time()) for k, hits in batch.items()])
                    found.update(batch)
                    print(f"{'VIAF' if reverse else 'QID'}: {min(i+50,len(jobs))}/{len(jobs)}", flush=True)
    except (OSError, RuntimeError, KeyError, ValueError, TypeError, KeyboardInterrupt) as exc:
        print(f"Stopped: {exc}. Rerun --sparql-reverse to resume.")
        stopped = True
    counts = Counter()
    report = ROOT / "dist/author-occupations.csv"
    report.parent.mkdir(exist_ok=True)
    with report.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["author", "viaf_id", "wikidata_id", "candidate", "label", "occupations",
                         "occupation evidence", "birth dates", "first performance", "status"])
        for (name, e), key in zip(mapped.items(), keys):
            people = found.get(key, {})
            first = min((earliest[n] for n in e["names"] if n in earliest), default=None)
            if not key:
                status = "no identifier"
            elif key not in found:
                status = "pending"
            elif not people:
                status = "no linked human" if not e["wikidata_id"] else "no human record"
            elif e["wikidata_id"]:
                status = "existing QID"
            elif len(people) != 1:
                status = "multiple candidates"
            else:
                q, c = next(iter(people.items()))
                if q in owners or set(c["viaf"]) != {key}:
                    status = "review identifier conflict"
                elif first and any(int(d[:4]) + 12 > first for d in c["born"] if d[:4].isdigit()):
                    status = "review dates"
                elif not any(authority_name_matches(name, e["names"], candidate)
                             for candidate in [c["label"], *aliases[q]]):
                    status = "review name"
                elif occupation_rank(c) == 3:
                    status = "review occupation"
                else:
                    e["wikidata_id"] = q
                    owners[q] = name
                    status = "added QID"
            counts[status] += 1
            for q, c in sorted(people.items(), key=lambda x: occupation_rank(x[1])) or [("", None)]:
                writer.writerow([name, e["viaf_id"], e["wikidata_id"], q, c["label"] if c else "",
                                 " | ".join(sorted(c["occupations"])) if c else "",
                                 OCCUPATION_CLASSES[occupation_rank(c)] if c else "",
                                 " | ".join(c["born"]) if c else "", first, status])
    if counts["added QID"]:
        if inventory != inventory_and_owners(data)[0] or raw != path.read_bytes():
            raise SystemExit("Inventory or mapping changed during lookup")
        write_mapping(path, data)
    print(dict(counts), report)
    if stopped:
        raise SystemExit(1)


def sparql_crossrefs(qids):
    if not all(re.fullmatch(r"Q[1-9][0-9]*", q) for q in qids):
        raise ValueError("Invalid Wikidata ID")
    query = """
    SELECT DISTINCT ?person ?viaf ?owner WHERE {
      VALUES ?person { %s }
      OPTIONAL {
        ?person wdt:P214 ?viaf .
        ?owner wdt:P214 ?viaf .
      }
    }""" % " ".join("wd:" + q for q in qids)
    result = sparql_request(query)
    if not {"person", "viaf", "owner"} <= set(result["head"]["vars"]):
        raise ValueError("Missing SPARQL columns")
    found = {}
    for row in result["results"]["bindings"]:
        q = row["person"]["value"].split("/")[-1]
        values = found.setdefault(q, {})
        if "viaf" in row:
            v = row["viaf"]["value"]
            values.setdefault(v, []).append(row["owner"]["value"].split("/")[-1])
    if set(found) != set(qids):
        raise ValueError("Incomplete P214 batch")
    return found


def sparql_sync(path, limit):
    original = path.read_bytes()
    data = json.loads(original)
    inventory, owners = inventory_and_owners(data)
    jobs = {e["wikidata_id"]: label for label, e in data["mapped"].items()
            if e["wikidata_id"] and e["viaf_id"] is None}
    stopped = False
    with open_cache() as db:
        db.execute("CREATE TABLE IF NOT EXISTS p214_sync_v1 (qid TEXT PRIMARY KEY, result TEXT, checked REAL)")
        found = {q: json.loads(raw) for q, raw in db.execute(
            "SELECT qid,result FROM p214_sync_v1 WHERE checked > ?", (time.time()-86400,)) if q in jobs}
        missing = [q for q in jobs if q not in found][:limit]
        for i in range(0, len(missing), 50):
            try:
                batch = sparql_crossrefs(missing[i:i+50])
            except (OSError, RuntimeError, ValueError, TypeError, KeyError, KeyboardInterrupt) as exc:
                print(f"Stopped: {exc}. Rerun --sparql-sync to resume.")
                stopped = True
                break
            with db:
                db.executemany("INSERT OR REPLACE INTO p214_sync_v1 VALUES (?,?,?)",
                               [(q, json.dumps(values), time.time()) for q, values in batch.items()])
            found.update(batch)
            print(f"P214: {len(found)}/{len(jobs)} checked", flush=True)
    counts = Counter()
    report = ROOT / "dist/sparql-sync-review.csv"
    report.parent.mkdir(exist_ok=True)
    claims = Counter(v for values in found.values() for v in values)
    with report.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["author", "wikidata_id", "P214", "claiming QIDs", "existing group", "status"])
        for q, label in jobs.items():
            values = found.get(q, {})
            v = next(iter(values), "")
            if q not in found:
                status = "pending"
            elif not values:
                status = "no P214"
            elif len(values) != 1 or not re.fullmatch("[1-9][0-9]*", v):
                status = "multiple or invalid P214"
            elif set(values[v]) != {q} or claims[v] > 1 or v in owners:
                status = "conflict"
            else:
                data["mapped"][label]["viaf_id"] = v
                status = "added"
            counts[status] += 1
            writer.writerow([label, q, " | ".join(values),
                             " | ".join(sorted({x for ids in values.values() for x in ids})),
                             " | ".join(owners[x] for x in values if x in owners), status])
    if counts["added"]:
        if inventory_and_owners(data)[0] != inventory or path.read_bytes() != original:
            raise SystemExit("Mapping changed during sync. Rerun --sparql-sync.")
        write_mapping(path, data)
    print(dict(counts), report)
    if stopped:
        raise SystemExit(1)


def wiki_pages(lang, query):
    params = dict(action="query", format="json", formatversion=2, generator="search",
                  gsrsearch=query, gsrlimit=5, gsrnamespace=0, prop="pageprops|extracts|info",
                  ppprop="wikibase_item|disambiguation", exintro=1, explaintext=1,
                  exchars=1200, exlimit=5, inprop="url", maxlag=5)
    url = f"https://{lang}.wikipedia.org/w/api.php?" + urlencode(params)
    data = request_json(Request(url, headers={"User-Agent": USER_AGENT}), 25)
    if "query" not in data and not data.get("batchcomplete"):
        raise ValueError("Incomplete Wikipedia response")
    pages = data.get("query", {}).get("pages", [])
    return sorted(pages, key=lambda p: p.get("index", 99))


def cache_wiki_titles(db, names, sources):
    db.execute("""CREATE TABLE IF NOT EXISTS wiki_titles
                  (lang TEXT, query TEXT, result TEXT, PRIMARY KEY(lang,query))""")
    cached = set(db.execute("SELECT lang,query FROM wiki_titles"))
    jobs = defaultdict(dict)
    for name in names:
        lang = sources[name].most_common(1)[0][0]
        query = query_name(name)
        if (lang, query) not in cached:
            jobs[lang][query] = None
    for lang, pending in jobs.items():
        queries = list(pending)
        for i in range(0, len(queries), 20):
            chunk = queries[i:i+20]
            params = dict(action="query", format="json", formatversion=2, redirects=1,
                          titles="|".join(chunk), prop="pageprops|extracts|info",
                          ppprop="wikibase_item|disambiguation", exintro=1, explaintext=1,
                          exchars=1200, exlimit=20, inprop="url", maxlag=5)
            url = f"https://{lang}.wikipedia.org/w/api.php?" + urlencode(params)
            try:
                time.sleep(6)
                result = request_json(Request(url, headers={"User-Agent": USER_AGENT}), 30)["query"]
            except (URLError, TimeoutError, RuntimeError, ValueError, KeyError) as exc:
                print(f"Deferred Wikipedia titles: {exc}. Rerun --web-titles to resume.")
                return
            aliases = {r["from"]: r["to"] for field in ("normalized", "redirects")
                       for r in result.get(field, [])}
            pages = {page["title"]: page for page in result["pages"]}
            with db:
                for query in chunk:
                    title = query
                    for _ in range(5):
                        title = aliases.get(title, title)
                    if title not in pages:
                        continue
                    page = pages[title]
                    hits = [page] if page.get("pageprops", {}).get("wikibase_item") else []
                    db.execute("INSERT OR REPLACE INTO wiki_titles VALUES (?,?,?)",
                               (lang, query, json.dumps(hits)))
            print(f"{lang} titles: {i + len(chunk)}/{len(queries)}", flush=True)


def web_search(data, limit=None, titles=False):
    counts, earliest = count_names()
    works = play_titles()
    sources = defaultdict(Counter)
    for (source, name), count in counts.items():
        lang = "da" if source == "Danish" else SOURCE_SITES.get(source, "enwiki")[:-4]
        sources[name][lang] += count
    names = sorted(data["unmapped"], key=lambda n: (-sum(sources[n].values()), n))[:limit]
    with open_cache(timeout=30) as db:
        if titles:
            return cache_wiki_titles(db, names, sources)
        db.execute("""CREATE TABLE IF NOT EXISTS wiki_pages
                      (lang TEXT, query TEXT, result TEXT, PRIMARY KEY(lang,query))""")
        held = set()
        pending = {}
        next_request = 0
        for i, name in enumerate(names, 1):
            lang = sources[name].most_common(1)[0][0]
            query = query_name(name)
            row = db.execute("SELECT result FROM wiki_pages WHERE lang=? AND query=?", (lang, query)).fetchone()
            if row:
                pending[name] = json.loads(row[0])
            elif lang not in held:
                try:
                    time.sleep(max(0, next_request - time.monotonic()))
                    next_request = time.monotonic() + 6.5
                    pages = wiki_pages(lang, query)
                except (URLError, TimeoutError, RuntimeError, ValueError) as exc:
                    print(f"Deferred {lang} Wikipedia: {exc}", flush=True)
                    held.add(lang)
                    if isinstance(exc, DeferredRequest):
                        next_request = max(next_request, time.monotonic() + exc.delay)
                        if exc.delay > 300:
                            held.update(lang for counter in sources.values() for lang in counter)
                    continue
                with db:
                    db.execute("INSERT OR REPLACE INTO wiki_pages VALUES (?,?,?)", (lang, query, json.dumps(pages)))
                pending[name] = pages
            if i % 10 == 0:
                print(f"Wikipedia: {len(pending)}/{len(names)} searched", flush=True)
    web_report(data, names, pending, sources, earliest, works)


def web_report(data, names, pages, sources, earliest, works):
    people = {}
    previous = defaultdict(set)
    with open_cache(readonly=True) as db:
        tables = cache_tables(db)
        for table in ("exact_labels", "searches", "multilingual"):
            if table in tables:
                for query, raw in db.execute(f"SELECT query,result FROM {table}"):
                    for person in json.loads(raw):
                        people[person[0]] = person
                        previous[query].add(person[0])
        if "viaf_records" in tables:
            for raw, in db.execute("SELECT result FROM viaf_records"):
                record = json.loads(raw)
                links = record_links(record)
                if links:
                    for alias in authority_names(record):
                        previous[words(alias)].update(links)
    roles = re.compile(r"\b(?:playwright|dramatist|librettist|poet|composer|author|writer|actor|actress|choreographer|"
                       r"dramaturge|compositeur|auteur|poète|librettiste|acteur|schrijver|dichter|toneelschrijver|"
                       r"componist|acteur|forfatter|komponist|dramatiker|digter|dramaturgo|compositor|poeta|escritor)\b", re.I)
    protected = set().union(*review_pairs(data))
    owners = {qid: label for label, qid in data.get("ids", {}).items()}
    output = ROOT / "dist/author-web-review.csv"
    output.parent.mkdir(exist_ok=True)
    totals = Counter()
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["spelling","credits","first_year","status","article","wikidata","source",
                         "name_match","occupation","birth_year","shared_titles","existing_group","prior_evidence","other_results"])
        for n in names:
            key = words(n)
            ranked = []
            for page in pages.get(n, []):
                props = page.get("pageprops", {})
                qid = props.get("wikibase_item")
                if not qid or "disambiguation" in props:
                    continue
                text = page.get("extract", "")
                label = re.sub(r"\s*\([^()]*\)$", "", page["title"])
                _, wd_label, relevant, births, _ = people.get(qid, [qid, "", False, [], []])
                exact = key in (words(label), words(wd_label or ""))
                if not exact and not relevant:
                    continue
                role = roles.search(text[:450])
                birth = min(births) if births else None
                intro = re.search(r"\(([^)]{0,120})\)", text[:280])
                if not birth and intro:
                    dates = re.findall(r"\b[12]\d{3}\b", intro[1])
                    if len(dates) == 2 and 0 < int(dates[1])-int(dates[0]) < 115:
                        birth = int(dates[0])
                signature = " " + " ".join(title_signature(text)) + " "
                shared = [t for t in works[n].values() if len(t) >= 8 and
                          " " + " ".join(title_signature(t)) + " " in signature]
                mismatch = birth is not None and birth + 12 > earliest[n]
                occupation = role[0] if role else "Wikidata occupation" if relevant else ""
                if not exact and not shared:
                    continue
                strong = (exact and not mismatch and bool(occupation) and
                          (bool(shared) or (birth is not None and relevant)) and
                          len(set(key) - PARTICLES - GENERATIONS) >= 2)
                score = (not mismatch, strong, exact, bool(shared), bool(occupation), bool(birth))
                ranked.append((score, [page["title"], "https://www.wikidata.org/wiki/"+qid,
                                page["fullurl"], exact, occupation, birth, " | ".join(shared)]))
            ranked.sort(key=lambda row: row[0], reverse=True)
            if n not in pages:
                status = "deferred"
            elif not pages[n]:
                status = "no results"
            elif not ranked:
                status = "no supported match"
            elif n in protected:
                status = "prior review"
            elif not ranked[0][0][0]:
                status = "date conflict"
            elif sum(score[0] for score, _ in ranked) > 1:
                status = "ambiguous"
            elif ranked[0][0][1]:
                status = "corroborated candidate"
            else:
                status = "review"
            totals[status] += 1
            qid = ranked[0][1][1].rsplit("/", 1)[-1] if ranked else None
            evidence = []
            if qid in previous[n] or qid in previous[query_name(n)]:
                evidence.append("Wikidata search")
            if qid in previous[key]:
                evidence.append("VIAF alias")
            writer.writerow([n, sum(sources[n].values()), earliest[n], status,
                             *(ranked[0][1] if ranked else [""]*7), owners.get(qid, ""), " | ".join(evidence),
                             " | ".join(p["fullurl"] for p in pages.get(n, [])
                                        if not ranked or p["fullurl"] != ranked[0][1][2])])
    print(output, dict(totals))


def search_all(data, freq, limit=None):
    names = sorted(data["unmapped"], key=lambda n: (-freq[n], n))
    forms = {name: list(dict.fromkeys([query_name(name), name])) for name in names}
    queries = list(dict.fromkeys([query_name(n) for n in names] + names))

    def collect(service):
        with open_cache(timeout=30) as db:
            if service == "viaf":
                viaf_cache(db, "viaf_searches", queries, viaf_suggestions, limit)
            else:
                db.execute("CREATE TABLE IF NOT EXISTS searches (query TEXT PRIMARY KEY, result TEXT)")
                batch_results(db, queries, limit)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(collect, ["wikidata", "viaf"]))

    wd, viaf = defaultdict(dict), defaultdict(dict)
    if CACHE.exists():
        with open_cache(readonly=True) as db:
            tables = cache_tables(db)
            for table in ("multilingual", "exact_labels", "searches", "viaf_searches"):
                if table not in tables:
                    continue
                for query, raw in db.execute(f"SELECT query,result FROM {table}"):
                    if table == "viaf_searches":
                        results = viaf[query]
                        for hit in json.loads(raw):
                            if hit.get("nametype") == "personal" and hit.get("viafid"):
                                results.setdefault(str(hit["viafid"]), hit.get("term", ""))
                    else:
                        results = wd[query]
                        for qid, label, _, births, deaths in json.loads(raw):
                            dates = f"{min(births) if births else ''}–{max(deaths) if deaths else ''}"
                            results[qid] = f"{label or query} ({dates})"

    def summarize(source, variants, url):
        hits = {key: value for q in variants for key, value in source.get(q, {}).items()}
        checked = [q for q in variants if q in source]
        status = "candidates" if hits else "no candidates" if checked else "pending"
        return status, " | ".join(checked), " | ".join(f"{url}{k} {v}" for k, v in hits.items())

    output = ROOT / "dist/author-search-results.csv"
    output.parent.mkdir(exist_ok=True)
    totals = Counter()
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["spelling", "credits", "wikidata_status", "wikidata_queries", "wikidata_candidates",
                         "viaf_status", "viaf_queries", "viaf_candidates"])
        for name, variants in forms.items():
            w = summarize(wd, variants, "https://www.wikidata.org/wiki/")
            v = summarize(viaf, variants, "https://viaf.org/viaf/")
            totals["searched"] += bool(w[1] or v[1])
            totals["candidates"] += bool(w[2] or v[2])
            writer.writerow([name, freq[name], *w, *v])
    print(f"{totals['searched']}/{len(names)} names searched, {totals['candidates']} with candidates. {output}")


WIKIDATA_MODES = {"search", "batch", "titles", "cached", "auto"}
NETWORK_MODES = {"search", "batch", "titles", "auto", "web-search", "web-titles", "search-all",
                 "viaf-search", "viaf-expand", "sparql", "sparql-sync", "sparql-reverse"}
LIMIT_MODES = NETWORK_MODES | {"sparql-review", "sparql-reconcile", "sparql-auto"}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", help="Optional known Wikidata item IDs")
    parser.add_argument("--consolidate", action="store_true", help="Group exact multiword spelling variants locally")
    parser.add_argument("--collect-only", action="store_true", help="With --auto, update caches and reports only")
    parser.add_argument("--limit", type=int, help="Maximum new lookups per stage or spellings to review")
    parser.add_argument("--wait", action="store_true", help="Allow up to four attempts before deferring unavailable services")
    modes = parser.add_mutually_exclusive_group()
    commands = {
        "sparql-reverse": "Fill QIDs from VIAF and report Wikidata occupations for mapped authors",
        "sparql-sync": "Fill missing VIAF IDs from mapped Wikidata QIDs using P214",
        "sparql": "Cache unmapped author candidates from Wikidata and report",
        "sparql-auto": "Apply strong cached matches and queue unresolved candidates in uncertain",
        "sparql-review": "Write dist/sparql-review.csv offline",
        "sparql-reconcile": "Apply cached original,qid pairs from src/data/author-names/sparql-approved.csv offline",
        "web-titles": "Cache direct Wikipedia title lookups in batches of 20",
        "web-search": "Screen unmapped credits against Wikipedia without changing mapping.json",
        "search-all": "Search all unmapped spellings for review without modifying mappings",
        "auto": "Run independent Wikidata batches and VIAF searches, then reconcile offline",
        "viaf-search": "Look up missing VIAF IDs by name and write dist/viaf-review.csv",
        "viaf-expand": "Cache full authority records and aliases",
        "reconcile": "Apply validated VIAF identities offline",
        "sync-ids": "Fill missing VIAF or Wikidata IDs using reciprocal links",
        "titles": "Check direct Wikipedia title links in Wikidata",
        "cached": "Apply existing search results without new lookups",
        "batch": "Look up multilingual labels and aliases in batches",
        "search": "Search Wikidata for unmatched names",
    }
    for command, help_text in commands.items():
        flags = ["--" + command]
        if command == "viaf-search":
            flags.append("--viaf")
        modes.add_argument(*flags, dest="mode", action="store_const", const=command, help=help_text)

    args = parser.parse_args(argv)
    if args.collect_only and args.mode != "auto":
        parser.error("--collect-only requires --auto")
    if args.wait and args.mode not in NETWORK_MODES:
        parser.error("--wait requires a network search or expansion mode")
    if args.limit is not None and (args.mode not in LIMIT_MODES or args.limit < 1):
        parser.error("--limit requires a lookup or SPARQL review mode and a positive integer")
    if args.ids and args.mode not in {None, "search", "batch", "titles"}:
        parser.error("Run manual Wikidata ID lookups separately from this mode")
    if args.consolidate and args.mode not in {None, "search", "batch", "titles", "cached"}:
        parser.error("Run --consolidate separately from this mode")
    return args


def main(argv=None):
    global WAIT_FOR_SERVICE
    args = parse_args(argv)
    WAIT_FOR_SERVICE = args.wait
    path = OUT / "mapping.json"
    mode = args.mode
    if mode is None or mode in WIKIDATA_MODES:
        return compile_mapping(path, args)
    if mode == "sparql-sync":
        return sparql_sync(path, args.limit)
    if mode == "sparql-reverse":
        return reverse_authorities(path, args.limit)
    if mode.startswith("sparql"):
        return sparql_pipeline(mode, args.limit)
    if mode in {"viaf-search", "viaf-expand", "reconcile"}:
        return viaf_pipeline(path, search=mode == "viaf-search", expand=mode == "viaf-expand",
                                  reconcile=mode == "reconcile", limit=args.limit)
    if mode == "sync-ids":
        return sync_ids(path)
    if mode in {"web-search", "web-titles"}:
        return web_search(read_mapping(path), args.limit, mode == "web-titles")
    if mode == "search-all":
        counts, _ = count_names()
        return search_all(read_mapping(path), frequencies(counts), args.limit)
    raise ValueError(f"Unknown mode: {mode}")


if __name__ == "__main__":
    main()
