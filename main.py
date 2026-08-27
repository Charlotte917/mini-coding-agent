from agent import CodingAgent


def main():
    agent = CodingAgent()

    task = input("请输入代码任务：")

    agent.run(task)


if __name__ == "__main__":
    main()
