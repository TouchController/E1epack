# DeepSeek 用户提示词

将以下 JSON 的 value 翻译成{{target_language}}。

## 规则

- 输出合法 JSON 对象，key 与原文完全一致，value 一律是字符串
- 保留 `%s`、`%n$s`、`\n`、`§` 颜色代码和游戏命令原样不动
- 使用 Minecraft 官方{{target_language}}译名；译文自然，意义优先
- 原文 value 是数组时，每一项都是该 key 在不同语言下的权威原文，翻译以全部原文为依据，输出仍是一个字符串
- 译文过长影响显示时适当精简，传达意思即可

## 待翻译内容

```json
{{content_to_translate}}
```

输出必须是有效的 JSON 对象，不要添加 markdown 代码块或额外说明
