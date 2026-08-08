"""Benchmark 自动评测系统。

Phase 10-22 v2:
    - dataset.py:  数据集加载与管理
    - runner.py:   自动化运行引擎 (5维度)
    - metrics.py:  指标计算与报告生成
"""
from app.benchmark.dataset import BenchmarkDataset
from app.benchmark.runner import BenchmarkRunner
from app.benchmark.metrics import BenchmarkMetrics

__all__ = ["BenchmarkDataset", "BenchmarkRunner", "BenchmarkMetrics"]
