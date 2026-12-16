# Changelog

## 2026.12.02

- Refresh the printer list after a draft save reports an unavailable printer and retry when the same printer has returned.
- Allow switching away from an unavailable printer. Offer to carry unsaved text into the selected printer's editor. Keep the current editor open if the new printer cannot be loaded.

Update the integration through the Marketplace or HACS, restart Home Assistant and reload the dashboard.

## 2026.12.01

- Mark history entries as failed when the configured print action is unavailable. Keep the printer's error message when an action rejects a print job.
- Report whether the ESP32 queued or rejected a print job through both ESPHome print actions.
- Validate with ESPHome 2026.11.3 and use a valid synthetic API key in tests. Document installation through the Home Assistant Marketplace.
- Adopt calendar releases in `YYYY.MM.xx` format, starting at `01` each month.

Update the integration through the Marketplace or HACS and restart Home Assistant. To receive queue confirmations, compile and upload the ESPHome firmware from `v2026.12.01`.

## 0.11.0

- Share one private history across all printers for each authenticated Home Assistant user.
- Import existing printer histories on first startup and retain the newest 200 entries per user. This replaces the individual printer history limits.
- Reprint from the shared history on the currently selected printer. Drafts are still saved per printer and user.

Update through HACS, restart Home Assistant and reload the dashboard.

## 0.10.0

- Add a three-way cutter setting in Home Assistant: Full Cut, Partial Cut or Off. Existing Boolean cutter settings migrate to Full Cut or Off without rewriting stored entries.
- Keep the existing ESPHome `print_markdown` action and add `print_markdown_mode` for explicit full/partial/off commands. The integration prefers the new action when the updated firmware is available and remains compatible with older firmware.
- Add optional DTR hardware flow control with configurable GPIO and ready-level polarity. It is disabled by default; existing three-wire installations keep their previous behavior.
- Make DTR-controlled transmission follow the configured UART baud rate while retaining the conservative 800-byte/s limit when DTR is disabled.
- Document the electrical requirements, GPIO36 example, baud-rate matching and commissioning sequence.

Update the integration through HACS, restart Home Assistant, and compile/upload the v0.10.0 ESPHome firmware to use Partial Cut or DTR. The printer and ESPHome baud rates must match. Do not connect DTR directly unless its signal is safe for the ESP32 input.

## 0.9.0

- Remember the last printer selected in the card separately for every authenticated Home Assistant user.
- Restore that selection across browsers and sessions while retaining the card's configured start printer as a fallback for users without a personal choice.
- Keep multiple printers isolated as separate integration entries with independent drafts, history, settings and print actions.
- Ignore stale preferences for removed printers and fall back safely without redirecting an explicitly unavailable configured printer.

Update through HACS, restart Home Assistant and reload the dashboard. No ESPHome firmware update is required for this release. Existing integration entries, private drafts, history and card configuration remain compatible.

## 0.8.2

- Expose Wi-Fi credential substitutions in the shared device template, so users can map `wifi_ssid` and `wifi_password` to their own secret names, like API and OTA credentials.
- Keep existing Wi-Fi configurations using the standard secret names working. Ethernet installations need no Wi-Fi secrets when the template's credential lines remain commented out.
- Add an ESP32 restart button and an ESPHome version diagnostic sensor for both network types.
- Add a Wi-Fi signal diagnostic sensor in dBm, updated every 60 seconds, only for Wi-Fi configurations.
- Validate custom-only secret names, legacy credentials and the new diagnostic entities without changing printer actions or private storage.

For pinned configurations, set `thermal_printer_ref: v0.8.2`. Compile and upload the ESPHome firmware to obtain the new device entities; a HACS update alone does not change ESP firmware. Preserve your device name, UART wiring, network settings and secrets. No real device is flashed by this release workflow.

## 0.8.1

- Remove the redundant EP-382C device template and its redirect-only test. Both models use `thermal-printer.yaml`; select `printer_model: ep-382c` for the 80 mm printer.
- Update the documentation and migration instructions. Older imports of the removed template at `@main` must switch to the shared template. Printer packages and historical releases remain available.

## 0.8.0

- Use one complete `thermal-printer.yaml` with a grouped settings block for both printer models, board hardware, network, addresses, UART, API/OTA, hotspot and web interface.
- Select the model via `printer_model`; select Ethernet/Wi-Fi and DHCP/static IP independently. Include DNS and a temporary upload address for IP changes.
- Use one Git reference for packages and driver. Dashboard import retains the complete settings block.
- Add optional Wi-Fi fallback AP/captive portal and local web server, preserving the features used by existing standalone configurations.
- Keep old package entry points and legacy Ethernet static-IP settings compatible. The old EP-382C template becomes a redirect to the shared template.
- Validate all eight model/network/address combinations, optional features and invalid inputs; compile all eight variants in CI.

Existing devices are not flashed by HACS. Preserve the real UART pins, device name and local secrets when replacing an older standalone YAML. The new external component replaces manual header inclusion, driver construction and interval servicing. No physical device was available for commissioning.

## 0.7.0

- Add Cashino EP-382C support: 80 mm paper, 72 mm / 576 dots printable, 48 Font A and 64 Font B columns.
- Select the model during Home Assistant setup or in integration options. Device metadata and preview follow the selected printer; existing entries default to EP-261C without storage migration.
- Add `esphome/thermal-printer-ep-382c.yaml` and the `cashino-ep-382c.yaml` package. Both models share transport/actions while firmware uses the selected model for headers, wrapping, headings and separators.
- Adapt preview canvas width, text alignment and QR placeholder centering for both models, including printer switches and stale response handling.
- Interpret EP-382C offline paper-out and uncollected-receipt status according to its manual.
- Add a German installation guide with power variants, serial pinout, self-test, configuration and physical commissioning steps.
- Test both model previews, emitted ESC/POS bytes, status replies, upgrade compatibility and Ethernet/Wi-Fi firmware configurations.

Update HACS, restart Home Assistant and reload the dashboard. For a new EP-382C, compile/upload the new ESPHome template and select EP-382C in its separate integration entry. Both model settings must match. Existing EP-261C firmware continues to work. No physical EP-382C print test was performed for this release; follow `docs/ep-382c.md` for commissioning.

## 0.6.0

- Select a configured printer directly from the card. Each ESPHome device remains a separate printer profile with its own private drafts, history and settings.
- Save the current draft before switching. A failed save keeps the current printer selected; stale responses cannot overwrite the next printer's data.
- Existing card `device_id` settings remain valid as the initial selection. No new ESP firmware is required for the dropdown.
- Choose `network_type: ethernet` or `network_type: wifi` at the top of the device YAML. Ethernet remains the default for existing configurations.
- Consolidate hardware and driver defaults in one package; retain existing package paths, pin overrides and static Ethernet IP substitutions.
- Preserve storage keys, config-entry version and print action parameters. No deletion or recreation of integration entries is required.
- Remove the unsafe fallback to another device's sole available print action.
- Add selection/isolation tests and ESPHome validation/code-generation checks for both network types and older Ethernet configurations.

Update the integration through HACS, restart Home Assistant and reload the dashboard. The existing ESP firmware continues to work. Compile and upload firmware separately only when needed, such as changing network type. A firmware upload restarts the ESP; uninterrupted operation during application/device restarts is not guaranteed.
