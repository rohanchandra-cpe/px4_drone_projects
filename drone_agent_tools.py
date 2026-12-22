from langchain.agents import tool
from up_down import Drone

@tool
def read_imu() -> dict:
    return {}

@tool 
def go_up() -> dict:
    return {}