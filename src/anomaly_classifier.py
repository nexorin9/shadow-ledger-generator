# shadow-ledger-generator/src/anomaly_classifier.py
"""异常分类引擎 - 将差异比对结果分类为不同类型

分类类别：
- HOSPITAL_ERROR: 医院端错误
- PLATFORM_ERROR: 医保平台错误
- INTERFACE_BUG: 接口传输错误
- MAPPING_AMBIGUOUS: 编码映射歧义
- DATA_MISSING: 数据缺失
- AMOUNT_MISMATCH: 金额差异
- OTHER: 其他
"""

import pandas as pd
from typing import Dict, List, Optional, Tuple
from .logger import get_logger

logger = get_logger("shadow_ledger.anomaly")

# 异常类别定义
class AnomalyCategory:
    HOSPITAL_ERROR = "HOSPITAL_ERROR"
    PLATFORM_ERROR = "PLATFORM_ERROR"
    INTERFACE_BUG = "INTERFACE_BUG"
    MAPPING_AMBIGUOUS = "MAPPING_AMBIGUOUS"
    DATA_MISSING = "DATA_MISSING"
    AMOUNT_MISMATCH = "AMOUNT_MISMATCH"
    OTHER = "OTHER"


class AnomalyClassifier:
    """异常分类引擎：将差异分类为不同类型"""

    def __init__(self):
        """初始化异常分类引擎"""
        logger.info("初始化异常分类引擎")
        self.classified_results: List[Dict] = []

    def classify(
        self,
        diff_result: Dict,
        insurance_record: Optional[pd.Series] = None,
        hospital_record: Optional[pd.Series] = None
    ) -> Tuple[str, float]:
        """对单条差异结果进行分类

        Args:
            diff_result: 差异比对结果（来自 DiffComparisonEngine）
            insurance_record: 医保平台回传记录（可选）
            hospital_record: 医院端结算记录（可选）

        Returns:
            (category, confidence) 元组
        """
        category = AnomalyCategory.OTHER
        confidence = 0.5

        # 优先检测：数据完全缺失
        if self._is_missing_hospital_record(diff_result):
            category = AnomalyCategory.DATA_MISSING
            confidence = 0.9
            return category, confidence

        if self._is_missing_insurance_record(diff_result):
            category = AnomalyCategory.DATA_MISSING
            confidence = 0.9
            return category, confidence

        # 检测：医保平台错误 (diff_code=PLATFORM_ERROR 或 error_type 包含特定标记)
        if self._is_platform_error(diff_result, insurance_record):
            category = AnomalyCategory.PLATFORM_ERROR
            confidence = 0.85
            return category, confidence

        # 检测：金额差异显著但其他字段一致
        if self._is_amount_mismatch(diff_result):
            category = AnomalyCategory.AMOUNT_MISMATCH
            confidence = 0.75
            return category, confidence

        # 检测：编码映射歧义（映射状态为"未确认"或"已失效"）
        if self._is_mapping_ambiguous(diff_result, insurance_record):
            category = AnomalyCategory.MAPPING_AMBIGUOUS
            confidence = 0.7
            return category, confidence

        # 检测：接口传输错误（医保回传有记录但金额被截断/修改）
        if self._is_interface_bug(diff_result, insurance_record):
            category = AnomalyCategory.INTERFACE_BUG
            confidence = 0.6
            return category, confidence

        # 检测：医院端错误（金额计算错误、编码填错等）
        if self._is_hospital_error(diff_result, hospital_record):
            category = AnomalyCategory.HOSPITAL_ERROR
            confidence = 0.65
            return category, confidence

        # 其他情况
        category = AnomalyCategory.OTHER
        confidence = 0.5

        return category, confidence

    def _is_missing_hospital_record(self, diff_result: Dict) -> bool:
        """判断是否为医院端记录缺失"""
        summary = diff_result.get("summary", "")
        return "医院端无对应记录" in summary

    def _is_missing_insurance_record(self, diff_result: Dict) -> bool:
        """判断是否为医保回传记录缺失"""
        summary = diff_result.get("summary", "")
        return "医保回传无对应记录" in summary

    def _is_platform_error(
        self,
        diff_result: Dict,
        insurance_record: Optional[pd.Series]
    ) -> bool:
        """判断是否为医保平台错误"""
        # 优先检查 diff_code
        diff_code = diff_result.get("insurance_diff_code", "")
        if diff_code == "PLATFORM_ERROR":
            return True

        # 检查 error_type
        error_type = diff_result.get("insurance_error_type", "")
        if error_type and "PLATFORM" in str(error_type).upper():
            return True

        # 如果医保回传记录的 diff_code 是平台错误类型
        if insurance_record is not None:
            ins_diff_code = insurance_record.get("diff_code", "")
            if ins_diff_code == "PLATFORM_ERROR":
                return True
            ins_error_type = insurance_record.get("error_type", "")
            if ins_error_type and "PLATFORM" in str(ins_error_type).upper():
                return True

        return False

    def _is_amount_mismatch(self, diff_result: Dict) -> bool:
        """判断是否为金额差异（其他字段一致，仅金额差异）"""
        # 金额比对结果
        amount_comp = diff_result.get("amount_comparison", {})
        if not amount_comp.get("is_different", False):
            return False

        # 只有金额差异，其他字段一致
        item_match = diff_result.get("item_code_comparison", {}).get("is_match", False)
        time_diff = diff_result.get("timestamp_comparison", {}).get("is_different", False)
        surgery_match = diff_result.get("surgery_code_comparison", {}).get("is_match", True)
        diagnosis_match = diff_result.get("diagnosis_code_comparison", {}).get("is_match", True)

        # 金额差异显著（超过5%）
        diff_ratio = amount_comp.get("diff_ratio")
        if diff_ratio is not None and diff_ratio > 0.05:
            if item_match and not time_diff and surgery_match and diagnosis_match:
                return True

        return False

    def _is_mapping_ambiguous(
        self,
        diff_result: Dict,
        insurance_record: Optional[pd.Series]
    ) -> bool:
        """判断是否为编码映射歧义"""
        # 科目编码比对结果
        item_comp = diff_result.get("item_code_comparison", {})
        match_type = item_comp.get("match_type", "")

        # 编码完全不匹配
        if match_type == "none":
            # 检查是否是映射问题（医院有编码但与反推的不一致）
            hospital_code = item_comp.get("hospital_code")
            shadow_code = item_comp.get("shadow_code")
            if hospital_code and shadow_code:
                # 两者都有编码但不一致，可能是映射歧义
                return True

        return False

    def _is_interface_bug(
        self,
        diff_result: Dict,
        insurance_record: Optional[pd.Series]
    ) -> bool:
        """判断是否为接口传输错误"""
        # 医保核准金额与医院上传金额差异明显
        if insurance_record is not None:
            uploaded = insurance_record.get("uploaded_amount", 0)
            reviewed = insurance_record.get("reviewed_amount", 0)

            # 上传金额和审核后金额差异过大（非正常审核）
            if uploaded > 0 and reviewed > 0:
                ratio = abs(uploaded - reviewed) / uploaded
                if ratio > 0.3:  # 30%以上差异
                    return True

        # diff_code 显示有接口问题
        diff_code = diff_result.get("insurance_diff_code", "")
        interface_codes = ["INTERFACE_ERROR", "TRANSFER_ERROR", "DATA_CORRUPT"]
        if diff_code in interface_codes:
            return True

        return False

    def _is_hospital_error(
        self,
        diff_result: Dict,
        hospital_record: Optional[pd.Series]
    ) -> bool:
        """判断是否为医院端错误"""
        # 医院端编码为空
        item_comp = diff_result.get("item_code_comparison", {})
        hospital_code = item_comp.get("hospital_code")
        if hospital_code is None or hospital_code == "":
            # 医院端编码缺失
            shadow_code = item_comp.get("shadow_code")
            if shadow_code:
                return True

        # 时间异常
        time_comp = diff_result.get("timestamp_comparison", {})
        if time_comp.get("is_different", False):
            time_diff = time_comp.get("time_diff_hours")
            if time_diff is not None and abs(time_diff) > 24:  # 超过24小时
                return True

        # 金额计算明显错误（金额为负或异常大）
        if hospital_record is not None:
            total_amount = hospital_record.get("total_amount", 0)
            if total_amount < 0:
                return True

        return False

    def batch_classify(self, diff_list: List[Dict]) -> pd.DataFrame:
        """批量分类差异结果

        Args:
            diff_list: 差异列表（来自 DiffComparisonEngine.batch_compare）

        Returns:
            带分类结果的 DataFrame
        """
        if not diff_list:
            logger.warning("差异列表为空，跳过分类")
            return pd.DataFrame()

        logger.info(f"开始批量分类，共 {len(diff_list)} 条差异记录")
        classified = []
        for diff_result in diff_list:
            category, confidence = self.classify(diff_result)

            classified_result = diff_result.copy()
            classified_result["anomaly_category"] = category
            classified_result["anomaly_confidence"] = confidence

            # 记录疑似医保平台错误
            if category == AnomalyCategory.PLATFORM_ERROR:
                logger.debug(f"发现疑似医保平台错误: inpatient_id={diff_result.get('inpatient_id')}")

            # 生成分类说明
            classified_result["category_description"] = self._get_category_description(
                category, diff_result
            )

            classified.append(classified_result)

        self.classified_results = classified
        logger.info(f"分类完成，共 {len(classified)} 条记录")
        return pd.DataFrame(classified)

    def _get_category_description(self, category: str, diff_result: Dict) -> str:
        """获取分类描述"""
        descriptions = {
            AnomalyCategory.HOSPITAL_ERROR: "疑似医院端计费错误，建议核对原始计费记录",
            AnomalyCategory.PLATFORM_ERROR: "疑似医保平台处理错误，建议向医保中心核实",
            AnomalyCategory.INTERFACE_BUG: "疑似接口传输异常，建议检查数据交换日志",
            AnomalyCategory.MAPPING_AMBIGUOUS: "疑似编码映射不一致，建议核对医保目录对照表",
            AnomalyCategory.DATA_MISSING: "数据缺失需补充或核实",
            AnomalyCategory.AMOUNT_MISMATCH: "金额差异需对账确认",
            AnomalyCategory.OTHER: "其他类型差异，需人工进一步核查"
        }

        base_desc = descriptions.get(category, descriptions[AnomalyCategory.OTHER])

        # 添加关键差异信息
        if diff_result.get("critical_diff", False):
            base_desc += " [关键]"

        return base_desc

    def get_category_summary(self, classified_df: pd.DataFrame) -> Dict:
        """获取分类汇总统计

        Args:
            classified_df: 带分类结果的 DataFrame

        Returns:
            包含各类型差异数量的字典
        """
        if classified_df is None or classified_df.empty:
            return {
                "total_records": 0,
                "total_anomalies": 0,
                "by_category": {},
                "critical_count": 0,
                "high_confidence_count": 0
            }

        total = len(classified_df)
        anomalies = classified_df[classified_df["anomaly_category"] != AnomalyCategory.OTHER]

        # 按类别统计
        by_category = {}
        for cat in [
            AnomalyCategory.HOSPITAL_ERROR,
            AnomalyCategory.PLATFORM_ERROR,
            AnomalyCategory.INTERFACE_BUG,
            AnomalyCategory.MAPPING_AMBIGUOUS,
            AnomalyCategory.DATA_MISSING,
            AnomalyCategory.AMOUNT_MISMATCH,
            AnomalyCategory.OTHER
        ]:
            count = len(classified_df[classified_df["anomaly_category"] == cat])
            by_category[cat] = count

        # 关键差异数
        critical_count = len(classified_df[classified_df.get("critical_diff", False) == True])

        # 高置信度差异数（confidence >= 0.8）
        high_conf_count = len(
            classified_df[classified_df.get("anomaly_confidence", 0) >= 0.8]
        )

        # 疑似医保平台错误数（重点关注）
        platform_errors = by_category.get(AnomalyCategory.PLATFORM_ERROR, 0)

        return {
            "total_records": total,
            "total_anomalies": len(anomalies),
            "by_category": by_category,
            "critical_count": critical_count,
            "high_confidence_count": high_conf_count,
            "platform_errors": platform_errors,
            "anomaly_rate": round(len(anomalies) / total, 4) if total > 0 else 0
        }

    def get_suspicious_platform_errors(self, classified_df: pd.DataFrame) -> pd.DataFrame:
        """获取疑似医保平台错误的记录

        Args:
            classified_df: 带分类结果的 DataFrame

        Returns:
            仅包含 PLATFORM_ERROR 类别的 DataFrame
        """
        if classified_df is None or classified_df.empty:
            return pd.DataFrame()

        return classified_df[
            classified_df["anomaly_category"] == AnomalyCategory.PLATFORM_ERROR
        ]

    def get_high_confidence_anomalies(
        self,
        classified_df: pd.DataFrame,
        min_confidence: float = 0.8
    ) -> pd.DataFrame:
        """获取高置信度异常记录

        Args:
            classified_df: 带分类结果的 DataFrame
            min_confidence: 最低置信度阈值

        Returns:
            高置信度异常的 DataFrame
        """
        if classified_df is None or classified_df.empty:
            return pd.DataFrame()

        return classified_df[
            (classified_df["anomaly_category"] != AnomalyCategory.OTHER) &
            (classified_df["anomaly_confidence"] >= min_confidence)
        ]