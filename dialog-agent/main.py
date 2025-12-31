from agent import SimpleDialogAgent

def main():
    agent = SimpleDialogAgent()
    print("通用对话 Agent 已启动，输入 exit 退出。\n")

    while True:
        user_input = input("你: ").strip()
        
        if user_input.lower() in ["exit", "quit"]:
            print("Agent: 下次再聊。")
            break
        
        reply = agent.generate_reply(user_input)
        print("\nAgent:\n" + reply + "\n")


if __name__ == "__main__":
    main()
