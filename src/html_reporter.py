# shadow-ledger-generator/src/html_reporter.py
"""HTML 可视化报告生成器 - 使用 Jinja2 模板生成交互式 HTML 差异报告

生成的 HTML 包含：
- 汇总统计卡片（总记录数、差异数、各类型占比）
- 差异表格（可排序/筛选）
- 疑似医保平台错误高亮区块
- 按科室分布柱状图
"""

import os
from typing import Dict, List, Optional
from datetime import datetime

import pandas as pd
from jinja2 import Environment, FileSystemLoader, Template


class HTMLReporter:
    """HTML 可视化报告生成器"""

    # 类别中英文名称映射
    CATEGORY_NAMES = {
        "HOSPITAL_ERROR": {"zh": "医院端错误", "en": "Hospital Error"},
        "PLATFORM_ERROR": {"zh": "医保平台错误", "en": "Platform Error"},
        "INTERFACE_BUG": {"zh": "接口传输错误", "en": "Interface Bug"},
        "MAPPING_AMBIGUOUS": {"zh": "编码映射歧义", "en": "Mapping Ambiguity"},
        "DATA_MISSING": {"zh": "数据缺失", "en": "Data Missing"},
        "AMOUNT_MISMATCH": {"zh": "金额差异", "en": "Amount Mismatch"},
        "OTHER": {"zh": "其他", "en": "Other"}
    }

    # 类别颜色映射（用于图表和标签）
    CATEGORY_COLORS = {
        "HOSPITAL_ERROR": "#e74c3c",
        "PLATFORM_ERROR": "#9b59b6",
        "INTERFACE_BUG": "#3498db",
        "MAPPING_AMBIGUOUS": "#f39c12",
        "DATA_MISSING": "#e67e22",
        "AMOUNT_MISMATCH": "#1abc9c",
        "OTHER": "#95a5a6"
    }

    def __init__(self, template_dir: Optional[str] = None):
        """初始化 HTML 报告生成器

        Args:
            template_dir: 模板目录路径，默认为 templates/
        """
        if template_dir is None:
            # 默认使用项目根目录下的 templates/
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            template_dir = os.path.join(base_dir, "templates")

        self.template_dir = template_dir
        self.env = Environment(loader=FileSystemLoader(template_dir))

    def generate_report(
        self,
        classified_df: pd.DataFrame,
        summary: Dict,
        output_path: str
    ) -> None:
        """生成 HTML 差异报告

        Args:
            classified_df: 分类后的差异 DataFrame
            summary: 汇总统计字典
            output_path: 输出 HTML 文件路径
        """
        # 准备报告数据
        report_data = self._prepare_report_data(classified_df, summary)

        # 加载模板
        template = self._get_template()

        # 渲染 HTML
        html_content = template.render(**report_data)

        # 确保输出目录存在
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir)

        # 写入文件
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)

    def _get_template(self) -> Template:
        """获取 Jinja2 模板"""
        template_path = os.path.join(self.template_dir, "report_template.html")
        if os.path.exists(template_path):
            return self.env.get_template("report_template.html")
        else:
            # 如果模板文件不存在，使用内联模板
            return self._get_inline_template()

    def _get_inline_template(self) -> Template:
        """获取内联模板（当模板文件不存在时）"""
        template_str = self._get_template_string()
        return Template(template_str)

    def _prepare_report_data(
        self,
        classified_df: pd.DataFrame,
        summary: Dict
    ) -> Dict:
        """准备报告所需的各项数据

        Args:
            classified_df: 分类后的差异 DataFrame
            summary: 汇总统计字典

        Returns:
            包含报告所需所有数据的字典
        """
        # 1. 基本统计
        total_records = summary.get("total_records", 0)
        total_anomalies = summary.get("total_anomalies", 0)
        platform_errors = summary.get("platform_errors", 0)
        critical_count = summary.get("critical_count", 0)
        anomaly_rate = summary.get("anomaly_rate", 0)

        # 2. 按科室统计
        dept_stats = self._calculate_dept_stats(classified_df)

        # 3. 按类别统计（带颜色）
        category_stats = self._calculate_category_stats(summary)

        # 4. 平台错误详情
        platform_error_records = self._get_platform_error_records(classified_df)

        # 5. 差异表格数据（限制前1000条）
        diff_table = self._prepare_diff_table(classified_df)

        # 6. 高置信度异常记录
        high_confidence_records = self._get_high_confidence_records(classified_df)

        return {
            # 元数据
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "report_title": "医保对账 Shadow Ledger 差异报告",

            # 基本统计
            "total_records": total_records,
            "total_anomalies": total_anomalies,
            "platform_errors": platform_errors,
            "critical_count": critical_count,
            "anomaly_rate": f"{anomaly_rate * 100:.2f}%",

            # 科室统计（用于图表）
            "dept_labels": [d["dept_name"] for d in dept_stats],
            "dept_counts": [d["count"] for d in dept_stats],
            "dept_colors": [d["color"] for d in dept_stats],

            # 类别统计（用于饼图）
            "category_stats": category_stats,

            # 平台错误详情
            "platform_errors": platform_error_records,
            "has_platform_errors": len(platform_error_records) > 0,

            # 差异表格
            "diff_records": diff_table,
            "diff_table_total": len(classified_df) if classified_df is not None and not classified_df.empty else 0,

            # 高置信度异常
            "high_confidence_records": high_confidence_records,
            "has_high_confidence": len(high_confidence_records) > 0,
        }

    def _calculate_dept_stats(self, df: pd.DataFrame) -> List[Dict]:
        """计算按科室的统计

        Args:
            df: 分类后的差异 DataFrame

        Returns:
            科室统计列表
        """
        if df is None or df.empty:
            return []

        # 颜色列表
        colors = [
            "#3498db", "#2ecc71", "#e74c3c", "#f39c12",
            "#9b59b6", "#1abc9c", "#34495e", "#e67e22"
        ]

        # 按科室统计异常数
        dept_counts = df.groupby("dept_name").size().reset_index(name="count")
        dept_counts = dept_counts.sort_values("count", ascending=False)

        result = []
        for i, row in dept_counts.iterrows():
            result.append({
                "dept_name": row["dept_name"] if row["dept_name"] else "未知科室",
                "count": int(row["count"]),
                "color": colors[len(result) % len(colors)]
            })

        return result

    def _calculate_category_stats(self, summary: Dict) -> List[Dict]:
        """计算按类别的统计

        Args:
            summary: 汇总统计字典

        Returns:
            类别统计列表
        """
        by_category = summary.get("by_category", {})
        total = summary.get("total_records", 1)
        if total == 0:
            total = 1

        result = []
        for cat_key, count in by_category.items():
            if count > 0:
                cat_info = self.CATEGORY_NAMES.get(cat_key, {"zh": cat_key, "en": cat_key})
                result.append({
                    "key": cat_key,
                    "name": cat_info["zh"],
                    "count": count,
                    "percentage": round(count / total * 100, 2),
                    "color": self.CATEGORY_COLORS.get(cat_key, "#95a5a6")
                })

        # 按数量排序
        result.sort(key=lambda x: x["count"], reverse=True)
        return result

    def _get_platform_error_records(self, df: pd.DataFrame) -> List[Dict]:
        """获取疑似医保平台错误的记录

        Args:
            df: 分类后的差异 DataFrame

        Returns:
            平台错误记录列表
        """
        if df is None or df.empty:
            return []

        platform_df = df[df.get("anomaly_category", "") == "PLATFORM_ERROR"]
        if platform_df.empty:
            return []

        records = []
        for _, row in platform_df.head(50).iterrows():  # 限制最多50条
            records.append({
                "record_id": self._safe_get(row, "record_id"),
                "inpatient_id": self._safe_get(row, "inpatient_id"),
                "dept_name": self._safe_get(row, "dept_name"),
                "drg_group": self._safe_get(row, "drg_group"),
                "hospital_amount": self._format_amount(self._get_nested(row, "amount_comparison", "hospital_amount")),
                "shadow_amount": self._format_amount(self._get_nested(row, "amount_comparison", "shadow_amount")),
                "diff_amount": self._format_amount(self._get_nested(row, "amount_comparison", "diff_amount")),
                "confidence": self._safe_get(row, "anomaly_confidence"),
                "summary": self._safe_get(row, "summary", ""),
                "insurance_diff_code": self._safe_get(row, "insurance_diff_code"),
            })

        return records

    def _get_high_confidence_records(self, df: pd.DataFrame, min_confidence: float = 0.8) -> List[Dict]:
        """获取高置信度异常记录

        Args:
            df: 分类后的差异 DataFrame
            min_confidence: 最低置信度阈值

        Returns:
            高置信度异常记录列表
        """
        if df is None or df.empty:
            return []

        high_conf_df = df[
            (df.get("anomaly_confidence", 0) >= min_confidence) &
            (df.get("anomaly_category", "") != "OTHER")
        ]

        if high_conf_df.empty:
            return []

        records = []
        for _, row in high_conf_df.head(30).iterrows():  # 限制最多30条
            cat_key = self._safe_get(row, "anomaly_category", "")
            cat_info = self.CATEGORY_NAMES.get(cat_key, {"zh": cat_key, "en": cat_key})

            records.append({
                "record_id": self._safe_get(row, "record_id"),
                "inpatient_id": self._safe_get(row, "inpatient_id"),
                "dept_name": self._safe_get(row, "dept_name"),
                "category_name": cat_info["zh"],
                "category_color": self.CATEGORY_COLORS.get(cat_key, "#95a5a6"),
                "hospital_amount": self._format_amount(self._get_nested(row, "amount_comparison", "hospital_amount")),
                "shadow_amount": self._format_amount(self._get_nested(row, "amount_comparison", "shadow_amount")),
                "confidence": self._safe_get(row, "anomaly_confidence"),
                "summary": self._safe_get(row, "summary", ""),
            })

        return records

    def _prepare_diff_table(self, df: pd.DataFrame) -> List[Dict]:
        """准备差异表格数据

        Args:
            df: 分类后的差异 DataFrame

        Returns:
            差异记录列表
        """
        if df is None or df.empty:
            return []

        records = []
        for _, row in df.head(1000).iterrows():  # 限制最多1000条
            cat_key = self._safe_get(row, "anomaly_category", "")
            cat_info = self.CATEGORY_NAMES.get(cat_key, {"zh": cat_key, "en": cat_key})

            records.append({
                "record_id": self._safe_get(row, "record_id"),
                "inpatient_id": self._safe_get(row, "inpatient_id"),
                "dept_name": self._safe_get(row, "dept_name", ""),
                "drg_group": self._safe_get(row, "drg_group", ""),
                "category_name": cat_info["zh"],
                "category_key": cat_key,
                "category_color": self.CATEGORY_COLORS.get(cat_key, "#95a5a6"),
                "hospital_amount": self._format_amount(self._get_nested(row, "amount_comparison", "hospital_amount")),
                "shadow_amount": self._format_amount(self._get_nested(row, "amount_comparison", "shadow_amount")),
                "diff_amount": self._format_amount(self._get_nested(row, "amount_comparison", "diff_amount")),
                "diff_ratio": self._format_ratio(self._get_nested(row, "amount_comparison", "diff_ratio")),
                "amount_message": self._get_nested(row, "amount_comparison", "message", ""),
                "confidence": self._safe_get(row, "anomaly_confidence"),
                "critical": self._safe_get(row, "critical_diff", False),
                "summary": self._safe_get(row, "summary", ""),
            })

        return records

    def _safe_get(self, row: pd.Series, key: str, default: str = "") -> str:
        """安全获取 DataFrame 行中的值"""
        try:
            val = row.get(key)
            if val is None or (isinstance(val, float) and pd.isna(val)):
                return default
            # 如果是数值类型，返回原值（可能是 float 或 numpy float）
            if isinstance(val, (int, float)):
                return val
            return str(val)
            return str(val)
        except Exception:
            return default

    def _get_nested(self, row: pd.Series, nested_key: str, value_key: str, default: str = "") -> str:
        """安全获取嵌套字典中的值"""
        try:
            nested = row.get(nested_key)
            if isinstance(nested, dict):
                val = nested.get(value_key)
                if val is None or (isinstance(val, float) and pd.isna(val)):
                    return default
                return val
            return default
        except Exception:
            return default

    def _format_amount(self, amount) -> str:
        """格式化金额"""
        if amount is None or amount == "" or (isinstance(amount, float) and pd.isna(amount)):
            return "-"
        try:
            return f"{float(amount):,.2f}"
        except (ValueError, TypeError):
            return str(amount)

    def _format_ratio(self, ratio) -> str:
        """格式化比率"""
        if ratio is None or ratio == "" or (isinstance(ratio, float) and pd.isna(ratio)):
            return "-"
        try:
            return f"{float(ratio) * 100:.2f}%"
        except (ValueError, TypeError):
            return str(ratio)

    def _get_template_string(self) -> str:
        """返回内联模板字符串（完整 HTML 模板）"""
        return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ report_title }}</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: #f5f7fa;
            color: #333;
            line-height: 1.6;
        }
        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }
        /* Header */
        .header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            border-radius: 10px;
            margin-bottom: 30px;
        }
        .header h1 {
            font-size: 28px;
            margin-bottom: 10px;
        }
        .header .meta {
            font-size: 14px;
            opacity: 0.9;
        }
        /* Summary Cards */
        .summary-cards {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }
        .summary-card {
            background: white;
            border-radius: 10px;
            padding: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
        }
        .summary-card .label {
            font-size: 14px;
            color: #666;
            margin-bottom: 8px;
        }
        .summary-card .value {
            font-size: 32px;
            font-weight: bold;
        }
        .summary-card .value.primary { color: #667eea; }
        .summary-card .value.danger { color: #e74c3c; }
        .summary-card .value.warning { color: #f39c12; }
        .summary-card .value.success { color: #27ae60; }
        .summary-card .sub {
            font-size: 12px;
            color: #999;
            margin-top: 5px;
        }
        /* Charts Row */
        .charts-row {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
            margin-bottom: 30px;
        }
        @media (max-width: 900px) {
            .charts-row { grid-template-columns: 1fr; }
        }
        .chart-card {
            background: white;
            border-radius: 10px;
            padding: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
        }
        .chart-card h3 {
            font-size: 16px;
            color: #333;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 1px solid #eee;
        }
        /* Category Legend */
        .category-legend {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            margin-top: 15px;
        }
        .legend-item {
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 13px;
        }
        .legend-dot {
            width: 12px;
            height: 12px;
            border-radius: 50%;
        }
        /* Bar Chart (CSS only) */
        .bar-chart {
            display: flex;
            flex-direction: column;
            gap: 8px;
        }
        .bar-item {
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .bar-label {
            width: 80px;
            font-size: 13px;
            text-align: right;
            color: #666;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }
        .bar-container {
            flex: 1;
            height: 20px;
            background: #f0f0f0;
            border-radius: 4px;
            overflow: hidden;
        }
        .bar-fill {
            height: 100%;
            border-radius: 4px;
            transition: width 0.3s ease;
        }
        .bar-value {
            width: 50px;
            font-size: 13px;
            color: #333;
        }
        /* Platform Errors Section */
        .platform-errors-section {
            background: white;
            border-radius: 10px;
            padding: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
            margin-bottom: 30px;
            border-left: 4px solid #9b59b6;
        }
        .platform-errors-section h3 {
            font-size: 16px;
            color: #9b59b6;
            margin-bottom: 15px;
        }
        .error-badge {
            display: inline-block;
            background: #9b59b6;
            color: white;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 12px;
            margin-left: 10px;
        }
        .error-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }
        .error-table th,
        .error-table td {
            padding: 10px;
            text-align: left;
            border-bottom: 1px solid #eee;
        }
        .error-table th {
            background: #f8f9fa;
            font-weight: 600;
            color: #555;
        }
        .error-table tr:hover {
            background: #f8f9fa;
        }
        /* Diff Table Section */
        .diff-table-section {
            background: white;
            border-radius: 10px;
            padding: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
            margin-bottom: 30px;
        }
        .diff-table-section h3 {
            font-size: 16px;
            color: #333;
            margin-bottom: 15px;
        }
        .table-controls {
            display: flex;
            gap: 15px;
            margin-bottom: 15px;
            flex-wrap: wrap;
        }
        .table-controls input,
        .table-controls select {
            padding: 8px 12px;
            border: 1px solid #ddd;
            border-radius: 6px;
            font-size: 13px;
        }
        .table-controls input {
            flex: 1;
            min-width: 200px;
        }
        .diff-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }
        .diff-table th,
        .diff-table td {
            padding: 10px 8px;
            text-align: left;
            border-bottom: 1px solid #eee;
        }
        .diff-table th {
            background: #f8f9fa;
            font-weight: 600;
            color: #555;
            cursor: pointer;
            user-select: none;
            position: sticky;
            top: 0;
        }
        .diff-table th:hover {
            background: #eee;
        }
        .diff-table tr:hover {
            background: #f8f9fa;
        }
        .diff-table .critical {
            background: #fff5f5;
        }
        /* Category Badge */
        .category-badge {
            display: inline-block;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 12px;
            color: white;
        }
        /* Confidence Badge */
        .confidence-badge {
            display: inline-block;
            padding: 2px 6px;
            border-radius: 4px;
            font-size: 11px;
            background: #eee;
            color: #666;
        }
        .confidence-badge.high {
            background: #d4edda;
            color: #155724;
        }
        /* Footer */
        .footer {
            text-align: center;
            padding: 20px;
            color: #999;
            font-size: 12px;
        }
        /* No Data */
        .no-data {
            text-align: center;
            padding: 40px;
            color: #999;
        }
        /* Critical marker */
        .critical-marker {
            color: #e74c3c;
            font-weight: bold;
        }
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <div class="header">
            <h1>{{ report_title }}</h1>
            <div class="meta">
                生成时间: {{ generated_at }} | Shadow Ledger Generator v0.1.0
            </div>
        </div>

        <!-- Summary Cards -->
        <div class="summary-cards">
            <div class="summary-card">
                <div class="label">总记录数</div>
                <div class="value primary">{{ total_records }}</div>
                <div class="sub">医保回传记录</div>
            </div>
            <div class="summary-card">
                <div class="label">异常记录</div>
                <div class="value danger">{{ total_anomalies }}</div>
                <div class="sub">占比 {{ anomaly_rate }}</div>
            </div>
            <div class="summary-card">
                <div class="label">疑似平台错误</div>
                <div class="value warning">{{ platform_errors }}</div>
                <div class="sub">需重点关注</div>
            </div>
            <div class="summary-card">
                <div class="label">关键差异</div>
                <div class="value success">{{ critical_count }}</div>
                <div class="sub">需优先处理</div>
            </div>
        </div>

        <!-- Charts Row -->
        <div class="charts-row">
            <!-- Category Distribution -->
            <div class="chart-card">
                <h3>异常类型分布</h3>
                {% if category_stats %}
                <div class="category-legend">
                    {% for cat in category_stats %}
                    <div class="legend-item">
                        <div class="legend-dot" style="background: {{ cat.color }}"></div>
                        <span>{{ cat.name }} ({{ cat.count }}, {{ cat.percentage }}%)</span>
                    </div>
                    {% endfor %}
                </div>
                {% else %}
                <div class="no-data">暂无数据</div>
                {% endif %}
            </div>

            <!-- Dept Distribution -->
            <div class="chart-card">
                <h3>科室异常分布</h3>
                {% if dept_stats %}
                <div class="bar-chart">
                    {% for dept in dept_stats %}
                    <div class="bar-item">
                        <div class="bar-label" title="{{ dept.dept_name }}">{{ dept.dept_name }}</div>
                        <div class="bar-container">
                            <div class="bar-fill" style="width: {{ (dept.count / dept_stats[0].count * 100) if dept_stats[0].count > 0 else 0 }}%; background: {{ dept.color }}"></div>
                        </div>
                        <div class="bar-value">{{ dept.count }}</div>
                    </div>
                    {% endfor %}
                </div>
                {% else %}
                <div class="no-data">暂无数据</div>
                {% endif %}
            </div>
        </div>

        <!-- Platform Errors Section -->
        {% if has_platform_errors %}
        <div class="platform-errors-section">
            <h3>疑似医保平台错误 <span class="error-badge">{{ platform_errors|length }} 条</span></h3>
            <p style="color: #666; font-size: 13px; margin-bottom: 15px;">
                以下记录疑似医保平台处理异常，建议向医保中心核实：
            </p>
            <table class="error-table">
                <thead>
                    <tr>
                        <th>记录ID</th>
                        <th>住院ID</th>
                        <th>科室</th>
                        <th>DRG组</th>
                        <th>医院金额</th>
                        <th>反推金额</th>
                        <th>差异</th>
                        <th>置信度</th>
                        <th>差异原因代码</th>
                    </tr>
                </thead>
                <tbody>
                    {% for record in platform_errors %}
                    <tr>
                        <td>{{ record.record_id }}</td>
                        <td>{{ record.inpatient_id }}</td>
                        <td>{{ record.dept_name }}</td>
                        <td>{{ record.drg_group }}</td>
                        <td>{{ record.hospital_amount }}</td>
                        <td>{{ record.shadow_amount }}</td>
                        <td>{{ record.diff_amount }}</td>
                        <td>{{ (record.confidence * 100)|round|int }}%</td>
                        <td>{{ record.insurance_diff_code }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
        {% endif %}

        <!-- Diff Table Section -->
        <div class="diff-table-section">
            <h3>差异明细 <span style="color: #999; font-weight: normal;">(共 {{ diff_table_total }} 条，显示前 1000 条)</span></h3>
            <div class="table-controls">
                <input type="text" id="searchInput" placeholder="搜索 记录ID / 住院ID / 科室...">
                <select id="categoryFilter">
                    <option value="">全部分类</option>
                    {% for cat in category_stats %}
                    <option value="{{ cat.key }}">{{ cat.name }} ({{ cat.count }})</option>
                    {% endfor %}
                </select>
            </div>
            <div style="overflow-x: auto;">
                <table class="diff-table" id="diffTable">
                    <thead>
                        <tr>
                            <th>记录ID</th>
                            <th>住院ID</th>
                            <th>科室</th>
                            <th>分类</th>
                            <th>医院金额</th>
                            <th>反推金额</th>
                            <th>差异</th>
                            <th>差异率</th>
                            <th>置信度</th>
                            <th>说明</th>
                        </tr>
                    </thead>
                    <tbody id="diffTableBody">
                        {% for record in diff_records %}
                        <tr data-category="{{ record.category_key }}" class="{{ 'critical' if record.critical else '' }}">
                            <td>{{ record.record_id }}</td>
                            <td>{{ record.inpatient_id }}</td>
                            <td>{{ record.dept_name }}</td>
                            <td><span class="category-badge" style="background: {{ record.category_color }}">{{ record.category_name }}</span></td>
                            <td>{{ record.hospital_amount }}</td>
                            <td>{{ record.shadow_amount }}</td>
                            <td class="{{ 'critical-marker' if record.diff_amount != '-' and record.diff_amount.startswith('-') == false and record.diff_amount != '-' else '' }}">{{ record.diff_amount }}</td>
                            <td>{{ record.diff_ratio }}</td>
                            <td><span class="confidence-badge {{ 'high' if record.confidence >= 0.8 else '' }}">{{ (record.confidence * 100)|round|int }}%</span></td>
                            <td style="max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="{{ record.summary }}">{{ record.summary }}</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Footer -->
        <div class="footer">
            由 Shadow Ledger Generator v0.1.0 生成 | 医保对账 Shadow Ledger 差异报告
        </div>
    </div>

    <script>
        // Search and Filter functionality
        document.addEventListener('DOMContentLoaded', function() {
            const searchInput = document.getElementById('searchInput');
            const categoryFilter = document.getElementById('categoryFilter');
            const tableBody = document.getElementById('diffTableBody');
            const rows = tableBody.querySelectorAll('tr');

            function filterRows() {
                const searchTerm = searchInput.value.toLowerCase();
                const categoryValue = categoryFilter.value;

                rows.forEach(function(row) {
                    const category = row.getAttribute('data-category');
                    const text = row.textContent.toLowerCase();

                    const matchesSearch = text.includes(searchTerm);
                    const matchesCategory = categoryValue === '' || category === categoryValue;

                    row.style.display = matchesSearch && matchesCategory ? '' : 'none';
                });
            }

            searchInput.addEventListener('input', filterRows);
            categoryFilter.addEventListener('change', filterRows);

            // Table sorting
            const headers = document.querySelectorAll('.diff-table th');
            headers.forEach(function(header, index) {
                header.addEventListener('click', function() {
                    const table = document.getElementById('diffTable');
                    const tbody = table.querySelector('tbody');
                    const rowsArray = Array.from(tbody.querySelectorAll('tr'));

                    const direction = header.classList.contains('asc') ? 'desc' : 'asc';
                    headers.forEach(h => h.classList.remove('asc', 'desc'));
                    header.classList.add(direction);

                    rowsArray.sort(function(a, b) {
                        const aVal = a.cells[index].textContent.trim();
                        const bVal = b.cells[index].textContent.trim();

                        // Try numeric comparison
                        const aNum = parseFloat(aVal.replace(/[^0-9.-]/g, ''));
                        const bNum = parseFloat(bVal.replace(/[^0-9.-]/g, ''));

                        if (!isNaN(aNum) && !isNaN(bNum)) {
                            return direction === 'asc' ? aNum - bNum : bNum - aNum;
                        }

                        // String comparison
                        return direction === 'asc' ? aVal.localeCompare(bVal) : bVal.localeCompare(aVal);
                    });

                    rowsArray.forEach(function(row) {
                        tbody.appendChild(row);
                    });
                });
            });
        });
    </script>
</body>
</html>"""


def create_html_reporter(template_dir: Optional[str] = None) -> HTMLReporter:
    """创建 HTMLReporter 实例的工厂函数

    Args:
        template_dir: 模板目录路径

    Returns:
        HTMLReporter 实例
    """
    return HTMLReporter(template_dir)