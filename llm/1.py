import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

# 1. Load Data
try:
    all_res = pd.read_csv('mcm1_all_results.csv')
    pareto = pd.read_csv('mcm1_pareto_frontier.csv')
    # Sort for cleaner line plots
    all_res = all_res.sort_values('alpha')
    pareto = pareto.sort_values('time_years')
except FileNotFoundError:
    print("Error: CSV files not found. Please ensure they are in the working directory.")

# Use a standard professional style
plt.style.use('ggplot')
# Global font setting to avoid encoding issues
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['axes.unicode_minus'] = False

# Create Figure
fig = plt.figure(figsize=(16, 11))
gs = fig.add_gridspec(2, 2, hspace=0.3, wspace=0.25)

# --- Plot 1: Pareto Frontier (Trade-off Analysis) ---
ax1 = fig.add_subplot(gs[0, 0])
scatter = sns.scatterplot(
    data=all_res, x='time_years', y='npv_cost_billion',
    hue='alpha', palette='magma', size='alpha', sizes=(60, 250), ax=ax1, edgecolor='black'
)
ax1.plot(pareto['time_years'], pareto['npv_cost_billion'], color='#e74c3c',
         linestyle='--', linewidth=2, alpha=0.7, label='Pareto Frontier')

ax1.set_title('A. Pareto Frontier: Efficiency Trade-off', fontsize=15, fontweight='bold', pad=15)
ax1.set_xlabel('Total Transport Duration (Years)', fontsize=12)
ax1.set_ylabel('NPV Total Cost (Billion $)', fontsize=12)
ax1.legend(title='Alpha (Elevator Ratio)', loc='upper right', frameon=True)

# --- Plot 2: Sensitivity Evolution (Dual-Axis) ---
ax2 = fig.add_subplot(gs[0, 1])
ax2_twin = ax2.twinx()

lns1 = ax2.plot(all_res['alpha'], all_res['time_years'], color='#3498db',
                marker='o', markersize=8, linewidth=3, label='Duration')
lns2 = ax2_twin.plot(all_res['alpha'], all_res['npv_cost_billion'], color='#f1c40f',
                     marker='s', markersize=8, linewidth=3, label='NPV Cost')

ax2.set_title('B. System Sensitivity to Alpha (α)', fontsize=15, fontweight='bold', pad=15)
ax2.set_xlabel('Proportion of Elevator Logistics (Alpha)', fontsize=12)
ax2.set_ylabel('Duration (Years)', color='#3498db', fontsize=12)
ax2_twin.set_ylabel('NPV Cost (Billion $)', color='#f1c40f', fontsize=12)

# Combine legends for dual-axis
lns = lns1 + lns2
labs = [l.get_label() for l in lns]
ax2.legend(lns, labs, loc='center left', frameon=True)

# --- Plot 3: Logistics Architecture (Bubble Chart) ---
ax3 = fig.add_subplot(gs[1, :])
# Rocket Total (Ground-based + Anchor-based)
all_res['total_launches'] = all_res['rocket_anchor_launches'] + all_res['rocket_earth_launches']

bubble = ax3.scatter(
    all_res['alpha'], all_res['total_launches'] / 1000,
    s=all_res['elevator_trips'] / 1000, # Size proportional to elevator utilization
    c=all_res['time_years'], cmap='RdYlGn_r', alpha=0.6, edgecolors='black', linewidth=1
)

# Add colorbar
cbar = plt.colorbar(bubble, ax=ax3)
cbar.set_label('Duration (Years)', rotation=270, labelpad=20)

ax3.set_title('C. Logistics Load Distribution (Bubble Size = Elevator Trips)', fontsize=15, fontweight='bold', pad=15)
ax3.set_xlabel('Alpha (Elevator Ratio)', fontsize=12)
ax3.set_ylabel('Total Rocket Launches (x10³)', fontsize=12)

# --- Annotate Optimal Point ---
# Based on your results where alpha=0.3 is often the knee point
best_alpha = 0.3
best_point = all_res.iloc[(all_res['alpha']-best_alpha).abs().argsort()[:1]]
if not best_point.empty:
    ax1.annotate(f'Optimal Balance\n(α ≈ {best_alpha})',
                 xy=(best_point['time_years'].values[0], best_point['npv_cost_billion'].values[0]),
                 xytext=(best_point['time_years'].values[0]+1500, best_point['npv_cost_billion'].values[0]+300),
                 arrowprops=dict(facecolor='black', shrink=0.05, width=1.5, headwidth=8),
                 fontsize=11, fontweight='bold', bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="black", alpha=0.8))

# Final layout adjustment to prevent overlapping
plt.subplots_adjust(top=0.92, bottom=0.08, left=0.10, right=0.90, hspace=0.35, wspace=0.3)
plt.show()