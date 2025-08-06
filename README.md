# AI 峰值数据处理工具

这是一个用于处理 AI 峰值数据的 Python 工具，可以检测数据中的峰值，对前五个峰值进行缩小处理，并基于第五个峰值生成一个新的第六个峰值。

## 功能特点

1. **峰值检测**：自动检测数据中的峰值段
2. **峰值缩小**：对检测到的前五个峰值按指定比例缩小
3. **新峰值生成**：基于第五个峰值生成一个新的第六个峰值
4. **数据可视化**：生成处理前后数据的对比图
5. **数据导出**：将处理后的数据导出为 CSV 文件

## 依赖库

- Python 3.x
- numpy
- pandas
- matplotlib
- scipy
- openpyxl
- defusedxml

## 安装依赖

```bash
pip install numpy pandas matplotlib scipy openpyxl defusedxml
```

## 使用方法

1. 准备包含两列数据（Time 和 AI）的 Excel 文件，例如 [1.xlsx](file:///d:/Deep%20Learning/%E6%95%B0%E6%8D%AE%E5%A4%84%E7%90%86/1.xlsx)
2. 运行处理脚本：
   ```bash
   python process_ai_peaks.py
   ```
3. 默认会处理 [1.xlsx](file:///d:/Deep%20Learning/%E6%95%B0%E6%8D%AE%E5%A4%84%E7%90%86/1.xlsx) 文件，也可指定其他文件：
   ```bash
   python process_ai_peaks.py your_data.xlsx
   ```

## 参数配置

在 [process_ai_peaks.py](file:///d:/Deep%20Learning/%E6%95%B0%E6%8D%AE%E5%A4%84%E7%90%86/process_ai_peaks.py) 文件顶部的 `CONFIG` 字典中可以调整各种参数：

- `THRESHOLD_STD`：峰检测阈值标准差倍数
- `PEAK_SCALE`：前5个峰的缩小比例
- `NEW_PEAK`：第六个峰的生成参数
  - `height_scale`：第六个峰的高度缩放比例
  - `additional_time_units`：第六个峰比第五个峰增加的时间单位数
  - `length_scale`：第六个峰的时间长度缩放因子

## 输出文件

- `[原始文件名]_processed.csv`：处理后的数据文件
- `ai_peaks_combo.png`：数据处理对比图

## 示例

处理前数据示例：
![处理前](ai_peaks_combo.png)

## 许可证

本项目无特定许可证，仅供学习和研究使用。