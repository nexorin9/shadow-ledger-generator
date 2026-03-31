# shadow-ledger-generator/src/diff_comparison_engine.py
"""差异比对引擎 - Shadow Ledger 与医院端实际数据比对

将反向推理生成的 Shadow Ledger 与医院端实际结算数据做逐字段比对，
输出差异列表供后续异常分类使用
"""

import pandas as pd
import numpy as np
from typing import Optional, Dict, List, Tuple, Any
from datetime import datetime
from .logger import get_logger

logger = get_logger("shadow_ledger.diff")


class DiffComparisonEngine:
    """差异比对引擎：Shadow Ledger vs 医院端实际数据"""

    def __init__(self):
        """初始化差异比对引擎"""
        logger.info("初始化差异比对引擎")
        self.diff_list: List[Dict] = []

    def _compare_amount(
        self,
        hospital_amount: Any,
        shadow_amount: Any
    ) -> Dict:
        """比较金额字段

        Args:
            hospital_amount: 医院端金额
            shadow_amount: Shadow Ledger 反推金额

        Returns:
            包含 diff_amount, diff_ratio, is_different 的字典
        """
        result = {
            "diff_amount": None,
            "diff_ratio": None,
            "is_different": False,
            "hospital_amount": None,
            "shadow_amount": None,
            "message": ""
        }

        # 转换为数值
        try:
            h_amount = float(hospital_amount) if hospital_amount not in (None, "", np.nan) else 0.0
            s_amount = float(shadow_amount) if shadow_amount not in (None, "", np.nan) else 0.0
        except (ValueError, TypeError):
            result["message"] = "金额格式错误"
            return result

        result["hospital_amount"] = h_amount
        result["shadow_amount"] = s_amount

        if h_amount == 0 and s_amount == 0:
            result["is_different"] = False
            result["message"] = "双方金额均为0"
            return result

        diff = h_amount - s_amount
        result["diff_amount"] = round(diff, 2)

        # 计算差异比率（相对于 Shadow 金额）
        if s_amount != 0:
            ratio = abs(diff) / s_amount
            result["diff_ratio"] = round(ratio, 4)
        else:
            result["diff_ratio"] = None

        # 判断是否有差异（阈值：0.01元或0.1%）
        if abs(diff) > 0.01 or (result["diff_ratio"] is not None and result["diff_ratio"] > 0.001):
            result["is_different"] = True
            if diff > 0:
                result["message"] = f"医院端多收了 {abs(diff):.2f} 元"
            else:
                result["message"] = f"医院端少收了 {abs(diff):.2f} 元"
        else:
            result["is_different"] = False
            result["message"] = "金额一致"

        return result

    def _compare_item_codes(
        self,
        hospital_code: Any,
        shadow_code: Any
    ) -> Dict:
        """比较科目编码

        Args:
            hospital_code: 医院端科目编码
            shadow_code: Shadow Ledger 反推的医院编码

        Returns:
            包含 is_match, hospital_code, shadow_code 的字典
        """
        result = {
            "is_match": False,
            "hospital_code": str(hospital_code).strip() if hospital_code not in (None, "", np.nan) else None,
            "shadow_code": str(shadow_code).strip() if shadow_code not in (None, "", np.nan) else None,
            "match_type": "exact",  # exact, partial, none
            "message": ""
        }

        h_code = result["hospital_code"]
        s_code = result["shadow_code"]

        # 处理 None/空情况
        if not h_code or h_code == "None":
            h_code = None
        if not s_code or s_code == "None":
            s_code = None

        # 两者都为空
        if h_code is None and s_code is None:
            result["is_match"] = True
            result["match_type"] = "both_null"
            result["message"] = "双方编码均为空"
            return result

        # 一方为空
        if h_code is None or s_code is None:
            result["is_match"] = False
            result["match_type"] = "null"
            if h_code is None:
                result["message"] = "医院端编码为空"
            else:
                result["message"] = "Shadow 反推编码为空"
            return result

        # 完全匹配
        if h_code == s_code:
            result["is_match"] = True
            result["match_type"] = "exact"
            result["message"] = "编码一致"
            return result

        # 部分匹配（互为子串）
        if h_code in s_code or s_code in h_code:
            result["is_match"] = True
            result["match_type"] = "partial"
            result["message"] = f"编码部分匹配: {h_code} vs {s_code}"
            return result

        # 前缀匹配
        if len(h_code) >= 6 and len(s_code) >= 6 and h_code[:6] == s_code[:6]:
            result["is_match"] = True
            result["match_type"] = "prefix"
            result["message"] = f"编码前缀一致: {h_code} vs {s_code}"
            return result

        # 完全不匹配
        result["is_match"] = False
        result["match_type"] = "none"
        result["message"] = f"编码不匹配: {h_code} vs {s_code}"
        return result

    def _compare_timestamps(
        self,
        hospital_time: Any,
        shadow_time: Any
    ) -> Dict:
        """比较时间字段

        Args:
            hospital_time: 医院端计费时间
            shadow_time: Shadow Ledger 反推的计费时间

        Returns:
            包含 time_diff_hours, is_different, hospital_time, shadow_time 的字典
        """
        result = {
            "time_diff_hours": None,
            "is_different": False,
            "hospital_time": None,
            "shadow_time": None,
            "message": ""
        }

        # 解析时间
        h_time = self._parse_time(hospital_time)
        s_time = self._parse_time(shadow_time)

        result["hospital_time"] = str(hospital_time) if hospital_time not in (None, "") else None
        result["shadow_time"] = str(shadow_time) if shadow_time not in (None, "") else None

        # 两者都解析失败或为空
        if h_time is None and s_time is None:
            result["is_different"] = False
            result["message"] = "双方时间均为空"
            return result

        # 一方为空
        if h_time is None or s_time is None:
            result["is_different"] = True
            if h_time is None:
                result["message"] = "医院端时间为空"
            else:
                result["message"] = "Shadow 时间为空"
            return result

        # 计算时间差（小时）
        diff = h_time - s_time
        diff_hours = diff.total_seconds() / 3600
        result["time_diff_hours"] = round(diff_hours, 2)

        # 判断是否有显著差异（超过1小时）
        if abs(diff_hours) > 1:
            result["is_different"] = True
            if diff_hours > 0:
                result["message"] = f"医院端计费晚于 Shadow {abs(diff_hours):.1f} 小时"
            else:
                result["message"] = f"医院端计费早于 Shadow {abs(diff_hours):.1f} 小时"
        else:
            result["is_different"] = False
            result["message"] = f"时间差异在1小时内 ({diff_hours:.1f}小时)"

        return result

    def _parse_time(self, time_val: Any) -> Optional[datetime]:
        """解析时间字符串为 datetime 对象"""
        if time_val is None or time_val == "" or (isinstance(time_val, float) and np.isnan(time_val)):
            return None

        if isinstance(time_val, datetime):
            return time_val

        time_str = str(time_val).strip()

        # 尝试多种时间格式
        formats = [
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
            "%Y/%m/%d %H:%M:%S",
            "%Y/%m/%d %H:%M",
            "%Y/%m/%d",
            "%Y%m%d %H:%M:%S",
            "%Y%m%d"
        ]

        for fmt in formats:
            try:
                return datetime.strptime(time_str, fmt)
            except ValueError:
                continue

        return None

    def compare_record(
        self,
        hospital_record: pd.Series,
        shadow_record: Dict
    ) -> Dict:
        """比对单条医院端记录与对应的 Shadow Record

        Args:
            hospital_record: 医院端结算记录（单行 Series）
            shadow_record: Shadow Ledger 中的反推记录（字典）

        Returns:
            差异比对结果字典
        """
        diff_result = {
            "record_id": hospital_record.get("record_id", ""),
            "inpatient_id": hospital_record.get("inpatient_id", ""),
            "dept_code": hospital_record.get("dept_code", ""),
            "dept_name": hospital_record.get("dept_name", ""),
            "drg_group": hospital_record.get("drg_group", ""),

            # 金额比对
            "amount_comparison": self._compare_amount(
                hospital_record.get("total_amount"),
                shadow_record.get("shadow_total_amount")
            ),

            # 科目编码比对
            "item_code_comparison": self._compare_item_codes(
                hospital_record.get("item_code"),
                shadow_record.get("shadow_item_code")
            ),

            # 时间比对
            "timestamp_comparison": self._compare_timestamps(
                hospital_record.get("charge_time"),
                shadow_record.get("shadow_charge_time")
            ),

            # 手术编码比对
            "surgery_code_comparison": self._compare_item_codes(
                hospital_record.get("surgery_code"),
                shadow_record.get("shadow_surgery_code")
            ),

            # 诊断编码比对
            "diagnosis_code_comparison": self._compare_item_codes(
                hospital_record.get("diagnosis_code"),
                shadow_record.get("shadow_diagnosis_code")
            ),

            # 数量比对
            "quantity_comparison": {
                "hospital_quantity": hospital_record.get("quantity"),
                "shadow_quantity": shadow_record.get("shadow_quantity"),
                "is_different": hospital_record.get("quantity") != shadow_record.get("shadow_quantity"),
                "message": ""
            },

            # 单价比对
            "unit_price_comparison": {
                "hospital_unit_price": hospital_record.get("unit_price"),
                "shadow_unit_price": shadow_record.get("shadow_unit_price"),
                "is_different": hospital_record.get("unit_price") != shadow_record.get("shadow_unit_price"),
                "message": ""
            },

            # 医保原始数据
            "insurance_upload_seq": shadow_record.get("insurance_upload_seq", ""),
            "insurance_approved_amount": shadow_record.get("insurance_approved_amount", 0),
            "insurance_diff_code": shadow_record.get("insurance_diff_code", ""),
            "insurance_error_type": shadow_record.get("insurance_error_type", ""),

            # 推理元数据
            "inference_confidence": shadow_record.get("inference_confidence", ""),
            "inference_method": shadow_record.get("inference_method", ""),

            # 汇总字段
            "has_any_diff": False,
            "diff_count": 0,
            "critical_diff": False,
            "summary": ""
        }

        # 计算汇总字段
        comparisons = [
            diff_result["amount_comparison"],
            diff_result["item_code_comparison"],
            diff_result["timestamp_comparison"],
            diff_result["surgery_code_comparison"],
            diff_result["diagnosis_code_comparison"],
            diff_result["quantity_comparison"],
            diff_result["unit_price_comparison"]
        ]

        diff_count = sum(1 for c in comparisons if c.get("is_different", False))
        diff_result["diff_count"] = diff_count
        diff_result["has_any_diff"] = diff_count > 0

        # 判断是否为关键差异（金额差异 > 10% 或 编码完全不匹配）
        amount_diff = diff_result["amount_comparison"]
        if amount_diff.get("is_different", False):
            ratio = amount_diff.get("diff_ratio")
            if ratio is not None and ratio > 0.1:  # 10%以上差异
                diff_result["critical_diff"] = True

        if diff_result["item_code_comparison"].get("match_type") == "none":
            diff_result["critical_diff"] = True

        # 生成汇总描述
        if diff_count == 0:
            diff_result["summary"] = "无差异"
        elif diff_count == 1:
            diff_result["summary"] = f"1项差异: {comparisons[diff_count-1].get('message', '')}"
        else:
            critical_msgs = [c.get("message", "") for c in comparisons if c.get("is_different", False)]
            diff_result["summary"] = f"{diff_count}项差异; 关键: {critical_msgs[0] if critical_msgs else ''}"

        return diff_result

    def batch_compare(
        self,
        shadow_df: pd.DataFrame,
        hospital_df: pd.DataFrame
    ) -> List[Dict]:
        """批量比对 Shadow Ledger 与医院端数据

        Args:
            shadow_df: Shadow Ledger DataFrame
            hospital_df: 医院端结算 DataFrame

        Returns:
            差异列表，每项对应一条医院端记录的差异详情
        """
        if shadow_df is None or shadow_df.empty:
            logger.warning("Shadow Ledger 为空，跳过比对")
            return []
        if hospital_df is None or hospital_df.empty:
            logger.warning("医院端数据为空，跳过比对")
            return []

        logger.info(f"开始批量比对: Shadow={len(shadow_df)} 条, 医院端={len(hospital_df)} 条")
        diff_list = []

        # 建立医院端数据的索引（按 inpatient_id + item_code）
        hospital_records = {}
        for _, h_row in hospital_df.iterrows():
            key = (h_row.get("inpatient_id", ""), h_row.get("item_code", ""))
            if key not in hospital_records:
                hospital_records[key] = []
            hospital_records[key].append(h_row)

        # 遍历 Shadow Ledger，查找对应的医院端记录
        for _, shadow_row in shadow_df.iterrows():
            inpatient_id = shadow_row.get("shadow_inpatient_id", "")
            shadow_item_code = shadow_row.get("shadow_item_code", "")

            # 尝试精确匹配
            key = (inpatient_id, shadow_item_code)
            matched_records = hospital_records.get(key, [])

            if matched_records:
                # 使用第一条匹配记录
                h_record = matched_records[0]
                hospital_records[key].remove(h_record)  # 移除已匹配的记录
            else:
                # 尝试按 inpatient_id 匹配（编码可能为空或不匹配）
                h_records_by_id = hospital_records.get((inpatient_id, ""), [])
                if h_records_by_id:
                    h_record = h_records_by_id[0]
                    hospital_records[(inpatient_id, "")].remove(h_record)
                else:
                    # 没有匹配的医院端记录，记录为缺失
                    diff_list.append({
                        "record_id": None,
                        "inpatient_id": inpatient_id,
                        "dept_code": None,
                        "dept_name": None,
                        "drg_group": shadow_row.get("shadow_drg_group", ""),
                        "amount_comparison": {
                            "hospital_amount": None,
                            "shadow_amount": shadow_row.get("shadow_total_amount"),
                            "diff_amount": None,
                            "is_different": True,
                            "message": "医院端无对应记录"
                        },
                        "item_code_comparison": {
                            "hospital_code": None,
                            "shadow_code": shadow_item_code,
                            "is_match": False,
                            "message": "医院端无对应记录"
                        },
                        "timestamp_comparison": {
                            "hospital_time": None,
                            "shadow_time": shadow_row.get("shadow_charge_time"),
                            "time_diff_hours": None,
                            "is_different": True,
                            "message": "医院端无对应记录"
                        },
                        "surgery_code_comparison": {
                            "hospital_code": None,
                            "shadow_code": shadow_row.get("shadow_surgery_code"),
                            "is_match": False,
                            "message": "医院端无对应记录"
                        },
                        "diagnosis_code_comparison": {
                            "hospital_code": None,
                            "shadow_code": shadow_row.get("shadow_diagnosis_code"),
                            "is_match": False,
                            "message": "医院端无对应记录"
                        },
                        "quantity_comparison": {
                            "hospital_quantity": None,
                            "shadow_quantity": shadow_row.get("shadow_quantity"),
                            "is_different": True,
                            "message": "医院端无对应记录"
                        },
                        "unit_price_comparison": {
                            "hospital_unit_price": None,
                            "shadow_unit_price": shadow_row.get("shadow_unit_price"),
                            "is_different": True,
                            "message": "医院端无对应记录"
                        },
                        "insurance_upload_seq": shadow_row.get("insurance_upload_seq", ""),
                        "insurance_approved_amount": shadow_row.get("insurance_approved_amount", 0),
                        "insurance_diff_code": shadow_row.get("insurance_diff_code", ""),
                        "insurance_error_type": shadow_row.get("insurance_error_type", ""),
                        "inference_confidence": shadow_row.get("inference_confidence", ""),
                        "inference_method": shadow_row.get("inference_method", ""),
                        "has_any_diff": True,
                        "diff_count": 7,
                        "critical_diff": True,
                        "summary": "医院端无对应记录"
                    })
                    continue

            # 执行比对
            diff_result = self.compare_record(h_record, shadow_row.to_dict())
            diff_list.append(diff_result)

        # 检查是否有未匹配的医院端记录（医院有但 Shadow 没有）
        unmatched_hospital = []
        for key, records in hospital_records.items():
            unmatched_hospital.extend(records)

        if unmatched_hospital:
            for h_record in unmatched_hospital:
                diff_list.append({
                    "record_id": h_record.get("record_id", ""),
                    "inpatient_id": h_record.get("inpatient_id", ""),
                    "dept_code": h_record.get("dept_code", ""),
                    "dept_name": h_record.get("dept_name", ""),
                    "drg_group": h_record.get("drg_group", ""),
                    "amount_comparison": {
                        "hospital_amount": h_record.get("total_amount"),
                        "shadow_amount": None,
                        "diff_amount": None,
                        "is_different": True,
                        "message": "医保回传无对应记录"
                    },
                    "item_code_comparison": {
                        "hospital_code": h_record.get("item_code"),
                        "shadow_code": None,
                        "is_match": False,
                        "message": "医保回传无对应记录"
                    },
                    "timestamp_comparison": {
                        "hospital_time": h_record.get("charge_time"),
                        "shadow_time": None,
                        "time_diff_hours": None,
                        "is_different": True,
                        "message": "医保回传无对应记录"
                    },
                    "surgery_code_comparison": {
                        "hospital_code": h_record.get("surgery_code"),
                        "shadow_code": None,
                        "is_match": False,
                        "message": "医保回传无对应记录"
                    },
                    "diagnosis_code_comparison": {
                        "hospital_code": h_record.get("diagnosis_code"),
                        "shadow_code": None,
                        "is_match": False,
                        "message": "医保回传无对应记录"
                    },
                    "quantity_comparison": {
                        "hospital_quantity": h_record.get("quantity"),
                        "shadow_quantity": None,
                        "is_different": True,
                        "message": "医保回传无对应记录"
                    },
                    "unit_price_comparison": {
                        "hospital_unit_price": h_record.get("unit_price"),
                        "shadow_unit_price": None,
                        "is_different": True,
                        "message": "医保回传无对应记录"
                    },
                    "insurance_upload_seq": None,
                    "insurance_approved_amount": None,
                    "insurance_diff_code": None,
                    "insurance_error_type": None,
                    "inference_confidence": None,
                    "inference_method": None,
                    "has_any_diff": True,
                    "diff_count": 7,
                    "critical_diff": True,
                    "summary": "医保回传无对应记录"
                })

        self.diff_list = diff_list
        summary = self.get_diff_summary()
        logger.info(f"差异比对完成: 总记录={summary['total_records']}, 有差异={summary['records_with_diff']}, 关键差异={summary['critical_diff_count']}")
        return diff_list

    def get_diff_summary(self) -> Dict:
        """获取差异汇总统计

        Returns:
            包含总记录数、差异数、各类型差异统计的字典
        """
        if not self.diff_list:
            return {
                "total_records": 0,
                "records_with_diff": 0,
                "critical_diff_count": 0,
                "by_comparison_type": {}
            }

        total = len(self.diff_list)
        with_diff = sum(1 for d in self.diff_list if d.get("has_any_diff", False))
        critical = sum(1 for d in self.diff_list if d.get("critical_diff", False))

        by_type = {
            "amount": 0,
            "item_code": 0,
            "timestamp": 0,
            "surgery_code": 0,
            "diagnosis_code": 0,
            "quantity": 0,
            "unit_price": 0,
            "missing_hospital_record": 0,
            "missing_insurance_record": 0
        }

        for d in self.diff_list:
            # 统计各类型差异
            if d.get("amount_comparison", {}).get("is_different", False):
                by_type["amount"] += 1
            if d.get("item_code_comparison", {}).get("is_match", False) is False:
                by_type["item_code"] += 1
            if d.get("timestamp_comparison", {}).get("is_different", False):
                by_type["timestamp"] += 1
            if d.get("surgery_code_comparison", {}).get("is_match", False) is False:
                by_type["surgery_code"] += 1
            if d.get("diagnosis_code_comparison", {}).get("is_match", False) is False:
                by_type["diagnosis_code"] += 1
            if d.get("quantity_comparison", {}).get("is_different", False):
                by_type["quantity"] += 1
            if d.get("unit_price_comparison", {}).get("is_different", False):
                by_type["unit_price"] += 1

            # 统计缺失情况
            summary = d.get("summary", "")
            if "医院端无对应记录" in summary:
                by_type["missing_hospital_record"] += 1
            if "医保回传无对应记录" in summary:
                by_type["missing_insurance_record"] += 1

        return {
            "total_records": total,
            "records_with_diff": with_diff,
            "critical_diff_count": critical,
            "diff_rate": round(with_diff / total, 4) if total > 0 else 0,
            "by_comparison_type": by_type
        }
