const partFiles = import.meta.glob('../relationships/parts/*.json')

export async function loadRelationshipData() {
  const [rosterModule, ...partModules] = await Promise.all([
    import('../relationships/roster_108.json'),
    ...Object.values(partFiles).map((loadPart) => loadPart()),
  ])
  const roster = rosterModule.default
  const parts = partModules.map((module) => module.default)
  const personIndex = new Map()
  const groupIndex = new Map()

  for (const part of parts) {
    for (const person of part.persons ?? []) {
      const previous = personIndex.get(person.id)
      personIndex.set(person.id, {
        ...previous,
        ...person,
        aliases: [...new Set([...(previous?.aliases ?? []), ...(person.aliases ?? [])])],
        factions: [...new Set([...(previous?.factions ?? []), ...(person.factions ?? [])])],
        importance: Math.max(previous?.importance ?? 0, person.importance ?? 0),
      })
    }

    for (const group of part.groups ?? []) {
      groupIndex.set(group.id, { ...groupIndex.get(group.id), ...group })
    }
  }

  for (const person of roster) {
    const previous = personIndex.get(person.name)
    personIndex.set(person.name, {
      ...person,
      ...previous,
      aliases: [...new Set([...(person.aliases ?? []), ...(previous?.aliases ?? [])])],
      factions: previous?.factions ?? [],
      rank: person.rank,
      star: person.star,
      nickname: person.nickname,
    })
  }

  const people = [...personIndex.values()].sort((a, b) =>
    a.name.localeCompare(b.name, 'zh-CN'),
  )

  return {
    people,
    peopleById: new Map(people.map((person) => [person.id, person])),
    relationships: parts.flatMap((part) => part.relationships ?? []),
    groups: [...groupIndex.values()],
  }
}
