# video-script-fidelity-mcp

用标准 MCP stdio 在本地检查中文拉片稿。工具接收文本和集号清单，返回确定性结果。无需模型服务，不读取视频，不写回草稿。适用于 Python 3.10 及以上版本，使用官方 MCP Python SDK 1.x 的 FastMCP。

## 安装和启动

无需先发 PyPI，可直接用 `uvx` 从本 GitHub 仓库一行启动，或在虚拟环境中用 `pip` 安装后启动：

```sh
uvx --from git+https://github.com/aixy7521-cell/video-script-fidelity-mcp.git video-script-fidelity-mcp
```

```sh
python -m pip install git+https://github.com/aixy7521-cell/video-script-fidelity-mcp.git
video-script-fidelity-mcp
```

也可克隆本仓库后在根目录执行 `python -m pip install .`，再运行 `video-script-fidelity-mcp` 或 `python -m video_script_fidelity_mcp`。启动后进程等待客户端通过标准输入发送协议消息，诊断日志输出到标准错误。

## 客户端配置

### Cursor、Claude Desktop、Windsurf、Cline、Cherry Studio、Antigravity（反重力）、通用 stdio MCP 客户端

以下七类客户端共用这段 JSON。若已有 `mcpServers`，只合并其中的服务条目。确保客户端能从 PATH 找到 `uvx`。

```json
{
  "mcpServers": {
    "video-script-fidelity-mcp": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/aixy7521-cell/video-script-fidelity-mcp.git",
        "video-script-fidelity-mcp"
      ]
    }
  }
}
```

| 客户端 | 使用位置 |
| --- | --- |
| Cursor | 项目 .cursor/mcp.json |
| Claude Desktop | 开发者设置中编辑 claude_desktop_config.json |
| Windsurf | MCP 服务器的原始 JSON 配置 |
| Cline | MCP Servers 的配置文件 |
| Cherry Studio | MCP 服务器的 JSON 导入，或手动选择 stdio 并填入命令与参数 |
| Antigravity（反重力） | 在客户端的 MCP 服务器管理界面打开 JSON 配置，合并上面的服务条目 |
| 通用 stdio MCP 客户端 | 服务器配置中指定同一命令和参数 |

已用 pip 安装时，将服务条目换成 `{"command":"video-script-fidelity-mcp","args":[]}`。

### Claude Code

```sh
claude mcp add --transport stdio video-script-fidelity-mcp -- uvx --from git+https://github.com/aixy7521-cell/video-script-fidelity-mcp.git video-script-fidelity-mcp
```

已安装时可用 `claude mcp add --transport stdio video-script-fidelity-mcp -- video-script-fidelity-mcp`。参见 [Claude Code MCP 文档](https://code.claude.com/docs/en/mcp)。

### Codex CLI

在 `~/.codex/config.toml` 中添加以下条目。参见 [MCP 配置文档](https://developers.openai.com/codex/mcp/)。

```toml
[mcp_servers.video-script-fidelity-mcp]
command = "uvx"
args = ["--from", "git+https://github.com/aixy7521-cell/video-script-fidelity-mcp.git", "video-script-fidelity-mcp"]
```

已安装时用 `command = "video-script-fidelity-mcp"` 和 `args = []`。

## 工具与资源

| 工具 | 参数 | 返回 |
| --- | --- | --- |
| get_fidelity_spec | 可选 section，取 all（默认）、fidelity_rules 或 batch_gate_policy | Markdown 原文。all 按保真、门禁顺序用一个换行连接 |
| check_script_fidelity | script_text 字符串 | passed、summary（total、by_rule）、violations。每项含从 1 开始的 line、rule_id、severity、snippet、message |
| strip_engineering_artifacts | script_text 字符串 | cleaned_text、removed_items（line、kind、text）、dialogue_line_diff 数值、requires_manual_review 布尔值 |
| check_batch_gate | episodes 数组、可选 max_batch_size（默认 5）、expected_episodes（整数数组） | status；按状态附带 message、errors、conflicts、duplicate_episodes 或 missing_episodes |
| check_dialogue_line_diff | before_text、after_text 字符串 | before_count、after_count、removed_lines、added_lines、diff、net_diff、passed |

可直接读取 `spec://fidelity_rules` 和 `spec://batch_gate_policy`。对应 [保真规范](spec/fidelity_rules.md) 与 [门禁规范](spec/batch_gate_policy.md)。

### 从草稿到复核

1. 对[脏草稿](examples/dirty_draft.md)调用 check_script_fidelity，先查看违规行。
2. 用 strip_engineering_artifacts 获取[纯净副本](examples/cleaned_draft.md)。只移除明确的来源等标签、时间戳、过程备注、独立分割线及报告标题。字卡中的时间原文保留。请对照 removed_items，尤其注意对白中引用的同形标记。

   清洗返回的 `dialogue_line_diff` 采用更严格的**对白正文逐字对照**。只忽略行首尾空白和角色名前连续的工程标记。每行原对白与本行清洗结果直接比较，改动或整行删除各计 1 次。非零时 `requires_manual_review=true`，须人工复核。例如 `[00:12] 店员：请进。` 清除前缀后计 0，`店员：[00:12]` 清洗后只剩 `店员：`，计 1。示例稿中删除门外人台词末尾的 `（注：已校对）` 也计 1。

3. 对最终稿调用 check_dialogue_line_diff。对白行指有非空角色名和台词的单行，如 `店员：请进。`、`店员（VO）：请进。` 或 `店员（OS）：请进。`，计数也兼容半角冒号。排除 △ 动作、【字幕】等字卡、常见场次标题和空行。
4. 公开工具 check_dialogue_line_diff（Python 函数 `compute_dialogue_line_diff`）忽略明确的工程信息和行首尾空白，按完整行及出现次数匹配，不检查顺序。改写计作一删一增。diff 是删除或改写的原对白行数，net_diff 是后减前。仅新增时 passed 仍为真。

### 批次门禁

`episodes` 必须是对象数组。每项的实际检测集号 `episode`、文件集号 `file_ep`、字幕或正文集号 `subtitle_ep` 可省略、为 null 或为整数。工具不会从文件名 `file` 推定实际集号。可用布尔值 `continuity_break` 标记断档。批量按条目数计算，`max_batch_size` 必须是正整数，`expected_episodes` 可省略、为 null 或为整数数组。见[五组输入输出](examples/batch_gate_examples.json)。

工具先校验类型。布尔值和数字字符串均不能充当整数，字符串 `"false"` 也不能充当布尔值。非法输入返回 `INVALID_INPUT`，`errors` 逐项列出字段名、实际类型、说明和从 1 开始的数组索引（顶层错误为 null）。合法输入按下表处理。

| 优先级 | status | 处理 |
| --- | --- | --- |
| 1 | STOP_BATCH_LIMIT_EXCEEDED | 超过上限，拆分重提 |
| 2 | STOP_FOR_APPROVAL | 文件与字幕集号不符、明显断档或实际检测集号重复时暂停，等待人工确认。conflicts 列出错集和断档条目（index 从 1 开始）。如有重复，duplicate_episodes 按升序列出每个重复集号一次，例如 [1, 1, 2] 返回 [1] |
| 3 | PASS_WITH_MISSING_BLANKS | missing_episodes 列出须留空并外置登记的集号 |
| 4 | PASS | 可继续本批，保存并人工抽检后再推进下一批 |

未给预期清单时仅检查已检测集号最小至最大值之间的空缺。空输入默认 PASS，给定非空预期时全部列缺。每集独立，禁止拆集补缺。

## 规则编号与能力边界

| 编号 | 核验方式 |
| --- | --- |
| R1 | 提示常见心理推断，合法 OS 独白豁免。词句仍须结合语境判断 |
| R2 | 人工对照字幕、对话和片尾，确认身份与称谓 |
| R3 | 人工逐镜核对位置、道具与身体状态 |
| R4 | 对照两稿对白，人工回听原声并核对硬字幕 |
| R5 | 检查方括号内疑似不确定标记，仅允许 [听不清]、[画面遮挡]、[字幕模糊]、[无字幕]、[画外音待核]、[待确认]、[不确定] |
| R6 | 人工确认每集还原到实际结束画面 |
| §二 | 声音标记须为角色名（VO）：台词或角色名（OS）：台词。出镜与配音情况需核对原片 |
| §三 | 检查【字幕：三天后】、【屏幕文字：营业中】、【音效：门铃响】等字卡格式 |
| §四 | 检测工程信息，支持在内存副本中移除 |

passed 仅表示相应文本检查通过。正则匹配可能漏报或误报，无法证明与原片完全一致。

## 开发

```sh
python -m pip install -e ".[dev]"
pytest -v
python -m build
```

## English summary

A local Python MCP stdio server for Chinese video transcription review. Five tools expose the original rules, flag text issues, remove production annotations from a copy, compare dialogue lines and gate episode batches. Two Markdown resources ship with the package. Human review of the source footage remains essential. MIT licensed.
