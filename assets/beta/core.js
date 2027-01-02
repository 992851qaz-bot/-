/* 自動產生：node tools/build_beta_core.mjs。內容逐字取自 old1.html，請勿手改。 */
function safeFixed(val, digits = 1) {
            const n = parseFloat(val);
            return isNaN(n) ? "0.0" : n.toFixed(digits);
        }
function safeSplit(str, delimiter = '-') {
            return String(str || "").split(delimiter);
        }
const DEFAULT_GAS_URL = "https://script.google.com/macros/s/AKfycbw5BkhqUoY4tgag9p64dwEHT7RNoRJXbmccHw8mFmcujnNOUEcaOGoKHF29p74oS8gr/exec?token=WW_ZH_DATABASE_SECURE_TOKEN_2026";
const DEFAULT_OFFLINE_API_URL = "https://script.google.com/macros/s/AKfycbw1wXrNC47znoLpGN6qBEATjlmE6UWgYtjs9KfU5MIpF9feqlsf3Z25bPkGJcLgzuZz/exec";
const ALLOWED_DOMAIN = "https://wutheringwaves-dc.kurogames-global.com/back/";
const SUB_ALIAS_MAP = { "生命": "生命", "生命值": "生命", "生命固定": "生命", "生命百分比": "生命百分比", "生命%": "生命百分比", "攻擊": "攻擊", "攻擊力": "攻擊", "攻擊固定": "攻擊", "攻擊百分比": "攻擊百分比", "攻擊%": "攻擊百分比", "防禦": "防禦", "防御": "防禦", "防禦力": "防禦", "防御力": "防禦", "防禦百分比": "防禦百分比", "防禦%": "防禦百分比", "防御百分比": "防禦百分比", "暴擊": "暴擊", "爆擊": "暴擊", "暴擎": "暴擊", "暴擊傷害": "暴擊傷害", "爆擊傷害": "暴擊傷害", "暴傷": "暴擊傷害", "爆擊率": "暴擊", "共鳴效率": "共鳴效率", "效率": "共鳴效率", "普攻傷害加成": "普攻傷害加成", "普攻": "普攻傷害加成", "重擊傷害加成": "重擊傷害加成", "重擊": "重擊傷害加成", "共鳴技能傷害加成": "共鳴技能傷害加成", "共鳴技能": "共鳴技能傷害加成", "技能": "共鳴技能傷害加成", "E技能": "共鳴技能傷害加成", "共鳴解放傷害加成": "共鳴解放傷害加成", "共鳴解放": "共鳴解放傷害加成", "大招": "共鳴解放傷害加成", "解放": "共鳴解放傷害加成" };
const ROLE_EN_MAP = { "Jinhsi": "今汐", "Jiyan": "忌炎", "Changli": "長離", "Zhezhi": "折枝", "Yinlin": "吟霖", "Xiangli Yao": "相里要", "Camellya": "椿", "Shorekeeper": "守岸人", "Encore": "安可", "Calcharo": "卡卡羅", "Verina": "維里奈", "Lingyang": "凌陽", "Jianxin": "鑒心", "Rover": "漂泊者", "Rover (K)": "漂泊者暗", "Rover (M)": "漂泊者光", "Rover (F)": "漂泊者風", "Havoc Rover": "漂泊者(湮滅)", "Spectro Rover": "漂泊者(衍射)", "Sanhua": "散華", "Danjin": "丹瑾", "Mortefi": "莫特斐", "Baizhi": "白芷", "Chixia": "熾霞", "Yangyang": "秧秧", "Yuanwu": "淵武", "Taoqi": "桃祈", "Aalto": "秋水", "Brant": "布蘭特", "Youhu": "釉瑚", "Lumi": "燈燈", "Carlotta": "珂萊塔", "Roccia": "洛可可", "Phoebe": "菲比", "Cantarella": "坎特雷拉", "Zani": "贊妮", "Ciaccona": "夏空", "Cartethyia": "卡提希婭", "Lupa": "露帕", "Phrolova": "弗洛洛", "Augusta": "奧古斯塔", "Iuno": "尤諾", "Galbrena": "嘉貝莉娜", "Qiuyuan": "仇遠", "Chisa": "千咲", "Buling": "卜靈", "Lynae": "琳奈", "Mornye": "莫寧", "Aemeath": "愛彌斯", "Luuk Herssen": "陸赫斯", "Sigrika": "西格莉卡", "Hiyuki": "緋雪", "Denia": "達妮婭" };
const ROLE_ZH_TO_EN = Object.fromEntries(Object.entries(ROLE_EN_MAP).map(([en, zh]) => [zh, en]));
function lookupRoleEN(zhName) {
            if (!zhName) return '';
            if (ROLE_ZH_TO_EN[zhName]) return ROLE_ZH_TO_EN[zhName];
            // Try normalizing: remove spaces/punctuation
            const norm = zhName.replace(/[\s\(\)（）·]/g, '');
            for (const [key, val] of Object.entries(ROLE_ZH_TO_EN)) {
                const kn = key.replace(/[\s\(\)（）·]/g, '');
                if (kn === norm) return val;
            }
            // Partial: key contains name or name contains key (min 2 chars)
            for (const [key, val] of Object.entries(ROLE_ZH_TO_EN)) {
                if (key.length >= 2 && (zhName.includes(key) || key.includes(zhName))) return val;
            }
            return '';
        }
const LOOKUP_ROWS = [["60", "11.6%", "580", "11.6%", "70", "14.7%", "10.5%", "21.0%", "11.6%", "11.6%", "11.6%", "11.6%", "12.4%"], ["50", "10.9%", "540", "10.9%", "60", "13.8%", "9.9%", "19.8%", "10.9%", "10.9%", "10.9%", "10.9%", "11.6%"], ["40", "10.1%", "510", "10.1%", "50", "12.8%", "9.3%", "18.6%", "10.1%", "10.1%", "10.1%", "10.1%", "10.8%"], ["30", "9.4%", "470", "9.4%", "40", "11.8%", "8.7%", "17.4%", "9.4%", "9.4%", "9.4%", "9.4%", "10.0%"], ["—", "8.6%", "430", "8.6%", "—", "10.9%", "8.1%", "16.2%", "8.6%", "8.6%", "8.6%", "8.6%", "9.2%"], ["—", "7.9%", "390", "7.9%", "—", "10.0%", "7.5%", "15.0%", "7.9%", "7.9%", "7.9%", "7.9%", "8.4%"], ["—", "7.1%", "360", "7.1%", "—", "9.0%", "6.9%", "13.8%", "7.1%", "7.1%", "7.1%", "7.1%", "7.6%"], ["—", "6.4%", "320", "6.4%", "—", "8.1%", "6.3%", "12.6%", "6.4%", "6.4%", "6.4%", "6.4%", "6.8%"]];
const STAT_MAP = { '攻擊': [0, 1], '生命': [2, 3], '防禦': [4, 5], '防御': [4, 5], '暴擊': [6], '爆擊': [6], '暴擊傷害': [7], '爆擊傷害': [7], '普攻傷害加成': [8], '普攻': [8], '重擊傷害加成': [9], '重擊': [9], '共鳴技能傷害加成': [10], '共鳴技能': [10], '技能': [10], '共鳴解放傷害加成': [11], '共鳴解除傷害加成': [11], '共鳴解放': [11], '解放': [11], '共鳴傷害': [11], '解放傷害': [11], '共鳴效率': [12], '效率': [12] };
const SUB_STAT_MAX_VALUES = { "攻擊": 60, "攻擊百分比": 11.6, "生命": 580, "生命百分比": 11.6, "防禦": 70, "防禦百分比": 14.7, "暴擊": 10.5, "暴擊傷害": 21.0, "共鳴效率": 11.6, "普攻傷害加成": 11.6, "重擊傷害加成": 11.6, "共鳴技能傷害加成": 11.6, "共鳴解放傷害加成": 12.4 };
const WEIGHT_KEYS_MAPPING = { "爆擊率": "暴擊", "爆擊傷害": "暴擊傷害", "攻擊百分比": "攻擊百分比", "攻擊": "攻擊", "生命": "生命", "生命百分比": "生命百分比", "防禦百分比": "防禦百分比", "防禦": "防禦", "共鳴效率": "共鳴效率", "普攻傷害加成": "普攻傷害加成", "重擊傷害加成": "重擊傷害加成", "共鳴技能傷害加成(E)": "共鳴技能傷害加成", "共鳴解放傷害加成(大招)": "共鳴解放傷害加成" };
const MAIN_NAME_LIST = ["暴擊傷害", "爆擊傷害", "暴擊", "爆擊", "攻擊百分比", "攻擊", "生命百分比", "生命", "防禦百分比", "防禦", "防御百分比", "防御", "共鳴效率", "治療效果加成", "冷凝傷害加成", "熱熔傷害加成", "導電傷害加成", "氣動傷害加成", "衍射傷害加成", "湮滅傷害加成", "共鳴解放傷害加成"];
const COORDS = { global: [{ id: 'role', label: '角色', x: 61, y: 15, w: 237, h: 66, textOnly: true }, { id: 'player', label: '玩家暱稱', x: 105, y: 85, w: 162, h: 24 }, { id: 'uid', label: 'UID', x: 87, y: 114, w: 125, h: 19, numeric: true }, { id: 'weapon', label: '武器名稱', x: 1604, y: 449, w: 233, h: 48, textOnly: true }], chains: [{ id: 'c1', x: 187, y: 574, w: 5, h: 4 }, { id: 'c2', x: 261, y: 574, w: 5, h: 4 }, { id: 'c3', x: 342, y: 574, w: 5, h: 4 }, { id: 'c4', x: 422, y: 574, w: 5, h: 4 }, { id: 'c5', x: 502, y: 574, w: 5, h: 4 }, { id: 'c6', x: 582, y: 574, w: 5, h: 4 }], echoes: [{ cost: { x: 337, y: 676, w: 22, h: 24 }, main1: { x: 197, y: 722, w: 179, h: 29 }, main2: { x: 65, y: 839, w: 309, h: 30 }, sub: { x: 62, y: 883, w: 315, h: 162 } }, { cost: { x: 712, y: 674, w: 21, h: 30 }, main1: { x: 590, y: 720, w: 161, h: 33 }, main2: { x: 440, y: 843, w: 310, h: 28 }, sub: { x: 439, y: 873, w: 319, h: 180 } }, { cost: { x: 1085, y: 675, w: 19, h: 26 }, main1: { x: 966, y: 715, w: 162, h: 36 }, main2: { x: 814, y: 841, w: 314, h: 36 }, sub: { x: 814, y: 880, w: 314, h: 171 } }, { cost: { x: 1459, y: 674, w: 24, h: 28 }, main1: { x: 1340, y: 718, w: 165, h: 32 }, main2: { x: 1187, y: 845, w: 322, h: 32 }, sub: { x: 1189, y: 877, w: 313, h: 171 } }, { cost: { x: 1831, y: 675, w: 26, h: 26 }, main1: { x: 1707, y: 717, w: 170, h: 38 }, main2: { x: 1558, y: 844, w: 322, h: 35 }, sub: { x: 1563, y: 880, w: 309, h: 169 } }] };
const PROXY = "https://corsproxy.io/?";
const CF_WORKER = "https://noisy-voice-fdf7.992851qaz.workers.dev/";
let g_globalData = {};
let g_chains = [];
let g_echoesData = [];
let g_weightNames = [];
let g_currentWeights = {};
let g_selectedBuildIdx = 0;
let g_suitTemplates = {};
let g_rolePositionTagFromWeights = {};
let g_rolePositionTableFromUrl = [];
let g_reanalysisCorrections = null;
let g_lastUsedProxy = "None";
let g_lang = localStorage.getItem('ww_lang') || 'zh';
const STAT_ZH_TO_EN = {
            // Main stats
            '生命百分比': 'HP%', '攻擊百分比': 'ATK%', '防禦百分比': 'DEF%',
            '共鳴效率': 'Energy Regen',
            '氣動傷害加成': 'Aero DMG', '導電傷害加成': 'Electro DMG',
            '熱熔傷害加成': 'Fusion DMG', '冷凝傷害加成': 'Glacio DMG',
            '湮滅傷害加成': 'Havoc DMG', '衍射傷害加成': 'Spectro DMG',
            '共鳴解放傷害加成': 'Res. Liberation DMG',
            // Sub stats (flat)
            '生命': 'HP', '攻擊': 'ATK', '防禦': 'DEF',
            '暴擊': 'Crit. Rate', '暴擊傷害': 'Crit. DMG',
            '共鳴技能傷害加成': 'Res. Skill DMG',
            '普攻傷害加成': 'Basic Attack DMG',
            '重擊傷害加成': 'Heavy Attack DMG',
            '治療效果加成': 'Healing Bonus',
        };
function statLabel(zhName) {
            if (g_lang !== 'en' || !zhName) return zhName;
            return STAT_ZH_TO_EN[zhName] || zhName;
        }
const fctValue = [
            { "type": 0, "values": ["6.3%", "6.9%", "7.5%", "8.1%", "8.7%", "9.3%", "9.9%", "10.5%"] },
            { "type": 1, "values": ["12.6%", "13.8%", "15%", "16.2%", "17.4%", "18.6%", "19.8%", "21%"] },
            { "type": 2, "values": ["6.4%", "7.1%", "7.9%", "8.6%", "9.4%", "10.1%", "10.9%", "11.6%"] },
            { "type": 3, "values": ["8.1%", "9%", "10%", "10.9%", "11.8%", "12.8%", "13.8%", "14.7%"] },
            { "type": 4, "values": ["6.8%", "7.6%", "8.4%", "9.2%", "10%", "10.8%", "11.6%", "12.4%"] },
            { "type": 5, "values": ["320", "360", "390", "430", "470", "510", "540", "580"] },
            { "type": 6, "values": ["30", "40", "50", "60"] },
            { "type": 7, "values": ["40", "50", "60", "70"] }
        ];
const IMITATE_MONICK = [
            { "property": "暴擊", "value": 0 }, { "property": "暴擊傷害", "value": 1 }, { "property": "攻擊百分比", "value": 2 },
            { "property": "攻擊", "value": 6 }, { "property": "生命", "value": 5 }, { "property": "防禦", "value": 7 },
            { "property": "共鳴效率", "value": 4 }, { "property": "防禦百分比", "value": 3 }, { "property": "生命百分比", "value": 2 },
            { "property": "普攻傷害加成", "value": 2 }, { "property": "重擊傷害加成", "value": 2 }, { "property": "共鳴技能傷害加成", "value": 2 },
            { "property": "共鳴解放傷害加成", "value": 2 }
        ];
let g_tesseractWorker = null;
async function getTesseractWorker() {
            if (g_tesseractWorker) return g_tesseractWorker;
            statusText.innerText = "正在初始化 OCR 引擎 (首次)...";
            g_tesseractWorker = await Tesseract.createWorker('chi_tra');
            return g_tesseractWorker;
        }
function getRoleElementByName(roleName) {
            if (!roleName) return 'Spectro';

            let queryName = roleName.trim();
            // Normalize Rover variations to match database keys
            if (queryName.includes('漂泊者')) {
                if (queryName.includes('暗') || queryName.includes('湮滅')) {
                    queryName = '漂泊者(湮滅)';
                } else if (queryName.includes('光') || queryName.includes('衍射')) {
                    queryName = '漂泊者(衍射)';
                } else if (queryName.includes('風') || queryName.includes('氣動')) {
                    queryName = '漂泊者(氣動)';
                } else if (queryName.includes('熱') || queryName.includes('熱熔')) {
                    queryName = '漂泊者(熱熔)';
                } else if (queryName.includes('電') || queryName.includes('導電')) {
                    queryName = '漂泊者(導電)';
                }
            }

            const stats = typeof getCharacterBaseStats === 'function' ? getCharacterBaseStats(queryName) : null;
            if (stats && stats.element) {
                const ELEMENT_ZH_TO_EN = {
                    '冷凝': 'Glacio', '熱熔': 'Fusion', '導電': 'Electro', '氣動': 'Aero', '衍射': 'Spectro', '湮滅': 'Havoc',
                    'Glacio': 'Glacio', 'Fusion': 'Fusion', 'Electro': 'Electro', 'Aero': 'Aero', 'Spectro': 'Spectro', 'Havoc': 'Havoc'
                };
                return ELEMENT_ZH_TO_EN[stats.element] || stats.element;
            }
            return 'Spectro';
        }
function getElementColor(element) {
            const colors = {
                'Glacio': '#62bfe5',
                'Fusion': '#ff8f3d',
                'Electro': '#b197fc',
                'Aero': '#51cf66',
                'Spectro': '#ffd43b',
                'Havoc': '#e599f7'
            };
            return colors[element] || '#555';
        }
const RESONATORS_PROFILE_PICTURE = {};
const ATTRIBUTES_PROFILE_PICTURE = {};
const WEAPONS_PROFILE_PICTURE = {};
const ECHOES_PROFILE_PICTURE = {};
const SONATA_ZH_TO_EN = {
            "浮星祛暗": "Sierra Gale",
            "熔山裂谷": "Molten Rift",
            "凝夜白霜": "Freezing Frost",
            "沉日劫明": "Midnight Veil",
            "沈日劫明": "Midnight Veil",
            "徹空冥雷": "Void Thunder",
            "絕空冥雷": "Void Thunder",
            "嘯谷長風": "Lingering Tunes",
            "輕雲出月": "Moonlit Clouds",
            "隱世回光": "Rejuvenating Glow",
            "不絕餘音": "Endless Resonance",
            "凌冽決斷之心": "Frosty Resolve",
            "此間永駐之光": "Eternal Radiance",
            "幽夜隱匿之帷": "Twilight Shroud",
            "高天共奏之曲": "Celestial Harmony",
            "無懼浪濤之勇": "Fearless Surge",
            "流雲逝盡之空": "Dissipating Sky",
            "願戴榮光之旅": "Glorious Journey",
            "奔狼燎原之焰": "Prairie Blaze",
            "失序彼岸之夢": "Dreamless Shore",
            "榮鬥鑄鋒之冠": "Honored Blade",
            "息界同調之律": "Resonant Accord",
            "焚羽獵魔之影": "Incandescent Hunter",
            "命理崩毀之弦": "Fate's Toll",
            "逆光躍彩之約": "Backlit Vow",
            "流金溯真之式": "Gilded Truth",
            "星構尋輝之環": "Stellar Seeker",
            "長路啟航之星": "Journeying Star",
            "斑駁粉飾之沫": "Patched Glimmer",
            "聽取語意之願": "Spoken Wish",
            "雪落無聲之願": "Silent Snowfall",
            "剪心輯夢之影": "Dreamcutter's Shadow"
        };
function sonataName(zhKey) {
            if (typeof g_lang !== 'undefined' && g_lang === 'en') {
                return SONATA_ZH_TO_EN[zhKey] || zhKey;
            }
            return zhKey;
        }
const SUIT_COORDS = [
            [267, 662, 50, 50],
            [640, 662, 50, 50],
            [1014, 662, 50, 50],
            [1389, 662, 50, 50],
            [1763, 662, 50, 50]
        ];
async function loadImage(url) {
            if (url.startsWith('blob:') || url.startsWith('data:')) {
                g_lastUsedProxy = "Local/Blob";
                return await new Promise((resolve, reject) => {
                    const img = new Image();
                    img.crossOrigin = 'Anonymous';
                    img.onload = () => resolve(img);
                    img.onerror = () => reject(new Error('Load fail'));
                    img.src = url;
                });
            }
            const ps = [
                { name: "Cloudflare Workers", url: CF_WORKER },
                { name: "CORS Proxy", url: PROXY },
                { name: "AllOrigins", url: "https://api.allorigins.win/raw?url=" }
            ];
            for (let p of ps) {
                try {
                    if (typeof statusText !== 'undefined') statusText.innerText = `下載圖片中 (${p.name})...`;
                    const res = await new Promise((resolve, reject) => {
                        const img = new Image();
                        const timeout = setTimeout(() => {
                            img.src = '';
                            reject(new Error('Timeout'));
                        }, 10000);
                        img.crossOrigin = 'Anonymous';
                        img.onload = () => { clearTimeout(timeout); resolve(img); };
                        img.onerror = () => { clearTimeout(timeout); reject(new Error('Load fail')); };
                        img.src = p.url + encodeURIComponent(url);
                    });
                    g_lastUsedProxy = p.name;
                    return res;
                } catch (e) {
                    console.warn(`Proxy ${p.name} failed for ${url}: ${e.message}`);
                }
            }

            // 最後嘗試：直接載入 (不經過 Proxy)
            try {
                const res = await new Promise((resolve, reject) => {
                    const img = new Image();
                    const timeout = setTimeout(() => { img.src = ''; reject(new Error('Timeout')); }, 5000);
                    img.crossOrigin = 'Anonymous';
                    img.onload = () => { clearTimeout(timeout); resolve(img); };
                    img.onerror = () => { clearTimeout(timeout); reject(new Error('Direct load failed')); };
                    img.src = url;
                });
                g_lastUsedProxy = "Direct (No Proxy)";
                return res;
            } catch (e) {
                console.warn(`Direct load failed for ${url}`);
            }

            g_lastUsedProxy = "Manual (All Failed)";
            throw new Error('所有 Proxy 均載入失敗，請嘗試手動分析。');
        }
function getGrayROINormal(imageData, threshold = 128) {
            const { data, width, height } = imageData;
            const pixelCount = width * height;
            const gray = new Uint8Array(pixelCount);
            for (let i = 0, j = 0; j < pixelCount; i += 4, j++) {
                const luminance = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
                gray[j] = luminance > threshold ? 255 : 0;
            }
            return gray;
        }
async function buildTemplates() {
            if (Object.keys(g_suitTemplates).length > 0) return;
            statusText.innerText = '下載並處理套裝圖示範本...';
            const tempCanvas = document.createElement('canvas');
            tempCanvas.width = 50;
            tempCanvas.height = 50;
            const tCtx = tempCanvas.getContext('2d', { willReadFrequently: true });
            const promises = Object.entries(ATTRIBUTES_PROFILE_PICTURE).map(async ([name, url]) => {
                try {
                    const img = await loadImage(url);
                    tCtx.clearRect(0, 0, 50, 50);
                    tCtx.drawImage(img, 0, 0, 50, 50);
                    const imageData = tCtx.getImageData(0, 0, 50, 50);
                    g_suitTemplates[name] = getGrayROINormal(imageData);
                } catch (e) {
                    console.error(`Failed to load template for ${name}:`, e);
                }
            });
            await Promise.all(promises);
        }
function computePixelSimilarity(roiGray, candidateGray) {
            if (roiGray.length !== candidateGray.length) return 0;
            let matchCount = 0, blackPixelCount = 0;
            for (let i = 0; i < roiGray.length; i++) {
                if (roiGray[i] === 255) {
                    blackPixelCount++;
                    if (candidateGray[i] === 255) matchCount++;
                }
            }
            if (blackPixelCount === 0) return 0;
            return matchCount / blackPixelCount;
        }
function recognizeFromGrayMap(roiGray, grayMap, threshold = 0.6) {
            let bestMatch = null, bestSimilarity = 0;
            for (const [key, candidateGray] of Object.entries(grayMap)) {
                const similarity = computePixelSimilarity(roiGray, candidateGray);
                if (similarity > bestSimilarity) { bestSimilarity = similarity; bestMatch = key; }
            }
            return { match: bestSimilarity > threshold ? bestMatch : 'Unknown', similarity: bestSimilarity };
        }
function parseRolePositionTagFromDesc(descText) {
            const raw = String(descText || '');
            const sample = raw.replace(/\r/g, '\n').slice(0, 220);
            let note = '';
            const bracketTag = sample.match(/\*\s*\[([^\]]+)\]\s*\*/);
            if (bracketTag && bracketTag[1]) {
                note = String(bracketTag[1]).replace(/\s+/g, ' ').trim();
            } else {
                const plainTag = sample.match(/\*\s*([^*\n]{1,80}?)\s*\*/);
                if (plainTag && plainTag[1]) note = String(plainTag[1]).replace(/\s+/g, ' ').trim();
            }
            if (!note) return null;
            let typeLabel = '副C';
            let typeColor = '#61afef';
            if (/主\s*C/i.test(note) || /主輸/.test(note) || /主力輸出/.test(note) || /主輸出/.test(note)) {
                typeLabel = '主C';
                typeColor = '#ff5252';
            } else if (/奶|治療|補/.test(note)) {
                typeLabel = '奶媽';
                typeColor = '#78e08f';
            } else if (/輔|支援|增傷|快速協奏|協奏/.test(note)) {
                typeLabel = '輔助';
                typeColor = '#56b6c2';
            }
            return { typeLabel, note, typeColor };
        }
function normalizeRoleTypeLabel(rawLabel = '') {
            const txt = String(rawLabel || '').trim();
            if (!txt) return '副C';
            if (/主\s*C|主力輸出|主輸出|主輸|DPS|MAIN/i.test(txt)) return '主C';
            if (/快速協奏|協奏|輔助|支援|SUPPORT/i.test(txt)) return '輔助';
            if (/奶|治療|補|HEAL/i.test(txt)) return '奶媽';
            if (/副|SUB/i.test(txt)) return '副C';
            return txt;
        }
let g_zhDbSheetsData = {};
function syncProfilePicturesFromZHDatabase() {
            try {
                const data = g_zhDbSheetsData['圖示索引 Icons'];
                if (!data || !data.rows) return;

                const typeIdx = data.headers.findIndex(h => h.includes('Type') || h.includes('類型'));
                const tcIdx = data.headers.findIndex(h => h.includes('TC') || h.includes('繁體中文'));
                const scIdx = data.headers.findIndex(h => h.includes('SC') || h.includes('簡體中文'));
                const enIdx = data.headers.findIndex(h => h.includes('EN') || h.includes('英文'));
                const iconIdx = data.headers.findIndex(h => h.includes('Icon') || h.includes('圖示'));

                if (typeIdx === -1 || iconIdx === -1) return;

                data.rows.forEach(row => {
                    const typeVal = String(row[typeIdx] || '');
                    const iconUrl = String(row[iconIdx] || '');
                    if (!iconUrl) return;

                    const tcName = tcIdx !== -1 ? String(row[tcIdx] || '').trim() : '';
                    const scName = scIdx !== -1 ? String(row[scIdx] || '').trim() : '';
                    const enName = enIdx !== -1 ? String(row[enIdx] || '').trim() : '';

                    if (typeVal.includes('Character') || typeVal.includes('角色')) {
                        const keys = [tcName, scName, enName].filter(Boolean);
                        if (tcName) {
                            const cleanTc = tcName.replace(/[\s·\(\)（）]/g, '');
                            keys.push(cleanTc);
                            keys.push(cleanTc.substring(0, 4));
                            if (tcName.includes('漂泊者')) {
                                if (tcName.includes('導電') || tcName.includes('電')) keys.push('漂泊者電');
                                else if (tcName.includes('氣動') || tcName.includes('風')) keys.push('漂泊者風');
                                else if (tcName.includes('衍射') || tcName.includes('光')) keys.push('漂泊者光');
                                else if (tcName.includes('湮滅') || tcName.includes('暗')) keys.push('漂泊者暗');
                            }
                        }
                        if (scName) {
                            const cleanSc = scName.replace(/[\s·\(\)（）]/g, '');
                            keys.push(cleanSc);
                            keys.push(cleanSc.substring(0, 4));
                        }
                        keys.forEach(k => { if (k) RESONATORS_PROFILE_PICTURE[k] = iconUrl; });
                    } else if (typeVal.includes('Echo Set') || typeVal.includes('套裝')) {
                        const keys = [tcName, scName].filter(Boolean);
                        if (tcName) keys.push(tcName.replace(/[\s·\(\)（）]/g, ''));
                        if (scName) keys.push(scName.replace(/[\s·\(\)（）]/g, ''));
                        keys.forEach(k => { if (k) ATTRIBUTES_PROFILE_PICTURE[k] = iconUrl; });
                    } else if (typeVal.includes('Weapon') || typeVal.includes('武器')) {
                        const keys = [tcName, scName].filter(Boolean);
                        if (tcName) keys.push(tcName.replace(/[\s·\(\)（）]/g, ''));
                        if (scName) keys.push(scName.replace(/[\s·\(\)（）]/g, ''));
                        keys.forEach(k => { if (k) WEAPONS_PROFILE_PICTURE[k] = iconUrl; });
                    } else if (typeVal.includes('Echo') || typeVal.includes('聲骸')) {
                        const keys = [tcName, scName].filter(Boolean);
                        if (tcName) keys.push(tcName.replace(/[\s·\(\)（）]/g, ''));
                        if (scName) keys.push(scName.replace(/[\s·\(\)（）]/g, ''));
                        keys.forEach(k => { if (k) ECHOES_PROFILE_PICTURE[k] = iconUrl; });
                    }
                });
                if (typeof g_globalData !== 'undefined' && g_globalData && g_globalData.role && typeof renderTable === 'function') {
                    try { renderTable(g_globalData, g_chains, g_echoesData); } catch (e) { }
                }
                if (typeof refreshAllLandingBackgrounds === 'function') {
                    try { refreshAllLandingBackgrounds(); } catch (e) { }
                }
            } catch (e) {
                console.error("Error syncing profile pictures from ZH database:", e);
            }
        }
function processWeightsData(json) { g_weightNames = []; g_currentWeights = {}; g_rolePositionTagFromWeights = {}; const headers = json.headers; json.data.forEach(row => { let charName = row[1]; if (charName && charName !== '(N/A)') { if (!g_weightNames.includes(charName)) g_weightNames.push(charName); if (!g_currentWeights[charName]) g_currentWeights[charName] = []; let charWeights = {}; headers.forEach((h, idx) => { let mappedKey = WEIGHT_KEYS_MAPPING[h]; if (mappedKey) { charWeights[mappedKey] = parseFloat(row[idx]) || 0 } }); let colA = row[0] ? String(row[0]).trim() : "通用"; let match = colA.match(/\d/); let req = match ? parseInt(match[0]) : 0; const desc = row[row.length - 1]; const parsedPos = parseRolePositionTagFromDesc(desc); if (parsedPos && !g_rolePositionTagFromWeights[charName]) g_rolePositionTagFromWeights[charName] = parsedPos; g_currentWeights[charName].push({ name: colA, minChain: req, weights: charWeights, desc: desc }) } }) }
function getRoleAvatarUrl(name) {
            if (!name) return '';
            if (RESONATORS_PROFILE_PICTURE[name]) return RESONATORS_PROFILE_PICTURE[name];
            const roleKey = name.replace(/[^\u4e00-\u9fa5]/g, '').substring(0, 4);
            return RESONATORS_PROFILE_PICTURE[roleKey] || '';
        }
function parseCloudSubs(str) { if (!str || typeof str !== 'string') return []; try { return str.split(',').map(s => { let match = s.match(/(.*?)([\d\.\%\+]+)$/); if (match) return { name: match[1], val: match[2], valid: true }; return { name: s, val: "?", valid: false } }) } catch (e) { console.warn('parseCloudSubs 異常:', e); return [] } }
function getSubStatKey(name, val) {
            if (!name) return '';
            const cleanName = String(name).trim();
            if (['攻擊', '生命', '防禦', '防御'].includes(cleanName)) {
                return String(val || '').includes('%') ? `${cleanName}_pct` : `${cleanName}_flat`;
            }
            return cleanName;
        }
function isRecordIdenticalToLatest(latestEntry, currentGlobal, currentChains, currentEchoes) {
            if (!latestEntry) return false;
            const oldWeapon = String((latestEntry.global && latestEntry.global.weapon) || '').trim();
            const curWeapon = String((currentGlobal && currentGlobal.weapon) || '').trim();
            if (oldWeapon !== curWeapon) return false;

            const oldChains = Array.isArray(latestEntry.chains) ? latestEntry.chains.map(Boolean) : [];
            const curChains = Array.isArray(currentChains) ? currentChains.map(Boolean) : [];
            if (oldChains.length !== curChains.length) return false;
            for (let i = 0; i < oldChains.length; i++) {
                if (oldChains[i] !== curChains[i]) return false;
            }

            const oldEchoes = Array.isArray(latestEntry.echoes) ? latestEntry.echoes : [];
            const curEchoes = Array.isArray(currentEchoes) ? currentEchoes : [];
            if (oldEchoes.length !== curEchoes.length) return false;

            const formatSub = s => {
                if (!s || !s.name) return '';
                const key = getSubStatKey(s.name, s.val);
                const val = String(s.val || '').trim();
                return `${key}:${val}`;
            };

            const getEchoFp = e => {
                if (!e) return '';
                const costBase = String(e.cost || '').split('-')[0].trim();
                const m1 = (typeof fixMainStatName === 'function') ? fixMainStatName(e.main1 || '') : String(e.main1 || '').trim();
                const m2 = String(e.main2 || '').trim();
                const validSubs = (e.subs || []).filter(s => s && s.name && s.valid);
                const subsStr = validSubs.map(formatSub).sort().join(';');
                return `${costBase}|${m1}|${m2}|${validSubs.length}|${subsStr}`;
            };

            const oldFps = oldEchoes.map(getEchoFp);
            const curFps = curEchoes.map(getEchoFp);

            let exactSlotMatch = true;
            for (let i = 0; i < oldFps.length; i++) {
                if (oldFps[i] !== curFps[i]) {
                    exactSlotMatch = false;
                    break;
                }
            }
            if (exactSlotMatch) return true;

            const oldSorted = [...oldFps].sort();
            const curSorted = [...curFps].sort();
            for (let i = 0; i < oldSorted.length; i++) {
                if (oldSorted[i] !== curSorted[i]) return false;
            }
            return true;
        }
function getFingerprint(echoes) {
            if (!Array.isArray(echoes)) return '';
            return echoes.map(e => {
                const costBase = String(e.cost || '').split('-')[0].trim();
                const m1 = (typeof fixMainStatName === 'function') ? fixMainStatName(e.main1 || '') : String(e.main1 || '').trim();
                const m2 = String(e.main2 || '').trim();
                const subStr = (e.subs || []).filter(s => s && s.name && s.valid).map(s => {
                    const k = getSubStatKey(s.name, s.val);
                    return `${k}:${String(s.val || '').trim()}`;
                }).sort().join(';');
                return `${costBase}|${m1}|${m2}|${subStr}`;
            }).sort().join('||');
        }
function getOfflineApiUrl() {
            const raw = (localStorage.getItem('ww_offline_gas_url') || DEFAULT_OFFLINE_API_URL || '').trim();
            return raw;
        }
function getMainApiUrl() {
            const raw = (localStorage.getItem('ww_gas_url') || '').trim();
            if (!raw || raw.includes('AKfycbzQfn6YjiTrIJI7D8SKyauQgTWwGa9_F6_3dx0qNIW6_dzCcJpPdXpN5ywZEWhnOfI8')) return DEFAULT_GAS_URL; // 舊部署會把換過聲骸的紀錄誤判成重複
            const offlineUrl = getOfflineApiUrl();
            if (raw === offlineUrl || raw === DEFAULT_OFFLINE_API_URL) return DEFAULT_GAS_URL;
            return raw;
        }
function buildApiActionUrl(baseUrl, action) {
            const base = String(baseUrl || '').trim();
            if (!base) return '';
            const actionValue = String(action || '');
            try {
                const parsed = new URL(base);
                parsed.searchParams.set('action', actionValue);
                return parsed.toString();
            } catch (e) {
                const cleared = base
                    .replace(/([?&])action=[^&#]*/i, '$1')
                    .replace(/[?&]$/, '');
                return `${cleared}${cleared.includes('?') ? '&' : '?'}action=${encodeURIComponent(actionValue)}`;
            }
        }
function getCharPositionInfo(charName) {
            if (!charName) return null;
            if (g_rolePositionTagFromWeights && typeof g_rolePositionTagFromWeights === 'object') {
                if (g_rolePositionTagFromWeights[charName]) return { ...g_rolePositionTagFromWeights[charName], typeLabel: normalizeRoleTypeLabel(g_rolePositionTagFromWeights[charName]?.typeLabel) };
                for (const [name, info] of Object.entries(g_rolePositionTagFromWeights)) {
                    if (charName.includes(name) || name.includes(charName)) return { ...info, typeLabel: normalizeRoleTypeLabel(info?.typeLabel) };
                }
            }
            if (Array.isArray(g_rolePositionTableFromUrl) && g_rolePositionTableFromUrl.length) {
                const found = g_rolePositionTableFromUrl.find(r => charName.includes(r.name) || r.name.includes(charName));
                if (found) return { typeLabel: normalizeRoleTypeLabel(found.typeLabel || '副C'), note: found.note || '', typeColor: found.typeColor || '#61afef' };
            }
            return null;
        }
async function matchAndCorrectWeapon(ocrName, roleName) {
            if (!ocrName) return "";

            const wSheet = g_zhDbSheetsData && g_zhDbSheetsData['武器 Weapons'];
            if (!wSheet || !wSheet.rows) return ocrName;

            const cleanOcrName = ocrName.replace(/[^\u4e00-\u9fa5a-zA-Z]/g, '').trim();
            if (!cleanOcrName) return ocrName;

            const exactMatch = wSheet.rows.find(r =>
                String(r[1]).trim() === cleanOcrName ||
                String(r[0]).trim().toLowerCase() === cleanOcrName.toLowerCase()
            );
            if (exactMatch) return exactMatch[1];

            let weaponType = "";
            if (roleName) {
                const charBase = getCharacterBaseStats(roleName);
                weaponType = charBase.weaponType || "";
            }

            let candidates = wSheet.rows.map(r => ({
                enName: r[0] || "",
                zhName: r[1] || "",
                rarity: parseInt(r[3]) || 1,
                type: r[4] || ""
            }));

            let typeCandidates = candidates;
            if (weaponType) {
                typeCandidates = candidates.filter(c => c.type === weaponType);
            }
            if (typeCandidates.length > 0) {
                typeCandidates = typeCandidates.map(c => {
                    let overlap = 0;
                    const ocrChars = new Set([...cleanOcrName]);
                    for (const char of c.zhName) {
                        if (ocrChars.has(char)) overlap++;
                    }
                    return { ...c, overlap };
                });

                let maxOverlap = 0;
                typeCandidates.forEach(c => {
                    if (c.overlap > maxOverlap) maxOverlap = c.overlap;
                });

                const bestMatches = typeCandidates.filter(c => c.overlap === maxOverlap);
                if (maxOverlap > 0 && bestMatches.length === 1) {
                    return bestMatches[0].zhName;
                }
            }

            candidates = candidates.map(c => {
                let overlap = 0;
                const ocrChars = new Set([...cleanOcrName]);
                for (const char of c.zhName) {
                    if (ocrChars.has(char)) overlap++;
                }
                return { ...c, overlap };
            });

            const sortedCandidates = candidates.sort((a, b) => {
                if (b.overlap !== a.overlap) return b.overlap - a.overlap;
                const matchA = a.type === weaponType ? 1 : 0;
                const matchB = b.type === weaponType ? 1 : 0;
                if (matchB !== matchA) return matchB - matchA;
                return b.rarity - a.rarity;
            });

            return new Promise((resolve) => {
                showWeaponCorrectionModal(ocrName, sortedCandidates, (selectedName) => {
                    resolve(selectedName || ocrName);
                }, weaponType);
            });
        }
function fixRoleName(ocrName) { let clean = ocrName.replace(/[^\u4e00-\u9fa5a-zA-Z\s]/g, '').trim(); if (!clean) return ocrName; if (g_weightNames.includes(clean)) return clean; for (let enKey in ROLE_EN_MAP) { if (clean.toLowerCase().includes(enKey.toLowerCase())) { return ROLE_EN_MAP[enKey] } } let sortedNames = [...g_weightNames].sort((a, b) => b.length - a.length); for (let name of sortedNames) { if (clean.includes(name)) return name } return clean.substring(0, 4) }
function fixSubStatName(rawText) {
            let clean = rawText.replace(/[^\u4e00-\u9fa5]/g, '');
            // 優先處理暴擊關鍵字，防止與攻擊混淆
            if (clean.includes('暴') || clean.includes('爆') || clean.includes('擎')) {
                if (clean.includes('傷') || clean.includes('害')) return "暴擊傷害";
                return "暴擊";
            }
            let bestAlias = null;
            let minDist = 999;
            for (let alias in SUB_ALIAS_MAP) {
                if (clean.includes(alias)) {
                    if (!bestAlias || alias.length > bestAlias.length) {
                        bestAlias = alias;
                        minDist = 0
                    }
                }
                let d = levenshtein(clean, alias);
                if (d < minDist && d <= 1) {
                    minDist = d;
                    bestAlias = alias
                }
            }
            return bestAlias ? SUB_ALIAS_MAP[bestAlias] : clean
        }
function fixMainStatName(text) {
            if (text.includes('暴') || text.includes('爆') || text.includes('擎')) {
                if (text.includes('傷') || text.includes('害')) return "暴擊傷害";
                return "暴擊"
            }
            // 新增 OCR 修正邏輯
            if (text.match(/.[減滅]|淫[減滅]/)) return "湮滅傷害加成";
            if (text.match(/[簿衍].|.[射]/)) return "衍射傷害加成";

            for (let allowed of MAIN_NAME_LIST) { if (text.includes(allowed)) return allowed }
            if (text.includes('生') || text.includes('命')) return "生命";
            if (text.includes('攻') || text.includes('擊') || text.includes('撃')) return "攻擊";
            if (text.match(/[湮滅]/)) return "湮滅傷害加成";
            if (text.match(/[冷凝]/)) return "冷凝傷害加成";
            let match = null; let min = 999;
            MAIN_NAME_LIST.forEach(m => {
                let d = levenshtein(text.replace(/[^\u4e00-\u9fa5]/g, ''), m);
                if (d < min && d <= 2) { min = d; match = m }
            });
            return match || text.replace(/[^\u4e00-\u9fa5]/g, '')
        }
function cropAndScale(source, x, y, w, h, scale = 2.5) { const canvas = document.createElement('canvas'); canvas.width = w * scale; canvas.height = h * scale; const ctx = canvas.getContext('2d'); ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high'; ctx.drawImage(source, x, y, w, h, 0, 0, w * scale, h * scale); return canvas }
function isChainActive(canvas) { const ctx = canvas.getContext('2d'); const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data; let totalBrightness = 0; const count = data.length / 4; for (let i = 0; i < data.length; i += 4) { totalBrightness += (data[i] + data[i + 1] + data[i + 2]) / 3 } return (totalBrightness / count) > 80 }
async function deepRecognizeCost(worker, img, def, scale) { const costRaw = crop(img, def.cost.x * scale, def.cost.y * scale, def.cost.w * scale, def.cost.h * scale); const attempts = [(c) => c, (c) => preprocessImage(c, 120), (c) => { const i = document.createElement('canvas'); i.width = c.width; i.height = c.height; const x = i.getContext('2d'); x.drawImage(c, 0, 0); const d = x.getImageData(0, 0, c.width, c.height); const da = d.data; for (let k = 0; k < da.length; k += 4) { da[k] = 255 - da[k]; da[k + 1] = 255 - da[k + 1]; da[k + 2] = 255 - da[k + 2] } x.putImageData(d, 0, 0); return i }, (c) => { const s = document.createElement('canvas'); s.width = c.width * 2; s.height = c.height * 2; s.getContext('2d').drawImage(c, 0, 0, s.width, s.height); return s }]; for (let fn of attempts) { const processed = fn(costRaw); let r = await worker.recognize(processed, { tessedit_char_whitelist: '134', tessedit_pageseg_mode: '10' }); let m = r.data.text.match(/[134]/); if (m) return m[0] } return '' }
async function deepAnalyzeSubs(worker, originalCanvas) { const strategies = [{ name: 'Contrast', fn: (c) => preprocessImage(c, 100) }, { name: 'Brighter', fn: (c) => preprocessImage(c, 140) }, { name: 'Scale', fn: (c) => { const s = document.createElement('canvas'); s.width = c.width * 1.5; s.height = c.height * 1.5; s.getContext('2d').drawImage(c, 0, 0, s.width, s.height); return s } }]; let bestResult = []; let bestValidCount = -1; for (let strat of strategies) { const processed = strat.fn(originalCanvas); const { data } = await worker.recognize(processed, { tessedit_pageseg_mode: '6' }); let parsed = parseSubStats(data.text); let valid = validCount(parsed); if (valid > bestValidCount) { bestValidCount = valid; bestResult = parsed } if (bestValidCount >= 5) break } return bestResult }
async function processImage(img) {
            window._notified119ThisRun = false;
            const worker = await getTesseractWorker(); const scale = img.width / 1920;
            await buildTemplates();

            statusText.innerText = "分析基本資料..."; g_globalData = { _ocrRaw: {}, _ocrClean: {} }; for (let item of COORDS.global) { let c; if (item.id === 'role' || item.id === 'weapon' || item.id === 'player') { c = cropAndScale(img, item.x * scale, item.y * scale, item.w * scale, item.h * scale) } else { c = crop(img, item.x * scale, item.y * scale, item.w * scale, item.h * scale) } const opts = item.numeric ? { tessedit_char_whitelist: '0123456789' } : {}; const { data } = await worker.recognize(c, opts); const rawText = (data && data.text) ? data.text : ''; let txt = cleanText(rawText); if (item.textOnly) txt = txt.replace(/[0-9\+\-\%\.\/]/g, ''); g_globalData._ocrRaw[item.id] = rawText; g_globalData._ocrClean[item.id] = txt; g_globalData[item.id] = txt; g_globalData[item.id + '_rect'] = `${item.x * scale},${item.y * scale},${item.w * scale},${item.h * scale}` }
            if (g_globalData.role) {
                g_globalData._ocrBeforeRoleFix = g_globalData._ocrClean.role || g_globalData.role;
                g_globalData.role = fixRoleName(g_globalData.role);
                g_globalData._ocrAfterRoleFix = g_globalData.role;
            }
            if (window._reAnalysisTriggered && g_reanalysisCorrections) {
                if (g_reanalysisCorrections.role) {
                    g_globalData.role = g_reanalysisCorrections.role;
                }
                if (g_reanalysisCorrections.weapon) {
                    g_globalData.weapon = g_reanalysisCorrections.weapon;
                }
                if (g_reanalysisCorrections.uid) {
                    g_globalData.uid = g_reanalysisCorrections.uid;
                    g_globalData._uidManuallyCorrected = g_reanalysisCorrections._uidManuallyCorrected || false;
                }
            } else {
                if (g_globalData.weapon) {
                    const correctedWeapon = await matchAndCorrectWeapon(g_globalData.weapon, g_globalData.role);
                    if (correctedWeapon) {
                        g_globalData.weapon = correctedWeapon;
                    }
                }
            }
            g_chains = COORDS.chains.map(c => { return isChainActive(crop(img, c.x * scale, c.y * scale, c.w * scale, c.h * scale)) }); g_echoesData = []; let isDeepScanAllowed = false; if (g_globalData.uid && g_globalData.uid.length === 9) { isDeepScanAllowed = true } for (let i = 0; i < 5; i++) {
                window.g_currentEchoIndex = i; statusText.innerText = `分析聲骸 ${i + 1}/5 ...`; const def = COORDS.echoes[i]; const echoData = { cost: '', main1: '', main2: '', subs: [], rawMain1: '', rawMain2: '', rawSubs: '', note: '', rects: {} };

                // Suit Recognition
                const suitRect = SUIT_COORDS[i];
                const sCanvas = crop(img, suitRect[0] * scale, suitRect[1] * scale, suitRect[2] * scale, suitRect[3] * scale);
                const sCtx = sCanvas.getContext('2d');
                const sData = sCtx.getImageData(0, 0, sCanvas.width, sCanvas.height);
                const sGray = getGrayROINormal(sData);
                const sResult = recognizeFromGrayMap(sGray, g_suitTemplates);
                const suitName = sResult.match !== 'Unknown' ? sResult.match : '';

                // Expanded Cost Rect (Union of Suit + Cost)
                const uX = Math.min(suitRect[0], def.cost.x) * scale;
                const uY = Math.min(suitRect[1], def.cost.y) * scale;
                const uW = (Math.max(suitRect[0] + suitRect[2], def.cost.x + def.cost.w) * scale) - uX;
                const uH = (Math.max(suitRect[1] + suitRect[3], def.cost.y + def.cost.h) * scale) - uY;
                echoData.rects.cost = `${uX},${uY},${uW},${uH}`;

                echoData.rects.main1 = `${def.main1.x * scale},${def.main1.y * scale},${def.main1.w * scale},${def.main1.h * scale}`; echoData.rects.main2 = `${def.main2.x * scale},${def.main2.y * scale},${def.main2.w * scale},${def.main2.h * scale}`; echoData.rects.sub = `${def.sub.x * scale},${def.sub.y * scale},${def.sub.w * scale},${def.sub.h * scale}`; const cM2 = crop(img, def.main2.x * scale, def.main2.y * scale, def.main2.w * scale, def.main2.h * scale); const rM2 = await worker.recognize(cM2, { tessedit_pageseg_mode: '7' }); const tempMain2 = cleanText(rM2.data.text); echoData.rawMain2 = rM2.data.text; let hasMain = tempMain2.match(/\d/) || tempMain2.includes('攻擊') || tempMain2.includes('生命') || tempMain2.includes('治療') || tempMain2.includes('加成'); if (hasMain) {
                    const cCostRaw = crop(img, def.cost.x * scale, def.cost.y * scale, def.cost.w * scale, def.cost.h * scale); let rCost = await worker.recognize(cCostRaw, { tessedit_char_whitelist: '134', tessedit_pageseg_mode: '10' }); echoData.cost = rCost.data.text.trim(); if (!echoData.cost) { echoData.cost = await deepRecognizeCost(worker, img, def, scale) }

                    if (suitName) { echoData.cost = echoData.cost + "-" + suitName; }

                    echoData.main2 = tempMain2.replace(/[^\u4e00-\u9fa5\d\.\%\+\s]/g, '').trim(); const cM1 = cropAndScale(img, def.main1.x * scale, def.main1.y * scale, def.main1.w * scale, def.main1.h * scale); const rM1 = await worker.recognize(cM1, { tessedit_pageseg_mode: '7' }); echoData.rawMain1 = rM1.data.text; echoData.main1 = fixMainStatName(cleanText(rM1.data.text)); const cSub = crop(img, def.sub.x * scale, def.sub.y * scale, def.sub.w * scale, def.sub.h * scale); let rSub = await worker.recognize(cSub, { tessedit_pageseg_mode: '6' }); let parsedSubs = parseSubStats(rSub.data.text); echoData.rawSubs = rSub.data.text; const hasError = parsedSubs.some(s => !s.valid); if ((hasError || parsedSubs.length < 5) && isDeepScanAllowed) { statusText.innerText = `分析聲骸 ${i + 1}/5 (深度模式)...`; const deepResults = await deepAnalyzeSubs(worker, cSub); if (validCount(deepResults) > validCount(parsedSubs)) { parsedSubs = deepResults; echoData.rawSubs += `\n[Deep Scan Applied]` } } if ((parsedSubs.length < 3) && !isDeepScanAllowed) { const cSubBin = preprocessImage(cSub); const rSub2 = await worker.recognize(cSubBin, { tessedit_pageseg_mode: '6' }); const parsedSubs2 = parseSubStats(rSub2.data.text); if (validCount(parsedSubs2) > validCount(parsedSubs)) { parsedSubs = parsedSubs2; echoData.rawSubs += `\n--- RETRY 1 (BIN) ---\n${rSub2.data.text}` } } echoData.subs = parsedSubs
                } g_echoesData.push(echoData)
            } g_selectedBuildIdx = autoSelectBuild(g_globalData.role, g_chains.filter(Boolean).length); renderTable(g_globalData, g_chains, g_echoesData); statusText.innerText = "完成"

            // VIP Voice Announcer
            if (localStorage.getItem('vip_voice_enabled') === 'true' && typeof isUserVIP === 'function' && isUserVIP()) {
                try {
                    let availableBuilds = g_currentWeights[g_globalData.role] || [];
                    let currentBuild = availableBuilds[g_selectedBuildIdx] || availableBuilds[0];
                    let roleWeights = currentBuild ? currentBuild.weights : null;
                    if (roleWeights) {
                        let totalScore = 0, totalMax = 0;
                        g_echoesData.forEach(e => {
                            let res = calculateEchoScore(e, roleWeights);
                            if (res) {
                                totalScore += res.score;
                                totalMax += res.maxTheoretical;
                            }
                        });
                        let totalPct = totalMax > 0 ? (totalScore / totalMax) * 100 : 0;
                        let buffedPct = Math.min(100.0, totalPct * 1.25);
                        let grad = getGrading(buffedPct);

                        let textToSpeak = `分析完成。角色：${g_globalData.role}。綜合評級為：${grad?.label || '未知'}。`;
                        if (typeof SpeechSynthesisUtterance !== 'undefined') {
                            let utter = new SpeechSynthesisUtterance(textToSpeak);
                            utter.lang = 'zh-TW';
                            window.speechSynthesis.speak(utter);
                        }
                    }
                } catch (e) {
                    console.error("VIP speech feedback error", e);
                }
            }
        }
function autoSelectBuild(charName, chainCount) { if (!g_currentWeights[charName]) return 0; const builds = g_currentWeights[charName]; let bestIdx = 0; let maxReq = -1; builds.forEach((b, idx) => { if (chainCount >= b.minChain) { if (b.minChain > maxReq) { maxReq = b.minChain; bestIdx = idx } } }); return bestIdx }
const GRAD_ROLE_TYPE = {
            // Main DPS
            '今汐': 'dps', '長離': 'dps', '吟霖': 'dps', '相里要': 'dps', '椿': 'dps', '安可': 'dps', '卡卡羅': 'dps', '凌陽': 'dps', '忌炎': 'dps', '熾霞': 'dps',
            '珂萊塔': 'dps', '洛可可': 'dps', '菲比': 'dps', '坎特雷拉': 'dps', '布蘭特': 'dps', '千咲': 'dps', '鑒心': 'dps', '緋雪': 'dps', '達妮婭': 'dps',
            '漂泊者風': 'dps', '漂泊者光': 'dps', '漂泊者暗': 'dps', '漂泊者熱熔': 'dps', '奧古斯塔': 'dps', '嘉貝莉娜': 'dps', '西格莉卡': 'dps', '莫寧': 'dps',
            // Healer / 奶媽 (priority: dedicated healers first)
            '維里奈': 'healer', '白芷': 'healer', '守岸人': 'healer', '燈燈': 'healer', '秧秧': 'healer', '桃祈': 'healer',
            '卜靈': 'healer', '愛彌斯': 'healer',
            // Sub-DPS / Amplifier / Enabler
            '散華': 'sub', '莫特斐': 'sub', '淵武': 'sub', '丹瑾': 'sub', '秋水': 'sub', '釉瑚': 'sub', '夏空': 'sub', '贊妮': 'sub', '折枝': 'sub',
            '陸赫斯': 'sub', '尤諾': 'sub', '露帕': 'sub', '弗洛洛': 'sub', '仇遠': 'sub', '琳奈': 'sub'
        };
function grad_getRoleType(role) {
            const posInfo = getCharPositionInfo(role);
            if (posInfo && posInfo.typeLabel) {
                const t = normalizeRoleTypeLabel(posInfo.typeLabel);
                if (t === '奶媽') return 'healer';
                if (t === '輔助' || t === '副C') return 'sub';
                if (t === '主C') return 'dps';
            }
            const key = role.replace(/[^\u4e00-\u9fa5]/g, '').substring(0, 4);
            return GRAD_ROLE_TYPE[key] || GRAD_ROLE_TYPE[role] || 'dps';
        }
const GRAD_DOUBLE_HEALERS = new Set(['維里奈', '白芷', '守岸人', '卜靈', '莫寧']);
function grad_isDoubleHealer(roleName) {
            const clean = String(roleName || '').replace(/[^\u4e00-\u9fa5]/g, '').substring(0, 4);
            return GRAD_DOUBLE_HEALERS.has(clean);
        }
function crop(sourceImg, x, y, w, h) { const canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h; const ctx = canvas.getContext('2d'); ctx.drawImage(sourceImg, x, y, w, h, 0, 0, w, h); return canvas }
function preprocessImage(canvas, thresholdVal = 120) { const ctx = canvas.getContext('2d'); const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height); const data = imageData.data; for (let i = 0; i < data.length; i += 4) { const avg = (data[i] + data[i + 1] + data[i + 2]) / 3; const val = avg > thresholdVal ? 255 : 0; data[i] = val; data[i + 1] = val; data[i + 2] = val } const newCanvas = document.createElement('canvas'); newCanvas.width = canvas.width; newCanvas.height = canvas.height; newCanvas.getContext('2d').putImageData(imageData, 0, 0); return newCanvas }
function cleanText(t) { if (!t) return ""; return t.replace(/\s+/g, '').replace(/\|/g, '').trim() }
function validCount(subs) { return subs.filter(s => s.valid).length }
function fixOcrErrors(text) {
            // 修正將數字判定為中文字的常見錯誤
            let modified = text.replace(/一/g, '1')
                .replace(/〇/g, '0')
                .replace(/二/g, '2')
                .replace(/三/g, '3')
                .replace(/工/g, '1')
                .replace(/口/g, '0')
                .replace(/O/g, '0')
                .replace(/l/g, '1')
                .replace(/S/g, '5')
                .replace(/B/g, '8')
                .replace(/『/g, '7')
                .replace(/』/g, '1')
                .replace(/人/g, '.')
                .replace(/日/g, '0')
                // .replace(/。/g, '.')
                .replace(/，/g, '.')
                .replace(/、/g, '.')
                .replace(/學/g, '擊')
                .replace(/余/g, '')
                .replace(/96/g, '%');

            // 11.9 correction logic moved to parseSubStats
            return modified;
        }
function parseSubStats(text) {
            let fixedText = text.replace(/了/g, '7');
            fixedText = fixOcrErrors(fixedText);
            const lines = fixedText.split('\n')
                .map(l => l.replace(/(\d)\s+(\d)/g, '$1$2').replace(/\.\s+(\d)/g, '.$1').replace(/,\s*$/, '').replace(/\s+/g, '').replace(/['"]+/g, '').trim())
                .filter(l => l.length > 2);
            const results = [];
            for (let line of lines) {
                const match = line.match(/(.*?)([\d\.\%\+]+(?:[0-9]{1,2})?)$/);
                if (match) {
                    let rawName = match[1];
                    let rawVal = match[2];
                    let name = fixSubStatName(rawName);

                    if (rawVal.includes('11.9')) {
                        rawVal = rawVal.replace(/11\.9/g, '11.8');
                        if (typeof showMsg === 'function') {
                            let echoStr = (typeof window.g_currentEchoIndex !== 'undefined' && window.g_currentEchoIndex >= 0) ? `第${window.g_currentEchoIndex + 1}個聲骸` : `聲骸`;
                            let msg = `官方DC BOT出錯以自動修正與遊戲相符數據[詳情請至DC群詢問]<br>系統已將 ${echoStr} 的【${name}】數值從 11.9% 自動修正為 11.8%`;
                            showMsg(msg, 7000);
                        }
                    }

                    let validIndices = [];
                    for (const [key, indices] of Object.entries(STAT_MAP)) {
                        if (name === key) {
                            validIndices = indices;
                            break;
                        }
                    }
                    let finalVal = rawVal;
                    let isValid = false;
                    if (validIndices.length > 0) {
                        const candidates = [];
                        validIndices.forEach(idx => {
                            LOOKUP_ROWS.forEach(row => {
                                const val = row[idx];
                                if (val && val !== "—") candidates.push(val);
                            });
                        });
                        const matchResult = matchValueFromTable(rawVal, candidates);
                        if (matchResult) {
                            finalVal = matchResult;
                            isValid = true;
                        }
                    }
                    if (name.length > 0) {
                        results.push({ name, val: finalVal, valid: isValid });
                    }
                }
            }
            const uniqueMap = new Map();
            results.forEach(r => {
                const key = getSubStatKey(r.name, r.val);
                if (!uniqueMap.has(key) || (!uniqueMap.get(key).valid && r.valid)) uniqueMap.set(key, r);
            });
            return Array.from(uniqueMap.values()).slice(0, 5);
        }
function matchValueFromTable(ocrRaw, candidates) {
            let rawStr = ocrRaw.replace(/[^\d.]/g, '');
            if (rawStr.includes('.')) {
                const parts = rawStr.split('.');
                if (parts[1].length >= 1) rawStr = parts[0] + '.' + parts[1].substring(0, 1)
            }
            const check = (strVal) => {
                let rawNum = parseFloat(strVal);
                if (isNaN(rawNum)) return null;
                const maxCandidate = Math.max(...candidates.map(c => parseFloat(c)));
                if (maxCandidate < 100 && rawNum > 100) { while (rawNum > 100) rawNum /= 10 }
                const targetInt = Math.floor(rawNum);
                const intMatches = candidates.filter(c => Math.floor(parseFloat(c)) === targetInt);
                if (intMatches.length > 0) {
                    let minDiff = Number.MAX_VALUE;
                    let bestCand = null;
                    for (let cand of intMatches) {
                        let diff = Math.abs(rawNum - parseFloat(cand));
                        if (diff < minDiff) {
                            minDiff = diff;
                            bestCand = cand
                        }
                    }
                    // 嚴格模式: 0.06 誤差（原為 1.5），防止 10.5% 變成 10.9%
                    if (minDiff < 0.061) return bestCand
                }
                return null
            };
            let result = check(rawStr);
            if (result) return result;
            if (rawStr.length > 1) {
                let chopped = rawStr.substring(1);
                let resChopped = check(chopped);
                if (resChopped) return resChopped
            }
            if (rawStr.includes('9')) {
                if (rawStr.endsWith('9')) {
                    let noNine = rawStr.slice(0, -1);
                    let resNoNine = check(noNine);
                    if (resNoNine) return resNoNine
                }
            }
            return null
        }
function getCVInfo(echo) {
            let cr = 0;
            let cd = 0;
            if (!echo) return { val: "0.0", pct: "0", cr: "0.0", cd: "0.0" };
            if (echo.main1 && echo.main1.includes('暴擊') && !echo.main1.includes('傷害')) {
                cr += parseFloat(echo.main2) || 0
            } else if (echo.main1 && echo.main1.includes('暴擊傷害')) {
                cd += parseFloat(echo.main2) || 0
            }
            if (echo.subs) {
                echo.subs.forEach(s => {
                    if (s.name && s.name.includes('暴擊') && !s.name.includes('傷害')) {
                        cr += parseFloat(s.val) || 0
                    } else if (s.name && s.name.includes('暴擊傷害')) {
                        cd += parseFloat(s.val) || 0
                    }
                })
            }
            let totalCV = (cr * 2 + cd);
            let percent = safeFixed(totalCV / 42.0 * 100.0, 0);
            return { val: safeFixed(totalCV, 1), pct: percent, cr: safeFixed(cr, 1), cd: safeFixed(cd, 1) }
        }
function calculateEchoScore(echo, roleWeights) {
            if (!echo || !echo.subs || !roleWeights) return null;

            let maxTheoreticalScore = roleWeights._maxTheoretical || 0;
            if (maxTheoreticalScore === 0) {
                let potentials = [];
                for (let key in roleWeights) {
                    if (key.startsWith('_')) continue;
                    let weight = roleWeights[key];
                    let maxVal = SUB_STAT_MAX_VALUES[key] || 0;
                    if (weight > 0 && maxVal > 0) potentials.push(weight * maxVal)
                }
                potentials.sort((a, b) => b - a);
                maxTheoreticalScore = potentials.slice(0, 5).reduce((a, b) => a + b, 0);
                roleWeights._maxTheoretical = maxTheoreticalScore;
                roleWeights._denom = Math.min(5, potentials.length);
            }
            let denom = roleWeights._denom || 5;

            let scoreAchieved = 0;
            let scoreDetails = [];
            let effectiveCount = 0;

            echo.subs.forEach(sub => {
                if (sub.valid) {
                    let statName = sub.name;
                    if (['攻擊', '生命', '防禦'].includes(statName) && sub.val.includes('%')) { statName += '百分比' }
                    let weight = roleWeights[statName] || 0;
                    let valNum = parseFloat(sub.val) || 0;
                    let maxVal = SUB_STAT_MAX_VALUES[statName] || 0;
                    let itemScore = valNum * weight;
                    let itemMaxPoints = maxVal * weight;
                    if (weight > 0) { scoreAchieved += itemScore; effectiveCount++ }
                    scoreDetails.push({ name: statName, val: sub.val, weight: weight, score: safeFixed(itemScore, 1), maxPoints: safeFixed(itemMaxPoints, 1) })
                }
            });

            let percentage = maxTheoreticalScore > 0 ? (scoreAchieved / maxTheoreticalScore) * 100 : 0;
            let bonus = scoreAchieved * 0.25;
            let totalScore = scoreAchieved + bonus;
            let totalPercentage = maxTheoreticalScore > 0 ? (totalScore / maxTheoreticalScore) * 100 : 0;
            return { score: scoreAchieved, bonus: bonus, totalScore: totalScore, totalPercentage: totalPercentage, maxTheoretical: maxTheoreticalScore, percentage: percentage, details: scoreDetails, validCount: effectiveCount, denom: denom }
        }
function getSabcGrading(percentage) {
            if (percentage >= 90) return { label: "S+", class: "grad-heirloom" };
            if (percentage >= 80) return { label: "S", class: "grad-grand" };
            if (percentage >= 65) return { label: "A", class: "grad-medium" };
            if (percentage >= 50) return { label: "B", class: "grad-small" };
            return { label: "C", class: "grad-none" };
        }
function getGrading(percentage) { const en = typeof g_lang !== 'undefined' && g_lang === 'en'; if (percentage >= 90) return { label: en ? "Heirloom" : "傳家寶", class: "grad-heirloom" }; if (percentage >= 80) return { label: en ? "Highly Sufficient" : "大畢業", class: "grad-grand" }; if (percentage >= 65) return { label: en ? "Sufficient" : "中畢業", class: "grad-medium" }; if (percentage >= 50) return { label: en ? "Barely Sufficient" : "小畢業", class: "grad-small" }; return { label: en ? "Insufficient" : "未畢業", class: "grad-none" } }
function hasErrors(echoes) {
            for (let e of echoes) {
                if (!e || !e.subs) continue;
                if (e.subs.some(s => !s.valid)) return true;
                const seen = new Set();
                for (let s of e.subs) {
                    if (!s || !s.name) continue;
                    const key = getSubStatKey(s.name, s.val);
                    if (seen.has(key)) return true;
                    seen.add(key);
                }
            }
            return false;
        }
function calculateEchoScoreSimple(echo, weights) {
            if (!weights) return null;
            let score = 0;
            const tMaxObj = rank_calcTheoreticalMax(weights);
            const tMax = tMaxObj.sum;

            let vCnt = 0;
            if (echo.subs) {
                echo.subs.forEach(s => {
                    let mapK = s.name;
                    if (['攻擊', '生命', '防禦'].includes(s.name) && String(s.val).includes('%')) mapK += '百分比';
                    let w = weights[mapK] || 0;
                    if (w > 0) vCnt++;
                    score += (parseFloat(s.val) || 0) * w;
                });
            }

            if (!weights._denom) {
                let p = [];
                for (let k in weights) {
                    if (k.startsWith('_')) continue;
                    if (weights[k] > 0 && SUB_STAT_MAX_VALUES[k]) p.push(k);
                }
                weights._denom = Math.min(5, p.length);
            }
            let denom = weights._denom || 5;

            return { score, max: tMax, percentage: tMax > 0 ? (score / tMax * 100) : 0, validCount: vCnt, denom: denom };
        }
let rank_weights = {};
const RANK_MAX_VALS = { "攻擊": 60, "攻擊百分比": 11.6, "生命": 580, "生命百分比": 11.6, "防禦": 70, "防禦百分比": 14.7, "暴擊": 10.5, "暴擊傷害": 21.0, "共鳴效率": 11.6, "普攻傷害加成": 11.6, "重擊傷害加成": 11.6, "共鳴技能傷害加成": 11.6, "共鳴解放傷害加成": 12.4 };
function rank_processWeights(json) {
            if (!json || !json.headers || !json.data) return;
            const h = json.headers;
            const map = { "爆擊率": "暴擊", "爆擊傷害": "暴擊傷害", "攻擊百分比": "攻擊百分比", "攻擊": "攻擊", "生命": "生命", "生命百分比": "生命百分比", "防禦百分比": "防禦百分比", "防禦": "防禦", "共鳴效率": "共鳴效率", "普攻傷害加成": "普攻傷害加成", "重擊傷害加成": "重擊傷害加成", "共鳴技能傷害加成(E)": "共鳴技能傷害加成", "共鳴解放傷害加成(大招)": "共鳴解放傷害加成" };
            json.data.forEach(r => {
                let n = r[1] ? String(r[1]).trim() : ''; if (!n || n === '(N/A)') return;
                if (!rank_weights[n]) rank_weights[n] = [];
                let w = {}; h.forEach((x, i) => { let k = map[x]; if (k) w[k] = parseFloat(r[i]) || 0 });
                rank_weights[n].push({ name: (r[0] ? String(r[0]).trim() : "通用"), weights: w });
            });
        }
function rank_calcTheoreticalMax(w) {
            let potentials = [];
            for (let k in w) {
                let weight = w[k];
                let maxVal = RANK_MAX_VALS[k] || 0;
                if (weight > 0 && maxVal > 0) potentials.push({ key: k, val: weight * maxVal, weight: weight, max: maxVal });
            }
            potentials.sort((a, b) => b.val - a.val);
            let top5 = potentials.slice(0, 5);
            let sum = top5.reduce((acc, curr) => acc + curr.val, 0);
            return { sum, details: potentials };
        }
function rank_calcSingleEntry(d, wObj) {
            const w = wObj.weights;
            const tMaxObj = rank_calcTheoreticalMax(w);
            const tMax = tMaxObj.sum;
            let sc = 0, mx = 0;
            let detailEchoes = [];
            let statBreakdown = {};

            d.echoes.forEach(e => {
                let eScore = 0, subList = [];
                if (e.s && typeof e.s === 'string') safeSplit(e.s, ',').forEach(s => {
                    let m = s.match(/(.*?)([\d\.\%]+)$/);
                    if (!m) return;
                    let k = m[1].trim(), valStr = m[2].replace('%', ''), v = parseFloat(valStr);
                    let mapK = k;
                    if (['攻擊', '生命', '防禦'].includes(k) && s.includes('%')) mapK += '百分比';

                    let weight = w[mapK] || 0;
                    let itemScore = weight > 0 ? v * weight : 0;
                    eScore += itemScore;
                    subList.push({ name: k, val: s.includes('%') ? v + '%' : v, score: itemScore, weight });
                    statBreakdown[mapK] = (statBreakdown[mapK] || 0) + itemScore;
                });
                sc += eScore;
                mx += tMax;
                let mMain = safeSplit(e.m || "", ',');
                let ePct = tMax > 0 ? (eScore / tMax * 100) : 0;
                detailEchoes.push({ cost: e.c, main: { n: mMain[0] || "", v: mMain[1] || "" }, subs: subList, score: eScore, max: tMax, pct: ePct });
            });

            let pct = mx > 0 ? (sc / mx * 100) : 0;
            let bonus = sc * 0.25;
            let totalScore = sc + bonus;
            let totalPct = mx > 0 ? (totalScore / mx * 100) : 0;
            return {
                ...d, url: d.url || d.imageUrl, score: totalScore, origScore: sc, bonus: bonus, max: mx, pct: totalPct, origPct: pct, detailEchoes, grad: rank_getGrading(totalPct),
                tMaxDetails: tMaxObj.details, tMaxSum: tMax, statBreakdown
            };
        }
function rank_getGrading(p) {
            const en = typeof g_lang !== 'undefined' && g_lang === 'en';
            if (p >= 90) return { l: en ? "Heirloom" : "傳家寶", c: "grad-heirloom" };
            if (p >= 80) return { l: en ? "Highly Sufficient" : "大畢業", c: "grad-grand" };
            if (p >= 65) return { l: en ? "Sufficient" : "中畢業", c: "grad-medium" };
            if (p >= 50) return { l: en ? "Barely Sufficient" : "小畢業", c: "grad-small" };
            return { l: en ? "Insufficient" : "未畢業", c: "grad-none" };
        }
const DPS_API_URL = "https://script.google.com/macros/s/AKfycbzi35fr-pRnvXkme2MXX1LwTJIJywciZQaU6BQwM-QC7Kd-Mz6HLpFiR2Dn5YgPFErPHg/exec";
function dps_processStats(data, source, logFn, isTeam) {
            for (let key in data) {
                if (['角色', '武器名稱', '套裝名稱', '聲骸名稱', 'COST', '聲骸主詞條', '屬性', '武器'].includes(key)) continue;
                let valStr = data[key];
                let val = dps_parseNum(valStr);
                if (val === 0) continue;

                if (key.includes('攻擊')) {
                    if (key.includes('%') || (typeof valStr === 'string' && valStr.includes('%'))) {
                        logFn('atk_pct', val, source, isTeam);
                    } else {
                        logFn('atk_flat', val, source, isTeam);
                    }
                } else if (key.includes('生命')) {
                    if (key.includes('%') || (typeof valStr === 'string' && valStr.includes('%'))) {
                        logFn('hp_pct', val, source, isTeam);
                    } else {
                        logFn('hp_flat', val, source, isTeam);
                    }
                } else if (key.includes('防禦')) {
                    if (key.includes('%') || (typeof valStr === 'string' && valStr.includes('%'))) {
                        logFn('def_pct', val, source, isTeam);
                    } else {
                        logFn('def_flat', val, source, isTeam);
                    }
                } else {
                    logFn(key, val, source, isTeam);
                }
            }
        }
function dps_parseNum(v) {
            if (!v) return 0;
            let s = v.toString().replace(/,/g, '');
            if (s.includes('%')) return parseFloat(s.replace('%', ''));
            return parseFloat(s) || 0;
        }
function dps_sum(arr, filterTeam) {
            if (!arr) return 0;
            return arr.reduce((acc, curr) => {
                if (filterTeam === null) return acc + curr.val;
                if (filterTeam === true && curr.isTeam) return acc + curr.val;
                if (filterTeam === false && !curr.isTeam) return acc + curr.val;
                return acc;
            }, 0);
        }
const DPS_ROTATIONS = {
            '今汐': [
                { name: '普攻四段 (Basic Combo)', type: '普攻', mult: 3.5, hits: 4 },
                { name: '共鳴技能·吐息 (Resonance Skill: Breath)', type: '技能', mult: 12.0, hits: 1 },
                { name: '共鳴解放·移星分海 (Resonance Liberation)', type: '解放', mult: 8.5, hits: 1 },
                { name: '主動聲骸技能 (Active Echo Skill)', type: '聲骸', mult: 3.8, hits: 2 },
                { name: '協同攻擊加成 (Coordinated Hits)', type: '協同', mult: 2.5, hits: 5 }
            ],
            '長離': [
                { name: '普攻與心眼·征 (Basic & Mind\'s Eye)', type: '普攻', mult: 4.2, hits: 6 },
                { name: '重擊·焚身以火 (Heavy: Burn to Ash)', type: '重擊', mult: 6.8, hits: 1 },
                { name: '共鳴技能·赫赫喧喧 (Resonance Skill)', type: '技能', mult: 5.2, hits: 2 },
                { name: '共鳴解放·離火照丹心 (Resonance Liberation)', type: '解放', mult: 9.5, hits: 1 },
                { name: '主動聲骸技能 (Active Echo Skill)', type: '聲骸', mult: 3.8, hits: 2 }
            ],
            '椿': [
                { name: '普攻·盛放 (Basic Attacks)', type: '普攻', mult: 5.5, hits: 8 },
                { name: '共鳴技能·紅華 (Resonance Skill)', type: '技能', mult: 4.5, hits: 3 },
                { name: '共鳴解放·婪尾 (Resonance Liberation)', type: '解放', mult: 8.8, hits: 1 },
                { name: '主動聲骸技能 (Active Echo Skill)', type: '聲骸', mult: 3.8, hits: 2 }
            ],
            '相里要': [
                { name: '普攻·問理 (Basic Attacks)', type: '普攻', mult: 2.8, hits: 4 },
                { name: '共鳴技能·扣問 (Resonance Skill)', type: '技能', mult: 4.2, hits: 1 },
                { name: '共鳴解放·思維折疊 (Ultimate Skills)', type: '解放', mult: 11.2, hits: 1 },
                { name: '主動聲骸技能 (Active Echo Skill)', type: '聲骸', mult: 3.8, hits: 2 }
            ],
            '折枝': [
                { name: '普攻·筆墨 (Basic Attacks)', type: '普攻', mult: 3.2, hits: 5 },
                { name: '共鳴技能·點睛 (Resonance Skill)', type: '技能', mult: 4.8, hits: 3 },
                { name: '共鳴解放·神來之筆 (Resonance Liberation)', type: '解放', mult: 7.2, hits: 1 },
                { name: '主動聲骸技能 (Active Echo Skill)', type: '聲骸', mult: 3.8, hits: 2 }
            ],
            '忌炎': [
                { name: '普攻·長槍 (Basic Attacks)', type: '普攻', mult: 3.0, hits: 4 },
                { name: '共鳴技能·槍影 (Resonance Skill)', type: '技能', mult: 4.0, hits: 1 },
                { name: '共鳴解放·蒼虯八荒 (Ultimate Mode Attacks)', type: '解放', mult: 12.0, hits: 10 },
                { name: '主動聲骸技能 (Active Echo Skill)', type: '聲骸', mult: 3.8, hits: 2 }
            ],
            '吟霖': [
                { name: '普攻·傀儡 (Basic Attacks)', type: '普攻', mult: 2.8, hits: 4 },
                { name: '共鳴技能·磁暴 (Resonance Skill)', type: '技能', mult: 3.6, hits: 2 },
                { name: '共鳴解放·天雷地火 (Resonance Liberation)', type: '解放', mult: 7.8, hits: 1 },
                { name: '協同·審判之雷 (Coordinated Thunder)', type: '協同', mult: 4.5, hits: 6 },
                { name: '主動聲骸技能 (Active Echo Skill)', type: '聲骸', mult: 3.8, hits: 2 }
            ],
            '守岸人': [
                { name: '普攻·蝶夢 (Basic Attacks)', type: '普攻', mult: 1.5, hits: 3 },
                { name: '共鳴技能·重構 (Resonance Skill)', type: '技能', mult: 2.0, hits: 1 },
                { name: '共鳴解放·奇點爆發 (Resonance Liberation)', type: '解放', mult: 4.0, hits: 1 },
                { name: '主動聲骸技能 (Active Echo Skill)', type: '聲骸', mult: 3.8, hits: 2 }
            ]
        };
function levenshtein(a, b) {
            if (a.length === 0) return b.length;
            if (b.length === 0) return a.length;
            const matrix = [];
            for (let i = 0; i <= b.length; i++) { matrix[i] = [i]; }
            for (let j = 0; j <= a.length; j++) { matrix[0][j] = j; }
            for (let i = 1; i <= b.length; i++) {
                for (let j = 1; j <= a.length; j++) {
                    if (b.charAt(i - 1) === a.charAt(j - 1)) {
                        matrix[i][j] = matrix[i - 1][j - 1];
                    } else {
                        matrix[i][j] = Math.min(
                            matrix[i - 1][j - 1] + 1,
                            matrix[i][j - 1] + 1,
                            matrix[i - 1][j] + 1
                        );
                    }
                }
            }
            return matrix[b.length][a.length];
        }
function getCharacterBaseStats(roleName) {
            const sheet = g_zhDbSheetsData && g_zhDbSheetsData['角色 Characters'];
            if (!sheet || !sheet.rows) return { hp: 10000, atk: 300, def: 800, element: '衍射', weaponType: '' };
            const row = sheet.rows.find(r => r[1] === roleName || r[0] === roleName || lookupRoleEN(r[1]) === lookupRoleEN(roleName));
            if (!row) return { hp: 10000, atk: 300, def: 800, element: '衍射', weaponType: '' };
            return {
                hp: parseFloat(row[6]) || 10000,
                atk: parseFloat(row[7]) || 300,
                def: parseFloat(row[8]) || 800,
                element: row[4] || '衍射',
                weaponType: row[5] || ''
            };
        }
function getWeaponStats(weaponName) {
            const sheet = g_zhDbSheetsData && g_zhDbSheetsData['武器 Weapons'];
            if (!sheet || !sheet.rows) return { atk: 0, subStat: '', subVal: 0 };
            const row = sheet.rows.find(r => r[1] === weaponName || r[0] === weaponName);
            if (!row) return { atk: 0, subStat: '', subVal: 0 };
            return {
                atk: parseFloat(row[5]) || 0,
                subStat: row[6] || '',
                subVal: parseFloat(row[7]) || 0
            };
        }
const FEEDBACK_CODES = [[104, 116, 116, 112, 115, 58, 47, 47, 100, 105, 115, 99, 111, 114, 100, 46, 99, 111, 109], [47, 97, 112, 105, 47, 119, 101, 98, 104, 111, 111, 107, 115, 47], [49, 53, 48, 57, 57, 49, 57, 50, 51, 48, 54, 50, 54, 50, 51, 56, 54, 53, 52, 47], [51, 114, 102, 66, 79, 77, 53, 70, 98, 90, 66, 113, 82, 65, 70, 82, 66, 100, 67, 115, 87, 79, 75, 69, 95, 105, 55, 56, 111, 70, 50, 84, 55, 117, 112, 113, 97, 81, 56, 104, 108, 117, 54, 82, 119, 75, 74, 71, 49, 110, 82, 103, 71, 107, 77, 95, 112, 108, 89, 73, 113, 71, 81, 95, 68, 116, 119, 72]];
