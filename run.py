#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""医保对账 Shadow Ledger 生成器 - 主入口脚本

从医保平台回传结算数据反向推断医院端应然数据，与实际数据比对，
输出差异报告。能发现医保侧系统错误、数据丢失、接口Bug等传统对账无法发现的问题。

用法:
    python run.py --hospital-data <path> --insurance-data <path> \\
                  --mapping-data <path> --history-data <path> \\
                  [--output-format cli|json|html] [--output-path <path>]

示例:
    # CLI 报告输出
    python run.py --hospital-data data/hospital_charges.csv \\
                  --insurance-data data/insurance_platform_return.csv \\
                  --mapping-data data/code_mapping.csv \\
                  --history-data data/settlement_history.csv \\
                  --output-format cli

    # JSON 格式导出
    python run.py --hospital-data data/hospital_charges.csv \\
                  --insurance-data data/insurance_platform_return.csv \\
                  --mapping-data data/code_mapping.csv \\
                  --history-data data/settlement_history.csv \\
                  --output-format json --output-path output/diff_report.json

    # HTML 可视化报告
    python run.py --hospital-data data/hospital_charges.csv \\
                  --insurance-data data/insurance_platform_return.csv \\
                  --mapping-data data/code_mapping.csv \\
                  --history-data data/settlement_history.csv \\
                  --output-format html --output-path output/diff_report.html
"""

import argparse
import sys
import os
from typing import Optional

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from src.data_loader import HospitalChargeLoader
from src.insurance_return_loader import InsuranceReturnLoader
from src.code_mapping_manager import CodeMappingManager
from src.shadow_ledger_engine import ShadowLedgerEngine
from src.diff_comparison_engine import DiffComparisonEngine
from src.anomaly_classifier import AnomalyClassifier
from src.cli_reporter import CLIReporter


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="医保对账 Shadow Ledger 生成器 - 从医保回传数据反向推断医院应然数据并比对差异",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run.py --hospital-data data/hospital_charges.csv \\
                --insurance-data data/insurance_platform_return.csv \\
                --mapping-data data/code_mapping.csv \\
                --history-data data/settlement_history.csv \\
                --output-format cli

  python run.py -h  # 查看完整帮助
        """
    )

    parser.add_argument(
        "--hospital-data",
        required=True,
        help="医院端结算数据 CSV 文件路径"
    )
    parser.add_argument(
        "--insurance-data",
        required=True,
        help="医保平台回传数据 CSV 文件路径"
    )
    parser.add_argument(
        "--mapping-data",
        required=True,
        help="医院-医保编码对照表 CSV 文件路径"
    )
    parser.add_argument(
        "--history-data",
        required=True,
        help="历史结算对照历史 CSV 文件路径"
    )
    parser.add_argument(
        "--output-format",
        choices=["cli", "json", "html"],
        default="cli",
        help="输出格式：cli(命令行)、json(JSON文件)、html(HTML报告)。默认: cli"
    )
    parser.add_argument(
        "--output-path",
        help="输出文件路径（当 output-format 为 json 或 html 时必需）"
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="禁用命令行彩色输出"
    )

    return parser.parse_args()


def load_data(args):
    """加载所有数据源

    Args:
        args: 命令行参数

    Returns:
        (hospital_df, insurance_df, mapping_manager, history_df)

    Raises:
        FileNotFoundError: 数据文件不存在
        ValueError: 数据加载或验证失败
    """
    print("正在加载数据...")

    # 1. 加载医院端结算数据
    print(f"  - 加载医院端结算数据: {args.hospital_data}")
    hospital_loader = HospitalChargeLoader()
    try:
        hospital_df = hospital_loader.load_csv(args.hospital_data)
    except FileNotFoundError as e:
        raise FileNotFoundError(f"医院端结算数据文件不存在: {args.hospital_data}") from e

    is_valid, errors = hospital_loader.validate()
    if not is_valid:
        print(f"  [!] 医院端数据验证警告: {', '.join(errors)}")
    print(f"  - 医院端数据: {len(hospital_df)} 条记录")

    # 2. 加载医保平台回传数据
    print(f"  - 加载医保平台回传数据: {args.insurance_data}")
    insurance_loader = InsuranceReturnLoader()
    try:
        insurance_df = insurance_loader.load_csv(args.insurance_data)
    except FileNotFoundError as e:
        raise FileNotFoundError(f"医保平台回传数据文件不存在: {args.insurance_data}") from e

    is_valid, errors = insurance_loader.validate()
    if not is_valid:
        print(f"  [!] 医保回传数据验证警告: {', '.join(errors)}")
    print(f"  - 医保回传数据: {len(insurance_df)} 条记录")

    # 检测缺失记录
    missing_records = insurance_loader.detect_missing_records(hospital_df)
    if missing_records:
        print(f"  [!] 发现 {len(missing_records)} 条医院端记录在医保回传中缺失")

    # 检测医保平台错误
    platform_errors = insurance_loader.detect_platform_errors()
    if not platform_errors.empty:
        print(f"  [!] 发现 {len(platform_errors)} 条医保平台错误记录")

    # 3. 加载编码映射表
    print(f"  - 加载编码映射表: {args.mapping_data}")
    mapping_manager = CodeMappingManager()
    try:
        mapping_manager.load_mapping(args.mapping_data)
    except FileNotFoundError as e:
        raise FileNotFoundError(f"编码映射表文件不存在: {args.mapping_data}") from e

    is_valid, errors = mapping_manager.validate()
    if not is_valid:
        print(f"  [!] 编码映射表验证警告: {', '.join(errors)}")
    print(f"  - 编码映射: {mapping_manager.get_record_count()} 条对照关系")

    # 检查未映射编码
    hospital_codes = hospital_df["item_code"].dropna().unique().tolist()
    unmapped = mapping_manager.find_unmapped_codes(hospital_codes)
    if unmapped:
        print(f"  [!] 发现 {len(unmapped)} 个医院编码未在映射表中")

    # 4. 加载历史结算数据
    print(f"  - 加载历史结算数据: {args.history_data}")
    try:
        import pandas as pd
        history_df = pd.read_csv(args.history_data, dtype=str)
        history_df = history_df.fillna("")
        # 转换数值字段
        for col in ["hospital_upload_amount", "insurance_approved_amount"]:
            if col in history_df.columns:
                history_df[col] = pd.to_numeric(history_df[col], errors="coerce")
    except FileNotFoundError as e:
        raise FileNotFoundError(f"历史结算数据文件不存在: {args.history_data}") from e

    if history_df.empty:
        raise ValueError("历史结算数据为空，无法构建基准关系")
    print(f"  - 历史结算数据: {len(history_df)} 条记录")

    print("数据加载完成\n")

    return hospital_df, insurance_df, mapping_manager, history_df


def run_analysis(hospital_df, insurance_df, mapping_manager, history_df):
    """运行核心分析流程

    Args:
        hospital_df: 医院端结算数据
        insurance_df: 医保平台回传数据
        mapping_manager: 编码映射管理器
        history_df: 历史结算数据

    Returns:
        (shadow_df, diff_list, classified_df, summary)
    """
    print("=" * 60)
    print("开始分析...")
    print("=" * 60)

    # Step 1: 构建反向推理引擎
    print("\n[1/5] 构建反向推理引擎...")
    engine = ShadowLedgerEngine(history_df, mapping_manager)
    baseline_stats = engine.get_baseline_stats()
    print(f"  - 全局拨付率: {baseline_stats.get('global_ratio', 'N/A')}")
    print(f"  - DRG类型数: {len(baseline_stats.get('drg_ratios', {}))}")

    # Step 2: 生成 Shadow Ledger
    print("\n[2/5] 生成 Shadow Ledger（反向推理医院应然数据）...")
    shadow_df = engine.generate_shadow_ledger(insurance_df, hospital_df)
    print(f"  - 生成 Shadow Record: {len(shadow_df)} 条")

    # Step 3: 差异比对
    print("\n[3/5] 执行差异比对...")
    diff_engine = DiffComparisonEngine()
    diff_list = diff_engine.batch_compare(shadow_df, hospital_df)
    diff_summary = diff_engine.get_diff_summary()
    print(f"  - 比对记录数: {diff_summary.get('total_records', 0)}")
    print(f"  - 存在差异的记录: {diff_summary.get('records_with_diff', 0)}")
    print(f"  - 关键差异数: {diff_summary.get('critical_diff_count', 0)}")

    # Step 4: 异常分类
    print("\n[4/5] 异常分类...")
    classifier = AnomalyClassifier()
    classified_df = classifier.batch_classify(diff_list)
    summary = classifier.get_category_summary(classified_df)
    print(f"  - 分类完成")
    print(f"  - 异常记录总数: {summary.get('total_anomalies', 0)}")
    print(f"  - 疑似医保平台错误: {summary.get('platform_errors', 0)}")

    # Step 5: 报告输出
    print("\n[5/5] 准备报告输出...")

    return shadow_df, diff_list, classified_df, summary


def output_cli(classified_df, summary, use_color=True):
    """输出 CLI 报告

    Args:
        classified_df: 分类后的差异 DataFrame
        summary: 汇总统计字典
        use_color: 是否使用彩色输出
    """
    reporter = CLIReporter(use_color=use_color)
    reporter.print_full_report(classified_df, summary)


def output_json(classified_df, summary, output_path):
    """输出 JSON 格式报告

    Args:
        classified_df: 分类后的差异 DataFrame
        summary: 汇总统计字典
        output_path: 输出文件路径
    """
    try:
        from src.json_exporter import JSONExporter
        exporter = JSONExporter()
        json_str = exporter.export(classified_df, summary)
        exporter.save(output_path)
        print(f"\nJSON 报告已导出: {output_path}")
    except ImportError:
        print(f"\n[!] JSON 导出模块尚未实现，请使用 --output-format cli")
        print(f"    JSON 导出将在 Task 14 中完成")
        sys.exit(1)


def output_html(classified_df, summary, output_path):
    """输出 HTML 格式报告

    Args:
        classified_df: 分类后的差异 DataFrame
        summary: 汇总统计字典
        output_path: 输出文件路径
    """
    try:
        from src.html_reporter import HTMLReporter
        reporter = HTMLReporter()
        reporter.generate_report(classified_df, summary, output_path)
        print(f"\nHTML 报告已导出: {output_path}")
    except ImportError:
        print(f"\n[!] HTML 导出模块尚未实现，请使用 --output-format cli")
        print(f"    HTML 导出将在 Task 15 中完成")
        sys.exit(1)


def main():
    """主入口函数"""
    args = parse_args()

    # 验证输出路径参数
    if args.output_format in ["json", "html"] and not args.output_path:
        print(f"[错误] 输出格式 '{args.output_format}' 需要指定 --output-path")
        sys.exit(1)

    # 确保输出目录存在
    if args.output_path:
        output_dir = os.path.dirname(args.output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir)
            print(f"创建输出目录: {output_dir}")

    try:
        # 加载数据
        hospital_df, insurance_df, mapping_manager, history_df = load_data(args)

        # 运行分析
        shadow_df, diff_list, classified_df, summary = run_analysis(
            hospital_df, insurance_df, mapping_manager, history_df
        )

        # 输出结果
        print("\n" + "=" * 60)
        print("输出结果")
        print("=" * 60)

        if args.output_format == "cli":
            use_color = not args.no_color
            output_cli(classified_df, summary, use_color)
        elif args.output_format == "json":
            output_json(classified_df, summary, args.output_path)
        elif args.output_format == "html":
            output_html(classified_df, summary, args.output_path)

        print("\n分析完成!")
        return 0

    except FileNotFoundError as e:
        print(f"\n[错误] {e}")
        return 1
    except ValueError as e:
        print(f"\n[错误] {e}")
        return 1
    except Exception as e:
        print(f"\n[错误] 分析过程发生异常: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())