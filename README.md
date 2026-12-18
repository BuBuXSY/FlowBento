# 🌊 FlowBento

**按自己的 OKX TradFi 底表看板块强弱，把合约成交和 ETF 真正的净申赎分开。** 工具在本地读行情 JSONL 与可选资金流 CSV，不读取交易账户、不下单、不上传配置。

## ⚡ 跑一次板块报告

需要 Python 3.10+，无第三方依赖。从仓库根目录运行。下例数据是**合成示例，不是历史市场记录**：

```sh
python flowbento.py --tickers examples/tickers.jsonl --sectors examples/sectors.csv --as-of-ms 1735842600000 --compare-as-of-ms 1735842480000 --etf-flows examples/etf-flows.csv --session 2025-01-02
```

结果中，示例 QQQ 永续的滚动 24 小时涨幅为 **+2.0000%**，两次截点间的涨幅为 **+0.9901%**（101 → 102）。芯片组现况覆盖 **1/2**；未观察到 AMD 快照，不把它当成持平。ETF 示例单独列为 **IBIT、−5,000 USD、preliminary**；不拿它解释合约波动。

## 🔗 联动 MarketBento

把 [MarketBento](https://github.com/BuBuXSY/MarketBento) 和 FlowBento 放在同一个父目录。从这个父目录运行下面两行；第一行只创建一份新的 BTC 示例分组，使用的仍是合成行情，不需联网或真实底表：

```sh
python -c "from pathlib import Path; Path('flow-demo-sectors.csv').write_text('inst_id,sector\nBTC-USDT-SWAP,Demo\n', encoding='utf-8')"
python MarketBento/marketbento.py --replay MarketBento/examples/frames.jsonl --window-min 1 --tickers | python FlowBento/flowbento.py --tickers - --sectors flow-demo-sectors.csv --compare-as-of-ms 1735842480000 --as-of-ms 1735842540000
```

预期 Demo 组有 **1/1** 可比较合约，区间下跌 **−2.0000%**。`--tickers -` 从标准输入读到结束，忽略其中的告警行；不要直接接永不结束的实时流。要整理实时数据，先保存一段有限的标准化行情 JSONL，再用明确的截点计算。

## 🧾 输入与口径

| 输入 | 格式或用途 |
| --- | --- |
| `--tickers` | MarketBento `--tickers` 输出的行情 JSONL，文件或 `-` |
| `--sectors` | CSV：`inst_id,sector`，每个 USDT 永续只归一组 |
| `--as-of-ms` | 截点，UTC Unix 毫秒；仅用截点及之前的行情 |
| `--max-age-sec` | 两端快照都要满足的新鲜度阈值，默认 600 秒 |
| `--compare-as-of-ms` | 可选的较早截点；比较同一合约两次成交价，不减两个 24 小时滚动涨幅 |
| `--etf-flows` | 可选 CSV：`date,ticker,net_flow_usd,status,source_url`。状态为 `final` 或 `preliminary` |
| `--session` | 提供 ETF 数据时必填，只显示该美国交易日的数据 |

- **价格与板块宽度：** `breadth_24h` 按 `last / open24h - 1` 分类，`comparison.breadth` 按两次截点间的实测价格分类；两者都列出涨、跌、持平，以及实测数和配置总数。复用同一条行情、过期和缺失都不计入区间持平。分类按报告中四位小数的涨跌幅。
- **成交活跃度：** `volume_contracts_24h` 只保留各合约滚动 24 小时成交张数，不跨合约加总；它既不是股市正盘表现，也不是净资金流。
- **ETF 净申赎：** 正数净申购，负数净赎回。只转录你提供的来源、金额和状态，不抓取或独立核查发布方；缺报不是净流量为零。这一栏不参与板块涨跌计算。

## 🧪 验证

```sh
python -m unittest -v
```

**English:** FlowBento classifies sector breadth using public perpetual snapshots and shows source-tagged ETF net flows separately. Missing, stale, and reused snapshots never count as flat moves.
