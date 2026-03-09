import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

# 设置绘图风格
sns.set_theme(style="whitegrid", palette="muted")
plt.rcParams['figure.figsize'] = (10, 6)
plt.rcParams['axes.unicode_minus'] = False

# 加载数据
df = pd.read_csv('mcm2_monte_carlo_results.csv')
pareto_df = pd.read_csv('mcm2_pareto_frontier.csv').sort_values('mean_time_years')

# ---------------------------------------------------------
# 图1：风险-效率帕累托前沿 (解决 Label 报错)
# ---------------------------------------------------------
plt.figure(figsize=(10, 6))
# 修正点：去掉了 sns.scatterplot 中的 label 参数
sns.scatterplot(data=df, x='mean_time_years', y='risk_index',
                hue='alpha', size='cv_cost', sizes=(100, 400),
                palette='coolwarm', alpha=0.7)

# 单独绘制帕累托线
plt.plot(pareto_df['mean_time_years'], pareto_df['risk_index'],
         'k--', alpha=0.5, linewidth=1, label='Pareto Frontier')

# 标注关键 α 值
for i, row in pareto_df.iterrows():
    if row['alpha'] in [0.0, 0.5, 1.0]:
        plt.annotate(f"$\\alpha$={row['alpha']:.1f}",
                     (row['mean_time_years'], row['risk_index']),
                     textcoords="offset points", xytext=(10,10), ha='center',
                     fontsize=10, fontweight='bold')

plt.title('Risk-Efficiency Optimization Frontier (Monte Carlo Analysis)', fontsize=14)
plt.xlabel('Mean Completion Time (Years)')
plt.ylabel('Stochastic Risk Index')
plt.legend(title='Logistics Ratio ($\\alpha$)', bbox_to_anchor=(1.05, 1), loc='upper left')
plt.tight_layout()
plt.savefig('decision_pareto_frontier.png')

# ---------------------------------------------------------
# 图2：系统鲁棒性剖面 (展示 95% 置信区间)
# ---------------------------------------------------------
plt.figure(figsize=(10, 6))
plt.fill_between(df['alpha'], df['mean_time_years'], df['t_95_years'],
                 color='red', alpha=0.15, label='95% Value-at-Risk Bound')

plt.plot(df['alpha'], df['mean_time_years'], 'o-', color='#2c3e50', linewidth=2, label='Mean Time')
plt.title('System Robustness Profile: Timeline Sensitivity to Failures', fontsize=14)
plt.xlabel('Space Elevator Allocation Ratio ($\\alpha$)')
plt.ylabel('Timeline (Years)')
plt.legend()
plt.tight_layout()
plt.savefig('system_robustness_profile.png')

# ---------------------------------------------------------
# 图3：多目标博弈热力图
# ---------------------------------------------------------
plt.figure(figsize=(8, 6))
corr_cols = ['alpha', 'mean_time_years', 'mean_npv_billion', 'risk_index', 'cv_cost']
sns.heatmap(df[corr_cols].corr(), annot=True, cmap='RdYlGn_r', center=0, fmt='.2f')
plt.title('Objective Correlation Matrix (Stochastic Environment)', fontsize=14)
plt.tight_layout()
plt.savefig('objective_correlation_matrix.png')