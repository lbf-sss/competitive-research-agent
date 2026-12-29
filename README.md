# 竞品研究 Agent

一个面向 AI 带货视频工具的竞品研究工作台。项目对比 Pippit、CapCut、invideo AI 与 TikTok Symphony，围绕美国 TikTok Shop 小商家制作首条带货视频的场景，输出可追溯到公开资料的竞品矩阵、策略建议及增量更新记录。


## 公开演示

[打开 GitHub Pages 演示](https://lbf-sss.github.io/competitive-research-agent/)。可筛选竞品、展开证据和回放资料未变、计费笔记更新、历史公告撤回三个场景。

页面只读取版本库中已有的示例报告。实际模型运行和资料编辑可使用下文的本地工作台。重新构建演示可运行 `python3.12 build_demo.py ./site`，并将生成目录的内容更新到 `gh-pages` 分支。

## 本地运行

建议使用 Python 3.12。工作台采用 Python 标准库与原生 HTML/CSS/JavaScript，查看示例和复跑未变更的快照无需额外依赖或模型密钥。

```sh
uv run --python 3.12 python serve.py
```

也可使用已安装的 Python 运行 `python3.12 serve.py`。默认地址为 [http://127.0.0.1:8765/](http://127.0.0.1:8765/)。

- **研究概览**：按产品筛选结论，点击条目查看出处，下载 Markdown 报告。
- **证据资料**：查看、编辑或排除已有来源的笔记，再运行增量更新。
- **变更记录**：查看重新复核与复用的结论，以及更新前后的判断。右上方可切换基线、本地运行与随附示例。

## 启用实际更新

修改证据后重新运行需要 GPT Researcher 和自己的 DeepSeek API 密钥。安装时固定到项目已验证的上游版本：

```sh
uv venv --python 3.12
uv pip install --python .venv/bin/python \
  'gpt-researcher @ git+https://github.com/assafelovic/gpt-researcher.git@4ba90d3d7280a5696f562b0bb24da476171c432f'
.venv/bin/python serve.py --key-file private/deepseek.key
```

也可在本机设置 `DEEPSEEK_API_KEY` 环境变量。服务仅监听本机。密钥由服务端读取，本地生成的报告与运行记录写入 `local-runs/`。

## 研究流程

`checks.py` 固定对比维度和允许引用的资料范围。`run_research.py` 提取事实并核对引用，`refresh.py` 记录检查项与资料间的依赖。证据有变时重查受影响的事实，再复核策略。未变更时直接复用上一个通过校验的报告。

随附的基线使用 14 条公开官方资料笔记。计费资料修改和公告撤回是模拟更新，用于展示增量处理。证据笔记由研究者维护，功能的当前可用性与实际产品效果仍需验证。

可直接用 CLI 重跑基线快照：

```sh
uv run --python 3.12 python run_research.py \
  --previous examples/baseline/run-v3.json --output local-runs/cli-replay
```

## 测试

```sh
uv run --python 3.12 python -m unittest discover -s tests -q
```
