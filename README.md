# px4_drone_projects

Flight routines for my X500 (Pixhawk 6C running PX4 v1.16.0, Raspberry Pi 5),
tested in Gazebo before flying.

PX4 keeps the drone stable. These scripts decide where it goes, over ROS 2.

## Layout

```
~/git/px4_drone_projects/                 this repo: the only thing to back up
├── up_down.py               rise 1 m, hover, land
├── setup_laptop.sh          rebuilds everything under ~/px4
└── README.md

~/px4/                       created by setup_laptop.sh, safe to delete
├── PX4-Autopilot/           PX4 v1.16.0 + Gazebo (simulator)
└── px4_ws/src/px4_msgs/     PX4 messages for ROS 2
```

The XRCE-DDS Agent, which connects PX4 to ROS 2, is installed to
`/usr/local/bin/MicroXRCEAgent`.

## Laptop setup (Ubuntu 24.04)

1. Install ROS 2 Jazzy (`ros-jazzy-ros-base`, `ros-dev-tools`):
   https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html
2. Clone this repo and run the setup script:
   ```bash
   git clone <this repo> ~/git/px4_drone_projects
   bash ~/git/px4_drone_projects/setup_laptop.sh
   ```
   On a fresh machine it stops after installing PX4's dependencies. Reboot and
   run it again.
3. Open a new terminal and check that `echo $ROS_DISTRO` prints `jazzy`.

The script adds these lines to `~/.bashrc`:

```bash
source /opt/ros/jazzy/setup.bash
source ~/px4/px4_ws/install/setup.bash
export ROS_DOMAIN_ID=42
```

PX4 and message versions are set at the top of `setup_laptop.sh`. They must
match the drone's firmware.

## Workflow

### 1. Write a routine

Copy `up_down.py` and edit only `routine()`. The safety limits, Ctrl-C
landing and PX4 communication come with it.

### 2. Test in simulation

Use three terminals:

```bash
# 1. Simulator (wait for the pxh> prompt)
cd ~/px4/PX4-Autopilot && PX4_PARAM_NAV_DLL_ACT=0 make px4_sitl gz_x500

# 2. Agent
MicroXRCEAgent udp4 -p 8888

# 3. Routine
python3 ~/git/px4_drone_projects/my_routine.py --ros-args -p auto_start:=true
```

To iterate, edit the file and rerun terminal 3. Restart terminal 1 if the
simulated drone ends up somewhere strange.

Before flying for real, also test:
- Ctrl-C mid-flight (it should land)
- The height, drift and time limits

### 3. Commit

```bash
git add . && git commit -m "Describe the routine" && git push
```

### 4. Fly on the drone

1. On the Pi, get the latest code (`git clone` once, then `git pull`).
   The container sees it at `/root/git/px4_drone_projects`.
2. Power the Pi, power cycle the Pixhawk, then `docker exec -it px4_humble bash`.
3. Run the routine **without** `auto_start`:
   ```bash
   python3 /root/git/px4_drone_projects/my_routine.py
   ```
4. Arm and switch to Offboard on the transmitter. The routine starts then.
   Switching modes or the kill switch takes over at any time.

Before the first real flight:
- Offboard is assigned to a switch on the transmitter.
- Arming with the throttle down does not spin the motors up (props off).
- The kill switch works.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `No module named rclpy` | ROS not loaded: `source /opt/ros/jazzy/setup.bash`, or use `/usr/bin/python3` |
| `No module named px4_msgs` | Workspace not built or not loaded: rebuild `~/px4/px4_ws` |
| `Could not find ament_cmake` during `colcon build` | Run `source /opt/ros/jazzy/setup.bash` first |
| Stuck on "Waiting for PX4 connection" | Simulator and script on different `ROS_DOMAIN_ID`s (PX4 reads it only at startup: restart the simulator), or PX4 version doesn't match px4_msgs (check `ros2 topic list`: 1.16 uses `vehicle_status_v1`) |
| Agent never says `session established` | Agent running inside Docker Desktop, whose network is separate. Run it on the laptop |

## Rules

- Laptop uses `ROS_DOMAIN_ID=42`; the Pi stays on 0. The simulator can't
  send commands to the real drone.
- Never run with `auto_start` on the real drone.
- Don't wait for `heading_good_for_control` before takeoff: with a compass,
  PX4 sets it only after takeoff.
