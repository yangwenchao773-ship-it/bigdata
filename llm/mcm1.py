"""
MCM Problem B - Model 1: 理想情况离散事件仿真(DES)

正确理解运输方式:
- 方案A(纯电梯): 地球 --电梯--> 锚点 --火箭--> 火星
- 方案B(纯火箭): 地球 --火箭--> 火星 (从地表直接发射)
- 方案C(混合): α比例用方案A, (1-α)比例用方案B

严格基于LaTeX数学公式:
- 公式(1): X(t) = {W(t), C(t), F(t)}
- 公式(2): X(t_{k+1}) = F(X(t_k), E_k)
- 公式(4-5): Te ∈ R+, t_k = k·Te
- 公式(11): C_NPV(t) = C(t)/(1+r)^(t/365)
- 公式(13-15): 帕累托前沿分析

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

# ==================== 系统常数定义 ====================

M_TOTAL = 1e8  # 总材料质量 (吨)

# 电梯参数
N_HARBOUR = 3  # 太空港湾总数
C_HARBOUR = 179000  # 单个港湾年运输能力 (吨/年)
Te = 7  # 电梯往返周期(天): 地球 ↔ 锚点

# 火箭参数
# 计算锚点火箭载荷，使其运输能力与电梯相同
# 电梯总年运输能力: 3 * 179000 = 537000 吨/年
# 锚点火箭发射场总数: 3
# 每个发射场年发射次数: 365 / 14 ≈ 26.07 次/年
# 每个发射场年运输能力: 537000 / 3 = 179000 吨/年
# 每次火箭需要运输的载荷: 179000 / 26.07 ≈ 6866 吨/次
P_ROCKET_ANCHOR_MIN = 6800  # 从锚点发射火箭载荷最小值 (吨)
P_ROCKET_ANCHOR_MAX = 6900  # 从锚点发射火箭载荷最大值 (吨)
P_ROCKET_EARTH_MIN = 80  # 从地表发射火箭载荷最小值 (吨) - 更小因为要克服重力
P_ROCKET_EARTH_MAX = 120  # 从地表发射火箭载荷最大值 (吨)
N_SITES_EARTH = 10  # 地表火箭发射场总数
N_SITES_ANCHOR = 3  # 锚点火箭发射场总数

# 时间参数
ROCKET_COOLDOWN_ANCHOR = 14  # 锚点火箭发射场冷却时间(天)
ROCKET_COOLDOWN_EARTH = 21  # 地表火箭发射场冷却时间(天) - 更长

# 成本参数 (百万美元)
C_ELEVATOR_FIX = 5000  # 太空电梯固定建设成本 (CAPEX)
C_ELEVATOR_VAR = 0.1  # 电梯单吨运输成本 (OPEX): 地球 → 锚点
C_ROCKET_ANCHOR = 50  # 从锚点发射火箭单次成本 (便宜，无需克服重力井)
C_ROCKET_EARTH = 150  # 从地表发射火箭单次成本 (昂贵，需克服重力井)

# 财务参数
r = 0.05  # 年贴现率


# ==================== 系统状态定义 ====================

class SystemState:
    """公式(1): X(t) = {W(t), C(t), F(t)}"""

    def __init__(self):
        self.W = 0  # 累积送达火星的货量
        self.C = 0  # 累积成本
        self.F = 0  # 故障状态
        self.W_anchor = 0  # 累积送达锚点的货量(中间状态)


Event = namedtuple('Event', ['time', 'type', 'payload', 'facility_id'])


class EventType:
    ELEVATOR_ARRIVAL = "elevator_arrival"  # 电梯到达锚点
    ROCKET_ANCHOR_LAUNCH = "rocket_anchor_launch"  # 从锚点发射火箭
    ROCKET_EARTH_LAUNCH = "rocket_earth_launch"  # 从地表发射火箭


# ==================== DES仿真引擎 ====================

class IdealDESSimulation:
    """理想情况离散事件仿真引擎"""

    def __init__(self, scenario, alpha=0.5):
        """
        scenario: 'A'(纯电梯路线), 'B'(纯地表火箭), 'C'(混合)
        alpha: 混合场景下电梯路线比例
        """
        self.scenario, self.alpha = scenario, alpha
        self.state = SystemState()
        self.current_time, self.total_npv_cost = 0, 0
        self.event_queue = []

        # 统计
        self.elevator_trips = 0
        self.rocket_anchor_launches = 0
        self.rocket_earth_launches = 0

        # 确定目标质量分配
        if scenario == 'A':
            # 纯电梯路线: 全部通过 地球→电梯→锚点→火箭→火星
            self.target_via_elevator = M_TOTAL
            self.target_via_earth_rocket = 0
        elif scenario == 'B':
            # 纯地表火箭: 全部通过 地球→火箭→火星
            self.target_via_elevator = 0
            self.target_via_earth_rocket = M_TOTAL
        else:  # C
            # 混合: α通过电梯路线, (1-α)通过地表火箭
            self.target_via_elevator = M_TOTAL * alpha
            self.target_via_earth_rocket = M_TOTAL * (1 - alpha)

        # 实际运输量追踪
        self.delivered_to_anchor = 0  # 已送达锚点的量
        self.delivered_to_mars = 0  # 已送达火星的总量
        self.delivered_via_anchor_route = 0  # 通过锚点路线送达火星的量
        self.delivered_via_earth_route = 0  # 通过地表路线送达火星的量

    def calculate_npv(self, cost, time_days):
        """公式(11): C_NPV(t) = C(t)/(1+r)^(t/365)"""
        return cost / ((1 + r) ** (time_days / 365))

    def state_transition(self, event):
        """公式(2): X(t_{k+1}) = F(X(t_k), E_k)"""
        if event.type == EventType.ELEVATOR_ARRIVAL:
            self.process_elevator_arrival(event)
        elif event.type == EventType.ROCKET_ANCHOR_LAUNCH:
            self.process_rocket_anchor_launch(event)
        else:  # ROCKET_EARTH_LAUNCH
            self.process_rocket_earth_launch(event)

    def schedule_event(self, event):
        heapq.heappush(self.event_queue, (event.time, event))

    def initialize_events(self):
        """初始化首批运输事件"""

        # 方案A和C: 启动电梯路线
        if self.scenario in ['A', 'C']:
            # 电梯建设成本
            self.state.C += C_ELEVATOR_FIX
            self.total_npv_cost += C_ELEVATOR_FIX

            # 启动电梯运输: 地球 → 锚点
            payload_per_trip = (C_HARBOUR / 365) * Te
            for i in range(N_HARBOUR):
                self.schedule_event(Event(Te, EventType.ELEVATOR_ARRIVAL, payload_per_trip, i))

            # 同时启动锚点的火箭: 锚点 → 火星
            for i in range(N_SITES_ANCHOR):
                payload = np.random.uniform(P_ROCKET_ANCHOR_MIN, P_ROCKET_ANCHOR_MAX)
                # 假设初始锚点有足够物资开始发射
                self.schedule_event(Event(ROCKET_COOLDOWN_ANCHOR, EventType.ROCKET_ANCHOR_LAUNCH, payload, i))

        # 方案B和C: 启动地表火箭路线
        if self.scenario in ['B', 'C']:
            for i in range(N_SITES_EARTH):
                payload = np.random.uniform(P_ROCKET_EARTH_MIN, P_ROCKET_EARTH_MAX)
                self.schedule_event(Event(ROCKET_COOLDOWN_EARTH, EventType.ROCKET_EARTH_LAUNCH, payload, i))

    def process_elevator_arrival(self, event):
        """处理电梯到达锚点事件"""
        # 货物送达锚点
        delivered = event.payload
        self.delivered_to_anchor += delivered
        self.state.W_anchor += delivered
        self.elevator_trips += 1

        # 电梯运输成本
        cost = C_ELEVATOR_VAR * delivered
        self.state.C += cost
        self.total_npv_cost += self.calculate_npv(cost, self.current_time)

        # 如果电梯路线未完成,安排下一班次
        if self.delivered_via_anchor_route < self.target_via_elevator:
            payload = (C_HARBOUR / 365) * Te
            next_time = self.current_time + Te
            self.schedule_event(Event(next_time, EventType.ELEVATOR_ARRIVAL, payload, event.facility_id))

    def process_rocket_anchor_launch(self, event):
        """处理从锚点发射火箭事件: 锚点 → 火星"""
        # 检查锚点是否有足够物资
        if self.state.W_anchor >= event.payload:
            # 发射成功
            delivered = event.payload
            self.state.W_anchor -= delivered
            self.delivered_via_anchor_route += delivered
            self.state.W += delivered
            self.rocket_anchor_launches += 1

            # 从锚点发射火箭成本(便宜)
            cost = C_ROCKET_ANCHOR
            self.state.C += cost
            self.total_npv_cost += self.calculate_npv(cost, self.current_time)

        # 如果电梯路线未完成,安排下一次发射
        if self.delivered_via_anchor_route < self.target_via_elevator:
            payload = np.random.uniform(P_ROCKET_ANCHOR_MIN, P_ROCKET_ANCHOR_MAX)
            next_time = self.current_time + ROCKET_COOLDOWN_ANCHOR
            self.schedule_event(Event(next_time, EventType.ROCKET_ANCHOR_LAUNCH, payload, event.facility_id))

    def process_rocket_earth_launch(self, event):
        """处理从地表发射火箭事件: 地球 → 火星"""
        # 直接发射到火星
        delivered = event.payload
        self.delivered_via_earth_route += delivered
        self.state.W += delivered
        self.rocket_earth_launches += 1

        # 从地表发射火箭成本(昂贵)
        cost = C_ROCKET_EARTH
        self.state.C += cost
        self.total_npv_cost += self.calculate_npv(cost, self.current_time)

        # 如果地表火箭路线未完成,安排下一次发射
        if self.delivered_via_earth_route < self.target_via_earth_rocket:
            payload = np.random.uniform(P_ROCKET_EARTH_MIN, P_ROCKET_EARTH_MAX)
            next_time = self.current_time + ROCKET_COOLDOWN_EARTH
            self.schedule_event(Event(next_time, EventType.ROCKET_EARTH_LAUNCH, payload, event.facility_id))

    def run(self):
        """运行仿真主循环"""
        self.initialize_events()

        while self.event_queue and self.state.W < M_TOTAL:
            event_time, event = heapq.heappop(self.event_queue)
            self.current_time = event_time
            self.state_transition(event)

        return {
            'scenario': self.scenario,
            'alpha': self.alpha,
            'time_years': self.current_time / 365,
            'cost_million': self.state.C,
            'npv_cost_million': self.total_npv_cost,
            'elevator_trips': self.elevator_trips,
            'rocket_anchor_launches': self.rocket_anchor_launches,
            'rocket_earth_launches': self.rocket_earth_launches,
            'total_rockets': self.rocket_anchor_launches + self.rocket_earth_launches,
            'delivered_via_anchor': self.delivered_via_anchor_route,
            'delivered_via_earth': self.delivered_via_earth_route
        }


# ==================== 帕累托前沿分析 ====================

def pareto_frontier_analysis():
    """公式(13-15): α ∈ {0,0.1,...,1.0}"""

    print("\n" + "=" * 70)
    print("帕累托前沿分析")
    print("=" * 70)

    alpha_values = np.arange(0.0, 1.1, 0.1)
    results = []

    for alpha in alpha_values:
        print(f"\nα = {alpha:.1f}...")
        sim = IdealDESSimulation('C', alpha=alpha)
        result = sim.run()

        results.append({
            'alpha': alpha,
            'time_years': result['time_years'],
            'cost_billion': result['cost_million'] / 1000,
            'npv_cost_billion': result['npv_cost_million'] / 1000,
            'elevator_trips': result['elevator_trips'],
            'rocket_anchor_launches': result['rocket_anchor_launches'],
            'rocket_earth_launches': result['rocket_earth_launches'],
            'total_rockets': result['total_rockets']
        })

        print(f"  时间: {result['time_years']:.2f}年")
        print(f"  NPV成本: ${result['npv_cost_million'] / 1000:.2f}B")
        print(f"  电梯班次: {result['elevator_trips']}")
        print(f"  锚点火箭: {result['rocket_anchor_launches']}, 地表火箭: {result['rocket_earth_launches']}")

    df = pd.DataFrame(results)

    # 识别帕累托前沿
    def is_pareto_efficient(costs):
        is_efficient = np.ones(costs.shape[0], dtype=bool)
        for i, c in enumerate(costs):
            if is_efficient[i]:
                is_efficient[is_efficient] = np.any(costs[is_efficient] < c, axis=1) | ~np.all(
                    costs[is_efficient] <= c, axis=1)
                is_efficient[i] = True
        return is_efficient

    costs_array = np.column_stack([df['time_years'], df['npv_cost_billion']])
    df['is_pareto'] = is_pareto_efficient(costs_array)
    pareto_points = df[df['is_pareto']].sort_values('time_years')

    print(f"\n帕累托前沿点数: {len(pareto_points)}")

    return df, pareto_points


# ==================== 高级可视化函数 ====================

def visualize_pareto_frontier(results_df, pareto_points):
    """绘制帕累托前沿图"""
    plt.figure(figsize=(12, 8))
    
    # 绘制所有点
    scatter = plt.scatter(
        results_df['time_years'],
        results_df['npv_cost_billion'],
        c=results_df['alpha'],
        cmap='viridis',
        s=100,
        alpha=0.6,
        edgecolors='k'
    )
    
    # 绘制帕累托前沿点
    plt.scatter(
        pareto_points['time_years'],
        pareto_points['npv_cost_billion'],
        c='red',
        s=200,
        alpha=0.8,
        edgecolors='k',
        label='帕累托前沿点'
    )
    
    # 连接帕累托前沿点
    plt.plot(
        pareto_points['time_years'],
        pareto_points['npv_cost_billion'],
        'r-',
        linewidth=2,
        alpha=0.7
    )
    
    # 添加颜色条
    cbar = plt.colorbar(scatter)
    cbar.set_label('α值', fontsize=12)
    
    plt.title('帕累托前沿分析 - 时间 vs NPV成本', fontsize=16, fontweight='bold')
    plt.xlabel('时间 (年)', fontsize=12)
    plt.ylabel('NPV成本 (十亿美元)', fontsize=12)
    plt.grid(True, linestyle='--', alpha=0.7)
    plt.legend(fontsize=12)
    plt.tight_layout()
    plt.savefig('mcm1_pareto_frontier.png', dpi=300, bbox_inches='tight')
    print("✓ mcm1_pareto_frontier.png")


def visualize_cost_time_scatter(results_df):
    """绘制成本-时间散点图"""
    plt.figure(figsize=(12, 8))
    
    # 创建自定义颜色映射
    colors = ['#e74c3c', '#3498db', '#2ecc71', '#f39c12', '#9b59b6', '#1abc9c']
    
    # 按alpha值分组绘制
    for i, alpha in enumerate(np.arange(0.0, 1.1, 0.2)):
        alpha_df = results_df[results_df['alpha'] == alpha]
        if not alpha_df.empty:
            plt.scatter(
                alpha_df['time_years'],
                alpha_df['cost_billion'],
                color=colors[i % len(colors)],
                s=150,
                alpha=0.8,
                edgecolors='k',
                label=f'α={alpha:.1f}'
            )
    
    plt.title('成本-时间分析 - 不同α值对比', fontsize=16, fontweight='bold')
    plt.xlabel('时间 (年)', fontsize=12)
    plt.ylabel('成本 (十亿美元)', fontsize=12)
    plt.grid(True, linestyle='--', alpha=0.7)
    plt.legend(fontsize=12, loc='best')
    plt.tight_layout()
    plt.savefig('mcm1_cost_time_scatter.png', dpi=300, bbox_inches='tight')
    print("✓ mcm1_cost_time_scatter.png")


def visualize_rocket_launches(results_df):
    """绘制火箭发射次数分析图"""
    plt.figure(figsize=(14, 8))
    
    # 绘制堆叠柱状图
    x = results_df['alpha']
    width = 0.35
    
    plt.bar(
        x - width/2,
        results_df['rocket_anchor_launches'],
        width,
        label='锚点火箭',
        color='#3498db'
    )
    plt.bar(
        x + width/2,
        results_df['rocket_earth_launches'],
        width,
        label='地表火箭',
        color='#e74c3c'
    )
    
    plt.title('火箭发射次数分析 - 不同α值对比', fontsize=16, fontweight='bold')
    plt.xlabel('α值', fontsize=12)
    plt.ylabel('发射次数', fontsize=12)
    plt.xticks(x, [f'{a:.1f}' for a in x])
    plt.grid(True, linestyle='--', alpha=0.7, axis='y')
    plt.legend(fontsize=12)
    plt.tight_layout()
    plt.savefig('mcm1_rocket_launches.png', dpi=300, bbox_inches='tight')
    print("✓ mcm1_rocket_launches.png")


def visualize_decision_heatmap(results_df):
    """绘制决策支持热力图"""
    # 准备数据
    pivot_data = results_df.pivot(
        index='alpha',
        columns='time_years',
        values='npv_cost_billion'
    )
    
    plt.figure(figsize=(14, 10))
    sns.heatmap(
        pivot_data,
        cmap='YlOrRd_r',
        annot=True,
        fmt='.2f',
        linewidths=0.5,
        cbar_kws={'label': 'NPV成本 (十亿美元)'}
    )
    
    plt.title('决策支持热力图 - α值 vs 时间', fontsize=16, fontweight='bold')
    plt.xlabel('时间 (年)', fontsize=12)
    plt.ylabel('α值', fontsize=12)
    plt.xticks(rotation=45)
    plt.yticks(rotation=0)
    plt.tight_layout()
    plt.savefig('mcm1_decision_heatmap.png', dpi=300, bbox_inches='tight')
    print("✓ mcm1_decision_heatmap.png")


def visualize_key_scenarios(key_results):
    """绘制关键方案对比图"""
    key_df = pd.DataFrame(key_results)
    
    plt.figure(figsize=(14, 8))
    
    # 绘制分组柱状图
    x = np.arange(len(key_df))
    width = 0.3
    
    plt.bar(
        x - width,
        key_df['time_years'],
        width,
        label='时间 (年)',
        color='#3498db'
    )
    plt.bar(
        x,
        key_df['npv_cost_billion'],
        width,
        label='NPV成本 (十亿美元)',
        color='#e74c3c'
    )
    plt.bar(
        x + width,
        key_df['elevator_trips'] / 1000,  # 缩放以便于显示
        width,
        label='电梯班次 (千次)',
        color='#2ecc71'
    )
    
    plt.title('关键方案对比分析', fontsize=16, fontweight='bold')
    plt.xlabel('方案', fontsize=12)
    plt.ylabel('数值', fontsize=12)
    plt.xticks(x, key_df['name'])
    plt.grid(True, linestyle='--', alpha=0.7, axis='y')
    plt.legend(fontsize=12)
    plt.tight_layout()
    plt.savefig('mcm1_key_scenarios.png', dpi=300, bbox_inches='tight')
    print("✓ mcm1_key_scenarios.png")


# ==================== 主程序 ====================

def main():
    print("=" * 80)
    print("MCM Problem B - Model 1: 理想情况DES")
    print("运输路线:")
    print("  方案A: 地球 --电梯--> 锚点 --火箭--> 火星")
    print("  方案B: 地球 --火箭--> 火星")
    print("  方案C: 混合(α比例用A, 1-α比例用B)")
    print("=" * 80)

    np.random.seed(42)

    # 帕累托分析
    results_df, pareto_points = pareto_frontier_analysis()

    # 关键方案
    print("\n" + "=" * 70)
    print("关键方案对比")
    print("=" * 70)

    key_scenarios = [('A', 1.0), ('B', 0.0), ('C', 0.3), ('C', 0.5), ('C', 0.7)]
    key_results = []

    for scenario, alpha in key_scenarios:
        name = scenario if scenario != 'C' else f'C_{alpha:.1f}'
        print(f"\n{name}...")
        sim = IdealDESSimulation(scenario, alpha)
        result = sim.run()

        key_results.append({
            'name': name,
            'scenario': scenario,
            'alpha': alpha,
            'time_years': result['time_years'],
            'cost_billion': result['cost_million'] / 1000,
            'npv_cost_billion': result['npv_cost_million'] / 1000,
            'elevator_trips': result['elevator_trips'],
            'rocket_anchor': result['rocket_anchor_launches'],
            'rocket_earth': result['rocket_earth_launches']
        })

        print(f"  时间: {result['time_years']:.2f}年, NPV: ${result['npv_cost_million'] / 1000:.2f}B")

    # 保存结果
    print("\n" + "=" * 70)
    print("保存结果...")
    print("=" * 70)

    results_df.to_csv('mcm1_all_results.csv', index=False)
    print("✓ mcm1_all_results.csv")

    pareto_points.to_csv('mcm1_pareto_frontier.csv', index=False)
    print("✓ mcm1_pareto_frontier.csv")

    pd.DataFrame(key_results).to_csv('mcm1_key_scenarios.csv', index=False)
    print("✓ mcm1_key_scenarios.csv")

    summary = pd.DataFrame({
        'metric': ['total_scenarios', 'pareto_points', 'best_time_alpha', 'best_cost_alpha',
                   'min_time_years', 'max_time_years', 'min_npv_billion', 'max_npv_billion'],
        'value': [
            len(results_df),
            len(pareto_points),
            float(results_df.loc[results_df['time_years'].idxmin(), 'alpha']),
            float(results_df.loc[results_df['npv_cost_billion'].idxmin(), 'alpha']),
            results_df['time_years'].min(),
            results_df['time_years'].max(),
            results_df['npv_cost_billion'].min(),
            results_df['npv_cost_billion'].max()
        ]
    })
    summary.to_csv('mcm1_summary.csv', index=False)
    print("✓ mcm1_summary.csv")

    print("\n分析完成!")

    return results_df, pareto_points


if __name__ == "__main__":
    results_df, pareto_points = main()