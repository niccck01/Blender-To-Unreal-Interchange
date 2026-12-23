"""Minimal client for Unreal Engine's Python Remote Execution protocol.

Discovery is UDP multicast (default 239.0.0.1:6766). The engine then dials back
into a TCP server owned by this client, and commands/results are exchanged as
one JSON object per send.
"""

import ast
import codecs
import json
import os
import socket
import struct
import time
import uuid

from . import bridge_source

GROUP_DEFAULT = "239.0.0.1"
PORT_DEFAULT = 6766
PROTOCOL_VERSION = 1
PROTOCOL_MAGIC = "ue_py"

_LOAD_BRIDGE_EXPRESSION = (
    "exec(compile(open({path!r}, encoding='utf-8').read(), {path!r}, 'exec'), "
    "__import__('sys').modules.setdefault('ue_interchange_bridge', "
    "__import__('types').ModuleType('ue_interchange_bridge')).__dict__)"
)

_NO_ENGINE_ERROR = (
    "No Unreal editor responded. Check that the editor is running, the Python Editor Script "
    "Plugin is enabled, and Project Settings > Plugins > Python > 'Enable Remote Execution?' is on."
)


class RemoteExecutionError(RuntimeError):
    pass


class Cancelled(RemoteExecutionError):
    pass


class Node:
    def __init__(self, node_id, data):
        data = data or {}
        self.id = node_id
        self.user = data.get("user", "")
        self.machine = data.get("machine", "")
        self.engine_version = data.get("engine_version", "")
        self.engine_root = data.get("engine_root", "")
        self.project_root = data.get("project_root", "")
        self.project_name = data.get("project_name", "")

    @property
    def label(self):
        if self.project_name:
            return "{} ({}@{})".format(self.project_name, self.user, self.machine)
        return "Unreal Editor ({}@{})".format(self.user, self.machine)

    def as_dict(self):
        return {
            "id": self.id,
            "user": self.user,
            "machine": self.machine,
            "engine_version": self.engine_version,
            "engine_root": self.engine_root,
            "project_root": self.project_root,
            "project_name": self.project_name,
            "label": self.label,
        }


def _message(msg_type, source, dest=None, data=None):
    message = {
        "version": PROTOCOL_VERSION,
        "magic": PROTOCOL_MAGIC,
        "type": msg_type,
        "source": source,
    }
    if dest:
        message["dest"] = dest
    if data is not None:
        message["data"] = data
    return message


def _encode(message):
    return json.dumps(message).encode("utf-8")


def _set_multicast_options(sock, bind_ip):
    if bind_ip and bind_ip != "0.0.0.0":
        try:
            sock.setsockopt(
                socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(bind_ip)
            )
        except OSError:
            pass
    for option, value in ((socket.IP_MULTICAST_LOOP, 1), (socket.IP_MULTICAST_TTL, 0)):
        try:
            sock.setsockopt(socket.IPPROTO_IP, option, value)
        except OSError:
            try:
                sock.setsockopt(socket.IPPROTO_IP, option, struct.pack("b", value))
            except OSError:
                pass


def _make_receiver(group, port, bind_ip):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", port))
    interface = bind_ip if bind_ip and bind_ip != "0.0.0.0" else "0.0.0.0"
    request = struct.pack(
        "=4s4s", socket.inet_aton(group), socket.inet_aton(interface)
    )
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, request)
    _set_multicast_options(sock, bind_ip)
    return sock


def discover(group=GROUP_DEFAULT, port=PORT_DEFAULT, bind_ip="127.0.0.1", timeout=1.5):
    client_id = str(uuid.uuid4())
    try:
        sock = _make_receiver(group, port, bind_ip)
    except OSError as exc:
        raise RemoteExecutionError(
            "Could not open the remote execution socket on {}:{} ({})."
            " Close other tools that may be using it.".format(group, port, exc)
        )

    nodes = {}
    try:
        payload = _encode(_message("ping", client_id))
        deadline = time.time() + max(0.2, float(timeout))
        next_ping = 0.0
        sock.settimeout(0.1)
        while time.time() < deadline:
            now = time.time()
            if now >= next_ping:
                try:
                    sock.sendto(payload, (group, port))
                except OSError:
                    pass
                next_ping = now + 0.4
            try:
                raw, _ = sock.recvfrom(65536)
            except socket.timeout:
                continue
            except OSError:
                continue
            try:
                message = json.loads(raw.decode("utf-8", errors="ignore").strip("\x00"))
            except (ValueError, UnicodeDecodeError):
                continue
            if message.get("type") != "pong":
                continue
            if message.get("dest") and message["dest"] != client_id:
                continue
            node_id = message.get("source") or ""
            if not node_id or node_id in nodes:
                continue
            nodes[node_id] = Node(node_id, message.get("data"))
    finally:
        sock.close()

    return sorted(nodes.values(), key=lambda node: node.project_name or "")


def pick_node(nodes, node_id):
    if node_id and node_id not in ("", "__auto__", "__none__"):
        for node in nodes:
            if node.id == node_id:
                return node
    for node in nodes:
        if node.project_name:
            return node
    return nodes[0]


class CommandSession:
    def __init__(
        self,
        node,
        group=GROUP_DEFAULT,
        port=PORT_DEFAULT,
        bind_ip="127.0.0.1",
        command_ip="127.0.0.1",
        open_timeout=10.0,
        command_timeout=30.0,
        client_id=None,
    ):
        self.node = node
        self.group = group
        self.port = port
        self.bind_ip = bind_ip
        self.command_ip = command_ip
        self.open_timeout = open_timeout
        self.command_timeout = command_timeout
        self.client_id = client_id or str(uuid.uuid4())
        self._udp = None
        self._server = None
        self._conn = None
        self._decoder = json.JSONDecoder()
        self._utf8 = codecs.getincrementaldecoder("utf-8")(errors="ignore")
        self._buffer = ""

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()

    def open(self):
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("0.0.0.0", 0))
        self._server.listen(1)
        self._server.settimeout(self.open_timeout)
        port = self._server.getsockname()[1]

        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        _set_multicast_options(self._udp, self.bind_ip)

        payload = _encode(
            _message(
                "open_connection",
                self.client_id,
                dest=self.node.id,
                data={"command_ip": self.command_ip, "command_port": port},
            )
        )
        try:
            self._udp.sendto(payload, (self.group, self.port))
        except OSError as exc:
            raise RemoteExecutionError("Failed to send open_connection: {}".format(exc))

        try:
            self._conn, _ = self._server.accept()
        except OSError:
            raise RemoteExecutionError(
                "Unreal did not open the command channel. Check Project Settings > Plugins > "
                "Python > 'Enable Remote Execution?' and that the editor is not sitting on a modal dialog."
            )

        self._conn.settimeout(self.command_timeout)
        try:
            self._conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        return self

    def evaluate(self, expression):
        return self._command(expression, "EvaluateStatement")

    def _command(self, code, exec_mode):
        if self._conn is None:
            raise RemoteExecutionError("Command channel is not open")

        payload = _encode(
            _message(
                "command",
                self.client_id,
                dest=self.node.id,
                data={"command": code, "unattended": True, "exec_mode": exec_mode},
            )
        )
        try:
            self._conn.sendall(payload)
        except OSError as exc:
            raise RemoteExecutionError("Failed to send the command to Unreal: {}".format(exc))

        deadline = time.time() + self.command_timeout
        while time.time() < deadline:
            message = self._read_message(deadline)
            if not message:
                continue
            if message.get("type") != "command_result":
                continue
            if message.get("dest") not in (None, "", self.client_id):
                continue
            data = message.get("data") or {}
            if not data.get("success"):
                raise RemoteExecutionError(self._format_failure(data))
            return data.get("result", "")
        raise RemoteExecutionError("Timed out waiting for a response from Unreal")

    def _format_failure(self, data):
        result = (data.get("result") or "").strip()
        output = data.get("output") or []
        lines = [entry.get("output", "") for entry in output if entry.get("output")]
        return result or "\n".join(lines) or "Unreal reported an unknown error"

    def _read_message(self, deadline):
        message = self._decode()
        if message is not None:
            return message
        remaining = max(0.05, min(deadline - time.time(), 2.0))
        self._conn.settimeout(remaining)
        try:
            chunk = self._conn.recv(65536)
        except socket.timeout:
            return None
        except OSError as exc:
            raise RemoteExecutionError("Lost the command channel: {}".format(exc))
        if not chunk:
            raise RemoteExecutionError("Unreal closed the command channel")
        self._buffer += self._utf8.decode(chunk)
        return self._decode()

    def _decode(self):
        text = self._buffer.lstrip()
        if not text:
            self._buffer = text
            return None
        try:
            message, index = self._decoder.raw_decode(text)
        except ValueError:
            self._buffer = text
            return None
        self._buffer = text[index:]
        return message

    def close(self):
        if self._udp is not None:
            try:
                self._udp.sendto(
                    _encode(_message("close_connection", self.client_id, dest=self.node.id)),
                    (self.group, self.port),
                )
            except OSError:
                pass
        for attribute in ("_conn", "_server", "_udp"):
            sock = getattr(self, attribute, None)
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
                setattr(self, attribute, None)


def _literal(value):
    try:
        return ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return value


def _write_bridge(project_root, fallback_dir=None):
    if project_root:
        bridge_dir = os.path.join(project_root, "Saved", "InterchangeBridge")
    elif fallback_dir:
        bridge_dir = os.path.join(fallback_dir, "InterchangeBridge")
    else:
        raise RemoteExecutionError("Unreal did not report a project root; cannot install the bridge.")
    os.makedirs(bridge_dir, exist_ok=True)
    bridge_path = os.path.join(bridge_dir, "ue_interchange_bridge.py")
    with open(bridge_path, "w", encoding="utf-8") as handle:
        handle.write(bridge_source.SOURCE)
    return bridge_path


def _load_bridge(session, bridge_path):
    session.evaluate(_LOAD_BRIDGE_EXPRESSION.format(path=bridge_path.replace("\\", "/")))


def run_job(job, out_queue, cancel):
    """Export hand-off: discover, load the bridge, start an async batch import and poll it."""
    options = job["options"]

    def status(text):
        out_queue.put(("status", text))

    status("Looking for Unreal editors...")
    nodes = discover(
        group=options["group"],
        port=options["port"],
        bind_ip=options["bind_ip"],
        timeout=options["discover_timeout"],
    )
    if not nodes:
        raise RemoteExecutionError(_NO_ENGINE_ERROR)
    if cancel.is_set():
        raise Cancelled("Export cancelled")

    node = pick_node(nodes, job["node_id"])
    status("Connecting to {}".format(node.label))
    out_queue.put(("project_root", node.project_root))

    items = job["items"]
    dest_path = job["dest_path"]
    bridge_path = _write_bridge(node.project_root, os.path.dirname(items[0]["filepath"]))

    with CommandSession(
        node,
        group=options["group"],
        port=options["port"],
        bind_ip=options["bind_ip"],
        command_ip=options["command_ip"],
        command_timeout=options["command_timeout"],
    ) as session:
        status("Loading the Unreal bridge...")
        _load_bridge(session, bridge_path)

        entries = ", ".join(
            "({!r}, {!r}, {!r})".format(
                item["filepath"].replace("\\", "/"), dest_path, item["asset_name"]
            )
            for item in items
        )
        total = len(items)
        status("Importing {} asset(s)...".format(total))
        out_queue.put(("progress", 0.0))
        expression = (
            "__import__('ue_interchange_bridge')"
            ".start_import_batch([{}], True, {!r}, {!r})"
        ).format(
            entries,
            bool(options.get("save_asset", True)),
            options.get("pipeline", ""),
        )
        job_id = str(_literal(session.evaluate(expression)))

        deadline = time.time() + options["import_timeout"]
        last_imported = 0
        while True:
            if cancel.is_set():
                raise Cancelled("Export cancelled")
            if time.time() > deadline:
                raise RemoteExecutionError("Timed out waiting for Unreal to finish importing")

            result = _literal(
                session.evaluate(
                    "__import__('ue_interchange_bridge').status({!r})".format(job_id)
                )
            )
            if not isinstance(result, dict):
                raise RemoteExecutionError("Unexpected status from Unreal: {!r}".format(result))

            imported = result.get("imported") or 0
            count = result.get("total") or total
            if imported != last_imported:
                last_imported = imported
                out_queue.put(("status", "Importing {}/{}...".format(imported, count)))
                if count:
                    out_queue.put(("progress", float(imported) / float(count)))

            state = result.get("state")
            if state == "done":
                out_queue.put(("done", result))
                return
            if state == "failed":
                errors = result.get("errors") or []
                raise RemoteExecutionError(
                    "; ".join(str(error) for error in errors)
                    or "Unreal reported an import failure"
                )
            time.sleep(max(0.05, options["poll_interval"]))
