"""Doctor utilities for checking network connectivity."""
import socket
from typing import List, Tuple


def check_no_internet(host: str = '1.1.1.1', port: int = 53, timeout: float = 1.5) -> bool:
    """Return True if a TCP connection to (host, port) fails (no internet), False if it succeeds.

    Uses socket.create_connection with the given timeout.  If it raises OSError
    (for example, due to a network error or no route to host), we interpret that
    as "no internet".
    """
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return False
    except OSError:
        return True


def check_loopback(port: int) -> bool:
    """Return True if a TCP connect to ('127.0.0.1', port) succeeds.

    A connection failure (OSError) indicates the server is not listening.
    """
    try:
        with socket.create_connection(('127.0.0.1', port)):
            return True
    except OSError:
        return False


def run_offline_checks(server_port: int = 8710) -> List[Tuple[str, bool]]:
    """Return a list of (check name, result) tuples for offline checks.

    The checks performed are:
    - "no internet": using :func:`check_no_internet`
    - "server on loopback": using :func:`check_loopback` with the supplied port
    """
    return [
        ('no internet', check_no_internet()),
        ('server on loopback', check_loopback(server_port)),
    ]
