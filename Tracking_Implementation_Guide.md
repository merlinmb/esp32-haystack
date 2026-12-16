# 🧭 Implementation Guide: Adding BLE Tracking to GPS Wigle Projects

This document outlines the exact steps required to integrate custom BLE tracking functionality into your existing GPS Wigle projects (`esp32_seeed_gps_wigle` and `m5stickc-plus2-gps-wigle`).

**Goal:** To add the ability to capture, monitor, and respond to low-level Bluetooth Low Energy (BLE) stack events (GAP/GATT) and manage the device's BLE address type, without altering the core GPS reading, data logging, or device base functions.

**Assumption:** The "tracking functionality" refers to the advanced BLE event handling and address management capabilities discussed in the recent codebase inspection, which requires registering raw event handlers.

---

## 🛠️ General Implementation Strategy (Applies to both projects)

The tracking logic must be implemented as an **additive layer** alongside your existing BLE initialization and communication code. Do not refactor or modify your core `setup()` or `loop()` functions that handle GPS reading or data transmission.

### 1. Structure and Isolation
*   **Do Not Touch:** Existing functions responsible for GPS reading (`readGpsData()`, etc.), data persistence, and primary communication protocols (e.g., standard HTTP/UDP reporting).
*   **Create New Components:** All tracking code (handlers, setup, polling logic) must reside in new, isolated files or functions. This ensures a clean separation of concerns.
*   **Goal:** When the device starts, it initializes its core GPS/Wi-Fi functionality, and *then* it initializes and registers the BLE tracking layer.

### 2. BLE Setup Integration
The key is to utilize the device's underlying BLE library's mechanism for setting custom handlers.

*   **Address Management:** Implement a function to check and potentially set the preferred BLE address type (Public, Random, etc.) to ensure compliance with the tracking requirement.
*   **Handler Registration:** Register the custom `RawEventHandler` functions for GAP and GATT-Client/Server events with the existing BLE stack interface.

---

## 📱 Project Specific Implementation Steps

### A. `E:\Development\Arduino\esp32_seeed_gps_wigle`

**Target File Location:** Primarily in `src/` or dedicated module files.

#### **Step 1: Define Custom Event Handlers (Tracking Logic)**
Create a new file (e.g., `BleTracker.h`/`BleTracker.cpp`) or a section in your primary BLE handling file.

*   **Interface Definition:** Define the `RawEventHandler` signature locally, if not already available in your library include paths:
    ```cpp
    // Example definition (Check your installed BLE library for the exact signature)
    using RawEventHandler = std::function<int(void *event, void *arg)>;
    ```
*   **Implement Handlers:** Implement the required logic functions:
    *   `int handleGapEvent(void *event, void *arg)`: This function will receive every raw GAP event from the stack. Use a `switch` statement on the event type to perform tracking actions (e.g., logging specific connection events, monitoring advertisement state changes).
    *   `int handleGattcEvent(void *event, void *arg)`: Implement logic for tracking client operations (e.g., a remote device attempting to read/write services).
    *   `int handleGattsEvent(void *event, void *arg)`: Implement logic for tracking server operations (e.g., monitoring incoming connection requests or service discovery).

#### **Step 2: Integrate Initialization**
Modify your existing `setup()` function to incorporate the tracking layer *after* the core GPS and primary BLE setup is complete.

*   **Address Configuration:** Call the BLE class method to set the desired address type (e.g., `BLE.setOwnAddressType(BTAddress::Random)`).
*   **Handler Registration:** Pass your new implementation functions to the stack:
    ```cpp
    // Example integration sequence
    BLE.setCustomGapHandler(handleGapEvent);
    BLE.setCustomGattcHandler(handleGattcEvent);
    BLE.setCustomGattsHandler(handleGattsEvent);
    ```

### B. `E:\Development\Arduino\m5stickc-plus2-gps-wigle`

**Target File Location:** Primarily in `src/` or dedicated module files.

The implementation steps are structurally identical to the Seeed project, but must be adapted to the specific libraries used by the M5StickC-Plus2.

#### **Step 1: Define Custom Event Handlers (Tracking Logic)**
Create a new module (e.g., `M5BleTracker.h`/`M5BleTracker.cpp`).

*   **Implementation:** Copy the structure defined in the Seeed project (Step A1), ensuring the function parameters and return types match the API provided by the M5Stack's specific ESP32 firmware/libraries.
    *   *Note:* If the M5Stack's exposed BLE API differs from the standard Espressif/Arduino BLE library, you may need to adjust the handler signature to fit the M5Stack's callback pattern.

#### **Step 2: Integrate Initialization**
Modify the M5StickC-Plus2's `setup()` function.

*   **Address Configuration:** Ensure the desired address type is configured using the M5Stack's compatible API.
*   **Handler Registration:** Call the equivalent API methods to attach your `M5BleTracker` functions to the existing BLE instance, ensuring these calls happen immediately after the BLE instance is created and before it is started for advertising/scanning.

---

## ✅ Success Criteria Checklist

*   [ ] Core GPS functionality remains untouched and operational.
*   [ ] New handler functions (`handleGapEvent`, etc.) exist and correctly accept the required raw stack event parameters.
*   [ ] The new tracking functions are registered with the existing BLE stack instance.
*   [ ] Device maintains proper BLE address type management (e.g., correctly using `RandomID` or `PublicID` as needed).