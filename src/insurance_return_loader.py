# shadow-ledger-generator/src/insurance_return_loader.py
"""医保平台回传数据加载器"""

import pandas as pd
from typing import Tuple, List, Optional
from .logger import get_logger

logger = get_logger("shadow_ledger.insurance_loader")


class InsuranceReturnLoader:
    """加载和验证医保平台回传数据"""

    REQUIRED_FIELDS = [
        "upload_seq", "inpatient_id", "uploaded_amount", "reviewed_amount",
        "diff_code", "diff_reason", "approved_amount", "return_time",
        "platform_batch_no", "error_type"
    ]

    NUMERIC_FIELDS = ["uploaded_amount", "reviewed_amount", "approved_amount"]

    PLATFORM_ERROR_CODE = "PLATFORM_ERROR"

    def __init__(self):
        logger.info("初始化医保平台回传数据加载器")
        self.df: Optional[pd.DataFrame] = None
        self._errors: List[str] = []

    def load_csv(self, path: str) -> pd.DataFrame:
        """加载CSV文件并验证字段类型"""
        logger.info(f"加载医保平台回传数据: {path}")
        try:
            self.df = pd.read_csv(path, dtype=str)
            self.df = self.df.fillna("")
            self._convert_types()
            logger.info(f"成功加载 {len(self.df)} 条医保回传记录")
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
        essential_fields = ["upload_seq", "inpatient_id", "approved_amount"]
        for field in essential_fields:
            if field in self.df.columns:
                empty_count = (self.df[field] == "").sum() + self.df[field].isna().sum()
                if empty_count > 0:
                    self._errors.append(f"字段 {field} 有 {empty_count} 条记录为空")

        # 检查金额逻辑一致性: reviewed_amount = uploaded_amount + 调整额
        # 这里只做基本检查：uploaded_amount 和 reviewed_amount 应为数值
        if "uploaded_amount" in self.df.columns and "reviewed_amount" in self.df.columns:
            valid_mask = (
                self.df["uploaded_amount"].notna() &
                self.df["reviewed_amount"].notna()
            )
            if valid_mask.any():
                # 检查是否有异常的负数审核金额（正常应该是调整后变小，但不是负数）
                negative_approved = (self.df.loc[valid_mask, "reviewed_amount"] < 0).sum()
                if negative_approved > 0:
                    self._errors.append(
                        f"发现 {negative_approved} 条记录的 reviewed_amount 为负数"
                    )

        # 检查 diff_code 的合法性
        if "diff_code" in self.df.columns:
            valid_diff_codes = ["NORMAL", "RATE_ADJUST", "EXCEED_LIMIT", "PLATFORM_ERROR"]
            invalid_codes = ~self.df["diff_code"].isin(valid_diff_codes)
            invalid_codes_count = (invalid_codes & (self.df["diff_code"] != "")).sum()
            if invalid_codes_count > 0:
                self._errors.append(
                    f"发现 {invalid_codes_count} 条记录的 diff_code 非法"
                )

        is_valid = len(self._errors) == 0
        return is_valid, self._errors

    def detect_missing_records(self, hospital_df: pd.DataFrame) -> List[dict]:
        """检测医院存在但医保回传中缺失的记录

        Args:
            hospital_df: 医院端结算数据 DataFrame

        Returns:
            缺失记录列表，每条包含 inpatient_id 和 record_id
        """
        if self.df is None or self.df.empty:
            return []

        if hospital_df is None or hospital_df.empty:
            return []

        # 获取医院端的所有 record_id 和 inpatient_id
        hospital_records = set(hospital_df["record_id"].dropna().astype(str).tolist())

        # 医保回传中没有直接对应 record_id，通过 inpatient_id 间接关联
        # 医保回传的 upload_seq 格式为 U001, U002 等
        # 医院端的 record_id 格式为 R001, R002 等
        # 两者序号应对应

        # 提取序号进行匹配
        def extract_seq(record_id):
            if pd.isna(record_id) or record_id == "":
                return None
            # 去掉前缀字母，取数字部分
            return record_id.lstrip("RULI")

        hospital_df = hospital_df.copy()
        hospital_df["_seq_num"] = hospital_df["record_id"].apply(extract_seq)

        self.df["_seq_num"] = self.df["upload_seq"].apply(extract_seq)

        # 找出医院有但医保没有的序号
        hospital_seqs = set(hospital_df["_seq_num"].dropna().tolist())
        insurance_seqs = set(self.df["_seq_num"].dropna().tolist())

        missing_seqs = hospital_seqs - insurance_seqs

        missing_records = []
        for seq in missing_seqs:
            seq_str = str(seq).zfill(3)
            matching_hospital = hospital_df[hospital_df["_seq_num"] == seq]
            if not matching_hospital.empty:
                row = matching_hospital.iloc[0]
                missing_records.append({
                    "record_id": row["record_id"],
                    "inpatient_id": row["inpatient_id"],
                    "dept_name": row.get("dept_name", ""),
                    "total_amount": row.get("total_amount", "")
                })

        return missing_records

    def detect_platform_errors(self) -> pd.DataFrame:
        """检测 diff_code=PLATFORM_ERROR 的记录

        Returns:
            医保平台错误记录 DataFrame
        """
        if self.df is None or self.df.empty:
            return pd.DataFrame()

        platform_errors = self.df[self.df["diff_code"] == self.PLATFORM_ERROR_CODE].copy()

        return platform_errors

    def get_inpatient_list(self) -> List[str]:
        """获取所有住院号列表"""
        if self.df is None:
            return []
        return self.df["inpatient_id"].dropna().unique().tolist()

    def get_batch_list(self) -> List[str]:
        """获取所有批次号列表"""
        if self.df is None:
            return []
        return self.df["platform_batch_no"].dropna().unique().tolist()

    def get_record_count(self) -> int:
        """获取总记录数"""
        if self.df is None:
            return 0
        return len(self.df)

    def get_platform_error_count(self) -> int:
        """获取医保平台错误记录数"""
        if self.df is None:
            return 0
        return len(self.df[self.df["diff_code"] == self.PLATFORM_ERROR_CODE])

    def filter_by_batch(self, batch_no: str) -> pd.DataFrame:
        """按批次号过滤"""
        if self.df is None:
            return pd.DataFrame()
        return self.df[self.df["platform_batch_no"] == batch_no].copy()

    def filter_by_diff_code(self, diff_code: str) -> pd.DataFrame:
        """按差异代码过滤"""
        if self.df is None:
            return pd.DataFrame()
        return self.df[self.df["diff_code"] == diff_code].copy()

    def get_summary(self) -> dict:
        """获取数据汇总信息"""
        if self.df is None or self.df.empty:
            return {}

        total = len(self.df)
        normal_count = len(self.df[self.df["diff_code"] == "NORMAL"])
        rate_adjust_count = len(self.df[self.df["diff_code"] == "RATE_ADJUST"])
        exceed_limit_count = len(self.df[self.df["diff_code"] == "EXCEED_LIMIT"])
        platform_error_count = len(self.df[self.df["diff_code"] == "PLATFORM_ERROR"])

        return {
            "total_records": total,
            "normal_count": normal_count,
            "rate_adjust_count": rate_adjust_count,
            "exceed_limit_count": exceed_limit_count,
            "platform_error_count": platform_error_count,
            "unique_inpatients": len(self.get_inpatient_list()),
            "unique_batches": len(self.get_batch_list())
        }