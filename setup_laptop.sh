#!/usr/bin/env bash
# Builds the PX4 simulation setup on Ubuntu 24.04. Safe to rerun:
# anything already present is skipped.
#
# Needs ROS 2 Jazzy installed first (ros-jazzy-ros-base, ros-dev-tools).
set -euo pipefail

PX4_VERSION=v1.16.0          # must match the drone's firmware
MSGS_BRANCH=release/1.16     # must match PX4_VERSION
AGENT_VERSION=v2.4.3
ROOT="$HOME/px4"

if [ ! -f /opt/ros/jazzy/setup.bash ]; then
  echo "Install ROS 2 Jazzy first: https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html"
  exit 1
fi

mkdir -p "$ROOT"
cd "$ROOT"

# 1. PX4 (simulated flight controller) and Gazebo
if [ ! -d PX4-Autopilot ]; then
  git clone -b "$PX4_VERSION" --recursive https://github.com/PX4/PX4-Autopilot.git
  bash PX4-Autopilot/Tools/setup/ubuntu.sh
  echo ">>> PX4 dependencies installed. Reboot, then rerun this script."
  exit 0
fi

# 2. PX4 message definitions for ROS 2
mkdir -p px4_ws/src
if [ ! -d px4_ws/src/px4_msgs ]; then
  git clone -b "$MSGS_BRANCH" https://github.com/PX4/px4_msgs.git px4_ws/src/px4_msgs
fi
set +u                         # ROS setup scripts use unset variables
source /opt/ros/jazzy/setup.bash
set -u
(cd px4_ws && colcon build)

# 3. XRCE-DDS Agent (built in a temp folder, installed to /usr/local/bin)
if ! command -v MicroXRCEAgent >/dev/null; then
  tmp=$(mktemp -d)
  git clone -b "$AGENT_VERSION" https://github.com/eProsima/Micro-XRCE-DDS-Agent.git "$tmp/agent"
  cmake -S "$tmp/agent" -B "$tmp/agent/build"
  make -C "$tmp/agent/build" -j"$(nproc)"
  sudo make -C "$tmp/agent/build" install
  sudo ldconfig
  rm -rf "$tmp"
fi

# 4. Terminal settings
add_line() { grep -qxF "$1" ~/.bashrc || echo "$1" >> ~/.bashrc; }
add_line "source /opt/ros/jazzy/setup.bash"   # loads ROS even if the workspace is missing
add_line "source $ROOT/px4_ws/install/setup.bash"
add_line "export ROS_DOMAIN_ID=42"   # keeps the sim off the real drone's network

echo ">>> Done. Open a new terminal to pick up the settings."
