import re
from typing import List, Dict, Any, Tuple


# ==========================
# Memory 结构
# ==========================

class MemoryItem:
    def __init__(self, m_type: str, content: str, meta: Dict[str, Any] = None):
        self.type = m_type
        self.content = content
        self.meta = meta or {}

    def __repr__(self):
        return f"<MemoryItem type={self.type} content={self.content!r}>"


class MemoryModule:
    def __init__(self):
        self.memories: List[MemoryItem] = []

    def add_memory(self, memory: MemoryItem):
        # 简单去重
        for m in self.memories:
            if m.type == memory.type and m.content == memory.content:
                return
        self.memories.append(memory)

    def maybe_add_from_user_input(self, user_input: str):
        """
        从用户输入里“顺便”抽取记忆：
        - 我叫X / 我的名字是X
        - 我喜欢X / 我爱吃X
        - 我在做X / 我现在在研究X
        """
        m = re.search(r"(我叫|我的名字是)([^，。\.！!？?\s]+)", user_input)
        if m:
            name = m.group(2).strip()
            self.add_memory(MemoryItem("profile", f"用户名字是{name}"))

        m = re.search(r"(我喜欢|我爱吃)([^，。\.！!？?\s]+)", user_input)
        if m:
            like = m.group(2).strip()
            self.add_memory(MemoryItem("preference", f"用户喜欢{like}"))

        m = re.search(r"(我在做|我现在在研究)([^，。\.！!？?\s]+)", user_input)
        if m:
            topic = m.group(2).strip()
            self.add_memory(MemoryItem("topic", f"用户当前在做/研究：{topic}"))

    def retrieve(self, query: str, top_k: int = 3) -> List[MemoryItem]:
        """
        非常简化的记忆读取：
        - 如果用户提到“名字/喜欢/项目/研究”等，就返回最近的一些记忆
        """
        trigger_words = ["名字", "喜欢", "上次说", "之前提到", "项目", "研究"]
        if any(w in query for w in trigger_words):
            return self.memories[-top_k:]
        return []


# ==========================
# 搜索工具（修正版）
# ==========================

class SimpleSearchTool:
    def __init__(self):
        # 这里可以改成加载本地文件，本 demo 先写死
        self.documents = [
            {
                "title": "Python 基础",
                "content": "Python 是一种广泛使用的高级编程语言，支持多种编程范式。"
            },
            {
                "title": "机器学习简介",
                "content": "机器学习是一门通过数据训练模型的学科，常见算法包括线性回归、决策树和神经网络等。"
            },
            {
                "title": "大模型 Agent 概念",
                "content": "大模型 Agent 具有工具调用、记忆和规划能力，常用于构建复杂智能系统。"
            },
        ]

    @staticmethod
    def extract_keywords(query: str) -> List[str]:
        """
        针对中文问句做一个非常简单的“关键词抽取”：
        1. 特判模式：什么是X？ → 取 X 作为关键词
        2. 去掉中文标点和空白
        3. 按空格分段（为兼容英文）
        """
        # 1. 处理“什么是X”这种形式
        m = re.search(r"什么是(.+)", query)
        if m:
            core = m.group(1)
        else:
            core = query

        # 2. 去掉常见标点
        core = re.sub(r"[，。、\.！？!？\?]", " ", core)

        # 3. 按空格再切一刀（兼容中英混排）
        chunks = [c.strip() for c in core.split() if c.strip()]

        # 如果什么也没抽到，就用原始 query 去掉标点
        if not chunks:
            q = re.sub(r"[，。、\.！？!？\?]", "", query).strip()
            if q:
                chunks = [q]

        return chunks

    def search(self, query: str, top_k: int = 2) -> List[Dict[str, str]]:
        """
        简单打分：按关键词是否出现在标题/内容中计数。
        支持中文关键词（如：机器学习、大模型等）。
        """
        query_terms = self.extract_keywords(query)
        # print("DEBUG keywords:", query_terms)  # 如需调试可打开

        scores: List[Tuple[int, Dict[str, str]]] = []

        for doc in self.documents:
            score = 0
            for term in query_terms:
                if term and (term in doc["title"] or term in doc["content"]):
                    score += 1
            scores.append((score, doc))

        scores.sort(key=lambda x: x[0], reverse=True)
        results = [doc for s, doc in scores if s > 0][:top_k]
        return results


# ==========================
# Agent
# ==========================

class SimpleDialogAgent:
    def __init__(self):
        self.memory = MemoryModule()
        self.search_tool = SimpleSearchTool()
        self.history: List[Dict[str, str]] = []
        self.max_history_turns = 3

    def should_use_search(self, user_input: str) -> bool:
        """
        粗糙的启发式规则：
        - 包含“搜索 / 查一下 / 是什么 / 是谁”
        - 或出现问号（中文/英文），且长度>4
        """
        trigger_keywords = ["搜索", "查一下", "查一查", "是什么", "是谁"]
        if any(k in user_input for k in trigger_keywords):
            return True
        if "?" in user_input or "？" in user_input:
            return len(user_input) > 4
        return False

    def _fake_llm_generate(
        self,
        user_input: str,
        context: List[Dict[str, str]],
        memories: List[MemoryItem],
        search_results: List[Dict[str, str]]
    ) -> str:
        """
        这里依然是“伪 LLM”，用于演示 context + memory + search 如何注入。
        实际项目可以换成真实 LLM。
        """
        reply_parts = []

        # 1. 最近上下文
        if context:
            last_user_msgs = [
                h["content"] for h in reversed(context)
                if h["role"] == "user"
            ][:2]
            if last_user_msgs:
                reply_parts.append("我记得我们刚才聊到：")
                reply_parts.append(" / ".join(last_user_msgs))

        # 2. 相关记忆
        if memories:
            reply_parts.append("\n根据我记得的你的信息：")
            for m in memories:
                reply_parts.append(f"- {m.content}")

        # 3. 搜索结果
        if search_results:
            reply_parts.append("\n我查到以下资料：")
            for doc in search_results:
                reply_parts.append(f"【{doc['title']}】{doc['content']}")

        # 4. 当前问题的回应
        reply_parts.append("\n我的回复：")
        reply_parts.append(f"你刚才问：{user_input}")
        reply_parts.append("这是一个值得深入讨论的话题，如果你愿意我们可以继续展开细聊。")

        return "\n".join(reply_parts)

    def generate_reply(self, user_input: str) -> str:
        # 1. 对话历史记录
        self.history.append({"role": "user", "content": user_input})

        # 2. 从当前输入中抽取记忆
        self.memory.maybe_add_from_user_input(user_input)

        # 3. 最近 N 轮上下文
        context = self.history[-2 * self.max_history_turns:]

        # 4. 读 Memory
        related_memories = self.memory.retrieve(user_input)

        # 5. 判断是否调用搜索
        search_results: List[Dict[str, str]] = []
        if self.should_use_search(user_input):
            search_results = self.search_tool.search(user_input)

        # 6. 生成回复
        reply = self._fake_llm_generate(
            user_input=user_input,
            context=context,
            memories=related_memories,
            search_results=search_results
        )

        # 7. 加入历史
        self.history.append({"role": "assistant", "content": reply})

        return reply
