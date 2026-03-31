# shadow-ledger-generator/src/data_loader.py
"""医院端结算记录加载器"""

import pandas as pd
from typing import Tuple, List, Optional
from .logger import get_logger

logger = get_logger("shadow_ledger.loader")


class HospitalChargeLoader:
    """加载和验证医院端结算数据"""

    REQUIRED_FIELDS = [
        "record_id", "patient_id", "inpatient_id", "dept_code", "dept_name",
        "item_code", "item_name", "quantity", "unit_price", "total_amount",
        "charge_time", "surgery_code", "diagnosis_code", "drg_group"
    ]

    NUMERIC_FIELDS = ["quantity", "unit_price", "total_amount"]

    def __init__(self):
        logger.info("初始化医院端结算记录加载器")
        self.df: Optional[pd.DataFrame] = None
        self._errors: List[str] = []

    def load_csv(self, path: str) -> pd.DataFrame:
        """加载CSV文件并验证字段类型"""
        logger.info(f"加载医院端结算数据: {path}")
        try:
            self.df = pd.read_csv(path, dtype=str)
            self.df = self.df.fillna("")
            self._convert_types()
            logger.info(f"成功加载 {len(self.df)} 条医院端结算记录")
            return self.df
        except FileNotFoundError:
            logger.error(f"文件不存在: {path}")
            raise FileNotFoundError(f"文件不存在: {path}")
        except Exception as e:
            logger.error(f"加载CSV失败: {str(e)}")
            raise ValueError(f"加载CSV失败: {str(e)}")

    def _convert_types(self):
        """转换数值字段类型"""
        if self.df is None:
            return
        for field in self.NUMERIC_FIELDS:
            if field in self.df.columns:
                self.df[field] = pd.to_numeric(self.df[field], errors="coerce")

    def validate(self) -> Tuple[bool, List[str]]:
        """验证数据完整性和一致性"""
        self._errors = []

        if self.df is None or self.df.empty:
            self._errors.append("数据为空")
            return False, self._errors

        # 检查必填字段
        missing_fields = [f for f in self.REQUIRED_FIELDS if f not in self.df.columns]
        if missing_fields:
            self._errors.append(f"缺少必填字段: {', '.join(missing_fields)}")

        # 检查必填字段非空
        essential_fields = ["record_id", "inpatient_id", "item_code", "total_amount"]
        for field in essential_fields:
            if field in self.df.columns:
                empty_count = (self.df[field] == "").sum() + self.df[field].isna().sum()
                if empty_count > 0:
                    self._errors.append(f"字段 {field} 有 {empty_count} 条记录为空")

        # 检查金额一致性: total_amount = quantity * unit_price
        valid_mask = (
            (self.df["quantity"].notna()) &
            (self.df["unit_price"].notna()) &
            (self.df["total_amount"].notna())
        )
        if valid_mask.any():
            expected_amount = self.df.loc[valid_mask, "quantity"] * self.df.loc[valid_mask, "unit_price"]
            actual_amount = self.df.loc[valid_mask, "total_amount"]
            inconsistent = (~expected_amount.sub(actual_amount).abs().le(0.01))
            if inconsistent.any():
                self._errors.append(
                    f"金额不一致: {inconsistent.sum()} 条记录 (quantity * unit_price != total_amount)"
                )

        is_valid = len(self._errors) == 0
        return is_valid, self._errors

    def filter_by_dept(self, dept_code: str) -> pd.DataFrame:
        """按科室编码过滤"""
        if self.df is None:
            return pd.DataFrame()
        return self.df[self.df["dept_code"] == dept_code].copy()

    def filter_by_drg(self, drg_group: str) -> pd.DataFrame:
        """按DRG病组过滤"""
        if self.df is None:
            return pd.DataFrame()
        return self.df[self.df["drg_group"] == drg_group].copy()

    def get_dept_list(self) -> List[str]:
        """获取所有科室编码列表"""
        if self.df is None:
            return []
        return self.df["dept_code"].dropna().unique().tolist()

    def get_drg_list(self) -> List[str]:
        """获取所有DRG病组列表"""
        if self.df is None:
            return []
        return self.df["drg_group"].dropna().unique().tolist()

    def get_record_count(self) -> int:
        """获取总记录数"""
        if self.df is None:
            return 0
        return len(self.df)
