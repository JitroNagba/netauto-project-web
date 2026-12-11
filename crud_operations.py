"""CRUD operations for the Networking 2 automation project (Netmiko).

Create / Update / Delete use send_config_set(), then save_config(), then
automatically run a show command to verify the change.
Read uses send_command().
"""
import os
from datetime import datetime

import yaml
from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException


# --------------------------------------------------------------------------
# Inventory + connection manager
# --------------------------------------------------------------------------
def load_devices(path="devices.yaml"):
    """Read the device inventory from the YAML file."""
    with open(path) as f:
        return yaml.safe_load(f)["devices"]


def connect(device):
    """Open an SSH session. Returns the connection, or None if it failed."""
    params = {k: device[k] for k in ("device_type", "host", "username", "password", "secret") if k in device}
    try:
        conn = ConnectHandler(**params)
        if device.get("secret"):
            conn.enable()
        return conn
    except NetmikoTimeoutException:
        print(f"  [!] {device['name']}: connection timed out ({device['host']})")
    except NetmikoAuthenticationException:
        print(f"  [!] {device['name']}: authentication failed (check devices.yaml)")
    except Exception as exc:  # any other SSH/socket problem
        print(f"  [!] {device['name']}: unexpected error: {exc}")
    return None


def _apply(conn, commands, verify_cmd):
    """Push config, save it, then show the verification output."""
    out = conn.send_config_set(commands)
    if "% " in out:  # IOS error markers start with '%'
        print("  [!] Device reported an error:")
        print(out)
        return
    print("  Config pushed.")
    print("  " + conn.save_config().strip().replace("\n", "\n  "))
    print("  --- Verification:", verify_cmd, "---")
    print(conn.send_command(verify_cmd))


# --------------------------------------------------------------------------
# READ  (send_command)
# --------------------------------------------------------------------------
def show_interfaces(conn):
    print(conn.send_command("show ip interface brief"))


def show_routes(conn):
    print(conn.send_command("show ip route"))


def show_vlans(conn):
    print(conn.send_command("show vlan brief"))


def backup_config(conn, name, folder="backups"):
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(folder, f"{name}_{stamp}.txt")
    with open(path, "w") as f:
        f.write(conn.send_command("show running-config"))
    print(f"  Running-config saved to {path}")


# --------------------------------------------------------------------------
# CREATE  (send_config_set)
# --------------------------------------------------------------------------
def create_loopback(conn, number, ip, mask):
    cmds = [f"interface Loopback{number}", f"ip address {ip} {mask}", "no shutdown"]
    _apply(conn, cmds, f"show ip interface brief | include Loopback{number}")


def create_vlan(conn, vlan_id, name):
    cmds = [f"vlan {vlan_id}", f"name {name}"]
    _apply(conn, cmds, "show vlan brief")


def create_static_route(conn, network, mask, next_hop):
    cmds = ["ip routing", f"ip route {network} {mask} {next_hop}"]
    _apply(conn, cmds, f"show running-config | include ip route {network}")


def create_user(conn, username, password, privilege=15):
    cmds = [f"username {username} privilege {privilege} secret {password}"]
    _apply(conn, cmds, f"show running-config | include username {username}")


# --------------------------------------------------------------------------
# UPDATE  (send_config_set)
# --------------------------------------------------------------------------
def update_interface_ip(conn, interface, ip, mask):
    cmds = [f"interface {interface}", f"ip address {ip} {mask}"]
    _apply(conn, cmds, "show ip interface brief")


def update_interface_description(conn, interface, description):
    cmds = [f"interface {interface}", f"description {description}"]
    _apply(conn, cmds, f"show running-config interface {interface}")


def set_interface_state(conn, interface, enabled):
    cmds = [f"interface {interface}", "no shutdown" if enabled else "shutdown"]
    _apply(conn, cmds, "show ip interface brief")


def update_ospf_router_id(conn, process_id, router_id):
    cmds = [f"router ospf {process_id}", f"router-id {router_id}"]
    _apply(conn, cmds, "show running-config | section router ospf")


# --------------------------------------------------------------------------
# DELETE  (send_config_set)
# --------------------------------------------------------------------------
def delete_loopback(conn, number):
    _apply(conn, [f"no interface Loopback{number}"], "show ip interface brief")


def delete_vlan(conn, vlan_id):
    _apply(conn, [f"no vlan {vlan_id}"], "show vlan brief")


def delete_static_route(conn, network, mask, next_hop):
    _apply(conn, [f"no ip route {network} {mask} {next_hop}"],
           f"show running-config | include ip route {network}")


def delete_user(conn, username):
    _apply(conn, [f"no username {username}"], "show running-config | include username")
