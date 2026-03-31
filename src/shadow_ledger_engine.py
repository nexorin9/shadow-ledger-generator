# shadow-ledger-generator/src/shadow_ledger_engine.py
"""反向推理引擎 - Shadow Ledger生成器

核心创新：根据医保平台回传数据 + 历史对照关系，反推医院端应然数据
"""

import pandas as pd
import numpy as np
from typing import Optional, Dict, List, Tuple
from collections import defaultdict
from .logger import get_logger

logger = get_logger("shadow_ledger.engine")


class ShadowLedgerEngine:
    """反向推理引擎：根据医保回传反推医院端应然数据"""

    def __init__(self, history_df: pd.DataFrame, mapping_manager):
        """初始化反向推理引擎

        Args:
            history_df: 历史结算对照数据 DataFrame
                       包含字段: seq, inpatient_id, hospital_upload_amount,
                       insurance_approved_amount, settlement_date, drg_group, appeal_result
            mapping_manager: CodeMappingManager 实例，用于医院-医保编码映射
        """
        logger.info("初始化反向推理引擎")
        self.history_df = history_df
        self.mapping_manager = mapping_manager

        # 历史基准关系缓存
        self._drg_ratio_cache: Dict[str, float] = {}
        self._global_ratio: float = 0.0
        self._drg_amounts_cache: Dict[str, Dict] = {}

        # 构建历史基准
        self._build_baseline()
        logger.info("反向推理引擎初始化完成")

    def _build_baseline(self):
        """从历史数据构建基准关系"""
        logger.debug("开始构建历史基准关系")
        if self.history_df is None or self.history_df.empty:
            return

        # 计算整体拨付率（医院上传金额 / 医保核准金额 的平均值）
        valid_mask = (
            (self.history_df["hospital_upload_amount"] > 0) &
            (self.history_df["insurance_approved_amount"] > 0)
        )
        if valid_mask.any():
            ratios = (
                self.history_df.loc[valid_mask, "hospital_upload_amount"] /
                self.history_df.loc[valid_mask, "insurance_approved_amount"]
            )
            self._global_ratio = ratios.mean()

        # 按 DRG 病组计算拨付率
        drg_groups = self.history_df["drg_group"].dropna().unique()
        for drg in drg_groups:
            drg_mask = (
                (self.history_df["drg_group"] == drg) &
                (self.history_df["hospital_upload_amount"] > 0) &
                (self.history_df["insurance_approved_amount"] > 0)
            )
            if drg_mask.any():
                drg_data = self.history_df.loc[drg_mask]
                drg_ratios = (
                    drg_data["hospital_upload_amount"] /
                    drg_data["insurance_approved_amount"]
                )
                self._drg_ratio_cache[drg] = drg_ratios.mean()

                # 按DRG存储金额分布，用于后续异常检测
                self._drg_amounts_cache[drg] = {
                    "hospital_mean": drg_data["hospital_upload_amount"].mean(),
                    "hospital_std": drg_data["hospital_upload_amount"].std(),
                    "insurance_mean": drg_data["insurance_approved_amount"].mean(),
                    "insurance_std": drg_data["insurance_approved_amount"].std(),
                    "count": len(drg_data)
                }

    def _infer_amount_from_history(
        self,
        insurance_approved_amount: float,
        drg_group: Optional[str] = None
    ) -> float:
        """根据医保核准金额反推医院端应然金额

        Args:
            insurance_approved_amount: 医保审核后核准金额
            drg_group: DRG病组（可选，用于更精确的推算）

        Returns:
            反推的医院端应然金额
        """
        if pd.isna(insurance_approved_amount) or insurance_approved_amount <= 0:
            return 0.0

        # 如果有 DRG 特异性比率，使用它；否则使用全局比率
        if drg_group and drg_group in self._drg_ratio_cache:
            ratio = self._drg_ratio_cache[drg_group]
        else:
            ratio = self._global_ratio if self._global_ratio > 0 else 1.02

        # 反推：医院金额 = 医保金额 * 比率
        inferred = insurance_approved_amount * ratio

        return round(inferred, 2)

    def _infer_item_codes_from_insurance(
        self,
        insurance_item_code: str
    ) -> List[Dict]:
        """根据医保目录编码反推医院端可能的编码列表

        由于映射是多对一的（多个医院编码可能对应同一个医保编码），
        反推只能得到可能的医院编码集合

        Args:
            insurance_item_code: 医保目录编码

        Returns:
            可能的医院编码信息列表，每项包含 code, name, mapping_status
        """
        if not insurance_item_code or insurance_item_code == "":
            return []

        # 遍历映射表，找出映射到该医保编码的所有医院编码
        possible_codes = []

        if self.mapping_manager and self.mapping_manager.df is not None:
            # 医保编码 -> 医院编码是反向查找
            matches = self.mapping_manager.df[
                self.mapping_manager.df["insurance_item_code"] == insurance_item_code
            ]

            for _, row in matches.iterrows():
                possible_codes.append({
                    "hospital_item_code": str(row.get("hospital_item_code", "")).strip(),
                    "hospital_item_name": str(row.get("hospital_item_name", "")).strip(),
                    "mapping_status": str(row.get("mapping_status", "")).strip()
                })

        return possible_codes

    def build_shadow_record(
        self,
        insurance_record: pd.Series,
        hospital_df: Optional[pd.DataFrame] = None
    ) -> Dict:
        """根据单条医保回传记录生成对应的Shadow Record

        Args:
            insurance_record: 医保平台回传记录（单行 Series）
            hospital_df: 医院端数据（可选，用于辅助匹配）

        Returns:
            Shadow Record 字典，包含反推的医院端应然数据
        """
        shadow = {
            "shadow_record_id": f"SH_{insurance_record.get('upload_seq', '')}",
            "shadow_inpatient_id": insurance_record.get("inpatient_id", ""),
            "shadow_item_code": None,  # 反推的医院编码（可能为空，因为多对一映射）
            "shadow_item_name": None,
            "shadow_quantity": 1,  # 默认值，反推时通常无法精确推断数量
            "shadow_unit_price": None,
            "shadow_total_amount": None,
            "shadow_charge_time": insurance_record.get("return_time", ""),
            "shadow_surgery_code": None,
            "shadow_diagnosis_code": None,
            "shadow_drg_group": None,
            "shadow_source": "inferred",  # 标记为反推数据

            # 医保原始数据快照（用于后续比对）
            "insurance_upload_seq": insurance_record.get("upload_seq", ""),
            "insurance_uploaded_amount": insurance_record.get("uploaded_amount", 0),
            "insurance_reviewed_amount": insurance_record.get("reviewed_amount", 0),
            "insurance_approved_amount": insurance_record.get("approved_amount", 0),
            "insurance_diff_code": insurance_record.get("diff_code", ""),
            "insurance_diff_reason": insurance_record.get("diff_reason", ""),
            "insurance_error_type": insurance_record.get("error_type", ""),
            "insurance_platform_batch": insurance_record.get("platform_batch_no", ""),

            # 推理过程元数据
            "inference_drg_ratio": None,
            "inference_confidence": "low",
            "inference_method": "historical_baseline"
        }

        # 从历史数据中获取该 inpatient_id 所属的 DRG
        drg_group = None
        if hospital_df is not None and not hospital_df.empty:
            inpatient_id = insurance_record.get("inpatient_id", "")
            matching = hospital_df[hospital_df["inpatient_id"] == inpatient_id]
            if not matching.empty:
                drg_group = matching.iloc[0].get("drg_group", None)
                shadow["shadow_drg_group"] = drg_group

                # 尝试获取手术编码
                surgery_code = matching.iloc[0].get("surgery_code", None)
                if surgery_code and surgery_code != "":
                    shadow["shadow_surgery_code"] = surgery_code

                # 尝试获取诊断编码
                diagnosis_code = matching.iloc[0].get("diagnosis_code", None)
                if diagnosis_code and diagnosis_code != "":
                    shadow["shadow_diagnosis_code"] = diagnosis_code

                # 尝试获取计费时间
                charge_time = matching.iloc[0].get("charge_time", None)
                if charge_time and charge_time != "":
                    shadow["shadow_charge_time"] = charge_time

        # 优先使用传入的 drg_group
        if drg_group is None:
            drg_group = shadow.get("shadow_drg_group")

        # 根据医保核准金额反推医院应然金额
        insurance_approved = insurance_record.get("approved_amount", 0)
        if pd.notna(insurance_approved) and insurance_approved > 0:
            # 获取对应的DRG比率
            ratio = self._global_ratio
            inference_method = "global_baseline"

            if drg_group and drg_group in self._drg_ratio_cache:
                ratio = self._drg_ratio_cache[drg_group]
                inference_method = "drg_baseline"

            shadow["inference_drg_ratio"] = round(ratio, 4)
            shadow["inference_method"] = inference_method

            # 计算反推金额
            inferred_amount = self._infer_amount_from_history(insurance_approved, drg_group)
            shadow["shadow_total_amount"] = inferred_amount

            # 根据历史比率计算置信度
            if drg_group and drg_group in self._drg_amounts_cache:
                cache_info = self._drg_amounts_cache[drg_group]
                count = cache_info.get("count", 0)
                if count >= 50:
                    shadow["inference_confidence"] = "high"
                elif count >= 20:
                    shadow["inference_confidence"] = "medium"

        # 尝试反推医院端编码
        insurance_item_code = insurance_record.get("insurance_item_code", None) \
            if "insurance_item_code" in insurance_record else None

        if not insurance_item_code or insurance_item_code == "":
            # 如果医保记录中有 uploaded_amount，可以尝试匹配医院记录
            insurance_uploaded = insurance_record.get("uploaded_amount", 0)
            if hospital_df is not None and not hospital_df.empty and pd.notna(insurance_uploaded):
                inpatient_id = insurance_record.get("inpatient_id", "")
                matching = hospital_df[hospital_df["inpatient_id"] == inpatient_id]
                if not matching.empty:
                    # 尝试金额匹配
                    for _, h_record in matching.iterrows():
                        h_amount = h_record.get("total_amount", 0)
                        if pd.notna(h_amount) and abs(float(h_amount) - float(insurance_uploaded)) < 1.0:
                            shadow["shadow_item_code"] = h_record.get("item_code", None)
                            shadow["shadow_item_name"] = h_record.get("item_name", None)
                            shadow["shadow_quantity"] = h_record.get("quantity", 1)
                            shadow["shadow_unit_price"] = h_record.get("unit_price", None)
                            break

        return shadow

    def generate_shadow_ledger(
        self,
        insurance_df: pd.DataFrame,
        hospital_df: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """批量生成 Shadow Ledger

        Args:
            insurance_df: 医保平台回传 DataFrame
            hospital_df: 医院端结算 DataFrame（可选，用于辅助匹配）

        Returns:
            Shadow Ledger DataFrame
        """
        if insurance_df is None or insurance_df.empty:
            logger.warning("医保回传数据为空")
            return pd.DataFrame()

        logger.info(f"开始生成 Shadow Ledger，共 {len(insurance_df)} 条医保回传记录")
        shadow_records = []

        for _, insurance_record in insurance_df.iterrows():
            shadow = self.build_shadow_record(insurance_record, hospital_df)
            shadow_records.append(shadow)

        if not shadow_records:
            logger.warning("未生成任何 Shadow Record")
            return pd.DataFrame()

        shadow_df = pd.DataFrame(shadow_records)

        # 添加序号列
        shadow_df.insert(0, "shadow_seq", range(1, len(shadow_df) + 1))

        logger.info(f"Shadow Ledger 生成完成，共 {len(shadow_df)} 条记录")
        return shadow_df

    def get_baseline_stats(self) -> Dict:
        """获取基准统计信息

        Returns:
            包含基准比率、DRG分布等信息的字典
        """
        return {
            "global_ratio": round(self._global_ratio, 4) if self._global_ratio > 0 else None,
            "drg_ratios": {k: round(v, 4) for k, v in self._drg_ratio_cache.items()},
            "drg_amount_stats": self._drg_amounts_cache,
            "history_record_count": len(self.history_df) if self.history_df is not None else 0
        }

    def detect_anomalous_approved_amount(
        self,
        insurance_approved_amount: float,
        drg_group: Optional[str] = None
    ) -> Dict:
        """检测医保核准金额是否异常（偏离历史分布）

        Args:
            insurance_approved_amount: 医保核准金额
            drg_group: DRG病组

        Returns:
            异常检测结果，包含 is_anomaly, z_score, percentile 等
        """
        result = {
            "is_anomaly": False,
            "z_score": None,
            "percentile": None,
            "drg_mean": None,
            "drg_std": None,
            "message": ""
        }

        if drg_group and drg_group in self._drg_amounts_cache:
            stats = self._drg_amounts_cache[drg_group]
            mean = stats.get("insurance_mean", 0)
            std = stats.get("insurance_std", 0)

            result["drg_mean"] = mean
            result["drg_std"] = std

            if std > 0:
                z_score = (insurance_approved_amount - mean) / std
                result["z_score"] = round(z_score, 2)

                # 计算百分位（简化版）
                if z_score > 3 or z_score < -3:
                    result["is_anomaly"] = True
                    result["message"] = f"金额偏离超过3个标准差 (z={z_score:.2f})"
                elif z_score > 2.5 or z_score < -2.5:
                    result["message"] = f"金额偏离超过2.5个标准差 (z={z_score:.2f})，建议关注"

        return result