"""Web front end for the Networking 2 automation tool.

Runs a small local Flask server. The browser sends the chosen operation to
this server, which calls the SAME functions used by main.py
(crud_operations.py) and sends the console output back to the page.

Run:  python app.py      then open  http://127.0.0.1:505    0
"""
import io
import re
import threading
from contextlib import redirect_stdout
from datetime import datetime

from flask import Flask, jsonify, render_template, request

import crud_operations as ops

app = Flask(__name__)
run_lock = threading.Lock()  # stdout capture is global, so run one job at a time


def field(name, label, default="", options=None):
    f = {"name": name, "label": label, "default": default}
    if options:
        f["options"] = options
    return f


# Each operation: public description (sent to the browser) + the function to run.
OPERATIONS = [
    # ---------------- CREATE ----------------
    {"id": "create_loopback", "category": "Create", "label": "Loopback interface",
     "fields": [field("number", "Loopback number", "10"),
                field("ip", "IP address", "10.10.10.1"),
                field("mask", "Subnet mask", "255.255.255.255")],
     "run": lambda c, d, p: ops.create_loopback(c, p["number"], p["ip"], p["mask"])},
    {"id": "create_vlan", "category": "Create", "label": "VLAN (switch only)", "switch_only": True,
     "fields": [field("vlan_id", "VLAN ID", "100"), field("name", "VLAN name", "TEST")],
     "run": lambda c, d, p: ops.create_vlan(c, p["vlan_id"], p["name"])},
    {"id": "create_route", "category": "Create", "label": "Static route",
     "fields": [field("network", "Network", "172.16.0.0"),
                field("mask", "Subnet mask", "255.255.0.0"),
                field("next_hop", "Next hop", "192.168.56.1")],
     "run": lambda c, d, p: ops.create_static_route(c, p["network"], p["mask"], p["next_hop"])},
    {"id": "create_user", "category": "Create", "label": "Local user",
     "fields": [field("username", "Username", "student"), field("password", "Password", "")],
     "run": lambda c, d, p: ops.create_user(c, p["username"], p["password"])},

    # ---------------- READ ----------------
    {"id": "read_interfaces", "category": "Read", "label": "Interface status", "fields": [],
     "run": lambda c, d, p: ops.show_interfaces(c)},
    {"id": "read_routes", "category": "Read", "label": "Routing table", "fields": [],
     "run": lambda c, d, p: ops.show_routes(c)},
    {"id": "read_vlans", "category": "Read", "label": "VLAN database", "fields": [],
     "run": lambda c, d, p: ops.show_vlans(c)},
    {"id": "read_backup", "category": "Read", "label": "Backup running-config", "fields": [],
     "run": lambda c, d, p: ops.backup_config(c, d["name"])},

    # ---------------- UPDATE ----------------
    {"id": "update_ip", "category": "Update", "label": "Interface IP address",
     "fields": [field("interface", "Interface", "Loopback10"),
                field("ip", "New IP address", "10.10.10.2"),
                field("mask", "Subnet mask", "255.255.255.255")],
     "run": lambda c, d, p: ops.update_interface_ip(c, p["interface"], p["ip"], p["mask"])},
    {"id": "update_desc", "category": "Update", "label": "Interface description",
     "fields": [field("interface", "Interface", "Loopback10"),
                field("description", "Description", "Test loopback")],
     "run": lambda c, d, p: ops.update_interface_description(c, p["interface"], p["description"])},
    {"id": "update_state", "category": "Update", "label": "Shutdown / no shutdown",
     "fields": [field("interface", "Interface", "Loopback10"),
                field("state", "State", "shutdown", options=["shutdown", "no shutdown"])],
     "run": lambda c, d, p: ops.set_interface_state(c, p["interface"], p["state"] == "no shutdown")},
    {"id": "update_ospf", "category": "Update", "label": "OSPF router-id",
     "fields": [field("process_id", "OSPF process ID", "1"), field("router_id", "Router-ID", "1.1.1.1")],
     "run": lambda c, d, p: ops.update_ospf_router_id(c, p["process_id"], p["router_id"])},

    # ---------------- DELETE ----------------
    {"id": "delete_loopback", "category": "Delete", "label": "Loopback interface",
     "fields": [field("number", "Loopback number", "10")],
     "run": lambda c, d, p: ops.delete_loopback(c, p["number"])},
    {"id": "delete_vlan", "category": "Delete", "label": "VLAN (switch only)", "switch_only": True,
     "fields": [field("vlan_id", "VLAN ID", "100")],
     "run": lambda c, d, p: ops.delete_vlan(c, p["vlan_id"])},
    {"id": "delete_route", "category": "Delete", "label": "Static route",
     "fields": [field("network", "Network", "172.16.0.0"),
                field("mask", "Subnet mask", "255.255.0.0"),
                field("next_hop", "Next hop", "192.168.56.1")],
     "run": lambda c, d, p: ops.delete_static_route(c, p["network"], p["mask"], p["next_hop"])},
    {"id": "delete_user", "category": "Delete", "label": "Local user",
     "fields": [field("username", "Username to delete", "student")],
     "run": lambda c, d, p: ops.delete_user(c, p["username"])},
]
OP_BY_ID = {o["id"]: o for o in OPERATIONS}

SAFE_VALUE = re.compile(r"^[A-Za-z0-9 _./:,@=+\-]*$")  # no newlines or odd characters


def run_one(device, op, params):
    """Run one operation on one device; return the captured console text."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        # Guards that mirror the CLI version
        if op.get("switch_only") and device.get("role") != "switch":
            print("  Skipped: this operation only applies to the switch.")
        elif op["category"] == "Update" and params.get("interface", "").lower() in ("e0/0", "ethernet0/0"):
            print("  Blocked: e0/0 is the management interface; changing it would cut the SSH session.")
        elif op["id"] == "delete_user" and params.get("username") == device["username"]:
            print(f"  Refused: '{params['username']}' is the automation account.")
        else:
            conn = ops.connect(device)
            if conn is not None:
                try:
                    op["run"](conn, device, params)
                except Exception as exc:
                    print(f"  [!] {device['name']}: operation failed: {exc}")
                finally:
                    conn.disconnect()
    return buf.getvalue().rstrip()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/devices")
def api_devices():
    return jsonify([{"name": d["name"], "host": d["host"], "role": d.get("role", "")}
                    for d in ops.load_devices("devices.yaml")])  # no passwords sent


@app.route("/api/schema")
def api_schema():
    return jsonify([{k: v for k, v in o.items() if k != "run"} for o in OPERATIONS])


@app.route("/api/run", methods=["POST"])
def api_run():
    data = request.get_json(force=True)
    op = OP_BY_ID.get(data.get("operation"))
    if op is None:
        return jsonify({"error": "Unknown operation"}), 400

    params = {f["name"]: str(data.get("params", {}).get(f["name"], "")).strip() for f in op["fields"]}
    for name, value in params.items():
        if not SAFE_VALUE.match(value):
            return jsonify({"error": f"Invalid characters in '{name}'."}), 400
        if value == "" and name != "description":
            return jsonify({"error": f"'{name}' is required."}), 400

    inventory = {d["name"]: d for d in ops.load_devices("devices.yaml")}
    chosen = [inventory[n] for n in data.get("devices", []) if n in inventory]
    if not chosen:
        return jsonify({"error": "Select at least one device."}), 400

    results = []
    with run_lock:
        for dev in chosen:
            results.append({"name": dev["name"], "host": dev["host"],
                            "output": run_one(dev, op, params)})
    return jsonify({"operation": f"{op['category']}: {op['label']}",
                    "time": datetime.now().strftime("%H:%M:%S"),
                    "results": results})


if __name__ == "__main__":
    # 127.0.0.1 = only this PC can open the page
    app.run(host="127.0.0.1", port=5050, debug=False)
