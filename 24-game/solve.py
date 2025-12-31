from typing import List, Optional, Any, Callable, Tuple, Dict
from dataclasses import dataclass
from collections import deque


@dataclass
class ThoughtNode:
    """
    思维树节点
    state: 当前状态（这里约定为 List[(value: float, expr: str)]）
    score: 评估函数得分
    depth: 深度（从 0 开始）
    parent: 父节点（用于需要时回溯整条思维链）
    """
    state: Any
    score: float = 0.0
    depth: int = 0
    parent: Optional["ThoughtNode"] = None


class TreeOfThoughts:
    """
    Tree of Thoughts 通用搜索框架
    - thought_generator: 给定 state 生成可行的下一步 state 列表
    - state_evaluator: 评估一个 state 的好坏，返回 0~1
    - goal_checker: 判断 state 是否为目标
    - search_strategy: "dfs" 或 "bfs"
    """

    def __init__(
        self,
        thought_generator: Callable[[Any], List[Any]],
        state_evaluator: Callable[[Any], float],
        goal_checker: Callable[[Any], bool],
        search_strategy: str = "dfs",
        max_nodes: int = 100000,
    ):
        self.thought_generator = thought_generator
        self.state_evaluator = state_evaluator
        self.goal_checker = goal_checker
        self.search_strategy = search_strategy
        self.max_nodes = max_nodes

        # visited[length] = {signature1, signature2, ...}
        self.visited: Dict[int, set] = {}

        # 简单的基于状态长度的剪枝阈值
        # 越靠后（len 小），阈值可以略高一点
        self.prune_threshold_by_len = {
            4: 0.0,   # 初始状态不剪
            3: 0.15,
            2: 0.25,
            1: 0.0,   # 只剩一个数时不剪，只看是否达成目标
        }

    # ---------- 工具：构造状态签名用于去重 ----------

    def _signature(self, state: Any) -> Tuple[float, ...]:
        """
        将一个状态映射到一个数值签名，只使用各 value，
        并做排序和四舍五入，消除表达式和顺序的差异。
        """
        values = [v for v, _ in state]
        rounded = [round(v, 4) for v in values]
        rounded.sort()
        return tuple(rounded)

    def _mark_visited(self, state: Any):
        sig = self._signature(state)
        l = len(state)
        if l not in self.visited:
            self.visited[l] = set()
        self.visited[l].add(sig)

    def _is_visited(self, state: Any) -> bool:
        sig = self._signature(state)
        l = len(state)
        return l in self.visited and sig in self.visited[l]

    # ---------- 核心搜索过程 ----------

    def search(self, initial_state: Any) -> Optional[ThoughtNode]:
        """
        执行搜索，返回一个到达目标的节点（含最终 state 和 parent 链），
        若无解，则返回 None。
        """
        self.visited.clear()

        root_score = self.state_evaluator(initial_state)
        root = ThoughtNode(state=initial_state, score=root_score, depth=0, parent=None)
        self._mark_visited(initial_state)

        nodes_expanded = 0

        # 根据策略选择“前沿集合”的数据结构
        if self.search_strategy == "bfs":
            frontier = deque([root])
            pop_fn = frontier.popleft   # 队头出：广度优先
            push_fn = frontier.append
        else:
            frontier = [root]
            pop_fn = frontier.pop       # 栈顶出：深度优先
            push_fn = frontier.append

        while frontier and nodes_expanded < self.max_nodes:
            node = pop_fn()
            nodes_expanded += 1

            # 目标检测
            if self.goal_checker(node.state):
                return node

            # 生成下一层候选状态
            for next_state in self.thought_generator(node.state):
                if self._is_visited(next_state):
                    continue

                score = self.state_evaluator(next_state)
                length = len(next_state)
                threshold = self.prune_threshold_by_len.get(length, 0.0)

                # 评估剪枝：得分太低不扩展
                if score < threshold:
                    continue

                child = ThoughtNode(
                    state=next_state,
                    score=score,
                    depth=node.depth + 1,
                    parent=node,
                )

                self._mark_visited(next_state)
                push_fn(child)

        # 搜索失败
        return None


class Point24Solver:
    """24 点求解器，基于 Tree of Thoughts"""

    def __init__(self, strategy: str = "dfs"):
        """
        strategy: "dfs" 或 "bfs"
        """
        self.strategy = strategy

    # ---------- 24 点专用：目标检测 ----------

    def _goal_checker(self, state) -> bool:
        """
        目标：状态中只剩一个数，并且数值约等于 24
        """
        if len(state) != 1:
            return False
        value = state[0][0]
        return abs(value - 24.0) < 1e-6

    # ---------- 24 点专用：评估函数 ----------

    def _state_evaluator(self, state) -> float:
        """
        将 state 映射到 [0,1] 的分数，分数越高越“有希望”得到 24。
        采用：
        - closeness: 与 24 的最小距离
        - simplicity: 剩余数字个数越少越好
        再做加权平均。
        """
        d_min = min(abs(v - 24.0) for v, _ in state)

        # 与 24 越接近，closeness 越接近 1
        closeness = max(0.0, 1.0 - d_min / 24.0)

        # 数字越少越接近终点：4 -> 0, 1 -> 1
        simplicity = (4 - len(state)) / 3.0
        if simplicity < 0:
            simplicity = 0.0

        score = 0.7 * closeness + 0.3 * simplicity

        # 严格限制在 [0,1]
        if score < 0.0:
            score = 0.0
        if score > 1.0:
            score = 1.0

        return float(score)

    # ---------- 24 点专用：思维生成器 ----------

    def _thought_generator(self, state):
        """
        给定当前 state（若干 (value, expr)），枚举两两组合并应用 + - * /，
        生成所有下一步状态。
        """
        n = len(state)
        if n <= 1:
            return []

        res_states = []
        eps = 1e-9

        # 只取 i < j，避免对称重复
        for i in range(n):
            for j in range(i + 1, n):
                a_val, a_expr = state[i]
                b_val, b_expr = state[j]

                # 剩余的那些数字
                rest = [state[k] for k in range(n) if k not in (i, j)]

                # 1. 加法（交换律，只要一个）
                v = a_val + b_val
                expr = f"({a_expr} + {b_expr})"
                res_states.append(rest + [(v, expr)])

                # 2. 乘法（交换律，只要一个）
                v = a_val * b_val
                expr = f"({a_expr} * {b_expr})"
                res_states.append(rest + [(v, expr)])

                # 3. 减法（不满足交换律，两个都保留）
                v = a_val - b_val
                expr = f"({a_expr} - {b_expr})"
                res_states.append(rest + [(v, expr)])

                v = b_val - a_val
                expr = f"({b_expr} - {a_expr})"
                res_states.append(rest + [(v, expr)])

                # 4. 除法（不满足交换律，两个都保留，注意 0 除）
                if abs(b_val) > eps:
                    v = a_val / b_val
                    expr = f"({a_expr} / {b_expr})"
                    res_states.append(rest + [(v, expr)])

                if abs(a_val) > eps:
                    v = b_val / a_val
                    expr = f"({b_expr} / {a_expr})"
                    res_states.append(rest + [(v, expr)])

        return res_states

    # ---------- 对外接口 ----------

    def solve(self, numbers: List[int]) -> Optional[str]:
        """
        求解 24 点:
        Args:
            numbers: 4 个数字（1~13）
        Returns:
            表达式字符串，若无解则返回 None
        """
        # 构造初始状态：[(value, expr), ...]
        initial_state = [(float(x), str(int(x))) for x in numbers]

        tot = TreeOfThoughts(
            thought_generator=self._thought_generator,
            state_evaluator=self._state_evaluator,
            goal_checker=self._goal_checker,
            search_strategy=self.strategy,
            max_nodes=50000,
        )

        result_node = tot.search(initial_state)
        if result_node is None:
            return None

        # 目标状态应只剩一个数字，对应的表达式即为答案
        return result_node.state[0][1]


# ==================== 测试 ====================

if __name__ == "__main__":
    test_cases = [
        [3, 3, 8, 8],  # 有解
        [1, 1, 1, 1],  # 无解
        [1, 2, 3, 4],  # 有解
    ]

    for strategy in ["dfs", "bfs"]:
        print(f"\n=== 使用策略: {strategy} ===")
        solver = Point24Solver(strategy=strategy)
        for nums in test_cases:
            result = solver.solve(nums)
            print(f"{nums} -> {result}")
