# -*- coding: utf-8 -*-
"""Merge all extraction parts into one normalized, de-duplicated relationship graph.

Usage: python relationships/merge_parts.py
Outputs:
  relationships/water_margin_relationships.json   (main deliverable)
  relationships/merge_report.json                 (audit / conflicts / auto-completions)
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
REL_DIR = BASE / "relationships"
ARTICLE = BASE / "article"
PARTS_DIR = REL_DIR / "parts"
PART_LIST = json.loads((REL_DIR / "parts.json").read_text(encoding="utf-8"))
ROSTER = json.loads((REL_DIR / "roster_108.json").read_text(encoding="utf-8"))
EXTRA = json.loads((REL_DIR / "aliases_extra.json").read_text(encoding="utf-8"))
GROUP_DEFS = json.loads((REL_DIR / "group_aliases.json").read_text(encoding="utf-8"))

ALLOWED_TYPES = [
    "亲属", "婚姻", "结义", "师徒", "主从", "朋友", "恩义", "敌对",
    "杀害", "招降", "君臣", "同僚", "军事", "冲突", "其他",
]
TYPE_ORDER = {t: i for i, t in enumerate(ALLOWED_TYPES)}


class UnionFind:
    def __init__(self):
        self.parent = {}

    def add(self, x):
        if x not in self.parent:
            self.parent[x] = x

    def find(self, x):
        self.add(x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def s_norm(x):
    return re.sub(r"\s+", "", str(x or ""))


def strip_paren(s):
    return re.sub(r"[（(][^）)]*[）)]", "", s or "").strip()


# ---------------------------------------------------------------------------
# Load parts
# ---------------------------------------------------------------------------
parts = []
for meta in PART_LIST:
    p = PARTS_DIR / f"part_{meta['part'].replace('-', '_')}.json"
    if not p.exists():
        raise SystemExit(f"missing part file: {p}")
    parts.append(json.loads(p.read_text(encoding="utf-8")))
print(f"loaded {len(parts)} parts")

# ---------------------------------------------------------------------------
# Person alias union-find
# ---------------------------------------------------------------------------
uf = UnionFind()
person_entries = defaultdict(list)   # raw id -> [person dict]
id_freq = Counter()
alias_freq = Counter()
ref_freq = Counter()
index_freq = Counter()

for part in parts:
    for p in part.get("persons", []):
        pid = p["id"]
        uf.add(pid)
        person_entries[pid].append(p)
        id_freq[pid] += 1
        for a in p.get("aliases", []) or []:
            if isinstance(a, str) and a.strip():
                uf.add(a)
                uf.union(pid, a)
                alias_freq[a] += 1
    for r in part.get("relationships", []):
        ref_freq[r.get("source")] += 1
        ref_freq[r.get("target")] += 1
    for c in part.get("chapter_character_index", []):
        for n in c.get("characters", []):
            index_freq[n] += 1

person_nodes = set(uf.parent.keys())

# forced alias -> canonical
force_person = {}
force_priority = {}
force_conflicts = []
for e in ROSTER:
    canon = e["name"]
    force_priority[canon] = (0, e["rank"])
    for a in [canon, e["nickname"]] + e.get("aliases", []):
        if a in force_person and force_person[a] != canon:
            force_conflicts.append({"alias": a, "kept": force_person[a], "dropped": canon})
        force_person.setdefault(a, canon)
for i, e in enumerate(EXTRA):
    canon = e["canonical"]
    force_priority.setdefault(canon, (1, i))
    for a in [canon] + e.get("aliases", []):
        if a in force_person and force_person[a] != canon:
            force_conflicts.append({"alias": a, "kept": force_person[a], "dropped": canon})
        force_person.setdefault(a, canon)

for alias, canon in force_person.items():
    if alias in person_nodes:
        uf.add(canon)
        uf.union(alias, canon)

# group components
root_nodes = defaultdict(set)
for n in list(uf.parent.keys()):
    root_nodes[uf.find(n)].add(n)

forced_per_root = defaultdict(list)
for canon in force_priority:
    if canon in uf.parent:
        r = uf.find(canon)
        if any(node in person_entries for node in root_nodes[r]):
            forced_per_root[r].append(canon)

# choose canonical per root that has person entries
root_canon = {}
root_conflicts = []
for r, nodes in root_nodes.items():
    entry_nodes = [n for n in nodes if n in person_entries]
    if not entry_nodes:
        continue
    forced = forced_per_root.get(r, [])
    if forced:
        forced.sort(key=lambda c: force_priority.get(c, (9, 0)))
        canon = forced[0]
        if len(forced) > 1:
            root_conflicts.append({
                "root_canon": canon,
                "forced_candidates": forced,
                "reason": "multiple forced canonicals merged into one alias component",
            })
    else:
        def score(n):
            return (
                id_freq.get(n, 0) * 5 + ref_freq.get(n, 0) * 2
                + alias_freq.get(n, 0) + index_freq.get(n, 0),
                len(n),
            )
        canon = max(nodes, key=score)
    root_canon[r] = canon

node_to_person = {}
for n in person_nodes:
    r = uf.find(n)
    if r in root_canon:
        node_to_person[n] = root_canon[r]

roster_by_name = {e["name"]: e for e in ROSTER}
extra_by_canon = {e["canonical"]: e.get("aliases", []) for e in EXTRA}

# merged persons
merged_persons = {}
person_known_aliases = {}
for r, canon in root_canon.items():
    nodes = root_nodes[r]
    entries = []
    for n in nodes:
        entries.extend(person_entries.get(n, []))
    # aliases
    aliases = []
    seen = set()

    def add_alias(a):
        if not a or a == canon:
            return
        a = a.strip()
        if a and a not in seen:
            seen.add(a)
            aliases.append(a)

    if canon in roster_by_name:
        e = roster_by_name[canon]
        add_alias(e["nickname"])
        for a in e.get("aliases", []):
            add_alias(a)
    for a in extra_by_canon.get(canon, []):
        add_alias(a)
    for n in sorted(nodes, key=lambda x: (-id_freq.get(x, 0), x)):
        add_alias(n)
    person_known_aliases[canon] = aliases

    genders = Counter(p.get("gender") for p in entries if p.get("gender") in ("男", "女"))
    gender = genders.most_common(1)[0][0] if genders else "未知"

    # identity: choose up to 3 distinct informative identities, longest first
    ids = []
    for p in entries:
        ident = (p.get("identity") or "").strip()
        if ident and ident not in ids:
            ids.append(ident)
    ids_sorted = sorted(ids, key=len, reverse=True)
    kept_ids = []
    for ident in ids_sorted:
        if any(ident in k or k in ident for k in kept_ids):
            continue
        kept_ids.append(ident)
        if len(kept_ids) >= 3:
            break
    identity = "；".join(kept_ids) if kept_ids else ""

    factions = []
    for p in entries:
        for f in p.get("factions", []) or []:
            if isinstance(f, str) and f and f not in factions:
                factions.append(f)

    firsts = [p.get("first_chapter") for p in entries if p.get("first_chapter")]
    person = {
        "id": canon,
        "name": canon,
        "aliases": aliases,
        "gender": gender,
        "identity": identity,
        "factions": factions,
        "first_chapter": min(firsts) if firsts else None,
        "last_chapter": None,
        "chapters": [],
        "is_108": canon in roster_by_name,
    }
    if canon in roster_by_name:
        e = roster_by_name[canon]
        person["rank_108"] = e["rank"]
        person["star"] = e["star"]
        person["nickname"] = e["nickname"]
    merged_persons[canon] = person

# ---------------------------------------------------------------------------
# Groups union-find
# ---------------------------------------------------------------------------
group_uf = UnionFind()
group_entries = defaultdict(list)
group_id_freq = Counter()
group_members_refs = defaultdict(set)
group_nodes = set()
for part in parts:
    for g in part.get("groups", []):
        gid = g["id"]
        group_uf.add(gid)
        group_nodes.add(gid)
        group_entries[gid].append(g)
        group_id_freq[gid] += 1
    for g in part.get("group_memberships", []):
        group_uf.add(g["group"])
        group_nodes.add(g["group"])

force_group = {}
group_priority = {}
for gi, (canon, d) in enumerate(GROUP_DEFS.items()):
    group_priority[canon] = gi
    for a in [canon] + d.get("aliases", []):
        force_group.setdefault(a, canon)
for alias, canon in force_group.items():
    if alias in group_nodes:
        group_uf.add(canon)
        group_uf.union(alias, canon)

g_root_nodes = defaultdict(set)
for n in list(group_uf.parent.keys()):
    g_root_nodes[group_uf.find(n)].add(n)

g_forced_per_root = defaultdict(list)
for canon in group_priority:
    if canon in group_uf.parent:
        r = group_uf.find(canon)
        if any(node in group_nodes for node in g_root_nodes[r]):
            g_forced_per_root[r].append(canon)

g_root_canon = {}
group_conflicts = []
for r, nodes in g_root_nodes.items():
    used = [n for n in nodes if n in group_nodes]
    if not used:
        continue
    forced = g_forced_per_root.get(r, [])
    if forced:
        forced.sort(key=lambda c: group_priority.get(c, 999))
        canon = forced[0]
        if len(forced) > 1:
            group_conflicts.append({"root_canon": canon, "forced_candidates": forced})
    else:
        canon = max(nodes, key=lambda n: (group_id_freq.get(n, 0), len(n)))
    g_root_canon[r] = canon

node_to_group = {}
for n in group_nodes:
    r = group_uf.find(n)
    if r in g_root_canon:
        node_to_group[n] = g_root_canon[r]

# ensure core groups exist
for core in ("梁山一百单八将", "梁山泊"):
    if core not in g_root_canon.values():
        cid = core
        group_conflicts.append({"note": f"core group {core} created by merge step"})
        # create pseudo entry
        g_root_canon[("CORE", core)] = cid
        node_to_group[core] = cid

merged_groups = {}
for r, canon in g_root_canon.items():
    if isinstance(r, tuple):
        nodes = {canon}
    else:
        nodes = g_root_nodes[r]
    entries = []
    for n in nodes:
        entries.extend(group_entries.get(n, []))
    definition = GROUP_DEFS.get(canon)
    if definition:
        gtype = definition.get("type", "其他")
        desc = definition.get("description", "")
    else:
        types = [g.get("type") for g in entries if g.get("type")]
        gtype = Counter(types).most_common(1)[0][0] if types else "其他"
        descs = sorted({(g.get("description") or "").strip() for g in entries if g.get("description")}, key=len, reverse=True)
        desc = descs[0] if descs else ""
        if len(descs) > 1 and descs[1] not in desc:
            extra_desc = descs[1]
            if len(desc) + len(extra_desc) <= 260:
                desc = desc + "；" + extra_desc
    aliases = []
    if definition:
        for a in definition.get("aliases", []):
            if a != canon and a not in aliases:
                aliases.append(a)
    for n in sorted(nodes, key=lambda x: (-group_id_freq.get(x, 0), x)):
        if n != canon and n not in aliases:
            aliases.append(n)

    def map_person(x):
        return node_to_person.get(x, x)

    members = set()
    leaders = set()
    for g in entries:
        for m in g.get("members", []) or []:
            members.add(map_person(m))
        for l in g.get("leaders", []) or []:
            leaders.add(map_person(l))
    members = {m for m in members if m in merged_persons}
    leaders = {l for l in leaders if l in merged_persons}
    merged_groups[canon] = {
        "id": canon,
        "name": canon,
        "type": gtype,
        "description": desc,
        "aliases": aliases,
        "leaders": [],
        "members": [],
        "_leaders_set": leaders,
        "_members_set": members,
    }

# ---------------------------------------------------------------------------
# Group memberships
# ---------------------------------------------------------------------------
membership_map = {}  # (person, group) -> dict
membership_dropped = []
for part in parts:
    for m in part.get("group_memberships", []):
        p = node_to_person.get(m.get("person"))
        g = node_to_group.get(m.get("group"))
        if not p or not g:
            membership_dropped.append({"person": m.get("person"), "group": m.get("group"), "part": part.get("part")})
            continue
        key = (p, g)
        item = membership_map.setdefault(key, {
            "person": p, "group": g, "_roles": [], "chapters": [], "evidence": [], "_ev_seen": set(),
        })
        role = (m.get("role") or "").strip()
        if role and role not in item["_roles"]:
            item["_roles"].append(role)
        for c in m.get("chapters", []) or []:
            if c not in item["chapters"]:
                item["chapters"].append(c)
        for e in m.get("evidence", []) or []:
            q = e.get("quote", "")
            k = (e.get("chapter"), s_norm(q))
            if k not in item["_ev_seen"]:
                item["_ev_seen"].add(k)
                item["evidence"].append({"chapter": e.get("chapter"), "quote": q})

# helpers for chapter 71 evidence / auto completion
CHAPTER71_RAW = (ARTICLE / "第071回.md").read_text(encoding="utf-8")
NAME_VARIANTS_71 = {"李俊": ["李俊", "李进"], "段景住": ["段景住", "叚景住"], "单廷圭": ["单廷圭", "单廷珪"]}
_ROSTER71_START = CHAPTER71_RAW.find("石碣前面书")
_ROSTER71_END_ANCHOR = CHAPTER71_RAW.find("金毛犬", _ROSTER71_START)
_ROSTER71_END = _ROSTER71_END_ANCHOR + 60 if _ROSTER71_END_ANCHOR >= 0 else _ROSTER71_START + 2600


def chapter71_quote(name):
    for variant in NAME_VARIANTS_71.get(name, [name]):
        i = CHAPTER71_RAW.find(variant, _ROSTER71_START, _ROSTER71_END)
        if i >= 0:
            start = max(_ROSTER71_START, i - 16)
            end = min(_ROSTER71_END, i + len(variant) + 10)
            q = re.sub(r"\s+", "", CHAPTER71_RAW[start:end])
            q = q.replace("#", "")
            return q
    return None


def first_chapter_mention(name):
    names = [name] + person_known_aliases.get(name, [])
    for ch in range(1, 101):
        text = (ARTICLE / f"第{ch:03d}回.md").read_text(encoding="utf-8")
        for n in names:
            if n and n in text:
                return f"{ch:03d}"
    return None


auto_persons = []
auto_memberships = []
for e in ROSTER:
    name = e["name"]
    if name not in merged_persons:
        fc = first_chapter_mention(name) or "071"
        merged_persons[name] = {
            "id": name, "name": name,
            "aliases": list(dict.fromkeys([e["nickname"]] + e.get("aliases", []))),
            "gender": "男", "identity": "梁山一百单八将之一", "factions": [],
            "first_chapter": fc, "last_chapter": None, "chapters": [],
            "is_108": True, "rank_108": e["rank"], "star": e["star"], "nickname": e["nickname"],
        }
        auto_persons.append(name)
    q = chapter71_quote(name)
    ev = [{"chapter": "071", "quote": q}] if q else []
    for gname, role in (
        ("梁山一百单八将", f"一百单八将之一（第{e['rank']}位，{e['star']}）"),
        ("梁山泊", f"头领（{e['star']}）"),
    ):
        key = (name, gname)
        if key not in membership_map:
            if gname not in merged_groups:
                merged_groups[gname] = {
                    "id": gname, "name": gname, "type": "团体", "description": "",
                    "aliases": [], "leaders": [], "members": [], "_leaders_set": set(), "_members_set": set(),
                }
            membership_map[key] = {"person": name, "group": gname, "_roles": [role], "chapters": ["071"], "evidence": ev, "_ev_seen": set()}
            auto_memberships.append({"person": name, "group": gname, "role": role})

# finalize memberships
memberships = []
for (p, g), item in membership_map.items():
    item["roles"] = item.pop("_roles")
    item["role"] = "、".join(item["roles"]) if item["roles"] else "成员"
    item["chapters"] = sorted(set(item["chapters"]))
    item["evidence"].sort(key=lambda e: (e.get("chapter") or "", e.get("quote") or ""))
    item.pop("_ev_seen")
    memberships.append(item)
    grp = merged_groups.get(g)
    if grp is not None:
        grp["_members_set"].add(p)

memberships.sort(key=lambda m: (
    merged_persons[m["person"]].get("first_chapter") or "999",
    0 if m["group"] == "梁山泊" else (1 if m["group"] == "梁山一百单八将" else 2),
    m["group"], m["person"],
))

# finalize groups (members from memberships)
for gid, g in merged_groups.items():
    g["members"] = sorted(g.pop("_members_set"), key=lambda p: (
        (merged_persons.get(p, {}).get("rank_108") or 999),
        merged_persons.get(p, {}).get("first_chapter") or "999", p))
    g["leaders"] = sorted(g.pop("_leaders_set"), key=lambda p: (merged_persons.get(p, {}).get("first_chapter") or "999", p))
    g["member_count"] = len(g["members"])

# person factions/groups from memberships
person_groups = defaultdict(list)
for m in memberships:
    if m["group"] not in person_groups[m["person"]]:
        person_groups[m["person"]].append(m["group"])

# ---------------------------------------------------------------------------
# Relationships
# ---------------------------------------------------------------------------
REL_SYNONYMS = {
    "结拜兄弟": "结义兄弟", "结拜兄长": "结义兄弟", "结义兄长": "结义兄弟", "义结金兰": "结义兄弟",
    "八拜之交": "结义兄弟", "结为兄弟": "结义兄弟", "结为异姓兄弟": "结义兄弟", "拜把兄弟": "结义兄弟",
    "结拜兄妹": "结义兄妹", "义结兄妹": "结义兄妹", "结为兄妹": "结义兄妹",
    "结拜姐妹": "结义姐妹", "义结姐妹": "结义姐妹", "结义姊妹": "结义姐妹",
    "结拜姐弟": "结义姐弟", "义结姐弟": "结义姐弟", "结为姐弟": "结义姐弟",
    "师傅": "师父", "弟子": "徒弟", "徒儿": "徒弟",
    "夫妇": "夫妻", "妻": "妻子", "夫": "丈夫", "妾室": "妾",
    "父亲": "父亲", "母亲": "母亲",
    "亲兄弟": "兄弟", "同胞兄弟": "兄弟", "亲姐妹": "姐妹", "亲兄妹": "兄妹", "亲姐弟": "姐弟",
}


def rel_canon(x):
    x = strip_paren(x or "")
    x = re.sub(r"[（(].*$", "", x).strip()
    x = x.replace(" ", "")
    return REL_SYNONYMS.get(x, x)


rel_groups = {}
dropped_rels = []
for part in parts:
    for r in part.get("relationships", []):
        s = node_to_person.get(r.get("source"))
        t = node_to_person.get(r.get("target"))
        if not s or not t:
            dropped_rels.append({"id": r.get("id"), "source": r.get("source"), "target": r.get("target"), "reason": "unknown person after alias merge"})
            continue
        if s == t:
            dropped_rels.append({"id": r.get("id"), "source": r.get("source"), "target": r.get("target"), "reason": "self relation after alias merge"})
            continue
        typ = r.get("type") or "其他"
        if typ not in ALLOWED_TYPES:
            typ = "其他"
        rel = rel_canon(r.get("relation"))
        inv = rel_canon(r.get("inverse_relation"))
        a = (s, t, typ, rel, inv)
        b = (t, s, typ, inv, rel)
        key = min(a, b)
        item = rel_groups.setdefault(key, [])
        item.append({
            "source": s, "target": t, "type": typ, "relation": rel,
            "inverse_relation": inv or rel,
            "description": (r.get("description") or "").strip(),
            "chapters": list(r.get("chapters") or []),
            "evidence": [{"chapter": e.get("chapter"), "quote": e.get("quote", "")} for e in (r.get("evidence") or [])],
            "certainty": r.get("certainty") if r.get("certainty") in ("explicit", "implied") else "explicit",
            "weight": r.get("weight") if r.get("weight") in (1, 2, 3) else 2,
            "_part": part.get("part"),
        })

merged_rels = []
for key, edges in rel_groups.items():
    # choose representative orientation: explicit > weight > longer description > first
    rep = sorted(edges, key=lambda e: (e["certainty"] == "explicit", e["weight"], len(e["description"])), reverse=True)[0]
    chapters = sorted({c for e in edges for c in e["chapters"]})
    ev_seen = set()
    evidence = []
    for e in sorted(edges, key=lambda e: (min(e["chapters"]) if e["chapters"] else "999", e["weight"]), reverse=False):
        for ev in e["evidence"]:
            k = (ev["chapter"], s_norm(ev["quote"]))
            if k not in ev_seen:
                ev_seen.add(k)
                evidence.append(ev)
    evidence.sort(key=lambda e: (e.get("chapter") or "", e.get("quote") or ""))
    descs = []
    for d in sorted({e["description"] for e in edges if e["description"]}, key=len, reverse=True):
        if any(d in x or x in d for x in descs):
            continue
        descs.append(d)
        if len(descs) >= 2:
            break
    description = "；".join(reversed(descs))
    if len(description) > 320:
        description = descs[0]
    exact = any(e["certainty"] == "explicit" for e in edges)
    merged_rels.append({
        "source": rep["source"],
        "target": rep["target"],
        "type": rep["type"],
        "relation": rep["relation"],
        "inverse_relation": rep["inverse_relation"],
        "description": description,
        "chapters": chapters,
        "evidence": evidence,
        "certainty": "explicit" if exact else "implied",
        "weight": max(e["weight"] for e in edges),
        "_parts": sorted({e["_part"] for e in edges if e.get("_part")}),
        "_merge_count": len(edges),
    })

merged_rels.sort(key=lambda r: (
    min(r["chapters"]) if r["chapters"] else "999",
    -r["weight"],
    TYPE_ORDER.get(r["type"], 99),
    r["source"], r["target"], r["relation"],
))
for i, r in enumerate(merged_rels, 1):
    r["id"] = f"rel_{i:05d}"
    # reorder keys for readability
    r2 = {
        "id": r["id"], "source": r["source"], "target": r["target"],
        "type": r["type"], "relation": r["relation"], "inverse_relation": r["inverse_relation"],
        "description": r["description"], "chapters": r["chapters"], "evidence": r["evidence"],
        "certainty": r["certainty"], "weight": r["weight"],
    }
    r.clear()
    r.update(r2)

# ---------------------------------------------------------------------------
# Chapter index
# ---------------------------------------------------------------------------
chapter_index_entries = defaultdict(list)
for part in parts:
    for c in part.get("chapter_character_index", []):
        chapter_index_entries[c.get("chapter")].append(c)

rel_by_chapter = defaultdict(list)
for r in merged_rels:
    for c in r["chapters"]:
        rel_by_chapter[c].append(r["id"])

chapters_out = []
missing_chapters = []
for i in range(1, 101):
    ch = f"{i:03d}"
    raw = (ARTICLE / f"第{ch}回.md").read_text(encoding="utf-8")
    first_line = raw.splitlines()[0].lstrip("#").strip()
    entries = chapter_index_entries.get(ch, [])
    if not entries:
        missing_chapters.append(ch)
    chars = set()
    for e in entries:
        for n in e.get("characters", []):
            p = node_to_person.get(n)
            if p:
                chars.add(p)
    # supplement with relationship endpoints whose chapter list includes this chapter
    for r in merged_rels:
        if ch in r["chapters"]:
            chars.add(r["source"])
            chars.add(r["target"])
    for m in memberships:
        if ch in m["chapters"]:
            chars.add(m["person"])
    summaries = []
    for e in entries:
        s = (e.get("event_summary") or "").strip()
        if s and s not in summaries:
            summaries.append(s)
    summaries.sort(key=len, reverse=True)
    summary = summaries[0] if summaries else ""
    if len(summaries) > 1 and len(summary) + len(summaries[1]) <= 320:
        summary = summary + "；" + summaries[1]
    chars_sorted = sorted(chars, key=lambda p: (
        (merged_persons.get(p, {}).get("rank_108") or 999),
        merged_persons.get(p, {}).get("first_chapter") or "999", p))
    chapters_out.append({
        "chapter": ch,
        "title": first_line,
        "characters": chars_sorted,
        "character_count": len(chars_sorted),
        "event_summary": summary,
        "new_persons": [p["id"] for p in sorted(merged_persons.values(), key=lambda x: (x.get("first_chapter") or "999", x["id"])) if p.get("first_chapter") == ch],
        "relationship_ids": sorted(rel_by_chapter.get(ch, [])),
    })

# ---------------------------------------------------------------------------
# Person chapters / relation stats
# ---------------------------------------------------------------------------
person_rel_count = Counter()
person_weight = Counter()
for r in merged_rels:
    person_rel_count[r["source"]] += 1
    person_rel_count[r["target"]] += 1
    person_weight[r["source"]] += r["weight"]
    person_weight[r["target"]] += r["weight"]

chapter_chars = {c["chapter"]: set(c["characters"]) for c in chapters_out}
for p in merged_persons.values():
    chs = {ch for ch, chars in chapter_chars.items() if p["id"] in chars}
    for r in merged_rels:
        if p["id"] in (r["source"], r["target"]):
            chs.update(r["chapters"])
    for m in memberships:
        if m["person"] == p["id"]:
            chs.update(m["chapters"])
    chs_sorted = sorted(chs)
    p["chapters"] = chs_sorted
    p["first_chapter"] = min([x for x in [p.get("first_chapter")] if x] + chs_sorted) if (p.get("first_chapter") or chs_sorted) else None
    p["last_chapter"] = max(chs_sorted) if chs_sorted else p.get("first_chapter")
    p.pop("importance", None)
    p["groups"] = person_groups.get(p["id"], [])
    # merge memberships groups into factions (keep explicit factions, append missing)
    for g in p["groups"]:
        if g not in p["factions"]:
            p["factions"].append(g)
    p["relationship_count"] = person_rel_count.get(p["id"], 0)
    p["degree"] = p["relationship_count"]
    p["relation_weight"] = person_weight.get(p["id"], 0)
    p["chapter_appearance_count"] = len(chs_sorted)
    if p["is_108"]:
        p["prominence"] = "核心" if p["relationship_count"] >= 15 else ("重要" if p["relationship_count"] >= 7 else "一般")
    else:
        p["prominence"] = "核心" if p["relationship_count"] >= 10 else ("重要" if p["relationship_count"] >= 4 else "一般")

# sort persons: 108 rank first, then rel count, then first chapter
persons_out = sorted(merged_persons.values(), key=lambda p: (
    0 if p["is_108"] else 1,
    p.get("rank_108") or 999,
    -p["relationship_count"],
    p.get("first_chapter") or "999",
    p["id"],
))
for idx, p in enumerate(persons_out, 1):
    p["index"] = idx

# ---------------------------------------------------------------------------
# Alias index / stats / report
# ---------------------------------------------------------------------------
alias_index = {}
alias_to_persons = defaultdict(list)
for p in persons_out:
    for a in p["aliases"]:
        alias_to_persons[a].append(p["id"])
        alias_index.setdefault(a, p["id"])
alias_index["__collisions__"] = {a: ids for a, ids in alias_to_persons.items() if len(ids) > 1}
alias_collisions = alias_index.pop("__collisions__")

type_counts = Counter(r["type"] for r in merged_rels)
weight_counts = Counter(str(r["weight"]) for r in merged_rels)
certainty_counts = Counter(r["certainty"] for r in merged_rels)
evidence_count = sum(len(r["evidence"]) for r in merged_rels)
roster_present = [e["name"] for e in ROSTER if e["name"] in merged_persons]

# pair+type multiplicity (possible unmerged variants)
pair_type = defaultdict(list)
for r in merged_rels:
    a, b = sorted((r["source"], r["target"]))
    pair_type[(a, b, r["type"])].append({"id": r["id"], "source": r["source"], "target": r["target"], "relation": r["relation"], "inverse_relation": r["inverse_relation"]})
multi_pair_type = [
    {"pair": [a, b], "type": t, "relations": v}
    for (a, b, t), v in sorted(pair_type.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    if len(v) > 1
]

meta = {
    "title": "《水浒传》百回本人物关系图谱",
    "version": "1.0.0",
    "source": "article/第001回.md—第100回.md（中文维基文库《水滸傳（100回本）》简体转写，共100回）",
    "description": (
        "依据《水浒传》百回本原文逐回抽取的人物关系数据。persons 为规范人物；relationships 为有原文引文支撑的两两关系"
        "（同一对人物可有多条不同性质的关系）；groups 与 group_memberships 表达梁山一百单八将、各山寨、朝廷派系、方腊、辽国等"
        "集体归属。梁山一百单八将全体之间的结义兄弟关系以团体“梁山一百单八将”+逐人 membership 表示，不展开为 5778 条两两关系。"
    ),
    "schema": {
        "relationship": {
            "source": "关系主体（规范人物 id）",
            "target": "关系客体（规范人物 id）",
            "type": "关系大类，固定 16 类之一",
            "relation": "source 相对 target 的精确关系；名词性关系表示“source 是 target 的 relation”，动词性关系表示“source 对 target 施动”",
            "inverse_relation": "target 相对 source 的关系",
            "description": "关系说明",
            "chapters": "该关系在本区间原文中出现/重述的回次",
            "evidence": "原文引文列表，每条含 chapter 与 quote",
            "certainty": "explicit（明说）或 implied（可直接推出）",
            "weight": "3 核心 / 2 重要 / 1 一般",
        },
        "membership": "person 属于 group，含 role、chapters、evidence",
        "person": "id/name/aliases/gender/identity/factions/groups/first_chapter/last_chapter/chapters/is_108/rank_108/star/nickname/relationship_count 等",
    },
    "relation_types": ALLOWED_TYPES,
    "generated_by": "多子代理并行逐回抽取 + 程序合并（规范人名、去重、证据合并、缺漏补全）",
    "counts": {
        "chapters": len(chapters_out),
        "persons": len(persons_out),
        "persons_108": sum(1 for p in persons_out if p["is_108"]),
        "persons_non_108": sum(1 for p in persons_out if not p["is_108"]),
        "groups": len(merged_groups),
        "group_memberships": len(memberships),
        "relationships": len(merged_rels),
        "relationship_evidence_quotes": evidence_count,
        "aliases": len(alias_index),
        "relationship_types": dict(type_counts),
        "relationship_weights": dict(weight_counts),
        "relationship_certainty": dict(certainty_counts),
    },
    "notes": [
        "人物 id 采用规范全名；绰号、表字、法名、官职别称等收在 aliases 与 alias_index 中。",
        "梁山一百单八将的全体性结义关系通过团体“梁山一百单八将”的成员归属表达；具体两人的结义、师徒、亲属、恩义、仇杀、招降等关系在 relationships 中逐条列出。",
        "征辽、征方腊部分阵亡/病故人物仍保留其全部关系；group_memberships 的 chapters 表示该归属在原文中被明确交代或重述的回次。",
        "relationships 中的 chapters 为原文证据所在回次，不代表关系仅存续于这些回次。",
        "极少数由原文直接推出而无明说措辞的关系标记为 certainty=implied。",
    ],
}
OUT = {
    "meta": meta,
    "groups": list(merged_groups.values()),
    "persons": persons_out,
    "group_memberships": memberships,
    "relationships": merged_rels,
    "chapters": chapters_out,
    "alias_index": alias_index,
}
main_path = REL_DIR / "water_margin_relationships.json"
main_path.write_text(json.dumps(OUT, ensure_ascii=False, indent=2), encoding="utf-8")

report = {
    "parts": [p.get("part") for p in parts],
    "counts": meta["counts"],
    "roster_108_missing_persons": [e["name"] for e in ROSTER if e["name"] not in merged_persons],
    "auto_added_persons": auto_persons,
    "auto_added_memberships": auto_memberships,
    "person_alias_forced_conflicts": force_conflicts,
    "person_alias_collisions": alias_collisions,
    "person_root_conflicts": root_conflicts,
    "group_conflicts": group_conflicts,
    "dropped_relationships": dropped_rels,
    "dropped_memberships": membership_dropped,
    "missing_chapters": missing_chapters,
    "multi_relation_same_pair_type_count": len(multi_pair_type),
    "multi_relation_same_pair_type": multi_pair_type[:80],
    "largest_person_alias_clusters": sorted(
        [{"id": p["id"], "aliases": len(p["aliases"]), "sample": p["aliases"][:25]} for p in persons_out],
        key=lambda x: -x["aliases"])[:25],
    "non_108_persons": [{"id": p["id"], "identity": p["identity"], "rels": p["relationship_count"], "first": p["first_chapter"], "last": p["last_chapter"]} for p in persons_out if not p["is_108"]],
    "isolated_persons": [p["id"] for p in persons_out if p["relationship_count"] == 0],
    "low_evidence_relationships": [r["id"] for r in merged_rels if not r["evidence"]],
}
(REL_DIR / "merge_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

print("MERGED:", main_path)
print(json.dumps(meta["counts"], ensure_ascii=False, indent=2))
print("conflicts:", len(force_conflicts), len(root_conflicts), len(group_conflicts), "dropped rels:", len(dropped_rels), "dropped memberships:", len(membership_dropped))
print("auto persons:", len(auto_persons), "auto memberships:", len(auto_memberships), "isolated persons:", len(report["isolated_persons"]))
print("multi pair/type groups:", len(multi_pair_type))
