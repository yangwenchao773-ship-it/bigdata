"""
MCM Problem B - Model 2: 随机故障DES + 蒙特卡洛仿真

运输路线:
- 方案A: 地球 --电梯--> 锚点 --火箭--> 火星
- 方案B: 地球 --火箭--> 火星
- 方案C: 混合(α比例用A, 1-α比例用B)

严格基于LaTeX数学公式:
- 公式(9): t_next = t_current + Te + Δt_f
- 公式(10): ΔC_f ~ D(μ_c, σ_c)
- 蒙特卡洛: 每个α运行200次仿真

所有输出为CSV格式
"""

import numpy as np
import pandas as pd
from collections import namedtuple
import heapq
import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib.colors import LinearSegmentedColormap

# 设置中文显示
plt.rcParams['font.sans-serif'] = ['SimHei']  # 用来正常显示中文标签
plt.rcParams['axes.unicode_minus'] = False  # 用来正常显示负号

# 设置样式
sns.set_style("whitegrid")
sns.set_palette("husl")

# ==================== 系统常数 ====================

M_TOTAL = 1e8
N_HARBOUR, C_HARBOUR, Te = 3, 179000, 7
# 计算锚点火箭载荷，使其运输能力与电梯相同
# 电梯总年运输能力: 3 * 179000 = 537000 吨/年
# 锚点火箭发射场总数: 3
# 每个发射场年发射次数: 365 / 14 ≈ 26.07 次/年
# 每个发射场年运输能力: 537000 / 3 = 179000 吨/年
# 每次火箭需要运输的载荷: 179000 / 26.07 ≈ 6866 吨/次
P_ROCKET_ANCHOR_MIN, P_ROCKET_ANCHOR_MAX = 6800, 6900
P_ROCKET_EARTH_MIN, P_ROCKET_EARTH_MAX = 80, 120
N_SITES_EARTH, N_SITES_ANCHOR = 10, 3
ROCKET_COOLDOWN_ANCHOR, ROCKET_COOLDOWN_EARTH = 14, 21
C_ELEVATOR_FIX, C_ELEVATOR_VAR = 5000, 0.1
C_ROCKET_ANCHOR, C_ROCKET_EARTH = 50, 150
C_REPAIR = 500  # 电梯维修成本
C_ROCKET_LOSS_ANCHOR = 50  # 锚点火箭失败损失
C_ROCKET_LOSS_EARTH = 150  # 地表火箭失败损失
r = 0.05


# ==================== 故障参数 ====================

class FailureParameters:
    def __init__(self):
        self.pf_elevator = 0.01  # 电梯系统级故障概率
        self.pf_rocket_anchor = 0.03  # 锚点火箭失败概率(较低)
        self.pf_rocket_earth = 0.05  # 地表火箭失败概率(较高)
        self.T_repair = 60  # 平均修复时间(天) - 对应Δt_f


# ==================== 系统状态 ====================

class SystemState:
    def __init__(self):
        self.W = 0  # 送达火星的总量
        self.C = 0  # 累积成本
        self.F = 0  # 故障状态
        self.W_anchor = 0  # 锚点库存


Event = namedtuple('Event', ['time', 'type', 'payload', 'facility_id'])


class EventType:
    ELEVATOR_ARRIVAL = "elevator_arrival"
    ROCKET_ANCHOR_LAUNCH = "rocket_anchor_launch"
    ROCKET_EARTH_LAUNCH = "rocket_earth_launch"


# ==================== 随机DES仿真 ====================

class StochasticDESSimulation:

    def __init__(self, scenario, alpha=0.5, failure_params=None):
        self.scenario, self.alpha = scenario, alpha
        self.fp = failure_params or FailureParameters()

        self.state = SystemState()
        self.current_time, self.total_npv_cost = 0, 0
        self.event_queue = []

        # 统计
        self.elevator_trips, self.elevator_failures = 0, 0
        self.rocket_anchor_launches, self.rocket_anchor_failures = 0, 0
        self.rocket_earth_launches, self.rocket_earth_failures = 0, 0
        self.repair_countdown = [0] * N_HARBOUR

        # 目标分配
        if scenario == 'A':
            self.target_via_elevator = M_TOTAL
            self.target_via_earth_rocket = 0
        elif scenario == 'B':
            self.target_via_elevator = 0
            self.target_via_earth_rocket = M_TOTAL
        else:
            self.target_via_elevator = M_TOTAL * alpha
            self.target_via_earth_rocket = M_TOTAL * (1 - alpha)

        self.delivered_to_anchor = 0
        self.delivered_via_anchor_route = 0
        self.delivered_via_earth_route = 0

    def calculate_npv(self, cost, time_days):
        return cost / ((1 + r) ** (time_days / 365))

    def schedule_event(self, event):
        heapq.heappush(self.event_queue, (event.time, event))

    def initialize_events(self):
        if self.scenario in ['A', 'C']:
            self.state.C += C_ELEVATOR_FIX
            self.total_npv_cost += C_ELEVATOR_FIX
            payload = (C_HARBOUR / 365) * Te
            for i in range(N_HARBOUR):
                self.schedule_event(Event(Te, EventType.ELEVATOR_ARRIVAL, payload, i))

            for i in range(N_SITES_ANCHOR):
                payload = np.random.uniform(P_ROCKET_ANCHOR_MIN, P_ROCKET_ANCHOR_MAX)
                self.schedule_event(Event(ROCKET_COOLDOWN_ANCHOR, EventType.ROCKET_ANCHOR_LAUNCH, payload, i))

        if self.scenario in ['B', 'C']:
            for i in range(N_SITES_EARTH):
                payload = np.random.uniform(P_ROCKET_EARTH_MIN, P_ROCKET_EARTH_MAX)
                self.schedule_event(Event(ROCKET_COOLDOWN_EARTH, EventType.ROCKET_EARTH_LAUNCH, payload, i))

    def process_elevator_arrival(self, event):
        """
        公式(9): t_next = t_current + Te + Δt_f
        处理电梯到达锚点事件(带故障)
        """
        fid = event.facility_id

        if self.repair_countdown[fid] > 0:
            # 维修中
            self.repair_countdown[fid] -= Te
            delivered = 0
            self.state.F = 1
        else:
            # 随机故障判定
            if np.random.random() < self.fp.pf_elevator:
                # 发生故障
                self.elevator_failures += 1
                self.state.F = 1
                delta_tf = np.random.exponential(self.fp.T_repair)
                self.repair_countdown[fid] = delta_tf
                self.state.C += C_REPAIR
                self.total_npv_cost += self.calculate_npv(C_REPAIR, self.current_time)
                delivered = 0
            else:
                # 正常运输到锚点
                delivered = event.payload
                self.delivered_to_anchor += delivered
                self.state.W_anchor += delivered
                self.elevator_trips += 1
                self.state.F = 0

                cost = C_ELEVATOR_VAR * delivered
                self.state.C += cost
                self.total_npv_cost += self.calculate_npv(cost, self.current_time)

        # 调度下一事件 - 对应公式(9)
        if self.delivered_via_anchor_route < self.target_via_elevator:
            delay = self.repair_countdown[fid] if self.repair_countdown[fid] > 0 else 0
            next_time = self.current_time + Te + delay
            payload = (C_HARBOUR / 365) * Te
            self.schedule_event(Event(next_time, EventType.ELEVATOR_ARRIVAL, payload, fid))

    def process_rocket_anchor_launch(self, event):
        """处理从锚点发射火箭(带故障)"""
        # 检查锚点库存
        if self.state.W_anchor >= event.payload:
            # 随机故障判定
            if np.random.random() < self.fp.pf_rocket_anchor:
                # 发射失败
                self.rocket_anchor_failures += 1
                self.state.C += C_ROCKET_LOSS_ANCHOR
                self.total_npv_cost += self.calculate_npv(C_ROCKET_LOSS_ANCHOR, self.current_time)
                next_time = self.current_time + self.fp.T_repair
            else:
                # 发射成功
                delivered = event.payload
                self.state.W_anchor -= delivered
                self.delivered_via_anchor_route += delivered
                self.state.W += delivered
                self.rocket_anchor_launches += 1

                self.state.C += C_ROCKET_ANCHOR
                self.total_npv_cost += self.calculate_npv(C_ROCKET_ANCHOR, self.current_time)
                next_time = self.current_time + ROCKET_COOLDOWN_ANCHOR
        else:
            # 库存不足,延后发射
            next_time = self.current_time + 7

        if self.delivered_via_anchor_route < self.target_via_elevator:
            payload = np.random.uniform(P_ROCKET_ANCHOR_MIN, P_ROCKET_ANCHOR_MAX)
            self.schedule_event(Event(next_time, EventType.ROCKET_ANCHOR_LAUNCH, payload, event.facility_id))

    def process_rocket_earth_launch(self, event):
        """处理从地表发射火箭(带故障)"""
        if np.random.random() < self.fp.pf_rocket_earth:
            # 发射失败
            self.rocket_earth_failures += 1
            self.state.C += C_ROCKET_LOSS_EARTH
            self.total_npv_cost += self.calculate_npv(C_ROCKET_LOSS_EARTH, self.current_time)
            next_time = self.current_time + self.fp.T_repair
        else:
            # 发射成功
            delivered = event.payload
            self.delivered_via_earth_route += delivered
            self.state.W += delivered
            self.rocket_earth_launches += 1

            self.state.C += C_ROCKET_EARTH
            self.total_npv_cost += self.calculate_npv(C_ROCKET_EARTH, self.current_time)
            next_time = self.current_time + ROCKET_COOLDOWN_EARTH

        if self.delivered_via_earth_route < self.target_via_earth_rocket:
            payload = np.random.uniform(P_ROCKET_EARTH_MIN, P_ROCKET_EARTH_MAX)
            self.schedule_event(Event(next_time, EventType.ROCKET_EARTH_LAUNCH, payload, event.facility_id))

    def run(self):
        self.initialize_events()

        while self.event_queue and self.state.W < M_TOTAL:
            event_time, event = heapq.heappop(self.event_queue)
            self.current_time = event_time

            if event.type == EventType.ELEVATOR_ARRIVAL:
                self.process_elevator_arrival(event)
            elif event.type == EventType.ROCKET_ANCHOR_LAUNCH:
                self.process_rocket_anchor_launch(event)
            else:
                self.process_rocket_earth_launch(event)

            if self.current_time > 365 * 1000:
                break

        return {
            'alpha': self.alpha,
            'time_years': self.current_time / 365,
            'cost_billion': self.state.C / 1000,
            'npv_cost_billion': self.total_npv_cost / 1000,
            'elevator_failures': self.elevator_failures,
            'rocket_anchor_failures': self.rocket_anchor_failures,
            'rocket_earth_failures': self.rocket_earth_failures,
            'total_failures': self.elevator_failures + self.rocket_anchor_failures + self.rocket_earth_failures
        }


# ==================== 蒙特卡洛分析 ====================

def monte_carlo_analysis(n_simulations=200):
    print("\n" + "=" * 70)
    print(f"蒙特卡洛仿真 (每个α运行{n_simulations}次)")
    print("=" * 70)

    alpha_values = np.arange(0, 1.1, 0.1)
    results = []

    for alpha in alpha_values:
        print(f"\nα = {alpha:.1f}...")

        sims = []
        for i in range(n_simulations):
            sim = StochasticDESSimulation('C', alpha=alpha)
            result = sim.run()
            sims.append(result)

            if (i + 1) % 50 == 0:
                print(f"  {i + 1}/{n_simulations}")

        df_sim = pd.DataFrame(sims)

        mean_time = df_sim['time_years'].mean()
        std_time = df_sim['time_years'].std()
        cv_time = std_time / mean_time if mean_time > 0 else 0
        t_95 = df_sim['time_years'].quantile(0.95)

        mean_npv = df_sim['npv_cost_billion'].mean()
        std_npv = df_sim['npv_cost_billion'].std()
        cv_cost = std_npv / mean_npv if mean_npv > 0 else 0

        results.append({
            'alpha': alpha,
            'mean_time_years': mean_time,
            'std_time_years': std_time,
            'cv_time': cv_time,
            't_95_years': t_95,
            'mean_npv_billion': mean_npv,
            'std_npv_billion': std_npv,
            'cv_cost': cv_cost,
            'risk_index': 0.7 * cv_time + 0.3 * cv_cost,
            'mean_failures': df_sim['total_failures'].mean()
        })

        print(f"  均值: T={mean_time:.2f}年, NPV=${mean_npv:.2f}B, CV={cv_time:.4f}")

    return pd.DataFrame(results)


# ==================== 主程序 ====================

def main():
    print("=" * 80)
    print("MCM Problem B - Model 2: 随机故障DES + 蒙特卡洛")
    print("运输路线:")
    print("  方案A: 地球 --电梯--> 锚点 --火箭--> 火星")
    print("  方案B: 地球 --火箭--> 火星")
    print("  方案C: 混合")
    print("=" * 80)

    np.random.seed(42)

    df_results = monte_carlo_analysis(n_simulations=200)

    # 识别帕累托前沿
    def is_pareto_efficient(costs):
        is_efficient = np.ones(costs.shape[0], dtype=bool)
        for i, c in enumerate(costs):
            if is_efficient[i]:
                is_efficient[is_efficient] = np.any(costs[is_efficient] < c, axis=1) | ~np.all(
                    costs[is_efficient] <= c, axis=1)
                is_efficient[i] = True
        return is_efficient

    costs_array = np.column_stack([df_results['mean_time_years'], df_results['mean_npv_billion']])
    df_results['is_pareto'] = is_pareto_efficient(costs_array)
    pareto_points = df_results[df_results['is_pareto']].sort_values('mean_time_years')

    print("\n" + "=" * 70)
    print("保存结果...")
    print("=" * 70)

    df_results.to_csv('mcm2_monte_carlo_results.csv', index=False)
    print("✓ mcm2_monte_carlo_results.csv")

    pareto_points.to_csv('mcm2_pareto_frontier.csv', index=False)
    print("✓ mcm2_pareto_frontier.csv")

    summary = pd.DataFrame({
        'metric': ['total_scenarios', 'simulations_per_scenario', 'total_simulations',
                   'pareto_points', 'best_robust_alpha'],
        'value': [
            len(df_results),
            200,
            len(df_results) * 200,
            len(pareto_points),
            float(df_results.loc[df_results['risk_index'].idxmin(), 'alpha'])
        ]
    })
    summary.to_csv('mcm2_summary.csv', index=False)
    print("✓ mcm2_summary.csv")

    print(f"\n分析完成! 总仿真次数: {len(df_results) * 200}")

    return df_results, pareto_points


if __name__ == "__main__":
    df_results, pareto_points = main()