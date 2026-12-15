#!/usr/bin/env python3
"""
up_down.py - rise 1 m, hover, come back down, land.

PX4 stabilises the drone. This file decides where it should be, 20 times a
second. To write a new routine, edit routine() and nothing else.

  Simulation:  python3 up_down.py --ros-args -p auto_start:=true
  Real drone:  python3 up_down.py
               (then YOU arm and switch to Offboard from the transmitter)

Ctrl-C lands (a second Ctrl-C quits). Switching flight mode on the transmitter takes over immediately,
and this program quits without fighting you.
"""
import math
import sys
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import (QoSDurabilityPolicy, QoSHistoryPolicy, QoSProfile,
                       QoSReliabilityPolicy)
from rclpy.signals import SignalHandlerOptions
from px4_msgs.msg import (OffboardControlMode, TrajectorySetpoint,
                          VehicleCommand, VehicleLocalPosition, VehicleStatus)

# ---------------------------------------------------------------- your routine
TARGET_HEIGHT = 1.0   # m above the start point
SPEED = 0.3           # m/s, up and down
HOVER_TIME = 3.0      # s
HANDOFF_HEIGHT = 0.2  # m, below this PX4 does touchdown and motor cutoff


def routine(drone):
    """Each `yield` means "wait for the next tick" (1/20 s)."""
    drone.say('Climbing')
    while not drone.move_height_toward(TARGET_HEIGHT, SPEED):
        yield

    drone.say('Waiting to reach %.1f m' % TARGET_HEIGHT)
    while abs(drone.height() - TARGET_HEIGHT) > 0.15:
        yield

    drone.say('Hovering')
    end = drone.now() + HOVER_TIME
    while drone.now() < end:
        yield

    drone.say('Descending')
    while not drone.move_height_toward(HANDOFF_HEIGHT, SPEED):
        yield
    while drone.height() > HANDOFF_HEIGHT + 0.15:
        yield
    # Returning from here lands the drone.


# --------------------------------------------------------------- safety limits
MAX_HEIGHT = TARGET_HEIGHT + 1.0  # m
MAX_DRIFT = 1.5                   # m sideways
MAX_FLIGHT_TIME = 30.0            # s
STALE_AFTER = 0.5                 # s without position data

# -------------------------------------------------------------------- plumbing
RATE = 20.0  # Hz (PX4 needs more than 2 Hz to stay in Offboard)


def out_topic(name, msg_type):
    """PX4 1.16 adds a suffix to some topics, e.g. vehicle_status_v1."""
    version = getattr(msg_type, 'MESSAGE_VERSION', 0)
    return '/fmu/out/' + name + ('_v%d' % version if version else '')


class Drone(Node):
    def __init__(self):
        super().__init__('up_down')
        self.auto_start = self.declare_parameter('auto_start', False).value

        def qos(durability):
            return QoSProfile(reliability=QoSReliabilityPolicy.BEST_EFFORT,
                              durability=durability,
                              history=QoSHistoryPolicy.KEEP_LAST, depth=1)
        pub_qos = qos(QoSDurabilityPolicy.TRANSIENT_LOCAL)
        sub_qos = qos(QoSDurabilityPolicy.VOLATILE)

        self.mode_pub = self.create_publisher(
            OffboardControlMode, '/fmu/in/offboard_control_mode', pub_qos)
        self.setpoint_pub = self.create_publisher(
            TrajectorySetpoint, '/fmu/in/trajectory_setpoint', pub_qos)
        self.command_pub = self.create_publisher(
            VehicleCommand, '/fmu/in/vehicle_command', pub_qos)
        self.create_subscription(
            VehicleLocalPosition,
            out_topic('vehicle_local_position', VehicleLocalPosition),
            self.on_position, sub_qos)
        self.create_subscription(
            VehicleStatus, out_topic('vehicle_status', VehicleStatus),
            self.on_status, sub_qos)

        self.state = 'WAIT'   # WAIT -> READY -> FLY -> LAND -> DONE
        self.pos = None
        self.pos_time = 0.0
        self.status = None
        self.start = None     # (x, y, z, heading); z points DOWN in PX4
        self.target = 0.0     # commanded height above start, m
        self.steps = None
        self.since = self.now()
        self.last = {}
        self.exit_code = 0
        self.create_timer(1.0 / RATE, self.tick)

    # ---- helpers for routine()
    def now(self):
        return time.monotonic()

    def say(self, text):
        self.get_logger().info(text)

    def height(self):
        return self.start[2] - self.pos.z

    def move_height_toward(self, goal, speed):
        """Move the commanded height one small step. True once it gets there."""
        step = speed / RATE
        self.target += max(-step, min(step, goal - self.target))
        return abs(goal - self.target) < 1e-6

    # ---- data from PX4
    def on_position(self, msg):
        self.pos, self.pos_time = msg, self.now()

    def on_status(self, msg):
        self.status = msg

    def armed(self):
        return self.status.arming_state == VehicleStatus.ARMING_STATE_ARMED

    def in_mode(self, mode):
        return self.status.nav_state == mode

    def position_ok(self):
        p = self.pos
        return (p is not None and self.now() - self.pos_time < STALE_AFTER
                and p.xy_valid and p.z_valid and math.isfinite(p.heading))

    # ---- main loop
    def every(self, key, seconds):
        if self.now() - self.last.get(key, -1e9) < seconds:
            return False
        self.last[key] = self.now()
        return True

    def go(self, state):
        self.state, self.since = state, self.now()

    def tick(self):
        if self.state != 'DONE':
            getattr(self, 'tick_' + self.state.lower())()

    def tick_wait(self):
        if self.status is None or not self.position_ok():
            if self.every('log', 2.0):
                self.say('Waiting for PX4 %s' % (
                    'connection' if self.status is None else 'position lock'))
            return
        self.say('Position OK')
        self.go('READY')

    def tick_ready(self):
        """Stream "stay where you are" until we are armed and in Offboard."""
        if not self.position_ok():
            return self.go('WAIT')
        p = self.pos
        self.start = (p.x, p.y, p.z, p.heading)
        self.target = 0.0
        self.send_setpoint()
        offboard = self.in_mode(VehicleStatus.NAVIGATION_STATE_OFFBOARD)
        if offboard and self.armed():
            self.say('Offboard and armed: starting routine')
            self.steps = routine(self)
            return self.go('FLY')
        waited = self.now() - self.since
        if not self.auto_start:
            if self.every('log', 5.0):
                self.say('Ready. Arm and switch to Offboard on the transmitter')
            return
        if waited > 15.0:
            self.get_logger().error('PX4 refused to start. Check its console')
            return self.finish(1)
        if waited > 1.5 and self.every('cmd', 1.0):
            if not offboard:
                self.command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1.0, 6.0)
            else:
                self.command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM,
                             1.0)

    def tick_fly(self):
        if not self.armed():
            self.get_logger().error('Disarmed during the routine')
            return self.finish(1)
        if not self.in_mode(VehicleStatus.NAVIGATION_STATE_OFFBOARD):
            self.get_logger().warning('Mode changed: handing over control')
            return self.finish(1)
        problem = self.find_problem()
        if problem:
            self.get_logger().error(problem + ': landing')
            self.exit_code = 1
            return self.land()
        try:
            next(self.steps)
        except StopIteration:
            return self.land()
        self.send_setpoint()

    def find_problem(self):
        if not self.position_ok():
            return 'Lost position'
        if self.height() > MAX_HEIGHT:
            return 'Too high'
        if math.hypot(self.pos.x - self.start[0],
                      self.pos.y - self.start[1]) > MAX_DRIFT:
            return 'Drifted too far'
        if self.now() - self.since > MAX_FLIGHT_TIME:
            return 'Took too long'
        return None

    def land(self):
        self.say('Landing')
        self.go('LAND')
        self.tick_land()

    def tick_land(self):
        if not self.armed():
            self.say('Landed and disarmed')
            return self.finish(self.exit_code)
        if self.in_mode(VehicleStatus.NAVIGATION_STATE_AUTO_LAND):
            return
        if not self.in_mode(VehicleStatus.NAVIGATION_STATE_OFFBOARD):
            self.get_logger().warning('Mode changed: handing over control')
            return self.finish(1)
        # Hold still until PX4 accepts. If position is lost, stop streaming so
        # PX4's own Offboard-loss failsafe can act.
        if self.position_ok():
            self.send_setpoint()
        if self.every('land', 0.5):
            self.command(VehicleCommand.VEHICLE_CMD_NAV_LAND)

    def finish(self, code):
        self.exit_code = code
        self.go('DONE')

    # ---- messages to PX4
    def stamp(self):
        return self.get_clock().now().nanoseconds // 1000

    def send_setpoint(self):
        mode = OffboardControlMode()
        mode.timestamp = self.stamp()
        mode.position = True
        self.mode_pub.publish(mode)

        nan = float('nan')
        x, y, z, heading = self.start
        sp = TrajectorySetpoint()
        sp.timestamp = self.stamp()
        sp.position = [x, y, z - self.target]  # minus, because z points down
        sp.velocity = [nan, nan, nan]          # NaN = let PX4 decide
        sp.acceleration = [nan, nan, nan]
        sp.jerk = [nan, nan, nan]
        sp.yaw = heading
        sp.yawspeed = nan
        self.setpoint_pub.publish(sp)

    def command(self, command, param1=0.0, param2=0.0):
        nan = float('nan')
        msg = VehicleCommand()
        msg.timestamp = self.stamp()
        msg.command = command
        msg.param1, msg.param2 = param1, param2
        if command == VehicleCommand.VEHICLE_CMD_NAV_LAND:
            # NaN = land right here, keep the current heading
            msg.param4 = msg.param7 = nan
            msg.param5 = msg.param6 = nan
        msg.target_system = msg.target_component = 1
        msg.source_system = msg.source_component = 1
        msg.from_external = True
        self.command_pub.publish(msg)


def main():
    # Handle Ctrl-C ourselves so there is time to land first.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    drone = Drone()
    while drone.state != 'DONE':
        try:
            rclpy.spin_once(drone, timeout_sec=0.1)
        except KeyboardInterrupt:
            if drone.state == 'FLY':
                drone.exit_code = 1
                drone.land()
            else:  # not flying yet, or a second Ctrl-C while landing
                drone.finish(1)
    code = drone.exit_code
    drone.destroy_node()
    rclpy.shutdown()
    sys.exit(code)


if __name__ == '__main__':
    main()
