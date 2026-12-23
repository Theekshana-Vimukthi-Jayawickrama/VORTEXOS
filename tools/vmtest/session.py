"""Keep one VM running and drive it with small commands from outside.

  python3 session.py serve NAME '{"mem":4096,...}'      (in the background)
  python3 session.py do NAME shell "command"
  python3 session.py do NAME user|shot|key|type|click|wait|desktop|push|off ...
"""
import json
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def serve(name, options):
    from vm import VM
    path = f"/tmp/vm-{name}"
    Path(path).unlink(missing_ok=True)
    vm = VM(name, **options)
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen()
    while True:
        client, _ = server.accept()
        with client:
            request = json.loads(client.makefile().readline())
            verb, args = request[0], request[1:]
            try:
                if verb == "wait":
                    answer = vm.wait_shell(int(args[0]) if args else 60)
                elif verb == "shell":
                    answer = "%d\n%s" % vm.shell(args[0], int(args[1]) if len(args) > 1 else 30)
                elif verb == "user":
                    answer = "%d\n%s" % vm.user(args[0], int(args[1]) if len(args) > 1 else 30)
                elif verb == "click":
                    answer = vm.click(int(args[0]), int(args[1]))
                elif verb == "key":
                    answer = vm.key(*args)
                elif verb == "ram":
                    answer = vm.idle_ram()
                elif verb == "off":
                    vm.off(clean="now" not in args)
                    client.sendall(b"off")
                    return
                else:
                    answer = getattr(vm, verb)(*args)
            except Exception as error:
                answer = f"ERROR {type(error).__name__}: {error}"
            client.sendall(str(answer).encode())


if __name__ == "__main__":
    if sys.argv[1] == "serve":
        serve(sys.argv[2], json.loads(sys.argv[3]))
    else:
        with socket.socket(socket.AF_UNIX) as link:
            link.connect(f"/tmp/vm-{sys.argv[2]}")
            link.sendall((json.dumps(sys.argv[3:]) + "\n").encode())
            data = b""
            while chunk := link.recv(65536):
                data += chunk
            print(data.decode())
