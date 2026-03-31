# shadow-ledger-generator/src/code_mapping_manager.py
"""医院-医保编码映射管理器"""

import pandas as pd
from typing import List, Optional, Dict, Tuple
from .logger import get_logger

logger = get_logger("shadow_ledger.mapping")


class CodeMappingManager:
    """管理和查询医院-医保编码对照表"""

    MAPPING_STATUS_VALID = "有效"
    MAPPING_STATUS_UNCONFIRMED = "未确认"
    MAPPING_STATUS_EXPIRED = "已失效"

    VALID_STATUSES = [MAPPING_STATUS_VALID, MAPPING_STATUS_UNCONFIRMED, MAPPING_STATUS_EXPIRED]

    def __init__(self):
        logger.info("初始化编码映射管理器")
        self.df: Optional[pd.DataFrame] = None
        self._mapping_dict: Dict[str, dict] = {}

    def load_mapping(self, path: str) -> pd.DataFrame:
        """加载编码映射表CSV文件

        Args:
            path: CSV文件路径

        Returns:
            编码映射DataFrame
        """
        logger.info(f"加载编码映射表: {path}")
        try:
            self.df = pd.read_csv(path, dtype=str)
            self.df = self.df.fillna("")
            self._build_mapping_dict()
            stats = self.get_mapping_stats()
            logger.info(f"编码映射表加载完成: 总计 {stats['total']} 条, 有效 {stats['valid']} 条, 未确认 {stats['unconfirmed']} 条, 已失效 {stats['expired']} 条")
            return self.df
        except FileNotFoundError:
            logger.error(f"文件不存在: {path}")
            raise FileNotFoundError(f"文件不存在: {path}")
        except Exception as e:
            logger.error(f"加载编码映射表失败: {str(e)}")
            raise ValueError(f"加载编码映射表失败: {str(e)}")

    def _build_mapping_dict(self):
        """构建快速查询字典"""
        self._mapping_dict = {}
        if self.df is None or self.df.empty:
            return

        for _, row in self.df.iterrows():
            hospital_code = str(row.get("hospital_item_code", "")).strip()
            if hospital_code:
                self._mapping_dict[hospital_code] = {
                    "hospital_item_code": hospital_code,
                    "hospital_item_name": str(row.get("hospital_item_name", "")).strip(),
                    "insurance_item_code": str(row.get("insurance_item_code", "")).strip(),
                    "insurance_item_name": str(row.get("insurance_item_name", "")).strip(),
                    "mapping_status": str(row.get("mapping_status", "")).strip(),
                    "effective_date": str(row.get("effective_date", "")).strip()
                }

    def get_insurance_code(self, hospital_code: str) -> Optional[str]:
        """根据医院端编码获取医保目录编码

        Args:
            hospital_code: 医院端项目编码

        Returns:
            医保目录编码，若未映射则返回None
        """
        if not self._mapping_dict:
            return None

        mapping = self._mapping_dict.get(hospital_code)
        if mapping is None:
            return None

        insurance_code = mapping.get("insurance_item_code", "")
        if insurance_code == "":
            return None
        return insurance_code

    def get_mapping_info(self, hospital_code: str) -> Optional[dict]:
        """获取医院编码的完整映射信息

        Args:
            hospital_code: 医院端项目编码

        Returns:
            映射信息字典，包含所有字段，若未映射则返回None
        """
        if not self._mapping_dict:
            return None
        return self._mapping_dict.get(hospital_code)

    def get_mapping_status(self, hospital_code: str) -> Optional[str]:
        """获取医院编码的映射状态

        Args:
            hospital_code: 医院端项目编码

        Returns:
            映射状态字符串（有效/未确认/已失效），若未映射则返回None
        """
        mapping = self._mapping_dict.get(hospital_code)
        if mapping is None:
            return None
        return mapping.get("mapping_status")

    def is_mapping_valid(self, hospital_code: str) -> bool:
        """检查映射是否有效

        Args:
            hospital_code: 医院端项目编码

        Returns:
            若映射存在且状态为"有效"返回True，否则返回False
        """
        status = self.get_mapping_status(hospital_code)
        return status == self.MAPPING_STATUS_VALID

    def find_unmapped_codes(self, hospital_codes: List[str]) -> List[str]:
        """查找未映射的医院编码列表

        Args:
            hospital_codes: 医院端编码列表

        Returns:
            未映射的编码列表
        """
        unmapped = []
        for code in hospital_codes:
            if code not in self._mapping_dict:
                unmapped.append(code)
        return unmapped

    def find_invalid_codes(self, hospital_codes: List[str]) -> List[dict]:
        """查找映射无效的编码列表（包括未确认、已失效、未映射）

        Args:
            hospital_codes: 医院端编码列表

        Returns:
            无效映射信息列表，每条包含编码和无效原因
        """
        invalid_list = []

        for code in hospital_codes:
            if code not in self._mapping_dict:
                invalid_list.append({
                    "hospital_item_code": code,
                    "reason": "未映射",
                    "mapping_status": None
                })
                continue

            mapping = self._mapping_dict[code]
            status = mapping.get("mapping_status")

            if status == self.MAPPING_STATUS_UNCONFIRMED:
                invalid_list.append({
                    "hospital_item_code": code,
                    "hospital_item_name": mapping.get("hospital_item_name", ""),
                    "reason": "映射未确认",
                    "mapping_status": status
                })
            elif status == self.MAPPING_STATUS_EXPIRED:
                invalid_list.append({
                    "hospital_item_code": code,
                    "hospital_item_name": mapping.get("hospital_item_name", ""),
                    "reason": "映射已失效",
                    "mapping_status": status,
                    "effective_date": mapping.get("effective_date", "")
                })

        return invalid_list

    def get_all_mappings(self) -> pd.DataFrame:
        """获取所有映射关系的DataFrame

        Returns:
            完整映射表DataFrame
        """
        if self.df is None:
            return pd.DataFrame()
        return self.df.copy()

    def get_mapping_stats(self) -> dict:
        """获取映射统计信息

        Returns:
            统计字典，包含各状态数量
        """
        if self.df is None or self.df.empty:
            return {
                "total": 0,
                "valid": 0,
                "unconfirmed": 0,
                "expired": 0
            }

        status_counts = self.df["mapping_status"].value_counts()

        return {
            "total": len(self.df),
            "valid": status_counts.get(self.MAPPING_STATUS_VALID, 0),
            "unconfirmed": status_counts.get(self.MAPPING_STATUS_UNCONFIRMED, 0),
            "expired": status_counts.get(self.MAPPING_STATUS_EXPIRED, 0)
        }

    def filter_by_status(self, status: str) -> pd.DataFrame:
        """按映射状态过滤

        Args:
            status: 映射状态（有效/未确认/已失效）

        Returns:
            符合条件的DataFrame
        """
        if self.df is None or self.df.empty:
            return pd.DataFrame()
        return self.df[self.df["mapping_status"] == status].copy()

    def validate(self) -> Tuple[bool, List[str]]:
        """验证映射表数据

        Returns:
            (是否有效, 错误列表)
        """
        errors = []

        if self.df is None or self.df.empty:
            errors.append("映射表数据为空")
            return False, errors

        required_fields = ["hospital_item_code", "insurance_item_code", "mapping_status"]
        missing_fields = [f for f in required_fields if f not in self.df.columns]
        if missing_fields:
            errors.append(f"缺少必填字段: {', '.join(missing_fields)}")

        # 检查映射状态合法性
        invalid_statuses = ~self.df["mapping_status"].isin(self.VALID_STATUSES)
        invalid_count = invalid_statuses.sum()
        if invalid_count > 0:
            errors.append(f"发现 {invalid_count} 条记录的映射状态非法")

        # 检查医院编码是否重复
        duplicate_codes = self.df["hospital_item_code"].duplicated()
        dup_count = duplicate_codes.sum()
        if dup_count > 0:
            errors.append(f"发现 {dup_count} 个重复的医院编码")

        return len(errors) == 0, errors

    def get_record_count(self) -> int:
        """获取映射表记录总数"""
        if self.df is None:
            return 0
        return len(self.df)

    def hospital_to_insurance_batch(self, hospital_codes: List[str]) -> Dict[str, Optional[str]]:
        """批量转换医院编码到医保编码

        Args:
            hospital_codes: 医院端编码列表

        Returns:
            字典，key为医院编码，value为医保编码（未映射为None）
        """
        result = {}
        for code in hospital_codes:
            result[code] = self.get_insurance_code(code)
        return result