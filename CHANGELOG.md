# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-03-31

### Added

- **核心引擎**
  - `ShadowLedgerEngine`：反向推理引擎，根据医保平台回传数据 + 历史对照关系反推医院端应然数据（Shadow Ledger）
  - `DiffComparisonEngine`：差异比对引擎，将 Shadow Ledger 与医院端实际数据逐字段比对
  - `AnomalyClassifier`：异常分类引擎，将差异分类为 PLATFORM_ERROR / HOSPITAL_ERROR / INTERFACE_BUG / MAPPING_AMBIGUOUS / DATA_MISSING / AMOUNT_MISMATCH / OTHER

- **数据模型**
  - `HospitalChargeLoader`：医院端结算记录加载器，支持 CSV 加载、字段验证、科室/DRG 筛选
  - `InsuranceReturnLoader`：医保平台回传加载器，支持缺失记录检测、平台错误检测
  - `CodeMappingManager`：编码映射管理器，支持医院-医保编码对照、映射状态查询、未映射编码检测

- **报告输出**
  - `CLIReporter`：命令行报告生成器，输出汇总统计、差异详情、疑似医保平台错误高亮
  - `JSONExporter`：JSON 格式导出，输出结构化差异报告（含 summary/differences/categories/platform_errors）
  - `HTMLReporter`：HTML 可视化报告，使用 Jinja2 模板生成可独立运行的交互式报告（含统计卡片、差异表格、分类图表）

- **工具模块**
  - `logger.py`：日志系统，支持 DEBUG/INFO/WARNING/ERROR 多级别日志输出
  - `run.py`：主入口脚本，串联所有模块，支持 CLI/JSON/HTML 三种输出格式

- **示例数据**
  - 200 条医院端结算模拟数据（hospital_charges.csv）
  - 200 条医保平台回传模拟数据（insurance_platform_return.csv，含平台侧错误注入）
  - 医院-医保编码对照表（code_mapping.csv，含未确认/已失效映射）
  - 500 条历史结算对照历史（settlement_history.csv）
  - 示例配置文件（config.yaml、.env.example、dept_mapping.json）

### Features

- 支持从医保平台回传数据反向推断医院端应然数据，发现传统对账无法发现的医保侧系统错误、数据丢失、接口 Bug
- 支持多维度差异分类与高亮，便于医保办快速定位疑似平台错误
- 支持 CLI、JSON、HTML 三种输出格式
- 边界情况处理：缺失字段、无法映射编码、回传数据缺失、空文件输入
- 性能测试：10000 条记录处理耗时约 19 秒，吞吐量 522 条/秒
