import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ChevronDown,
  Compass,
  Network,
  Search,
  X,
} from 'lucide-react'
import { loadRelationshipData } from './relationshipData.js'

const emptyData = { groups: [], people: [], peopleById: new Map(), relationships: [] }
const relationStyles = {
  亲属: '#c58a6d',
  婚姻: '#cf9a88',
  结义: '#c6a46e',
  师徒: '#91a58a',
  主从: '#b6a170',
  朋友: '#85aaa3',
  恩义: '#9aaf8b',
  敌对: '#c47768',
  杀害: '#d1766b',
  招降: '#9bae83',
  君臣: '#95a6bd',
  同僚: '#a0ad8e',
  军事: '#b49a7b',
  冲突: '#c17d69',
  其他: '#a59b89',
}

const featuredNames = ['宋江', '林冲', '鲁智深', '武松', '李逵', '吴用', '花荣', '燕青']

function getName(person) {
  return person?.name ?? person?.id ?? '无名人物'
}

function relationLabel(relation, personId) {
  return relation.source === personId
    ? relation.relation
    : relation.inverse_relation || relation.relation
}

function getSearchPriority(person, query) {
  const names = [person.name, person.id].filter(Boolean).map((value) => value.toLocaleLowerCase())
  const aliases = (person.aliases ?? []).map((value) => value.toLocaleLowerCase())
  if (names.includes(query)) return 0
  if (names.some((name) => name.startsWith(query))) return 1
  if (aliases.includes(query)) return 2
  if (aliases.some((alias) => alias.startsWith(query))) return 3
  return 4
}

function getConnections(personId, typeFilter, relationships, peopleById) {
  const byPerson = new Map()

  for (const relation of relationships) {
    const isSource = relation.source === personId
    const otherId = isSource ? relation.target : relation.source
    if ((!isSource && relation.target !== personId) || !peopleById.has(otherId)) continue
    if (typeFilter !== '全部' && relation.type !== typeFilter) continue

    const current = byPerson.get(otherId) ?? { person: peopleById.get(otherId), relations: [] }
    current.relations.push(relation)
    byPerson.set(otherId, current)
  }

  return [...byPerson.values()]
    .map((connection) => ({
      ...connection,
      importance: connection.relations.reduce(
        (sum, relation) => sum + (relation.weight ?? 1),
        0,
      ),
      typeCount: new Set(connection.relations.map((relation) => relation.type)).size,
    }))
    .sort(
      (a, b) =>
        b.importance - a.importance ||
        b.typeCount - a.typeCount ||
        getName(a.person).localeCompare(getName(b.person), 'zh-CN'),
    )
}

function getPersonGroups(personId, groups) {
  return groups
    .filter((group) => group.members?.some((member) => (member.id ?? member) === personId))
    .map((group) => group.name)
}

function App() {
  const [catalog, setCatalog] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [selectedId, setSelectedId] = useState('宋江')
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('全部')
  const [showAll, setShowAll] = useState(false)
  const [activeRelation, setActiveRelation] = useState(null)
  const [isPanning, setIsPanning] = useState(false)
  const panTimer = useRef(null)

  useEffect(() => {
    let active = true
    loadRelationshipData()
      .then((data) => {
        if (active) setCatalog(data)
      })
      .catch((error) => {
        if (active) setLoadError(error)
      })
    return () => {
      active = false
    }
  }, [])

  const { groups, people, peopleById, relationships } = catalog ?? emptyData
  const relationTypes = useMemo(
    () => [...new Set(relationships.map((relation) => relation.type))],
    [relationships],
  )
  const featuredPeople = featuredNames.map((name) => peopleById.get(name)).filter(Boolean)
  const selectedPerson = peopleById.get(selectedId)
  const connections = useMemo(
    () => getConnections(selectedId, filter, relationships, peopleById),
    [selectedId, filter, relationships, peopleById],
  )
  const visibleConnections = showAll ? connections.slice(0, 20) : connections.slice(0, 12)
  const hoveredConnection = connections.find((connection) => connection.person.id === activeRelation)
  const isCenterHovered = activeRelation === '__center__'
  const hoveredPerson = isCenterHovered ? selectedPerson : hoveredConnection?.person
  const hoveredRelationship = hoveredConnection?.relations[0]
  const hoveredEvidence = hoveredRelationship?.evidence?.[0]
  const hoveredGroups = hoveredPerson
    ? getPersonGroups(hoveredPerson.id, groups).slice(0, 2)
    : []
  const normalizedSearch = search.trim().toLocaleLowerCase()
  const searchResults = normalizedSearch
    ? people
        .filter((person) =>
          [person.name, person.id, ...(person.aliases ?? [])]
            .filter(Boolean)
            .some((value) => value.toLocaleLowerCase().includes(normalizedSearch)),
        )
        .sort((a, b) => getSearchPriority(a, normalizedSearch) - getSearchPriority(b, normalizedSearch))
        .slice(0, 7)
    : []

  function selectPerson(personId) {
    if (personId !== selectedId) {
      setIsPanning(true)
      window.clearTimeout(panTimer.current)
      panTimer.current = window.setTimeout(() => setIsPanning(false), 760)
    }
    setSelectedId(personId)
    setSearch('')
    setFilter('全部')
    setShowAll(false)
    setActiveRelation(null)
  }

  if (loadError) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#f5f2e9] px-6 text-center">
        <div>
          <h1 className="font-serif text-xl font-semibold text-[#30352e]">人物关系资料加载失败</h1>
          <p className="mt-3 max-w-md text-sm leading-7 text-[#77776c]">{loadError.message}</p>
        </div>
      </main>
    )
  }

  if (!catalog) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#f5f2e9] text-center">
        <div>
          <div className="brand-mark mx-auto"><Compass size={21} strokeWidth={1.6} /></div>
          <p className="mt-4 font-serif text-sm tracking-[0.12em] text-[#77776c]">正在翻阅水浒人物卷册…</p>
        </div>
      </main>
    )
  }

  const centerX = 500
  const centerY = 350
  const orbitX = 365
  const orbitY = 215
  const positions = visibleConnections.map((connection, index) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * index) / visibleConnections.length
    const adjustment = visibleConnections.length <= 6 ? 0.78 : 1
    return {
      ...connection,
      x: centerX + Math.cos(angle) * orbitX * adjustment,
      y: centerY + Math.sin(angle) * orbitY * adjustment,
      radius: connection.person.importance >= 3 ? 35 : 29,
    }
  })

  return (
    <div className="app-shell fixed inset-0 h-screen w-screen overflow-hidden bg-[#f5f2e9] text-[#292c26]">
    <header className="floating-brand-card border-b border-[#e7e1d5] bg-[#f9f7f1]">
        <div className="mx-auto flex max-w-[1512px] items-center justify-between px-6 py-4 sm:px-10 lg:px-14">
          <a className="flex items-center gap-3" href="#top" aria-label="水浒人物志首页">
            <span className="brand-mark"><Compass size={21} strokeWidth={1.6} /></span>
            <span className="font-serif text-[15px] font-semibold tracking-[0.12em]">水浒人物志</span>
            <span className="hidden border-l border-[#ddd5c7] pl-3 text-[11px] tracking-[0.16em] text-[#8d897d] sm:inline">
              人物关系图谱
            </span>
          </a>
        </div>
      </header>

      <main id="top" className="full-screen-main mx-auto max-w-[1512px] px-5 pb-12 pt-9 sm:px-10 sm:pt-12 lg:px-14">
        <section className="hud-row mb-8 flex flex-col justify-between gap-6 lg:mb-10 lg:flex-row lg:items-end">
          <div className="intro-card max-w-[620px]">
            <div className="mb-3 flex items-center gap-2 text-[10px] font-semibold tracking-[0.25em] text-[#a0573f]">
              <span className="h-px w-7 bg-[#b4775c]" />
              THE WATER MARGIN · 108 HEROES
            </div>
            <h1 className="font-serif text-[34px] font-semibold leading-tight tracking-[0.07em] text-[#30352e] sm:text-[42px]">
              人物<span className="text-[#a3553c]">关系</span>图谱
            </h1>
            <p className="mt-3 max-w-[550px] text-[13px] leading-7 tracking-[0.045em] text-[#77776c]">
              一张由恩义、结义与爱恨织成的江湖。点选人物，沿着原文留下的线索，读懂他们彼此牵动的命运。
            </p>
          </div>
          <div className="tools-card flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="relative w-full sm:w-[250px]">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[#89897e]" size={16} />
              <input
                aria-label="搜索人物姓名或绰号"
                className="search-input h-11 w-full rounded-md border border-[#e3ddcf] bg-[#fbfaf6] pl-10 pr-9 text-[12px] text-[#3d4138] outline-none transition focus:border-[#a96b51]"
                placeholder="搜索姓名、绰号…"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && searchResults[0]) selectPerson(searchResults[0].id)
                  if (event.key === 'Escape') setSearch('')
                }}
              />
              {search && (
                <button className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8a897e]" onClick={() => setSearch('')} aria-label="清空搜索">
                  <X size={14} />
                </button>
              )}
              {searchResults.length > 0 && (
                <div className="search-results absolute left-0 right-0 top-[calc(100%+6px)] z-30 overflow-hidden rounded-md border border-[#e3ddcf] bg-[#fbfaf6] py-1 shadow-xl">
                  {searchResults.map((person) => (
                    <button
                      key={person.id}
                      className="flex w-full items-center justify-between px-3.5 py-2.5 text-left text-[12px] hover:bg-[#f1eee5]"
                      onClick={() => selectPerson(person.id)}
                    >
                      <span className="font-medium">{getName(person)}</span>
                      <span className="max-w-[140px] truncate text-[10px] text-[#929083]">{person.aliases?.[0] ?? person.identity}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div className="flex items-center gap-1.5">
              {featuredPeople.slice(0, 5).map((person) => (
                <button
                  key={person.id}
                  onClick={() => selectPerson(person.id)}
                  className={`featured-avatar ${person.id === selectedId ? 'featured-avatar-active' : ''}`}
                  aria-label={`以${getName(person)}为中心`}
                  title={getName(person)}
                >
                  {getName(person).slice(0, 1)}
                </button>
              ))}
              <span className="ml-1 text-[10px] tracking-[0.08em] text-[#858477]">常看人物</span>
            </div>
          </div>
        </section>

        <section className="main-layout overflow-hidden rounded-lg border border-[#e4ded1] bg-[#faf9f4]">
          <div className="graph-column min-w-0">
            <div className="filter-bar flex flex-wrap items-center gap-1.5 border-b border-[#ece7dc] px-4 py-3 sm:px-6">
              <span className="mr-2 text-[10px] tracking-[0.12em] text-[#969285]">关系筛选</span>
              {['全部', ...relationTypes].map((type) => (
                <button
                  key={type}
                  onClick={() => {
                    setFilter(type)
                    setShowAll(false)
                    setActiveRelation(null)
                  }}
                  className={`filter-chip ${filter === type ? 'filter-chip-active' : ''}`}
                >
                  {type}
                </button>
              ))}
              {connections.length > 12 && (
                <button className="filter-more" onClick={() => setShowAll((value) => !value)}>
                  {showAll ? '收起' : '更多人物'}
                  <ChevronDown size={12} className={showAll ? 'rotate-180' : ''} />
                </button>
              )}
            </div>

            <div className={`graph-stage relative ${isPanning ? 'graph-is-panning' : ''}`} aria-label={`${getName(selectedPerson)}的人物关系图`}>
              {connections.length === 0 ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center px-8 text-center">
                  <Network size={27} className="mb-3 text-[#b7ae9d]" strokeWidth={1.3} />
                  <p className="font-serif text-[16px] text-[#53554c]">尚无此类关系记录</p>
                  <p className="mt-2 max-w-[260px] text-[11px] leading-6 text-[#929083]">试试切换关系筛选，或搜索另一位人物，继续追寻原文线索。</p>
                </div>
              ) : (
                <>
                  <svg className="graph-lines absolute inset-0 h-full w-full" viewBox="0 0 1000 700" preserveAspectRatio="none" aria-hidden="true">
                    <defs>
                      <radialGradient id="centerHalo">
                        <stop offset="0%" stopColor="#c6a46e" stopOpacity=".18" />
                        <stop offset="100%" stopColor="#c6a46e" stopOpacity="0" />
                      </radialGradient>
                    </defs>
                    <circle cx={centerX} cy={centerY} r="155" fill="url(#centerHalo)" />
                    <circle className="orbit orbit-one" cx={centerX} cy={centerY} r="196" fill="none" stroke="#34312b" strokeWidth="1" strokeDasharray="2 7" />
                    <circle className="orbit orbit-two" cx={centerX} cy={centerY} r="287" fill="none" stroke="#272a29" strokeWidth="1" strokeDasharray="2 9" />
                    {positions.map((node) => {
                      const relation = node.relations[0]
                      const lineColor = relationStyles[relation.type] ?? relationStyles.其他
                      const active = activeRelation === node.person.id
                      return (
                        <g key={`line-${node.person.id}`}>
                          <line
                            x1={centerX}
                            y1={centerY}
                            x2={node.x}
                            y2={node.y}
                            stroke={lineColor}
                            strokeWidth={active ? 2 : 1.15}
                            strokeOpacity={active ? 0.86 : 0.34}
                            strokeDasharray={relation.type === '敌对' || relation.type === '杀害' ? '4 5' : 'none'}
                          />
                          <circle cx={(centerX + node.x) / 2} cy={(centerY + node.y) / 2} r="2.1" fill={lineColor} opacity={active ? 0.85 : 0.5} />
                        </g>
                      )
                    })}
                  </svg>

                  <button
                    className="graph-node center-node absolute z-10 flex flex-col items-center justify-center rounded-full text-center"
                    style={{ left: `${centerX / 10}%`, top: `${(centerY / 7)}%` }}
                    onClick={() => setActiveRelation(null)}
                    onMouseEnter={() => setActiveRelation('__center__')}
                    onMouseLeave={() => setActiveRelation(null)}
                    onFocus={() => setActiveRelation('__center__')}
                    onBlur={() => setActiveRelation(null)}
                    aria-label={`${getName(selectedPerson)}，当前中心人物`}
                  >
                    <span key={selectedId} className="center-character flex flex-col items-center">
                      <span className="center-seal mb-1 flex items-center justify-center rounded-full">
                        <span>{selectedPerson?.nickname?.slice(0, 1) || '義'}</span>
                      </span>
                      <span className="font-serif text-[17px] font-semibold tracking-[0.12em]">{getName(selectedPerson)}</span>
                      <span className="mt-1 max-w-[135px] truncate text-[9px] tracking-[0.1em] text-[#e2d9c8]">
                        {selectedPerson?.nickname || '梁山好汉'}
                      </span>
                    </span>
                  </button>

                  {positions.map((node, index) => {
                    const relation = node.relations[0]
                    const color = relationStyles[relation.type] ?? relationStyles.其他
                    const isActive = activeRelation === node.person.id
                    return (
                      <button
                        key={node.person.id}
                        className={`graph-node peripheral-node absolute z-10 flex flex-col items-center ${isActive ? 'peripheral-node-active' : ''}`}
                        style={{
                          left: `${node.x / 10}%`,
                          top: `${(node.y / 7)}%`,
                          '--node-color': color,
                          '--node-delay': `${index * 35}ms`,
                        }}
                        onClick={() => selectPerson(node.person.id)}
                        onMouseEnter={() => setActiveRelation(node.person.id)}
                        onMouseLeave={() => setActiveRelation(null)}
                        onFocus={() => setActiveRelation(node.person.id)}
                        onBlur={() => setActiveRelation(null)}
                        aria-label={`切换到${getName(node.person)}，${node.relations.length}种关系`}
                        title={`${getName(node.person)} · ${relationLabel(relation, selectedId)}`}
                      >
                        <span
                          className={`node-avatar flex items-center justify-center rounded-full font-serif ${node.person.importance >= 3 ? 'node-avatar-important' : ''}`}
                          style={{ width: node.radius * 2, height: node.radius * 2 }}
                        >
                          <span>{getName(node.person).slice(0, 1)}</span>
                        </span>
                        <span className="node-name mt-1.5 max-w-[92px] truncate font-serif text-[11px] font-medium">
                          {getName(node.person)}
                        </span>
                        <span className="node-relation mt-0.5 max-w-[108px] truncate text-[9px]">
                          {relationLabel(relation, selectedId)}
                          {node.relations.length > 1 ? ` · ${node.relations.length}` : ''}
                        </span>
                      </button>
                    )
                  })}
                </>
              )}

              <div className="graph-legend absolute bottom-4 left-4 z-10 flex max-w-[70%] flex-wrap gap-x-3 gap-y-1.5 sm:bottom-6 sm:left-6">
                {['结义', '恩义', '亲属', '敌对'].map((type) => (
                  <span key={type} className="flex items-center gap-1.5 text-[9px] text-[#888679]">
                    <i className="h-[2px] w-3 rounded-full" style={{ backgroundColor: relationStyles[type] }} />
                    {type}
                  </span>
                ))}
              </div>

              {hoveredPerson && (
                <aside className="node-detail-card" aria-live="polite">
                  <div className="node-detail-heading">
                    <span className="node-detail-monogram">{getName(hoveredPerson).slice(0, 1)}</span>
                    <div className="min-w-0 flex-1">
                      <p className="node-detail-kicker">
                        {isCenterHovered ? 'CURRENT CHARACTER' : `${hoveredRelationship?.type ?? '人物关系'} · ${relationLabel(hoveredRelationship, selectedId)}`}
                      </p>
                      <h2 className="truncate font-serif text-[19px] font-semibold">{getName(hoveredPerson)}</h2>
                    </div>
                    {hoveredPerson.rank && <span className="node-detail-rank">第{hoveredPerson.rank}</span>}
                  </div>
                  {hoveredPerson.nickname && (
                    <p className="node-detail-nickname">「{hoveredPerson.nickname}」{hoveredPerson.star ? ` · ${hoveredPerson.star}` : ''}</p>
                  )}
                  <p className="node-detail-identity">{hoveredPerson.identity || '原文中登场的人物。'}</p>
                  {(hoveredPerson.aliases?.length > 0 || hoveredGroups.length > 0) && (
                    <div className="node-detail-tags">
                      {(hoveredPerson.aliases ?? []).slice(0, 3).map((alias) => (
                        <span className="profile-tag" key={alias}>{alias}</span>
                      ))}
                      {hoveredGroups.map((group) => (
                        <span className="profile-tag profile-tag-group" key={group}>{group}</span>
                      ))}
                    </div>
                  )}
                  {hoveredEvidence && (
                    <blockquote className="node-detail-quote">
                      <span>{hoveredEvidence.quote}</span>
                      {hoveredEvidence.chapter && <cite>— 第{Number(hoveredEvidence.chapter)}回</cite>}
                    </blockquote>
                  )}
                  {!isCenterHovered && (
                    <p className="node-detail-hint">点击人物，将其置于关系图中心</p>
                  )}
                </aside>
              )}
            </div>

          </div>

        </section>

      </main>
    </div>
  )
}

export default App
