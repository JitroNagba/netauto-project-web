"""Interactive CLI menu for the Networking 2 network automation tool."""
import crud_operations as ops


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def ask(prompt, default=None):
    text = f"{prompt}" + (f" [{default}]" if default else "") + ": "
    value = input(text).strip()
    return value or default


def choose_devices(devices):
    """Let the user pick one device, several (e.g. 1,3) or all."""
    print("\nDevices:")
    for i, d in enumerate(devices, 1):
        print(f"  {i}. {d['name']} ({d['host']}, {d.get('role', '?')})")
    print("  A. All devices")
    pick = input("Select device(s) (e.g. 1 or 1,2 or A): ").strip().lower()
    if pick == "a":
        return devices
    chosen = []
    for part in pick.split(","):
        if part.strip().isdigit() and 1 <= int(part) <= len(devices):
            chosen.append(devices[int(part) - 1])
    return chosen


def run(devices, action):
    """Connect to every selected device and run action(conn, device)."""
    for dev in devices:
        print(f"\n=== {dev['name']} ({dev['host']}) ===")
        conn = ops.connect(dev)
        if conn is None:
            continue  # error already printed, move on to the next device
        try:
            action(conn, dev)
        except Exception as exc:
            print(f"  [!] {dev['name']}: operation failed: {exc}")
        finally:
            conn.disconnect()


def confirm(message):
    return input(f"{message} (yes/no): ").strip().lower() == "yes"


def warn_mgmt(interface):
    if interface.lower() in ("e0/0", "ethernet0/0"):
        print("  WARNING: e0/0 is the management interface. Changing it can cut your SSH session.")
        return confirm("Continue anyway?")
    return True


# --------------------------------------------------------------------------
# Menus
# --------------------------------------------------------------------------
def create_menu(devices):
    print("\nCREATE\n 1. Loopback interface\n 2. VLAN (switch)\n 3. Static route\n 4. Local user")
    c = input("Choice: ").strip()
    targets = choose_devices(devices)
    if not targets:
        return
    if c == "1":
        n, ip, mask = ask("Loopback number", "10"), ask("IP address", "10.10.10.1"), ask("Mask", "255.255.255.255")
        run(targets, lambda conn, d: ops.create_loopback(conn, n, ip, mask))
    elif c == "2":
        vid, name = ask("VLAN ID", "100"), ask("VLAN name", "TEST")
        run(targets, lambda conn, d: ops.create_vlan(conn, vid, name))
    elif c == "3":
        net, mask, nh = ask("Network", "172.16.0.0"), ask("Mask", "255.255.0.0"), ask("Next hop", "192.168.56.1")
        run(targets, lambda conn, d: ops.create_static_route(conn, net, mask, nh))
    elif c == "4":
        user, pw = ask("New username"), ask("Password")
        run(targets, lambda conn, d: ops.create_user(conn, user, pw))


def read_menu(devices):
    print("\nREAD\n 1. Interface status\n 2. Routing table\n 3. VLAN database\n 4. Backup running-config")
    c = input("Choice: ").strip()
    targets = choose_devices(devices)
    if not targets:
        return
    actions = {
        "1": lambda conn, d: ops.show_interfaces(conn),
        "2": lambda conn, d: ops.show_routes(conn),
        "3": lambda conn, d: ops.show_vlans(conn),
        "4": lambda conn, d: ops.backup_config(conn, d["name"]),
    }
    if c in actions:
        run(targets, actions[c])


def update_menu(devices):
    print("\nUPDATE\n 1. Interface IP address\n 2. Interface description\n 3. Shutdown / no shutdown\n 4. OSPF router-id")
    c = input("Choice: ").strip()
    targets = choose_devices(devices)
    if not targets:
        return
    if c == "1":
        intf, ip, mask = ask("Interface", "Loopback10"), ask("New IP"), ask("Mask", "255.255.255.255")
        if warn_mgmt(intf):
            run(targets, lambda conn, d: ops.update_interface_ip(conn, intf, ip, mask))
    elif c == "2":
        intf, desc = ask("Interface", "Loopback10"), ask("Description")
        run(targets, lambda conn, d: ops.update_interface_description(conn, intf, desc))
    elif c == "3":
        intf = ask("Interface", "Loopback10")
        state = ask("shutdown or noshut", "shutdown").lower()
        if warn_mgmt(intf):
            run(targets, lambda conn, d: ops.set_interface_state(conn, intf, state != "shutdown"))
    elif c == "4":
        pid, rid = ask("OSPF process ID", "1"), ask("Router-ID", "1.1.1.1")
        run(targets, lambda conn, d: ops.update_ospf_router_id(conn, pid, rid))


def delete_menu(devices):
    print("\nDELETE\n 1. Loopback interface\n 2. VLAN (switch)\n 3. Static route\n 4. Local user")
    c = input("Choice: ").strip()
    targets = choose_devices(devices)
    if not targets:
        return
    if c == "1":
        n = ask("Loopback number", "10")
        if confirm(f"Delete Loopback{n} on {len(targets)} device(s)?"):
            run(targets, lambda conn, d: ops.delete_loopback(conn, n))
    elif c == "2":
        vid = ask("VLAN ID", "100")
        if confirm(f"Delete VLAN {vid} on {len(targets)} device(s)?"):
            run(targets, lambda conn, d: ops.delete_vlan(conn, vid))
    elif c == "3":
        net, mask, nh = ask("Network", "172.16.0.0"), ask("Mask", "255.255.0.0"), ask("Next hop", "192.168.56.1")
        if confirm(f"Delete route {net} {mask} via {nh}?"):
            run(targets, lambda conn, d: ops.delete_static_route(conn, net, mask, nh))
    elif c == "4":
        user = ask("Username to delete")
        if confirm(f"Delete user '{user}'?"):
            # never delete the account this script logs in with
            def action(conn, d):
                if user == d["username"]:
                    print(f"  [!] Refusing to delete '{user}': it is the automation account.")
                else:
                    ops.delete_user(conn, user)
            run(targets, action)


def main():
    devices = ops.load_devices("devices.yaml")
    menu = {"1": create_menu, "2": read_menu, "3": update_menu, "4": delete_menu}
    while True:
        print("\n===== Network Automation (CRUD) =====")
        print(" 1. Create\n 2. Read\n 3. Update\n 4. Delete\n 0. Exit")
        choice = input("Choice: ").strip()
        if choice == "0":
            break
        if choice in menu:
            menu[choice](devices)
        else:
            print("Invalid choice.")


if __name__ == "__main__":
    main()
