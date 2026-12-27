# -*- coding: utf-8 -*-
"""Validate one extraction part against the schema and the original article text.

Usage: python relationships/validate_part.py relationships/parts/part_001_004.json
Exit code 0 = no errors (warnings allowed).
"""
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
ARTICLE = BASE / "article"

ALLOWED_TYPES = {
    "亲属", "婚姻", "结义", "师徒", "主从", "朋友", "恩义", "敌对",
    "杀害", "招降", "君臣", "同僚", "军事", "冲突", "其他",
}
REQUIRED_TOP = [
    "part", "chapters", "persons", "groups", "group_memberships",
    "relationships", "chapter_character_index",
]
_VARIANT = str.maketrans({
    "著": "着", "祇": "只", "儘": "尽", "箇": "个", "麼": "么", "麽": "么",
    "喫": "吃", "廝": "厮", "兇": "凶", "屍": "尸", "綉": "绣", "麪": "面",
    "麵": "面", "閒": "闲", "祕": "秘", "敎": "教", "旣": "既", "卽": "即",
})
_NON_WORD = re.compile(r"[^\u4e00-\u9fffA-Za-z0-9]+")
_ELLIPSIS = re.compile(r"(?:……|…|\.\.\.|\.\.)")


def norm(text: str) -> str:
    return _NON_WORD.sub("", text.translate(_VARIANT))


_chapter_cache = {}


def chapter_text(ch: str) -> str:
    if ch not in _chapter_cache:
        p = ARTICLE / f"第{ch}回.md"
        _chapter_cache[ch] = norm(p.read_text(encoding="utf-8")) if p.exists() else ""
    return _chapter_cache[ch]


def check_quote(ch: str, quote: str) -> bool:
    text = chapter_text(ch)
    if not text or not quote:
        return False
    segs = [norm(s) for s in _ELLIPSIS.split(quote)]
    segs = [s for s in segs if s]
    if not segs:
        return False
    return all(len(s) >= 2 and s in text for s in segs)


def main(path_str: str) -> int:
    path = Path(path_str)
    errors, warnings = [], []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"JSON LOAD ERROR: {e}")
        return 1

    stem = path.stem
    m = re.match(r"part_(\d{3})_(\d{3})$", stem)
    if not m:
        errors.append(f"文件名不符合 part_XXX_YYY.json：{stem}")
        start = end = None
    else:
        start, end = m.group(1), m.group(2)
    for key in REQUIRED_TOP:
        if key not in data:
            errors.append(f"缺少顶层字段 {key}")
    chapters = data.get("chapters", [])
    if start:
        expect = [f"{i:03d}" for i in range(int(start), int(end) + 1)]
        if chapters != expect:
            errors.append(f"chapters 应为 {expect}，实际为 {chapters}")
        if data.get("part") != f"{start}-{end}":
            errors.append(f"part 应为 '{start}-{end}'，实际为 {data.get('part')!r}")
    chap_set = set(chapters)

    persons = data.get("persons", [])
    groups = data.get("groups", [])
    memberships = data.get("group_memberships", [])
    rels = data.get("relationships", [])
    index = data.get("chapter_character_index", [])

    if not isinstance(persons, list) or not isinstance(rels, list):
        errors.append("persons / relationships 必须是数组")
        print("\n".join(errors))
        return 1

    person_ids = set()
    for i, p in enumerate(persons):
        if not isinstance(p, dict):
            errors.append(f"persons[{i}] 不是对象")
            continue
        pid = p.get("id")
        if not pid or not isinstance(pid, str):
            errors.append(f"persons[{i}] 缺少 id")
            continue
        if pid in person_ids:
            errors.append(f"persons 中 id 重复：{pid}")
        person_ids.add(pid)
        if not p.get("name"):
            errors.append(f"person {pid} 缺少 name")
        if not isinstance(p.get("aliases", []), list):
            errors.append(f"person {pid} 的 aliases 不是数组")
        if pid in p.get("aliases", []):
            warnings.append(f"person {pid} 的 aliases 中包含自身 id")
        if p.get("gender") not in ("男", "女", "未知"):
            warnings.append(f"person {pid} 的 gender 建议为 男/女/未知，实际 {p.get('gender')!r}")
        if not p.get("identity"):
            warnings.append(f"person {pid} 缺少 identity")
        fc = p.get("first_chapter")
        if fc and fc not in chap_set:
            errors.append(f"person {pid} 的 first_chapter={fc} 不在本区间")

    group_ids = set()
    for i, g in enumerate(groups):
        gid = g.get("id") if isinstance(g, dict) else None
        if not gid:
            errors.append(f"groups[{i}] 缺少 id")
            continue
        if gid in group_ids:
            errors.append(f"groups 中 id 重复：{gid}")
        group_ids.add(gid)
        for k in ("leaders", "members"):
            for ref in g.get(k, []) or []:
                if ref not in person_ids:
                    warnings.append(f"group {gid} 的 {k} 引用了不在 persons 中的 {ref}")

    referenced_rel_persons = set()
    for i, mbr in enumerate(memberships):
        if not isinstance(mbr, dict):
            errors.append(f"group_memberships[{i}] 不是对象")
            continue
        a, g = mbr.get("person"), mbr.get("group")
        if a not in person_ids:
            errors.append(f"membership[{i}] person={a!r} 不在 persons 中")
        else:
            referenced_rel_persons.add(a)
        if g not in group_ids:
            errors.append(f"membership[{i}] group={g!r} 不在 groups 中")
        if not mbr.get("role"):
            warnings.append(f"membership[{i}] {a}->{g} 缺少 role")
        chs = mbr.get("chapters", [])
        if not chs or any(c not in chap_set for c in chs):
            errors.append(f"membership[{i}] {a}->{g} 的 chapters 越界或为空：{chs}")
        ev = mbr.get("evidence", [])
        if not ev:
            errors.append(f"membership[{i}] {a}->{g} 缺少 evidence")
        for e in ev:
            if e.get("chapter") not in chap_set:
                errors.append(f"membership[{i}] {a}->{g} evidence 回次越界：{e.get('chapter')}")
            elif not check_quote(e.get("chapter"), e.get("quote", "")):
                errors.append(f"membership[{i}] {a}->{g} 引文对不上原文（第{e.get('chapter')}回）：{e.get('quote','')[:50]}")

    rel_persons = set()
    rel_ids = set()
    seen_keys = {}
    for i, r in enumerate(rels):
        if not isinstance(r, dict):
            errors.append(f"relationships[{i}] 不是对象")
            continue
        rid = r.get("id") or f"(no id #{i})"
        if rid in rel_ids:
            errors.append(f"relationship id 重复：{rid}")
        rel_ids.add(rid)
        s, t = r.get("source"), r.get("target")
        if s not in person_ids:
            errors.append(f"{rid}: source={s!r} 不在 persons 中")
        if t not in person_ids:
            errors.append(f"{rid}: target={t!r} 不在 persons 中")
        if s == t:
            errors.append(f"{rid}: source 与 target 相同（{s}）")
        rel_persons.update([s, t])
        typ = r.get("type")
        if typ not in ALLOWED_TYPES:
            errors.append(f"{rid}: type={typ!r} 不在允许值中")
        if not r.get("relation"):
            errors.append(f"{rid}: 缺少 relation")
        if not r.get("inverse_relation"):
            warnings.append(f"{rid}: 缺少 inverse_relation")
        if r.get("certainty") not in ("explicit", "implied"):
            errors.append(f"{rid}: certainty 应为 explicit/implied，实际 {r.get('certainty')!r}")
        wt = r.get("weight", 2)
        if wt not in (1, 2, 3):
            warnings.append(f"{rid}: weight 建议为 1/2/3，实际 {wt!r}")
        chs = r.get("chapters", [])
        if not chs:
            errors.append(f"{rid}: chapters 为空")
        for c in chs:
            if c not in chap_set:
                errors.append(f"{rid}: chapters 中 {c} 超出本区间")
        ev = r.get("evidence", [])
        if not ev:
            errors.append(f"{rid}: 缺少 evidence")
        for e in ev:
            c = e.get("chapter")
            if c not in chap_set:
                errors.append(f"{rid}: evidence 回次 {c} 超出本区间")
                continue
            q = e.get("quote", "")
            if not check_quote(c, q):
                errors.append(f"{rid} ({s}-{t} {r.get('relation')}): 引文对不上第{c}回原文：{q[:60]}")
            if len(q) > 220:
                warnings.append(f"{rid}: 引文长度 {len(q)} 偏长，建议不超过 100 字")
        key = (s, t, typ, r.get("relation"), r.get("inverse_relation"))
        if key in seen_keys:
            warnings.append(f"{rid} 与 {seen_keys[key]} 完全重复：{s}-{t} {typ}/{r.get('relation')}")
        else:
            seen_keys[key] = rid
        if s in person_ids and t in person_ids and (s, t) != (t, s):
            inv_key = (t, s, typ, r.get("inverse_relation"), r.get("relation"))
            if inv_key in seen_keys:
                warnings.append(f"{rid} 与 {seen_keys[inv_key]} 可能是同一关系的反向重复：{s}-{t} {r.get('relation')}")

    # chapter index
    idx_by_ch = {e.get("chapter"): e for e in index if isinstance(e, dict)}
    for c in chapters:
        if c not in idx_by_ch:
            errors.append(f"chapter_character_index 缺少第{c}回")
            continue
        e = idx_by_ch[c]
        chars = e.get("characters", [])
        if not chars:
            errors.append(f"第{c}回 chapter_character_index.characters 为空")
        for name in chars:
            if name not in person_ids:
                errors.append(f"第{c}回 character_index 引用了不在 persons 中的 {name!r}")
        if not e.get("event_summary"):
            warnings.append(f"第{c}回 缺少 event_summary")
    for c in idx_by_ch:
        if c not in chap_set:
            errors.append(f"chapter_character_index 含越界回次 {c}")

    # orphan check: person has no relationship, no membership, not in any chapter index
    indexed = set()
    for e in index:
        if isinstance(e, dict):
            indexed.update(e.get("characters", []))
    for pid in sorted(person_ids):
        if pid not in rel_persons and pid not in referenced_rel_persons and pid not in indexed:
            warnings.append(f"孤立人物（无关系、无归属、未入回目索引）：{pid}")
        elif pid not in rel_persons and pid not in referenced_rel_persons:
            warnings.append(f"无关系无边的人物（仅出现在回目索引）：{pid}")

    print(f"FILE: {path.name}  chapters={chapters[0] if chapters else '?'}-{chapters[-1] if chapters else '?'}")
    print(f"persons={len(persons)} groups={len(groups)} memberships={len(memberships)} relationships={len(rels)}")
    print(f"errors={len(errors)} warnings={len(warnings)}")
    for e in errors:
        print("  [ERROR]", e)
    for w in warnings[:60]:
        print("  [warn]", w)
    if len(warnings) > 60:
        print(f"  ... 另有 {len(warnings) - 60} 条警告")
    return 1 if errors else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python relationships/validate_part.py <part.json>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
