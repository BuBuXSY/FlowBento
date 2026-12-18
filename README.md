# 🌊 FlowBento

OKX TradFi sector activity + sourced ETF net flows. 按用户底表整理板块与个股强弱；合约活跃度与公开 ETF 净流分开报告。

## ⚡ 示例 / Quickstart

Python 3.10+，无需安装依赖。仓库中的示例是合成数据，ETF 示例结果不是历史观测。

```sh
python flowbento.py --tickers examples/tickers.jsonl --sectors examples/sectors.csv --etf-flows examples/etf-flows.csv --session 2025-01-02 --as-of-ms 1735842600000
python -m unittest -v
```

- `--tickers`: MarketBento `--tickers` 产生的标准化 JSONL；可用 `-` 从 stdin 读取有限流。过滤告警行；每合约取截点前最新值。
- `--sectors`: `inst_id,sector` 两列，一个合约只能归一个板块。
- `--as-of-ms`: 行情截点，Unix 毫秒（UTC）；默认 600 秒内快照才纳入，缺失和过期不当成跌幅 0。
- `--compare-as-of-ms`: 在同份 JSONL 里按另一个较早的截点取快照，用同一个合约两次成交价算区间涨跌，不减两个滚动 24 小时涨幅。两端都必须新鲜，且必须是不同时间的行情。
- `breadth_24h` 和 `comparison.breadth` 分开列上涨/下跌/持平、实测数与配置总数；缺报不归入持平，不把低覆盖的结果当整个板块。分类按报告中的四位小数收益率。
- `--etf-flows`: 可选 `date,ticker,net_flow_usd,status,source_url`，正数净申购、负数净赎回；状态为 `final` 或 `preliminary`。只列明确指定的 `--session`（US session date）。程序保留来源和状态，**不替你核验发布方，也不抓网上数据**。缺报不是零。
- 行情排名按 `last / open24h - 1`，不是美股正盘日涨幅；保留成交张数但不跨合约相加，不推断资金净流向。
- 不读取账户、不交易、不把底表或结果发往网络。
