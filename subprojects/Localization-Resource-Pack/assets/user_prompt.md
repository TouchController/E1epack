# DeepSeek 用户提示词

将以下 JSON 的 value 翻译成{{target_language}}。

## 规则

- 输出合法 JSON 对象，key 与原文完全一致，value 一律是字符串
- 保留 `%s`、`%n$s`、`\n`、`§` 颜色代码和游戏命令原样不动
- 使用 Minecraft 官方{{target_language}}译名；译文自然，意义优先
- 原文 value 是数组时，每一项都是该 key 在不同语言下的权威原文，翻译以全部原文为依据，输出仍是一个字符串
- `title.lucky_block_island.error.subtitle` 和 `title.lucky_block_island.error.actionbar` 同屏显示为副标题行与动作栏行，两行合起来是同一条提示，排版随目标语言长度而定：整段译文能放进一行时，两行都写整段；放不下时拆成上下半句，subtitle 上半句、actionbar 下半句
- 译文过长影响显示时适当精简

## 待翻译内容

```json
{{content_to_translate}}
```

只输出 JSON 对象本身，不要解释。
