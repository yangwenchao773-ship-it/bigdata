import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

# 1. 加载数据
timeline = pd.read_csv('mcm3_timeline.csv')
sensitivity = pd.read_csv('mcm3_sensitivity_beta_w.csv')
comparison = pd.read_csv('mcm3_route_comparison.csv')

# 设置专业绘图风格
plt.style.use('seaborn-v0_8-muted')
plt.rcParams['font.family'] = 'sans-serif'

fig = plt.figure(figsize=(16, 12))
gs = fig.add_gridspec(2, 2, hspace=0.35, wspace=0.3)

# --- Plot 1: Cumulative NPV Cost (Timeline) ---
ax1 = fig.add_subplot(gs[0, 0])
ax1.fill_between(timeline['year'], timeline['npv_cost_base_million']/1000,
                 color='red', alpha=0.1, label='Base Efficiency Gap')
ax1.plot(timeline['year'], timeline['npv_cost_base_million']/1000,
         color='#e74c3c', linewidth=2.5, label='Base Efficiency (93%)')
ax1.plot(timeline['year'], timeline['npv_cost_advanced_million']/1000,
         color='#2ecc71', linewidth=2.5, label='Advanced Efficiency (98%)')

ax1.set_title('A. Cumulative NPV Operation Cost (50 Years)', fontsize=14, fontweight='bold')
ax1.set_ylabel('Cumulative NPV Cost (Billion $)')
ax1.set_xlabel('Year')
ax1.legend()

# --- Plot 2: Sensitivity Analysis (Beta_w vs. Cost) ---
ax2 = fig.add_subplot(gs[0, 1])
# 计算边际节省
sensitivity['marginal_saving'] = sensitivity['annual_cost_million'].diff().abs()
sns.lineplot(data=sensitivity, x='beta_w', y='annual_cost_million', color='#3498db', linewidth=3, ax=ax2)
ax2.set_title('B. Water Recovery Efficiency ($\\beta_w$) vs. Annual Cost', fontsize=14, fontweight='bold')
ax2.set_xlabel('Water Recovery Rate ($\\beta_w$)')
ax2.set_ylabel('Annual Resupply Cost (Million $)')
# 标注 93% 和 98% 的关键点
for rate in [0.93, 0.98]:
    val = sensitivity.iloc[(sensitivity['beta_w']-rate).abs().argsort()[:1]]['annual_cost_million'].values[0]
    ax2.scatter(rate, val, color='black', s=100, zorder=5)
    ax2.annotate(f'{rate*100:.1f}%', (rate, val), xytext=(rate-0.01, val+2000))

# --- Plot 3: Logistics Utilization & Demand (Radar/Bar Concept) ---
# --- 建议替换图 C 的逻辑：运力压力动态图 ---
ax3 = fig.add_subplot(gs[1, :])

# 准备数据：随时间变化的需求
years = timeline['year']
capacity = 7821.4  # 你数据中的电梯年运力

ax3.plot(years, timeline['resupply_base'], color='#e74c3c', label='Demand (Base Efficiency)', linewidth=2)
ax3.plot(years, timeline['resupply_advanced'], color='#2ecc71', label='Demand (Advanced Efficiency)', linewidth=2)
ax3.axhline(y=capacity, color='gray', linestyle='--', label='Max Elevator Capacity')

# 填充超出运力的部分（危险区）
ax3.fill_between(years, capacity, timeline['resupply_base'],
                 where=(timeline['resupply_base'] > capacity),
                 color='#e74c3c', alpha=0.3, label='Supply Deficit (Risk Zone)')

ax3.set_title('C. Logistics Feasibility: Demand Exceeding Transport Capacity', fontsize=14, fontweight='bold')
ax3.set_ylabel('Annual Cargo Mass (Tons)')
ax3.legend(loc='upper right')

plt.tight_layout()
plt.show()