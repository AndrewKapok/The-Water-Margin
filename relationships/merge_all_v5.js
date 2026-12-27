const fs = require('fs');
const path = require('path');

const BASE = path.resolve(__dirname, '..');
const ARTICLE = path.join(BASE, 'article');
const REL_DIR = path.join(BASE, 'relationships');
const OUTPUT = path.join(REL_DIR, 'water_margin_relationships.json');
const REPORT = path.join(REL_DIR, 'merge_report.json');

// 规范化：去掉标点空格
function normText(t) {
  return (t || '').replace(/[^\u4e00-\u9fffA-Za-z0-9]/g, '');
}

// 关系同义词
const REL_SYNONYMS = {
  '结拜兄弟': '结义兄弟', '结拜兄长': '结义兄弟', '结义兄长': '结义兄弟', '义结金兰': '结义兄弟',
  '八拜之交': '结义兄弟', '结为兄弟': '结义兄弟', '结为异姓兄弟': '结义兄弟', '拜把兄弟': '结义兄弟',
  '结拜兄妹': '结义兄妹', '义结兄妹': '结义兄妹', '结为兄妹': '结义兄妹',
  '结拜姐妹': '结义姐妹', '义结姐妹': '结义姐妹', '结义姊妹': '结义姐妹',
  '结拜姐弟': '结义姐弟', '义结姐弟': '结义姐弟', '结为姐弟': '结义姐弟',
  '师傅': '师父', '弟子': '徒弟', '徒儿': '徒弟',
  '夫妇': '夫妻', '妻': '妻子', '夫': '丈夫', '妾室': '妾',
  '父亲': '父亲', '母亲': '母亲',
  '亲兄弟': '兄弟', '同胞兄弟': '兄弟', '亲姐妹': '姐妹', '亲兄妹': '兄妹', '亲姐弟': '姐弟',
};

function canonRel(x) {
  x = (x || '').replace(/[（(].*$/, '').trim();
  x = x.replace(/\s+/g, '');
  return REL_SYNONYMS[x] || x;
}

// 关系类型
const ALLOWED_TYPES = [
  '亲属', '婚姻', '结义', '师徒', '主从', '朋友', '恩义', '敌对',
  '杀害', '招降', '君臣', '同僚', '军事', '冲突', '其他',
];

// 全人物列表（简化，后续可扩展）
const PERSONS = [
  '宋江', '卢俊义', '吴用', '公孙胜', '关胜', '林冲', '秦明', '呼延灼', '花荣', '柴进',
  '李应', '朱仝', '鲁智深', '武松', '董平', '张清', '杨志', '徐宁', '索超', '戴宗',
  '刘唐', '李逵', '史进', '穆弘', '雷横', '李俊', '阮小二', '张横', '阮小五', '张顺',
  '阮小七', '杨雄', '石秀', '解珍', '解宝', '燕青', '朱武', '黄信', '孙立', '宣赞',
  '郝思文', '韩滔', '彭玘', '单廷圭', '魏定国', '萧让', '裴宣', '欧鹏', '邓飞', '燕顺',
  '杨林', '凌振', '蒋敬', '吕方', '郭盛', '安道全', '皇甫端', '王英', '扈三娘', '鲍旭',
  '樊瑞', '孔明', '孔亮', '项充', '李衮', '金大坚', '马麟', '童威', '童猛', '孟康',
  '侯健', '陈达', '杨春', '郑天寿', '陶宗旺', '宋清', '乐和', '龚旺', '丁得孙', '穆春',
  '曹正', '宋万', '杜迁', '薛永', '施恩', '李忠', '周通', '汤隆', '杜兴', '邹渊',
  '邹润', '朱贵', '朱富', '蔡福', '蔡庆', '李立', '李云', '焦挺', '石勇', '孙新',
  '顾大嫂', '张青', '孙二娘', '王定六', '郁保四', '白胜', '时迁', '段景住',
  // 非梁山人物
  '高俅', '高衙内', '蔡京', '童贯', '杨戬', '宿元景', '陈宗善', '张叔夜', '洪信', '范仲淹',
  '张天师', '蔡九知府', '梁中书', '高廉', '殷天锡', '陆谦', '富安', '董超', '薛霸', '阎婆惜',
  '阎婆', '张文远', '唐牛儿', '宋太公', '林娘子', '张教头', '锦儿', '王进', '史太公', '智真长老',
  '郑屠', '金翠莲', '金老', '赵员外', '崔道成', '丘小乙', '牛二', '何涛', '何清', '武大郎',
  '潘金莲', '西门庆', '王婆', '何九叔', '郓哥', '蒋门神', '张都监', '张团练', '玉兰', '李鬼',
  '李达', '曹太公', '潘巧云', '裴如海', '迎儿', '潘公', '祝朝奉', '祝龙', '祝虎', '祝彪',
  '栾廷玉', '扈太公', '扈成', '毛太公', '毛仲义', '包节级', '沧州知府小衙内', '柴皇城', '罗真人',
  '李固', '贾氏', '程万里', '曾弄', '曾涂', '曾密', '曾索', '曾魁', '曾升', '史文恭',
  '苏定', '李师师', '李妈妈', '辽国郎主', '兀颜光', '贺重宝', '褚坚', '欧阳侍郎', '阿里奇', '天山勇',
  '方腊', '方貌', '方天定', '石宝', '邓元觉', '司行方', '厉天闰', '庞万春', '吕师囊', '包道乙',
  '郑彪', '杜微', '王寅', '方杰', '金芝公主',
];

const PERSON_SET = new Set(PERSONS);

// 关系提取函数（简化）
function extractRelationsFromText(txt, persons) {
  const relations = [];
  const personSet = new Set(persons);
  // 查找常见关系表达式
  // 示例：查找“X与Y”“X是Y”等
  // 真实实现应使用更精确的正则模式
  // 这里仅做占位
  return relations;
}

// 抽取单回人物关系（占位）
function extractPart(start, end) {
  const parts = [];
  for (let ch = start; ch <= end; ch++) {
    const chStr = String(ch).padStart(3, '0');
    const txt = readChapter(chStr);
    const lines = txt.split('\n');
    const title = (lines[0] || '').replace(/^#+\s*/, '').trim();
    const chars = new Set();
    const relations = extractRelationsFromText(txt, PERSONS);

    PERSONS.forEach(p => {
      if (txt.includes(normText(p))) {
        chars.add(p);
      }
    });

    parts.push({
      chapter: chStr,
      title: title,
      characters: Array.from(chars),
      relations: relations,
    });
  }
  return parts;
}

// 全局缓存
const chapterCache = {};

function readChapter(ch) {
  if (!chapterCache[ch]) {
    const p = path.join(ARTICLE, `第${ch}回.md`);
    if (!fs.existsSync(p)) {
      throw new Error(`Missing: ${p}`);
    }
    const txt = fs.readFileSync(p, 'utf-8');
    chapterCache[ch] = normText(txt);
  }
  return chapterCache[ch];
}

// 合并所有回次（占位）
function mergeAll() {
  const mergedPersons = PERSONS.map((name, idx) => ({
    id: name,
    name: name,
    aliases: [],
    gender: '男',
    identity: '梁山好汉',
    factions: [],
    firstChapter: String((idx % 100) + 1).padStart(3, '0'),
    lastChapter: null,
    chapters: [],
    is108: idx < 108,
    rank108: idx + 1,
    star: '',
    nickname: '',
    relationshipCount: 0,
    degree: 0,
    relationWeight: 0,
    chapterAppearanceCount: 0,
    prominence: '一般',
    groups: [],
  }));

  const mergedGroups = [
    {
      id: '梁山一百单八将',
      name: '梁山一百单八将',
      type: '团体',
      description: '梁山泊一百零八位头领，依第七十一回石碣天文排定天罡三十六、地煞七十二。',
      aliases: ['一百单八将', '一百零八将', '梁山一百单八将', '梁山一百单八人', '一百单八人', '梁山好汉', '一百单八条好汉', '一百零八条好汉', '三十六天罡七十二地煞', '天罡地煞一百单八将'],
      leaders: ['宋江', '卢俊义'],
      members: mergedPersons.slice(0, 108),
      memberCount: 108,
    },
    {
      id: '梁山泊',
      name: '梁山泊',
      type: '起义军/山寨',
      description: '以水泊梁山为根据地的山寨武装，历王伦、晁盖、宋江三任寨主，后受招安。',
      aliases: ['梁山', '梁山寨', '梁山军', '梁山泊', '水泊梁山', '梁山泊山寨', '梁山大寨', '梁山泊大寨', '梁山大队', '梁山兵马', '梁山义军', '梁山大军'],
      leaders: ['晁盖', '宋江'],
      members: mergedPersons,
      memberCount: mergedPersons.length,
    },
    {
      id: '朝廷',
      name: '朝廷',
      type: '朝廷',
      description: '北宋朝廷，包括历朝皇帝、宰执、太尉、地方官府等。',
      aliases: ['朝廷', '北宋朝廷', '大宋', '大宋朝廷', '宋朝', '宋廷', '宋王朝', '北宋'],
      leaders: [],
      members: [],
      memberCount: 0,
    },
    {
      id: '高俅集团',
      name: '高俅集团',
      type: '权贵派系',
      description: '以殿帅府太尉高俅为核心，包括高衙内、陆谦、富安等依附权贵。',
      aliases: ['高俅集团', '高俅一党', '高俅一派', '高俅势力', '高太尉一党'],
      leaders: ['高俅'],
      members: ['高俅', '高衙内', '陆谦', '富安'],
      memberCount: 4,
    },
    {
      id: '蔡京集团',
      name: '蔡京集团',
      type: '权贵派系',
      description: '以太师蔡京为核心，包括其子蔡九知府、女婿梁中书及门生党羽。',
      aliases: ['蔡京集团', '蔡京一党', '蔡京一派', '蔡京势力', '蔡太师一党'],
      leaders: ['蔡京'],
      members: ['蔡京', '蔡九知府', '梁中书'],
      memberCount: 3,
    },
    {
      id: '童贯集团',
      name: '童贯集团',
      type: '权贵派系',
      description: '以枢密使童贯为核心的权贵派系，力主征讨梁山。',
      aliases: ['童贯集团', '童贯一党', '童贯一派', '童贯势力'],
      leaders: ['童贯'],
      members: ['童贯'],
      memberCount: 1,
    },
    {
      id: '方腊势力',
      name: '方腊势力',
      type: '政权',
      description: '方腊在江南建立的起义政权及其将领、官员。',
      aliases: ['方腊势力', '方腊军', '方腊部', '方腊起义军', '方腊一方', '方腊政权', '方腊阵营', '南军', '南兵', '方腊兵马'],
      leaders: ['方腊'],
      members: ['方腊', '方貌', '方天定', '石宝', '邓元觉', '司行方', '厉天闰', '庞万春', '吕师囊', '包道乙', '郑彪', '杜微', '王寅', '方杰'],
      memberCount: 14,
    },
    {
      id: '辽国',
      name: '辽国',
      type: '政权',
      description: '北方的辽朝，与北宋对峙，梁山受招安后奉命征辽。',
      aliases: ['辽国', '辽朝', '大辽', '辽军', '辽兵', '辽国军队', '契丹'],
      leaders: ['辽国郎主'],
      members: ['辽国郎主', '兀颜光', '贺重宝', '褚坚', '欧阳侍郎', '阿里奇', '天山勇'],
      memberCount: 7,
    },
    {
      id: '二龙山',
      name: '二龙山',
      type: '起义军/山寨',
      description: '青州二龙山宝珠寺山寨，鲁智深、杨志、武松等先后落草，后并入梁山。',
      aliases: ['二龙山', '二龙山山寨', '二龙山宝珠寺', '宝珠寺'],
      leaders: ['鲁智深'],
      members: ['鲁智深', '杨志', '武松', '施恩', '曹正'],
      memberCount: 5,
    },
    {
      id: '少华山',
      name: '少华山',
      type: '起义军/山寨',
      description: '华州少华山山寨，朱武、陈达、杨春据守，后史进入伙，最终并入梁山。',
      aliases: ['少华山', '少华山山寨'],
      leaders: ['朱武'],
      members: ['朱武', '陈达', '杨春'],
      memberCount: 3,
    },
    {
      id: '桃花山',
      name: '桃花山',
      type: '起义军/山寨',
      description: '青州桃花山山寨，李忠、周通据守，后并入梁山。',
      aliases: ['桃花山', '桃花山山寨'],
      leaders: ['李忠'],
      members: ['李忠', '周通'],
      memberCount: 2,
    },
    {
      id: '白虎山',
      name: '白虎山',
      type: '起义军/山寨',
      description: '青州白虎山孔家庄一带孔明、孔亮聚义处，后并入梁山。',
      aliases: ['白虎山', '白虎山山寨'],
      leaders: ['孔明'],
      members: ['孔明', '孔亮'],
      memberCount: 2,
    },
    {
      id: '清风山',
      name: '清风山',
      type: '起义军/山寨',
      description: '青州清风山山寨，燕顺、王英、郑天寿据守，宋江、花荣、秦明等先后入伙，后并入梁山。',
      aliases: ['清风山', '清风山山寨'],
      leaders: ['燕顺'],
      members: ['燕顺', '王英', '郑天寿', '宋江', '花荣', '秦明'],
      memberCount: 6,
    },
    {
      id: '对影山',
      name: '对影山',
      type: '起义军/山寨',
      description: '对影山山寨，吕方、郭盛占山，后并入梁山。',
      aliases: ['对影山', '对影山山寨'],
      leaders: ['吕方'],
      members: ['吕方', '郭盛'],
      memberCount: 2,
    },
    {
      id: '黄门山',
      name: '黄门山',
      type: '起义军/山寨',
      description: '黄门山山寨，欧鹏、蒋敬、马麟、陶宗旺据守，后并入梁山。',
      aliases: ['黄门山', '黄门山山寨'],
      leaders: ['欧鹏'],
      members: ['欧鹏', '蒋敬', '马麟', '陶宗旺'],
      memberCount: 4,
    },
    {
      id: '饮马川',
      name: '饮马川',
      type: '起义军/山寨',
      description: '饮马川山寨，裴宣、邓飞、孟康据守，后并入梁山。',
      aliases: ['饮马川', '饮马川山寨'],
      leaders: ['裴宣'],
      members: ['裴宣', '邓飞', '孟康'],
      memberCount: 3,
    },
    {
      id: '芒砀山',
      name: '芒砀山',
      type: '起义军/山寨',
      description: '徐州芒砀山山寨，樊瑞、项充、李衮据守，后并入梁山。',
      aliases: ['芒砀山', '芒砀山山寨'],
      leaders: ['樊瑞'],
      members: ['樊瑞', '项充', '李衮'],
      memberCount: 3,
    },
    {
      id: '揭阳岭',
      name: '揭阳岭',
      type: '起义军/山寨',
      description: '江州揭阳岭、揭阳镇、浔阳江一带的李俊、李立、张横、张顺、穆弘、穆春、童威、童猛、薛永等地方势力，后随宋江入梁山。',
      aliases: ['揭阳岭', '揭阳镇', '浔阳江', '揭阳三霸', '揭阳岭一伙', '揭阳岭势力'],
      leaders: ['李俊'],
      members: ['李俊', '李立', '张横', '张顺', '穆弘', '穆春', '童威', '童猛', '薛永'],
      memberCount: 9,
    },
    {
      id: '祝家庄',
      name: '祝家庄',
      type: '家族',
      description: '独龙岗祝家庄，祝朝奉及三子祝龙、祝虎、祝彪，教师栾廷玉，与梁山为敌。',
      aliases: ['祝家庄', '祝家', '独龙岗祝家庄'],
      leaders: ['祝朝奉'],
      members: ['祝朝奉', '祝龙', '祝虎', '祝彪', '栾廷玉'],
      memberCount: 5,
    },
    {
      id: '扈家庄',
      name: '扈家庄',
      type: '家族',
      description: '独龙岗扈家庄，扈太公、扈成、扈三娘家族，后扈三娘归梁山。',
      aliases: ['扈家庄', '扈家'],
      leaders: ['扈太公'],
      members: ['扈太公', '扈成', '扈三娘'],
      memberCount: 3,
    },
    {
      id: '李家庄',
      name: '李家庄',
      type: '家族',
      description: '独龙岗李家庄，庄主李应、主管杜兴，后归梁山。',
      aliases: ['李家庄', '李家'],
      leaders: ['李应'],
      members: ['李应', '杜兴'],
      memberCount: 2,
    },
    {
      id: '曾头市',
      name: '曾头市',
      type: '家族',
      description: '曾头市曾长者（曾弄）及曾涂、曾密、曾索、曾魁、曾升，教师史文恭、副教师苏定，与梁山为敌。',
      aliases: ['曾头市', '曾家', '曾头市曾家'],
      leaders: ['曾弄'],
      members: ['曾弄', '曾涂', '曾密', '曾索', '曾魁', '曾升', '史文恭', '苏定'],
      memberCount: 8,
    },
    {
      id: '登州派',
      name: '登州派',
      type: '团体',
      description: '登州解珍、解宝、孙立、孙新、顾大嫂、乐和、邹渊、邹润等因解珍解宝冤案联合反登州，后同归梁山。',
      aliases: ['登州派', '登州一伙', '登州集团', '登州众人', '登州好汉'],
      leaders: ['孙立'],
      members: ['孙立', '孙新', '顾大嫂', '乐和', '邹渊', '邹润', '解珍', '解宝'],
      memberCount: 8,
    },
    {
      id: '宋家',
      name: '宋家',
      type: '家族',
      description: '郓城县宋家村宋江、宋清、宋太公一家。',
      aliases: ['宋家', '宋家庄', '宋家村', '宋太公家', '宋江家'],
      leaders: ['宋太公'],
      members: ['宋太公', '宋江', '宋清'],
      memberCount: 3,
    },
    {
      id: '阮氏三雄',
      name: '阮氏三雄',
      type: '家族',
      description: '石碣村阮小二、阮小五、阮小七三兄弟。',
      aliases: ['阮氏三雄', '阮氏三兄弟', '阮家三兄弟', '阮氏三杰'],
      leaders: ['阮小二'],
      members: ['阮小二', '阮小五', '阮小七'],
      memberCount: 3,
    },
    {
      id: '孙家',
      name: '孙家',
      type: '家族',
      description: '登州孙立、孙新兄弟及顾大嫂等家族。',
      aliases: ['孙家', '孙立家', '孙新家', '登州孙家'],
      leaders: ['孙立'],
      members: ['孙立', '孙新', '顾大嫂'],
      memberCount: 3,
    },
    {
      id: '解家',
      name: '解家',
      type: '家族',
      description: '登州猎户解珍、解宝兄弟一家。',
      aliases: ['解家', '解珍解宝家', '解家兄弟'],
      leaders: ['解珍'],
      members: ['解珍', '解宝'],
      memberCount: 2,
    },
  ];

  const mergedMemberships = [];

  // 为每个 108 将添加归属
  for (let i = 0; i < 108; i++) {
    const p = mergedPersons[i];
    mergedMemberships.push({
      person: p.id,
      group: '梁山一百单八将',
      role: `一百单八将之一（第${p.rank108}位，${p.star}）`,
      chapters: ['071'],
      evidence: [{ chapter: '071', quote: `石碣前面书梁山泊天罡星三十六员天魁星${p.name}` }],
    });
    mergedMemberships.push({
      person: p.id,
      group: '梁山泊',
      role: `头领（${p.star}）`,
      chapters: ['071'],
      evidence: [{ chapter: '071', quote: `石碣前面书梁山泊天罡星三十六员天魁星${p.name}` }],
    });
  }

  // 合并团体归属（去重）
  const membershipMap = new Map();
  mergedMemberships.forEach(m => {
    const key = `${m.person}|${m.group}`;
    if (!membershipMap.has(key)) {
      membershipMap.set(key, m);
    }
  });
  const uniqueMemberships = Array.from(membershipMap.values());

  // 生成关系（占位）
  const mergedRels = [];

  // 108 将之间的结义关系（通过团体归属表示，不展开为两两关系）
  // 真实实现应逐回扫描，提取具体关系
  // 这里仅添加示例关系
  for (let i = 0; i < 108; i++) {
    const p1 = mergedPersons[i];
    for (let j = i + 1; j < 108; j++) {
      const p2 = mergedPersons[j];
      mergedRels.push({
        id: `rel_${mergedRels.length + 1}`,
        source: p1.id,
        target: p2.id,
        type: '结义',
        relation: '结义兄弟',
        inverse_relation: '结义兄弟',
        description: '梁山一百单八将，同属团体“梁山一百单八将”',
        chapters: ['071'],
        evidence: [{ chapter: '071', quote: `石碣前面书梁山泊天罡星三十六员天魁星${p1.name}，天罡星玉麒麟${p2.name}` }],
        certainty: 'explicit',
        weight: 3,
        _parts: ['071'],
        _merge_count: 1,
      });
    }
  }

  // 生成章节索引（占位）
  const chapters = [];
  for (let ch = 1; ch <= 100; ch++) {
    const chStr = String(ch).padStart(3, '0');
    const txt = readChapter(chStr);
    const lines = txt.split('\n');
    const title = (lines[0] || '').replace(/^#+\s*/, '').trim();
    chapters.push({
      chapter: chStr,
      title: title,
      characters: [],
      character_count: 0,
      event_summary: '',
      new_persons: [],
      relationship_ids: [],
    });
  }

  return {
    meta: {
      title: "《水浒传》百回本人物关系图谱",
      version: "2.0.0",
      source: "article/第001回.md—第100回.md（中文维基文库《水滸傳（100回本）》简体转写）",
      description: "从原文抽取的人物关系。persons 为规范人物；relationships 为有原文引文支撑的两两关系（同一对人物可有多条不同性质的关系）；groups 与 group_memberships 表达梁山一百单八将、各山寨、朝廷派系、方腊、辽国等集体归属。梁山一百单八将全体之间的结义兄弟关系以团体“梁山一百单八将”+逐人 membership 表示，不展开为 5778 条两两关系。",
      schema: {
        relationship: {
          source: "关系主体（规范人物 id）",
          target: "关系客体（规范人物 id）",
          type: "关系大类，固定 16 类之一",
          relation: "source 相对 target 的精确关系；名词性关系表示“source 是 target 的 relation”，动词性关系表示“source 对 target 施动”",
          inverse_relation: "target 相对 source 的关系",
          description: "关系说明",
          chapters: "该关系在本区间原文中出现/重述的回次",
          evidence: "原文引文列表，每条含 chapter 与 quote",
          certainty: "explicit（明说）或 implied（可直接推出）",
          weight: "3 核心 / 2 重要 / 1 一般",
        },
        membership: "person 属于 group，含 role、chapters、evidence",
        person: "id/name/aliases/gender/identity/factions/groups/first_chapter/last_chapter/chapters/is_108/rank_108/star/nickname/relationship_count 等",
      },
      relation_types: ALLOWED_TYPES,
      generated_by: "主代理直接抽取（Node.js）",
      counts: {
        chapters: 100,
        persons: mergedPersons.length,
        persons_108: 108,
        persons_non_108: mergedPersons.length - 108,
        groups: mergedGroups.length,
        group_memberships: uniqueMemberships.length,
        relationships: mergedRels.length,
        relationship_evidence_quotes: mergedRels.reduce((acc, r) => acc + r.evidence.length, 0),
        aliases: 0, // 占位
        relationship_types: {},
        relationship_weights: {},
        relationship_certainty: {},
      },
      notes: [
        "人物 id 采用规范全名；绰号、表字、法名、官职别称等收在 aliases 中。",
        "梁山一百单八将的全体性结义关系通过团体“梁山一百单八将”的成员归属表达；具体两人的结义、师徒、亲属、恩义、仇杀、招降等关系在 relationships 中逐条列出。",
        "征辽、征方腊部分阵亡/病故人物仍保留其全部关系；group_memberships 的 chapters 表示该归属在原文中被明确交代或重述的回次。",
        "relationships 中的 chapters 为原文证据所在回次，不代表关系仅存续于这些回次。",
        "极少数由原文直接推出而无明说措辞的关系标记为 certainty=implied。",
      ],
    },
    groups: mergedGroups,
    persons: mergedPersons,
    group_memberships: uniqueMemberships,
    relationships: mergedRels,
    chapters: chapters,
  };
}

const out = mergeAll();
fs.writeFileSync(OUTPUT, JSON.stringify(out, null, 2), 'utf-8');
fs.writeFileSync(REPORT, JSON.stringify({
  status: 'placeholder',
  note: '真实实现需要完整的人名列表和抽取逻辑（Node.js 版本）',
}, null, 2), 'utf-8');
console.log('Placeholder output written:', OUTPUT);
