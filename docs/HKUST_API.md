# HKUST 学校 API 接入

默认使用学校 GenAI API 的 `deepseek/deepseek-v4-flash`，延续项目的 DeepSeek Flash 模型系列。

- 开发者门户（管理订阅）：https://hkust.developer.azure-api.net/
- 实际 Base URL：`https://hkust.azure-api.net/hkust-genai/v1`
- 生成接口：`POST /chat/completions`
- 认证：`api-key` 请求头，而不是直连 DeepSeek 的 Bearer 请求头。
- 官方配置说明：https://itso.hkust.edu.hk/services/general-it-services/generative-ai-tools/hkust-genai-api-service/integration-ai-tools

## 密钥怎么读取

默认目录结构如下，密钥在仓库外：

```text
project/
  5203_api_key
  arin5203-evidence-aware-memory/
    .env.example
    memorylab/
```

程序支持纯单行 key，以及开发者门户导出的 Primary key / Secondary key 分行文本。默认只读取 Primary；设置 `HKUST_API_KEY_SLOT=secondary` 可明确选择 Secondary。文件只在需要发起请求时读取，缓存命中无需加载密钥。

如果文件位于其他位置，在本地 `.env` 中设置 `HKUST_API_KEY_FILE=/your/local/path`。相对路径始终以仓库根目录为基准。也支持环境变量 `HKUST_API_KEY`，它优先于文件；不建议把值写到命令行历史或共享文档。`.env.example` 仅提供文件路径，不提供密钥值。

队友克隆仓库后应使用自己的学校 key。密钥文件名及 `.env` 已加入忽略规则；代码、请求缓存及实验配置不序列化密钥。HTTP 错误仅报告状态码，不打印响应体或请求头；HTTP 重定向不会携带密钥继续发送。

## 运行新实验

可以直接复用已经冻结的检索输入，无需重新下载数据或模型：

```bash
uv run python -m memorylab run --provider hkust --manifest results/pilot/manifest.json --out results/hkust-pilot
uv run python -m memorylab evaluate --run results/hkust-pilot
uv run python -m memorylab inspect --run results/hkust-pilot --index 0 --condition normal
```

学校调用只发送兼容的 `temperature`、`max_tokens` 和 JSON 输出配置，不发送直连 DeepSeek 的专用 `thinking` 参数。因此不声明两套服务的推理模式或模型版本完全相同。

服务商、实际模型与请求参数都会记录到新实验的 `run.json`。缓存按服务商和请求内容隔离；切换服务商或模型不能续写旧实验。`results/pilot`、`results/dev` 和现有 milestone PDF 仍然代表原先直连 DeepSeek 的试验，学校 API 完整重跑后才能撰写新结果。

可通过 `--model` 或 `HKUST_MODEL` 指定另一个学校支持的模型。不同模型可能不接受相同参数，本次仅针对上述 DeepSeek Flash 完成兼容验证。

## 本次验证（2026-11-04）

- 学校模型列表认证成功，JSON 输出接口测试成功。
- 一条既有问题在 normal / evidence_removed 两种条件、两种方法下产生 4 个成功输出；已覆盖正常回答、证据充分后回答、证据不足时拒答。
- 24 项单元测试通过，包括密钥文件解析、两种认证方式、缓存隔离、错误信息不回显 key，以及旧实验防覆盖。
- 这只是接口集成验证，尚未通过学校 API 重跑完整 24 题研究实验；不替换历史结果或报告。
