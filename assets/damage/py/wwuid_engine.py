"""WWUID 計算引擎與增量同步：直連 MoonShadow1976/WutheringWavesUID（GitHub Trees API + raw/jsDelivr）。

只抓取計算與傷害表所需的腳本與 JSON（約 9.5 MB，不含圖片與字型），存於 userdata/wwuid_engine/，
採 SHA 比對增量更新與 ETag 快取。訪客與授權用戶皆可使用：
- 聲骸評分：完全對齊 WutheringWavesUID 的主詞條＋副詞條 50 分制（五顆總分 250）與鏈數／套裝條件切檔。
- 傷害表：執行各角色完整技能倍率、武器、合鳴套裝、首位聲骸與主流配隊傷害公式，並回傳每條 Buff 明細。
"""
import concurrent.futures
import functools
import copy
import difflib
import importlib
import json
import logging
import math
import os
import re
import ssl
import sys
import threading
import time
import types
import typing
import urllib.error
import urllib.parse
import urllib.request

_log = logging.getLogger(__name__)

REPO = "MoonShadow1976/WutheringWavesUID"
BRANCH = "master"
TREE_URL = f"https://api.github.com/repos/{REPO}/git/trees/{BRANCH}?recursive=1"
RAW_BASE = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/"
CDN_BASE = f"https://cdn.jsdelivr.net/gh/{REPO}@{BRANCH}/"

ENGINE_SUBDIR = "wwuid_engine"
MANIFEST_FILE = "manifest.json"
REFRESH_SEC = 2 * 86400
MAX_WORKERS = 12

# 只同步權重、數值表與傷算腳本（過濾掉 ~74 MB 的 texture2d 圖檔與機器人指令外殼）
_ALLOW_RE = re.compile(
    r"^WutheringWavesUID/utils/("
    r"calculate\.py"
    r"|expression_evaluator\.py"
    r"|resource/constant\.py"
    r"|api/model(_other)?\.py"
    r"|calc/__init__\.py"
    r"|ascension/[^/]+\.py"
    r"|damage/[^/]+\.py"
    r"|map/calc_score_script\.py"
    r"|map/(id2name|limit|templata|1)\.json"
    r"|map/character/.+\.json"
    r"|map/damage/[^/]+\.py"
    r"|map/detail_json/(char|weapon|echo|sonata)/.+\.json"
    r")$"
)

# ---------------- 繁簡轉換（內建零依賴；環境有 OpenCC 時優先用於傷害標題與 Buff 說明） ----------------
_S2T_PAIRS = (
    "万萬与與专專业業东東丝絲丢丟两兩严嚴丧喪个個临臨丽麗举舉义義乌烏乐樂乔喬习習乡鄉书書买買乱亂争爭于於亏虧云雲亚亞产產亩畝享享亲親亿億仅僅从從仓倉仪儀们們价價众眾优優伙夥会會伟偉传傳伤傷伦倫伪偽伯伯伴伴伸伸似似位位低低住住体體何何余餘佛佛作作你你佣傭佩佩佳佳使使来來例例供供依依侠俠侣侶侦偵侧側侨僑俭儉债債倾傾假假偏偏做做停停健健偶偶偷偷偿償储儲傲傲像像儿兒允允元元兄兄充充先先光光克克免免兑兌入入全全八八公公六六兰蘭共共关關兴興兵兵其其具具典典兹茲养養兼兼兽獸内內册冊再再冒冒写寫军軍农農冠冠冬冬冰冰冲衝决決况況冷冷净淨准準凉涼凌凌减減凝凝几幾凡凡凤鳳凭憑凯凱击擊函函刀刀分分切切刊刊划劃列列刘劉则則刚剛创創初初删刪判判利利别別刮刮到到制製刷刷券券刹剎刺刺刻刻剂劑前前剑劍剔剔剖剖剧劇剩剩剪剪副副割割力力劝勸办辦功功加加务務劣劣动動助助努努劫劫励勵劲勁劳勞势勢勃勃勇勇勉勉勋勳勒勒勤勤匀勻勾勾勿勿包包含含化化北北匙匙匹匹区區医醫十十千千升升午午半半华華协協卑卑卒卒卓卓单單卖賣南南博博卜卜占占卡卡卢盧卫衛印印危危即即却卻卷捲厂廠厅廳历歷厉厲压壓厌厭厕廁厚厚原原去去参參又又叉叉及及友友双雙反反发發叔叔取取受受变變叙敘口口古古句句另另只只叫叫召召可可台臺史史右右叶葉号號司司叹歎吃吃各各合合吉吉吊吊同同名名后後吐吐向向吓嚇吕呂吗嗎君君吞吞吟吟否否吧吧含含听聽启啓吸吸吹吹吻吻吾吾呀呀呆呆呈呈告告呐吶员員呜嗚呢呢周周味味呵呵呼呼命命和和咏詠咨咨咬咬哀哀品品哄哄哇哇哈哈响響哑啞哗嘩哔嗶哥哥哨哨哭哭哲哲唤喚售售唯唯唱唱商商啊啊啡啡啥啥啦啦善善喊喊喜喜喝喝喧喧喵喵喷噴喻喻嗅嗅嘛嘛嘴嘴嘻嘻器器四四回回因因团團园園困困围圍固固国國图圖圆圓圈圈土土圣聖在在地地场場均均坎坎坐坐坑坑块塊坚堅坛壇坝壩坞塢坠墜坡坡坤坤坦坦坪坪垂垂型型垒壘垢垢埃埃埋埋城城域域培培基基堂堂堆堆堕墮堡堡堤堤堪堪堰堰报報塑塑塔塔涂塗塞塞填填尘塵境境增增墨墨壁壁压壓壮壯声聲处處备備复複夏夏夕夕外外多多夜夜够夠大大天天太太夫夫央央失失头頭夸誇夹夾夺奪奇奇奈奈奉奉奋奮奏奏契契奔奔奖獎套套奥奧女女奴奴奶奶她她好好如如妃妃妄妄妆妝妇婦妈媽妖妖妙妙妥妥妨妨妮妮妹妹妹妹妻妻姆姆始始姐姐姐姐姑姑姓姓委委姿姿威威娃娃娅婭娇嬌娘娘娜娜娟娟娴嫻婆婆婚婚婴嬰媒媒嫁嫁嫌嫌嫩嫩子子孔孔孕孕字字存存孙孫学學宅宅宇宇守守安安宋宋完完宏宏宗宗官官宙宙定定宛宛宜宜宝寶实實宠寵审審客客宣宣室室宫宮害害宴宴宵宵家家容容宽寬宾賓宿宿寂寂寄寄密密富富寒寒寝寢察察寡寡实實宁寧寨寨对對寻尋导導寿壽封封射射将將专專尊尊小小少少尔爾尖尖尘塵尚尚尝嘗尤尤就就尸尸尺尺尼尼尽盡尾尾局局层層居居屈屈届屆屋屋屏屏展展属屬屠屠屡屢履履山山岁歲岂豈岗崗岛島岩岩岭嶺岳岳岸岸峡峽峰峰峻峻崇崇崩崩崭嶄嵌嵌川川州州巡巡巢巢工工左左巧巧巨巨巫巫差差己己已已巳巳巴巴巷巷币幣市市布布帅帥师師希希帐帳帕帕帖帖帘簾帝帝带帶席席帮幫常常温溫帽帽幅幅幕幕干幹平平年年并並幸幸幻幻幼幼幽幽广廣庄莊庆慶庇庇床床序序库庫应應底底店店庙廟府府庞龐废廢度度座座庭庭康康庸庸廉廉廊廊延延廷廷建建开開异異弃棄弄弄式式引引弗弗弘弘弛弛弟弟张張弥彌弦弦弧弧弯彎弱弱弹彈强強归歸当當录錄形形彩彩影影役役彻徹彼彼往往征征径徑待待很很律律后後徐徐徒徒得得徘徘徙徙御御微微德德心心必必忆憶忌忌忍忍志志忘忘忙忙忠忠忧憂快快念念忽忽态態怎怎怒怒怕怕怖怖思思怠怠急急性性怨怨怪怪总總恋戀恐恐恒恆恕恕恢恢恨恨恩恩息息恰恰恶惡恼惱悄悄悦悅悉悉悠悠患患悬懸悲悲情情惑惑惜惜惠惠惧懼惨慘惩懲惫憊想想惹惹愁愁愈愈愉愉意意愚愚感感愧愧愿願慈慈慎慎慑懾慕慕慢慢慧慧慰慰慷慷憾憾懂懂懒懶懵懵戏戲成成我我戒戒或或战戰截截戴戴户戶房房所所扁扁扇扇手手才才扎扎扑撲打打托托扣扣执執扩擴扫掃扬揚扭扭扮扮扯扯扰擾扳扳扶扶批批找找承承技技抄抄把把抑抑抓抓投投抗抗折折抚撫抛拋抢搶护護报報披披抬抬抱抱抵抵抹抹抽抽拆拆拉拉拍拍拒拒拔拔拖拖招招拜拜拟擬拥擁拦攔拧擰拨撥择擇括括拭拭拳拳拾拾拿拿持持挂掛指指按按挑挑挖挖挣掙挤擠挥揮挪挪振振挺挺挽挽捂捂捅捅捕捕捞撈损損换換捧捧据據捷捷掀掀扫掃授授掉掉掌掌排排探探接接控控推推掩掩措措描描提提插插握握挥揮援援搅攪搜搜搞搞搬搬搭搭携攜摄攝摆擺摇搖摊攤摔摔摘摘摧摧摩摩摸摸撑撐撒撒撞撞撤撤播播撰撰撼撼操操擒擒擎擎擦擦攀攀支支收收改改攻攻放放政政故故效效敌敵敏敏救救敕敕教教敛斂敝敝敢敢散散敦敦敬敬数數敲敲整整敷敷文文斑斑斗鬥料料斜斜斤斤斥斥斩斬断斷斯斯新新方方施施旁旁旅旅旋旋族族旗旗无無既既日日旦旦旧舊旨旨早早旬旬时時旺旺昂昂昆昆昊昊昌昌明明昏昏易易昔昔星星期期春春昨昨昭昭是是昼晝显顯晃晃晋晉晒曬晓曉晕暈晚晚晨晨普普景景晴晴晶晶智智暂暫暑暑暖暖暗暗暮暮暴暴曙曙曝曝曲曲更更书書曹曹曼曼曾曾替替最最月月有有朋朋服服朗朗望望朝朝期期木木未未末末本本术術朱朱朴朴朵朵机機朽朽杀殺杂雜权權杆杆杉杉李李材材村村杖杖杜杜束束条條来來杨楊杯杯杰傑松松板板极極构構析析林林果果枝枝枢樞枪槍枫楓枯枯架架柏柏某某染染柔柔柜櫃查查柱柱柳柳标標栈棧栋棟栏欄树樹校校样樣核核根根格格桂桂桃桃框框案案桌桌桐桐桑桑档檔桥橋桦樺桨槳桩樁梦夢械械梵梵检檢棉棉棋棋棒棒棚棚森森棱稜棵棵植植椒椒椰椰椅椅楼樓概概榄欖榜榜模模糊糊横橫樱櫻橙橙欠欠次次欢歡欣欣欧歐欲欲欺欺款款歇歇歉歉歌歌止止正正此此步步武武歧歧歪歪岁歲历歷归歸死死歼殲残殘殊殊殉殉段段殷殷殿殿毁毀毅毅母母每每毒毒比比毕畢毛毛毫毫氏氏民民气氣氢氫氧氧水水永永求求汇匯汉漢汗汗汝汝江江池池污污汤湯汪汪汹洶汽汽沁沁沃沃沈沈沉沉沐沐沙沙沛沛沟溝没沒沧滄沥瀝河河沸沸油油治治沼沼沿沿泉泉泊泊法法泛泛泡泡泡泡波波泣泣泥泥注注泪淚泰泰泳泳泽澤洁潔洋洋洒灑洗洗洛洛洞洞津津洪洪活活洽洽派派流流浅淺浆漿浇澆浊濁测測济濟浏瀏浑渾浓濃浙浙浪浪浮浮浴浴海海浸浸涂塗消消涉涉涌湧润潤涨漲涩澀涯涯液液涵涵淋淋淑淑淘淘淡淡淤淤净淨凌凌沦淪深深深深混混清清渊淵渐漸渔漁渗滲渡渡渣渣温溫港港渴渴游游湖湖湾灣源源溜溜溪溪溶溶溺溺湿濕满滿滤濾滥濫滨濱滩灘滴滴漂漂漆漆漏漏演演漠漠漫漫潜潛潮潮澎澎激激濒瀕灌灌火火灭滅灯燈灰灰灵靈灶灶灾災灿燦炉爐炎炎炮炮炸炸点點炼煉炽熾烂爛烈烈烙烙烘烘烟煙烤烤烦煩烧燒热熱焦焦焰焰然然煌煌煎煎煞煞照照煮煮熊熊熏熏熔熔熙熙熟熟燃燃爆爆爪爪爬爬爱愛爵爵父父爷爷爸爸爽爽片片版版牌牌牙牙牛牛牡牡牢牢牧牧物物牲牲牵牽特特牺犧犀犀犬犬犯犯状狀犹猶狂狂狄狄狐狐狗狗狙狙狠狠独獨狭狹狮獅狱獄狼狼猛猛猜猜猪豬猫貓献獻猴猴玄玄率率玉玉王王玛瑪玩玩玫玫环環现現玲玲玻玻珊珊珍珍珠珠班班球球理理琉琉琐瑣琢琢琴琴琵琵琶琶瑞瑞瑟瑟瑰瑰瑶瑤璃璃瓜瓜瓦瓦瓶瓶甘甘甚甚甜甜生生用用甩甩田田由由甲甲申申电電男男甸甸画畫畅暢界界畏畏留留略略番番异異当當疆疆疏疏疑疑疗療疫疫疯瘋疾疾病病症症痕痕痛痛痴痴登登白白百百的的皆皆皇皇皮皮盈盈益益盏盞盐鹽监監盒盒盔盔盖蓋盗盜盘盤盛盛盟盟目目盲盲直直相相盾盾省省眉眉看看真真眠眠眼眼着着睁睜睛睛睡睡督督瞄瞄瞬瞬瞳瞳矛矛矣矣知知矩矩矫矯短短石石矿礦码碼砂砂砌砌砍砍研研砖磚破破砾礫础礎硕碩硝硝硬硬确確碎碎碗碗碧碧碰碰碳碳磁磁磨磨磷磷示示礼禮社社祈祈祖祖祝祝神神祟祟祥祥票票祭祭禁禁祸禍福福秀秀私私秋秋科科秒秒秘秘租租秤秤秦秦秩秩积積称稱移移稀稀程程稍稍税稅稚稚稳穩稿稿穗穗究究穷窮穹穹空空穿穿突突窃竊窄窄窗窗窝窩窥窺立立站站竞競竟竟章章童童竭竭端端竹竹笑笑笔筆符符笨笨第第笼籠等等等等筋筋筑築答答策策筛篩算算管管箭箭箱箱篇篇简簡筹籌签簽篮籃米米类類粉粉粒粒粗粗粘粘精精糊糊糕糕糖糖系系素素索索紧紧紫紫累累繁繁纠糾红紅纤纖约約级級纪紀纬緯纯純纲綱纳納纵縱纷紛纸紙纹紋纺紡纽紐线線练練组組绅紳细細织織终終绊絆绍紹经經绑綁结結绕繞绘繪给給绚絢络絡绝絕绞絞统統丝絲绢絹继繼绩績绪緒续續绮綺绯緋绰綽绳繩维維绵綿综綜绽綻绿綠缀綴缓緩编編缘緣缠纏缩縮缴繳缸缸缺缺罐罐网網罕罕罗羅罚罰罢罷罩罩罪罪置置署署羊羊美美群群羽羽翁翁翅翅翌翌习習翠翠翡翡翻翻翼翼耀耀老老考考者者而而耍耍耐耐耗耗耳耳耶耶聊聊职職联聯聘聘聚聚闻聞聪聰肃肅肆肆肉肉肌肌肖肖肚肚肝肝股股肢肢肥肥肩肩肯肯育育肺肺肾腎肿腫胃胃胆膽背背胎胎胖胖胜勝胞胞胡胡脉脈脊脊脏臟脑腦脚腳脱脫脸臉脾脾腊臘腐腐腔腔腕腕腰腰腹腹腾騰腿腿臂臂臆臆臣臣自自臭臭至至致致舌舌舍舍舒舒舞舞舟舟航航般般舰艦舱艙良良色色艳豔艺藝艾艾节節芒芒芝芝芬芬芭芭花花芳芳芹芹芽芽苍蒼苏蘇苑苑苔苔苗苗苛苛若若苦苦英英茂茂范范茅茅茎莖茧繭茨茨茫茫茶茶草草荒荒荣榮药藥荷荷莉莉莎莎莫莫莱萊莲蓮获獲莹瑩莺鶯莽莽菇菇菊菊菌菌菜菜菩菩华華菱菱菲菲萃萃萌萌萍萍萎萎萝蘿萤螢营營萧蕭萨薩落落著著葛葛葡葡董董葬葬葱葱葵葵蒂蒂蒙蒙蓉蓉蓝藍蓄蓄薄薄薪薪薯薯藏藏藤藤虎虎虑慮虐虐虚虛虫蟲虹虹蚀蝕蛮蠻蜂蜂蜜蜜蝶蝶融融蠢蠢血血行行衍衍衔銜街街衡衡衣衣补補表表袋袋袍袍袖袖被被袭襲裁裁裂裂装裝裕裕裤褲西西要要覆覆见見观觀规規视視览覽觉覺角角解解触觸言言誉譽誓誓警警计計订訂认認讨討让讓训訓议議讯訊记記讲講讳諱许許论論讼訟讽諷设設访訪诀訣证證评評识識诉訴词詞译譯试試诗詩诚誠话話诞誕询詢该該详詳语語误誤诱誘说說请請诸諸诺諾读讀课課谁誰调調谅諒谈談谊誼谋謀谍諜谎謊谐諧谓謂谜謎谢謝谨謹谱譜谷谷豆豆象象豪豪貌貌贝貝贞貞负負贡貢财財责責贤賢败敗账賬货貨质質贩販贪貧贫貧购購贮貯贯貫贱賤贴貼贵貴贷貸贸貿费費贺賀贼賊贾賈资資赏賞赐賜赔賠赖賴赚賺赛賽赞贊赠贈赢贏赤赤赫赫走走赴赴赵趙赶趕起起趁趁超超越越趋趨足足跃躍跌跌跑跑距距跟跟跨跨跪跪路路跳跳踏踏踩踩踪蹤身身躲躲躺躺车車轨軌轩軒转轉轮輪软軟轰轟轻輕载載较較辅輔辆輛辈輩辉輝辑輯输輸辛辛辞辭辟闢辨辨辩辯辰辰辱辱边邊辽遼达達迁遷迅迅过過迈邁迎迎运運近近返返还還这這进進远远违違连連迟遲迫迫述述迷迷追追退退送送适適逃逃逆逆选選逊遜透透逐逐递遞途途通通逛逛逝逝速速造造逢逢连連逻邏逼逼遇遇遍遍道道遗遺遥遙遭遭遮遮避避邀邀迈邁还還邑邑邓鄧那那邦邦邪邪邮郵邻鄰郎郎郑鄭部部郭郭都都配配酒酒酷酷酸酸醉醉醒醒采采释釋里裏重重野野量量金金鉴鑒针針钉釘钓釣钙鈣钝鈍钞鈔钟鍾钠鈉钢鋼钥鑰钦欽钧鈞钩鉤钮鈕钱錢钻鑽铁鐵铃鈴铅鉛铜銅铭銘铲鏟银銀铸鑄铺鋪链鏈销銷锁鎖锅鍋锋鋒错錯锡錫锦錦键鍵镇鎮镜鏡长長门門闪閃闭閉问問闯闖闲閒间間闷悶闹鬧闻聞阀閥阁閣阅閱阐闡队隊防防阳陽阴陰阵陣阶階阻阻阿阿附附际際陆陸陈陳陋陋降降限限院院除除陨隕险險陪陪陵陵陶陶陷陷隅隅隆隆随隨隐隱隔隔隙隙障障难難雀雀雁雁雄雄雅雅集集雇雇雌雌雕雕雨雨雪雪雯雯零零雷雷雾霧需需震震霍霍霓霓霜霜霞霞露露霸霸青青静靜非非靠靠面面革革靴靴靶靶鞋鞋鞍鞍韦韋韩韓音音韵韻页頁顶頂项項顺順须須顽頑顾顧顿頓预預领領颇頗颈頸频頻颗顆题題额額颜顏颠顛颤顫风風飘飄飞飛食食餐餐饥饑饭飯饮飲饰飾饱飽饲飼饼餅饵餌饶饒饺餃首首香香马馬驱驅驳駁驻駐驼駝驾駕骂罵骄驕骆駱验驗骑騎骗騙骚騷骤驟骨骨髓髓高高鬼鬼魂魂魄魄魅魅魔魔鱼魚鲁魯鲜鮮鸣鳴鸭鴨鸿鴻鹅鵝鹰鷹鹿鹿麦麥麻麻黄黃黎黎黑黑默默鼓鼓鼠鼠鼻鼻齐齊齿齒龄齡龙龍龟龜"
)
# 上方表每兩個字為一對（簡→繁），自動濾掉不合法項目並補齊鳴潮專字
_S2T_MAP = {}
_T2S_MAP = {}
for _i in range(0, len(_S2T_PAIRS) - 1, 2):
    _sc, _tc = _S2T_PAIRS[_i], _S2T_PAIRS[_i + 1]
    if _sc != _tc:
        _S2T_MAP[_sc] = _tc
        _T2S_MAP.setdefault(_tc, _sc)
# 鳴潮常見專用簡繁補強
_EXTRA_S2T = {
    "鸣": "鳴", "潮": "潮", "骸": "骸", "烬": "燼", "湮": "湮", "炽": "熾", "绯": "緋", "绮": "綺",
    "弥": "彌", "娅": "婭", "芙": "芙", "莉": "莉", "菈": "菈", "妮": "妮", "咲": "咲", "釉": "釉",
    "瑚": "瑚", "鉴": "鑒", "暝": "暝", "锁": "鎖", "鹤": "鶴", "鹭": "鷺", "鸷": "鷙", "龟": "龜",
    "鳞": "鱗", "猩": "猩", "萤": "螢", "镰": "鐮", "傀": "傀", "鳄": "鱷", "蝎": "蠍", "蜥": "蜥",
    "鬃": "鬃", "雏": "雛", "魇": "魘", "凛": "凜", "冽": "冽", "彻": "徹", "啸": "嘯", "祛": "祛",
    "绝": "絕", "驻": "駐", "匿": "匿", "涛": "濤", "尽": "盡", "戴": "戴", "燎": "燎", "铸": "鑄",
    "调": "調", "焚": "焚", "猎": "獵", "毁": "毀", "跃": "躍", "构": "構", "溯": "溯", "启": "啟",
    "驳": "駁", "唤": "喚", "义": "義", "辑": "輯", "尘": "塵", "邪": "邪", "荡": "蕩", "衔": "銜",
    "镜": "鏡", "瞬": "瞬", "茜": "茜", "赞": "贊", "兰": "蘭", "离": "離", "维": "維", "灯": "燈",
    "陆": "陸", "远": "遠", "灭": "滅", "热": "熱", "电": "電", "导": "導", "气": "氣", "动": "動",
    "风": "風", "云": "雲", "龙": "龍", "铃": "鈴", "剑": "劍", "枪": "槍", "刃": "刃", "铠": "鎧",
    "仪": "儀", "谐": "諧", "链": "鏈", "级": "級", "阶": "階", "态": "態", "击": "擊", "伤": "傷",
    "暴": "暴", "效": "效", "率": "率", "疗": "療", "御": "禦", "护": "護", "盾": "盾", "层": "層",
    "叠": "疊", "发": "發", "放": "放", "获": "獲", "提": "提", "升": "升", "降": "降", "无": "無",
    "视": "視", "抗": "抗", "减": "減", "增": "增", "加": "加", "倍": "倍", "总": "總", "期": "期",
    "望": "望", "单": "單", "队": "隊", "友": "友", "延": "延", "奏": "奏", "变": "變", "回": "回",
    "路": "路", "解": "解", "普": "普", "重": "重", "技": "技", "能": "能", "常": "常", "固": "固",
    "专": "專", "武": "武", "套": "套", "装": "裝", "件": "件", "满": "滿", "精": "精", "炼": "煉",
    "协": "協", "同": "同", "异": "異", "变": "變", "时": "時", "岁": "歲", "稔": "稔", "苍": "蒼",
    "千": "千", "嶂": "嶂", "涛": "濤", "枢": "樞", "掣": "掣", "傀": "傀", "涟": "漣", "漪": "漪",
    "澜": "瀾", "录": "錄", "琼": "瓊", "冰": "冰", "绡": "綃", "诀": "訣", "渊": "淵", "骤": "驟",
    "咏": "詠", "叹": "歎", "驻": "駐", "烟": "煙", "帧": "幀", "栖": "棲", "饮": "飲", "阙": "闕",
    "玄": "玄", "华": "華", "启": "啟", "荣": "榮", "光": "光", "焰": "焰", "痕": "痕", "锋": "鋒",
    "驭": "馭", "冕": "冕", "权": "權", "昙": "曇", "仪": "儀", "轨": "軌", "渡": "渡", "凋": "凋",
    "频": "頻", "移": "移", "赦": "赦", "录": "錄", "穹": "穹", "洑": "洑", "奕": "奕", "锚": "錨",
    "序": "序", "裁": "裁", "航": "航", "旅": "旅", "迹": "跡", "归": "歸", "孤": "孤", "军": "軍",
    "镭": "鐳", "变": "變", "誓": "誓", "镇": "鎮", "屈": "屈", "冠": "冠", "景": "景", "永": "永",
    "续": "續", "坍": "坍", "缩": "縮", "灼": "灼", "寓": "寓", "诗": "詩", "苍": "蒼", "翼": "翼",
    "琅": "琅", "冥": "冥", "穿": "穿", "舞": "舞", "彩": "彩", "乐": "樂", "双": "雙", "察": "察",
    "眠": "眠", "涟": "漣", "溢": "溢", "荧": "熒", "辉": "輝", "蜃": "蜃", "逝": "逝", "碎": "碎",
    "魂": "魂", "悖": "悖", "论": "論", "喷": "噴", "叙": "敘", "别": "別", "阳": "陽", "擎": "擎",
    "诸": "諸", "啸": "嘯", "悲": "悲", "剧": "劇", "钢": "鋼", "裁": "裁", "破": "破", "障": "障",
    "袍": "袍", "泽": "澤", "脉": "脈", "冲": "衝", "万": "萬", "注": "註", "释": "釋", "拔": "拔",
    "昼": "晝", "骇": "駭", "译": "譯", "尘": "塵", "旋": "旋", "酩": "酩", "酊": "酊", "志": "志",
    "凌": "凌", "馈": "饋", "赠": "贈", "动": "動", "响": "響", "探": "探", "幽": "幽", "守": "守",
    "玻": "玻", "唱": "唱", "呢": "呢", "喃": "喃", "异": "異", "忧": "憂", "赝": "贗", "矮": "矮",
    "核": "核", "盘": "盤", "虚": "虛", "饰": "飾", "尔": "爾", "兹": "茲", "曜": "曜",
    "惊": "驚", "诛": "誅", "炳": "炳", "韶": "韶", "谪": "謫", "仙": "仙", "移": "移",
    "长": "長", "伤": "傷", "击": "擊", "暴": "暴", "后": "後", "里": "里",
}
for _sc, _tc in _EXTRA_S2T.items():
    if _sc != _tc:
        _S2T_MAP[_sc] = _tc
        _T2S_MAP.setdefault(_tc, _sc)

_S2T_TRANS = str.maketrans(_S2T_MAP)
_T2S_TRANS = str.maketrans(_T2S_MAP)
_OPENCC_S2T = None
_OPENCC_T2S = None
_OPENCC_TRIED = False


def _ensure_opencc():
    global _OPENCC_S2T, _OPENCC_T2S, _OPENCC_TRIED
    if _OPENCC_TRIED:
        return
    _OPENCC_TRIED = True
    try:
        import opencc
        _OPENCC_S2T = opencc.OpenCC("s2tw")
        _OPENCC_T2S = opencc.OpenCC("tw2s")
    except Exception:
        pass


def s2t(text):
    """簡體 → 繁體（環境有 OpenCC 時優先，否則用內建字表；確保「鑒」與「暴擊」一致）。"""
    if not text:
        return ""
    text = str(text)
    _ensure_opencc()
    if _OPENCC_S2T is not None:
        try:
            out = _OPENCC_S2T.convert(text)
            return out.replace("鑑心", "鑒心").replace("爆擊", "暴擊")
        except Exception:
            pass
    return text.translate(_S2T_TRANS).replace("鑑心", "鑒心")


def t2s(text):
    """繁體 → 簡體。"""
    if not text:
        return ""
    text = str(text)
    _ensure_opencc()
    if _OPENCC_T2S is not None:
        try:
            return _OPENCC_T2S.convert(text).replace("鉴心", "鉴心")
        except Exception:
            pass
    return text.translate(_T2S_TRANS)


# ---------------- 路徑與清單 ----------------
def engine_dir():
    from app.core.paths import USER_DIR
    return os.path.join(USER_DIR, ENGINE_SUBDIR)


def _manifest_path():
    return os.path.join(engine_dir(), MANIFEST_FILE)


def load_manifest():
    try:
        with open(_manifest_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def is_ready():
    """核心計算檔與角色權重是否已下載齊全。"""
    root = engine_dir()
    must_exist = (
        "WutheringWavesUID/utils/calculate.py",
        "WutheringWavesUID/utils/calc/__init__.py",
        "WutheringWavesUID/utils/damage/damage.py",
        "WutheringWavesUID/utils/map/damage/register.py",
        "WutheringWavesUID/utils/map/id2name.json",
    )
    return all(os.path.isfile(os.path.join(root, p.replace("/", os.sep))) for p in must_exist)


def refresh_due():
    if not is_ready():
        return True
    fetched = float(load_manifest().get("fetched") or 0)
    return time.time() - fetched >= REFRESH_SEC


def status_info():
    m = load_manifest()
    files = m.get("files") or {}
    chars = sum(1 for p in files if p.endswith("/calc.json") and "/default/" not in p)
    dmgs = sum(1 for p in files if "/map/damage/damage_" in p and p.endswith(".py"))
    return {
        "ready": is_ready(),
        "fetched": float(m.get("fetched") or 0),
        "updated": str(m.get("updated") or ""),
        "tree_sha": str(m.get("tree_sha") or "")[:8],
        "file_count": len(files),
        "char_count": chars,
        "damage_count": dmgs,
    }


# ---------------- GitHub 增量同步 ----------------
def _safe_dest(root, rel_path):
    full = os.path.abspath(os.path.join(root, rel_path.replace("/", os.sep)))
    base = os.path.abspath(root)
    if not (full == base or full.startswith(base + os.sep)):
        raise ValueError(f"非法路徑: {rel_path}")
    return full


def _download_blob(rel_path, ctx):
    quoted = urllib.parse.quote(rel_path, safe="/")
    last_err = None
    for base in (RAW_BASE, CDN_BASE):
        url = base + quoted
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "GameZH-HUD"})
                with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
                    return resp.read()
            except Exception as exc:
                last_err = exc
                if attempt == 0:
                    time.sleep(0.3)
    raise RuntimeError(f"下載失敗 {rel_path}: {last_err}")


def sync(force=False, progress=None):
    """透過 GitHub Trees API 檢查變動，只增量下載有異動的檔案。回傳 (是否有更新, 訊息)。"""
    if not force and not refresh_due():
        info = status_info()
        return False, f"WWUID 引擎已是最新（{info['char_count']} 位角色・{info['damage_count']} 份傷害表）"

    from app.core import api_guard

    def _do_sync():
        root = engine_dir()
        os.makedirs(root, exist_ok=True)
        old_manifest = load_manifest()
        old_files = dict(old_manifest.get("files") or {})
        etag = str(old_manifest.get("etag") or "")
        ctx = ssl.create_default_context()

        if progress:
            progress(0, 0, "查詢 GitHub 檔案清單…")

        headers = {"User-Agent": "GameZH-HUD", "Accept": "application/vnd.github+json"}
        if etag and is_ready():
            headers["If-None-Match"] = etag

        req = urllib.request.Request(TREE_URL, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
                new_etag = resp.headers.get("ETag", etag)
                tree_payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 304 and is_ready():
                old_manifest["fetched"] = time.time()
                from app.core.settings import write_json_atomic
                write_json_atomic(_manifest_path(), old_manifest, backup=False)
                info = status_info()
                return False, f"WWUID 引擎無新變動（{info['char_count']} 位角色・{info['damage_count']} 份傷害表）"
            raise

        wanted = {}
        for item in tree_payload.get("tree") or []:
            if item.get("type") == "blob" and _ALLOW_RE.match(item.get("path") or ""):
                wanted[item["path"]] = item.get("sha") or ""
        if not wanted:
            raise RuntimeError("GitHub 檔案清單為空，已保留本機引擎")

        to_fetch = []
        for rel_path, sha in wanted.items():
            dest = _safe_dest(root, rel_path)
            if old_files.get(rel_path) != sha or not os.path.isfile(dest):
                to_fetch.append((rel_path, sha, dest))

        total = len(to_fetch)
        done = 0
        failed = []
        if total > 0:
            if progress:
                progress(0, total, f"增量下載 WWUID 引擎（0 / {total}）…")
            with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
                future_map = {pool.submit(_download_blob, rel, ctx): (rel, sha, dest) for rel, sha, dest in to_fetch}
                for fut in concurrent.futures.as_completed(future_map):
                    rel, sha, dest = future_map[fut]
                    try:
                        raw = fut.result()
                        os.makedirs(os.path.dirname(dest), exist_ok=True)
                        tmp = dest + ".tmp"
                        with open(tmp, "wb") as fp:
                            fp.write(raw)
                        os.replace(tmp, dest)
                        old_files[rel] = sha
                    except Exception as exc:
                        _log.warning("WWUID 同步單檔失敗 %s: %s", rel, exc)
                        failed.append(rel)
                    done += 1
                    if progress and (done % 10 == 0 or done == total):
                        progress(done, total, f"增量下載 WWUID 引擎（{done} / {total}）…")

        if failed:
            # 關鍵檔失敗就視為本次同步失敗；非關鍵檔若超過 5 個也失敗
            if len(failed) > 5 or any(f.endswith(".py") for f in failed):
                raise RuntimeError(f"有 {len(failed)} 個引擎檔下載失敗，請稍後重試")

        # 清理上游已刪除的舊檔
        removed = 0
        for stale in set(old_files) - set(wanted):
            try:
                p = _safe_dest(root, stale)
                if os.path.isfile(p):
                    os.remove(p)
                    removed += 1
            except OSError:
                pass
            old_files.pop(stale, None)

        new_manifest = {
            "repo": REPO,
            "branch": BRANCH,
            "etag": new_etag,
            "tree_sha": str(tree_payload.get("sha") or ""),
            "fetched": time.time(),
            "updated": time.strftime("%Y-%m-%d %H:%M"),
            "files": {k: old_files[k] for k in wanted if k in old_files},
        }
        from app.core.settings import write_json_atomic
        write_json_atomic(_manifest_path(), new_manifest, backup=False)

        changed = total > 0 or removed > 0
        if changed:
            reload_engine()
        info = status_info()
        verb = f"更新 {total} 檔" if total else "已是最新"
        return changed, f"WWUID 引擎{verb}（{info['char_count']} 位角色・{info['damage_count']} 份傷害表）"

    return api_guard.run("wwuid_engine", _do_sync)


# ---------------- 輕量 Shim（確保 Nuitka 編譯版零額外依賴即可載入 WWUID） ----------------
def _install_msgspec_shim():
    if "msgspec" in sys.modules:
        return
    try:
        importlib.import_module("msgspec")
        return
    except ImportError:
        pass
    mod = types.ModuleType("msgspec")
    UNSET = object()

    class Struct:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    def _field(default=UNSET, **_):
        return default

    json_mod = types.ModuleType("msgspec.json")
    json_mod.decode = lambda buf, *_, **__: json.loads(buf.decode("utf-8") if isinstance(buf, (bytes, bytearray)) else buf)
    json_mod.encode = lambda obj, *_, **__: json.dumps(obj, ensure_ascii=False).encode("utf-8")

    mod.UNSET = UNSET
    mod.UnsetType = type(UNSET)
    mod.Struct = Struct
    mod.field = _field
    mod.json = json_mod
    sys.modules["msgspec"] = mod
    sys.modules["msgspec.json"] = json_mod


def _install_pydantic_shim():
    if "pydantic" in sys.modules:
        return
    try:
        importlib.import_module("pydantic")
        return
    except ImportError:
        pass

    mod = types.ModuleType("pydantic")
    _MISSING = object()

    class _FieldInfo:
        def __init__(self, default=_MISSING, default_factory=None, alias=None, **_):
            self.default = default
            self.default_factory = default_factory
            self.alias = alias

    def Field(default=_MISSING, *, default_factory=None, alias=None, **kwargs):
        return _FieldInfo(default=default, default_factory=default_factory, alias=alias, **kwargs)

    def model_validator(*, mode="after"):
        def deco(fn):
            fn._pydantic_validator_mode = mode
            return fn
        return deco

    def _coerce(ann, val, ns):
        if val is None or ann is None or ann is typing.Any:
            return val
        if isinstance(ann, str):
            try:
                ann = eval(ann, ns)
            except Exception:
                return val
        if isinstance(ann, type) and issubclass(ann, BaseModel):
            if isinstance(val, ann):
                return val
            if isinstance(val, dict):
                return ann.model_validate(val)
            return val
        origin = typing.get_origin(ann)
        args = typing.get_args(ann)
        if origin in (typing.Union, types.UnionType):
            for arg in args:
                if arg is type(None):
                    continue
                if isinstance(arg, type) and issubclass(arg, BaseModel) and isinstance(val, dict):
                    try:
                        return arg.model_validate(val)
                    except Exception:
                        continue
                res = _coerce(arg, val, ns)
                if res is not val:
                    return res
            return val
        if origin is list and isinstance(val, (list, tuple)) and args:
            return [_coerce(args[0], item, ns) for item in val]
        if origin is dict and isinstance(val, dict) and len(args) == 2:
            return {k: _coerce(args[1], v, ns) for k, v in val.items()}
        if ann is int and isinstance(val, str):
            try:
                return int(val)
            except ValueError:
                return val
        if ann is float and isinstance(val, (int, str)):
            try:
                return float(val)
            except ValueError:
                return val
        return val

    class BaseModel:
        def __init__(self, **data):
            cls = type(self)
            # 收集 before validators
            for base in reversed(cls.__mro__):
                for attr in base.__dict__.values():
                    fn = attr.__func__ if isinstance(attr, classmethod) else attr
                    if getattr(fn, "_pydantic_validator_mode", None) == "before":
                        data = fn(cls, data)
            annotations = {}
            defaults = {}
            ns = {}
            for base in reversed(cls.__mro__):
                if base is object or base is BaseModel:
                    continue
                mod_obj = sys.modules.get(base.__module__)
                if mod_obj:
                    ns.update(vars(mod_obj))
                annotations.update(getattr(base, "__annotations__", {}))
                for k, v in base.__dict__.items():
                    if not k.startswith("_") and not callable(v) and not isinstance(v, (classmethod, staticmethod, property)):
                        defaults[k] = v

            for field_name, ann in annotations.items():
                finfo = defaults.get(field_name, _MISSING)
                alias = finfo.alias if isinstance(finfo, _FieldInfo) else None
                if field_name in data:
                    val = data[field_name]
                elif alias and alias in data:
                    val = data[alias]
                elif isinstance(finfo, _FieldInfo):
                    if finfo.default_factory is not None:
                        val = finfo.default_factory()
                    elif finfo.default is not _MISSING:
                        val = finfo.default
                    else:
                        val = None
                elif finfo is not _MISSING:
                    val = copy.deepcopy(finfo) if isinstance(finfo, (list, dict, set)) else finfo
                else:
                    val = None
                setattr(self, field_name, _coerce(ann, val, ns))
            for k, v in data.items():
                if not hasattr(self, k):
                    setattr(self, k, v)

        @classmethod
        def model_validate(cls, obj):
            if isinstance(obj, cls):
                return obj
            if isinstance(obj, dict):
                return cls(**obj)
            return cls(root=obj)

        def model_dump(self):
            def _dump(x):
                if isinstance(x, BaseModel):
                    return {k: _dump(v) for k, v in x.__dict__.items()}
                if isinstance(x, list):
                    return [_dump(i) for i in x]
                if isinstance(x, dict):
                    return {k: _dump(v) for k, v in x.items()}
                return x
            return _dump(self)

        dict = model_dump

    class RootModel(BaseModel):
        root: typing.Any = None

        def __class_getitem__(cls, item):
            return type(f"RootModel[{item}]", (cls,), {"__annotations__": {"root": item}})

        def __init__(self, root=None, **kwargs):
            if root is None and "root" in kwargs:
                root = kwargs["root"]
            super().__init__(root=root)

    mod.BaseModel = BaseModel
    mod.Field = Field
    mod.RootModel = RootModel
    mod.model_validator = model_validator
    sys.modules["pydantic"] = mod


def _install_wwuid_stubs(root):
    # 1. gsuid_core.logger
    if "gsuid_core" not in sys.modules:
        gsuid = types.ModuleType("gsuid_core")
        gsuid.__path__ = []
        gsuid_log = types.ModuleType("gsuid_core.logger")
        gsuid_log.logger = logging.getLogger("wwuid")
        gsuid.logger = gsuid_log
        sys.modules["gsuid_core"] = gsuid
        sys.modules["gsuid_core.logger"] = gsuid_log

    # 2. 確保缺失 __init__.py 的子目錄都能當套件載入
    pkg_base = os.path.join(root, "WutheringWavesUID")
    for pkg_name, rel in (
        ("WutheringWavesUID", ""),
        ("WutheringWavesUID.utils", "utils"),
        ("WutheringWavesUID.utils.api", "utils/api"),
        ("WutheringWavesUID.utils.ascension", "utils/ascension"),
        ("WutheringWavesUID.utils.damage", "utils/damage"),
        ("WutheringWavesUID.utils.map", "utils/map"),
        ("WutheringWavesUID.utils.map.damage", "utils/map/damage"),
        ("WutheringWavesUID.utils.resource", "utils/resource"),
    ):
        if pkg_name not in sys.modules:
            pkg = types.ModuleType(pkg_name)
            pkg.__path__ = [os.path.join(pkg_base, rel.replace("/", os.sep))] if rel else [pkg_base]
            pkg.__package__ = pkg_name
            sys.modules[pkg_name] = pkg

    # 3. 輕量 image 與 util 存根（不載入 PIL / httpx / gsuid_core.subscribe）
    img_mod = types.ModuleType("WutheringWavesUID.utils.image")
    img_mod.SPECIAL_GOLD = (234, 183, 4)
    img_mod.WAVES_MOLTEN = (181, 51, 30)
    img_mod.WAVES_SIERRA = (48, 179, 130)
    img_mod.WAVES_VOID = (159, 60, 232)
    sys.modules["WutheringWavesUID.utils.image"] = img_mod

    util_mod = types.ModuleType("WutheringWavesUID.utils.util")

    def format_with_defaults(template, params):
        try:
            return str(template).format(*(params or ()))
        except Exception:
            return str(template)

    util_mod.format_with_defaults = format_with_defaults
    sys.modules["WutheringWavesUID.utils.util"] = util_mod


# ---------------- 動態引擎載入器 ----------------
_engine_lock = threading.RLock()
_engine = None
_id_maps_cache = None


def reload_engine():
    """清空已載入的 WWUID 模組與快取（增量同步後呼叫）。"""
    global _engine, _id_maps_cache
    with _engine_lock:
        _engine = None
        _id_maps_cache = None
        for name in [k for k in list(sys.modules) if k == "WutheringWavesUID" or k.startswith("WutheringWavesUID.")]:
            sys.modules.pop(name, None)


def _load_engine():
    global _engine
    with _engine_lock:
        if _engine is not None:
            return _engine
        if not is_ready():
            return None
        root = engine_dir()
        _install_msgspec_shim()
        _install_pydantic_shim()
        _install_wwuid_stubs(root)
        if root not in sys.path:
            sys.path.insert(0, root)

        calc_mod = importlib.import_module("WutheringWavesUID.utils.calculate")
        wuwa_calc_mod = importlib.import_module("WutheringWavesUID.utils.calc")
        api_model = importlib.import_module("WutheringWavesUID.utils.api.model")
        api_other = importlib.import_module("WutheringWavesUID.utils.api.model_other")
        asc_char = importlib.import_module("WutheringWavesUID.utils.ascension.char")
        asc_weapon = importlib.import_module("WutheringWavesUID.utils.ascension.weapon")
        asc_echo = importlib.import_module("WutheringWavesUID.utils.ascension.echo")
        asc_sonata = importlib.import_module("WutheringWavesUID.utils.ascension.sonata")
        # 補丁：OCR 漏讀聲骸套裝名稱（空字串）時，避免 WavesSonataResult.full_piece_effect() 對空 dict 呼叫 max() 崩潰
        _orig_full_piece = asc_sonata.WavesSonataResult.full_piece_effect

        def _safe_full_piece(self):
            return max((int(k) for k in self.set.keys()), default=0) if getattr(self, "set", None) else 0

        asc_sonata.WavesSonataResult.full_piece_effect = _safe_full_piece
        _orig_get_sonata_detail = asc_sonata.get_sonata_detail

        def _safe_get_sonata_detail(sonata_name):
            if not sonata_name:
                return asc_sonata.WavesSonataResult()
            return _orig_get_sonata_detail(sonata_name)

        asc_sonata.get_sonata_detail = _safe_get_sonata_detail
        wuwa_calc_mod.get_sonata_detail = _safe_get_sonata_detail
        const_mod = importlib.import_module("WutheringWavesUID.utils.resource.constant")
        dmg_abstract = importlib.import_module("WutheringWavesUID.utils.damage.abstract")
        dmg_reg_char = importlib.import_module("WutheringWavesUID.utils.damage.register_char")
        dmg_reg_echo = importlib.import_module("WutheringWavesUID.utils.damage.register_echo")
        dmg_reg_sonata = importlib.import_module("WutheringWavesUID.utils.damage.register_sonata")
        dmg_reg_weapon = importlib.import_module("WutheringWavesUID.utils.damage.register_weapon")
        map_dmg_reg = importlib.import_module("WutheringWavesUID.utils.map.damage.register")
        calc_script = importlib.import_module("WutheringWavesUID.utils.map.calc_score_script")

        # 觸發所有註冊（冪等）
        for fn in (
            getattr(dmg_reg_char, "register_char", None),
            getattr(dmg_reg_echo, "register_echo", None),
            getattr(dmg_reg_sonata, "register_sonata", None),
            getattr(dmg_reg_weapon, "register_weapon", None),
            getattr(map_dmg_reg, "register_damage", None),
        ):
            if callable(fn):
                try:
                    fn()
                except Exception as exc:
                    _log.warning("WWUID 註冊模組警告 %s: %s", fn, exc)

        _engine = {
            "calculate": calc_mod,
            "WuWaCalc": wuwa_calc_mod.WuWaCalc,
            "model": api_model,
            "model_other": api_other,
            "asc_char": asc_char,
            "asc_weapon": asc_weapon,
            "asc_echo": asc_echo,
            "asc_sonata": asc_sonata,
            "constant": const_mod,
            "DamageDetailRegister": dmg_abstract.DamageDetailRegister,
            "calc_script": calc_script,
        }
        return _engine


# ---------------- 角色 / 武器 / 聲骸 / 合鳴 ID 對照 ----------------
_ATTR_ID_TC = {1: "冷凝", 2: "熱熔", 3: "導電", 4: "氣動", 5: "衍射", 6: "湮滅"}
_ATTR_TC_TO_SC = {"冷凝": "冷凝", "熱熔": "热熔", "導電": "导电", "氣動": "气动", "衍射": "衍射", "湮滅": "湮灭"}
_ROVER_ELEMENT_ID = {"衍射": "1502", "湮滅": "1604", "氣動": "1406", "導電": "1310"}
_WEAPON_TYPE_TC = {1: "長刃", 2: "迅刀", 3: "佩槍", 4: "臂鎧", 5: "音感儀"}


def _build_id_maps():
    global _id_maps_cache
    if _id_maps_cache is not None:
        return _id_maps_cache
    eng = _load_engine()
    if eng is None:
        return None
    import ww_static_data as static

    char_data = eng["asc_char"].char_id_data
    weapon_data = eng["asc_weapon"].weapon_id_data
    echo_data = eng["asc_echo"].echo_id_data
    sonata_data = eng["asc_sonata"].sonata_id_data
    id_full = getattr(eng["constant"], "ID_FULL_CHAR_NAME", {})

    # 角色：繁中名 / 簡體名 / 無點名 → char_id
    char_by_name = {}
    char_info = {}  # char_id -> {"id", "tc", "sc", "element", "weapon_type", "star"}
    for cid, raw in char_data.items():
        cid = str(cid)
        sc = str(id_full.get(cid) or raw.get("name") or "")
        tc = str(static.CHARACTERS.get(cid) or s2t(sc))
        if sc == "漂泊者" and cid in id_full:
            sc = id_full[cid]
            tc = s2t(sc)
        elem = _ATTR_ID_TC.get(int(raw.get("attributeId") or 0), "")
        char_info[cid] = {
            "id": cid, "tc": tc, "sc": sc, "element": elem,
            "weapon_type": int(raw.get("weaponTypeId") or 0),
            "star": int(raw.get("starLevel") or 5),
        }
        for key in {tc, sc, tc.replace("·", ""), sc.replace("·", ""), tc.replace("鑒", "鑑"), s2t(sc)}:
            if key:
                char_by_name.setdefault(key, cid)

    # 武器：繁中名 / 簡體名 → weapon_id
    weapon_by_name = {}
    weapon_info = {}
    for wid, raw in weapon_data.items():
        wid = str(wid)
        sc = str(raw.get("name") or "")
        tc = str(static.WEAPONS.get(wid) or s2t(sc))
        weapon_info[wid] = {
            "id": wid, "tc": tc, "sc": sc,
            "type": int(raw.get("type") or 0),
            "star": int(raw.get("starLevel") or 4),
        }
        for key in {tc, sc, tc.replace("·", ""), sc.replace("·", ""), s2t(sc)}:
            if key:
                weapon_by_name.setdefault(key, wid)

    # 聲骸：繁中名 / 簡體名 → echo_id
    echo_by_name = {}
    echo_cost, echo_title = {}, {}
    for eid, raw in echo_data.items():
        eid = str(eid)
        sc = str(raw.get("name") or "")
        st = static.ECHOES.get(eid)
        tc = str(st["name"]) if isinstance(st, dict) and st.get("name") else s2t(sc)
        echo_title[eid] = tc
        if isinstance(st, dict) and st.get("cost"):
            echo_cost[eid] = int(st["cost"])
        for key in {tc, sc, tc.replace("·", ""), sc.replace("·", ""), s2t(sc)}:
            if key:
                echo_by_name.setdefault(key, eid)

    # 合鳴套裝：繁中名 / 簡體名 → 簡體名（WWUID get_sonata_detail 用簡體名查表）
    sonata_sc_by_name = {}
    sonata_tc_by_sc = {}
    tc_to_fetter_id = {v: k for k, v in static.FETTER_GROUPS.items()}
    for sc_name, raw in sonata_data.items():
        sc = str(raw.get("name") or sc_name)
        tc = s2t(sc)
        # 用靜態繁體套裝表精確對齊
        for f_tc in static.FETTER_GROUPS.values():
            if t2s(f_tc) == sc:
                tc = f_tc
                break
        sonata_tc_by_sc[sc] = tc
        for key in {tc, sc, s2t(sc)}:
            if key:
                sonata_sc_by_name[key] = sc

    _id_maps_cache = {
        "char_by_name": char_by_name,
        "char_info": char_info,
        "weapon_by_name": weapon_by_name,
        "weapon_info": weapon_info,
        "echo_by_name": echo_by_name,
        "echo_cost": echo_cost,
        "echo_title": echo_title,
        "sonata_sc_by_name": sonata_sc_by_name,
        "sonata_tc_by_sc": sonata_tc_by_sc,
        "tc_to_fetter_id": tc_to_fetter_id,
    }
    return _id_maps_cache


def resolve_char_id(char_name, element=""):
    """HUD 繁體角色名 → WWUID 角色 ID 字串（如 "1304"），找不到回傳 None。"""
    maps = _build_id_maps()
    if not maps or not char_name:
        return None
    name = str(char_name).strip()
    if name == "漂泊者":
        elem = next((e for e in _ROVER_ELEMENT_ID if e in str(element or "")), "衍射")
        return _ROVER_ELEMENT_ID[elem]
    for probe in (name, name.replace("鑑", "鑒"), name.replace("·", ""), t2s(name), t2s(name).replace("·", "")):
        cid = maps["char_by_name"].get(probe)
        if cid:
            return cid
    return None


def resolve_weapon_id(weapon_name):
    maps = _build_id_maps()
    if not maps or not weapon_name:
        return None
    name = str(weapon_name).strip()
    for probe in (name, name.replace("·", ""), t2s(name), t2s(name).replace("·", "")):
        wid = maps["weapon_by_name"].get(probe)
        if wid:
            return wid
    return None


def resolve_echo_id(echo_name):
    maps = _build_id_maps()
    if not maps or not echo_name:
        return 0
    name = str(echo_name).strip()
    for probe in (name, name.replace("·", ""), t2s(name), t2s(name).replace("·", "")):
        eid = maps["echo_by_name"].get(probe)
        if eid and str(eid).isdigit():
            return int(eid)
    return 0


_ECHO_PREFIX = ((re.compile(r"^共[鸣迥回].?[响迥譬警]?"), "共鸣回响"), (re.compile(r"^[萝夢梦][魔魇]"), "梦魇"), (re.compile(r"^翼相"), "异相"))


def _plain_echo_name(name):
    return re.sub(r"[·・.\s（）()]", "", t2s(str(name or "")))


def match_echo_id(name, cost):
    """名稱讀錯字時（共迥譬天演溯心、奇绽愧印），對到同 COST 裡最像的聲骸；不夠像或有兩個差不多像就回傳 0，不亂猜。"""
    exact = resolve_echo_id(name)
    if exact:
        return exact
    maps = _build_id_maps()
    plain = _plain_echo_name(name)
    if not maps or len(plain) < 2:
        return 0
    family, body = "", plain
    for pattern, proper in _ECHO_PREFIX:
        if pattern.match(plain) and len(pattern.sub("", plain, count=1)) >= 2:
            family, body = proper, pattern.sub("", plain, count=1)
            break
    best = {}
    for key, eid in maps["echo_by_name"].items():
        target = _plain_echo_name(key)
        real_cost = 4 if target.startswith("共鸣回响") else maps["echo_cost"].get(eid, cost)  # 內建資料把這一系列都寫成 1
        if real_cost != cost or not str(eid).isdigit():
            continue
        if family in ("共鸣回响", "梦魇"):  # 字首認得出來：只和同一類的比本名，字首的錯字不影響
            if not target.startswith(family):
                continue
            target = target[len(family):]
        elif target.startswith(("共鸣回响", "梦魇")):
            continue
        score = difflib.SequenceMatcher(None, body, target).ratio()
        best[target] = max(best.get(target, (0, 0)), (score, int(eid)))
    ranked = sorted(best.values(), reverse=True)
    if not ranked or ranked[0][0] < 0.57 or (len(ranked) > 1 and ranked[0][0] - ranked[1][0] < 0.08):
        return 0
    return ranked[0][1]


def _infer_sonatas(known, choices):
    """補上沒讀到的套裝。known＝各顆讀到的套裝（空字串＝沒讀到），choices＝各顆可能的套裝。
    只有一種可能就直接用；有多種時選五顆裡湊得最多件的那一套，分不出來就留空。"""
    result = [name or (options[0] if len(options) == 1 else "") for name, options in zip(known, choices)]
    votes = {}
    for name, options in zip(result, choices):
        for option in ([name] if name else options):
            votes[option] = votes.get(option, 0) + 1
    for index, options in enumerate(choices):
        if result[index] or not options:
            continue
        ranked = sorted(options, key=lambda option: -votes[option])
        if votes[ranked[0]] >= 2 and (len(ranked) == 1 or votes[ranked[0]] > votes[ranked[1]]):
            result[index] = ranked[0]
    return result


def resolve_sonata_sc(sonata_name):
    maps = _build_id_maps()
    if not maps or not sonata_name:
        return ""
    name = str(sonata_name).strip()
    return maps["sonata_sc_by_name"].get(name) or maps["sonata_sc_by_name"].get(t2s(name)) or t2s(name)


def weapons_for_character(char_name, element=""):
    """該角色可用武器清單（同武器類型，5★ 優先、依 ID 倒序），每項為 (wid, tc_name, star)。"""
    maps = _build_id_maps()
    cid = resolve_char_id(char_name, element)
    if not maps or not cid:
        return []
    wtype = maps["char_info"][cid]["weapon_type"]
    items = [
        (wid, info["tc"], info["star"])
        for wid, info in maps["weapon_info"].items()
        if info["type"] == wtype and info["star"] >= 3 and not wid.startswith("8008")
    ]
    items.sort(key=lambda x: (-x[2], -int(x[0]) if x[0].isdigit() else 0))
    return items


def default_weapon_for(char_name, element=""):
    """從 WWUID 內建 limit.json 讀角色預設推薦武器 ID，沒有就取同類型第一把五星武器。"""
    eng = _load_engine()
    cid = resolve_char_id(char_name, element)
    if eng and cid:
        limit_data = getattr(eng["calc_script"], "limit_data", None)
        if isinstance(limit_data, dict):
            entry = limit_data.get(str(cid))
            if isinstance(entry, dict) and entry.get("weaponId"):
                return str(entry["weaponId"])
        elif isinstance(limit_data, list):
            for entry in limit_data:
                if isinstance(entry, dict) and str(entry.get("charId")) == str(cid) and entry.get("weaponId"):
                    return str(entry["weaponId"])
    weapons = weapons_for_character(char_name, element)
    return weapons[0][0] if weapons else None


# ---------------- 詞條格式轉換（HUD 繁體 ↔ WWUID Props 簡體） ----------------
_STAT_HUD_TO_WW = {
    "暴擊": ("暴击", True),
    "暴擊率": ("暴击", True),
    "暴擊傷害": ("暴击伤害", True),
    "攻擊百分比": ("攻击", True),
    "攻擊": ("攻击", False),
    "生命百分比": ("生命", True),
    "生命": ("生命", False),
    "防禦百分比": ("防御", True),
    "防禦": ("防御", False),
    "共鳴效率": ("共鸣效率", True),
    "普攻傷害加成": ("普攻伤害加成", True),
    "重擊傷害加成": ("重击伤害加成", True),
    "共鳴技能傷害加成": ("共鸣技能伤害加成", True),
    "共鳴解放傷害加成": ("共鸣解放伤害加成", True),
    "治療效果加成": ("治疗效果加成", True),
    "冷凝傷害加成": ("冷凝伤害加成", True),
    "熱熔傷害加成": ("热熔伤害加成", True),
    "導電傷害加成": ("导电伤害加成", True),
    "氣動傷害加成": ("气动伤害加成", True),
    "衍射傷害加成": ("衍射伤害加成", True),
    "湮滅傷害加成": ("湮灭伤害加成", True),
    "屬性傷害加成": ("属性伤害加成", True),
}

_WW_MAIN_TO_HUD = {
    "暴击": "暴擊", "暴击伤害": "暴擊傷害", "攻击%": "攻擊百分比", "生命%": "生命百分比",
    "防御%": "防禦百分比", "共鸣效率": "共鳴效率", "治疗效果加成": "治療效果加成",
    "属性伤害加成": "屬性傷害加成",
}
_FIXED_MAIN_BY_COST = {4: ("攻击", "150"), 3: ("攻击", "100"), 1: ("生命", "2280")}
_MAIN_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(%?)")


def _parse_main_prop_str(text, char_attr_sc=""):
    """HUD 主詞條文字（如「暴擊 22.0%」「冷凝傷害加成 30.0%」「攻擊 150」）→ (attributeName, attributeValue)。"""
    text = str(text or "").strip()
    m = _MAIN_NUM_RE.search(text)
    if not m:
        return None
    val_str = m.group(1) + ("%" if m.group(2) == "%" else "")
    is_pct = m.group(2) == "%"
    label = text[:m.start()].strip()
    if label in ("攻擊", "攻击"):
        return "攻击", val_str
    if label in ("生命",):
        return "生命", val_str
    if label in ("防禦", "防御"):
        return "防御", val_str
    if "暴擊傷害" in label or "暴击伤害" in label or "暴傷" in label:
        return "暴击伤害", val_str
    if "暴擊" in label or "暴击" in label:
        return "暴击", val_str
    if "效率" in label:
        return "共鸣效率", val_str
    if "治療" in label or "治疗" in label:
        return "治疗效果加成", val_str
    if "屬性傷害" in label or "属性伤害" in label:
        return (f"{char_attr_sc}伤害加成" if char_attr_sc else "属性伤害加成"), val_str
    for tc_elem, sc_elem in _ATTR_TC_TO_SC.items():
        if tc_elem in label or sc_elem in label:
            return f"{sc_elem}伤害加成", val_str
    mapped = _STAT_HUD_TO_WW.get(label)
    if mapped:
        return mapped[0], (m.group(1) + "%" if (mapped[1] or is_pct) else m.group(1))
    return t2s(label), val_str


def _hud_sub_to_ww_prop(sub):
    name = str(sub.get("name") or "").strip()
    val = float(sub.get("val", sub.get("value", 0)) or 0)
    mapped = _STAT_HUD_TO_WW.get(name)
    if mapped:
        sc_name, is_pct = mapped
        val_str = f"{val:g}%" if is_pct else f"{int(round(val))}"
        return sc_name, val_str
    unit = str(sub.get("unit") or "")
    return t2s(name), f"{val:g}{unit}"


def _build_props_list(echo, eng, char_attr_sc=""):
    """把 HUD 的 echo 轉成 WWUID `Props` 清單（前 2 項為主詞條，其餘為副詞條）。"""
    Props = eng["model"].Props
    cost = int(echo.get("cost") or 1)
    mains = []
    for raw in echo.get("main_stats") or []:
        parsed = _parse_main_prop_str(raw, char_attr_sc)
        if parsed:
            mains.append(Props(attributeName=parsed[0], attributeValue=parsed[1]))
    # 若只有讀到第一主詞條，自動補上第二固定主詞條（滿級數值，未滿級按等級比例估算）
    if len(mains) == 1:
        fixed_name, fixed_max = _FIXED_MAIN_BY_COST.get(cost, ("生命", "2280"))
        lvl = int(echo.get("level") or 25)
        ratio = max(0.2, min(1.0, (lvl + 5) / 30.0)) if lvl < 25 else 1.0
        mains.append(Props(attributeName=fixed_name, attributeValue=str(int(round(float(fixed_max) * ratio)))))
    while len(mains) < 2:
        mains.append(Props(attributeName="未知", attributeValue="0"))
    subs = []
    for sub in echo.get("substats") or []:
        sc_name, val_str = _hud_sub_to_ww_prop(sub)
        subs.append(Props(attributeName=sc_name, attributeValue=val_str))
    return mains[:2], subs


# ---------------- WWUID 權重與 50 分制評分 ----------------
def get_calc_map(char_name, chain=0, sonata="", element="", variant_file=None):
    """取得角色在 WWUID 的 calc.json 權重物件（支援鏈數／套裝條件自動切換）。"""
    eng = _load_engine()
    if eng is None:
        return None
    cid = resolve_char_id(char_name, element)
    maps = _build_id_maps()
    sc_name = maps["char_info"][cid]["sc"] if (maps and cid and cid in maps["char_info"]) else t2s(char_name)

    if variant_file:
        char_dir = eng["calculate"].MAP_PATH / sc_name
        p = char_dir / variant_file
        if p.is_file():
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)

    ctx = {"chain": int(chain or 0)}
    if sonata:
        ctx["ph"] = resolve_sonata_sc(sonata)
    try:
        return eng["calculate"].get_calc_map(ctx, sc_name, cid or 0)
    except Exception as exc:
        _log.debug("get_calc_map 失敗 %s: %s", char_name, exc)
        return None


def calc_variants(char_name, element=""):
    """列出這位角色所有的 calc*.json 變體：[(檔名, 繁體顯示名), ...]。"""
    eng = _load_engine()
    if eng is None:
        return []
    cid = resolve_char_id(char_name, element)
    maps = _build_id_maps()
    sc_name = maps["char_info"][cid]["sc"] if (maps and cid and cid in maps["char_info"]) else t2s(char_name)
    char_dir = eng["calculate"].MAP_PATH / sc_name
    if not char_dir.is_dir():
        return []
    out = []
    for path in sorted(char_dir.glob("calc*.json")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            out.append((path.name, s2t(data.get("name") or path.stem)))
        except Exception:
            continue
    return out


def convert_calc_to_hud_weights(calc_map):
    """把 WWUID calc.json 轉成 HUD 副詞條權重字典與推薦主詞條，供權重頁、機率計算與預覽使用。"""
    if not isinstance(calc_map, dict):
        return {}, {"4": [], "3": [], "1": []}
    sub = calc_map.get("sub_props") or {}
    sw = calc_map.get("skill_weight") or [0, 0, 0, 0]
    while len(sw) < 4:
        sw = list(sw) + [0]
    skill_base = float(sub.get("技能伤害加成") or 0)
    raw_weights = {
        "暴擊": float(sub.get("暴击") or 0),
        "暴擊傷害": float(sub.get("暴击伤害") or 0),
        "攻擊百分比": float(sub.get("攻击%") or 0),
        "攻擊": float(sub.get("攻击") or 0),
        "生命百分比": float(sub.get("生命%") or 0),
        "生命": float(sub.get("生命") or 0),
        "防禦百分比": float(sub.get("防御%") or 0),
        "防禦": float(sub.get("防御") or 0),
        "共鳴效率": float(sub.get("共鸣效率") or 0),
        "普攻傷害加成": round(skill_base * float(sw[0]), 5),
        "重擊傷害加成": round(skill_base * float(sw[1]), 5),
        "共鳴技能傷害加成": round(skill_base * float(sw[2]), 5),
        "共鳴解放傷害加成": round(skill_base * float(sw[3]), 5),
    }
    weights = {k: round(v, 5) for k, v in raw_weights.items() if v > 0}

    mains = {"4": [], "3": [], "1": []}
    main_props = calc_map.get("main_props") or {}
    max_mains = calc_map.get("max_main_props") or {}
    for cost in ("4", "3", "1"):
        picked = []
        # 優先列出 max_main_props 裡的最佳第一主詞條，再補 main_props 中權重最高且 >0 的前兩項
        best = max_mains.get(f"{cost}.1") or []
        if best:
            hud_name = _WW_MAIN_TO_HUD.get(best[0])
            if hud_name and hud_name not in picked:
                picked.append(hud_name)
        c_props = main_props.get(cost) or {}
        ranked = sorted(
            ((k, float(v)) for k, v in c_props.items() if k in _WW_MAIN_TO_HUD and float(v or 0) > 0),
            key=lambda kv: -kv[1],
        )
        top_w = ranked[0][1] if ranked else 0.0
        for k, v in ranked:
            hud_name = _WW_MAIN_TO_HUD[k]
            if hud_name not in picked and v >= top_w * 0.45:
                picked.append(hud_name)
            if len(picked) >= 3:
                break
        mains[cost] = picked
    return weights, mains


def all_character_presets():
    """把所有已下載的 WWUID 角色 calc.json 轉成 {繁體角色名: {"weights", "cost_main_stats", "calc_name"}}。"""
    eng = _load_engine()
    maps = _build_id_maps()
    if eng is None or maps is None:
        return {}
    out = {}
    map_root = eng["calculate"].MAP_PATH
    if not map_root.is_dir():
        return out
    # 建立簡體資料夾名 → 繁體名
    sc_to_tc = {info["sc"]: info["tc"] for info in maps["char_info"].values()}
    for folder in sorted(map_root.iterdir()):
        if not folder.is_dir() or folder.name == "default":
            continue
        calc_file = folder / "calc.json"
        if not calc_file.is_file():
            continue
        try:
            with open(calc_file, "r", encoding="utf-8") as f:
                calc_map = json.load(f)
        except Exception:
            continue
        tc_name = sc_to_tc.get(folder.name) or s2t(folder.name)
        weights, mains = convert_calc_to_hud_weights(calc_map)
        if not weights:
            continue
        out[tc_name] = {
            "weights": weights,
            "cost_main_stats": mains,
            "calc_name": s2t(calc_map.get("name") or folder.name),
        }
    return out


def _effective_sub_weight(stat_hud, calc_map):
    sub = calc_map.get("sub_props") or {}
    sw = calc_map.get("skill_weight") or [0, 0, 0, 0]
    while len(sw) < 4:
        sw = list(sw) + [0]
    skill_base = float(sub.get("技能伤害加成") or 0)
    table = {
        "暴擊": float(sub.get("暴击") or 0),
        "暴擊傷害": float(sub.get("暴击伤害") or 0),
        "攻擊百分比": float(sub.get("攻击%") or 0),
        "攻擊": float(sub.get("攻击") or 0),
        "生命百分比": float(sub.get("生命%") or 0),
        "生命": float(sub.get("生命") or 0),
        "防禦百分比": float(sub.get("防御%") or 0),
        "防禦": float(sub.get("防御") or 0),
        "共鳴效率": float(sub.get("共鸣效率") or 0),
        "普攻傷害加成": skill_base * float(sw[0]),
        "重擊傷害加成": skill_base * float(sw[1]),
        "共鳴技能傷害加成": skill_base * float(sw[2]),
        "共鳴解放傷害加成": skill_base * float(sw[3]),
    }
    return table.get(stat_hud, 0.0)


def score_echo(echo, char_name, chain=0, sonata="", element="", calc_map=None):
    """用 WutheringWavesUID 原版算法計算單顆聲骸分數（滿分 50.00，含主詞條與副詞條）。

    回傳與 HUD scoring.evaluate 相容的結果字典；引擎未就緒或找不到角色時回傳 None。
    """
    eng = _load_engine()
    if eng is None:
        return None
    if calc_map is None:
        calc_map = get_calc_map(char_name, chain=chain, sonata=sonata, element=element)
    if not calc_map:
        return None

    from app.core.gamedata import SUB_STAT_MAX_VALUES, TIER_LOOKUP_TABLE
    from app.core import scoring

    calc_mod = eng["calculate"]
    cid = resolve_char_id(char_name, element) or 0
    maps = _build_id_maps()
    char_attr_sc = ""
    if maps and cid and str(cid) in maps["char_info"]:
        char_attr_sc = _ATTR_TC_TO_SC.get(maps["char_info"][str(cid)]["element"], "")
    elif element:
        char_attr_sc = _ATTR_TC_TO_SC.get(element, "")

    cost = int(echo.get("cost") or 1)
    if cost not in (1, 3, 4):
        cost = 4 if cost > 3 else (3 if cost > 1 else 1)

    mains, subs = _build_props_list(echo, eng, char_attr_sc)
    prop_list = mains + subs
    max_score, props_grade = calc_mod.get_max_score(cost, calc_map)
    if not max_score or max_score <= 0:
        return None

    main_raw = 0.0
    for idx, prop in enumerate(mains):
        entry_raw, _ = calc_mod.calc_phantom_entry(idx, prop, cost, calc_map, char_attr_sc)
        main_raw += entry_raw

    sub_raw = 0.0
    scored_subs = []
    hud_subs = echo.get("substats") or []
    valid, crit, top3_hits = 0, 0, 0
    weights_hud, _ = convert_calc_to_hud_weights(calc_map)
    potentials = sorted(
        ((n, w * SUB_STAT_MAX_VALUES[n]) for n, w in weights_hud.items() if w > 0 and SUB_STAT_MAX_VALUES.get(n, 0) > 0),
        key=lambda x: x[1], reverse=True,
    )
    cutoff = potentials[2][1] if len(potentials) >= 3 else 0.0
    top3 = {n for n, v in potentials if v >= cutoff}

    for sub_idx, (sub_dict, prop) in enumerate(zip(hud_subs, subs)):
        entry_raw, entry_pts = calc_mod.calc_phantom_entry(2 + sub_idx, prop, cost, calc_map, char_attr_sc)
        sub_raw += entry_raw
        sname = sub_dict.get("name", "")
        val = float(sub_dict.get("val", sub_dict.get("value", 0.0)) or 0.0)
        eff_w = _effective_sub_weight(sname, calc_map)
        valid += eff_w > 0
        top3_hits += sname in top3
        crit += sname in ("暴擊", "暴擊傷害")
        scored_subs.append({
            **sub_dict,
            "contrib": entry_raw,
            "weight": eff_w,
            "points": entry_pts,
            "tier": sub_dict.get("tier") or scoring.substat_tier(sname, val),
            "max_tier": sub_dict.get("max_tier") or len(TIER_LOOKUP_TABLE.get(sname) or ()) or 8,
        })

    # 精準使用 WWUID 原版 calc_phantom_score 取得總分與評級
    final_score, score_level = calc_mod.calc_phantom_score(cid, prop_list, cost, calc_map)
    tier_name = str(score_level or "c").upper()
    total_raw = main_raw + sub_raw
    pct = total_raw / max_score * 100.0

    # 計算「+」邊界（WWUID 50 分制下距下一級 ≤ 0.8 分即顯示 +）
    order = ("C", "B", "A", "S", "SS", "SSS")
    tier_text = tier_name
    if tier_name in order:
        idx = order.index(tier_name)
        if idx + 1 < len(props_grade):
            next_score = float(props_grade[idx + 1]) * 50.0
            if 0 < next_score - final_score <= 0.8:
                tier_text = tier_name + "+"

    # 還可得（未開孔的剩餘最優副詞條）與已損失
    used = {s.get("name", "") for s in hud_subs}
    open_slots = max(0, 5 - len(hud_subs))
    future_raw = sum(sorted((v for n, v in potentials if n not in used), reverse=True)[:open_slots])
    lost_raw = max(0.0, max_score - total_raw - future_raw)

    holes = len(hud_subs) or int(echo.get("level") or 0) // 5
    main_pts = math.floor((main_raw / max_score) * 50.0 * 100) / 100
    sub_pts = math.floor((sub_raw / max_score) * 50.0 * 100) / 100

    return {
        "score": round(total_raw, 2),
        "max_theoretical": round(max_score, 2),
        "future_score": round(future_raw, 2),
        "lost_score": round(lost_raw, 2),
        "percentage": round(pct, 2),
        "wwuid_score": float(final_score),
        "wwuid_main_raw": round(main_raw, 4),
        "wwuid_main_points": float(main_pts),
        "wwuid_sub_points": float(sub_pts),
        "wwuid_calc_name": s2t(calc_map.get("name") or ""),
        "score_mode": "wwuid",
        "score_scale": 0.5,
        "tier_name": tier_name,
        "tier_text": tier_text,
        "is_graduation": holes >= 5,
        "scored_substats": scored_subs,
        "_wwuid_hits": (holes, pct, crit, valid, top3_hits),
        "_wwuid_grade_floors": [float(x) * 100.0 for x in props_grade],
    }


def total_grade(total_score, char_name="", chain=0, sonata="", element=""):
    """五顆總分（250 滿分）對應 WWUID 評級（C/B/A/S/SS/SSS）。"""
    eng = _load_engine()
    calc_map = get_calc_map(char_name, chain=chain, sonata=sonata, element=element) if (eng and char_name) else None
    if eng and calc_map:
        try:
            lvl = eng["calculate"].get_total_score_bg(t2s(char_name), float(total_score), calc_map)
            return str(lvl or "c").upper()
        except Exception:
            pass
    ratio = float(total_score or 0) / 250.0
    for floor, name in ((0.84, "SSS"), (0.78, "SS"), (0.70, "S"), (0.60, "A"), (0.48, "B")):
        if ratio >= floor:
            return name
    return "C"


# ---------------- 完整傷害表計算（單人技能 + 主流配隊 + Buff 明細） ----------------
def has_damage_table(char_name, element=""):
    eng = _load_engine()
    cid = resolve_char_id(char_name, element)
    if not eng or not cid:
        return False
    return eng["DamageDetailRegister"].find_class(str(cid)) is not None


def supported_damage_characters():
    """有傷害表腳本的角色繁體名稱清單。"""
    eng = _load_engine()
    maps = _build_id_maps()
    if not eng or not maps:
        return []
    out = []
    seen = set()
    reg = eng["DamageDetailRegister"]
    for cid, info in maps["char_info"].items():
        if reg.find_class(str(cid)) is not None:
            tc = info["tc"]
            if tc not in seen:
                seen.add(tc)
                out.append(tc)
    return out


def _parse_damage_number(text):
    clean = re.sub(r"[^0-9.\-]", "", str(text or ""))
    try:
        return float(clean)
    except ValueError:
        return 0.0


def _skill_levels_from_guide(char_name):
    """若攻略站同步過，優先讀真實技能等級；否則預設全 10。"""
    defaults = {"常态攻击": 10, "共鸣技能": 10, "共鸣回路": 10, "共鸣解放": 10, "变奏技能": 10}
    try:
        import guide_sync
        info = (guide_sync.load().get("characters") or {}).get(char_name) or {}
        for item in info.get("skills") or []:
            sname = str(item.get("name") or "")
            now = item.get("now")
            if now is None:
                continue
            try:
                lvl = max(1, min(10, int(now)))
            except (TypeError, ValueError):
                continue
            if "常態" in sname or "常态" in sname or "普攻" in sname:
                defaults["常态攻击"] = lvl
            elif "共鳴技能" in sname or "共鸣技能" in sname:
                defaults["共鸣技能"] = lvl
            elif "回路" in sname or "迴路" in sname:
                defaults["共鸣回路"] = lvl
            elif "解放" in sname:
                defaults["共鸣解放"] = lvl
            elif "變奏" in sname or "变奏" in sname:
                defaults["变奏技能"] = lvl
    except Exception:
        pass
    return defaults


def _parse_rank_int(rank_value):
    m = re.search(r"([1-5])", str(rank_value or ""))
    return int(m.group(1)) if m else 1


def _parse_level_int(level_value, default=90):
    m = re.search(r"(\d{1,2})", str(level_value or ""))
    if not m:
        return default
    return max(1, min(90, int(m.group(1))))


# 傷害公式的各區：引擎欄位 → 初始值以外的變動都會記到造成它的增益上
_TRACE_FIELDS = (
    "atk_percent", "atk_flat", "life_percent", "life_flat", "def_percent", "def_flat", "crit_rate", "crit_dmg",
    "skill_ratio", "skill_ratio_in_skill_description", "dmg_bonus", "dmg_deepen", "easy_damage", "final_damage",
    "defense_reduction", "defense_ignore", "enemy_resistance",
)


def _snapshot_fields(attr):
    return {name: float(getattr(attr, name, 0) or 0) for name in _TRACE_FIELDS}


def _assign_changes(attr, trace, index=None):
    """把上次之後的數值變動記到第 index 個增益（None＝全部算完了）。

    引擎一個說明對應兩個數值時，沒附說明的那個有時寫在前、有時寫在後；
    數字只出現在前一個增益的說明裡，就算前一個的。
    """
    def mentions(position, value):
        text = str(getattr(attr.effect[position], "element_value", "")) if position is not None and position >= 0 else ""
        return re.search(rf"(?<![\d.]){re.escape(f'{abs(value) * 100:.4g}')}(?:\.0+)?%", text) is not None

    now, old = _snapshot_fields(attr), trace["state"]
    previous = (len(attr.effect) if index is None else index) - 1
    for name in now:
        value = now[name] - old[name]
        if abs(value) <= 1e-9:
            continue
        owner = previous if mentions(previous, value) and not mentions(index, value) else index
        if owner is not None:
            change = trace["changes"].setdefault(owner, {})
            change[name] = change.get(name, 0) + value
    trace["state"] = now


def _install_trace(cls):
    """在引擎的傷害類別外包一層記錄（每次載入引擎只做一次）；沒有開始記錄的物件走原本的流程。

    引擎會把物件複製幾份分別計算，所以記錄只認 owner 本人，複本照常計算、不受影響。
    """
    if cls.__dict__.get("_hud_traced"):
        return
    cls._hud_traced = True

    def active(attr):
        trace = attr.__dict__.get("_hud_trace")
        return trace if trace is not None and trace["owner"] is attr else None

    panel_bonus = cls.set_phantom_dmg_bonus

    @functools.wraps(panel_bonus)
    def traced_panel(self, *args, **kwargs):
        before, result = _snapshot_fields(self), panel_bonus(self, *args, **kwargs)
        trace = active(self)
        if trace is not None:  # 面板自帶的傷害加成不屬於任何增益
            trace["state"] = {name: value + getattr(self, name, 0) - before[name] for name, value in trace["state"].items()}
        return result

    add_effect, crit_damage = cls.add_effect, cls.calculate_crit_damage

    def traced_effect(self, *args, **kwargs):
        trace, before = active(self), len(self.effect)
        result = add_effect(self, *args, **kwargs)
        if trace is not None and len(self.effect) > before:
            _assign_changes(self, trace, len(self.effect) - 1)
        return result

    def traced_crit(self, effect_value=None):
        result = crit_damage(self, effect_value)
        trace = active(self)
        if trace is not None:
            trace["calls"].append((float(effect_value or self.effect_attack), float(result)))
        return result

    cls.add_effect, cls.calculate_crit_damage, cls.set_phantom_dmg_bonus = traced_effect, traced_crit, traced_panel


def _start_trace(attr):
    """開始記錄這一項：changes＝第幾個增益讓哪些欄位加了多少；calls＝每次呼叫傷害公式的（基礎數值, 結果）。"""
    _install_trace(type(attr))
    trace = {"owner": attr, "changes": {}, "calls": [], "state": _snapshot_fields(attr)}
    attr._hud_trace = trace
    return trace


def _damage_zones(attr, trace, crit, expected):
    """這一項的各區數值；拆開重乘和引擎結果對不上的（治療、護盾、多段相加、異常效果）回傳 None。"""
    values = {round(base, 3) for base, _ in trace["calls"]}
    if len(values) != 1 or not trace["calls"][-1][1]:
        return None
    base, result = trace["calls"][-1]
    if abs(result - (crit or expected)) > max(1.5, result * 1e-4):
        return None
    sources = (("攻擊", attr.effect_attack, attr.char_atk + attr.weapon_atk), ("生命", attr.effect_life, attr.char_life),
               ("防禦", attr.effect_def, attr.char_def))
    source, _, white = next((item for item in sources if abs(float(item[1]) - base) < 0.5), ("", 0, 0))
    return {
        "base": base, "source": source, "white": float(white or 0), "multi": float(attr.skill_multi or 0),
        **{name: float(getattr(attr, name, 0) or 0) for name in _TRACE_FIELDS[6:]},
        "character_level": int(attr.character_level), "enemy_level": int(attr.enemy_level),
        "damage_type": str(getattr(attr, "char_damage", "") or ""),
        "always_crit": not crit,  # 引擎只給一個數字的招式（必定暴擊）
    }


def calculate_damage_table(
    char_name,
    echoes,
    *,
    level=90,
    chain=0,
    weapon_name="",
    weapon_id=None,
    weapon_level=90,
    weapon_rank=1,
    skill_levels=None,
    enemy_level=90,
    enemy_resistance=10,
    element="",
):
    """呼叫 WWUID 原版 WuWaCalc + DamageDetailRegister 算出完整傷害表。

    echoes：list[dict] 或 dict[slot_str, dict]（HUD 聲骸格式；依 slot 排序，第 1 顆為首位聲骸）。
    回傳：
      {
        "char_name", "char_id", "element", "weapon_name", "weapon_id", "weapon_rank",
        "level", "chain", "enemy_level", "enemy_resistance",
        "calc_name": str,
        "panel": {生命, 攻擊, 防禦, 共鳴效率, 暴擊, 暴擊傷害, 屬性傷害, 普攻/重擊/技能/解放傷害加成, 治療加成},
        "sonatas": [(繁體套裝名, 件數)],
        "echo_scores": [{"slot", "name", "cost", "score", "grade", "main_pts", "sub_pts"}],
        "total_score": float, "total_grade": str,
        "rows": [{"title", "crit", "expected", "crit_num", "expected_num", "effects": [(t, m)], "stats": {...},
                "zones": 各區數值或 None, "changes": 和 effects 同順序，每個增益改了哪些欄位,
                "team": [隊友名]}],
      }
    """
    eng = _load_engine()
    if eng is None:
        raise RuntimeError("WWUID 引擎尚未下載，請先按「同步 WWUID 引擎」")

    maps = _build_id_maps()
    cid = resolve_char_id(char_name, element)
    if not cid or cid not in maps["char_info"]:
        raise ValueError(f"找不到角色「{char_name}」在 WWUID 中的資料")

    cinfo = maps["char_info"][cid]
    sc_char = cinfo["sc"]
    elem_tc = cinfo["element"]
    elem_sc = _ATTR_TC_TO_SC.get(elem_tc, "")
    level = _parse_level_int(level, 90)
    chain = max(0, min(6, int(chain or 0)))

    # 武器解析
    wid = str(weapon_id) if weapon_id else resolve_weapon_id(weapon_name)
    if not wid or wid not in maps["weapon_info"]:
        wid = default_weapon_for(char_name, elem_tc)
    if not wid or wid not in maps["weapon_info"]:
        raise ValueError(f"找不到「{char_name}」可用的武器資料")
    winfo = maps["weapon_info"][wid]
    weapon_level = _parse_level_int(weapon_level, 90)
    weapon_rank = max(1, min(5, _parse_rank_int(weapon_rank)))

    # 技能等級
    skills_cfg = _skill_levels_from_guide(char_name)
    if isinstance(skill_levels, dict):
        for k, v in skill_levels.items():
            if k in skills_cfg:
                skills_cfg[k] = max(1, min(10, int(v)))

    # 整理 5 顆聲骸（依號位 1~5 排序）
    ordered_echoes = []
    if isinstance(echoes, dict):
        for k in sorted(echoes, key=lambda x: int(x) if str(x).isdigit() else 99):
            e = echoes.get(k)
            if isinstance(e, dict):
                ordered_echoes.append((str(k), e))
    elif isinstance(echoes, (list, tuple)):
        for idx, e in enumerate(echoes, 1):
            if isinstance(e, dict):
                ordered_echoes.append((str(e.get("slot_index") or idx), e))

    M = eng["model"]
    get_breach = eng["asc_char"].get_breach
    role_breach = get_breach(None, level)
    wep_breach = get_breach(None, weapon_level)

    # 建立 EquipPhantom 列表
    equip_list, echo_ids, known_sets, set_choices = [], [], [], []
    for _, echo in ordered_echoes[:5]:
        cost = int(echo.get("cost") or 1)
        eid = match_echo_id(echo.get("name") or "", cost)
        groups = (eng["asc_echo"].echo_id_data.get(str(eid)) or {}).get("group") or {} if eid else {}
        echo_ids.append(eid)
        known_sets.append(resolve_sonata_sc(echo.get("sonata_name") or ""))
        set_choices.append([str(g["name"]) for g in groups.values() if isinstance(g, dict) and g.get("name")]
                           if isinstance(groups, dict) else [])
    final_sets = _infer_sonatas(known_sets, set_choices)
    for (slot_key, echo), eid, sonata_sc in zip(ordered_echoes[:5], echo_ids, final_sets):
        cost = int(echo.get("cost") or 1)
        if cost not in (1, 3, 4):
            cost = 4 if cost > 3 else (3 if cost > 1 else 1)
        mains, subs = _build_props_list(echo, eng, elem_sc)
        equip_list.append(
            M.EquipPhantom(
                phantomProp=M.PhantomProp(
                    phantomId=eid,
                    name=t2s(echo.get("name") or "声骸"),
                    phantomPropId=eid,
                    cost=cost,
                    quality=5,
                    skillDescription="",
                    iconUrl="",
                ),
                cost=cost,
                quality=5,
                level=int(echo.get("level") or 25),
                fetterDetail=M.FetterDetail(
                    groupId=0,
                    name=sonata_sc,
                    iconUrl="",
                    num=0,
                    firstDescription="",
                    secondDescription="",
                ),
                mainProps=mains,
                subProps=subs,
            )
        )

    # 構建 RoleDetailData
    attr_id = next((k for k, v in _ATTR_ID_TC.items() if v == elem_tc), 1)
    chains = [
        M.Chain(name=f"链{i}", order=i, description="", iconUrl="", unlocked=(i <= chain))
        for i in range(1, 7)
    ]
    skill_types = ("常态攻击", "共鸣技能", "共鸣回路", "共鸣解放", "变奏技能", "延奏技能", "谐度破坏")
    skill_list = [
        M.SkillData(
            skill=M.Skill(id=i, type=stype, name=stype, description="", iconUrl=""),
            level=skills_cfg.get(stype, 1),
        )
        for i, stype in enumerate(skill_types, 1)
    ]

    role_detail = M.RoleDetailData(
        role=M.Role(
            roleId=int(cid),
            level=level,
            breach=role_breach,
            roleName=sc_char,
            roleIconUrl="",
            rolePicUrl="",
            starLevel=cinfo["star"],
            attributeId=attr_id,
            attributeName=elem_sc,
            weaponTypeId=cinfo["weapon_type"],
            weaponTypeName=t2s(_WEAPON_TYPE_TC.get(cinfo["weapon_type"], "")),
            acronym="",
            chainUnlockNum=chain,
        ),
        level=level,
        chainList=chains,
        weaponData=M.WeaponData(
            weapon=M.Weapon(
                weaponId=int(wid),
                weaponName=winfo["sc"],
                weaponType=winfo["type"],
                weaponStarLevel=winfo["star"],
                weaponEffectName="",
                weaponIcon="",
            ),
            level=weapon_level,
            breach=wep_breach,
            resonLevel=weapon_rank,
        ),
        phantomData=M.EquipPhantomData(cost=sum(p.cost for p in equip_list), equipPhantomList=equip_list),
        skillList=skill_list,
    )

    enemy_detail = eng["model_other"].EnemyDetailData(
        enemy_level=int(enemy_level),
        enemy_resistance=int(enemy_resistance),
    )

    calc = eng["WuWaCalc"](role_detail, enemy_detail)
    calc.phantom_pre = calc.prepare_phantom()
    calc.phantom_card = calc.enhance_summation_phantom_value(calc.phantom_pre)
    calc.calc_temp = eng["calculate"].get_calc_map(calc.phantom_card, sc_char, int(cid))
    calc.role_card = calc.enhance_summation_card_value(calc.phantom_card)

    # 計算 5 顆聲骸的 WWUID 50 分制評分
    echo_scores = []
    total_score = 0.0
    for (slot_key, echo), phantom in zip(ordered_echoes[:5], equip_list):
        sc_res = score_echo(echo, char_name, chain=chain, sonata=calc.phantom_card.get("ph", ""), element=elem_tc, calc_map=calc.calc_temp)
        s_val = sc_res["wwuid_score"] if sc_res else 0.0
        total_score += s_val
        echo_scores.append({
            "slot": slot_key,
            "name": maps["echo_title"].get(str(phantom.phantomProp.phantomId)) or echo.get("name") or "聲骸",
            "cost": phantom.cost,
            "score": s_val,
            "grade": sc_res["tier_name"] if sc_res else "C",
            "main_pts": sc_res["wwuid_main_points"] if sc_res else 0.0,
            "sub_pts": sc_res["wwuid_sub_points"] if sc_res else 0.0,
        })
    total_score = round(total_score, 2)
    t_grade = total_grade(total_score, char_name, chain=chain, sonata=calc.phantom_card.get("ph", ""), element=elem_tc)

    # 執行傷害表每一項
    damage_entries = eng["DamageDetailRegister"].find_class(str(cid)) or []
    rows = []
    for entry in damage_entries:
        title_sc = str(entry.get("title") or "")
        func = entry.get("func")
        if not callable(func):
            continue
        try:
            attr = calc.card_sort_map_to_attribute(calc.role_card)
            trace = _start_trace(attr)
            crit_str, exp_str = func(attr, role_detail)
            _assign_changes(attr, trace)
            effects, changes = [], []
            for index, eff in enumerate(getattr(attr, "effect", None) or ()):
                msg = getattr(eff, "element_msg", "")
                val = getattr(eff, "element_value", "")
                if msg or val:
                    effects.append((s2t(str(msg)), s2t(str(val))))
                    changes.append(trace["changes"].get(index, {}))
            stats_snap = {
                "atk": round(float(getattr(attr, "effect_attack", 0) or 0), 1),
                "life": round(float(getattr(attr, "effect_life", 0) or 0), 1),
                "def": round(float(getattr(attr, "effect_def", 0) or 0), 1),
                "crit_rate": round(float(getattr(attr, "crit_rate", 0) or 0) * 100, 1),
                "crit_dmg": round(float(getattr(attr, "crit_dmg", 0) or 0) * 100, 1),
                "dmg_bonus": round(float(getattr(attr, "dmg_bonus", 0) or 0) * 100, 1),
                "dmg_deepen": round(float(getattr(attr, "dmg_deepen", 0) or 0) * 100, 1),
                "def_ignore": round(float(getattr(attr, "defense_ignore", 0) or 0) * 100, 1),
                "def_reduce": round(float(getattr(attr, "defense_reduction", 0) or 0) * 100, 1),
                "res": round(float(getattr(attr, "enemy_resistance", 0.1) or 0.1) * 100, 1),
            }
            rows.append({
                "title": s2t(title_sc),
                "crit": str(crit_str),
                "expected": str(exp_str),
                "crit_num": _parse_damage_number(crit_str),
                "expected_num": _parse_damage_number(exp_str),
                "effects": effects,
                "stats": stats_snap,
                "zones": _damage_zones(attr, trace, _parse_damage_number(crit_str), _parse_damage_number(exp_str)),
                "team": [maps["char_info"][str(i)]["tc"] for i in getattr(attr, "teammate_char_ids", None) or ()
                         if str(i) in maps["char_info"]],
                "changes": changes,
            })
        except Exception as exc:
            _log.warning("WWUID 傷害項計算失敗 [%s / %s]: %s", char_name, title_sc, exc)
            rows.append({
                "title": s2t(title_sc),
                "crit": "--",
                "expected": "--",
                "crit_num": 0.0,
                "expected_num": 0.0,
                "effects": [("計算異常", str(exc))],
                "stats": {},
                "zones": None,
                "team": [],
                "changes": [{}],
            })

    rc = calc.role_card
    shuxing_key = f"{elem_sc}伤害加成"
    panel_out = {
        "生命": str(rc.get("生命", "--")),
        "攻擊": str(rc.get("攻击", "--")),
        "防禦": str(rc.get("防御", "--")),
        "共鳴效率": str(rc.get("共鸣效率", "100%")),
        "暴擊": str(rc.get("暴击", "5%")),
        "暴擊傷害": str(rc.get("暴击伤害", "150%")),
        f"{elem_tc}傷害加成": str(rc.get(shuxing_key, "0%")),
        "普攻傷害加成": str(rc.get("普攻伤害加成", "0%")),
        "重擊傷害加成": str(rc.get("重击伤害加成", "0%")),
        "共鳴技能傷害加成": str(rc.get("共鸣技能伤害加成", "0%")),
        "共鳴解放傷害加成": str(rc.get("共鸣解放伤害加成", "0%")),
    }
    sonatas = [
        (maps["sonata_tc_by_sc"].get(item["ph_name"]) or s2t(item["ph_name"]), int(item["ph_num"]))
        for item in (calc.phantom_pre.get("ph_detail") or [])
        if item.get("ph_name")
    ]
    return {
        "char_name": cinfo["tc"],
        "char_id": cid,
        "element": elem_tc,
        "weapon_name": winfo["tc"],
        "weapon_id": wid,
        "weapon_rank": weapon_rank,
        "weapon_level": weapon_level,
        "level": level,
        "chain": chain,
        "skill_levels": skills_cfg,
        "enemy_level": int(enemy_level),
        "enemy_resistance": int(enemy_resistance),
        "calc_name": s2t((calc.calc_temp or {}).get("name") or ""),
        "panel": panel_out,
        "sonatas": sonatas,
        "echo_scores": echo_scores,
        "total_score": total_score,
        "total_grade": t_grade,
        # 資料可靠度：推斷出來的套裝數、認不出名稱的號位、沒有套裝的號位
        "sonata_guessed": sum(bool(final) and not known for final, known in zip(final_sets, known_sets)),
        "unknown_names": [slot for (slot, _), eid in zip(ordered_echoes, echo_ids) if not eid],
        "unknown_sets": [slot for (slot, _), final in zip(ordered_echoes, final_sets) if not final],
        "rows": rows,
    }
