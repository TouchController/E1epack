# 自动翻译系统

基于 DeepSeek API 的多语言自动翻译系统，支持 19 种目标语言的高质量游戏本地化翻译。

## 🌟 功能特性

### 🤖 智能翻译引擎

- **DeepSeek API** - 最新的AI模型，同时兼具思考与非思考能力
- **双模式支持**：
  - **思考模式**（默认）：深度推理，翻译质量更高
  - **非思考模式**：快速响应，适合测试和快速验证
- **专业游戏本地化** - 针对Minecraft内容优化的提示词
- **温度0.1设置** - 低温度以保证翻译的确定性与术语一致性

### 🌍 多语言支持

- 目标语言从 `subprojects/Localization-Resource-Pack/languages.json` 动态加载。默认包含 19 种语言（含 `zh_cn`）。
- 如需增删语言，请编辑 `subprojects/Localization-Resource-Pack/languages.json` 并提交 PR；本地运行直接修改该文件即可。

当前默认语言：

- `en_us` - English (US)
- `pt_br` - Portuguese (Brazil)
- `ru_ru` - Russian
- `de_de` - German
- `es_es` - Spanish (Spain)
- `es_mx` - Spanish (Mexico)
- `fr_fr` - French (France)
- `fr_ca` - French (Canada)
- `tr_tr` - Turkish
- `ja_jp` - Japanese
- `ko_kr` - Korean
- `pl_pl` - Polish
- `nl_nl` - Dutch
- `it_it` - Italian
- `id_id` - Indonesian
- `vi_vn` - Vietnamese
- `zh_tw` - Traditional Chinese (Taiwan)
- `zh_hk` - Traditional Chinese (Hong Kong)
- `zh_cn` - Simplified Chinese (China)

### 🔍 质量保证

- **占位符验证** - 自动检查格式化占位符（%s、%n$s等）一致性
- **JSON完整性检查** - 验证翻译结果的键完整性和值类型
- **智能重试机制** - 区分API失败和验证失败，各自独立重试（最多10次），并结合温度调整和思考模式切换策略，确保翻译成功率。
- **详细日志记录** - 每次 LLM 调用的完整请求与响应始终记录到 `.github/scripts/logs/llm/`（无开关），失败原因另汇总于 `error_summary.log`。

### ⚙️ 并发与重试优化

- **并发批处理** - 使用线程池并发执行请求，默认每批 `40` 个键；超出将自动分批并保留上下文片段以提高一致性。
- **独立重试计数** - 对 API 失败与验证失败分别计数，单类失败最多重试 `10` 次，失败总览会在日志中汇总显示。
- **自适应温度与模式** - 验证失败前 `1–5` 次按温度序列 `[1.3, 1.3, 1.2, 1.0, 0.7]` 保持当前模式；之后按同温度序列交替切换思考/非思考模式，帮助稳定结果。
- **进度与批次日志** - 输出批次规模与总进度，失败时记录尝试次数、失败类型与等待回退时间。

### ⚡ 自动化工作流

- **智能触发** - 监听源文件变更自动执行翻译
- **增量翻译** - 只翻译缺失键与源文本变更的键；键重命名直接复用旧译文，已有权威译文的键跳过，多余键自动清理
- **文件保护** - 保留现有高质量翻译，避免覆盖
- **自动提交** - 翻译完成后自动提交到仓库

## 📁 系统架构

```text
assets/ 合并源 → 排除各语言已有权威条目 → DeepSeek API → translate/<lang>.json
                                                              ↓ 构建时被 assets 覆盖
                                                          数据包 zip
```

### 翻译范围与权威条目

- **源**：`assets/<namespace>/lang/*.json` 按命名空间合并，同一键在不同语言下的值合并为数组，全部作为翻译依据。
- **权威条目**：某语言在 `assets/<namespace>/lang/<lang>.json` 中已定义的键，由人工维护，构建时覆盖 `translate/`。这些键**不会**为该语言创建翻译任务（即使源文本变更也不重译）。
- **`translate/`**：只保存该语言缺少权威译文的键的机器译文。语言的全部键都有权威译文时不生成文件；某键后来被加入 assets 时，`translate/` 中的对应条目会在清理阶段移除。

### 核心组件

- **`translate.py`** - 主翻译脚本
- **`../workflows/translate.yml`** - GitHub Actions工作流
- **提示词模板** - 系统和用户提示词模板

### 目录结构

```text
.github/
├── workflows/translate.yml     # GitHub Actions工作流
└── scripts/
    ├── translate.py           # 主翻译脚本
    └── README.md             # 本文档

translate/                     # 翻译输出目录
├── localization_resource_pack/
│   └── lang/
│       ├── en_us.json
│       ├── pt_br.json
│       └── ...
└── white_elephant/
    └── lang/
        ├── en_us.json
        └── ...

subprojects/Localization-Resource-Pack/
└── assets/
    ├── localization_resource_pack/
    │   └── lang/
    │       └── zh_cn.json     # 语言文件
    └── white_elephant/
        └── lang/
            └── zh_cn.json     # 语言文件
```

## 🚀 使用方法

### 自动触发

1. 修改 `subprojects/Localization-Resource-Pack/assets/` 目录中的源文件
2. 推送到GitHub仓库
3. 工作流自动执行翻译

### 手动触发

1. 访问GitHub仓库的Actions页面
2. 选择"Auto Translate"工作流
3. 点击"Run workflow"
4. 可选择以下选项：
   - **强制重新翻译所有文件** - 忽略现有翻译，重新翻译所有内容
   - **使用非思考模式翻译** - 使用快速模式，适合测试和快速验证

### 本地测试

```bash
# 设置API密钥
export DEEPSEEK_API_KEY="your_api_key_here"

# 运行翻译脚本
python .github/scripts/translate.py
```

## ⚙️ 配置说明

### 环境变量

- `DEEPSEEK_API_KEY` - DeepSeek API密钥（在GitHub Secrets中配置）
- `FORCE_TRANSLATE` - 强制重新翻译所有文件（可选，默认 0）
- `DEEPSEEK_MODEL` - DeepSeek 模型ID（可选，默认 `deepseek-flash`）
- `DEEPSEEK_THINKING` - 开启思考模式（可选，默认 1）
- `GITHUB_ACTIONS` - CI环境标识，启用日志分组与提示格式（自动）

### 提示词模板变量

提示词模板支持以下变量替换：

- `{{target_language}}` - 目标语言名称
- `{{content_to_translate}}` - 待翻译的JSON内容

### API参数

- **模型**: `deepseek-flash`（默认，思考模式默认开启）/ `deepseek-v4-pro`
- **温度**: 0.1（低温度以保证翻译的确定性与术语一致性）
- **批处理**: 每次最多翻译40个键值对

## 🛠️ 故障排除

### 常见问题

1. **API调用失败**
   - 检查 `DEEPSEEK_API_KEY` 是否正确配置
   - 确认API密钥有足够的额度
   - 检查网络连接

2. **翻译质量问题**
   - 可以手动编辑翻译文件
   - 手动翻译在下次合并时会保持不变

3. **文件格式问题**
   - 检查JSON格式是否正确
   - 确认文件编码为UTF-8

### 日志查看

- **GitHub Actions日志** - 查看工作流运行的详细过程
- **本地主日志** - 在仓库根目录生成 `translation.log`
- **LLM 请求/响应记录** - 始终在 `.github/scripts/logs/llm/` 下为每次调用生成一个文件（含模型、温度、思考模式、HTTP 状态、完整系统/用户提示词、原始响应与翻译结果）
- **失败汇总** - 失败记录另追加到 `.github/scripts/logs/error_summary.log`
- **Artifacts** - 工作流的 `translation-logs` Artifact 始终上传上述日志（保留 30 天）

## 🤝 贡献指南

如需修改翻译逻辑或添加新语言支持：

1. 修改 `translate.py` 中的 `TARGET_LANGUAGES` 字典
2. 调整翻译提示以提高质量
3. 测试新的语言支持
4. 提交Pull Request

---

本翻译系统使用DeepSeek-V4 API自动完成多语言翻译任务，为Minecraft数据包提供高质量的本地化支持。
