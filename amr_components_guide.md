# Industrial AMR Hardware Components Guide

This guide details the components required to build an industrial-grade **Autonomous Mobile Robot (AMR)** using the **Raspberry Pi 5** as the high-level computing unit. 

---

## System Architecture Overview

An industrial AMR separates high-level processing (mapping, navigation, path planning) from low-level, real-time control (motor speed PID loops, sensor polling, safety interrupts).

```mermaid
graph TD
    subgraph Power System
        Battery["24V LiFePO4 Battery Pack"] --> BMS["Battery Management System"]
        BMS --> PDB["Power Distribution Board"]
        PDB --> |24V Direct| MotorDriver["High-Current Motor Driver"]
        PDB --> |12V Step-Down| Sensors["LiDAR & Cameras"]
        PDB --> |5V/5A Step-Down| RPi5["Raspberry Pi 5 (ROS 2 Humble/Jazzy)"]
    end

    subgraph High-Level Control (Computing)
        RPi5 <--> |USB / Serial| MCU["Microcontroller (Teensy 4.1 / ESP32)"]
        LiDAR["2D/3D LiDAR (USB)"] --> |Scan Data| RPi5
        DepthCam["Depth Camera (USB 3.0)"] --> |Point Cloud| RPi5
    end

    subgraph Low-Level Control (Real-Time)
        MCU --> |Control Signals: PWM/DIR or CAN| MotorDriver
        MotorDriver --> |Drive Current| Motors["BLDC/DC Gear Motors"]
        Motors --> |Ticks| Encoders["Quadrature Encoders"] --> MCU
        IMU["IMU (BNO055 / WT901)"] --> |I2C/SPI| MCU
        EStop["Physical E-Stop Button"] --> |Hardware Kill| SafetyRelay["Safety Relay / Contactor"]
        SafetyRelay --> |Cut Motor Power| MotorDriver
    end
```

---

## Component Checklist & Selection Guide

### 1. Low-Level Controller (Nervous System)
The Raspberry Pi runs a non-real-time Linux OS. You need a dedicated microcontroller to read high-frequency encoder signals and run the motor PID loops.

*   **Microcontroller (MCU):** **Teensy 4.1** (Recommended) or **ESP32**. 
    *   *Why Teensy:* Excellent hardware encoder timers, extremely fast (600MHz), and fully supports **micro-ROS** natively.
*   **Communication protocol:** USB-to-Serial or CAN Bus.

---

### 2. Locomotion & Drive System (Muscle)
Industrial robots carry payload, so they require robust motors with precise feedback.

| Component | Recommendation | Specification Notes |
| :--- | :--- | :--- |
| **Motors** | **Brushless DC (BLDC) Gear Motors** or **Heavy-Duty Brushed DC Motors** | 24V, 50W to 150W per motor depending on payload. Integrated planetary gearboxes (e.g., 20:1 to 50:1 reduction) for high torque. |
| **Encoders** | **Quadrature Encoders** (Optical or Magnetic) | Built into the motor shaft. Aim for at least 1000+ pulses per revolution (PPR) after gearbox reduction for precise odometry. |
| **Motor Driver** | **Roboteq (SBL2360)**, **Sabertooth (2x32)**, or **Cytron SmartDrive** | Must support 24V and continuous current rating of your motors (usually 10A-30A peak). Closed-loop velocity mode support is a huge plus. |
| **Wheels & Casters** | **Heavy-Duty Rubber Wheels** (Drive) + **Industrial Casters** (Support) | Solid polyurethane or rubber wheels to prevent slipping (slip breaks odometry). Heavy-duty swivel casters for stability. |

---

### 3. Perception & Navigation Sensors (Eyes & Orientation)
For mapping (SLAM) and obstacle avoidance.

*   **LiDAR (2D or 3D):**
    *   *Development:* **RPLIDAR S2 / S3** (TOA-based, works outdoors, 30m range).
    *   *Industrial Safety:* **SICK TiM561** or **Hokuyo URG-04LX** (safety-certified laser scanners are required for true industrial compliance).
*   **Depth Camera (RGB-D):**
    *   **Intel RealSense D435i** or **Orbbec Astra 2**. Used for 3D obstacle avoidance (detecting low obstacles, hanging pipes, or table legs that a 2D LiDAR misses).
*   **Inertial Measurement Unit (IMU):**
    *   **BNO055** or **WT901**. Must have 9 degrees of freedom (9-DoF) with built-in sensor fusion. Crucial for keeping the robot's heading accurate when wheels slip.

---

### 4. Power & Battery Management (Heart)
Raspberry Pi 5 is highly sensitive to voltage drops and requires a stable 5V/5A power supply. Motors require isolated high-current lines.

*   **Battery Pack:** **24V LiFePO4 (Lithium Iron Phosphate)** or **Li-Ion battery pack (20Ah to 40Ah)**. LiFePO4 is safer and lasts for thousands of charge cycles.
*   **Battery Management System (BMS):** A smart BMS with CAN or Bluetooth communication to report battery charge status (State of Charge - SoC) to ROS 2.
*   **Power Distribution Board (PDB):** 
    *   Dedicated **24V-to-5V/5A DC-DC Buck Converter** with USB-PD output for the Raspberry Pi 5.
    *   Dedicated **24V-to-12V DC-DC Buck Converter** for sensors (LiDAR, cameras).
*   **Isolation:** Optocouplers or isolated drivers to prevent motor electrical noise from resetting the Raspberry Pi.

---

### 5. Safety Systems (Critical for Industry)
An industrial robot must be safe to work around humans.

*   **Emergency Stop (E-Stop) Button:** A physical, latching, red mushroom-head E-Stop. It should be wired to physically cut power to the motors/motor drivers immediately via a **Contactor** or **Safety Relay** (e.g., Pilz relay), bypassing the Raspberry Pi entirely for safety.
*   **Tactile Safety Bumper:** A physical pressure-sensitive bumper strip around the robot chassis wired to the microcontroller's hardware interrupt pins to trigger an instant motor stop on collision.
*   **Signalling Light/Tower:** An RGB LED tower or status light (Green: idle, Yellow: moving, Red: E-Stop/Error) and a buzzer for audible warning when turning or reversing.

---

### 6. Chassis & Mechanical Structure
*   **Frame:** **2020 or 2040 Aluminum Extrusions** (T-Slot/V-Slot). Easy to mount sensors, battery boxes, and adjust computer trays.
*   **Chassis Plate:** 3mm to 5mm Aluminum or steel plate base to hold heavy batteries and motors.
*   **Couplers & Mounts:** Rigid motor brackets and solid shaft couplers.

---

## Suggested Bill of Materials (BOM) for a Mid-Sized AMR (approx. 30kg-50kg payload)

1. **High-Level Brain:** Raspberry Pi 5 (8GB or 16GB) + Active Cooler.
2. **Low-Level Brain:** Teensy 4.1 + micro-USB cable.
3. **Locomotion:** 2x 24V BLDC Motors with Encoders (e.g., Leadshine or custom planetary gear motors).
4. **Motor Driver:** Cytron SmartDriveDuo MDS40A (dual-channel 40A driver).
5. **Navigation:** RPLIDAR S2 + Intel RealSense D435i.
6. **Orientation:** BNO055 IMU.
7. **Power:** 24V 20Ah LiFePO4 battery pack + 24V-to-5V/5A buck converter (USB-C PD) + 24V-to-12V buck converter.
8. **Chassis:** 2020 Aluminum Extrusions, 2x 6-inch rubber drive wheels, 2x heavy-duty caster wheels.
9. **Safety:** 1x Latching E-stop button + 1x 24V DC Contactor/Relay.
