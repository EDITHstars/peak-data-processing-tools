from __future__ import annotations

import sys
import os
# 添加这行来检查defusedxml是否能正确导入
try:
    import defusedxml.ElementTree
    # 只在详细模式下打印导入信息
    if len(sys.argv) <= 1 or "--verbose" in sys.argv:
        print("defusedxml.ElementTree 导入成功")
except ImportError as e:
    if len(sys.argv) <= 1 or "--verbose" in sys.argv:
        print(f"defusedxml.ElementTree 导入失败: {e}")
    # 尝试其他可能的导入方式
    try:
        from defusedxml import ElementTree
        if len(sys.argv) <= 1 or "--verbose" in sys.argv:
            print("备选导入方式成功")
    except ImportError as e2:
        if len(sys.argv) <= 1 or "--verbose" in sys.argv:
            print(f"备选导入方式也失败: {e2}")

from pathlib import Path
import matplotlib
# 使用非交互后端，避免缺失的 Tcl/Tk 导致的崩溃
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator
from scipy import stats  # 用于计算众数
from scipy.signal import savgol_filter  # 添加Savitzky-Golay滤波器支持

plt.rcParams['font.sans-serif'] = ['SimHei']      # 或其它已安装字体
plt.rcParams['axes.unicode_minus'] = False

# ========================== 参数配置区域 ========================== #
# 在此区域可以方便地修改所有程序参数，无需深入代码内部
# 修改参数后直接运行程序即可生效

CONFIG = {
    # -------------------- 峰检测相关参数 -------------------- #
    "THRESHOLD_STD": 3,              # 峰检测阈值标准差倍数（数值越大，检测到的峰越少）
    "BASELINE_ROWS": 5,              # 用于计算基线的前N行数据（仅在BASELINE_METHOD="head_mean"时使用）
    "BASELINE_METHOD": "mode",       # 基线计算方法："head_mean"=前N行均值，"mode"=全列众数
    "VERBOSE_OUTPUT": True,          # 是否输出详细信息（False则只输出关键信息）
    
    # -------------------- 峰缩小处理参数 -------------------- #
    "PEAK_SCALE": 0.74,              # 前5个峰的缩小比例（0.60表示缩小到原来的60%）
    
    # -------------------- 第6个峰生成参数 -------------------- #
    "NEW_PEAK": {
        "height_scale": 0.85,        # 第6个峰的高度缩放比例（0.85表示为第5个峰高度的85%）
        "additional_time_units": -40,   # 第6个峰比第5个峰增加的时间单位数（正数=拉伸，负数=压缩，0=保持不变）
        "interval_time": 150,         # 第6个峰与前一个峰的时间间隔（固定150个时间单位）
        "baseline_tail_length": 50,   # 第6个峰后的基线尾部长度（50个时间单位）
        "length_scale": 1.000,        # 第6个峰的时间长度缩放因子（1.005表示增加0.5%）
    },
    
    # -------------------- 随机扰动参数 -------------------- #
    "RANDOM": {
        "seed": None,                # 随机数种子（None=真随机，设置整数可保证结果可复现）
        "shrink_sigma": 0.0,         # 缩小后前5个峰的随机扰动强度（0.0=无扰动）
        "new_peak_sigma": 0.0,       # 第6个峰的随机扰动强度（0.0=无扰动）
        "post_smooth_sigma": 0.0,    # 平滑处理后的随机扰动强度（0.0=无扰动）
    },
    
    # -------------------- 平滑处理参数 -------------------- #
    "SMOOTH": {
        "savgol_window": 11,          # Savitzky-Golay滤波器窗口大小（必须为奇数，越大越平滑）
        "savgol_poly": 2,            # Savitzky-Golay滤波器多项式阶数（通常为2或3）
        "blend_weight": 0.5,         # 平滑数据与原始数据的混合权重（0.5=各占50%）
    },
    
    # -------------------- 图像输出参数 -------------------- #
    "PLOT": {
        "figure_size": (12, 6),       # 图像尺寸（宽度，高度）英寸
        "dpi": 300,                  # 图像分辨率（每英寸点数）
        "line_width": 1,             # 线条宽度
        "alpha_original": 0.6,       # 原始数据线条透明度
    },
    
    # -------------------- 文件输出参数 -------------------- #
    "OUTPUT": {
        "csv_encoding": 'utf-8-sig',  # CSV文件编码格式
        "image_name": "ai_peaks_combo.png",  # 输出图像文件名
        "csv_suffix": "_processed",   # 处理后CSV文件名后缀
    },
}

# ========================== 参数配置区域结束 ========================== #

# 将常用参数解构为模块级常量，保持代码兼容性
THRESHOLD_STD = CONFIG["THRESHOLD_STD"]
PEAK_SCALE = CONFIG["PEAK_SCALE"]
BASELINE_ROWS = CONFIG["BASELINE_ROWS"]

# 全局随机数生成器
_rng = np.random.default_rng(CONFIG["RANDOM"]["seed"])

def compute_baseline(ai_data: np.ndarray, method: str = "head_mean") -> float:
    """根据指定方法计算基线值。

    - head_mean: 取前 BASELINE_ROWS 行均值
    - mode:      取整列众数（出现次数最多的值）
    """
    if method == "mode":
        try:
            # 尝试使用新版本的 scipy.stats.mode
            mode_val = stats.mode(ai_data, keepdims=False).mode
        except TypeError:
            # 兼容旧版本的 scipy.stats.mode
            mode_val = stats.mode(ai_data)[0]
        return float(mode_val)
    else:
        return float(np.mean(ai_data[:BASELINE_ROWS]))


def read_data(excel_path: Path) -> pd.DataFrame:
    """读取 Excel，返回包含 `Time` 与 `AI` 两列的 DataFrame。"""
    df = pd.read_excel(excel_path, engine="openpyxl")
    # 规范列名
    df = df.rename(columns=lambda c: c.strip())
    if "Time" not in df.columns or "AI" not in df.columns:
        raise ValueError("Excel 文件必须包含 'Time' 和 'AI' 列")
    return df[["Time", "AI"]].copy()


def detect_peak_segments(ai_data: np.ndarray) -> list[tuple[int, int]]:
    """根据前 BASELINE_ROWS 行基线阈值检测峰段。

    返回 [(start_idx, end_idx), ...]，闭区间索引。
    """
    baseline_value = compute_baseline(ai_data, CONFIG.get("BASELINE_METHOD", "head_mean"))
    threshold = baseline_value

    segments: list[tuple[int, int]] = []
    in_peak = False
    start_idx = 0

    for idx, value in enumerate(ai_data):
        if idx < BASELINE_ROWS:
            # 基线段跳过
            continue
        if not in_peak and value > threshold:
            # 峰开始
            in_peak = True
            start_idx = idx
        elif in_peak and value <= threshold:
            # 峰结束（回归基线）
            in_peak = False
            end_idx = idx  # 包含当前回落点
            segments.append((start_idx, end_idx))
    # 如果文件结尾仍在峰段
    if in_peak:
        segments.append((start_idx, len(ai_data) - 1))
    return segments


def shrink_peaks(ai_data: np.ndarray, segments: list[tuple[int, int]]) -> np.ndarray:
    """复制AI数据为新数组，并对峰段数据整体缩小 PEAK_SCALE。
    
    确保缩小后的峰不低于基线值，如果低于则平滑过渡到基线值。
    基线值为前 BASELINE_ROWS 行的平均值。
    """
    processed = ai_data.copy()
    baseline = compute_baseline(ai_data, CONFIG.get("BASELINE_METHOD", "head_mean"))
    
    for start, end in segments:
        # 1. 先缩小峰
        peak_data = processed[start:end + 1] * PEAK_SCALE
        # 2. 轻微随机扰动，保证真实性但不破坏整体形状
        sigma = CONFIG["RANDOM"]["shrink_sigma"]
        
        # 2. 检查并处理低于基线的情况
        mask_below_baseline = peak_data < baseline
        if np.any(mask_below_baseline):
            # 找到第一个和最后一个低于基线的点
            below_indices = np.where(mask_below_baseline)[0]
            first_below = below_indices[0] if len(below_indices) > 0 else -1
            last_below = below_indices[-1] if len(below_indices) > 0 else -1
            
            # 找到峰开始和结束处高于基线的点
            start_peak = 0
            while start_peak < len(peak_data) and peak_data[start_peak] <= baseline:
                start_peak += 1
                
            end_peak = len(peak_data) - 1
            while end_peak >= 0 and peak_data[end_peak] <= baseline:
                end_peak -= 1
                
            # 确保峰开始和结束点高于基线
            if start_peak < len(peak_data) and end_peak >= 0:
                # 创建平滑过渡的权重
                x = np.linspace(0, 1, end_peak - start_peak + 1)
                # 使用sigmoid函数创建平滑过渡
                weights = 1 / (1 + np.exp(-12 * (x - 0.5)))
                
                # 对峰进行平滑处理
                peak_segment = peak_data[start_peak:end_peak + 1]
                blended = peak_segment * (1 - weights) + baseline * weights
                peak_data[start_peak:end_peak + 1] = np.maximum(peak_segment, blended)
        
        # 确保没有低于基线的值
        peak_data = np.maximum(peak_data, baseline)
        processed[start:end + 1] = peak_data
        
    return processed


def insert_scaled_peak(ai_data: np.ndarray, time: np.ndarray, 
segments: list[tuple[int, int]], *, additional_time_units: int | None = None, 
height_scale: float | None = None, length_scale: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    """基于第 5 个峰复制并调整宽度生成新的峰后插入。

    参数:
        ai_data: 原始 AI 值数组
        time:    原始 Time 数组
        segments: detect_peak_segments 返回的峰段列表
        additional_time_units: 第6个峰比第5个峰增加的时间单位数，None时使用配置默认值
        height_scale: 峰高缩放比例，None时使用配置默认值
        length_scale: 峰长度缩放因子，None时使用配置默认值
    返回:
        (new_ai, new_time) 插入新峰后的数据
    """
    if len(segments) < 5:
        print("峰段数量不足 5 个，无法生成第 6 个峰。")
        return ai_data, time

    # 第5个峰索引范围
    start5, end5 = segments[4]
    peak_ai = ai_data[start5:end5 + 1]
    peak_time = time[start5:end5 + 1]

    # 线性插值调整峰宽度
    n_old = len(peak_ai)
    # 如果未显式指定参数，则使用全局配置中的值
    if additional_time_units is None:
        additional_time_units = CONFIG["NEW_PEAK"]["additional_time_units"]
    if height_scale is None:
        height_scale = CONFIG["NEW_PEAK"]["height_scale"]
    if length_scale is None:
        length_scale = CONFIG["NEW_PEAK"]["length_scale"]
    
    # 分析宽度参数对第6个峰的影响
    impact = analyze_width_parameter_impact(n_old, additional_time_units, length_scale)
    # 只在详细模式下打印影响报告
    if CONFIG["VERBOSE_OUTPUT"]:
        print_width_impact_report(impact)
    
    # 根据 additional_time_units 和 length_scale 控制 n_new 的值
    n_new = impact['new_length']
    x_old = np.arange(n_old)
    x_new = np.linspace(0, n_old - 1, n_new)
    pchip = PchipInterpolator(x_old, peak_ai)
    peak_ai_interp = pchip(x_new)
    baseline_value = compute_baseline(ai_data, CONFIG.get("BASELINE_METHOD", "head_mean"))
    # 保证峰值不低于基线
    peak_ai_scaled = np.maximum(peak_ai_interp * height_scale, baseline_value)
    # 轻微随机扰动增强真实感
    sigma_new = CONFIG["RANDOM"]["new_peak_sigma"]

    # 对下降段进行平滑处理以保持原有特征
    if len(peak_ai_scaled) > 5:  # 确保有足够的数据点进行平滑
        from scipy.signal import savgol_filter
        # 找到峰值点
        peak_idx = np.argmax(peak_ai_scaled)
        # 只对下降段进行平滑（峰值点之后的部分）
        if peak_idx < len(peak_ai_scaled) - 3:  # 确保下降段有足够的数据点
            # 使用更智能的窗口大小选择策略，基于数据长度和变化率
            window_size = min(CONFIG["SMOOTH"]["savgol_window"], len(peak_ai_scaled) - peak_idx - 1)
            if window_size % 2 == 0:  # 确保窗口大小为奇数
                window_size -= 1
            if window_size > 2:  # 至少需要3个点进行平滑
                try:
                    original_tail = peak_ai_scaled[peak_idx:].copy()  # 保存原始尾部数据
                    
                    # 计算数据的变化率，用于动态调整平滑参数
                    diff = np.abs(np.diff(original_tail))
                    mean_diff = np.mean(diff)
                    std_diff = np.std(diff)
                    
                    # 根据变化率动态调整多项式阶数
                    # 变化越剧烈，使用越低阶的多项式以避免过度平滑
                    if mean_diff > 2 * std_diff:
                        polyorder = min(2, CONFIG["SMOOTH"]["savgol_poly"])
                    else:
                        polyorder = CONFIG["SMOOTH"]["savgol_poly"]
                    
                    smoothed_tail = savgol_filter(
                        original_tail, 
                        window_length=window_size, 
                        polyorder=polyorder,
                        mode='nearest'  # 边界处理方式
                    )
                    
                    # 使用自适应权重，变化越剧烈的区域保留更多原始特征
                    # 在峰顶附近保留更多原始特征，在尾部可以适当增加平滑
                    adaptive_weights = np.linspace(CONFIG["SMOOTH"]["blend_weight"], 
                                                 CONFIG["SMOOTH"]["blend_weight"] + 0.2, 
                                                 len(original_tail))
                    # 确保权重不超过1
                    adaptive_weights = np.minimum(adaptive_weights, 1.0)
                    
                    # 加权混合平滑数据和原始数据以更好地保持特征
                    peak_ai_scaled[peak_idx:] = (adaptive_weights * smoothed_tail + 
                                               (1 - adaptive_weights) * original_tail)

                except Exception as e:
                    print(f"平滑处理时出错: {e}", file=sys.stderr)

    # 计算平均采样间隔 dt
    dt = float(np.mean(np.diff(time))) if len(time) > 1 else 1.0

    # 第6个峰与前一个峰的时间间隔
    fixed_interval = CONFIG["NEW_PEAK"]["interval_time"]

    last_end_idx = segments[-1][1]
    new_peak_start_time = time[last_end_idx] + fixed_interval
    peak_time_scaled = new_peak_start_time + np.arange(n_new) * dt

    # 在峰自然过渡到基线后保持基线值
    tail_length = CONFIG["NEW_PEAK"]["baseline_tail_length"]
    baseline_tail_ai = np.full(tail_length, baseline_value)
    baseline_tail_time = peak_time_scaled[-1] + dt * np.arange(1, tail_length + 1)

    new_ai = np.concatenate([ai_data, peak_ai_scaled, baseline_tail_ai])
    new_time = np.concatenate([time, peak_time_scaled, baseline_tail_time])

    # 只在详细模式下打印成功插入峰的信息
    if CONFIG["VERBOSE_OUTPUT"]:
        print(f"✅ 已成功插入第6个峰: 高度缩放 {height_scale:.2f}, 与前峰间隔 {fixed_interval:.2f}")
    return new_ai, new_time


def plot_compare(time: np.ndarray, original: np.ndarray, processed: np.ndarray, out_path: Path) -> None:
    """绘制对比图并保存。"""
    plt.figure(figsize=CONFIG["PLOT"]["figure_size"])
    plt.plot(time, original, label="原始数据", linewidth=CONFIG["PLOT"]["line_width"])
    plt.plot(time, processed, label="处理后 (峰缩小10%)", linewidth=CONFIG["PLOT"]["line_width"])
    plt.xlabel("Time")
    plt.ylabel("AI")
    plt.title("AI 数据峰值缩小对比")
    plt.legend()
    plt.tight_layout()
    plt.savefig(out_path, dpi=CONFIG["PLOT"]["dpi"])
    print(f"图片已保存: {out_path}")
    plt.show()


def analyze_width_parameter_impact(original_length: int, additional_time_units: int, length_scale: float) -> dict:
    """分析宽度参数对第6个峰的影响。
    
    参数:
        original_length: 第5个峰的原始长度（样本数）
        additional_time_units: 增加的时间单位数（正数=拉伸，负数=压缩，0=不变）
        length_scale: 长度缩放因子
    
    返回:
        包含影响分析结果的字典
    """
    # 计算新长度：基于缩放因子和额外时间单位
    scaled_length = int(original_length * length_scale)
    new_length = max(1, scaled_length + additional_time_units)
    
    width_change = new_length - original_length
    width_change_percent = (width_change / original_length) * 100 if original_length > 0 else 0
    
    impact_analysis = {
        'original_length': original_length,
        'additional_time_units': additional_time_units,
        'length_scale': length_scale,
        'scaled_length': scaled_length,
        'new_length': new_length,
        'width_change': width_change,
        'width_change_percent': width_change_percent,
        'is_expanded': width_change > 0,
        'is_compressed': width_change < 0,
        'is_unchanged': width_change == 0
    }
    
    return impact_analysis


def print_width_impact_report(impact: dict) -> None:
    """打印宽度参数影响报告。"""
    print("\n" + "="*50)
    print("第6个峰宽度参数影响分析")
    print("="*50)
    print(f"第5个峰原始长度: {impact['original_length']} 个样本")
    print(f"长度缩放因子: {impact['length_scale']:.3f}")
    print(f"缩放后长度: {impact['scaled_length']} 个样本")
    print(f"额外时间单位调整: {impact['additional_time_units']:+d} 个样本")
    print(f"第6个峰调整后长度: {impact['new_length']} 个样本")
    print(f"实际宽度变化: {impact['width_change']:+d} 个样本 ({impact['width_change_percent']:+.1f}%)")
    
    if impact['is_expanded']:
        print("✅ 第6个峰宽度被拉伸")
    elif impact['is_compressed']:
        print("⚠️  第6个峰宽度被压缩")
    else:
        print("ℹ️  第6个峰宽度保持不变")
    print("="*50 + "\n")


def plot_peaks_comparison(time: np.ndarray, original_padded: np.ndarray, 
                         shrink_padded: np.ndarray, final: np.ndarray, 
                         out_path: Path) -> None:
    """绘制峰值处理对比图并保存。"""
    plt.figure(figsize=CONFIG["PLOT"]["figure_size"])
    plt.plot(time, original_padded, label="原始数据", 
             linewidth=CONFIG["PLOT"]["line_width"], alpha=CONFIG["PLOT"]["alpha_original"])
    plt.plot(time, shrink_padded, label="缩小前五峰", linewidth=CONFIG["PLOT"]["line_width"])
    plt.plot(time, final, label="缩小后五峰+新峰", linewidth=CONFIG["PLOT"]["line_width"])
    plt.xlabel("Time")
    plt.ylabel("AI")
    plt.title("AI 峰值处理对比图")
    plt.legend()
    plt.tight_layout()
    plt.savefig(out_path, dpi=CONFIG["PLOT"]["dpi"])
    print(f"图片已保存: {out_path}")


def export_processed_data(time: np.ndarray, processed: np.ndarray, out_path: Path):
    """导出处理后的数据到 CSV 文件，只包含 'Time' 和 'ai'。"""
    df = pd.DataFrame({
        "Time": time,
        "ai": processed,
    })
    try:
        df.to_csv(out_path, index=False, encoding=CONFIG["OUTPUT"]["csv_encoding"], float_format='%.18e')
        print(f"✅ 处理后数据已导出到: {out_path}")
    except PermissionError:
        print(f"❌ 导出失败: 无法写入文件 {out_path}")
        print("可能的原因:")
        print("   1. 文件正在被其他程序（如Excel）打开，请关闭后重试")
        print("   2. 没有文件写入权限")
        print("   3. 文件路径被占用或受保护")
    except Exception as e:
        print(f"❌ 导出失败: {e}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="AI 峰处理脚本")
    parser.add_argument("excel", nargs="?", default="1.xlsx", help="Excel 文件路径")
    parser.add_argument("--additional-time-units", dest="additional_time_units", type=int, default=None,
                        help="第 6 峰比第 5 峰增加的时间单位数 (正数=拉伸，负数=压缩，0=不变)")
    parser.add_argument("--length-scale", dest="length_scale", type=float, default=None,
                        help="第 6 峰长度缩放因子 (例如 1.005 表示增加 0.5%)")
    parser.add_argument("--quiet", "-q", dest="quiet", action="store_true",
                        help="静默模式，只输出关键信息")
    args = parser.parse_args()

    # 更新详细输出设置
    CONFIG["VERBOSE_OUTPUT"] = not args.quiet

    excel_path = Path(args.excel)
    if not excel_path.exists():
        raise FileNotFoundError(f"找不到 Excel 文件: {excel_path}")

    # 读取数据
    df = read_data(excel_path)

    # 检测峰段
    segments = detect_peak_segments(df["AI"].values)
    if segments and CONFIG["VERBOSE_OUTPUT"]:
        print("检测到峰段:")
        for s, e in segments:
            print(f"  {s} -> {e}")
    elif CONFIG["VERBOSE_OUTPUT"]:
        print("未检测到峰段，数据可能都在基线内。")

    # Step1: 对前五个峰进行整体缩小处理
    ai_shrink = shrink_peaks(df["AI"].values, segments)

    # Step2: 基于缩小前的原始数据的第5峰插入新峰（第6峰）
    new_ai, new_time = insert_scaled_peak(
        df["AI"].values,
        df["Time"].values,
        segments,
        additional_time_units=args.additional_time_units,
        length_scale=args.length_scale
    )
    # 用缩小后的前五个峰替换生成序列的前段，使 ai 列由"缩小后的5个峰 + 新峰"组成
    new_ai[:len(ai_shrink)] = ai_shrink

    # 原始与缩小后数据对齐补齐
    pad_len = len(new_ai) - len(df)
    ai_original_padded = np.concatenate([df["AI"].values, [np.nan] * pad_len])
    ai_shrink_padded = np.concatenate([ai_shrink, [np.nan] * pad_len])

    # 绘图对比：原始、缩小前五峰、缩小+新峰
    out_img = excel_path.with_name(CONFIG["OUTPUT"]["image_name"])
    plot_peaks_comparison(new_time, ai_original_padded, ai_shrink_padded, new_ai, out_img)

    # 导出 CSV - 只导出时间和处理后的AI数据
    out_csv_path = excel_path.with_name(f"{excel_path.stem}{CONFIG['OUTPUT']['csv_suffix']}.csv")
    export_processed_data(new_time, new_ai, out_csv_path)


if __name__ == "__main__":
    main()
