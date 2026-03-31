# 医保对账 Shadow Ledger 生成器

## 项目概述

医保对账 Shadow Ledger 生成器是一种创新的医保对账辅助工具，核心思路是**从医保平台回传结算数据反向推断医院端应然数据**，与医院端实际数据比对，输出差异报告。

传统医保对账只能发现「医院端数据 vs 医保回传数据」的表面差异，而本工具能够：
- **发现医保侧系统错误**（平台计算错误、数据传输丢失）
- **发现接口 Bug**（数据丢失、字段截断、编码错位）
- **发现数据孤岛问题**（某方数据缺失导致的对账中断）
- **辅助追回不合理扣款**

核心价值：**将「医保说我错了」转变为「医保可能错了」的证据链。

## 核心功能

- **反向推理引擎**：根据医保回传金额和科目，反推医院端「应该有什么数据」
- **差异比对引擎**：字段级逐条比对，量化差异幅度
- **异常分类引擎**：将差异归类为 HOSPITAL_ERROR / PLATFORM_ERROR / INTERFACE_BUG / MAPPING_AMBIGUOUS 等
- **多格式报告**：CLI 摘要 / JSON 结构化导出 / HTML 可视化报告

## 技术栈

- Python 3.x
- pandas：数据处理
- Jinja2：HTML 模板
- python-dotenv：环境变量

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 准备数据

本工具需要以下数据文件：

| 文件 | 说明 |
|------|------|
| hospital_charges.csv | 医院端结算记录 |
| insurance_platform_return.csv | 医保平台回传数据 |
| code_mapping.csv | 医院-医保编码对照表 |
| settlement_history.csv | 历史结算对照历史 |

示例数据位于 `data/` 目录。

### 运行对账

**CLI 模式（默认）**：
```bash
python run.py --hospital-data data/hospital_charges.csv --insurance-data data/insurance_platform_return.csv --mapping-data data/code_mapping.csv --history-data data/settlement_history.csv --output-format cli
```

**JSON 导出**：
```bash
python run.py --hospital-data data/hospital_charges.csv --insurance-data data/insurance_platform_return.csv --mapping-data data/code_mapping.csv --history-data data/settlement_history.csv --output-format json --output-path output/diff_report.json
```

**HTML 报告**：
```bash
python run.py --hospital-data data/hospital_charges.csv --insurance-data data/insurance_platform_return.csv --mapping-data data/code_mapping.csv --history-data data/settlement_history.csv --output-format html --output-path output/diff_report.html
```

## 输出字段说明

### 差异类别

| 类别代码 | 说明 | 处理建议 |
|----------|------|----------|
| HOSPITAL_ERROR | 医院端计费错误 | 修正医院端数据 |
| PLATFORM_ERROR | 医保平台处理错误 | 发起申诉 |
| INTERFACE_BUG | 接口传输错误 | 联系信息科排查接口 |
| MAPPING_AMBIGUOUS | 编码映射歧义 | 核对编码对照表 |
| DATA_MISSING | 数据缺失 | 补充缺失记录 |
| AMOUNT_MISMATCH | 金额差异 | 核查计费规则 |

### 如何解读「疑似医保平台错误」

当系统检测到以下情况时，会标记为 `PLATFORM_ERROR`：

1. **金额异常**：医保核准金额与历史基准关系偏离超过阈值
2. **数据丢失**：医院端存在记录但医保回传中缺失
3. **编码错位**：医保回传编码无法映射到任何已知医院端编码

**注意**：标记为 `PLATFORM_ERROR` 只表示「建议人工复核」，不表示「医保一定错了」。

## 项目结构

```
shadow-ledger-generator/
├── README.md
├── .gitignore
├── requirements.txt
├── run.py
├── CHANGELOG.md
├── buymeacoffee.png
├── src/
│   ├── __init__.py
│   ├── data_loader.py          # 医院端数据加载器
│   ├── insurance_return_loader.py  # 医保回传加载器
│   ├── code_mapping_manager.py  # 编码映射管理
│   ├── shadow_ledger_engine.py # 反向推理引擎
│   ├── diff_comparison_engine.py  # 差异比对引擎
│   ├── anomaly_classifier.py   # 异常分类引擎
│   ├── cli_reporter.py         # CLI 报告
│   ├── json_exporter.py        # JSON 导出
│   ├── html_reporter.py        # HTML 报告
│   └── logger.py               # 日志工具
├── data/                       # 示例数据
├── sample_configs/             # 示例配置
├── templates/                  # HTML 模板
└── output/                     # 输出目录
```

## 配置说明

### 环境变量 (.env)

```bash
HOSPITAL_DATA_PATH=data/hospital_charges.csv
INSURANCE_RETURN_PATH=data/insurance_platform_return.csv
MAPPING_PATH=data/code_mapping.csv
HISTORY_PATH=data/settlement_history.csv
```

### 编码映射规则

在 `code_mapping.csv` 中维护医院端科目编码与医保平台目录编码的对应关系。

### 如何配置真实数据源

本工具支持通过配置文件或环境变量指定真实数据源。

#### 方式一：使用 .env 文件（推荐）

1. 复制 `.env.example` 为 `.env`：
   ```bash
   cp .env.example .env
   ```

2. 编辑 `.env` 文件，填入真实数据路径：
   ```bash
   HOSPITAL_DATA_PATH=/path/to/your/hospital_charges.csv
   INSURANCE_RETURN_PATH=/path/to/your/insurance_platform_return.csv
   MAPPING_PATH=/path/to/your/code_mapping.csv
   HISTORY_PATH=/path/to/your/settlement_history.csv
   ```

3. 运行程序（无需每次指定参数）：
   ```bash
   python run.py
   ```

#### 方式二：使用 config.yaml 配置文件

1. 编辑 `sample_configs/config.yaml`，修改数据文件路径：
   ```yaml
   data:
     hospital_charges: "/path/to/your/hospital_charges.csv"
     insurance_return: "/path/to/your/insurance_platform_return.csv"
     code_mapping: "/path/to/your/code_mapping.csv"
     settlement_history: "/path/to/your/settlement_history.csv"
   ```

2. 复制为正式配置文件：
   ```bash
   cp sample_configs/config.yaml config.yaml
   ```

#### 方式三：命令行参数

直接通过命令行指定所有数据文件路径：

```bash
python run.py \
  --hospital-data /path/to/hospital_charges.csv \
  --insurance-data /path/to/insurance_platform_return.csv \
  --mapping-data /path/to/code_mapping.csv \
  --history-data /path/to/settlement_history.csv \
  --output-format html \
  --output-path output/report.html
```

#### 科室对照配置

如需配置科室编码与医保系统的对照关系，可编辑 `sample_configs/dept_mapping.json`，或参考其格式创建新的对照表。

#### 数据文件格式要求

| 文件 | 必填字段 | 说明 |
|------|----------|------|
| hospital_charges.csv | record_id, patient_id, inpatient_id, item_code, total_amount, charge_time | 医院端结算记录 |
| insurance_platform_return.csv | upload_seq, inpatient_id, uploaded_amount, reviewed_amount | 医保平台回传 |
| code_mapping.csv | hospital_item_code, insurance_item_code | 编码对照表 |
| settlement_history.csv | seq, inpatient_id, hospital_upload_amount, insurance_approved_amount | 历史结算记录 |

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
