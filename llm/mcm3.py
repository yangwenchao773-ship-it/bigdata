import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

# 设置中文字体
plt.rcParams['font.sans-serif'] = ['SimHei']  # 用来正常显示中文标签
plt.rcParams['axes.unicode_minus'] = False  # 用来正常显示负号

# 设置可视化风格
sns.set_style("whitegrid")
sns.set_palette("husl")

# ==================== 系统常数 ====================

N = 100000
qw, qf, qo = 50, 1.83, 0.84
BETA_W_BASE, BETA_F_BASE = 0.93, 0.30
BETA_W_ADV, BETA_F_ADV = 0.98, 0.60
eta_safe = 0.5

# 运输系统参数
N_HARBOUR, C_HARBOUR = 3, 179000
# 计算锚点火箭载荷，使其运输能力与电梯相同
# 电梯总年运输能力: 3 * 179000 = 537000 吨/年
# 锚点火箭发射场总数: 3
# 锚点火箭年频率: 365 / 14 ≈ 26.07 次/年
# 锚点火箭需要的平均载荷: 537000 / (3 * 26.07) ≈ 6866 吨/次
ROCKET_CAPACITY_ANCHOR = 6866  # 锚点火箭平均载荷(吨)
ROCKET_CAPACITY_EARTH = 100  # 地表火箭平均载荷(吨)
N_SITES_ANCHOR, N_SITES_EARTH = 3, 10
ROCKET_FREQ_ANCHOR = 365 / 14  # 锚点火箭年频率(每14天一次)
ROCKET_FREQ_EARTH = 365 / 21  # 地表火箭年频率(每21天一次)

# 综合运力(吨/年)
CAPACITY_ELEVATOR_ROUTE = C_HARBOUR * N_HARBOUR  # 电梯到锚点的运力
CAPACITY_ANCHOR_ROCKETS = ROCKET_CAPACITY_ANCHOR * N_SITES_ANCHOR * ROCKET_FREQ_ANCHOR  # 锚点火箭运力
CAPACITY_EARTH_ROCKETS = ROCKET_CAPACITY_EARTH * N_SITES_EARTH * ROCKET_FREQ_EARTH  # 地表火箭运力

# 成本参数
C_ELEVATOR_VAR = 0.1  # 百万美元/吨 (地球→锚点)
C_ROCKET_ANCHOR = 50  # 百万美元/次 (锚点→火星)
C_ROCKET_EARTH = 150  # 百万美元/次 (地球→火星)

# 单吨运输成本(综合)
COST_PER_TON_ELEVATOR_ROUTE = C_ELEVATOR_VAR + (C_ROCKET_ANCHOR / ROCKET_CAPACITY_ANCHOR)  # ~0.6 M$/吨
COST_PER_TON_EARTH_ROUTE = C_ROCKET_EARTH / ROCKET_CAPACITY_EARTH  # ~1.5 M$/吨

r = 0.05
T_START, T_END, T_CONST_END = 2050, 2100, 2070


# ==================== 闭环生命保障系统 ====================

class ClosedLoopLSS:
    """公式(19-20): 闭环代谢与净需求过滤"""

    def __init__(self, population, beta_w, beta_f):
        self.N = population
        self.beta_w, self.beta_f = beta_w, beta_f

        # 公式(19): 消耗与回收
        self.m_consume_water = self.N * qw * 365 / 1000
        self.m_consume_food = self.N * qf * 365
        self.m_consume_oxygen = self.N * qo * 365

        self.m_recycle_water = self.m_consume_water * beta_w
        self.m_recycle_food = self.m_consume_food * beta_f

        # 净进口需求
        self.m_import_water = self.m_consume_water * (1 - beta_w)
        self.m_import_food = self.m_consume_food * (1 - beta_f)
        self.m_import_oxygen = self.m_consume_oxygen
        self.m_import_medical = self.N * 0.1 * 365

        # 维护备件
        base_imports = self.m_import_water + self.m_import_food + self.m_import_oxygen
        self.M_maint = base_imports * 0.05

        # 公式(20): 年度净需求
        self.R_annual = (self.m_import_water + self.m_import_food +
                         self.m_import_oxygen + self.m_import_medical + self.M_maint)

    def get_strategic_buffer(self, eta_safe):
        """公式(24): W_buffer = R_annual × η_safe"""
        return self.R_annual * eta_safe


# ==================== 扩展物流仿真 ====================

class ExtendedIntegratedLogistics:

    def __init__(self, lss_config='base', transport_route='elevator'):
        """
        lss_config: 'base' or 'advanced'
        transport_route: 'elevator' (方案A), 'earth' (方案B), 'mixed' (方案C)
        """
        self.lss_config = lss_config
        self.transport_route = transport_route

        # 确定运输路线的运力和成本
        if transport_route == 'elevator':
            # 方案A: 电梯路线 (受电梯运力和锚点火箭运力限制)
            self.C_total = min(CAPACITY_ELEVATOR_ROUTE, CAPACITY_ANCHOR_ROCKETS)
            self.cost_per_ton = COST_PER_TON_ELEVATOR_ROUTE
        elif transport_route == 'earth':
            # 方案B: 地表火箭路线
            self.C_total = CAPACITY_EARTH_ROCKETS
            self.cost_per_ton = COST_PER_TON_EARTH_ROUTE
        else:  # mixed
            # 方案C: 混合路线 (简化为取两者较大值)
            self.C_total = max(CAPACITY_ELEVATOR_ROUTE, CAPACITY_EARTH_ROCKETS)
            self.cost_per_ton = (COST_PER_TON_ELEVATOR_ROUTE + COST_PER_TON_EARTH_ROUTE) / 2

        if lss_config == 'base':
            beta_w, beta_f = BETA_W_BASE, BETA_F_BASE
        else:
            beta_w, beta_f = BETA_W_ADV, BETA_F_ADV

        self.lss = ClosedLoopLSS(N, beta_w, beta_f)
        self.results = []

    def simulate_timeline(self):
        """三阶段仿真: 储备建立 → 并行建设 → 纯运营"""

        W_buffer = self.lss.get_strategic_buffer(eta_safe)
        cumulative_cost, npv_cumulative = 0, 0
        strategic_buffer = 0

        for year in range(T_START, T_END + 1):
            year_index = year - T_START

            if year < T_START + 2:
                # 阶段1: 建立战略储备
                construction, resupply = 0, W_buffer / 2
                strategic_buffer += resupply
            elif year <= T_CONST_END:
                # 阶段2: 并行建设期 - 公式(22-23)
                R_per_year = self.lss.R_annual
                C_life = min(self.C_total, R_per_year)  # 公式(22)
                C_build = max(0, self.C_total - C_life)  # 公式(23)
                resupply, construction = C_life, C_build
            else:
                # 阶段3: 纯运营期
                resupply, construction = self.lss.R_annual, 0

            total = construction + resupply

            # 公式(25): NPV全生命周期成本
            annual_cost = total * self.cost_per_ton
            cumulative_cost += annual_cost
            npv_annual = annual_cost / ((1 + r) ** year_index)
            npv_cumulative += npv_annual

            self.results.append({
                'year': year,
                'resupply': resupply,
                'construction': construction,
                'total_mass': total,
                'strategic_buffer': strategic_buffer,
                'annual_cost_million': annual_cost,
                'cumulative_cost_million': cumulative_cost,
                'npv_cumulative_million': npv_cumulative
            })

        return pd.DataFrame(self.results)


# ==================== 灵敏度分析 ====================

def sensitivity_analysis_beta_w():
    """β_w灵敏度分析: 85% - 99%"""

    print("\n" + "=" * 70)
    print("β_w灵敏度分析")
    print("=" * 70)

    beta_w_values = np.arange(85, 99.5, 0.5)
    results = []

    for beta_w_percent in beta_w_values:
        beta_w = beta_w_percent / 100
        lss = ClosedLoopLSS(N, beta_w, BETA_F_BASE)

        # 50年NPV成本 (使用电梯路线)
        npv_cost = 0
        for t in range(50):
            annual_cost = lss.R_annual * COST_PER_TON_ELEVATOR_ROUTE
            npv_cost += annual_cost / ((1 + r) ** t)

        capacity_util = (lss.R_annual / min(CAPACITY_ELEVATOR_ROUTE, CAPACITY_ANCHOR_ROCKETS)) * 100

        results.append({
            'beta_w_percent': beta_w_percent,
            'beta_w': beta_w,
            'R_annual_tons': lss.R_annual,
            'annual_cost_million': lss.R_annual * COST_PER_TON_ELEVATOR_ROUTE,
            'npv_50yr_million': npv_cost,
            'capacity_util_percent': capacity_util,
            'water_import_tons': lss.m_import_water,
            'water_saved_tons': lss.m_recycle_water
        })

    df = pd.DataFrame(results)
    print(f"\nβ_w范围: {df['beta_w_percent'].min():.0f}% - {df['beta_w_percent'].max():.0f}%")
    print(f"NPV成本范围: ${df['npv_50yr_million'].max():.0f}M - ${df['npv_50yr_million'].min():.0f}M")

    return df


# ==================== 运输路线对比 ====================

def transport_route_comparison():
    """对比三种运输路线的LSS表现"""

    print("\n" + "=" * 70)
    print("运输路线对比 (基准LSS)")
    print("=" * 70)

    routes = {
        'elevator': '方案A-电梯路线',
        'earth': '方案B-地表火箭',
        'mixed': '方案C-混合路线'
    }

    results = []

    for route_key, route_name in routes.items():
        print(f"\n{route_name}...")
        sim = ExtendedIntegratedLogistics(lss_config='base', transport_route=route_key)
        df = sim.simulate_timeline()

        final_npv = df['npv_cumulative_million'].iloc[-1]

        results.append({
            'route': route_name,
            'route_key': route_key,
            'capacity_tons_per_year': sim.C_total,
            'cost_per_ton_million': sim.cost_per_ton,
            'R_annual': sim.lss.R_annual,
            'npv_50yr_million': final_npv,
            'capacity_utilization': (sim.lss.R_annual / sim.C_total) * 100
        })

        print(f"  运力: {sim.C_total:,.0f} 吨/年")
        print(f"  单吨成本: ${sim.cost_per_ton:.3f}M")
        print(f"  50年NPV: ${final_npv:,.0f}M")

    return pd.DataFrame(results)


# ==================== 主程序 ====================

def main():
    print("=" * 80)
    print("MCM Problem B - Model 3: 生命保障系统扩展DES")
    print("运输路线:")
    print("  方案A: 地球 --电梯--> 锚点 --火箭--> 火星")
    print("  方案B: 地球 --火箭--> 火星")
    print("  方案C: 混合路线")
    print("=" * 80)

    # 运输路线对比
    df_route_comparison = transport_route_comparison()

    # 运行基准和先进LSS (使用电梯路线)
    print("\n" + "=" * 70)
    print("LSS技术对比 (电梯路线)")
    print("=" * 70)

    results_dict = {}

    for config in ['base', 'advanced']:
        print(f"\n{config} LSS...")
        sim = ExtendedIntegratedLogistics(lss_config=config, transport_route='elevator')
        df = sim.simulate_timeline()
        results_dict[config] = df

        final_npv = df['npv_cumulative_million'].iloc[-1]
        print(f"  年度补给需求: {sim.lss.R_annual:,.0f} 吨")
        print(f"  50年NPV成本: ${final_npv:,.0f}M")

    # 灵敏度分析
    df_sensitivity = sensitivity_analysis_beta_w()

    # 保存结果
    print("\n" + "=" * 70)
    print("保存结果...")
    print("=" * 70)

    # 路线对比
    df_route_comparison.to_csv('mcm3_route_comparison.csv', index=False)
    print("✓ mcm3_route_comparison.csv")

    # 时间线
    df_timeline = pd.DataFrame({
        'year': results_dict['base']['year'],
        'resupply_base': results_dict['base']['resupply'],
        'resupply_advanced': results_dict['advanced']['resupply'],
        'construction_base': results_dict['base']['construction'],
        'construction_advanced': results_dict['advanced']['construction'],
        'npv_cost_base_million': results_dict['base']['npv_cumulative_million'],
        'npv_cost_advanced_million': results_dict['advanced']['npv_cumulative_million']
    })
    df_timeline.to_csv('mcm3_timeline.csv', index=False)
    print("✓ mcm3_timeline.csv")

    df_sensitivity.to_csv('mcm3_sensitivity_beta_w.csv', index=False)
    print("✓ mcm3_sensitivity_beta_w.csv")

    summary = pd.DataFrame({
        'metric': ['population', 'base_R_annual', 'advanced_R_annual',
                   'base_npv_50yr_million', 'advanced_npv_50yr_million', 'savings_million',
                   'elevator_route_capacity', 'earth_route_capacity'],
        'value': [
            N,
            results_dict['base']['resupply'].iloc[5],
            results_dict['advanced']['resupply'].iloc[5],
            results_dict['base']['npv_cumulative_million'].iloc[-1],
            results_dict['advanced']['npv_cumulative_million'].iloc[-1],
            (results_dict['base']['npv_cumulative_million'].iloc[-1] -
             results_dict['advanced']['npv_cumulative_million'].iloc[-1]),
            min(CAPACITY_ELEVATOR_ROUTE, CAPACITY_ANCHOR_ROCKETS),
            CAPACITY_EARTH_ROCKETS
        ]
    })
    summary.to_csv('mcm3_summary.csv', index=False)
    print("✓ mcm3_summary.csv")

    print("\n分析完成!")

    return df_timeline, df_sensitivity, df_route_comparison


if __name__ == "__main__":
    df_timeline, df_sensitivity, df_route_comparison = main()