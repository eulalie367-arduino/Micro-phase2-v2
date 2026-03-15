# Project Acropolis: Implementation Plan

This document outlines the phased implementation plan for Project Acropolis.

### Phase 0: Foundation & Setup (1-2 Weeks)

*   [ ] Procure all hardware listed in `BOM.md`.
*   [ ] Set up the development laptop with all tools specified in `DEVELOPMENT.md`.
*   [ ] Establish the physical network layout as defined in `NETWORK.md`.
*   [ ] Flash all ESP32s with the initial "Factory Firmware."
*   [ ] Register the public keys from all ATECC608B chips in a simple database (e.g., a JSON file or SQLite DB).

### Phase 1: Core Services & Data Bus (1 Week)

*   [ ] Deploy the NATS server with the MQTT bridge enabled on the NVIDIA Jetson using Docker.
*   [ ] Develop the initial `auth-service`. It should be able to validate a signed message from an ESP32 and issue a JWT.
*   [ ] Develop the initial `provisioning-service`. It should accept a valid JWT and return a static, hardcoded configuration.
*   [ ] Test that an ESP32 can complete the full authentication and provisioning loop.

### Phase 2: Web Interface & Basic Control (1 Week)

*   [ ] Deploy a basic web server (e.g., Flask, FastAPI) on the Orange Pi.
*   [ ] Create a simple web interface that can display messages from the NATS bus.
*   [ ] Implement a basic API endpoint on the web server that can publish a command to the NATS bus (e.g., "turn on LED").
*   [ ] Update the ESP32 operational firmware to handle the received command.

### Phase 3: Inference Integration (2 Weeks)

*   [ ] Set up the dedicated Inference Cluster node with the Google Coral accelerators.
*   [ ] Develop the `coral-inference-service` that listens for image data on a NATS subject and publishes results.
*   [ ] Develop a camera-enabled ESP32 to publish an image stream to the NATS bus.
*   [ ] Integrate the Jetson's `heavy-inference-service` to perform a parallel, more complex inference on the same image stream.
*   [ ] Display both inference results on the web dashboard.

### Phase 4: Reinforcement Learning Loop (2-3 Weeks)

*   [ ] Develop the `orchestrator-service` on the Jetson.
*   [ ] Define a simple RL environment (e.g., "move arm to touch red block").
*   [ ] Implement the core RL loop:
    *   Orchestrator observes state (from inference results).
    *   Orchestrator decides on an action and publishes a command.
    *   An actuator ESP32 performs the action.
    *   A sensor ESP32 reports the new state (the "reward").
    *   The orchestrator sends this experience (state, action, reward, new_state) to the training service.
*   [ ] Develop the `training-service` that consumes experiences and updates the model policy.

### Phase 5: Deployment & Hardening (Ongoing)

*   [ ] Create Dockerfiles for all backend services.
*   [ ] Set up a Git repository and a CI/CD pipeline (e.g., GitHub Actions) to auto-build ARM64 container images.
*   [ ] Implement persistent storage for all services.
*   [ ] Conduct security reviews and harden all network-exposed endpoints.
