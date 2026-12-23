import math
import threading
import time

import rclpy
from langchain.agents import tool
from rclpy.executors import SingleThreadedExecutor
from rclpy.signals import SignalHandlerOptions


from up_down import Drone

class AgentDrone(Drone):
    def __init__(self):
        if not rclpy.ok():
            rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
        super().__init__(node_name="rosa_drone")
        self._waited = False
        self.executor_ = SingleThreadedExecutor()
        self.executor_.add_node(self)
        self.thread = threading.Thread(target=self.executor_.spin, daemon=True)
        self.thread.start()

    def ready(self, timeout=5.0):
        if self.status is None or not self.position_ok():
            return False
        return True

    def close(self):
        self.stop()
        self.executor_.shutdown()
        self.thread.join(timeout=2.0)
        self.destroy_node()
        rclpy.try_shutdown()

_drone = None

def get_drone():
    global _drone
    if _drone is None:
        _drone = AgentDrone()
    return _drone

def close_drone():
    global _drone
    if _drone is not None:
        _drone.close()
        _drone = None


# ===== ROSA tools =====

@tool 
def arm_drone() -> str:
    # send a message that the drone needs to be armed
    # arm the drone
    return

@tool 
def disarm_drone() -> str:
    return 


@tool 
def stop_drone() -> str:
    get_drone.land()
    return "Stop command sent. Drone is disarming and landing. "