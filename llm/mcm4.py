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

M_TOTAL = 1e8
N_HARBOUR, C_HARBOUR = 3, 179000
r, r_e = 0.05, 0.02

# 运力参数
CAPACITY_ELEVATOR_ANNUAL = C_HARBOUR * N_HARBOUR
# 计算锚点火箭运力，使其与电梯相同
# 电梯总年运输能力: 3 * 179000 = 537000 吨/年
# 锚点火箭发射场总数: 3
# 锚点火箭年频率: 365 / 14 ≈ 26.07 次/年
# 锚点火箭需要的总运力: 537000 吨/年
CAPACITY_ANCHOR_ROCKETS_ANNUAL = 537000  # 锚点火箭年运力，与电梯相同
CAPACITY_EARTH_ROCKETS_ANNUAL = 150 * 10 * (365 / 14)  # 载荷*场数*年频率 - Starship平均值


# ==================== 排放因子 ====================

class EmissionFactors:
    """排放因子数据库"""

    # 地表火箭排放(单次发射) - 大量推进剂克服重力井
    ROCKET_EARTH_CO2 = 400
    ROCKET_EARTH_BLACK_CARBON = 2.5  # 基于20-30 g/kg燃料的排放因子
    ROCKET_EARTH_ALUMINA = 15
    ROCKET_EARTH_WATER_STRATO = 75

    # 锚点火箭排放(单次发射) - 更少推进剂,已在太空
    ROCKET_ANCHOR_CO2 = 150  # 更少(无需克服地球重力)
    ROCKET_ANCHOR_BLACK_CARBON = 1.0  # 基于20-30 g/kg燃料的排放因子
    ROCKET_ANCHOR_ALUMINA = 5
    ROCKET_ANCHOR_WATER_STRATO = 30

    # GWP权重
    GWP_CO2 = 1.0
    GWP_BLACK_CARBON = 500  # 平流层黑碳辐射强迫权重为500倍
    GWP_ALUMINA_ODP = 500
    GWP_WATER_STRATO = 10

    ELEVATOR_ENERGY_PER_TON = 2500  # kWh/吨

    @staticmethod
    def grid_carbon_intensity(year):
        """公式(26): CI(t) 电网碳强度"""
        if year <= 2050:
            return 0.3
        elif year >= 2100:
            return 0.01
        else:
            return 0.3 - (year - 2050) * (0.3 - 0.01) / (2100 - 2050)

    @staticmethod
    def calculate_rocket_earth_impact():
        """
        公式(24): ΔE_rocket_earth = Σ m_i · GWP_i
        地表火箭环境影响(大)
        """
        return (
                EmissionFactors.ROCKET_EARTH_CO2 * EmissionFactors.GWP_CO2 +
                EmissionFactors.ROCKET_EARTH_BLACK_CARBON * EmissionFactors.GWP_BLACK_CARBON +
                EmissionFactors.ROCKET_EARTH_ALUMINA * EmissionFactors.GWP_ALUMINA_ODP +
                EmissionFactors.ROCKET_EARTH_WATER_STRATO * EmissionFactors.GWP_WATER_STRATO
        )

    @staticmethod
    def calculate_rocket_anchor_impact():
        """
        锚点火箭环境影响(小)
        """
        return (
                EmissionFactors.ROCKET_ANCHOR_CO2 * EmissionFactors.GWP_CO2 +
                EmissionFactors.ROCKET_ANCHOR_BLACK_CARBON * EmissionFactors.GWP_BLACK_CARBON +
                EmissionFactors.ROCKET_ANCHOR_ALUMINA * EmissionFactors.GWP_ALUMINA_ODP +
                EmissionFactors.ROCKET_ANCHOR_WATER_STRATO * EmissionFactors.GWP_WATER_STRATO
        )

    @staticmethod
    def calculate_elevator_impact(mass_ton, year):
        """
        公式(25): ΔE_elevator = M_t · e_per_ton · CI(t)
        """
        energy_kwh = mass_ton * EmissionFactors.ELEVATOR_ENERGY_PER_TON
        ci = EmissionFactors.grid_carbon_intensity(year)
        return energy_kwh * ci / 1000


# ==================== 环境仿真 ====================

class EnvironmentalSimulation:

    def __init__(self, scenario, alpha=0.5):
        """
        scenario: 'A' (电梯路线), 'B' (地表火箭), 'C' (混合)
        alpha: 混合场景下电梯路线比例
        """
        self.scenario, self.alpha = scenario, alpha
        self.total_environmental_impact = 0
        self.annual_emissions = []

        # 确定运输分配
        if scenario == 'A':
            # 方案A: 全部通过电梯路线 (电梯+锚点火箭)
            M_via_elevator = M_TOTAL
            M_via_earth_rocket = 0
        elif scenario == 'B':
            # 方案B: 全部通过地表火箭
            M_via_elevator = 0
            M_via_earth_rocket = M_TOTAL
        else:  # C
            # 方案C: α通过电梯路线, (1-α)通过地表火箭
            M_via_elevator = M_TOTAL * alpha
            M_via_earth_rocket = M_TOTAL * (1 - alpha)

        self.M_via_elevator = M_via_elevator
        self.M_via_earth_rocket = M_via_earth_rocket

        # 确定运力
        self.elevator_capacity = min(CAPACITY_ELEVATOR_ANNUAL,
                                     CAPACITY_ANCHOR_ROCKETS_ANNUAL) if M_via_elevator > 0 else 0
        self.earth_rocket_capacity = CAPACITY_EARTH_ROCKETS_ANNUAL if M_via_earth_rocket > 0 else 0

    def simulate(self):
        """
        公式(32): E(t) = N_r(t)·ΔE_rocket + M_e(t)·e_per_ton·CI(t)
        输出公式(20): S_out = {T, C, E}
        """
        year = 2050
        mass_remaining_elevator = self.M_via_elevator
        mass_remaining_earth = self.M_via_earth_rocket
        total_mass_delivered = 0

        total_cost = 0
        total_rockets_anchor = 0
        total_rockets_earth = 0

        while total_mass_delivered < M_TOTAL:
            annual_impact = 0
            rockets_anchor_this_year = 0
            rockets_earth_this_year = 0

            # 电梯路线: 地球 --电梯--> 锚点 --火箭--> 火星
            if mass_remaining_elevator > 0:
                mass_this_year = min(self.elevator_capacity, mass_remaining_elevator)

                # 1. 电梯运输环境影响: 地球 → 锚点
                impact_elevator = EmissionFactors.calculate_elevator_impact(mass_this_year, year)
                annual_impact += impact_elevator

                # 2. 锚点火箭环境影响: 锚点 → 火星
                payload_per_rocket = 125
                rockets_needed = int(np.ceil(mass_this_year / payload_per_rocket))
                rockets_anchor_this_year = rockets_needed

                impact_per_rocket_anchor = EmissionFactors.calculate_rocket_anchor_impact()
                impact_rockets_anchor = rockets_needed * impact_per_rocket_anchor
                annual_impact += impact_rockets_anchor

                mass_remaining_elevator -= mass_this_year
                total_mass_delivered += mass_this_year
                total_rockets_anchor += rockets_needed

                # 成本: 电梯 + 锚点火箭
                cost_elevator = mass_this_year * 0.1 * 1000  # 百万美元
                cost_rockets = rockets_needed * 0.1  # 百万美元 - 长期目标
                total_cost += cost_elevator + cost_rockets

            # 地表火箭路线: 地球 --火箭--> 火星
            if mass_remaining_earth > 0:
                mass_this_year = min(self.earth_rocket_capacity, mass_remaining_earth)

                payload_per_rocket = 100
                rockets_needed = int(np.ceil(mass_this_year / payload_per_rocket))
                rockets_earth_this_year = rockets_needed

                # 公式(24): 地表火箭环境影响(大)
                impact_per_rocket_earth = EmissionFactors.calculate_rocket_earth_impact()
                impact = rockets_needed * impact_per_rocket_earth
                annual_impact += impact

                mass_remaining_earth -= mass_this_year
                total_mass_delivered += mass_this_year
                total_rockets_earth += rockets_needed

                # 成本
                total_cost += rockets_needed * 15  # 百万美元 - 1.5亿美元基准值

            # 公式(32): 年度总环境影响
            self.total_environmental_impact += annual_impact
            self.annual_emissions.append({
                'year': year,
                'annual_impact_tons_CO2eq': annual_impact,
                'rockets_anchor': rockets_anchor_this_year,
                'rockets_earth': rockets_earth_this_year
            })

            year += 1
            if year > 2150:
                break

        total_time = year - 2050

        # 公式(20): S_out = {T, C, E}
        return {
            'T': total_time,
            'C': total_cost / 1000,
            'E': self.total_environmental_impact,
            'rocket_anchor_launches': total_rockets_anchor,
            'rocket_earth_launches': total_rockets_earth,
            'annual_emissions': self.annual_emissions
        }


# ==================== 三目标优化 ====================

def three_objective_optimization():
    """公式(21): min_{α∈[0,1]} (T, C, E)"""

    print("\n" + "=" * 70)
    print("三目标优化分析")
    print("=" * 70)

    alpha_values = np.arange(0, 1.1, 0.1)
    results = []

    for alpha in alpha_values:
        print(f"\nα = {alpha:.1f}...")
        sim = EnvironmentalSimulation('C', alpha=alpha)
        result = sim.simulate()

        results.append({
            'alpha': alpha,
            'T_years': result['T'],
            'C_billion': result['C'],
            'E_Mtons_CO2eq': result['E'] / 1e6,
            'E_tons_CO2eq': result['E'],
            'rocket_anchor_launches': result['rocket_anchor_launches'],
            'rocket_earth_launches': result['rocket_earth_launches'],
            'total_rockets': result['rocket_anchor_launches'] + result['rocket_earth_launches']
        })

        print(f"  T={result['T']:.1f}年, C=${result['C']:.1f}B, E={result['E'] / 1e6:.2f}M吨CO2eq")
        print(f"  锚点火箭: {result['rocket_anchor_launches']}, 地表火箭: {result['rocket_earth_launches']}")

    df = pd.DataFrame(results)

    # 识别三维帕累托前沿
    def is_pareto_efficient_3d(costs):
        is_efficient = np.ones(costs.shape[0], dtype=bool)
        for i, c in enumerate(costs):
            if is_efficient[i]:
                dominated = np.all(costs <= c, axis=1) & np.any(costs < c, axis=1)
                is_efficient[dominated] = False
        return is_efficient

    costs_array = np.column_stack([df['T_years'], df['C_billion'], df['E_Mtons_CO2eq']])
    df['is_pareto'] = is_pareto_efficient_3d(costs_array)
    pareto_points = df[df['is_pareto']].sort_values('T_years')

    print(f"\n三维帕累托前沿点数: {len(pareto_points)}")

    return df, pareto_points


# ==================== 污染物分解 ====================

def pollutant_breakdown_analysis():
    """公式(24)各项分解 - 对比两种火箭"""

    print("\n" + "=" * 70)
    print("污染物分解分析")
    print("=" * 70)

    impact_earth = EmissionFactors.calculate_rocket_earth_impact()
    impact_anchor = EmissionFactors.calculate_rocket_anchor_impact()

    breakdown = {
        'pollutant': ['CO2', 'BlackCarbon', 'Alumina', 'Water', 'Total'],
        'earth_rocket_mass_tons': [
            EmissionFactors.ROCKET_EARTH_CO2,
            EmissionFactors.ROCKET_EARTH_BLACK_CARBON,
            EmissionFactors.ROCKET_EARTH_ALUMINA,
            EmissionFactors.ROCKET_EARTH_WATER_STRATO,
            sum([EmissionFactors.ROCKET_EARTH_CO2, EmissionFactors.ROCKET_EARTH_BLACK_CARBON,
                 EmissionFactors.ROCKET_EARTH_ALUMINA, EmissionFactors.ROCKET_EARTH_WATER_STRATO])
        ],
        'earth_rocket_CO2eq_tons': [
            EmissionFactors.ROCKET_EARTH_CO2 * EmissionFactors.GWP_CO2,
            EmissionFactors.ROCKET_EARTH_BLACK_CARBON * EmissionFactors.GWP_BLACK_CARBON,
            EmissionFactors.ROCKET_EARTH_ALUMINA * EmissionFactors.GWP_ALUMINA_ODP,
            EmissionFactors.ROCKET_EARTH_WATER_STRATO * EmissionFactors.GWP_WATER_STRATO,
            impact_earth
        ],
        'anchor_rocket_mass_tons': [
            EmissionFactors.ROCKET_ANCHOR_CO2,
            EmissionFactors.ROCKET_ANCHOR_BLACK_CARBON,
            EmissionFactors.ROCKET_ANCHOR_ALUMINA,
            EmissionFactors.ROCKET_ANCHOR_WATER_STRATO,
            sum([EmissionFactors.ROCKET_ANCHOR_CO2, EmissionFactors.ROCKET_ANCHOR_BLACK_CARBON,
                 EmissionFactors.ROCKET_ANCHOR_ALUMINA, EmissionFactors.ROCKET_ANCHOR_WATER_STRATO])
        ],
        'anchor_rocket_CO2eq_tons': [
            EmissionFactors.ROCKET_ANCHOR_CO2 * EmissionFactors.GWP_CO2,
            EmissionFactors.ROCKET_ANCHOR_BLACK_CARBON * EmissionFactors.GWP_BLACK_CARBON,
            EmissionFactors.ROCKET_ANCHOR_ALUMINA * EmissionFactors.GWP_ALUMINA_ODP,
            EmissionFactors.ROCKET_ANCHOR_WATER_STRATO * EmissionFactors.GWP_WATER_STRATO,
            impact_anchor
        ]
    }

    df = pd.DataFrame(breakdown)

    print(f"\n地表火箭单次环境影响: {impact_earth:,.0f} 吨CO2eq")
    print(f"锚点火箭单次环境影响: {impact_anchor:,.0f} 吨CO2eq")
    print(f"锚点火箭优势: 减少 {(1 - impact_anchor / impact_earth) * 100:.1f}%")

    return df


# ==================== 主程序 ====================

def main():
    print("=" * 80)
    print("MCM Problem B - Model 4: 环境影响评估扩展")
    print("运输路线:")
    print("  方案A: 地球 --电梯--> 锚点 --火箭--> 火星")
    print("  方案B: 地球 --火箭--> 火星")
    print("  方案C: 混合")
    print("=" * 80)

    # 三目标优化
    df_three_obj, pareto_3d = three_objective_optimization()

    # 污染物分解
    df_pollutants = pollutant_breakdown_analysis()

    # 关键方案
    print("\n" + "=" * 70)
    print("关键方案对比")
    print("=" * 70)

    key_scenarios = [('A', 1.0), ('B', 0.0), ('C', 0.3), ('C', 0.5), ('C', 0.7)]
    key_results = []

    for scenario, alpha in key_scenarios:
        name = scenario if scenario != 'C' else f'C_{alpha:.1f}'
        print(f"\n{name}...")
        sim = EnvironmentalSimulation(scenario, alpha)
        result = sim.simulate()

        key_results.append({
            'name': name,
            'scenario': scenario,
            'alpha': alpha,
            'T_years': result['T'],
            'C_billion': result['C'],
            'E_Mtons_CO2eq': result['E'] / 1e6,
            'rocket_anchor': result['rocket_anchor_launches'],
            'rocket_earth': result['rocket_earth_launches']
        })

        print(f"  T={result['T']:.1f}年, C=${result['C']:.1f}B, E={result['E'] / 1e6:.2f}M吨")

    # 保存结果
    print("\n" + "=" * 70)
    print("保存结果...")
    print("=" * 70)

    df_three_obj.to_csv('mcm4_three_objectives.csv', index=False)
    print("✓ mcm4_three_objectives.csv")

    pareto_3d.to_csv('mcm4_pareto_3d.csv', index=False)
    print("✓ mcm4_pareto_3d.csv")

    df_pollutants.to_csv('mcm4_pollutant_breakdown.csv', index=False)
    print("✓ mcm4_pollutant_breakdown.csv")

    pd.DataFrame(key_results).to_csv('mcm4_key_scenarios.csv', index=False)
    print("✓ mcm4_key_scenarios.csv")

    summary = pd.DataFrame({
        'metric': ['total_scenarios', 'pareto_points_3d', 'best_env_alpha', 'worst_env_alpha',
                   'min_env_Mtons', 'max_env_Mtons',
                   'earth_rocket_impact_tons', 'anchor_rocket_impact_tons'],
        'value': [
            len(df_three_obj),
            len(pareto_3d),
            float(df_three_obj.loc[df_three_obj['E_tons_CO2eq'].idxmin(), 'alpha']),
            float(df_three_obj.loc[df_three_obj['E_tons_CO2eq'].idxmax(), 'alpha']),
            df_three_obj['E_Mtons_CO2eq'].min(),
            df_three_obj['E_Mtons_CO2eq'].max(),
            EmissionFactors.calculate_rocket_earth_impact(),
            EmissionFactors.calculate_rocket_anchor_impact()
        ]
    })
    summary.to_csv('mcm4_summary.csv', index=False)
    print("✓ mcm4_summary.csv")

    print("\n分析完成!")

    return df_three_obj, pareto_3d, df_pollutants


if __name__ == "__main__":
    df_three_obj, pareto_3d, df_pollutants = main()