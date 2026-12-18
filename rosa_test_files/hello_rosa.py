from langchain_ollama import ChatOllama
from rosa import ROSA

# 1. Configure the LLM — reaches Ollama on the host via Docker networking
llm = ChatOllama(
    model="llama3.2",       # must match a model you've pulled in the Ollama guide
    temperature=0,            # deterministic output for reproducibility
    base_url="http://localhost:11434",  # NOT localhost!
)

# 2. Create the ROSA agent (no custom tools yet)
agent = ROSA(ros_version=2, llm=llm)

# 3. Send a natural language command
response = agent.invoke("List all active ROS 2 topics.")
print(response)