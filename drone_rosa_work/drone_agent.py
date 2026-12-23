import os

from langchain_ollama import ChatOllama
from rosa import ROSA, RobotSystemPrompts

import drone_agent_tools

OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")


def build_agent():
    llm = ChatOllama(model=OLLAMA_MODEL, temperature=0, num_ctx=16384, base_url=OLLAMA_URL)
    prompts = RobotSystemPrompts(
        embodiment_and_persona=(
            "You control a HolyBro X500 V2 drone, simulated in Gazebo. ",
            "QGroundControl is used in conjunction with the Gazebo environment. ")
    )
    return ROSA(ros_version=2, llm=llm,
                tools=[drone_agent_tools.arm_drone, drone_agent_tools.get_drone, drone_agent_tools.close_drone],
                prompts=prompts, verbose=True, streaming=False,
                accumulate_chat_history=False, max_iterations=10)


def main():
    drone_agent_tools.get_drone()
    agent = build_agent()
    print(f"Odometry drone agent ready (model: {OLLAMA_MODEL}). Type 'quit' to exit.")
    try:
        while True:
            try:
                request = input("You> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if request.lower() in ("quit", "exit"):
                break
            if request:
                try:
                    print(f"ROSA> {agent.invoke(request)}")
                except KeyboardInterrupt:
                    drone_agent_tools.get_drone().stop()
                    print("\nInterrupted. The drone was stopped.")
    finally:
        drone_agent_tools.close_drone()


if __name__ == "__main__":
    main()