"""
DAO 治理模拟系统 - 主程序

用法示例：
    export LLM_BASE_URL=https://api-inference.modelscope.cn/v1
    export LLM_API_KEY=sk-xxx
    export LLM_MODEL=Qwen/Qwen3.8-27B

    # 基础运行（不接 OnChainGov 校准）
    python3 dao/dao_main.py --proposal-idea "调整社区投票门槛"

    # 接入 OnChainGov 实证指标校准
    python3 dao/dao_main.py --proposal-idea "引入委托投票机制" \
        --calibration-path ../onchaingov/data/indicators/snapshot_space_a_participation.parquet
"""
import sys
import os
from datetime import datetime
import argparse
import json
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dao.dao_config import LLM_CONFIG, DAO_AGENT_PROMPTS
from dao.dao_engine import DAOEngine
from dao.dao_calibration import load_calibration


def generate_project_code():
    """生成提案代号"""
    return f"DAO_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def main():
    parser = argparse.ArgumentParser(description='DAO 治理模拟系统')
    parser.add_argument('--proposal-idea', type=str, default=None,
                        help='治理提案构想（可选，不提供则由 AI 自动生成）')
    parser.add_argument('--project-code', type=str, default=None,
                        help='提案代号（可选，默认自动生成）')
    parser.add_argument('--calibration-path', type=str, default=None,
                        help='OnChainGov 指标 parquet 路径（可选，用于校准模拟参数）')
    parser.add_argument('--no-calibration', action='store_true',
                        help='强制跳过 OnChainGov 校准（使用默认参数）')
    parser.add_argument('--check-calibration', action='store_true',
                        help='读取校准文件并输出 JSON，不启动模拟（需要 --calibration-path）')
    parser.add_argument('--max-cycles', type=int, default=None,
                        help='执行-监控循环最大轮数（默认 5，前 2 轮 review-only）')
    args = parser.parse_args()

    if args.check_calibration and (not args.calibration_path or args.no_calibration):
        parser.error('--check-calibration 需要 --calibration-path 且不能与 --no-calibration 一起使用')

    try:
        calibration = None if args.no_calibration else load_calibration(
            args.calibration_path, strict=True
        )
    except ValueError as exc:
        parser.error(str(exc))

    if args.check_calibration:
        result = {
            key: None if isinstance(value, float) and not math.isfinite(value) else value
            for key, value in calibration.items()
        }
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str, allow_nan=False))
        return

    project_code = args.project_code if args.project_code else generate_project_code()

    print("\n" + "=" * 70)
    print(" " * 18 + "DAO 治理模拟系统")
    print("=" * 70)
    print(f"\n提案代号：{project_code}")
    if args.proposal_idea:
        print(f"提案构想：{args.proposal_idea[:100]}...")
    else:
        print("提案构想：由 AI 自动生成")
    print("\n" + "=" * 70 + "\n")

    engine = DAOEngine(
        project_code=project_code,
        llm_config=LLM_CONFIG,
        agent_prompts=DAO_AGENT_PROMPTS,
        calibration=calibration,
        proposal_idea=args.proposal_idea,
        max_cycles=args.max_cycles if args.max_cycles else 5
    )

    engine.run()

    print("\n" + "=" * 70)
    print(" " * 22 + "模拟完成！")
    print("=" * 70)
    print(f"\n所有交付物已保存到：")
    print(f"  {engine.deliverables_path}")
    print("  - 治理提案书.md")
    print("  - 会议记录_社区讨论.md")
    print("  - 治理参数.md")
    print("  - 治理设计书.md")
    print("  - 执行行动_第X轮.md")
    print("  - 监控报告_第X轮.md")
    print("  - 治理复盘报告.md")
    print("  - 最终验收意见.md")
    print("  - dao_data.json（完整治理数据）")
    print("\n" + "=" * 70 + "\n")


if __name__ == "__main__":
    main()
