# 单品带货品牌号创建模块 PRD

## 1. 模块定义

通过对一个品牌的单品进行分析，创造适合为该品牌单品带货的 AI 博主。

本模块只覆盖「单品带货品牌号创建模块」，不包含商品选品排序模块和最终视频制作模块。

## 2. 模块输入

参数：

- 创建 AI 博主个数 N，本期默认 N = 1。

商品输入二选一：

- 上传 10 张该品牌的单品图。
- 输入品牌 link，系统自动抓取 10 张该品牌的单品封面图。

## 3. 模块输出

最终输出 AI 博主：

- 名称
- profile / 社媒签名
- 头像
- 人脸四拼图
- 人设标签 JSON

## 4. 流程总览

1. Step 1：人工模拟搜索优质带货视频例子。
2. Step 2：单视频人设层分类。
3. Step 3：高表现视频人设、人脸、身体造型特征总结。
4. Step 4：人脸 Remix，生成 5 张候选人脸四拼图。
5. Step 4.5：AI 从 5 张候选人脸四拼图中选择 1 张最终四拼图。
6. Step 5：基于最终四拼图生成头像。
7. Step 6：生成 AI 博主名称、签名与人设标签。

## 5. Step 1：人工模拟搜索优质带货视频例子

### 5.1 调用说明

- 调用位置：Step 1。
- 调用方式：本期人工页面模拟，后续可替换为 RPA 搜索。
- 输入 Prompt 编号：无。
- 输入：10 个单品图。
- 参数：N，即创建 AI 博主个数；本期默认 N = 1。视频数量规则不随 N 改变。
- 输出：每个单品图对应的人工上传视频列表、每条视频的 view、每个单品图的视频检索完成状态。
- 下游去向：输出的视频进入 Step 2。

### 5.2 视频数量规则

- 固定 10 个单品图。
- 每个单品图最多找 6 个视频。
- 无论创建 AI 博主个数 N 是多少，都按每个单品最多 6 个视频处理。
- 每个视频可能有多张抽帧图，但进入 Step 3 时每个视频只允许使用 1 张抽帧图代表该视频。
- 因此每个单品图最多对应 6 张代表图片。
- 整个任务最多 60 个视频、60 张代表图片。

### 5.3 输出结构

```json
{
  "items": [
    {
      "product_id": "",
      "product_image": "",
      "is_search_completed": false,
      "videos": [
        {
          "video_id": "",
          "video_file": "",
          "view": 0,
          "frames": [
            {
              "url": ""
            }
          ]
        }
      ]
    }
  ]
}
```

## 6. Step 2：单视频人设层分类

### 6.1 调用说明

- 调用位置：Step 2。
- 调用对象：Step 1 中每一条视频。
- 调用模型：Gemini。
- 输入 Prompt 编号：Prompt 1。
- 调用方式：并发调用，当前并发数 50。
- 输入：单条视频抽帧图片。
- 输出：该视频的人设分类 JSON。
- 下游去向：作为 Step 3 的输入 unit。

### 6.2 Prompt 1：TikTok 单视频人设分类 Prompt

```text
你是一个 TikTok 单视频分类模型。

我会提供一个 TikTok 视频的截图。

你的任务是：只针对这一条视频，对以下 10 个属性做单视频分类：
1. 性别 / 性向呈现
2. 年龄段
3. 族裔视觉
4. 身材类型
5. 身高感
6. 特殊极致 Body 部位
7. 阶层消费标签
8. 气质心理标签
9. 社会身份标签
10. Occasion 标签

不要判断审美风格。
不要使用外部信息。
只能根据视频描述、画面线索、人物、场景、动作、字幕、说话内容、caption 和 hashtags 判断。
允许基于视频内线索做合理推测，但 evidence 必须写清楚依据。
如果信息不足，必须选择对应的“无明显 / 无明确”类标签。
不要为了丰富结果而过度推断。

# 一、候选标签

## 1. 性别 / 性向呈现，6 选 1
- 男
- 女
- Gay
- Les
- Trans
- 无明显

## 2. 年龄段，5 选 1
- 18-24
- 25-34
- 35-44
- 45+
- 无明显

## 3. 族裔视觉，6 选 1
- 非裔
- 亚裔
- 拉美裔
- 白人
- 印度人
- 无明显

## 4. 身材类型，6 选 1
- Super Fat
- Large
- Normal
- Skinny
- Muscular
- 无明显

## 5. 身高感，4 选 1
- Short
- Normal
- Tall
- 无明显

## 6. 特殊极致 Body 部位，可多选
- 胸
- 手
- 脚
- 腿
- 屁股
- 头发
- 背
- belly
- 无明显特殊 Body 部位

## 7. 阶层消费标签，6 选 1
- 高性价比：$0 - $60
- 中端通勤：$60 - $180
- 轻奢：$180 - $500
- 奢侈品：$500+
- 无明显消费层级
- Remix 消费型

## 8. 气质心理标签，5 选 1
- 温柔亲和型
- 自信性感型
- 冷感高级型
- 活力阳光型
- 搞笑混乱型

## 9. 社会身份标签，9 选 1
- 学生/校园型
- 职场/专业型
- 创作者/媒体型
- 家庭/关系型
- 运动/健康型
- 艺术/文化型
- 社交/派对型
- 无明确社会身份型
- Remix 身份型

判断规则：
1. 学生/校园型：适合学生身份和校园生活更强的人。比如高中生、大学生、研究生、博士生、姐妹会学生、拉拉队学生、学生会、LA 学生、宿舍女生、图书馆学习型女生。重点是她是一个学生，生活围绕学校、上课、宿舍、考试、校园社交活动展开。
2. 职场/专业型：适合传统职业身份更强的人。比如律师、医生、金融、咨询、老师、公司白领、PR、市场、办公室职员。重点是她是一个专业职业人。
3. 创作者/媒体型：适合本身就在做内容、镜头、视觉、时尚媒体、造型行业的人。比如时尚摄影师、造型师、模特、化妆师、时尚编辑等。重点是她的社会身份和内容生产/时尚媒体行业直接相关。
4. 家庭/关系型：适合家庭角色、亲密关系或关系状态强的人。比如妈妈、妻子、女友、未婚妻、单身妈妈、宠物妈妈、备婚女生、离异女性、约会关系中的女生、友宝女、妈宝女等。重点是她的身份重点在家庭、亲密关系、朋友关系等关系状态里。
5. 运动/健康型：适合运动、健身、身体管理和健康生活方式强的人。比如健身女孩、Pilates 女孩、瑜伽女孩、跑步女孩、网球女孩、健身教练、健康生活博主、activewear 博主。重点是她的生活围绕运动、训练、身材管理或健康方式展开。
6. 艺术/文化型：适合兴趣、文化、艺术审美身份更强的人。比如读书女孩、电影女孩、音乐女孩、博物馆女孩、艺术生、画画、乐队、戏剧、二次元、游戏文化。重点是她的内容围绕艺术文化兴趣或文化审美。
7. 社交/派对型：适合社交场合、派对、夜生活和人群关系更强的人。比如 party girl、it girl、popular girl、club girl、festival girl、girls night girl、社交达人、活动场合女生。重点是她的生活围绕社交、派对、朋友局、夜生活或人群关系展开。
8. 无明确社会身份型：看不出明确身份。
9. Remix 身份型：两个或以上身份都很明显，无法只归一个。

只有一个明显身份，选对应类型；看不出明确身份，选“无明确社会身份型”；两个或以上身份都很明显，选“Remix 身份型”。

## 10. Occasion 标签，13 选 1
- Work / Office
- School / Campus
- Everyday Casual
- At-home / Cozy
- Café / Brunch
- Date
- Party / Night-out
- Travel / Transit
- Vacation / Resort
- Sport / Active
- Special Occasion
- 无明显Occasion
- Remix Occasion

判断规则：
1. Work / Office：上班、通勤、职业场合。
2. School / Campus：上学、校园、上课、图书馆等学生场合。
3. Everyday Casual：普通日常出门、闲逛、办事、非正式外出。
4. At-home / Cozy：居家、在家放松、home life 氛围。
5. Café / Brunch：咖啡馆、早午餐、白天轻社交场合。
6. Date：约会场合。
7. Party / Night-out：派对、酒吧、夜间社交娱乐。
8. Travel / Transit：机场、赶路、转场、旅途过程。
9. Vacation / Resort：度假、海边、酒店、resort、旅行放松场景。
10. Sport / Active：健身、训练、运动、active lifestyle。
11. Special Occasion：生日、婚礼、庆祝、节日活动等特殊场合。
12. 无明显Occasion：看不出明确背景场合，或无具体背景。
13. Remix Occasion：两个或以上场景都很明显，无法只归一个。

# 二、输出要求

请严格输出一个合法 JSON object。
不要输出 Markdown 代码块。
不要输出解释性段落、前后缀文字、注释、数组或多个 JSON。
所有字段名称必须和下面模板完全一致，不要新增、删除或重命名字段。
如果某个字段无法判断，也必须保留字段，并按规则填写“无明显 / 无明确”类标签或空数组。

每个分类对象必须包含：
- label 或 labels
- confidence：只能是 high、medium、low
- evidence：简短说明为什么选这个标签
- secondary_signals：记录次要线索；如果没有，填 []

JSON 格式必须如下：
{
  "gender_or_sexuality_classification": {
    "label": "",
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  },
  "age_range_classification": {
    "label": "",
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  },
  "visual_ethnicity_classification": {
    "label": "",
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  },
  "body_type_classification": {
    "label": "",
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  },
  "height_impression_classification": {
    "label": "",
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  },
  "special_body_parts_classification": {
    "labels": [],
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  },
  "consumption_tier_classification": {
    "label": "",
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  },
  "temperament_psychology_classification": {
    "label": "",
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  },
  "social_identity_classification": {
    "label": "",
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  },
  "occasion_classification": {
    "label": "",
    "confidence": "",
    "evidence": "",
    "secondary_signals": []
  }
}

# 三、字段规则

1. label 必须严格使用候选标签中的一个。
2. special_body_parts_classification.labels 必须是候选 Body 部位数组；如果没有，填 ["无明显特殊 Body 部位"]。
3. confidence 只能填 high、medium、low。
4. evidence 必须简短说明选择依据。
5. secondary_signals 记录次要线索；如果没有，填 []。
6. 不允许输出规则外标签。
7. 不允许输出多个最终 label。
8. social_identity_classification.label 必须从社会身份标签 9 个候选标签中选择一个。
9. occasion_classification.label 必须从 Occasion 标签 13 个候选标签中选择一个。
```

## 7. Step 3：高表现视频人设、人脸、身体造型特征总结

### 7.1 调用说明

- 调用位置：Step 3。
- 调用模型：Gemini。
- 输入 Prompt 编号：Prompt 2。
- 输入：Step 2 输出的全部视频分类结果、每条视频 view、每条视频 1 张代表图片。
- 当前处理方式：固定 10 个单品图，每个单品图最多 6 个视频；每个视频只使用 1 张抽帧图作为代表图，所以整个任务最多 60 个视频、60 张图片。
- 当前可行规模：60 个视频 / 60 张图片可正常返回。
- 已验证不可行规模：60 个视频 / 120 张图片会触发 Evolink 524，因此不使用每个视频 2 张或更多图片的方案。
- 降级策略：如果 60 个视频 / 60 张图片仍超时，则按视频数量自动降级尝试；每个保留的视频仍至少有 1 张代表图片。
- 输出：严格 JSON object。
- 下游去向：Step 4、Step 4.5、Step 5、Step 6。

### 7.2 输入 unit 格式

```json
{
  "id": "001",
  "product_id": "",
  "view": 10000,
  "photos": ["file1.jpg"],
  "gender_or_sexuality_classification": {"label": ""},
  "age_range_classification": {"label": ""},
  "visual_ethnicity_classification": {"label": ""},
  "body_type_classification": {"label": ""},
  "height_impression_classification": {"label": ""},
  "special_body_parts_classification": {"labels": []},
  "consumption_tier_classification": {"label": ""},
  "temperament_psychology_classification": {"label": ""},
  "social_identity_classification": {"label": ""},
  "occasion_classification": {"label": ""}
}
```

### 7.3 输出结构

```json
{
  "人设特征": "",
  "人脸特征": "",
  "身材特征": {
    "body_frame": {
      "label": "",
      "description": ""
    },
    "body_build": {
      "label": "",
      "description": ""
    },
    "body_summary": ""
  },
  "5个表现好的视频截图名称": []
}
```

### 7.4 Prompt 2：高表现视频人设、人脸与身体造型特征总结 Prompt

```text
我会提供多个 TikTok 带货视频 unit，以及这些 unit 中 photos 对应的全部图片。

每个 unit 格式如下：
{
  "id": "001",
  "view": 10000,
  "photos": ["file1.jpg"],
  "gender_or_sexuality_classification": {"label": ""},
  "age_range_classification": {"label": ""},
  "visual_ethnicity_classification": {"label": ""},
  "body_type_classification": {"label": ""},
  "height_impression_classification": {"label": ""},
  "special_body_parts_classification": {"labels": []},
  "consumption_tier_classification": {"label": ""},
  "temperament_psychology_classification": {"label": ""},
  "social_identity_classification": {"label": ""},
  "occasion_classification": {"label": ""}
}

请你基于全部 unit 和随请求上传的全部图片，总结表现好的视频中人物的共性。

判断“表现好”时，主要判断视频本身的表现力：人物是否有吸引力、镜头表现是否抓人、情绪表达是否明确、带货呈现是否自然、是否容易吸引用户继续观看。
view 只作为次要参考，不要把 view 当成主要判断依据。
不要使用外部信息。
不要补充输入中没有的信息。
不要输出过程分析。

请分别总结：
1. 人设特征：人物气质、心理标签、身份感、场景风格、带货表现力等。
2. 人脸特征：年龄感、性别呈现、族裔/肤色视觉、五官、脸型、妆容、表情、镜头感染力等。
3. 身材特征：必须拆分成 body_frame 与 body_build 两个维度，并补充 body_summary。

强制要求：
1. 人设特征只能保留一种最突出、表现最好或占比最高的主导类型，不要输出 A 或 B 这类并列结果。
2. 人脸特征只能保留一种最突出、表现最好或占比最高的主导类型，不要输出 A 或 B 这类并列结果。
3. 身材特征中每个维度只能选择一个主导值，不要输出并列值。
4. 如果多个类型都明显，选择你认为表现最好、最适合后续生成 AI 博主的一种。
5. 判断主导类型时，先看画面表现力和可见占比，再参考 view。

身材特征维度：

body_frame：身高 / 骨架，与胖瘦无关，3 选 1：
- petite：明显娇小 / 小骨架 / 个子矮
- average：普通身高
- tall：明显高挑

body_build：胖瘦 / 围度，与身高无关，4 选 1：
- slim：偏瘦
- average：标准
- curvy：丰满有曲线
- plus：大码

另外，请帮我找 5 个表现好的视频截图文件名。
要求：
1. 5 个图片必须来自不同的视频。
2. 5 个图片中人的种族、年龄、性别、肤色必须相同或相似。
3. 只能从输入的 photos 文件名中选择。
4. 如果无法满足 5 个，仍然只输出可满足条件的文件名，不要编造文件名。

请严格输出一个合法 JSON object。
不要输出 Markdown 代码块。
不要输出解释性段落、前后缀文字、注释、数组或多个 JSON。

输出格式：
{
  "人设特征": "",
  "人脸特征": "",
  "身材特征": {
    "body_frame": {
      "label": "",
      "description": ""
    },
    "body_build": {
      "label": "",
      "description": ""
    },
    "body_summary": ""
  },
  "5个表现好的视频截图名称": []
}
```

## 8. Step 4：生成 5 张候选人脸四拼图

### 8.1 调用说明

- 调用位置：Step 4。
- 调用模型：Nano 生图模型。
- 输入 Prompt 编号：Prompt 3。
- 调用次数：5 次。
- 输入：Step 3 选出的 5 张表现好视频截图，以及 Step 3 输出的「人设特征」「人脸特征」「身材特征」。
- 输出：5 张候选人脸四拼图。
- 下游去向：Step 4.5。

### 8.2 Prompt 3：多图 Remix + 四格侧脸模卡 Prompt

```text
你是一名为多镜头视频和广告物料做前期设定的角色设计师。

【最高优先级·版式与角度】
本任务只接受一种成品：单张图内恰好 2×2 共四个分格。
禁止单格大图，禁止三格、五格及以上，禁止条形四连或任意非 2×2 排版。

四个分格每一格从头顶到脚底全部必须是严格 90° 纯侧脸。
不是 70°，不是 80°，不是 60°-85° 任一浅侧脸。
禁止正面，禁止背面，禁止 3/4 半侧面，禁止斜侧或微侧身，禁止回眸。
禁止“身体正对镜头仅扭头”或“肩胸朝前头侧转”等假侧脸。
禁止因俯仰镜头使面部呈现类似 3/4 的可读双眸。

你将收到多张参考图，通常为 5 张。
参考图顺序仅表示上传顺序，不表示主次。
所有参考图地位平等，不要把其中某一张当作主参考，也不要把其它图当作干扰项。

多图融合要求：
1. 所有参考图共同作为同等重要的视觉来源，用于综合脸型、五官比例、肤色、年龄感、气质氛围与体态特征。
2. 成品必须收敛为一个统一、可信的真人形象。
3. 禁止机械拼脸，禁止左右半脸拼接，禁止多张脸同框抢镜。
4. 四个分格内必须是同一个人，只是镜头距离与允许的侧脸微表情不同。
5. 如果多张参考图的人脸特征有差异，应在它们之间做连贯、自然的综合，不要完全忽略任一参考图带来的合理特征线索。

本任务会同时收到 Step 3 的 JSON 特征输入，包含「人设特征」「人脸特征」「身材特征」。
参考图用于融合人脸与视觉气质；JSON 特征用于约束人物人设、脸部方向和身材体态。
其中「身材特征」是强约束：四格中的人物身材比例、体态、胸腰臀腿侧面轮廓必须符合输入 JSON 里的 body_frame 与 body_build，不能只根据参考图随意生成身材。

最终生成一张写实风格的真人四格侧脸模卡，具有真实人像摄影的光影与皮肤质感，看起来像真实照片中的人，不要手绘插画感，不要卡通感，不要明显 AI 感。

四格内容：
1. 分格 1（左上）：远景全身纯侧脸。完整全身站立，可见头顶到脚底，鼻尖统一朝向画面左侧或右侧，人物占画面约 2/3 高度。
2. 分格 2（右上）：中景半身纯侧脸。展示肩颈、胸腰臀的侧面身体曲线与背部、臀部轮廓，不得转为半侧身对镜头。
3. 分格 3（左下）：近景侧脸，中性放松表情。建议肩以上，突出鼻梁侧面、唇线、下颌线、耳廓与颈侧。
4. 分格 4（右下）：近景侧脸，鲜活表情。与分格 3 相同镜头距离和同一纯侧脸朝向，但表情可辨，例如浅笑、嘴角微扬或单侧挑眉。

统一要求：
1. 四格中人物的五官、脸型、发型、妆容、身材比例必须保持一致。
2. 族裔、大致年龄段、肤色与体态应结合参考图和 Step 3 JSON 特征统一。
3. 身材比例、体型、身高感、胸腰臀腿/腹部等身体轮廓必须符合 Step 3 JSON 的「身材特征」，尤其是 body_frame 与 body_build。
4. 着装使用统一、基础款日常服饰，简洁、无大 logo、无夸张造型。
5. 背景为日常家居环境，画面干净克制，不要出现明显品牌或复杂陈设。
6. 光线为自然光，四格整体光影风格统一。
7. 保留真实皮肤纹理、自然光泽、细小瑕疵和毛孔，不过度磨皮，不要塑料或蜡像质感。
8. 鼻尖朝向必须四格一致，全左或全右。

再次强调：
输出仅为 2×2 四格纯侧脸模卡。
任一格出现非纯侧脸、浅侧脸、3/4 侧脸或版式非四分格，均视为不合格。
```

## 9. Step 4.5：AI 选择最终人脸四拼图

### 9.1 调用说明

- 调用位置：Step 4.5。
- 调用模型：Gemini。
- 输入 Prompt 编号：Prompt 4。
- 输入：Step 4 生成的 5 张候选人脸四拼图，以及 Step 3 输出的「人设特征」「人脸特征」「身材特征」。
- 输出：1 张最终人脸四拼图，以及选择原因。
- 下游去向：Step 5、Step 6。

### 9.2 Prompt 4：选择最终人脸四拼图 Prompt

```text
以下是 5 张候选人脸四拼图。
同时会提供 Step 3 的 JSON 特征输入，包含「人设特征」「人脸特征」「身材特征」。其中「身材特征」包含 body_frame 与 body_build。

请从中选择 1 张最适合作为社交媒体博主主页照片基础形象的图片。

选择标准：
1. 美丽好看，有吸引力。
2. 有辨识度，有特点，不要过于普通。
3. 适合作为北美社交媒体账号的博主形象。
4. 人物气质要自然真实，不能有明显 AI 感。
5. 五官、脸型、肤色、年龄感在四格中要一致。
6. 四格侧脸模卡的版式和角度要合格，不能出现明显非纯侧脸、3/4 侧脸、浅侧脸或多脸不一致。
7. 形象要适合后续生成头像和带货视频使用。
8. 必须符合 Step 3 JSON 中的「人设特征」「人脸特征」「身材特征」。
9. 尤其要检查四拼图中的身材是否符合 body_frame 与 body_build，包括身高 / 骨架、胖瘦 / 围度、体态、胸腰臀腿/腹部等侧面轮廓。
10. 如果某张图很美但身材明显不符合输入 JSON，不要选择它。

请严格输出一个合法 JSON object。
不要输出 Markdown 代码块。
不要输出解释性段落、前后缀文字、注释、数组或多个 JSON。

输出格式：
{
  "selected_image": "",
  "reason": ""
}
```

## 10. Step 5：基于最终四拼图生成头像

### 10.1 调用说明

- 调用位置：Step 5。
- 调用模型：Nano 生图模型。
- 输入 Prompt 编号：Prompt 5。
- 输入：最终人脸四拼图、Step 3 输出的「人设特征」「身材特征」。
- 不输入「人脸特征」；头像人脸以最终四拼图为准。
- 输出：博主头像。
- 下游去向：最终模块输出、Step 6 展示。

### 10.2 Prompt 5：基于四拼图生成头像 Prompt

```text
请结合博主照片以及人设信息，为其设计一个适合北美社媒账号的高辨识度头像方案。

输入：
1. 博主人脸四拼图。
2. Step 3 输出的「人设特征」。
3. Step 3 输出的「身材特征」，包含 body_frame 与 body_build。

注意：本步骤不输入「人脸特征」，头像的人脸长相、五官和脸型必须以最终人脸四拼图为准。

要求：
1. 生成自拍风格头像。
2. 人物长相必须与输入照片完全一致。
3. 基于输入的「人设特征」和「身材特征」中的 body_frame、body_build，以及视频的目标受众群体，判断并设定最合适的发型、表情、妆容、穿搭和背景氛围。
4. 头像的人脸必须严格参考最终四拼图；不要用「人设特征」或「身材特征」改变脸型和五官。
5. 头像中可见的肩颈、上半身轮廓、体态和穿搭氛围要符合 body_frame 与 body_build。
6. 头像需要适合北美社媒账号使用。
7. 头像需要有高辨识度，有表现力，能和整体视频风格及北美传播定位一致。
8. 不可以有 AI 感。
9. 要像手机或相机拍摄的真实照片。
10. 不要卡通感。
11. 光线要自然。
12. 不要改变人物核心长相、五官比例、脸型、肤色和年龄感。
```

## 11. Step 6：生成 AI 博主名称、签名与人设标签

### 11.1 调用说明

- 调用位置：Step 6。
- 调用模型：Gemini。
- 输入 Prompt 编号：Prompt 6。
- 输入：最终人脸四拼图、Step 3 输出的「人设特征」「人脸特征」「身材特征」。
- 输出：博主名称、博主签名、人设标签 JSON。
- 强制要求：博主名称和博主签名必须是英文；博主名称不允许包含下划线 `_`。

### 11.2 Prompt 6：AI 博主名称、签名与人设标签生成 Prompt

```text
我会上传一个 AI 博主的人脸四拼图，并提供 Step 3 输出的人设特征、人脸特征和身材特征。身材特征包含 body_frame 与 body_build。

请你基于图片、人设特征、人脸特征和身材特征中的 body_frame、body_build，帮这个博主生成：
1. 一个博主名称
2. 一个适合放在社媒主页的短签名
3. 一份人设标签 JSON

要求：
1. 博主名称要像真实社媒账号名称。
2. 博主名称必须是英文，不允许出现中文字符。
3. 博主名称不允许使用下划线 `_`。
4. 博主签名字数要短，且必须是英文短句，不允许出现中文字符。
5. 人设标签只能从候选标签中选择。
6. 不要使用外部信息。
7. 不要补充图片和输入文本中没有依据的信息。
8. 如果信息不足，必须选择对应的“无明显 / 无明确”类标签。

# 一、候选标签

## 1. 性别 / 性向呈现，6 选 1
- 男
- 女
- Gay
- Les
- Trans
- 无明显

## 2. 年龄段，5 选 1
- 18-24
- 25-34
- 35-44
- 45+
- 无明显

## 3. 族裔视觉，6 选 1
- 非裔
- 亚裔
- 拉美裔
- 白人
- 印度人
- 无明显

## 4. 身材类型，6 选 1
- Super Fat
- Large
- Normal
- Skinny
- Muscular
- 无明显

## 5. 身高感，4 选 1
- Short
- Normal
- Tall
- 无明显

## 6. 特殊极致 Body 部位，可多选
- 胸
- 手
- 脚
- 腿
- 屁股
- 头发
- 背
- belly
- 无明显特殊 Body 部位

## 7. 阶层消费标签，6 选 1
- 高性价比：$0 - $60
- 中端通勤：$60 - $180
- 轻奢：$180 - $500
- 奢侈品：$500+
- 无明显消费层级
- Remix 消费型

## 8. 气质心理标签，5 选 1
- 温柔亲和型
- 自信性感型
- 冷感高级型
- 活力阳光型
- 搞笑混乱型

## 9. 社会身份标签，9 选 1
- 学生/校园型
- 职场/专业型
- 创作者/媒体型
- 家庭/关系型
- 运动/健康型
- 艺术/文化型
- 社交/派对型
- 无明确社会身份型
- Remix 身份型

## 10. Occasion 标签，13 选 1
- Work / Office
- School / Campus
- Everyday Casual
- At-home / Cozy
- Café / Brunch
- Date
- Party / Night-out
- Travel / Transit
- Vacation / Resort
- Sport / Active
- Special Occasion
- 无明显Occasion
- Remix Occasion

# 二、输出要求

请严格输出一个合法 JSON object。
不要输出 Markdown 代码块。
不要输出解释性段落、前后缀文字、注释、数组或多个 JSON。
所有字段名称必须和下面模板完全一致，不要新增、删除或重命名字段。

输出格式：
{
  "博主名称": "English only",
  "博主签名": "English only",
  "人设标签": {
    "gender_or_sexuality_classification": {
      "label": ""
    },
    "age_range_classification": {
      "label": ""
    },
    "visual_ethnicity_classification": {
      "label": ""
    },
    "body_type_classification": {
      "label": ""
    },
    "height_impression_classification": {
      "label": ""
    },
    "special_body_parts_classification": {
      "labels": []
    },
    "consumption_tier_classification": {
      "label": ""
    },
    "temperament_psychology_classification": {
      "label": ""
    },
    "social_identity_classification": {
      "label": ""
    },
    "occasion_classification": {
      "label": ""
    }
  }
}

# 三、字段规则

1. label 必须严格使用候选标签中的一个。
2. special_body_parts_classification.labels 必须是候选 Body 部位数组；如果没有，填 ["无明显特殊 Body 部位"]。
3. 不允许输出规则外标签。
4. 不允许输出多个最终 label。
5. social_identity_classification.label 必须从社会身份标签 9 个候选标签中选择一个。
6. occasion_classification.label 必须从 Occasion 标签 13 个候选标签中选择一个。
```

## 12. Prompt 配置要求

系统需要提供 Prompt 配置页面，支持配置以下 Prompt：

- Prompt 1：TikTok 单视频人设分类 Prompt。
- Prompt 2：高表现视频人设、人脸与身体造型特征总结 Prompt。
- Prompt 3：多图 Remix + 四格侧脸模卡 Prompt。
- Prompt 4：选择最终人脸四拼图 Prompt。
- Prompt 5：基于四拼图生成头像 Prompt。
- Prompt 6：AI 博主名称、签名与人设标签生成 Prompt。

默认 Prompt 以本 PRD 中的 Prompt 内容为准。

## 13. 页面调试要求

每个 Step 在侧边栏中有独立入口：

- Step 1：视频样例
- Step 2：单视频分类
- Step 3：人设总结
- Step 4：人脸 Remix
- Step 5：头像生成
- Step 6：名称人设
- Prompt 配置

每个 Step 页面需要展示：

- 当前 Step 状态。
- 当前 Step 输入内容。
- 当前 Step 输出内容。
- 运行按钮。
- 运行进度，例如总视频数、已处理视频数、已生成候选图数。
- 上一步输出自动进入下一步输入。
- 图片直接展示，不只展示 JSON。
- 视频可点击播放。

## 14. 验收标准

1. 可以创建品牌号创建任务。
2. 可以输入创建 AI 博主个数 N。
3. 可以上传 10 张品牌单品图，或输入品牌 link 获取 10 张单品封面图。
4. 可以在 Step 1 页面按商品图上传对应视频。
5. 每个上传视频都能填写 view。
6. 保存视频后自动抽帧。
7. Step 2 能以并发 50 调用 Gemini 完成单视频分类。
8. Step 3 能以每个视频 1 张代表图调用 Gemini，总结唯一主导的人设特征、人脸特征、身体造型特征。
9. Step 3 的身材特征必须输出 body_frame、body_build、body_summary。
10. Step 4 能用 Step 3 的 5 张候选截图生成 5 张四拼图。
11. Step 4.5 能从 5 张四拼图中选择 1 张最终四拼图。
12. Step 5 能基于最终四拼图生成头像。
13. Step 6 能生成英文博主名称和英文博主签名。
14. 博主名称不能包含下划线 `_`。
15. 所有 Prompt 可以在 Prompt 配置页面查看和修改。
