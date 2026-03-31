# shadow-ledger-generator/src/cli_reporter.py
"""CLI报告生成器 - 命令行输出差异报告摘要

负责在命令行输出差异报告摘要，包括：
- 汇总统计
- 差异列表详情
- 按类别输出详情
- 疑似医保平台错误高亮
"""

import pandas as pd
from typing import Dict, List, Optional, Tuple


class CLIReporter:
    """CLI报告生成器"""

    # 异常类别中文名称
    CATEGORY_NAMES = {
        "HOSPITAL_ERROR": "医院端错误",
        "PLATFORM_ERROR": "医保平台错误",
        "INTERFACE_BUG": "接口传输错误",
        "MAPPING_AMBIGUOUS": "编码映射歧义",
        "DATA_MISSING": "数据缺失",
        "AMOUNT_MISMATCH": "金额差异",
        "OTHER": "其他"
    }

    # 类别颜色标记（用于终端显示）
    CATEGORY_COLORS = {
        "HOSPITAL_ERROR": "\033[33m",      # 黄色
        "PLATFORM_ERROR": "\033[31m",      # 红色（重点关注）
        "INTERFACE_BUG": "\033[35m",        # 紫色
        "MAPPING_AMBIGUOUS": "\033[36m",   # 青色
        "DATA_MISSING": "\033[34m",        # 蓝色
        "AMOUNT_MISMATCH": "\033[33m",     # 黄色
        "OTHER": "\033[37m"                # 白色
    }
    COLOR_RESET = "\033[0m"

    def __init__(self, use_color: bool = True):
        """初始化CLI报告生成器

        Args:
            use_color: 是否使用彩色输出（默认True，Windows环境会自动检测）
        """
        self.use_color = use_color and self._supports_color()

    def _supports_color(self) -> bool:
        """检测终端是否支持彩色输出"""
        import os
        import sys

        # Windows cmd.exe 不支持 ANSI 彩色
        if sys.platform == "win32":
            return False

        # 检查环境变量
        if os.getenv("TERM") == "dumb":
            return False

        return True

    def _color_text(self, text: str, color: str) -> str:
        """给文本添加颜色"""
        if not self.use_color:
            return text
        return f"{color}{text}{self.COLOR_RESET}"

    def _get_category_color(self, category: str) -> str:
        """获取类别的颜色"""
        return self.CATEGORY_COLORS.get(category, self.CATEGORY_COLORS["OTHER"])

    def _format_category_name(self, category: str) -> str:
        """格式化类别名称（带颜色）"""
        color = self._get_category_color(category)
        name = self.CATEGORY_NAMES.get(category, category)
        return self._color_text(name, color)

    def print_header(self, title: str, width: int = 80) -> None:
        """打印报告标题

        Args:
            title: 标题文本
            width: 标题宽度
        """
        separator = "=" * width
        print(f"\n{separator}")
        print(f"{self._color_text(title.center(width), self.CATEGORY_COLORS['PLATFORM_ERROR'])}")
        print(separator)

    def print_summary(self, total_records: int, diff_count: int, summary: Dict) -> None:
        """输出汇总统计

        Args:
            total_records: 总记录数
            diff_count: 差异记录数
            summary: 汇总字典（来自 AnomalyClassifier.get_category_summary）
        """
        print("\n" + "=" * 80)
        print(self._color_text("  差异汇总统计".center(76), "\033[1m"))
        print("=" * 80)

        # 基本统计
        print(f"\n{'总记录数:':<20} {total_records:,}")
        print(f"{'差异记录数:':<20} {diff_count:,}")
        print(f"{'差异率:':<20} {summary.get('anomaly_rate', 0):.2%}")

        # 关键差异
        critical_count = summary.get('critical_count', 0)
        platform_error_color = self.CATEGORY_COLORS["PLATFORM_ERROR"]
        if critical_count > 0:
            print(f"{'关键差异数:':<20} {self._color_text(str(critical_count), platform_error_color)}")
        else:
            print(f"{'关键差异数:':<20} {critical_count}")

        # 高置信度异常
        high_conf = summary.get('high_confidence_count', 0)
        print(f"{'高置信度异常:':<20} {high_conf}")

        # 疑似医保平台错误（重点关注）
        platform_errors = summary.get('platform_errors', 0)
        if platform_errors > 0:
            platform_error_color = self.CATEGORY_COLORS['PLATFORM_ERROR']
            print(f"\n{self._color_text('疑似医保平台错误: ', platform_error_color)}{self._color_text(str(platform_errors), platform_error_color)} 条 [需重点关注]")
        else:
            print(f"\n{'疑似医保平台错误:':<20} 0")

        # 各类型统计
        print("\n" + "-" * 40)
        print(self._color_text("各类型差异统计:", "\033[1m"))
        print("-" * 40)

        by_category = summary.get('by_category', {})
        for category, count in by_category.items():
            if count > 0:
                category_display = self._format_category_name(category)
                print(f"  {category_display:<20} {count:>6} 条")

        print()

    def print_diff_list(self, classified_df: pd.DataFrame, top_n: int = 20) -> None:
        """输出差异列表详情

        Args:
            classified_df: 分类后的差异 DataFrame
            top_n: 显示前 N 条
        """
        if classified_df is None or classified_df.empty:
            print("\n无差异记录。")
            return

        # 筛选有差异的记录
        diff_df = classified_df[classified_df.get('has_any_diff', classified_df.get('anomaly_category', '') != '') == True]

        if diff_df.empty:
            print("\n所有记录均无差异。")
            return

        print("\n" + "=" * 80)
        print(self._color_text(f"  差异列表详情（前 {min(top_n, len(diff_df))} 条）".center(76), "\033[1m"))
        print("=" * 80)

        # 按置信度排序
        diff_df = diff_df.sort_values('anomaly_confidence', ascending=False)

        for idx, (_, row) in enumerate(diff_df.head(top_n).iterrows(), 1):
            self._print_single_diff(row, idx)

        if len(diff_df) > top_n:
            print(f"\n... 还有 {len(diff_df) - top_n} 条差异记录未显示")

        print()

    def _print_single_diff(self, row: pd.Series, index: int) -> None:
        """打印单条差异详情"""
        category = row.get('anomaly_category', 'OTHER')
        confidence = row.get('anomaly_confidence', 0)
        inpatient_id = row.get('inpatient_id', 'N/A')
        dept_name = row.get('dept_name', 'N/A')
        summary = row.get('summary', '')
        record_id = row.get('record_id', 'N/A')

        # 金额信息
        amount_comp = row.get('amount_comparison', {})
        if isinstance(amount_comp, dict):
            hospital_amount = amount_comp.get('hospital_amount', 0)
            shadow_amount = amount_comp.get('shadow_amount', 0)
            diff_amount = amount_comp.get('diff_amount', 0)
        else:
            hospital_amount = shadow_amount = diff_amount = 0

        category_display = self._format_category_name(category)

        print(f"\n[{index}] {category_display} (置信度: {confidence:.0%})")
        print(f"    住院号: {inpatient_id} | 科室: {dept_name} | 记录ID: {record_id}")

        # 金额差异
        if hospital_amount is not None and shadow_amount is not None:
            print(f"    金额: 医院端 {hospital_amount:.2f} 元 vs Shadow {shadow_amount:.2f} 元")
            if diff_amount:
                diff_sign = "+" if diff_amount > 0 else ""
                print(f"         差异: {diff_sign}{diff_amount:.2f} 元")

        # 简要说明
        desc = row.get('category_description', summary)
        if desc:
            print(f"    说明: {desc}")

        # 关键标记
        if row.get('critical_diff', False):
            print(f"    {self._color_text('[关键差异]', self.CATEGORY_COLORS['PLATFORM_ERROR'])}")

    def print_category_details(self, classified_df: pd.DataFrame, category: str) -> None:
        """按类别输出详情

        Args:
            classified_df: 分类后的差异 DataFrame
            category: 异常类别（如 PLATFORM_ERROR）
        """
        if classified_df is None or classified_df.empty:
            print("\n无数据。")
            return

        category_df = classified_df[classified_df['anomaly_category'] == category]

        if category_df.empty:
            print(f"\n无 {self.CATEGORY_NAMES.get(category, category)} 类别的记录。")
            return

        print("\n" + "=" * 80)
        category_display = self._format_category_name(category)
        print(self._color_text(f"  {category_display} 明细".center(76), "\033[1m"))
        print("=" * 80)
        print(f"共 {len(category_df)} 条记录\n")

        for idx, (_, row) in enumerate(category_df.iterrows(), 1):
            inpatient_id = row.get('inpatient_id', 'N/A')
            dept_name = row.get('dept_name', 'N/A')
            confidence = row.get('anomaly_confidence', 0)
            desc = row.get('category_description', '')

            # 金额信息
            amount_comp = row.get('amount_comparison', {})
            if isinstance(amount_comp, dict):
                hospital_amount = amount_comp.get('hospital_amount', 0)
                shadow_amount = amount_comp.get('shadow_amount', 0)
                diff_amount = amount_comp.get('diff_amount', 0)
            else:
                hospital_amount = shadow_amount = diff_amount = 0

            print(f"[{idx}] 住院号: {inpatient_id} | 科室: {dept_name}")
            print(f"    置信度: {confidence:.0%}")

            if hospital_amount is not None and shadow_amount is not None:
                print(f"    金额: 医院端 {hospital_amount:.2f}元 vs Shadow {shadow_amount:.2f}元")
                if diff_amount:
                    diff_sign = "+" if diff_amount > 0 else ""
                    print(f"         差异: {diff_sign}{diff_amount:.2f}元")

            if desc:
                print(f"    说明: {desc}")

            print()

    def print_suspicious_platform_errors(self, classified_df: pd.DataFrame) -> None:
        """特别高亮疑似医保平台错误

        Args:
            classified_df: 分类后的差异 DataFrame
        """
        if classified_df is None or classified_df.empty:
            return

        platform_df = classified_df[classified_df['anomaly_category'] == 'PLATFORM_ERROR']

        if platform_df.empty:
            print("\n" + "-" * 40)
            print("未发现疑似医保平台错误。")
            print("-" * 40)
            return

        print("\n" + "=" * 80)
        print(self._color_text("  ⚠️  疑似医保平台错误 [需向医保中心核实]".center(72), self.CATEGORY_COLORS['PLATFORM_ERROR']))
        print("=" * 80)
        print(f"发现 {len(platform_df)} 条疑似医保平台错误，建议联系医保中心核实：\n")

        for idx, (_, row) in enumerate(platform_df.iterrows(), 1):
            inpatient_id = row.get('inpatient_id', 'N/A')
            dept_name = row.get('dept_name', 'N/A')
            record_id = row.get('record_id', 'N/A')
            confidence = row.get('anomaly_confidence', 0)

            # 医保相关信息
            insurance_seq = row.get('insurance_upload_seq', 'N/A')
            approved_amount = row.get('insurance_approved_amount', 0)
            diff_code = row.get('insurance_diff_code', 'N/A')
            error_type = row.get('insurance_error_type', 'N/A')

            # 金额信息
            amount_comp = row.get('amount_comparison', {})
            if isinstance(amount_comp, dict):
                hospital_amount = amount_comp.get('hospital_amount', 0)
                shadow_amount = amount_comp.get('shadow_amount', 0)
            else:
                hospital_amount = shadow_amount = 0

            print(f"{self._color_text(f'[{idx}]', self.CATEGORY_COLORS['PLATFORM_ERROR'])} 住院号: {inpatient_id} | 科室: {dept_name}")
            print(f"    记录ID: {record_id} | 医保上传序号: {insurance_seq}")
            print(f"    医保核准金额: {approved_amount:.2f}元")

            if hospital_amount is not None:
                print(f"    医院端金额: {hospital_amount:.2f}元")

            print(f"    差异代码: {diff_code} | 错误类型: {error_type}")
            print(f"    置信度: {confidence:.0%}")

            desc = row.get('category_description', '')
            if desc:
                print(f"    说明: {desc}")

            print()

        print("-" * 40)
        print("建议：以上记录请向医保中心核实确认是否为平台处理错误。")
        print("-" * 40)

    def print_dept_summary(self, classified_df: pd.DataFrame) -> None:
        """按科室输出差异汇总

        Args:
            classified_df: 分类后的差异 DataFrame
        """
        if classified_df is None or classified_df.empty:
            return

        diff_df = classified_df[classified_df.get('has_any_diff', False) == True]
        if diff_df.empty:
            return

        print("\n" + "=" * 80)
        print(self._color_text("  各科室差异分布".center(76), "\033[1m"))
        print("=" * 80)

        # 按科室分组统计
        dept_stats = diff_df.groupby('dept_name').agg({
            'record_id': 'count',
            'anomaly_category': lambda x: (x != 'OTHER').sum(),
            'critical_diff': 'sum'
        }).rename(columns={
            'record_id': 'total',
            'anomaly_category': 'anomaly_count',
            'critical_diff': 'critical_count'
        })

        dept_stats = dept_stats.sort_values('anomaly_count', ascending=False)

        print(f"\n{'科室':<20} {'总记录':>8} {'异常数':>8} {'关键差异':>10}")
        print("-" * 50)

        for dept_name, stats in dept_stats.iterrows():
            dept_display = dept_name if dept_name else '未知科室'
            print(f"{dept_display:<20} {stats['total']:>8} {stats['anomaly_count']:>8} {stats['critical_count']:>10}")

        print()

    def print_drg_summary(self, classified_df: pd.DataFrame) -> None:
        """按DRG病组输出差异汇总

        Args:
            classified_df: 分类后的差异 DataFrame
        """
        if classified_df is None or classified_df.empty:
            return

        diff_df = classified_df[classified_df.get('has_any_diff', False) == True]
        if diff_df.empty:
            return

        print("\n" + "=" * 80)
        print(self._color_text("  各DRG病组差异分布".center(76), "\033[1m"))
        print("=" * 80)

        # 按DRG分组统计
        drg_stats = diff_df.groupby('drg_group').agg({
            'record_id': 'count',
            'anomaly_category': lambda x: (x != 'OTHER').sum(),
            'critical_diff': 'sum'
        }).rename(columns={
            'record_id': 'total',
            'anomaly_category': 'anomaly_count',
            'critical_diff': 'critical_count'
        })

        drg_stats = drg_stats.sort_values('anomaly_count', ascending=False)

        print(f"\n{'DRG病组':<15} {'总记录':>8} {'异常数':>8} {'关键差异':>10}")
        print("-" * 45)

        for drg, stats in drg_stats.iterrows():
            drg_display = drg if drg else '未知病组'
            print(f"{drg_display:<15} {stats['total']:>8} {stats['anomaly_count']:>8} {stats['critical_count']:>10}")

        print()

    def print_full_report(self, classified_df: pd.DataFrame, summary: Dict) -> None:
        """输出完整报告

        Args:
            classified_df: 分类后的差异 DataFrame
            summary: 汇总字典
        """
        self.print_header("医保对账 Shadow Ledger 差异报告")

        total_records = summary.get('total_records', 0)
        diff_count = summary.get('total_anomalies', 0)

        # 汇总统计
        self.print_summary(total_records, diff_count, summary)

        # 科室分布
        self.print_dept_summary(classified_df)

        # DRG分布
        self.print_drg_summary(classified_df)

        # 疑似医保平台错误（重点高亮）
        self.print_suspicious_platform_errors(classified_df)

        # 差异列表详情
        self.print_diff_list(classified_df, top_n=20)

        # 页脚
        print("=" * 80)
        print("报告生成完成")
        print("=" * 80)