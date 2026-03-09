import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

# 加载数据
obj_df = pd.read_csv('mcm4_three_objectives.csv')
pollutants = pd.read_csv('mcm4_pollutant_breakdown.csv')
# 排除 Total 行用于绘图
pollutants_plot = pollutants[pollutants['pollutant'] != 'Total']

plt.style.use('seaborn-v0_8-whitegrid')
fig = plt.figure(figsize=(16, 12))
gs = fig.add_gridspec(2, 2, hspace=0.3, wspace=0.3)

# --- Plot A: 3D Trade-off Visualization (Bubble Chart) ---
ax1 = fig.add_subplot(gs[0, 0])
# 用气泡大小表示环境影响，颜色表示Alpha
scatter = ax1.scatter(obj_df['C_billion'], obj_df['T_years'],
                     s=obj_df['E_Mtons_CO2eq']*0.5, # 气泡大小对应排放量
                     c=obj_df['alpha'], cmap='viridis', alpha=0.6, edgecolors='w')
plt.colorbar(scatter, ax=ax1, label='Alpha (Elevator Ratio)')
ax1.set_title('A. Cost-Time-Environment Synergy', fontsize=14, fontweight='bold')
ax1.set_xlabel('Total Cost (Billion $)')
ax1.set_ylabel('Mission Duration (Years)')
ax1.annotate('Min Environment Impact', xy=(obj_df.iloc[0]['C_billion'], obj_df.iloc[0]['T_years']),
             xytext=(50, 20), textcoords='offset points', arrowprops=dict(arrowstyle='->'))

# --- Plot B: Pollutant "Fingerprint" Breakdown ---
ax2 = fig.add_subplot(gs[0, 1])
# 转换数据以便绘制并列柱状图
p_melted = pollutants_plot.melt(id_vars='pollutant',
                                value_vars=['earth_rocket_CO2eq_tons', 'anchor_rocket_CO2eq_tons'],
                                var_name='Route', value_name='CO2eq_Tons')

sns.barplot(data=p_melted, x='pollutant', y='CO2eq_Tons', hue='Route', ax=ax2, palette='magma')
ax2.set_yscale('log') # 使用对数坐标以便观察不同量级的污染物
ax2.set_title('B. GWP Impact by Pollutant Type (Log Scale)', fontsize=14, fontweight='bold')
ax2.set_ylabel('Global Warming Potential (Tons CO2eq)')

# --- Plot C: Environmental Trend vs Alpha ---
ax3 = fig.add_subplot(gs[1, :])
ax3.fill_between(obj_df['alpha'], obj_df['E_Mtons_CO2eq'], color='green', alpha=0.2)
ax3.plot(obj_df['alpha'], obj_df['E_Mtons_CO2eq'], color='green', marker='o', linewidth=2.5, label='Total Environmental Impact')

# 标注重要阈值
worst_alpha = 0.6 # 你的数据中排放最高的点
ax3.axvline(x=worst_alpha, color='red', linestyle='--', alpha=0.5)
ax3.text(worst_alpha+0.02, obj_df['E_Mtons_CO2eq'].max()*0.9, 'Peak Emission Zone', color='red', fontweight='bold')

ax3.set_title('C. Environmental Footprint Evolution via Elevator Integration', fontsize=14, fontweight='bold')
ax3.set_xlabel('Alpha (Elevator Logistics Proportion)')
ax3.set_ylabel('Total Emissions (Mtons CO2eq)')
ax3.legend()

plt.tight_layout()
plt.show()