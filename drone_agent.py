from langchain_ollama import ChatOllama
from rosa import ROSA, RobotSystemPrompts

from drone_agent_tools import (
    read_imu
)

# Configure the LLM
llm = ChatOllama(
    model="llama3.2",
    temperature=0,
    base_url="http://localhost:11434",  # Ollama on host
    verbose=True,  # print the ReAct trace (Thought/Action/Observation)
)

# define the system prompt for the agent
prompts = RobotSystemPrompts(
    embodiment_and_persona=(
        "You are a Holybro X500 V2 drone, running in a Gazebo simulation. "
        "You are being controlled via offboard control procedures. "
        "Never exceed 5.0 m/s. "
        "If you are unsure about safety, call emergency_stop"
    )
)

# Create the agent 
agent = ROSA(
    ros_version=2,
    llm=llm,
    tools=[
        read_imu,
    ],
    prompts=prompts,
)

# Create an infinite loop that accepts prompts
while True:
    prompt = input(">: ")
    if prompt == "exit":
        break
    response = agent.invoke(prompt)
    print(response)