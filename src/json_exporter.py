# shadow-ledger-generator/src/json_exporter.py
"""JSON 格式导出器 - 将差异报告导出为结构化 JSON

输出格式包含：
- summary（汇总）
- differences（差异列表，每条含字段级比对详情）
- categories（分类统计）
- platform_errors（疑似医保侧错误高亮列表）
"""

import json
import pandas as pd
from typing import Dict, List, Any, Optional
from datetime import datetime


class JSONExporter:
    """JSON 格式导出器"""

    def __init__(self):
        """初始化 JSON 导出器"""
        self.json_data: Dict = {}
        self._classified_df: Optional[pd.DataFrame] = None
        self._summary: Optional[Dict] = None

    def export(self, classified_df: pd.DataFrame, summary: Dict) -> str:
        """将差异报告导出为 JSON 字符串

        Args:
            classified_df: 分类后的差异 DataFrame
            summary: 汇总统计字典

        Returns:
            JSON 格式字符串
        """
        self._classified_df = classified_df
        self._summary = summary

        # 构建完整的 JSON 结构
        self.json_data = {
            "report_metadata": self._build_metadata(),
            "summary": self._build_summary(),
            "categories": self._build_categories(),
            "platform_errors": self._build_platform_errors(),
            "differences": self._build_differences()
        }

        return json.dumps(self.json_data, ensure_ascii=False, indent=2)

    def _build_metadata(self) -> Dict:
        """构建报告元数据"""
        return {
            "report_type": "医保对账 Shadow Ledger 差异报告",
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "generator": "Shadow Ledger Generator v0.1.0",
            "description": "从医保平台回传结算数据反向推断医院端应然数据，与实际数据比对的差异报告"
        }

    def _build_summary(self) -> Dict:
        """构建汇总统计"""
        if self._summary is None:
            return {}

        summary = self._summary.copy()
        # 添加汇总说明
        summary["summary_description"] = self._get_summary_description()
        return summary

    def _get_summary_description(self) -> str:
        """生成汇总描述文字"""
        if self._summary is None:
            return ""

        total = self._summary.get("total_records", 0)
        anomalies = self._summary.get("total_anomalies", 0)
        platform_errors = self._summary.get("platform_errors", 0)
        critical = self._summary.get("critical_count", 0)
        by_category = self._summary.get("by_category", {})

        lines = [
            f"共分析 {total} 条结算记录，",
            f"发现 {anomalies} 条异常记录",
        ]

        if platform_errors > 0:
            lines.append(f"其中疑似医保平台错误 {platform_errors} 条")

        if critical > 0:
            lines.append(f"关键差异 {critical} 条")

        # 列出各类型数量
        category_names = {
            "HOSPITAL_ERROR": "医院端错误",
            "PLATFORM_ERROR": "医保平台错误",
            "INTERFACE_BUG": "接口传输错误",
            "MAPPING_AMBIGUOUS": "编码映射歧义",
            "DATA_MISSING": "数据缺失",
            "AMOUNT_MISMATCH": "金额差异",
            "OTHER": "其他"
        }

        type_lines = []
        for cat_key, cat_name in category_names.items():
            count = by_category.get(cat_key, 0)
            if count > 0:
                type_lines.append(f"{cat_name} {count} 条")

        if type_lines:
            lines.append("；".join(type_lines))

        return "，".join(lines)

    def _build_categories(self) -> Dict:
        """构建分类统计"""
        if self._summary is None:
            return {}

        by_category = self._summary.get("by_category", {})
        total = self._summary.get("total_records", 1)

        categories = {}
        category_names = {
            "HOSPITAL_ERROR": {
                "name": "医院端错误",
                "description": "疑似医院端计费错误，建议核对原始计费记录"
            },
            "PLATFORM_ERROR": {
                "name": "医保平台错误",
                "description": "疑似医保平台处理错误，建议向医保中心核实"
            },
            "INTERFACE_BUG": {
                "name": "接口传输错误",
                "description": "疑似接口传输异常，建议检查数据交换日志"
            },
            "MAPPING_AMBIGUOUS": {
                "name": "编码映射歧义",
                "description": "疑似编码映射不一致，建议核对医保目录对照表"
            },
            "DATA_MISSING": {
                "name": "数据缺失",
                "description": "数据缺失需补充或核实"
            },
            "AMOUNT_MISMATCH": {
                "name": "金额差异",
                "description": "金额差异需对账确认"
            },
            "OTHER": {
                "name": "其他",
                "description": "其他类型差异，需人工进一步核查"
            }
        }

        for cat_key, cat_info in category_names.items():
            count = by_category.get(cat_key, 0)
            percentage = round(count / total * 100, 2) if total > 0 else 0

            categories[cat_key] = {
                "name": cat_info["name"],
                "count": count,
                "percentage": percentage,
                "description": cat_info["description"]
            }

        return categories

    def _build_platform_errors(self) -> List[Dict]:
        """构建疑似医保平台错误列表"""
        if self._classified_df is None or self._classified_df.empty:
            return []

        # 筛选 PLATFORM_ERROR 类别的记录
        platform_errors_df = self._classified_df[
            self._classified_df.get("anomaly_category", "") == "PLATFORM_ERROR"
        ]

        errors = []
        for _, row in platform_errors_df.iterrows():
            error_record = {
                "record_id": row.get("record_id"),
                "inpatient_id": row.get("inpatient_id"),
                "dept_code": row.get("dept_code"),
                "dept_name": row.get("dept_name"),
                "drg_group": row.get("drg_group"),
                "insurance_upload_seq": row.get("insurance_upload_seq"),
                "insurance_approved_amount": row.get("insurance_approved_amount"),
                "hospital_amount": self._get_nested_value(row, "amount_comparison", "hospital_amount"),
                "shadow_amount": self._get_nested_value(row, "amount_comparison", "shadow_amount"),
                "diff_amount": self._get_nested_value(row, "amount_comparison", "diff_amount"),
                "insurance_diff_code": row.get("insurance_diff_code"),
                "insurance_error_type": row.get("insurance_error_type"),
                "confidence": row.get("anomaly_confidence"),
                "description": row.get("category_description"),
                "summary": row.get("summary"),
                "requires_attention": row.get("critical_diff", False)
            }
            errors.append(error_record)

        return errors

    def _build_differences(self) -> List[Dict]:
        """构建差异列表"""
        if self._classified_df is None or self._classified_df.empty:
            return []

        differences = []
        for _, row in self._classified_df.iterrows():
            diff_record = {
                # 基本信息
                "record_id": row.get("record_id"),
                "inpatient_id": row.get("inpatient_id"),
                "dept_code": row.get("dept_code"),
                "dept_name": row.get("dept_name"),
                "drg_group": row.get("drg_group"),

                # 金额比对
                "hospital_amount": self._get_nested_value(row, "amount_comparison", "hospital_amount"),
                "shadow_amount": self._get_nested_value(row, "amount_comparison", "shadow_amount"),
                "diff_amount": self._get_nested_value(row, "amount_comparison", "diff_amount"),
                "diff_ratio": self._get_nested_value(row, "amount_comparison", "diff_ratio"),
                "amount_is_different": self._get_nested_value(row, "amount_comparison", "is_different"),
                "amount_message": self._get_nested_value(row, "amount_comparison", "message"),

                # 科目编码比对
                "hospital_item_code": self._get_nested_value(row, "item_code_comparison", "hospital_code"),
                "shadow_item_code": self._get_nested_value(row, "item_code_comparison", "shadow_code"),
                "item_codes_match": self._get_nested_value(row, "item_code_comparison", "is_match"),
                "item_code_match_type": self._get_nested_value(row, "item_code_comparison", "match_type"),
                "item_code_message": self._get_nested_value(row, "item_code_comparison", "message"),

                # 时间比对
                "hospital_charge_time": self._get_nested_value(row, "timestamp_comparison", "hospital_time"),
                "shadow_charge_time": self._get_nested_value(row, "timestamp_comparison", "shadow_time"),
                "time_diff_hours": self._get_nested_value(row, "timestamp_comparison", "time_diff_hours"),
                "time_is_different": self._get_nested_value(row, "timestamp_comparison", "is_different"),
                "time_message": self._get_nested_value(row, "timestamp_comparison", "message"),

                # 手术编码比对
                "hospital_surgery_code": self._get_nested_value(row, "surgery_code_comparison", "hospital_code"),
                "shadow_surgery_code": self._get_nested_value(row, "surgery_code_comparison", "shadow_code"),
                "surgery_codes_match": self._get_nested_value(row, "surgery_code_comparison", "is_match"),

                # 诊断编码比对
                "hospital_diagnosis_code": self._get_nested_value(row, "diagnosis_code_comparison", "hospital_code"),
                "shadow_diagnosis_code": self._get_nested_value(row, "diagnosis_code_comparison", "shadow_code"),
                "diagnosis_codes_match": self._get_nested_value(row, "diagnosis_code_comparison", "is_match"),

                # 数量比对
                "hospital_quantity": self._get_nested_value(row, "quantity_comparison", "hospital_quantity"),
                "shadow_quantity": self._get_nested_value(row, "quantity_comparison", "shadow_quantity"),
                "quantity_is_different": self._get_nested_value(row, "quantity_comparison", "is_different"),

                # 单价比对
                "hospital_unit_price": self._get_nested_value(row, "unit_price_comparison", "hospital_unit_price"),
                "shadow_unit_price": self._get_nested_value(row, "unit_price_comparison", "shadow_unit_price"),
                "unit_price_is_different": self._get_nested_value(row, "unit_price_comparison", "is_different"),

                # 医保信息
                "insurance_upload_seq": row.get("insurance_upload_seq"),
                "insurance_approved_amount": row.get("insurance_approved_amount"),
                "insurance_diff_code": row.get("insurance_diff_code"),
                "insurance_error_type": row.get("insurance_error_type"),

                # 推理元数据
                "inference_confidence": row.get("inference_confidence"),
                "inference_method": row.get("inference_method"),

                # 差异汇总
                "has_any_diff": row.get("has_any_diff"),
                "diff_count": row.get("diff_count"),
                "critical_diff": row.get("critical_diff"),
                "summary": row.get("summary"),

                # 异常分类
                "anomaly_category": row.get("anomaly_category"),
                "anomaly_confidence": row.get("anomaly_confidence"),
                "category_description": row.get("category_description")
            }
            differences.append(diff_record)

        return differences

    def _get_nested_value(self, row: pd.Series, nested_key: str, value_key: str) -> Any:
        """安全获取嵌套字典中的值

        Args:
            row: DataFrame 行
            nested_key: 外层字典的键
            value_key: 内层值的键

        Returns:
            值，如果不存在则返回 None
        """
        try:
            nested = row.get(nested_key)
            if isinstance(nested, dict):
                return nested.get(value_key)
            return None
        except (KeyError, TypeError):
            return None

    def save(self, output_path: str) -> None:
        """将 JSON 数据保存到文件

        Args:
            output_path: 输出文件路径
        """
        if not self.json_data:
            raise ValueError("请先调用 export() 方法生成 JSON 数据")

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(self.json_data, f, ensure_ascii=False, indent=2)

    def get_json_data(self) -> Dict:
        """获取已导出的 JSON 数据

        Returns:
            JSON 数据字典
        """
        return self.json_data