"""Exercise the shared template with real ESPHome and dummy secrets only."""
from pathlib import Path
import argparse
from base64 import b64encode
import shutil
import subprocess
import sys
import tempfile

from esphome.config import read_config
from esphome.core import CORE
from esphome.__main__ import write_cpp

ROOT = Path(__file__).resolve().parents[1]


def local_template(source):
    """Replace only remote fetches; keep substitutions and selection intact."""
    start = source.index("packages:\n")
    end = source.index("dashboard_import:", start)
    return source[:start] + """packages:
  board: !include packages/olimex-esp32-poe-iso.yaml
  printer: !include packages/cashino-${printer_model}.yaml

""" + source[end:]


def validate(network="ethernet", model="EP-261C", static=False, build=False,
             legacy=False, features=False, invalid=None, custom_wifi=False,
             dtr=False, baud=9600):
    with tempfile.TemporaryDirectory(prefix="thermal-printer-") as directory:
        work = Path(directory)
        shutil.copytree(ROOT / "esphome/packages", work / "packages")
        printer = work / "packages/cashino-common.yaml"
        source = printer.read_text(encoding="utf-8")
        start, end = source.index("external_components:"), source.index("uart:")
        component = (ROOT / "esphome/components").as_posix()
        source = source[:start] + f"external_components:\n  - source:\n      type: local\n      path: {component}\n    components: [thermal_printer]\n\n" + source[end:]
        printer.write_text(source, encoding="utf-8")
        test_key = b64encode(bytes(range(1, 33))).decode("ascii")
        secrets = f'esphome_api_encryption_key: "{test_key}"\nesphome_ota: "test-password"\n'
        if network == "wifi":
            if custom_wifi:
                secrets += 'my_network_name: "Custom-WLAN"\nmy_network_key: "custom-wifi-password"\n'
            else:
                secrets += 'wifi_ssid: "Test-WLAN"\nwifi_password: "test-wifi-password"\n'
        if features:
            secrets += 'wifi_hotspot_password: "test-hotspot-password"\n'
        (work / "secrets.yaml").write_text(secrets, encoding="utf-8")
        if legacy:
            source = (ROOT / "tests/fixtures/v0.5.0-device.yaml").read_text(encoding="utf-8")
            for name in ("olimex-esp32-poe-iso", "cashino-ep-261c"):
                source = source.replace(f"github://anaegeli/HA-ThermalPrinter-Notes/esphome/packages/{name}.yaml@main", f"!include packages/{name}.yaml")
            if static:
                source = source.replace("substitutions:\n", 'substitutions:\n  ethernet_ip: 192.0.2.10\n  ethernet_gw: 192.0.2.1\n  ethernet_mask: 255.255.255.0\n')
        else:
            source = local_template((ROOT / "esphome/thermal-printer.yaml").read_text(encoding="utf-8"))
            source = source.replace("network_type: ethernet", f"network_type: {network}")
            if custom_wifi:
                source = source.replace("# wifi_ssid: !secret wifi_ssid", "wifi_ssid: !secret my_network_name")
                source = source.replace("# wifi_password: !secret wifi_password", "wifi_password: !secret my_network_key")
            source = source.replace("printer_model: ep-261c", f"printer_model: {model.lower()}")
            if static:
                source = source.replace("ip_mode: dhcp", "ip_mode: static").replace('static_ip: ""', 'static_ip: "192.0.2.10"').replace('gateway: ""', 'gateway: "192.0.2.1"').replace('dns1: "0.0.0.0"', 'dns1: "192.0.2.53"')
            if features:
                source = source.replace('wifi_ap_enabled: "false"', 'wifi_ap_enabled: "true"').replace('wifi_ap_password: ""', 'wifi_ap_password: !secret wifi_hotspot_password').replace('web_server_enabled: "false"', 'web_server_enabled: "true"').replace('network_use_address: ""', 'network_use_address: "192.0.2.99"')
            source = source.replace('printer_baud_rate: "9600"', f'printer_baud_rate: "{baud}"')
            if dtr:
                source = source.replace('printer_dtr_enabled: "false"', 'printer_dtr_enabled: "true"')
        source = source.replace("printer_tx_pin: GPIO4", "printer_tx_pin: GPIO14").replace("printer_rx_pin: GPIO5", "printer_rx_pin: GPIO13")
        if invalid:
            source = source.replace(*invalid)
        config_file = work / "device.yaml"
        config_file.write_text(source, encoding="utf-8")
        CORE.reset()
        CORE.config_path = config_file
        config = read_config({})
        if invalid:
            assert config is None, f"Invalid option accepted: {invalid}"
            print(f"Rejected invalid setting: {invalid[1]}")
            return
        assert config is not None, f"Invalid {model}/{network}/{static} config"
        CORE.config = config
        assert network in config and ("wifi" if network == "ethernet" else "ethernet") not in config
        assert any(item["platform"] == "restart" for item in config["button"])
        assert any(item["platform"] == "version" and item["entity_category"] == "diagnostic"
                   for item in config["text_sensor"])
        wifi_signals = [item for item in config["sensor"] if item["platform"] == "wifi_signal"]
        assert len(wifi_signals) == (1 if network == "wifi" else 0)
        if wifi_signals:
            assert wifi_signals[0]["update_interval"].total_milliseconds == 60000
            assert wifi_signals[0]["entity_category"] == "diagnostic"
        if network == "wifi":
            wifi_network = config["wifi"]["networks"][0]
            assert wifi_network["ssid"] == ("Custom-WLAN" if custom_wifi else "Test-WLAN")
            assert wifi_network["password"] == ("custom-wifi-password" if custom_wifi else "test-wifi-password")
        assert config["uart"][0]["tx_pin"]["number"] == 14
        assert config["uart"][0]["rx_pin"]["number"] == 13
        assert config["uart"][0]["baud_rate"] == baud
        assert config["thermal_printer"]["model"] == model
        assert config["thermal_printer"]["baud_rate"] == baud
        assert config["thermal_printer"]["dtr_enabled"] is dtr
        assert config["thermal_printer"]["dtr_pin"]["number"] == 36
        actions = {action["action"]: action for action in config["api"]["actions"]}
        for action in (actions["print_markdown"], actions["print_markdown_mode"]):
            assert action["supports_response"] == "status"
            branches = action["then"][0]["if"]
            assert branches["then"][0]["api.respond"]["success"] is True
            assert branches["else"][0]["api.respond"]["success"] is False
        assert not config["esphome"].get("includes"), "local header must not be required"
        if static:
            assert str(config[network]["manual_ip"]["static_ip"]) == "192.0.2.10"
            assert str(config[network]["manual_ip"]["gateway"]) == "192.0.2.1"
            if not legacy:
                assert str(config[network]["manual_ip"]["dns1"]) == "192.0.2.53"
        else:
            assert "manual_ip" not in config[network]
        assert ("web_server" in config) == features
        assert ("captive_portal" in config) == (features and network == "wifi")
        if features:
            assert config[network]["use_address"] == "192.0.2.99"
            assert config["web_server"]["version"] == 3
            assert config["web_server"]["local"] is True
            assert config["web_server"]["include_internal"] is True
            if network == "wifi":
                assert config["wifi"]["ap"]["ssid"] == "thermal-printer_FH"
                assert config["wifi"]["ap"]["password"] == "test-hotspot-password"
        elif network == "wifi":
            assert "ap" not in config["wifi"]
        assert write_cpp(config) == 0
        generated = Path(CORE.relative_src_path("main.cpp")).read_text(encoding="utf-8")
        assert f"set_ep_382c({'true' if model == 'EP-382C' else 'false'})" in generated
        assert f"set_tx_baud_rate({baud})" in generated
        assert f"set_dtr_enabled({'true' if dtr else 'false'})" in generated
        assert generated.count("printer_driver->rejection_reason()") == 2
        if build:
            subprocess.run([sys.executable, "-m", "esphome", "compile", str(config_file)], check=True)
        print(f"Validated {model}/{network}/{'static' if static else 'dhcp'}; legacy={legacy}; features={features}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--compile", action="store_true")
    parser.add_argument("--model", choices=["EP-261C", "EP-382C"])
    parser.add_argument("--network", choices=["ethernet", "wifi"])
    parser.add_argument("--ip-mode", choices=["dhcp", "static"])
    args = parser.parse_args()
    for model in [args.model] if args.model else ["EP-261C", "EP-382C"]:
        for network in [args.network] if args.network else ["ethernet", "wifi"]:
            for mode in [args.ip_mode] if args.ip_mode else ["dhcp", "static"]:
                flow_test = model == "EP-382C" and network == "ethernet" and mode == "dhcp"
                validate(network, model, static=mode == "static", features=network == "wifi",
                         build=args.compile, dtr=flow_test, baud=38400 if flow_test else 9600)
    if not args.compile:
        validate("wifi", custom_wifi=True)  # only custom secret names exist
        validate("wifi")  # no hotspot secret required while AP is disabled
        validate("ethernet", features=True)  # web server works independently of Wi-Fi
        validate(legacy=True)
        validate(legacy=True, static=True)
        validate(invalid=("ip_mode: dhcp", "ip_mode: typo"))
        validate(invalid=("ip_mode: dhcp", "ip_mode: static"))
        validate(invalid=("network_type: ethernet", "network_type: typo"))
        validate(invalid=("printer_model: ep-261c", "printer_model: typo"))
        validate("wifi", invalid=('wifi_ap_enabled: "false"', 'wifi_ap_enabled: "true"'))
        validate("wifi", invalid=('wifi_ap_enabled: "false"', 'wifi_ap_enabled: "typo"'))
        validate(invalid=('web_server_enabled: "false"', 'web_server_enabled: "typo"'))
