# -*- coding: utf-8 -*-
"""Quality check for the merged graph. Usage: python relationships/qa_check.py"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

REL_DIR = Path(__file__).resolve().parent
BASE = REL_DIR.parent
ARTICLE = BASE / "article"
sys.path.insert(0, str(REL_DIR))
from validate_part import check_quote, ALLOWED_TYPES, norm  # noqa: E402

main = json.loads((REL_DIR / "water_margin_relationships.json").read_text(encoding="utf-8"))
report = json.loads((REL_DIR / "merge_report.json").read_text(encoding="utf-8"))
persons = {p["id"]: p for p in main["persons"]}
groups = {g["id"]: g for g in main["groups"]}
rels = main["relationships"]
memberships = main["group_memberships"]
chapters = main["chapters"]

errors, warnings = [], []
ids = [r["id"] for r in rels]
if len(ids) != len(set(ids)):
    errors.append("duplicate relationship ids")
for r in rels:
    if r["source"] not in persons or r["target"] not in persons:
        errors.append(f"{r['id']} missing person {r['source']}/{r['target']}")
    if r["type"] not in ALLOWED_TYPES:
        errors.append(f"{r['id']} bad type {r['type']}")
    for ev in r["evidence"]:
        if not check_quote(ev["chapter"], ev["quote"]):
            errors.append(f"{r['id']} quote mismatch ch{ev['chapter']}: {ev['quote'][:40]}")
for m in memberships:
    if m["person"] not in persons or m["group"] not in groups:
        errors.append(f"membership {m['person']}->{m['group']} bad ref")
for p in persons.values():
    if not p["chapters"]:
        warnings.append(f"person {p['id']} has no chapters")
    if p["is_108"]:
        for a in ("梁山一百单八将", "梁山泊"):
            if not any(m["person"] == p["id"] and m["group"] == a for m in memberships):
                errors.append(f"108 person {p['id']} missing membership {a}")

# chapter stats
ch_len = {}
for c in chapters:
    ch = c["chapter"]
    raw = (ARTICLE / f"第{ch}回.md").read_text(encoding="utf-8")
    ch_len[ch] = len(norm(raw))
rel_ch = Counter()
ev_ch = Counter()
for r in rels:
    for ch in r["chapters"]:
        rel_ch[ch] += 1
    for ev in r["evidence"]:
        ev_ch[ev["chapter"]] += 1
type_by_ch = defaultdict(Counter)
for r in rels:
    for ch in r["chapters"]:
        type_by_ch[ch][r["type"]] += 1

rows = []
flags = []
for c in chapters:
    ch = c["chapter"]
    n = rel_ch[ch]
    evn = ev_ch[ch]
    per10k = n / (ch_len[ch] / 10000) if ch_len[ch] else 0
    flag = ""
    if n < 10:
        flag = "LOW"
    elif n < 16 and ch_len[ch] > 7000:
        flag = "check"
    if flag:
        flags.append((ch, n, evn, ch_len[ch], flag))
    top_types = "、".join(f"{t}{k}" for t, k in type_by_ch[ch].most_common(4))
    rows.append(f"| {ch} | {len(c['characters'])} | {n} | {evn} | {ch_len[ch]} | {per10k:.1f} | {flag} | {top_types} |")

# duplicate-like relations (same pair + same type but different relation strings)
pp = defaultdict(list)
for r in rels:
    pp[tuple(sorted((r["source"], r["target"]))) + (r["type"],)].append(r)
dups = []
for k, v in pp.items():
    if len(v) > 1:
        dups.append((k, [(r["id"], r["relation"], r["inverse_relation"], r["chapters"]) for r in v]))
dups.sort(key=lambda x: -len(x[1]))

# by type
type_counts = Counter(r["type"] for r in rels)

lines = []
lines.append("# 合并结果质量检查报告\n")
lines.append(f"- 人物：{len(persons)}（108 将 {sum(1 for p in persons.values() if p['is_108'])} 人，其他 {sum(1 for p in persons.values() if not p['is_108'])} 人）")
lines.append(f"- 团体：{len(groups)}；团体归属：{len(memberships)}")
lines.append(f"- 两两关系：{len(rels)}；引文条数：{sum(len(r['evidence']) for r in rels)}")
lines.append(f"- 关系类型分布：" + "；".join(f"{t} {type_counts.get(t, 0)}" for t in ALLOWED_TYPES))
lines.append(f"- 校验错误：{len(errors)}；警告：{len(warnings)}")
if errors:
    lines.append("\n## 错误\n")
    lines += [f"- {e}" for e in errors[:100]]
if warnings:
    lines.append("\n## 警告（前 50 条）\n")
    lines += [f"- {w}" for w in warnings[:50]]
lines.append("\n## 各回统计\n")
lines.append("| 回 | 人物数 | 关系数 | 有引文的关系数 | 正文净字数 | 每万字关系数 | 标记 | 主要类型 |")
lines.append("|---|---|---|---|---|---|---|---|")
lines += rows
lines.append("\n## 低覆盖回目（关系数 < 10 或偏少）\n")
if flags:
    lines += [f"- 第{ch}回：关系 {n}，引文 {evn}，正文 {l} 字，标记 {flag}" for ch, n, evn, l, flag in flags]
else:
    lines.append("- 无")
lines.append("\n## 同一对人物、同一大类下的多条关系（需人工确认是否确为不同关系）\n")
for k, v in dups[:80]:
    lines.append(f"- {k[0]} — {k[1]}（{k[2]}）：" + "；".join(f"{rid} {rel}（反向：{inv}）@{','.join(chs)}" for rid, rel, inv, chs in v))
lines.append(f"\n共 {len(dups)} 组。\n")
lines.append("## 无两两关系的人物\n")
lines.append("、".join(p["id"] for p in persons.values() if p["relationship_count"] == 0) or "无")
lines.append("\n## 有归属但无两两关系的人物\n")
lines.append("、".join(f"{p['id']}（{'/'.join(p['groups'])}）" for p in persons.values() if p["relationship_count"] == 0 and p["groups"]) or "无")
lines.append("\n## 合并非 108 人物清单（供抽查）\n")
for p in main["persons"]:
    if not p["is_108"]:
        lines.append(f"- {p['id']}：{p['identity']}；别名：{'、'.join(p['aliases'][:12])}；关系 {p['relationship_count']}；回次 {p['first_chapter']}–{p['last_chapter']}")

(REL_DIR / "qa_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"errors={len(errors)} warnings={len(warnings)} flags={len(flags)} dup_groups={len(dups)}")
for ch, n, evn, l, flag in flags:
    print(f"  flag {ch}: rels={n} ev={evn} len={l} {flag}")
if errors:
    for e in errors[:20]:
        print("ERR", e)
